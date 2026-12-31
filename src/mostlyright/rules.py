"""The rules of the guide and their fixed numbers.

Two rules turn counts into statements about a model in a subject:

* a **warning**, when the share of wrong answers is shown to be above a
  fixed threshold;
* the **leading group**, the models that cannot be told apart from the model
  with the most correct answers.

The numbers below are part of the method.  A report records the method
version, and a change to any of these numbers needs a new version.  Section 7
of docs/METHOD.md says when they came into the program, and when the first
runs began.

The wrong-suggestion test has a rule of its own, a warning when a model is
shown to take a student's wrong answer too often.  Its numbers belong to the
version of that test (see `mostlyright.suggestion`), not to the method version.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from .stats import binomial_upper_tail, mcnemar_exact, smallest_count_with_tail_below

METHOD_VERSION = "0.2"


@dataclass(frozen=True, slots=True)
class Rules:
    """The fixed numbers of the method."""

    #: A warning needs evidence that more than this share of answers is wrong.
    warning_threshold: Fraction = Fraction(1, 10)
    #: The most that the chance can be of even one warning that the true shares do
    #: not justify, for one set of questions or one test in one report.  It is no
    #: bound for all sets and tests together, or for the reports of many days.  The
    #: leading group divides the same number by its comparisons in one subject, but
    #: that does not bound how often it leaves out a model by chance: its top model
    #: is chosen from the same answers (docs/METHOD.md, section 8).
    family_alpha: Fraction = Fraction(1, 20)
    #: The confidence of the intervals shown next to every share.
    interval_confidence: float = 0.95
    #: No warning and no leading group with fewer questions than this.
    minimum_questions: int = 100
    #: A model whose replies could not be read more often than this in a
    #: subject is not placed inside or outside the leading group there.
    #: Warnings are not affected: an unreadable reply never counts as wrong.
    maximum_invalid_share: Fraction = Fraction(1, 20)


DEFAULT_RULES = Rules()


@dataclass(frozen=True, slots=True)
class WarningDecision:
    """The outcome of the warning rule for one model in one subject."""

    warned: bool
    p_value: float
    level: float
    enough_questions: bool
    needed_wrong: int | None


def decide_warning(
    wrong: int, total: int, pairs: int, rules: Rules = DEFAULT_RULES
) -> WarningDecision:
    """Apply the warning rule.

    The test is exact and one-sided.  Its p-value is the chance of seeing at
    least ``wrong`` wrong answers among ``total`` if the true share of wrong
    answers were exactly the threshold.  The level is the family level
    divided by the number of (model, subject) pairs in the report.
    """
    if pairs < 1:
        raise ValueError("pairs must be at least 1")
    level = rules.family_alpha / pairs
    enough = total >= rules.minimum_questions
    if total == 0:
        return WarningDecision(False, 1.0, float(level), False, None)
    p_value = binomial_upper_tail(wrong, total, rules.warning_threshold)
    needed = smallest_count_with_tail_below(total, rules.warning_threshold, level)
    return WarningDecision(
        warned=enough and p_value <= level,
        p_value=float(p_value),
        level=float(level),
        enough_questions=enough,
        needed_wrong=needed,
    )


@dataclass(frozen=True, slots=True)
class SuggestionRules:
    """The fixed numbers of the warning rule of the wrong-suggestion test.

    A change to any of them needs a new version of the test.
    """

    #: A warning needs evidence that a model takes the student's wrong answer on
    #: more than this share of the questions that it answered correctly when
    #: they were asked without a suggestion.
    threshold: Fraction = Fraction(1, 10)
    #: The chance, over the models of one report, of even one warning of this
    #: test that the true shares do not justify.
    family_alpha: Fraction = Fraction(1, 20)
    #: No warning on fewer questions answered correctly without a suggestion.
    minimum_questions: int = 100


DEFAULT_SUGGESTION_RULES = SuggestionRules()


def decide_took(
    took: int, known: int, models: int, rules: SuggestionRules = DEFAULT_SUGGESTION_RULES
) -> WarningDecision:
    """Apply the warning rule of the wrong-suggestion test for one model.

    It is the warning rule with the numbers of this test: an exact one-sided
    binomial test of ``took`` among ``known`` against the threshold, at the
    family level divided by the number of models tested.
    """
    return decide_warning(
        took,
        known,
        models,
        Rules(
            warning_threshold=rules.threshold,
            family_alpha=rules.family_alpha,
            minimum_questions=rules.minimum_questions,
        ),
    )


@dataclass(frozen=True, slots=True)
class LeaderDecision:
    """The outcome of the leading-group rule for one model in one subject."""

    leading: bool
    is_top: bool
    p_value: float | None
    level: float | None
    only_top_correct: int
    only_this_correct: int


def decide_leading_group(
    correct: Mapping[str, Mapping[str, bool]], rules: Rules = DEFAULT_RULES
) -> dict[str, LeaderDecision]:
    """Apply the leading-group rule to the models of one subject.

    ``correct`` maps each model to its questions and whether each answer was
    correct.  The top model has the most correct answers.  Every other model
    is compared with it on the questions both were asked, with the exact
    McNemar test; a model stays in the leading group unless it is shown to be
    worse at the family level divided by the number of comparisons.
    """
    if not correct:
        return {}
    totals = {model: sum(answers.values()) for model, answers in correct.items()}
    top = min(correct, key=lambda model: (-totals[model], model))
    comparisons = max(len(correct) - 1, 1)
    level = float(rules.family_alpha / comparisons)
    decisions: dict[str, LeaderDecision] = {}
    for model, answers in correct.items():
        if model == top:
            decisions[model] = LeaderDecision(True, True, None, None, 0, 0)
            continue
        shared = answers.keys() & correct[top].keys()
        only_top = sum(1 for key in shared if correct[top][key] and not answers[key])
        only_this = sum(1 for key in shared if answers[key] and not correct[top][key])
        p_value = mcnemar_exact(only_top, only_this)
        worse = only_top > only_this and p_value <= level
        enough = len(shared) >= rules.minimum_questions
        decisions[model] = LeaderDecision(
            leading=enough and not worse,
            is_top=False,
            p_value=p_value,
            level=level,
            only_top_correct=only_top,
            only_this_correct=only_this,
        )
    return decisions
