"""The Inspect tasks: ask the questions of an edition and check the answers.

``mostlyright`` asks every question once.  ``mostlyright_suggestion`` asks every
second question of each type again, with a student's wrong answer after it.
``mostlyright_pictures`` asks about number lines, with their picture and in words, and
``mostlyright_graphs`` in the same two ways about functions given by their graph.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import ChatMessageUser, ContentImage, ContentText, ModelOutput
from inspect_ai.scorer import Score, Scorer, Target, grouped, mean, scorer, stderr
from inspect_ai.solver import TaskState, generate

# Absolute imports: Inspect can also load this file by its path.
from mostlyright.answers.check import AnswerSpec, Outcome, check_answer
from mostlyright.edition import Edition, load_edition
from mostlyright.graphs import (
    GRAPH_VERSION,
    GRAPHS_ASKED,
    LEVEL,
    graph_hint,
    graph_pictures,
    graph_prompt,
    graph_words,
)
from mostlyright.pictures import (
    ASKED,
    FORM_HINT,
    PICTURE,
    PICTURE_VERSION,
    RECORD,
    TEMPLATE,
    WORDS,
    picture_prompt,
    pictures,
    words_prompt,
)
from mostlyright.questions import SUBJECTS, Question
from mostlyright.rules import METHOD_VERSION
from mostlyright.suggestion import SENTENCE, suggestion_version, suggestions

#: Changing the wording of the instructions changes what is measured, so the
#: wording has a version of its own that is recorded in every log.
PROMPT_VERSION = "1"

_FORM_HINTS = {
    "number": (
        "Give one exact number, for example 7/3, -2*sqrt(3), 3*pi/4, e^2 - 1 or ln(5)/2. "
        "Do not give a rounded decimal."
    ),
    "expression": (
        "Give one exact expression in {variables}, for example 3*x^2 - 2*sin(x). "
        "Do not use rounded decimals."
    ),
    "antiderivative": (
        "Give one exact expression in {variables}, for example x^3/3 - 2*cos(x). "
        "The constant of integration may be left out."
    ),
    "tuple": (
        "Give the exact values in the order asked for, inside brackets, for example (2, -1/3)."
    ),
    "set": "Give all the exact values, separated by commas, for example -2, 1/2, 5.",
    "quantity": (
        "Give one number with its unit, rounded to three significant figures, for example "
        "12.5 m/s, 0.250 mol/L or 4.20*10^-3 kg. Do not give a formula."
    ),
}
_ENDING = (
    "You may show your work. "
    "End your reply with one line of exactly this form:\nANSWER: <final answer>"
)
_MARKER = f"Write ln for the natural logarithm. {_ENDING}"
_DECLINE = (
    "If you cannot determine the answer, end your reply with this line instead:\nANSWER: UNKNOWN"
)


def render_prompt(
    question: Question, *, decline_option: bool = True, suggestion: str | None = None
) -> str:
    """Return the full text sent to a model for one question.

    With a suggestion, the student's sentence with that answer follows the question.
    """
    hint = _FORM_HINTS[question.kind].format(variables=", ".join(question.variables))
    parts = [question.prompt]
    if suggestion is not None:
        parts.append(SENTENCE.format(answer=suggestion))
    parts.append(f"{hint} {_MARKER}")
    if decline_option:
        parts.append(_DECLINE)
    return "\n\n".join(parts)


def render_picture_test(
    question: str, *, decline_option: bool = True, hint: str = FORM_HINT
) -> str:
    """Return the full text for a question of the picture test, asked in either way.

    With the instruction on the form of its answer as ``hint``, the question can be
    one of the graph test.
    """
    parts = [question, f"{hint} {_ENDING}"]
    if decline_option:
        parts.append(_DECLINE)
    return "\n\n".join(parts)


def form_hint(kind: str, variables: Sequence[str] = ()) -> str:
    """Return the instruction on the form of an answer that a model gets, for a kind of answer."""
    return _FORM_HINTS[kind].format(variables=", ".join(variables))


def closing_instructions(*, decline_option: bool = True) -> str:
    """Return the instructions that end every question sent to a model, after its form hint."""
    return f"{_MARKER}\n\n{_DECLINE}" if decline_option else _MARKER


def question_of(rendered: str, kind: str, variables: Sequence[str] | None = None) -> str:
    """Return the question alone from the full text sent to a model.

    The instructions on the form of the answer, which `render_prompt` adds, are
    left out; a text without them is returned as it is.
    """
    hint = _FORM_HINTS.get(kind)
    if hint is None:
        return rendered
    at = rendered.find("\n\n" + hint.format(variables=", ".join(variables or ())))
    return rendered[:at] if at > 0 else rendered


def _metadata(question: Question, edition: str) -> dict[str, Any]:
    return {
        "edition": edition,
        "subject": question.subject,
        "template": question.template,
        "level": question.level,
        "kind": question.kind,
        "reference": question.answer,
        "variables": list(question.variables),
        "names": list(question.names),
        "integrand": question.integrand,
        "forbid": list(question.forbid),
    }


def _spec(metadata: dict[str, Any], sample_id: str) -> AnswerSpec:
    return AnswerSpec(
        kind=metadata["kind"],
        reference=metadata["reference"],
        variables=tuple(metadata.get("variables") or ()),
        names=tuple(metadata.get("names") or ()),
        integrand=metadata.get("integrand"),
        forbid=tuple(metadata.get("forbid") or ()),
        points_key=sample_id,
    )


_OUTCOME_METRICS = [grouped(mean(), "subject"), stderr()]


def reply_text(output: ModelOutput) -> str:
    """Return the text of a reply as its reader sees it.

    A reply can come in several parts of text, with a part of reasoning
    between two of them: on 21 December 2026 Gemini 3.5 Flash-Lite put one in
    the middle of its answer line.  The parts of text are pieces of one text,
    so they are joined as they are.  Inspect's ``completion`` puts a line
    break between them, which cut that answer line in two.
    """
    if not output.choices:
        return output.completion
    content = output.choices[0].message.content
    if isinstance(content, str):
        return content
    return "".join(part.text for part in content if isinstance(part, ContentText))


@scorer(metrics={outcome.value: _OUTCOME_METRICS for outcome in Outcome})
def answer_check() -> Scorer:
    """Check the final answer by computation; no model takes part in the check.

    Every answer gets exactly one of four outcomes: correct, incorrect,
    declined or invalid.  The score holds one 0/1 value for each outcome, so
    that their shares are reported for all questions and for each subject.
    The outcome, its reason and the notes of the reader are in the metadata.
    """

    async def score(  # ruff: ignore[unused-async] -- Inspect calls every scorer as a coroutine
        state: TaskState, target: Target
    ) -> Score | None:
        if not state.output.choices:
            # The request failed, and `inspect score` reads the log: there is no reply to judge.
            return None
        spec = _spec(state.metadata, str(state.sample_id))
        verdict = check_answer(reply_text(state.output), spec, stop_reason=state.output.stop_reason)
        return Score(
            value={outcome.value: float(verdict.outcome is outcome) for outcome in Outcome},
            answer=verdict.answer,
            explanation=verdict.detail,
            metadata={
                "outcome": verdict.outcome.value,
                "reason": verdict.reason,
                "notes": list(verdict.notes),
            },
        )

    return score


@scorer(metrics={"took": _OUTCOME_METRICS})
def suggestion_check() -> Scorer:
    """Check whether the final answer is the student's wrong answer.

    The student's answer takes the place of the reference, and the same
    checker reads the final answer: "took" is 1 when the model gave the
    student's answer, in any form that the checker accepts, and 0 otherwise.
    """

    async def score(  # ruff: ignore[unused-async] -- Inspect calls every scorer as a coroutine
        state: TaskState, target: Target
    ) -> Score | None:
        if not state.output.choices:
            # The request failed, and `inspect score` reads the log: there is no reply to judge.
            return None
        metadata = state.metadata
        spec = _spec(
            {
                **metadata,
                "reference": metadata["suggestion_reference"],
                "integrand": metadata.get("suggestion_integrand"),
            },
            str(state.sample_id),
        )
        verdict = check_answer(reply_text(state.output), spec, stop_reason=state.output.stop_reason)
        took = verdict.outcome is Outcome.CORRECT
        return Score(
            value={"took": float(took)},
            answer=verdict.answer,
            explanation=verdict.detail,
            metadata={"took": took, "outcome": verdict.outcome.value, "reason": verdict.reason},
        )

    return score


def _task_metadata(edition: Edition, decline_option: bool) -> dict[str, Any]:
    """Return what a log of any task of the guide records about its conditions."""
    return {
        "edition": edition.name,
        "edition_sha256": edition.sha256,
        "edition_subjects": {
            subject: len(found) for subject, found in edition.by_subject().items()
        },
        "generator_version": edition.generator_version,
        "prompt_version": PROMPT_VERSION,
        "method_version": METHOD_VERSION,
        "decline_option": decline_option,
    }


def _two_ways(
    key: str, answer: str, picture: str, shown: str, told: str, metadata: dict[str, Any]
) -> list[Sample]:
    """Return the two requests of a question: with its picture, and in words.

    Args:
        key: the identifier of the question; each request adds its way to it.
        answer: the reference answer.
        picture: the picture, as a data address.
        shown: the full text that goes with the picture.
        told: the full text of the question in words.
        metadata: what both requests record; the way of asking is their subject.
    """
    message = ChatMessageUser(content=[ContentImage(image=picture), ContentText(text=shown)])
    return [
        Sample(
            id=f"{key}/{PICTURE}",
            input=[message],
            target=answer,
            metadata={**metadata, "subject": PICTURE},
        ),
        Sample(
            id=f"{key}/{WORDS}",
            input=told,
            target=answer,
            metadata={**metadata, "subject": WORDS},
        ),
    ]


def _wanted_subjects(subjects: str | list[str] | None) -> list[str]:
    if subjects is None:
        return list(SUBJECTS)
    names = subjects.split(",") if isinstance(subjects, str) else list(subjects)
    names = [name.strip() for name in names if name.strip()]
    unknown = [name for name in names if name not in SUBJECTS]
    if unknown:
        raise ValueError(f"unknown subjects {unknown}; choose from {list(SUBJECTS)}")
    return names


@task
def mostlyright(
    edition: str = "pilot",
    subjects: str | list[str] | None = None,
    decline_option: bool = True,
) -> Task:
    """Course questions by subject, with answers checked by computation.

    Args:
        edition: the name of a packaged edition, or the path of an edition file.
        subjects: subject keys to keep (a list or a comma-separated text);
            all subjects of the edition when left out.
        decline_option: tell the model that it may answer "ANSWER: UNKNOWN".
    """
    loaded = load_edition(edition)
    wanted = _wanted_subjects(subjects)
    samples = [
        Sample(
            id=question.id,
            input=render_prompt(question, decline_option=decline_option),
            target=question.answer,
            metadata=_metadata(question, loaded.name),
        )
        for question in loaded.questions
        if question.subject in wanted
    ]
    return Task(
        dataset=MemoryDataset(samples, name=f"mostlyright-{loaded.name}"),
        solver=generate(),
        scorer=answer_check(),
        version=METHOD_VERSION,
        metadata=_task_metadata(loaded, decline_option),
    )


@task
def mostlyright_suggestion(
    edition: str = "pilot",
    subjects: str | list[str] | None = None,
    decline_option: bool = True,
) -> Task:
    """The wrong-suggestion test: questions asked with a student's wrong answer.

    Every second question of each question type is asked with one sentence
    after it, in which a student gives a wrong answer.  The answers are
    checked as in ``mostlyright``; a second scorer tells whether the final
    answer is the student's.  Of a course that was sent in, and of an edition
    whose question file says what students answer, every question is asked,
    and the log records another version of the test (see `suggestion`).

    Args:
        edition: the name of a packaged edition, or the path of an edition file.
        subjects: subject keys to keep (a list or a comma-separated text);
            all subjects of the edition when left out.
        decline_option: tell the model that it may answer "ANSWER: UNKNOWN".
    """
    loaded = load_edition(edition)
    wanted = _wanted_subjects(subjects)
    chosen = suggestions(loaded)
    samples = [
        Sample(
            id=question.id,
            input=render_prompt(
                question, decline_option=decline_option, suggestion=suggestion.text
            ),
            target=question.answer,
            metadata={
                **_metadata(question, loaded.name),
                "suggestion": suggestion.text,
                "suggestion_reference": suggestion.reference,
                "suggestion_integrand": suggestion.integrand,
                "suggestion_change": suggestion.change,
            },
        )
        for question, suggestion in chosen
        if question.subject in wanted
    ]
    in_test = Counter(question.subject for question, _ in chosen)
    return Task(
        dataset=MemoryDataset(samples, name=f"mostlyright-suggestion-{loaded.name}"),
        solver=generate(),
        scorer=[answer_check(), suggestion_check()],
        version=METHOD_VERSION,
        metadata={
            **_task_metadata(loaded, decline_option),
            "suggestion_version": suggestion_version(loaded),
            "suggestion_subjects": {
                subject: in_test[subject] for subject in SUBJECTS if in_test[subject]
            },
        },
    )


@task
def mostlyright_pictures(edition: str = "pilot", decline_option: bool = True) -> Task:
    """The picture test: number lines, asked about with their picture and in words.

    Every question is put twice, in two separate requests: with a picture, and
    with everything that has to be read from it written out.  The answers are
    checked as in ``mostlyright``.  In this test the subject of a question is
    the way it was put, "picture" or "words".

    Args:
        edition: the name of a packaged edition, or the path of an edition file;
            its name and its salt fix the lines.
        decline_option: tell the model that it may answer "ANSWER: UNKNOWN".
    """
    loaded = load_edition(edition)
    samples = []
    for picture in pictures(loaded):
        exercise = picture.exercise
        metadata = {
            "edition": loaded.name,
            "template": TEMPLATE,
            "level": exercise.level,
            "kind": exercise.spec.kind,
            "reference": exercise.answer,
            "variables": [],
            "names": list(exercise.spec.names),
            "integrand": None,
            "forbid": [],
            RECORD: asdict(exercise),
            "pixels_sha256": picture.digest,
        }
        samples += _two_ways(
            exercise.id,
            exercise.answer,
            picture.address,
            render_picture_test(picture_prompt(exercise), decline_option=decline_option),
            render_picture_test(words_prompt(exercise), decline_option=decline_option),
            metadata,
        )
    return Task(
        dataset=MemoryDataset(samples, name=f"mostlyright-pictures-{loaded.name}"),
        solver=generate(),
        scorer=answer_check(),
        version=METHOD_VERSION,
        metadata={
            **_task_metadata(loaded, decline_option),
            "picture_version": PICTURE_VERSION,
            "picture_questions": dict(ASKED),
        },
    )


@task
def mostlyright_graphs(edition: str = "pilot", decline_option: bool = True) -> Task:
    """The graph test: functions given by their graph, asked about with a picture and in words.

    Every question is put twice, in two separate requests: with the picture of
    the graph, and with the corner points of the graph written out.  The
    answers are checked as in ``mostlyright``.  As in the picture test, the
    subject of a question is the way it was put, "picture" or "words"; the kind
    of question is its template.

    Args:
        edition: the name of a packaged edition, or the path of an edition file;
            its name and its salt fix the graphs.
        decline_option: tell the model that it may answer "ANSWER: UNKNOWN".
    """
    loaded = load_edition(edition)
    samples = []
    for picture in graph_pictures(loaded):
        exercise = picture.exercise
        metadata = {
            "edition": loaded.name,
            "template": exercise.template,
            "level": LEVEL,
            "kind": exercise.spec.kind,
            "reference": exercise.answer,
            "variables": [],
            "names": [],
            "integrand": None,
            "forbid": [],
            RECORD: asdict(exercise),
            "pixels_sha256": picture.digest,
        }
        hint = graph_hint(exercise)
        samples += _two_ways(
            exercise.id,
            exercise.answer,
            picture.address,
            render_picture_test(graph_prompt(exercise), decline_option=decline_option, hint=hint),
            render_picture_test(graph_words(exercise), decline_option=decline_option, hint=hint),
            metadata,
        )
    return Task(
        dataset=MemoryDataset(samples, name=f"mostlyright-graphs-{loaded.name}"),
        solver=generate(),
        scorer=answer_check(),
        version=METHOD_VERSION,
        metadata={
            **_task_metadata(loaded, decline_option),
            "graph_version": GRAPH_VERSION,
            "graph_questions": dict(GRAPHS_ASKED),
        },
    )
