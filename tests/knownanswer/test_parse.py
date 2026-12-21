"""The answer reader: notation, limits and hostile input."""

from __future__ import annotations

from fractions import Fraction

import pytest

from knownanswer.answers.expr import CTX, EvalError, TooComplex, evaluate
from knownanswer.answers.parse import ParseError, normalize, parse_expression, split_items


def value(text: str, **env: Fraction) -> Fraction | object:
    """Evaluate the first reading of a text."""
    reading = parse_expression(normalize(text), variables=tuple(env))[0]
    return evaluate(reading.node, env)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("7/3", Fraction(7, 3)),
        ("-(2 - 5)", Fraction(3)),
        ("2^3^2", Fraction(512)),
        ("2**3", Fraction(8)),
        ("(-8)^(1/3)", Fraction(-2)),
        ("4^(3/2)", Fraction(8)),
        ("3!", Fraction(6)),
        ("|3 - 5|", Fraction(2)),
        ("2|3 - 5|", Fraction(4)),
        ("1.25", Fraction(5, 4)),
        ("\\frac{1}{2} + \\frac{1}{3}", Fraction(5, 6)),
        ("\\sqrt{16}", Fraction(4)),
        ("\\sqrt[3]{27}", Fraction(3)),
        ("2\\cdot 3", Fraction(6)),
        ("½ + ¼", Fraction(3, 4)),
        ("2³", Fraction(8)),
        ("6 ÷ 4", Fraction(3, 2)),
        ("−5", Fraction(-5)),
    ],
)
def test_exact_values(text: str, expected: Fraction) -> None:
    assert value(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("pi", "3.14159265358979323846264338327950288419716939937510"),
        ("e^2", "7.38905609893065022723042746057500781318031557055185"),
        ("ln(2)", "0.693147180559945309417232121458176568075500134360255"),
        ("sin(pi/6)", "0.5"),
        ("\\sin^2\\left(\\frac{\\pi}{3}\\right)", "0.75"),
        ("√2", "1.41421356237309504880168872420969807856967187537694"),
        ("arctan(1)", "0.785398163397448309615660845819875721049292349843776"),
    ],
)
def test_values_to_forty_digits(text: str, expected: str) -> None:
    difference = abs(CTX.mpf(value(text)) - CTX.mpf(expected))
    assert difference < CTX.mpf(10) ** -45


def test_variables_and_implicit_multiplication() -> None:
    assert value("3x^2 + 2x", x=Fraction(2)) == 16
    assert value("2(x + 1)(x - 1)", x=Fraction(3)) == 16
    assert value("x y", x=Fraction(2), y=Fraction(5)) == 10


def test_two_readings_of_a_whole_number_before_a_fraction() -> None:
    readings = parse_expression(normalize("2\\frac{1}{3}"))
    assert [evaluate(reading.node) for reading in readings] == [Fraction(2, 3), Fraction(7, 3)]
    assert [reading.notes for reading in readings] == [(), ("mixed number",)]
    assert [evaluate(r.node) for r in parse_expression(normalize("-2\\frac{1}{3}"))] == [
        Fraction(-2, 3),
        Fraction(-7, 3),
    ]
    # The reference answers are read in one way only.
    strict = parse_expression(normalize("2\\frac{1}{3}"), strict=True)
    assert [evaluate(reading.node) for reading in strict] == [Fraction(2, 3)]
    # Only a fraction of two whole numbers after a whole number is a mixed number.
    assert len(parse_expression(normalize("2\\frac{\\pi}{3}"))) == 1
    assert len(parse_expression(normalize("x\\frac{1}{3}"), variables=("x",))) == 1
    assert len(parse_expression(normalize("2.5\\frac{1}{3}"))) == 1
    assert value("2½") == Fraction(5, 2)
    assert value("-1¾") == Fraction(-7, 4)


def test_two_readings_of_tight_multiplication() -> None:
    readings = parse_expression("1/2x", variables=("x",))
    values = {evaluate(reading.node, {"x": Fraction(4)}) for reading in readings}
    assert values == {Fraction(2), Fraction(1, 8)}


@pytest.mark.parametrize(
    "text",
    ["import os", "__import__('os')", "open('/etc/passwd')", "x.y", "lambda: 1", "exec"],
)
def test_names_that_are_not_mathematics_are_refused(text: str) -> None:
    with pytest.raises(ParseError):
        parse_expression(normalize(text))


@pytest.mark.parametrize("text", ["", "2 +", "(1 + 2", "1 2", "\\unknowncommand{3}", "2 ⊞ 3"])
def test_malformed_input_is_refused(text: str) -> None:
    with pytest.raises(ParseError):
        parse_expression(normalize(text))


@pytest.mark.parametrize("text", ["9^9^9", "10^(10^10)", "200!"])
def test_size_limits(text: str) -> None:
    with pytest.raises((TooComplex, ParseError)):
        value(text)


@pytest.mark.parametrize("text", ["1/0", "ln(-1)", "sqrt(-4)", "0^(-1)", "asin(2)"])
def test_undefined_values(text: str) -> None:
    with pytest.raises(EvalError):
        value(text)


def test_an_answer_that_is_too_long_is_refused() -> None:
    with pytest.raises(ParseError) as caught:
        normalize("1+" * 500 + "1")
    assert caught.value.reason == "too_long"


def test_items_are_split_at_the_top_level_only() -> None:
    assert split_items("(1, f(2, 3), 4)") == ["1", "f(2, 3)", "4"]
    assert split_items("1; 2; 3") == ["1", "2", "3"]
    assert split_items("1 and 2 or 3", words=True) == ["1", "2", "3"]
