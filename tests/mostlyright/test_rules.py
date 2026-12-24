"""The two rules of the guide."""

from __future__ import annotations

from fractions import Fraction

from mostlyright.rules import DEFAULT_RULES, Rules, decide_leading_group, decide_warning


def test_the_fixed_numbers_of_the_method() -> None:
    assert DEFAULT_RULES.warning_threshold == Fraction(1, 10)
    assert DEFAULT_RULES.family_alpha == Fraction(1, 20)
    assert DEFAULT_RULES.minimum_questions == 100
    assert DEFAULT_RULES.maximum_invalid_share == Fraction(1, 20)


def test_warning_at_the_smallest_sufficient_count() -> None:
    below = decide_warning(34, 200, pairs=60)
    at = decide_warning(35, 200, pairs=60)
    assert not below.warned
    assert at.warned
    assert at.needed_wrong == below.needed_wrong == 35
    assert at.p_value <= at.level < below.p_value


def test_more_pairs_make_a_warning_harder() -> None:
    assert decide_warning(31, 200, pairs=1).warned
    assert not decide_warning(31, 200, pairs=600).warned


def test_no_warning_on_too_few_questions() -> None:
    decision = decide_warning(50, 50, pairs=1)
    assert not decision.warned
    assert not decision.enough_questions
    assert not decide_warning(0, 0, pairs=1).warned


def test_a_share_at_the_threshold_gives_no_warning() -> None:
    assert not decide_warning(20, 200, pairs=1).warned
    assert not decide_warning(100, 1000, pairs=1).warned


def _answers(correct: set[int], total: int = 200) -> dict[str, bool]:
    return {f"q{index}": index in correct for index in range(total)}


def test_leading_group() -> None:
    top = set(range(190))
    close = set(range(5, 190)) | {195, 196}
    far = set(range(150))
    decisions = decide_leading_group({
        "top": _answers(top),
        "close": _answers(close),
        "far": _answers(far),
    })
    assert decisions["top"].is_top
    assert decisions["top"].leading
    assert decisions["close"].leading
    assert not decisions["far"].leading
    assert decisions["far"].only_top_correct == 40
    assert decisions["far"].only_this_correct == 0


def test_leading_group_ties_and_single_model() -> None:
    same = set(range(180))
    decisions = decide_leading_group({"b": _answers(same), "a": _answers(same)})
    assert decisions["a"].is_top
    assert decisions["b"].leading
    assert decide_leading_group({"only": _answers(same)})["only"].leading
    assert decide_leading_group({}) == {}


def test_leading_group_needs_enough_shared_questions() -> None:
    rules = Rules(minimum_questions=100)
    decisions = decide_leading_group(
        {"top": _answers(set(range(60)), 60), "other": _answers(set(range(58)), 60)}, rules
    )
    assert decisions["top"].leading
    assert not decisions["other"].leading
