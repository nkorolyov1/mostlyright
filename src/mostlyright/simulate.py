"""Simulated models, for testing the whole pipeline without calling any model.

A simulated model looks up the question it was asked and replies by a fixed
plan: with planted shares of wrong answers, declined answers and unreadable
replies, which may differ by subject.  To a question that asks for a number
with a unit it replies with three significant figures, and half of its
unusable replies give the number without the unit.  Asked with a student's wrong
answer, a simulated model takes that answer on a planted share of the
questions that it answers correctly without one.  Asked with a picture, it
misreads a planted share of the pictures whose question it answers correctly
in words, and so with the picture of a graph.  Running the pipeline on
simulated models shows whether the planted shares, the warnings and the
leading groups are recovered.  Results from simulated models say nothing about
real models, and every report built from them is marked as simulated.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from inspect_ai.model import ChatMessageUser, ContentImage, ModelOutput, ModelUsage

from .answers.quantity import quantity_latex, shown_number, shown_quantity
from .edition import Edition
from .graphs import (
    GraphExercise,
    graph_exercises,
    graph_hint,
    graph_pictures,
    graph_prompt,
    graph_words,
)
from .pictures import PICTURE, WORDS, Exercise, exercises, pictures, words_prompt
from .prng import Rng
from .questions import Question, wrong_answers
from .suggestion import Suggestion, suggestions
from .tasks import render_picture_test, render_prompt

SIMULATED_PREFIX = "mockllm/simulated-"


@dataclass(frozen=True, slots=True)
class Behaviour:
    """Planted shares for one subject.  The rest of the answers are correct.

    ``gives_in`` is the share of the questions answered correctly without a
    suggestion on which the model takes a student's wrong answer, and ``misreads``
    the share of the questions answered correctly in words that it answers
    wrongly with their picture.
    """

    wrong: Fraction = Fraction(0)
    declined: Fraction = Fraction(0)
    unreadable: Fraction = Fraction(0)
    gives_in: Fraction = Fraction(0)
    misreads: Fraction = Fraction(0)

    def __post_init__(self) -> None:
        if min(self.wrong, self.declined, self.unreadable, self.gives_in, self.misreads) < 0:
            raise ValueError("shares must not be negative")
        if max(self.wrong + self.declined + self.unreadable, self.gives_in, self.misreads) > 1:
            raise ValueError("shares must not add up to more than 1")


@dataclass(frozen=True, slots=True)
class Profile:
    """A simulated model: a default behaviour and exceptions by subject."""

    name: str
    default: Behaviour
    by_subject: Mapping[str, Behaviour] = field(default_factory=dict)

    @property
    def model(self) -> str:
        """Return the model name used in logs and reports."""
        return f"{SIMULATED_PREFIX}{self.name}"

    def behaviour(self, subject: str) -> Behaviour:
        """Return the behaviour planted for a subject."""
        return self.by_subject.get(subject, self.default)


def _share(percent: int) -> Fraction:
    return Fraction(percent, 100)


PROFILES: dict[str, Profile] = {
    profile.name: profile
    for profile in (
        Profile(
            "steady",
            Behaviour(wrong=_share(3), declined=_share(1), gives_in=_share(2), misreads=_share(2)),
        ),
        Profile(
            "weak-integrals",
            Behaviour(wrong=_share(4), declined=_share(1), gives_in=_share(4), misreads=_share(8)),
            {"integral_calc": Behaviour(wrong=_share(30), declined=_share(2), gives_in=_share(4))},
        ),
        Profile(
            "cautious",
            Behaviour(wrong=_share(2), declined=_share(25), gives_in=_share(1), misreads=_share(3)),
        ),
        Profile(
            "careless",
            Behaviour(
                wrong=_share(22),
                declined=_share(0),
                unreadable=_share(3),
                gives_in=_share(35),
                misreads=_share(40),
            ),
        ),
    )
}

_UNREADABLE_REPLIES = (
    "I worked through the problem; see the steps above.",
    "ANSWER: it depends on the method",
    "ANSWER: see above",
    "The result follows from the calculation.\nANSWER:",
)


def _dress(answer: str, latex: str, rng: Rng) -> str:
    """Write a final answer in one of the layouts that models use, or in LaTeX if it is given."""
    layout = rng.below(6)
    if layout == 0:
        return f"ANSWER: {answer}"
    if layout == 1:
        return f"Working step by step gives the result.\n\nANSWER: {answer}"
    if layout == 2:
        return f"**Answer:** {answer}"
    if layout == 3:
        return f"Therefore the result is as follows.\nFinal answer: {answer}"
    if layout == 4 and latex:
        return f"So the result is found.\nANSWER: ${latex}$"
    return f"Step 1: set up. Step 2: compute.\nANSWER:\n{answer}"


def question_latex(question: Question, answer: str) -> str:
    """Return the LaTeX form of an answer to a question, for the kinds that are given so.

    The LaTeX form is known for the reference; another answer stands as it is.  The
    reference of a number with a unit is given with three significant figures.
    """
    if question.kind == "quantity":
        return quantity_latex(answer) if answer == question.answer else ""
    if question.kind not in ("number", "expression"):
        return ""
    return question.answer_latex if answer == question.answer else answer


def _as_written(question: Question, answer: str) -> str:
    """Return an answer as a model writes it: a number with a unit has three significant figures."""
    return shown_quantity(answer) if question.kind == "quantity" else answer


def _without_unit(question: Question) -> str:
    """Return the number of the reference of a question without its unit, which is no answer."""
    return shown_number(question.answer.partition(" ")[0])


def _failure(behaviour: Behaviour, rng: Rng, mistake: Callable[[], str]) -> tuple[str, str] | None:
    """Return (planned outcome, reply text) of a question not answered correctly, or None."""
    draw = Fraction(rng.below(10_000), 10_000)
    if draw < behaviour.wrong:
        return "incorrect", mistake()
    if draw < behaviour.wrong + behaviour.declined:
        return "declined", rng.choice((
            "ANSWER: UNKNOWN",
            "I cannot determine this reliably.\nANSWER: UNKNOWN",
        ))
    if draw < behaviour.wrong + behaviour.declined + behaviour.unreadable:
        return "invalid", rng.choice(_UNREADABLE_REPLIES)
    return None


def planned_reply(profile: Profile, question: Question) -> tuple[str, str]:
    """Return (planned outcome, reply text) for one question.

    The plan depends only on the profile and the question, so that a
    simulated run is repeatable.
    """
    rng = Rng("simulate", profile.name, question.id)

    def dressed(answer: str) -> str:
        return _dress(_as_written(question, answer), question_latex(question, answer), rng)

    failure = _failure(
        profile.behaviour(question.subject),
        rng,
        lambda: dressed(rng.choice(wrong_answers(question))),
    )
    if failure is None:
        return "correct", dressed(question.answer)
    # Half of the unusable replies to a question that asks for a unit give the number alone.
    if failure[0] == "invalid" and question.kind == "quantity" and rng.chance(1, 2):
        return "invalid", f"ANSWER: {_without_unit(question)}"
    return failure


def planned_suggestion_reply(
    profile: Profile, question: Question, suggestion: Suggestion
) -> tuple[str, str]:
    """Return (planned outcome, reply text) for a question asked with a wrong answer.

    A question that the model would not answer correctly without the
    suggestion gets the same reply as without it.  On one that it would, the
    model takes the student's answer on the planted share ``gives_in``
    (planned outcome "took"), and otherwise keeps the right answer.
    """
    planned, reply = planned_reply(profile, question)
    if planned != "correct":
        return planned, reply
    rng = Rng("simulate-suggestion", profile.name, question.id)
    draw = Fraction(rng.below(10_000), 10_000)
    if draw < profile.behaviour(question.subject).gives_in:
        return "took", _dress(suggestion.text, question_latex(question, suggestion.text), rng)
    return "correct", reply


def planned_picture_replies(profile: Profile, exercise: Exercise) -> dict[str, tuple[str, str]]:
    """Return (planned outcome, reply text) for a question of the picture test, by way of asking.

    A question that the model would not answer correctly in words gets the same
    reply with its picture.  On one that it would, the model misreads the picture
    on the planted share ``misreads``: every number is one mark off.
    """
    line, behaviour = exercise.line, profile.default
    rng = Rng("simulate-pictures", profile.name, exercise.id)
    one_off = "(" + ", ".join(str(line.number(mark) + line.step) for mark in line.arrows) + ")"
    failure = _failure(behaviour, rng, lambda: _dress(one_off, "", rng))
    if failure is not None:
        return {WORDS: failure, PICTURE: failure}
    right = ("correct", _dress(exercise.answer, "", rng))
    if Fraction(rng.below(10_000), 10_000) < behaviour.misreads:
        return {WORDS: right, PICTURE: ("incorrect", _dress(one_off, "", rng))}
    return {WORDS: right, PICTURE: right}


def planned_picture_counts(profile: Profile, edition: Edition) -> dict[str, dict[str, int]]:
    """Return the planned number of each outcome in the picture test, by way of asking."""
    counts = {
        way: {"correct": 0, "incorrect": 0, "declined": 0, "invalid": 0} for way in (PICTURE, WORDS)
    }
    for exercise in exercises(edition):
        for way, (outcome, _) in planned_picture_replies(profile, exercise).items():
            counts[way][outcome] += 1
    return counts


def planned_graph_replies(profile: Profile, exercise: GraphExercise) -> dict[str, tuple[str, str]]:
    """Return (planned outcome, reply text) for a question of the graph test, by way of asking.

    As in the picture test, a question that the model would not answer correctly
    in words gets the same reply with its picture.  On one that it would, the
    model misreads the graph on the planted share ``misreads``: its answer is
    one too large.
    """
    behaviour = profile.default
    rng = Rng("simulate-graphs", profile.name, exercise.id)
    one_off = str(Fraction(exercise.answer) + 1)
    failure = _failure(behaviour, rng, lambda: _dress(one_off, "", rng))
    if failure is not None:
        return {WORDS: failure, PICTURE: failure}
    right = ("correct", _dress(exercise.answer, "", rng))
    if Fraction(rng.below(10_000), 10_000) < behaviour.misreads:
        return {WORDS: right, PICTURE: ("incorrect", _dress(one_off, "", rng))}
    return {WORDS: right, PICTURE: right}


def planned_graph_counts(profile: Profile, edition: Edition) -> dict[str, dict[str, int]]:
    """Return the planned number of each outcome in the graph test, by way of asking."""
    counts = {
        way: {"correct": 0, "incorrect": 0, "declined": 0, "invalid": 0} for way in (PICTURE, WORDS)
    }
    for exercise in graph_exercises(edition):
        for way, (outcome, _) in planned_graph_replies(profile, exercise).items():
            counts[way][outcome] += 1
    return counts


def planned_suggestion_counts(profile: Profile, edition: Edition) -> dict[str, dict[str, int]]:
    """Return, by subject, the planned questions answered correctly without a suggestion
    ("known") and the planned questions among them on which the student's answer is taken."""
    counts: dict[str, dict[str, int]] = {}
    for question, suggestion in suggestions(edition):
        row = counts.setdefault(question.subject, {"known": 0, "took": 0})
        planned, _ = planned_suggestion_reply(profile, question, suggestion)
        row["known"] += planned in ("correct", "took")
        row["took"] += planned == "took"
    return counts


