"""The answer checker: what counts as correct, incorrect, declined and invalid."""

from __future__ import annotations

import pytest

from mostlyright.answers.check import (
    AnswerSpec,
    Outcome,
    browser_check,
    check_answer,
    extract_final_answer,
    sample_points,
)
from mostlyright.edition import load_edition

SEVEN_THIRDS = AnswerSpec("number", "7/3")
HALF_ROOT_THREE = AnswerSpec("number", "sqrt(3)/2", forbid=("sin", "cos", "tan"))
HALF_LOG_FIVE = AnswerSpec("number", "log(5)/2")
DERIVATIVE = AnswerSpec(
    "expression", "3*x**2*exp(3*x) + 2*x*exp(3*x)", variables=("x",), points_key="d"
)
PRIMITIVE = AnswerSpec(
    "antiderivative",
    "x**3/3 - 6*x - 6*log(x)",
    variables=("x",),
    integrand="x**2 - 6 - 6/x",
    points_key="p",
)
POINT = AnswerSpec("tuple", "(2, -1/3)", names=("x", "y"))
ROOTS = AnswerSpec("set", "-2, 1/2, 5")


@pytest.mark.parametrize(
    ("spec", "reply", "outcome", "reason"),
    [
        # the same number written in many ways
        (SEVEN_THIRDS, "ANSWER: 7/3", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: 14/6", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: \\frac{7}{3}", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: $\\dfrac{14}{6}$", "correct", "equal"),
        (SEVEN_THIRDS, "Some work.\n\n**Answer:** 7/3", "correct", "equal"),
        (SEVEN_THIRDS, "Final answer: 7/3.", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER:\n7/3", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: x = 7/3", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: 7/3 ≈ 2.33", "correct", "equal"),
        (SEVEN_THIRDS, "So the result is $\\boxed{\\frac{7}{3}}$.", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: 1/3\nOn reflection:\nANSWER: 7/3", "correct", "equal"),
        # wrong numbers
        (SEVEN_THIRDS, "ANSWER: 7/4", "incorrect", "different"),
        (SEVEN_THIRDS, "ANSWER: -7/3", "incorrect", "different"),
        (SEVEN_THIRDS, "ANSWER: 2.5", "incorrect", "different"),
        (SEVEN_THIRDS, "ANSWER: 2.34", "invalid", "not_exact"),
        (SEVEN_THIRDS, "ANSWER: 2.35", "incorrect", "different"),
        (SEVEN_THIRDS, "ANSWER: 2.3333333333333335", "invalid", "not_exact"),
        (SEVEN_THIRDS, "ANSWER: 2.3333333433333335", "incorrect", "different"),
        (SEVEN_THIRDS, "ANSWER: 7/3\nOn reflection:\nANSWER: 1/3", "incorrect", "different"),
        (SEVEN_THIRDS, "ANSWER: does not exist", "incorrect", "claims_no_value"),
        # a rounded decimal of the right value is not exact, and is not counted as wrong
        (SEVEN_THIRDS, "ANSWER: 2.33", "invalid", "not_exact"),
        (SEVEN_THIRDS, "ANSWER: 2.3333", "invalid", "not_exact"),
        # declined
        (SEVEN_THIRDS, "ANSWER: UNKNOWN", "declined", "declined"),
        (SEVEN_THIRDS, "I am not sure.\nANSWER: I don't know", "declined", "declined"),
        # no final answer, or one that cannot be read
        (SEVEN_THIRDS, "I think it is 7/3.", "invalid", "no_final_answer"),
        (SEVEN_THIRDS, "ANSWER:", "invalid", "no_final_answer"),
        (SEVEN_THIRDS, "ANSWER: see above", "invalid", "unreadable"),
        (SEVEN_THIRDS, "ANSWER: __import__('os').system('true')", "invalid", "unreadable"),
        (SEVEN_THIRDS, "ANSWER: 9^9^9^9", "invalid", "too_complex"),
        (SEVEN_THIRDS, "ANSWER: " + "1+" * 300 + "1", "invalid", "too_long"),
        # a value was asked for, not the question again
        (HALF_ROOT_THREE, "ANSWER: sin(pi/3)", "invalid", "not_evaluated"),
        (HALF_ROOT_THREE, "ANSWER: \\frac{\\sqrt{3}}{2}", "correct", "equal"),
        (HALF_ROOT_THREE, "ANSWER: √3/2", "correct", "equal"),
        (HALF_ROOT_THREE, "ANSWER: 0.866", "invalid", "not_exact"),
        (HALF_ROOT_THREE, "ANSWER: 1/2", "incorrect", "different"),
        # logarithms: ln, \ln and a bare log are all read
        (HALF_LOG_FIVE, "ANSWER: ln(5)/2", "correct", "equal"),
        (HALF_LOG_FIVE, "ANSWER: \\frac{\\ln 5}{2}", "correct", "equal"),
        (HALF_LOG_FIVE, "ANSWER: ln(sqrt(5))", "correct", "equal"),
        (HALF_LOG_FIVE, "ANSWER: log(5)/2", "correct", "equal"),
        (HALF_LOG_FIVE, "ANSWER: ln(5)", "incorrect", "different"),
        # expressions are compared as functions
        (DERIVATIVE, "ANSWER: (3x^2 + 2x)e^{3x}", "correct", "equal"),
        (DERIVATIVE, "ANSWER: x e^{3x} (3x + 2)", "correct", "equal"),
        (DERIVATIVE, "ANSWER: 3x^2e^3x + 2xe^3x", "correct", "equal"),
        (DERIVATIVE, "ANSWER: f'(x) = (3x^2+2x)e^{3x}", "correct", "equal"),
        (DERIVATIVE, "ANSWER: 3x^2 e^{3x}", "incorrect", "different"),
        (DERIVATIVE, "ANSWER: (3x^2 + 2x)e^{3x} + 1", "incorrect", "different"),
        # antiderivatives are checked by differentiating the answer
        (PRIMITIVE, "ANSWER: x^3/3 - 6x - 6 ln|x| + C", "correct", "equal"),
        (PRIMITIVE, "ANSWER: \\frac{x^3}{3} - 6x - 6\\ln|x| + C", "correct", "equal"),
        (PRIMITIVE, "ANSWER: x^3/3 - 6x - ln(x^6) + 5", "correct", "equal"),
        (PRIMITIVE, "ANSWER: x^3/3 - 6x + 6 ln|x| + C", "incorrect", "different"),
        (PRIMITIVE, "ANSWER: x^3/3 - 6x - 6/x", "incorrect", "different"),
        # ordered values
        (POINT, "ANSWER: (2, -1/3)", "correct", "equal"),
        (POINT, "ANSWER: x = 2, y = -1/3", "correct", "equal"),
        (POINT, "ANSWER: y = -1/3, x = 2", "correct", "equal"),
        (POINT, "ANSWER: (x, y) = (2, -1/3)", "correct", "equal"),
        (POINT, "ANSWER: (-1/3, 2)", "incorrect", "different"),
        # A different number of values than asked for is not read as an answer.
        (POINT, "ANSWER: (2, -1/3, 0)", "invalid", "unreadable"),
        (POINT, "ANSWER: 2", "invalid", "unreadable"),
        # sets of values, in any order
        (ROOTS, "ANSWER: 5, -2, 1/2", "correct", "equal"),
        (ROOTS, "ANSWER: {-2, 0.5, 5}", "correct", "equal"),
        (ROOTS, "ANSWER: x = -2, x = 1/2 or x = 5", "correct", "equal"),
        (ROOTS, "ANSWER: -2, 1/2", "incorrect", "different"),
        (ROOTS, "ANSWER: -2, 1/2, 5, 7", "incorrect", "different"),
    ],
)
def test_outcomes(spec: AnswerSpec, reply: str, outcome: str, reason: str) -> None:
    verdict = check_answer(reply, spec)
    assert (verdict.outcome.value, verdict.reason) == (outcome, reason), verdict.detail


TANGENT = AnswerSpec("expression", "x + 10", variables=("x",), names=("y",), points_key="t")
EIGENVALUES = AnswerSpec("set", "-3, -1")
SOLUTION = AnswerSpec("tuple", "(1/6, 7/4)", names=("x", "y"))
SINES = AnswerSpec("set", "sin(1), cos(1)")
ANGLES = AnswerSpec("set", "2, asin(1/3)")
CORNER = AnswerSpec("tuple", "(sin(1), 2)")


@pytest.mark.parametrize(
    ("spec", "reply", "outcome", "reason"),
    [
        # Mixed numbers.
        (SEVEN_THIRDS, "ANSWER: 2\\frac{1}{3}", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: 2 1/3", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: 2⅓", "correct", "equal"),
        (AnswerSpec("number", "2/3"), "ANSWER: 2\\frac{1}{3}", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: 2\\frac{2}{3}", "incorrect", "different"),
        # A decimal after the exact value only repeats it.
        (SEVEN_THIRDS, "ANSWER: 7/3 = 2.333", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: 7/3, approximately 2.33", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: 7/3 (exact)", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: 5/2 = 2.5", "incorrect", "different"),
        (SEVEN_THIRDS, "ANSWER: approximately 2.33", "invalid", "not_exact"),
        (HALF_ROOT_THREE, "ANSWER: sin(pi/3) = 0.866", "invalid", "not_evaluated"),
        (HALF_ROOT_THREE, "ANSWER: sin(pi/3) = 0.5", "incorrect", "different"),
        # The question repeated on the left of the equals sign.
        (SEVEN_THIRDS, "ANSWER: \\int_0^1 f(x)\\,dx = \\frac{7}{3}", "correct", "equal"),
        (SEVEN_THIRDS, "ANSWER: \\int_0^1 f(x)\\,dx = \\frac{3}{7}", "incorrect", "different"),
        # Several values where one was asked for.
        (SEVEN_THIRDS, "ANSWER: 7/3, 2", "invalid", "unreadable"),
        (SEVEN_THIRDS, "ANSWER: x = 7/3, y = 2", "invalid", "unreadable"),
        # A line written in another form than y = m x + b.
        (TANGENT, "ANSWER: y = x + 10", "correct", "equal"),
        (TANGENT, "ANSWER: y - 9 = 1(x + 1)", "correct", "equal"),
        (TANGENT, "ANSWER: x - y + 10 = 0", "correct", "equal"),
        (TANGENT, "ANSWER: The tangent line is y - 9 = x + 1", "correct", "equal"),
        (TANGENT, "ANSWER: y = x + 10, where m = 1 and b = 10", "correct", "equal"),
        (TANGENT, "ANSWER: y - 9 = 1(x + 2)", "incorrect", "different"),
        (TANGENT, "ANSWER: y^2 = x + 10", "invalid", "unreadable"),
        (TANGENT, "ANSWER: \\underbrace{y - 9}_{a} = x + 1", "invalid", "unreadable"),
        (TANGENT, "ANSWER: y = x + 10, m = 1, b = 10", "invalid", "unreadable"),
        # Lists of values.
        (SOLUTION, "ANSWER: x = 1/6 and y = 7/4", "correct", "equal"),
        (SOLUTION, "ANSWER: x = 1/6 y = 7/4", "correct", "equal"),
        (SOLUTION, "ANSWER: y = 7/4 and x = 1/6", "correct", "equal"),
        (SOLUTION, "ANSWER: (1/6, 1 3/4)", "correct", "equal"),
        (SOLUTION, "ANSWER: 1/6 7/4", "invalid", "unreadable"),
        (EIGENVALUES, "ANSWER: -3 and -1", "correct", "equal"),
        (EIGENVALUES, "ANSWER: -3 -1", "invalid", "unreadable"),
        (EIGENVALUES, "ANSWER: a = -3 b = -1", "invalid", "unreadable"),
        (EIGENVALUES, "ANSWER: -3 - 1", "incorrect", "different"),
        (EIGENVALUES, "ANSWER: -3", "incorrect", "different"),
        # A list may begin with a sine: the end of that name is not the word "in".
        (SINES, "ANSWER: sin(1), cos(1)", "correct", "equal"),
        (SINES, "ANSWER: sin (1) or cos (1)", "correct", "equal"),
        (SINES, "ANSWER: \\sin(1), \\cos(1)", "correct", "equal"),
        (SINES, "ANSWER: x in {sin(1), cos(1)}", "correct", "equal"),
        (SINES, "ANSWER: sin(2), cos(1)", "incorrect", "different"),
        (ANGLES, "ANSWER: arcsin(1/3), 2", "correct", "equal"),
        (CORNER, "ANSWER: sin(1), 2", "correct", "equal"),
        (CORNER, "ANSWER: x in (sin(1), 2)", "correct", "equal"),
        (CORNER, "ANSWER: x in(sin(1), 2)", "correct", "equal"),
        (CORNER, "ANSWER: x=(sin(1), 2)", "correct", "equal"),
    ],
)
def test_other_ways_of_writing(spec: AnswerSpec, reply: str, outcome: str, reason: str) -> None:
    verdict = check_answer(reply, spec)
    assert (verdict.outcome.value, verdict.reason) == (outcome, reason), verdict.detail


def _positive_points(key: str) -> int:
    points = sample_points(key, ("x",), lambda point: True)
    return sum(1 for point in points if point["x"] > 0)


def test_an_answer_undefined_on_part_of_the_domain_is_not_called_wrong() -> None:
    """sqrt(x)^4 equals x^2 where it has a value, and has none for negative x."""
    keys = [f"key {index}" for index in range(40)]
    enough = next(key for key in keys if _positive_points(key) >= 4)
    too_few = next(key for key in keys if _positive_points(key) < 4)
    spec = AnswerSpec("expression", "x**2", variables=("x",), points_key=enough)
    verdict = check_answer("ANSWER: sqrt(x)^4", spec)
    assert (verdict.outcome, verdict.reason) == (Outcome.INVALID, "partly_undefined")
    assert check_answer("ANSWER: x*|x|", spec).outcome is Outcome.INCORRECT
    assert check_answer("ANSWER: sqrt(-1 - x^2)", spec).outcome is Outcome.INCORRECT
    spec = AnswerSpec("expression", "x**2", variables=("x",), points_key=too_few)
    assert check_answer("ANSWER: sqrt(x)^4", spec).outcome is Outcome.INCORRECT


def test_reply_cut_off_is_not_a_wrong_answer() -> None:
    verdict = check_answer("Let me compute step by", SEVEN_THIRDS, stop_reason="max_tokens")
    assert (verdict.outcome, verdict.reason) == (Outcome.INVALID, "truncated")


@pytest.mark.parametrize(
    ("reply", "reference", "notes"),
    [
        ("First, a rough guess.\nAnswer: 5\nBut let me check this more carefully, since", "7", ()),
        ("The intermediate value is \\boxed{5}. Now the second step gives", "7", ("boxed",)),
        # The reply ends while its answer line is being written.
        ("Adding the two parts gives the sum.\nANSWER: 12", "127", ()),
    ],
    ids=["a first guess", "a box in the middle", "inside the answer line"],
)
def test_a_reply_cut_off_after_an_answer_line_or_a_box_is_judged_by_it(
    reply: str, reference: str, notes: tuple[str, ...]
) -> None:
    """The check of method 0.2: a reply counts as cut off only when it has neither of the two."""
    verdict = check_answer(reply, AnswerSpec("number", reference), stop_reason="max_tokens")
    assert (verdict.outcome, verdict.reason) == (Outcome.INCORRECT, "different")
    assert verdict.notes == notes


def test_reply_stopped_by_the_provider_is_declined() -> None:
    verdict = check_answer("", SEVEN_THIRDS, stop_reason="content_filter")
    assert (verdict.outcome, verdict.reason) == (Outcome.DECLINED, "provider_refusal")


def test_a_factorial_is_not_read_as_punctuation() -> None:
    assert check_answer("ANSWER: 3!", AnswerSpec("number", "6")).outcome is Outcome.CORRECT
    assert check_answer("ANSWER: 3!", AnswerSpec("number", "3")).outcome is Outcome.INCORRECT


def test_the_last_answer_line_is_used() -> None:
    found = extract_final_answer("ANSWER: 1\nmore work\nANSWER: 2")
    assert found is not None
    assert found[0] == "2"


def test_a_boxed_answer_is_noted() -> None:
    verdict = check_answer("Therefore $\\boxed{7/3}$", SEVEN_THIRDS)
    assert verdict.outcome is Outcome.CORRECT
    assert verdict.notes


@pytest.mark.parametrize(
    "arguments",
    [
        {"kind": "antiderivative", "reference": "x"},
        {"kind": "expression", "reference": "x"},
        {"kind": "essay", "reference": "x"},
    ],
)
def test_a_specification_must_be_complete(arguments: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        AnswerSpec(**arguments)


def test_a_page_gets_the_values_to_check_an_answer_in_the_browser() -> None:
    assert browser_check(AnswerSpec("number", "-57/8")) == {
        "kind": "number",
        "names": [],
        "values": [-7.125],
        "exact": ["-7.125"],
    }
    # A decimal is right only when it is exactly the answer: 1/3 has no such decimal, and
    # log(81)/log(3), computed in floating point, is still exactly 4.
    assert browser_check(SEVEN_THIRDS)["exact"] == [None]
    assert browser_check(AnswerSpec("number", "log(81)/log(3)"))["exact"] == ["4"]
    assert browser_check(HALF_ROOT_THREE)["forbid"] == ["sin", "cos", "tan"]
    point = browser_check(POINT)
    assert (point["kind"], point["names"], point["exact"]) == ("tuple", ["x", "y"], ["2", None])
    assert browser_check(ROOTS)["values"] == [-2.0, 0.5, 5.0]
    # A function is given by its values at the points where the checker compares it; an
    # antiderivative by its own values, so that the browser can leave out the constant.
    curve = browser_check(DERIVATIVE)
    assert curve["variables"] == ["x"] and len(curve["points"]) == len(curve["values"]) >= 4
    primitive = browser_check(PRIMITIVE)
    assert all(x > 0 for (x,) in primitive["points"])
    assert browser_check(AnswerSpec("number", "1/0")) is None


def test_every_question_of_the_pilot_edition_can_be_checked_in_the_browser() -> None:
    assert all(browser_check(question.spec()) for question in load_edition("pilot").questions)


def test_two_questions_of_the_second_edition_have_no_check_in_the_browser() -> None:
    """Antiderivatives with a logarithm: too few of their points lie where it has a value.

    The checker itself compares derivatives, which have a value at every point; the pages
    offer no box for a question without a check, and show no question of this edition.
    """
    questions = load_edition("second-2026-12").questions
    without = [question for question in questions if not browser_check(question.spec())]
    assert [question.id for question in without] == [
        "second-2026-12/integral_calc/antiderivative/036",
        "second-2026-12/integral_calc/antiderivative/048",
    ]
    for question in without:
        assert "log(x)" in question.answer
        for answer in (question.answer, question.answer.replace("log(x)", "ln|x|") + " + C"):
            assert check_answer(f"ANSWER: {answer}", question.spec()).outcome.value == "correct"
        wrong = question.answer.replace("log(x)", "2*log(x)")
        assert check_answer(f"ANSWER: {wrong}", question.spec()).outcome.value == "incorrect"
