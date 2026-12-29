"""Helpers shared by the question types of probability and statistics.

The reference of a question is computed exactly, by the formula of the course.  The second
computation counts outcomes, sums a distribution term by term, solves equations, integrates
with numbers of 40 digits, or goes through data that have the given means and spreads.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from fractions import Fraction
from itertools import combinations, pairwise
from typing import Any

import sympy as sp
from mpmath import mp

from ..base import Draft, Retry, VerificationError
from ..geometry.tools import exact, joined
from ..units.tools import agree, mpf

#: The largest numerator or denominator of an answer, and the largest number under a root.
_LARGEST_NUMBER, _LARGEST_ROOT = 999_999, 99_999

_FRACTION = re.compile(r"\\frac\{(\d+)\}\{(\d+)\}")
_DECIMAL = re.compile(r"(\d+(?:\.\d+)?)(%?)")
_WORDS = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
)

#: The probabilities of the values of a variable, and data as pairs of numbers.
Table = dict[Any, Fraction]
Points = Sequence[tuple[Any, Any]]


# --------------------------------------------------------------------------
# Text
# --------------------------------------------------------------------------


def word(count: int) -> str:
    """Return a small whole number in words."""
    return _WORDS[count]


def times(count: int) -> str:
    """Return how often something is done, in words: once, twice, three times."""
    return {1: "once", 2: "twice"}.get(count) or f"{word(count)} times"


def decimal(value: Fraction | int) -> str:
    """Return a number with a finite decimal expansion as text: 0.35.

    Raises:
        ValueError: the expansion does not end.
    """
    exactly = Fraction(value)
    for places in range(9):
        shifted = exactly * 10**places
        if shifted.denominator == 1:
            digits = str(abs(shifted.numerator)).rjust(places + 1, "0")
            text = f"{digits[:-places]}.{digits[-places:]}" if places else digits
            return f"-{text}" if exactly < 0 else text
    raise ValueError(f"{value} has no short decimal expansion")


def given(value: Any) -> str:
    """Return a number as a question shows it: a negative one between dollar signs."""
    text = decimal(value)
    return f"${text}$" if text.startswith("-") else text


def listed(values: Iterable[Any]) -> str:
    """Return numbers as a list in words: 3, 7 and 12."""
    return joined([given(value) for value in values])


def percent(share: Fraction) -> str:
    """Return a share as a percentage: 2.5%."""
    return f"{decimal(100 * share)}%"


def numbers_in(prompt: str) -> set[Fraction]:
    """Return the numbers that a question shows, without their signs."""
    found = {Fraction(int(top), int(bottom)) for top, bottom in _FRACTION.findall(prompt)}
    for digits, sign in _DECIMAL.findall(_FRACTION.sub(" ", prompt)):
        found.add(Fraction(digits) / (100 if sign else 1))
    return found


# --------------------------------------------------------------------------
# Drafts
# --------------------------------------------------------------------------


def settled(value: Any) -> Any:
    """Return an exact answer as a sympy number, or ask for new numbers if it is not a good one.

    Raises:
        Retry: the answer is zero, or one of its numbers has more digits than a student
            would write.
    """
    found = exact(value)
    if found == 0 or not found.is_real:
        raise Retry
    if any(max(abs(part.p), part.q) > _LARGEST_NUMBER for part in found.atoms(sp.Rational)):
        raise Retry
    for power in found.atoms(sp.Pow):
        if power.exp.is_Rational and not power.exp.is_Integer and power.base > _LARGEST_ROOT:
            raise Retry
    return found


def _new(prompt: str, answer: Any) -> None:
    """Ask for new numbers when the answer is only one of the numbers of the question."""
    if answer.is_Rational and Fraction(int(answer.p), int(answer.q)) in numbers_in(prompt):
        raise Retry


def number(prompt: str, answer: Any, verify: Callable[[], str]) -> Draft:
    """Return the draft of a question that asks for one exact number."""
    found = settled(answer)
    _new(prompt, found)
    return Draft(prompt, "number", found, verify)


def probability(prompt: str, answer: Any, verify: Callable[[], str]) -> Draft:
    """Return the draft of a question that asks for a probability: never 0 and never 1."""
    if not 0 < exact(answer) < 1:
        raise Retry
    return number(prompt, answer, verify)


def several(
    prompt: str,
    names: Sequence[str],
    answers: Sequence[Any],
    verify: Callable[[], str],
    *,
    repeats: bool = False,
    note: str = "",
) -> Draft:
    """Return the draft of a question that asks for several exact numbers in a given order.

    With ``repeats`` one of them may be a number of the question, such as a small count.
    A ``note`` says at the end what kind of numbers they are.
    """
    found = [settled(answer) for answer in answers]
    for value in found:
        if not repeats:
            _new(prompt, value)
    order = joined([f"${name}$" for name in names])
    prompt = f"{prompt} Give the values of {order} in this order{note}."
    return Draft(prompt, "tuple", found, verify, names=tuple(names))


# --------------------------------------------------------------------------
# Comparing the two ways
# --------------------------------------------------------------------------


def equal(first: Any, second: Any) -> None:
    """Require two rational numbers to be the same.

    Raises:
        VerificationError: they differ.
    """
    if exact(first) != exact(second):
        raise VerificationError(f"{first} and {second} differ")


def nearly(first: Any, second: Any) -> None:
    """Require two numbers to agree as closely as an integral or a long sum is known."""
    agree(first, second, 1e-20)


def holds(statement: bool, what: str) -> None:
    """Require a statement about an answer to be true.

    Raises:
        VerificationError: it is false.
    """
    if not statement:
        raise VerificationError(f"it is not true that {what}")


# --------------------------------------------------------------------------
# Counting outcomes and going through distributions
# --------------------------------------------------------------------------


def share(
    cases: Iterable[Any],
    good: Callable[[Any], bool],
    known: Callable[[Any], bool] = lambda case: True,
) -> Fraction:
    """Return the share of the good cases among equally likely ones of which something is known."""
    among = [case for case in cases if known(case)]
    return Fraction(sum(1 for case in among if good(case)), len(among))


def trials(chances: Iterable[Fraction]) -> list[Fraction]:
    """Return the probabilities of 0, 1, 2, ... successes, one independent trial after another."""
    found = [Fraction(1)]
    for chance in chances:
        missed = [value * (1 - chance) for value in found] + [Fraction(0)]
        made = [Fraction(0)] + [value * chance for value in found]
        found = [one + other for one, other in zip(missed, made, strict=True)]
    return found


def patterns(chances: Sequence[Fraction]) -> Table:
    """Return the probability of each pattern of independent events: (True, False, ...)."""
    found: Table = {(): Fraction(1)}
    for chance in chances:
        found = {
            (*pattern, happens): value * (chance if happens else 1 - chance)
            for pattern, value in found.items()
            for happens in (True, False)
        }
    return found


def total(table: Table, good: Callable[[Any], bool]) -> Fraction:
    """Return the probability of the values for which something holds."""
    return sum((chance for value, chance in table.items() if good(value)), Fraction(0))


def moments(table: Table) -> tuple[Fraction, Fraction]:
    """Return the mean and the variance of a variable, summed over its values."""
    holds(sum(table.values()) == 1, "the probabilities add up to 1")
    centre = sum((chance * value for value, chance in table.items()), Fraction(0))
    spread = sum((chance * (value - centre) ** 2 for value, chance in table.items()), Fraction(0))
    return centre, spread


def combined(first: Table, second: Table, rule: Callable[[Any, Any], Any]) -> Table:
    """Return the distribution of a function of two independent variables."""
    found: Table = {}
    for one, chance in first.items():
        for other, second_chance in second.items():
            value = rule(one, other)
            found[value] = found.get(value, Fraction(0)) + chance * second_chance
    return found


def copies(table: Table, count: int) -> Table:
    """Return the distribution of the total of independent copies of a variable."""
    found: Table = {Fraction(0): Fraction(1)}
    for _ in range(count):
        found = combined(found, table, lambda one, other: one + other)
    return found


def two_valued(mean: Any, variance: Any) -> Table:
    """Return a variable with two values that has a given mean and a given variance."""
    low, spread = Fraction(mean), Fraction(variance)
    return {low - 1: spread / (1 + spread), low + spread: 1 / (1 + spread)}


def evenly(values: Iterable[Any]) -> Table:
    """Return the distribution of a value that is drawn at random from a list."""
    found: Table = {}
    drawn = list(values)
    for value in drawn:
        found[value] = found.get(value, Fraction(0)) + Fraction(1, len(drawn))
    return found


def spread_of_count(chance: Fraction, count: int) -> Fraction:
    """Return the variance of a number of successes, summed over all its values."""
    good, bad = chance.numerator, chance.denominator - chance.numerator
    term, whole, first, second = bad**count, 0, 0, 0
    for k in range(count + 1):
        whole, first, second = whole + term, first + k * term, second + k * k * term
        term = term * (count - k) * good // ((k + 1) * bad)
    return Fraction(second, whole) - Fraction(first, whole) ** 2


def spread_of_mean(deviation: Any, count: int) -> Fraction:
    """Return the variance of the mean of independent values, each one deviation off its mean.

    A value lies above or below its mean by a fair coin, so the number of values above the
    mean is a number of heads, and the variance is summed over all numbers of heads.
    """
    # With k heads the mean of the values is off by (2k - n) / n deviations.
    return spread_of_count(Fraction(1, 2), count) * (2 * Fraction(deviation) / count) ** 2


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------


def average(values: Sequence[Any]) -> Fraction:
    """Return the mean of a list."""
    return Fraction(sum(values)) / len(values)


def squares(values: Sequence[Any]) -> Fraction:
    """Return the sum of the squared deviations from the mean."""
    centre = average(values)
    return sum(((value - centre) ** 2 for value in values), Fraction(0))


def products(points: Points) -> tuple[Fraction, Fraction, Fraction]:
    """Return the sums of the squares and of the products of the deviations: xx, yy and xy."""
    across, up = average([x for x, _ in points]), average([y for _, y in points])
    mixed = sum(((x - across) * (y - up) for x, y in points), Fraction(0))
    return squares([x for x, _ in points]), squares([y for _, y in points]), mixed


def by_pairs(points: Points) -> tuple[Any, Any, Any]:
    """Return the same three sums from the differences of all pairs of points, without a mean."""
    ways = [(q[0] - p[0], q[1] - p[1]) for p, q in combinations(points, 2)]
    sums = (sum(x * x for x, _ in ways), sum(y * y for _, y in ways), sum(x * y for x, y in ways))
    size = len(points)
    xx, yy, xy = (
        Fraction(found, size) if isinstance(found, int) else found / size for found in sums
    )
    return xx, yy, xy


def squares_by_pairs(values: Sequence[Any]) -> Any:
    """Return the sum of the squared deviations from the differences of all pairs."""
    return by_pairs([(value, 0) for value in values])[0]


def line(points: Points) -> tuple[Fraction, Fraction]:
    """Return the intercept and the slope of the least-squares line, by the usual formula."""
    xx, _, xy = products(points)
    slope = xy / xx
    return average([y for _, y in points]) - slope * average([x for x, _ in points]), slope


def line_by_equations(points: Points) -> tuple[Fraction, Fraction]:
    """Return the same line from the two equations for its least sum of squares."""
    size = Fraction(len(points))
    x, y = sum(p for p, _ in points), sum(q for _, q in points)
    xx, xy = sum(p * p for p, _ in points), sum(p * q for p, q in points)
    below = size * xx - x * x
    return (y * xx - x * xy) / below, (size * xy - x * y) / below


def three_points(xx: Any, yy: Any, xy: Any) -> list[tuple[Any, Any]]:
    """Return three points whose deviations have the given sums of squares and products."""
    long = mp.sqrt(mpf(xx))
    along = mpf(xy) / long
    away = mp.sqrt(mpf(yy) - along**2)
    first = [1 / mp.sqrt(2), -1 / mp.sqrt(2), mp.mpf(0)]
    second = [1 / mp.sqrt(6), 1 / mp.sqrt(6), -2 / mp.sqrt(6)]
    return [
        (long * one, along * one + away * other) for one, other in zip(first, second, strict=True)
    ]


def group_like(size: int, mean: Any, around: Any) -> list[Any]:
    """Return numbers with a given mean and a given sum of squared deviations from it."""
    off = mp.sqrt(mpf(around) / 2)
    return [mpf(mean) - off, mpf(mean) + off, *[mpf(mean)] * (size - 2)]


# --------------------------------------------------------------------------
# Integrals and series
# --------------------------------------------------------------------------


def integral(function: Callable[[Any], Any], *places: Any) -> Any:
    """Return an integral over neighbouring intervals."""
    ends = [mpf(place) for place in places]
    return mp.fsum(
        mp.quad(function, [one, other], method="gauss-legendre") for one, other in pairwise(ends)
    )


def to_far(function: Callable[[Any], Any], start: Any, scale: Any) -> Any:
    """Return the integral of a function that falls like exp(-x/scale), from start to infinity."""
    steps = (0, 6, 20, 60)
    return integral(function, *(mpf(start) + step * mpf(scale) for step in steps))


def between(coefficients: Sequence[Fraction], low: Any, high: Any, power: int = 0) -> Fraction:
    """Return the integral of a polynomial times a power of x, from its antiderivative.

    The coefficients start with the constant term.
    """
    found = Fraction(0)
    for k, coefficient in enumerate(coefficients):
        up = k + power + 1
        found += Fraction(coefficient) * (Fraction(high) ** up - Fraction(low) ** up) / up
    return found


def value_at(coefficients: Sequence[Fraction], x: Any) -> Any:
    """Return the value of a polynomial at a number of mpmath."""
    return mp.fsum(mpf(value) * x**k for k, value in enumerate(coefficients))


def endless(term: Callable[[int], Any], start: int = 0) -> Any:
    """Return the sum of a series whose terms fall at last like those of a geometric series."""
    found, small, k = mp.mpf(0), 0, start
    while small < 5:
        here = mpf(term(k))
        found += here
        small = small + 1 if abs(here) < mp.mpf(10) ** -34 else 0
        k += 1
    return found