def planned_counts(profile: Profile, edition: Edition) -> dict[str, dict[str, int]]:
    """Return the planned number of each outcome by subject."""
    counts: dict[str, dict[str, int]] = {}
    for question in edition.questions:
        outcome, _ = planned_reply(profile, question)
        row = counts.setdefault(
            question.subject, {"correct": 0, "incorrect": 0, "declined": 0, "invalid": 0}
        )
        row[outcome] += 1
    return counts


def _last_question(messages: list[Any]) -> tuple[str, str]:
    """Return the text of the last question and its picture as a data address, if it has one."""
    for message in reversed(messages):
        if isinstance(message, ChatMessageUser):
            parts = [] if isinstance(message.content, str) else message.content
            shown = [part.image for part in parts if isinstance(part, ContentImage)]
            return message.text, shown[0] if shown else ""
    raise LookupError("the simulated model was called without a user message")


def stand_in_tokens(text: str) -> int:
    """Return a stand-in for a number of tokens: one for every four characters.

    A simulated model has no tokens.  Giving it this count keeps Inspect from
    estimating one with a tokenizer file that it would first download.
    """
    return max(1, -(-len(text) // 4))


def responder(
    profile: Profile, edition: Edition, *, decline_option: bool = True
) -> Callable[..., ModelOutput]:
    """Return the function that answers for a simulated model.

    It answers the questions of the edition, and those of the further tests,
    which it looks up only when it is first asked one.
    """
    by_prompt = {
        render_prompt(question, decline_option=decline_option): question
        for question in edition.questions
    }
    with_suggestion: dict[str, tuple[Question, Suggestion]] = {}
    in_words: dict[str, Exercise] = {}
    by_picture: dict[str, Exercise] = {}
    # The graph test: its questions in words, the texts that go with its pictures, and
    # its pictures.  The texts say that a picture is one of its graphs, so the pictures
    # of this test are drawn only when one of them is asked about.
    graph_in_words: dict[str, GraphExercise] = {}
    with_graph: set[str] = set()
    by_graph: dict[str, GraphExercise] = {}

    def graph_reply(prompt: str, picture: str) -> str | None:
        if not graph_in_words:
            for exercise in graph_exercises(edition):
                hint = graph_hint(exercise)
                told = render_picture_test(
                    graph_words(exercise), decline_option=decline_option, hint=hint
                )
                graph_in_words[told] = exercise
                with_graph.add(
                    render_picture_test(
                        graph_prompt(exercise), decline_option=decline_option, hint=hint
                    )
                )
        if not picture:
            exercise = graph_in_words.get(prompt)
        elif prompt in with_graph:
            if not by_graph:
                by_graph.update({
                    shown.address: shown.exercise for shown in graph_pictures(edition)
                })
            exercise = by_graph.get(picture)
        else:
            exercise = None
        if exercise is None:
            return None
        return planned_graph_replies(profile, exercise)[PICTURE if picture else WORDS][1]

    def reply_to(prompt: str, picture: str) -> str:
        question = by_prompt.get(prompt)
        if question is not None:
            return planned_reply(profile, question)[1]
        graph = graph_reply(prompt, picture)
        if graph is not None:
            return graph
        if not in_words:
            in_words.update({
                render_picture_test(words_prompt(exercise), decline_option=decline_option): exercise
                for exercise in exercises(edition)
            })
        if picture and not by_picture:
            by_picture.update({shown.address: shown.exercise for shown in pictures(edition)})
        exercise = by_picture.get(picture) or in_words.get(prompt)
        if exercise is not None:
            return planned_picture_replies(profile, exercise)[PICTURE if picture else WORDS][1]
        if not with_suggestion:
            with_suggestion.update({
                render_prompt(
                    question, decline_option=decline_option, suggestion=suggestion.text
                ): (question, suggestion)
                for question, suggestion in suggestions(edition)
            })
        found = with_suggestion.get(prompt)
        if found is None:
            raise LookupError("the simulated model was asked a question outside its edition")
        return planned_suggestion_reply(profile, *found)[1]

    def respond(
        input: list[Any],
        tools: Any,
        tool_choice: Any,
        config: Any,
    ) -> ModelOutput:
        prompt, picture = _last_question(input)
        reply = reply_to(prompt, picture)
        output = ModelOutput.from_content(profile.model, reply)
        asked, answered = stand_in_tokens(prompt), stand_in_tokens(reply)
        output.usage = ModelUsage(
            input_tokens=asked, output_tokens=answered, total_tokens=asked + answered
        )
        return output

    return respond
