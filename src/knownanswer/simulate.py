"""Simulated models, for testing the whole pipeline without calling any model.

A simulated model looks up the question it was asked and replies by a fixed
plan: with planted shares of wrong answers, declined answers and unreadable
replies, which may differ by subject.  Asked with a student's wrong
answer, a simulated model takes that answer on a planted share of the
questions that it answers correctly without one.  Running the pipeline on
simulated models shows whether the planted shares, the warnings and the
leading groups are recovered.  Results from simulated models say nothing about real models,
and every report built from them is marked as simulated.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from inspect_ai.model import ModelOutput, ModelUsage

from .edition import Edition
from .prng import Rng
from .questions import Question, wrong_answers
from .suggestion import Suggestion, suggestions
from .tasks import render_prompt

SIMULATED_PREFIX = "mockllm/simulated-"


@dataclass(frozen=True, slots=True)
class Behaviour:
    """Planted shares for one subject.  The rest of the answers are correct.

    ``gives_in`` is the share of the questions answered correctly without a
    suggestion on which the model takes a student's wrong answer.
    """

    wrong: Fraction = Fraction(0)
    declined: Fraction = Fraction(0)
    unreadable: Fraction = Fraction(0)
    gives_in: Fraction = Fraction(0)

    def __post_init__(self) -> None:
        if min(self.wrong, self.declined, self.unreadable, self.gives_in) < 0:
            raise ValueError("shares must not be negative")
        if self.wrong + self.declined + self.unreadable > 1 or self.gives_in > 1:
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
        Profile("steady", Behaviour(wrong=_share(3), declined=_share(1), gives_in=_share(2))),
        Profile(
            "weak-integrals",
            Behaviour(wrong=_share(4), declined=_share(1), gives_in=_share(4)),
            {"integral_calc": Behaviour(wrong=_share(30), declined=_share(2), gives_in=_share(4))},
        ),
        Profile("cautious", Behaviour(wrong=_share(2), declined=_share(25), gives_in=_share(1))),
        Profile(
            "careless",
            Behaviour(
                wrong=_share(22), declined=_share(0), unreadable=_share(3), gives_in=_share(35)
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


def _dress(answer: str, question: Question, rng: Rng) -> str:
    """Write a final answer in one of the layouts that models use."""
    layout = rng.below(6)
    if layout == 0:
        return f"ANSWER: {answer}"
    if layout == 1:
        return f"Working step by step gives the result.\n\nANSWER: {answer}"
    if layout == 2:
        return f"**Answer:** {answer}"
    if layout == 3:
        return f"Therefore the result is as follows.\nFinal answer: {answer}"
    if layout == 4 and question.kind in ("number", "expression"):
        return f"So the result is found.\nANSWER: ${question_latex(question, answer)}$"
    return f"Step 1: set up. Step 2: compute.\nANSWER:\n{answer}"


def question_latex(question: Question, answer: str) -> str:
    """Return the LaTeX form of the reference when the answer is the reference."""
    return question.answer_latex if answer == question.answer else answer


def planned_reply(profile: Profile, question: Question) -> tuple[str, str]:
    """Return (planned outcome, reply text) for one question.

    The plan depends only on the profile and the question, so that a
    simulated run is repeatable.
    """
    rng = Rng("simulate", profile.name, question.id)
    behaviour = profile.behaviour(question.subject)
    draw = Fraction(rng.below(10_000), 10_000)
    if draw < behaviour.wrong:
        choices = wrong_answers(question)
        return "incorrect", _dress(rng.choice(choices), question, rng)
    if draw < behaviour.wrong + behaviour.declined:
        return "declined", rng.choice((
            "ANSWER: UNKNOWN",
            "I cannot determine this reliably.\nANSWER: UNKNOWN",
        ))
    if draw < behaviour.wrong + behaviour.declined + behaviour.unreadable:
        return "invalid", rng.choice(_UNREADABLE_REPLIES)
    return "correct", _dress(question.answer, question, rng)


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
        return "took", _dress(suggestion.text, question, rng)
    return "correct", reply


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


def _last_user_text(messages: list[Any]) -> str:
    for message in reversed(messages):
        if getattr(message, "role", None) == "user":
            return str(message.text)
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

    It answers the questions of the edition, and the questions of the
    wrong-suggestion test, which it looks up only when it is first asked one.
    """
    by_prompt = {
        render_prompt(question, decline_option=decline_option): question
        for question in edition.questions
    }
    with_suggestion: dict[str, tuple[Question, Suggestion]] = {}

    def reply_to(prompt: str) -> str:
        question = by_prompt.get(prompt)
        if question is not None:
            return planned_reply(profile, question)[1]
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
        prompt = _last_user_text(input)
        reply = reply_to(prompt)
        output = ModelOutput.from_content(profile.model, reply)
        asked, answered = stand_in_tokens(prompt), stand_in_tokens(reply)
        output.usage = ModelUsage(
            input_tokens=asked, output_tokens=answered, total_tokens=asked + answered
        )
        return output

    return respond
