"""Statistics: the description of data, the line of best fit, estimates and tests."""

from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction
from itertools import combinations, product
from typing import Any

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import Draft, Retry, rational, statistics_template
from ..geometry.tools import drawn, joined
from ..units.tools import mpf
from .tools import (
    average,
    by_pairs,
    decimal,
    equal,
    given,
    group_like,
    holds,
    line,
    line_by_equations,
    listed,
    nearly,
    number,
    percent,
    products,
    several,
    spread_of_count,
    spread_of_mean,
    squares,
    squares_by_pairs,
    three_points,
    word,
)

SUBJECT = "statistics"


def _root(value: Any) -> Any:
    """Return the exact square root of a rational number."""
    return sp.sqrt(rational(Fraction(value)))


def _values(rng: Rng, count: int, low: int = 1, high: int = 30) -> list[int]:
    """Draw values that are not all equal, in the order in which a question gives them."""
    found = [rng.randint(low, high) for _ in range(count)]
    if len(set(found)) < max(2, count - 1):
        raise Retry
    return found


# --------------------------------------------------------------------------
# Means and medians
# --------------------------------------------------------------------------


def _mean_of_a_list(rng: Rng) -> Draft:
    """Given a list; asked: its mean: the sum over the number."""
    values = _values(rng, rng.randint(5, 8))
    answer = average(values)

    def verify() -> str:
        above = sum((v - answer for v in values if v > answer), Fraction(0))
        below = sum((answer - v for v in values if v < answer), Fraction(0))
        equal(above, below)
        return "the sum over the number against the balance of the distances above and below"

    return number(f"The values are {listed(values)}. What is their mean?", answer, verify)


def _median_of(values: Sequence[Any]) -> Fraction:
    """Return the median of a list: the middle value, or the mean of the two middle values."""
    ordered, size = sorted(values), len(values)
    return Fraction(ordered[(size - 1) // 2] + ordered[size // 2]) / 2


def _median_by_removal(values: Sequence[Any]) -> Fraction:
    """Return the same: the least and the greatest value go until one or two values are left."""
    left = list(values)
    while len(left) > 2:
        left.remove(min(left))
        left.remove(max(left))
    return average(left)


_MEDIAN = (
    "The median of an even number of values is the mean of the two middle values when the values "
    "are put in order."
)
_BY_REMOVAL = "the middle of the ordered list against removing the least and the greatest in turn"


def _median_of_a_list(rng: Rng) -> Draft:
    """Given a list with an even number of values; asked: the median: the mean of the middle two."""
    values = _values(rng, rng.choice((4, 6, 8)), 1, 40)
    answer = _median_of(values)
    if answer in values:
        raise Retry

    def verify() -> str:
        equal(answer, _median_by_removal(values))
        return _BY_REMOVAL

    prompt = f"The values are {listed(values)}. {_MEDIAN} What is their median?"
    return number(prompt, answer, verify)


def _counts(rng: Rng, kinds: int) -> tuple[list[int], list[int], list[int]]:
    """Draw some values, how often each occurs, and the whole list."""
    start = rng.randint(0, 3)
    values = list(range(start, start + kinds))
    counts = [rng.randint(2, 12) for _ in values]
    return (
        values,
        counts,
        [v for v, count in zip(values, counts, strict=True) for _ in range(count)],
    )


def _counted(rng: Rng, values: Sequence[int], counts: Sequence[int]) -> tuple[str, str]:
    """Return a text that gives how often each value occurs, and the noun of the values."""
    noun, where = rng.choice((("goals", "matches"), ("books", "children"), ("calls", "days")))
    rows = [f"{value} for {count} {where}" for value, count in zip(values, counts, strict=True)]
    text = (
        f"For each of {sum(counts)} {where} the number of {noun} is counted. This number is "
        f"{joined(rows)}."
    )
    return text, noun


def _mean_from_counts(rng: Rng) -> Draft:
    """Given how often each value occurs; asked: the mean: the sum of value times count over n."""
    values, counts, every = _counts(rng, rng.randint(3, 5))
    answer = Fraction(sum(v * n for v, n in zip(values, counts, strict=True)), sum(counts))
    text, noun = _counted(rng, values, counts)

    def verify() -> str:
        # The mean moves from value to value as the list is read.
        moving = Fraction(0)
        for k, value in enumerate(every, start=1):
            moving += (value - moving) / k
        equal(answer, moving)
        return "values times counts against the running mean of the whole list"

    return number(f"{text} What is the mean number of {noun}?", answer, verify)


def _missing_from_mean(rng: Rng) -> Draft:
    """Given a mean and all values but one; asked: this value: n m less the sum of the others."""
    values = _values(rng, rng.randint(5, 7), 1, 40)
    mean, known, hidden = average(values), values[:-1], values[-1]
    if mean.denominator not in {1, 2, 4, 5}:
        raise Retry
    answer = len(values) * mean - sum(known)

    def verify() -> str:
        equal(answer, hidden)
        equal(average([*known, answer]), mean)
        return "the total less the known values against the mean of the completed list"

    prompt = (
        f"The mean of {len(values)} values is {decimal(mean)}. All values but one are known: they "
        f"are {listed(known)}. What is the unknown value?"
    )
    return number(prompt, answer, verify)


def _mean_of_two_groups(rng: Rng) -> Draft:
    """Given the sizes and means of two groups; asked: the mean of all: a weighted mean."""
    m, n, first, second = (rng.randint(8, 30), rng.randint(8, 30), rng.randint(40, 90),
                           rng.randint(40, 90))  # fmt: skip
    if m == n or first == second:
        raise Retry
    answer = Fraction(m * first + n * second, m + n)

    def verify() -> str:
        equal(answer, average([first] * m + [second] * n))
        equal((answer - first) * m, (second - answer) * n)
        return "the weighted mean against the mean of a list with one value for each person"

    prompt = (
        f"In a test, {m} students of one class have a mean score of {first}, and {n} students of "
        f"another class have a mean score of {second}. What is the mean score of all these "
        "students together?"
    )
    return number(prompt, answer, verify)


def _weights(rng: Rng) -> list[int]:
    weights = [5 * rng.randint(2, 12) for _ in range(3)]
    if sum(weights) != 100 or len(set(weights)) == 1:
        raise Retry
    return weights


def _weighted_mean(rng: Rng) -> Draft:
    """Given three scores with weights; asked: the weighted mean: the sum of weight times score."""
    weights, scores = _weights(rng), [rng.randint(40, 98) for _ in range(3)]
    if len(set(scores)) < 3:
        raise Retry
    answer = Fraction(sum(w * s for w, s in zip(weights, scores, strict=True)), 100)

    def verify() -> str:
        equal(answer, average([s for w, s in zip(weights, scores, strict=True) for _ in range(w)]))
        return "weights times scores against the mean of a hundred scores"

    prompt = (
        "The final score of a course is the weighted mean of three scores: homework counts "
        f"{weights[0]}%, a project counts {weights[1]}%, and an exam counts {weights[2]}%. A "
        f"student has {scores[0]} for homework, {scores[1]} for the project and {scores[2]} for "
        "the exam. What is the final score of the student?"
    )
    return number(prompt, answer, verify)


def _needed_score(rng: Rng) -> Draft:
    """Given weights, two scores and the wanted weighted mean; asked: the third score."""
    weights, scores = _weights(rng), [rng.randint(40, 98) for _ in range(3)]
    final = Fraction(sum(w * s for w, s in zip(weights, scores, strict=True)), 100)
    answer = (100 * final - weights[0] * scores[0] - weights[1] * scores[1]) / weights[2]

    def verify() -> str:
        parts = zip(weights, (*scores[:2], answer), strict=True)
        equal(final, average([s for w, s in parts for _ in range(w)]))
        return "a linear equation against the mean of a hundred scores with the found one"

    prompt = (
        "The final score of a course is the weighted mean of three scores: homework counts "
        f"{weights[0]}%, a project counts {weights[1]}%, and an exam counts {weights[2]}%. A "
        f"student has {scores[0]} for homework and {scores[1]} for the project. Which score in the "
        f"exam gives this student a final score of {decimal(final)}?"
    )
    return number(prompt, answer, verify)


def _corrected_mean(rng: Rng) -> Draft:
    """Given a mean and a value that was written down wrongly; asked: the correct mean."""
    n, mean = rng.randint(8, 40), rng.randint(20, 60)
    wrong, right = rng.randint(10, 90), rng.randint(10, 90)
    if wrong == right:
        raise Retry
    answer = mean + Fraction(right - wrong, n)

    def verify() -> str:
        others = [Fraction(n * mean - wrong, n - 1)] * (n - 1)
        equal(average([*others, wrong]), mean)
        equal(answer, average([*others, right]))
        return "the change of the total over n against the means of two lists"

    prompt = (
        f"The mean of {n} values was calculated as {mean}. Later it was found that one value had "
        f"been entered as {wrong}, but its correct value is {right}. All other values were "
        "correct. What is the correct mean?"
    )
    return number(prompt, answer, verify)


def _size_of_a_group(rng: Rng) -> Draft:
    """Given two means, the mean of all and the size of one group; asked: the other size."""
    m, n = rng.randint(6, 40), rng.randint(6, 40)
    first, second = rng.randint(40, 90), rng.randint(40, 90)
    if m == n or first == second:
        raise Retry
    mean = Fraction(m * first + n * second, m + n)
    if mean.denominator not in {1, 2, 4, 5, 10}:
        raise Retry
    answer = m * (first - mean) / (mean - second)

    def verify() -> str:
        equal(answer, n)
        equal(average([first] * m + [second] * int(answer)), mean)
        return "a linear equation against the mean of a list with one value for each person"

    prompt = (
        f"In a test, the {m} students of class A have a mean score of {first}, and the students of "
        f"class B have a mean score of {second}. The mean score of all students of the two classes "
        f"together is {decimal(mean)}. How many students does class B have?"
    )
    return number(prompt, answer, verify)


def _values_before(rng: Rng) -> Draft:
    """Given a mean before and after one more value; asked: how many values there were."""
    n, mean = rng.randint(4, 40), rng.randint(10, 60)
    more = rng.randint(5, 99)
    after = Fraction(n * mean + more, n + 1)
    if more == mean or after.denominator not in {1, 2, 4, 5}:
        raise Retry
    answer = (more - after) / (after - mean)

    def verify() -> str:
        found = [k for k in range(1, 200) if average([mean] * k + [more]) == after]
        holds(found == [answer], "one number of values alone fits")
        return "a linear equation against a search of all numbers up to 200"

    prompt = (
        f"The mean of the values in a list is {mean}. After the value {more} is added to the list, "
        f"the mean is {decimal(after)}. How many values did the list have before?"
    )
    return number(prompt, answer, verify)


def _missing_from_median(rng: Rng) -> Draft:
    """Given a median and all values but one; asked: this value, which is one of the middle two."""
    known = sorted(rng.sample(range(1, 50), 5 if rng.chance(1, 2) else 7))
    half = len(known) // 2
    low, middle, high = known[half - 1], known[half], known[half + 1]
    if high - low < 5:
        raise Retry
    hidden = rng.randint(low + 1, high - 1)
    if hidden == middle:
        raise Retry
    median = Fraction(hidden + middle, 2)
    answer = 2 * median - middle

    def verify() -> str:
        tried = [Fraction(k, 2) for k in range(-100, 201)]
        found = [x for x in tried if _median_by_removal([*known, x]) == median]
        holds(found == [answer], "one value alone gives the median")
        return "an equation for the two middle values against a search of all halves to 100"

    prompt = (
        f"A list has the values {listed(rng.shuffled(known))}, and one more value $x$. The median "
        f"of all {len(known) + 1} values is {decimal(median)}. {_MEDIAN} What is the value of $x$?"
    )
    return number(prompt, answer, verify)


def _mean_and_median(rng: Rng) -> Draft:
    """Given how often each value occurs; asked: the mean and the median."""
    values = sorted(rng.sample(range(1, 16), 4))
    counts = [rng.randint(2, 9) for _ in values]
    every = [v for v, count in zip(values, counts, strict=True) for _ in range(count)]
    size = len(every)
    mean = Fraction(sum(v * n for v, n in zip(values, counts, strict=True)), size)
    median = _median_of(every)
    if median in values or mean == median:
        raise Retry  # the two middle values are different here

    def verify() -> str:
        equal(mean * size, sum(every))
        equal(median, _median_by_removal(every))
        return "values times counts and the middle place against the whole list, value by value"

    rows = joined([f"the value {v} occurs {n} times" for v, n in zip(values, counts, strict=True)])
    prompt = (
        f"In a list of {size} values, {rows}. {_MEDIAN} Let $m$ be the mean and $d$ the median of "
        "the list."
    )
    return several(prompt, ("m", "d"), (mean, median), verify)


@statistics_template(SUBJECT, "mean_and_median")
def mean_and_median(rng: Rng, level: int) -> Draft:
    """Means and medians of lists, of counted values, of groups and with weights."""
    return drawn(
        rng,
        {
            1: (_mean_of_a_list, _median_of_a_list, _mean_from_counts),
            2: (
                _missing_from_mean,
                _mean_of_two_groups,
                _weighted_mean,
                _needed_score,
                _corrected_mean,
            ),
            3: (_size_of_a_group, _values_before, _missing_from_median, _mean_and_median),
        }[level],
    )


# --------------------------------------------------------------------------
# Variances and standard deviations
# --------------------------------------------------------------------------

_SAMPLE = "sample variance (its divisor is the number of values minus 1)"
_POPULATION = "population variance (its divisor is the number of values)"
_SAMPLE_DEVIATION = (
    "sample standard deviation (the divisor of its variance is the number of values minus 1)"
)
_POPULATION_DEVIATION = (
    "population standard deviation (the divisor of its variance is the number of values)"
)
_PAIRWISE = "the squared deviations from the mean against the squared differences of all pairs"


def _spread_of_a_list(rng: Rng, asked: str, less: int, root: bool) -> Draft:
    """Return a question on the variance of a list, or on its root, with the divisor n - less."""
    values = _values(rng, rng.randint(4, 6), 1, 20)
    size = len(values)
    variance = squares(values) / (size - less)
    answer = _root(variance) if root else variance

    def verify() -> str:
        found = squares_by_pairs(values) / (size - less)
        equal(answer**2 if root else answer, found)
        return _PAIRWISE

    prompt = f"The $n = {size}$ values are {listed(values)}. What is their {asked}?"
    return number(prompt, answer, verify)


def _sample_variance(rng: Rng) -> Draft:
    """Given a list; asked: the sample variance: squared deviations over n - 1."""
    return _spread_of_a_list(rng, _SAMPLE, 1, False)


def _population_variance(rng: Rng) -> Draft:
    """Given a list; asked: the population variance: squared deviations over n."""
    return _spread_of_a_list(rng, _POPULATION, 0, False)


def _standard_deviation(rng: Rng) -> Draft:
    """Given a list; asked: a standard deviation: the root of the variance, with either divisor."""
    if rng.chance(1, 2):
        return _spread_of_a_list(rng, _SAMPLE_DEVIATION, 1, True)
    return _spread_of_a_list(rng, _POPULATION_DEVIATION, 0, True)


def _from_two_sums(rng: Rng) -> Draft:
    """Given n, the sum and the sum of squares; asked: a variance: (S2 - S1^2/n)/(n - 1)."""
    values = [rng.randint(1, 12) for _ in range(rng.randint(6, 12))]
    size, first, second = len(values), sum(values), sum(v * v for v in values)
    less = rng.below(2)
    answer = (second - Fraction(first * first, size)) / (size - less)
    if answer == 0:
        raise Retry

    def verify() -> str:
        equal(answer, squares_by_pairs(values) / (size - less))
        return "the formula with the two sums against the pairs of a list with these sums"

    prompt = (
        f"For $n = {size}$ values, the sum of the values is {first} and the sum of their squares "
        f"is {second}. What is the {_SAMPLE if less else _POPULATION} of the values?"
    )
    return number(prompt, answer, verify)


def _after_a_change(rng: Rng) -> Draft:
    """Given a variance, and new values b - a x; asked: the new deviation, or variance."""
    spread, a, b = rng.randint(2, 12), rng.randint(2, 6), rng.randint(1, 30)
    root = rng.chance(1, 2)
    answer = Fraction(a * spread if root else (a * spread) ** 2)

    def verify() -> str:
        found = squares_by_pairs([b - a * v for v in (-spread, spread, -spread, spread)]) / 4
        equal(answer**2 if root else answer, found)
        return "the rule for a linear change against a list of four values that is changed"

    start = f"standard deviation of {spread}" if not root else f"variance of {spread**2}"
    prompt = (
        f"The values $x$ of a population have a {start}. Each value $x$ is replaced by the new "
        f"value ${b} - {a} x$. What is the {'standard deviation' if root else 'variance'} of the "
        "new values?"
    )
    return number(prompt, answer, verify)


def _variance_from_counts(rng: Rng) -> Draft:
    """Given how often each value occurs; asked: the population variance: mean square less m^2."""
    values = sorted(rng.sample(range(0, 11), 3))
    counts = [rng.randint(1, 8) * 2 for _ in values]
    size = sum(counts)
    pairs = list(zip(values, counts, strict=True))
    mean = Fraction(sum(v * n for v, n in pairs), size)
    answer = Fraction(sum(v * v * n for v, n in pairs), size) - mean**2

    def verify() -> str:
        # Each pair of different values adds its squared difference, as often as it occurs.
        found = sum(m * n * (v - w) ** 2 for (v, m), (w, n) in combinations(pairs, 2))
        equal(answer, Fraction(found, size**2))
        return "the mean square less the square of the mean against the differences of all pairs"

    rows = joined([f"the value {v} occurs {n} times" for v, n in pairs])
    prompt = f"In a population of {size} values, {rows}. What is the {_POPULATION} of the values?"
    return number(prompt, answer, verify)


def _other_divisor(rng: Rng) -> Draft:
    """Given a variance with one divisor; asked: the one with the other: a factor n/(n - 1)."""
    size = rng.randint(4, 25)
    to_sample = rng.chance(1, 2)
    known = Fraction(rng.randint(2, 60) * (size - 1 if to_sample else size), rng.choice((1, 2, 4)))
    if known > 200:
        raise Retry
    factor = Fraction(size, size - 1)
    answer = known * factor if to_sample else known / factor

    def verify() -> str:
        # A list with one value away from all others; its scale is free.
        around = squares_by_pairs([1] + [0] * (size - 1))
        scale = known / (around / (size if to_sample else size - 1))
        equal(answer, scale * around / (size - 1 if to_sample else size))
        return "the factor between the divisors against both variances of one list"

    names = (_POPULATION, _SAMPLE) if to_sample else (_SAMPLE, _POPULATION)
    prompt = (
        f"The {names[0]} of $n = {size}$ values is {decimal(known)}. What is the {names[1]} of the "
        "same values?"
    )
    return number(prompt, answer, verify)


def _one_population(rng: Rng) -> Draft:
    """Given two groups with means and variances; asked: the variance of all: within and between."""
    m, n = 2 * rng.randint(2, 15), 2 * rng.randint(2, 15)
    first, second = rng.randint(5, 40), rng.randint(5, 40)
    one, other = rng.randint(1, 9), rng.randint(1, 9)
    if m == n or first == second or abs(first - second) > 15:
        raise Retry
    size = m + n
    answer = Fraction(m * one**2 + n * other**2, size)
    answer += Fraction(m * n * (first - second) ** 2, size**2)

    def verify() -> str:
        values = [first - one, first + one] * (m // 2) + [second - other, second + other] * (n // 2)
        equal(answer, Fraction(sum(v * v for v in values), size) - average(values) ** 2)
        return "the parts within and between the groups against a list of all the values"

    prompt = (
        f"One group of {m} values has a mean of {first} and a standard deviation of {one}. Another "
        f"group of {n} values has a mean of {second} and a standard deviation of {other}. Both "
        "standard deviations are population standard deviations (the divisor of the variance is "
        "the number of values in the group). The two groups are put together into one population "
        f"of {size} values. What is the {_POPULATION} of this population?"
    )
    return number(prompt, answer, verify)


def _one_more_value(rng: Rng) -> Draft:
    """Given n, mean and variance, and one more value; asked: the new variance."""
    values = _values(rng, rng.randint(4, 9), 1, 20)
    size, mean, more = len(values), average(values), rng.randint(1, 30)
    variance = squares(values) / size
    if mean.denominator > 2 or variance.denominator not in {1, 2, 4, 5} or more == mean:
        raise Retry
    # The sum of squares about the mean grows by n/(n + 1) times the squared distance.
    answer = (size * variance + Fraction(size, size + 1) * (more - mean) ** 2) / (size + 1)

    def verify() -> str:
        equal(answer, squares_by_pairs([*values, more]) / (size + 1))
        return "the change of the sum of squares against the pairs of a list with one value more"

    prompt = (
        f"A population of {size} values has a mean of {decimal(mean)} and a {_POPULATION} of "
        f"{decimal(variance)}. One more value, {more}, is added, so that there are {size + 1} "
        f"values. What is the {_POPULATION} of the new population?"
    )
    return number(prompt, answer, verify)


def _two_missing_values(rng: Rng) -> Draft:
    """Given mean, variance and all values but two; asked: both: a quadratic equation."""
    values = [rng.randint(1, 16) for _ in range(5)]
    known, (a, b) = values[:3], sorted(values[3:])
    mean, variance = average(values), squares(values) / 4
    if a == b or mean.denominator not in {1, 2, 5} or variance.denominator not in {1, 2, 5, 10}:
        raise Retry
    add = 5 * mean - sum(known)
    square = 4 * variance + 5 * mean**2 - sum(v * v for v in known)
    gap = _root(2 * square - add**2)
    found = ((rational(add) - gap) / 2, (rational(add) + gap) / 2)

    def verify() -> str:
        pairs = [
            (p, q)
            for p, q in combinations(range(-60, 80), 2)
            if p + q == add and p * p + q * q == square
        ]
        holds(pairs == [(a, b)] == [tuple(found)], "one pair of values alone fits")
        equal(squares_by_pairs([*known, *(Fraction(int(v)) for v in found)]) / 4, variance)
        return "a quadratic equation against a search of all pairs of whole numbers"

    prompt = (
        f"A sample has the $n = 5$ values {joined([*map(given, known), '$a$', '$b$'])}, where $a < "
        f"b$. Its mean is {decimal(mean)}, and its {_SAMPLE} is {decimal(variance)}."
    )
    return several(prompt, ("a", "b"), found, verify, repeats=True)


def _corrected_variance(rng: Rng) -> Draft:
    """Given mean and variance with a wrong value; asked: the correct variance."""
    values = _values(rng, rng.randint(5, 9), 2, 20)
    size, wrong, right = len(values), values[-1], rng.randint(1, 30)
    mean, variance = average(values), squares(values) / size
    if mean.denominator > 2 or variance.denominator not in {1, 2, 4, 5} or wrong == right:
        raise Retry
    second = size * (variance + mean**2) - wrong**2 + right**2
    answer = second / size - ((size * mean - wrong + right) / size) ** 2

    def verify() -> str:
        equal(answer, squares_by_pairs([*values[:-1], right]) / size)
        return "the corrected sums against the pairs of a corrected list"

    prompt = (
        f"For a population of {size} values, the mean was calculated as {decimal(mean)} and the "
        f"{_POPULATION} as {decimal(variance)}. Later it was found that one value had been entered "
        f"as {wrong}, but its correct value is {right}. All other values were correct. What is the "
        f"correct {_POPULATION}?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "variance_and_deviation")
def variance_and_deviation(rng: Rng, level: int) -> Draft:
    """Variances and standard deviations of lists, from sums, and after changes of the data."""
    return drawn(
        rng,
        {
            1: (_sample_variance, _population_variance, _standard_deviation),
            2: (_from_two_sums, _after_a_change, _variance_from_counts, _other_divisor),
            3: (_one_population, _one_more_value, _two_missing_values, _corrected_variance),
        }[level],
    )


# --------------------------------------------------------------------------
# Standard scores
# --------------------------------------------------------------------------

_SCORE = (
    "The standard score of a value is the number of standard deviations by which it lies above "
    "the mean; it is negative for a value below the mean."
)


def _through(first: tuple[Any, Any], second: tuple[Any, Any], x: Any) -> Fraction:
    """Return the height at x of the straight line through two points."""
    (a, p), (b, q) = first, second
    return Fraction(p) * (b - x) / Fraction(b - a) + Fraction(q) * (x - a) / Fraction(b - a)


def _scale(rng: Rng) -> tuple[int, int]:
    """Draw a mean and a standard deviation of some scores."""
    return rng.randint(40, 90), rng.randint(4, 16)


def _short(rng: Rng, low: int = -12, high: int = 12) -> Fraction:
    """Draw a standard score with one decimal place at most, not zero."""
    return Fraction(rng.nonzero(low, high), rng.choice((4, 5)))


def _score_of_a_value(rng: Rng) -> Draft:
    """Given mean, deviation and value; asked: the standard score: (x - m)/s."""
    mean, spread = _scale(rng)
    value = mean + rng.nonzero(-30, 30)
    answer = Fraction(value - mean, spread)
    if abs(answer) > 3:
        raise Retry

    def verify() -> str:
        # The line through the score 0 at the mean and the score 1 one deviation above it.
        equal(answer, _through((mean, 0), (mean + spread, 1), value))
        return "(x − m)/s against the line through the scores 0 and 1"

    prompt = (
        f"{_SCORE} The lengths of some rods, in centimetres, have a mean of {mean} and a standard "
        f"deviation of {spread}. What is the standard score of a length of {value} centimetres?"
    )
    return number(prompt, answer, verify)


def _value_of_a_score(rng: Rng) -> Draft:
    """Given mean, deviation and standard score; asked: the value: m + z s."""
    mean, spread = _scale(rng)
    z = _short(rng)
    answer = mean + z * spread
    if answer <= 0:
        raise Retry  # a rod has a length

    def verify() -> str:
        equal(answer, _through((0, mean), (1, mean + spread), z))
        return "m + z s against the line through the values with the scores 0 and 1"

    prompt = (
        f"{_SCORE} The lengths of some rods, in centimetres, have a mean of {mean} and a standard "
        f"deviation of {spread}. Which length, in centimetres, has a standard score of {given(z)}?"
    )
    return number(prompt, answer, verify)


def _deviation_from_a_score(rng: Rng) -> Draft:
    """Given a value, its score and the mean, or the deviation; asked: the other: (x - m)/z."""
    mean, spread = _scale(rng)
    z = _short(rng)
    value = mean + z * spread
    if value <= 1:
        raise Retry  # a rod has a length, and the words give it in the plural
    centre = rng.chance(1, 2)
    answer = value - z * spread if centre else (value - mean) / z

    def verify() -> str:
        known = [answer, spread] if centre else [mean, answer]
        equal(z, _through((known[0], 0), (known[0] + known[1], 1), value))
        return "a solved equation against the line through the scores 0 and 1"

    fact = f"standard deviation of {spread}" if centre else f"mean of {mean}"
    prompt = (
        f"{_SCORE} The lengths of some rods, in centimetres, have a {fact}. A length of "
        f"{decimal(value)} centimetres has a standard score of {given(z)}. What is the "
        f"{'mean' if centre else 'standard deviation'} of the lengths, in centimetres?"
    )
    return number(prompt, answer, verify)


def _two_subjects(rng: Rng) -> Draft:
    """Given two values on two scales; asked: by how much one score exceeds the other."""
    (m, s), (n, t) = _scale(rng), _scale(rng)
    first, second = m + rng.nonzero(-20, 25), n + rng.nonzero(-20, 25)
    one, other = Fraction(first - m, s), Fraction(second - n, t)
    if s == t or one <= other or max(abs(one), abs(other)) > 3:
        raise Retry
    answer = one - other

    def verify() -> str:
        # The value on the first scale that is worth as much as the one on the second scale.
        worth = _through((n, m), (n + t, m + s), second)
        equal(answer * s, first - worth)
        return "the difference of two scores against the second value moved to the first scale"

    prompt = (
        f"{_SCORE} The heights of some plants, in centimetres, have a mean of {m} and a standard "
        f"deviation of {s}; their weights, in grams, have a mean of {n} and a standard deviation "
        f"of {t}. One of the plants has a height of {first} centimetres and a weight of {second} "
        "grams. By how much is the standard score of its height greater than the standard score "
        "of its weight?"
    )
    return number(prompt, answer, verify)


def _new_scale(rng: Rng) -> Draft:
    """Given a value and a new mean and deviation; asked: the new value with the same score."""
    mean, spread = _scale(rng)
    new, wide = rng.choice((100, 200, 500)), rng.choice((15, 20, 50, 100))
    value = mean + rng.nonzero(-25, 25)
    z = Fraction(value - mean, spread)
    if abs(z) > 3:
        raise Retry
    answer = new + z * wide
    if answer <= 0:
        raise Retry

    def verify() -> str:
        equal(answer, _through((mean, new), (mean + spread, new + wide), value))
        return "the standard score used twice against the line from one scale to the other"

    prompt = (
        f"The readings of an instrument have a mean of {mean} and a standard deviation of "
        f"{spread}. They are changed to a new scale with a rule of the form $y = a x + b$ with $a "
        f"> 0$, so that the new readings have a mean of {new} and a standard deviation of {wide}. "
        f"What is the new reading for the old reading {value}?"
    )
    return number(prompt, answer, verify)


def _score_in_a_list(rng: Rng, less: int) -> Draft:
    values = _values(rng, rng.randint(4, 6), 1, 20)
    size, chosen = len(values), max(values)
    if values.count(chosen) > 1:
        raise Retry
    answer = rational(chosen - average(values)) / _root(squares(values) / (size - less))

    def verify() -> str:
        # The distance to the mean is the mean of the distances to all values.
        away = Fraction(sum(chosen - v for v in values), size)
        nearly(answer, mpf(away) / mp.sqrt(mpf(squares_by_pairs(values) / (size - less))))
        return "(x − m)/s against the distances of the value to all others and of all pairs"

    prompt = (
        f"{_SCORE} The $n = {size}$ values are {listed(values)}. What is the standard score of the "
        "greatest value, calculated with the mean and the "
        f"{_SAMPLE_DEVIATION if less else _POPULATION_DEVIATION} of these values?"
    )
    return number(prompt, answer, verify)


def _score_in_a_population(rng: Rng) -> Draft:
    """Given a list; asked: the score of its greatest value, with the divisor n."""
    return _score_in_a_list(rng, 0)


def _score_in_a_sample(rng: Rng) -> Draft:
    """Given a list; asked: the score of its greatest value, with the divisor n - 1."""
    return _score_in_a_list(rng, 1)


def _two_known_scores(rng: Rng) -> tuple[int, int, list[tuple[Fraction, Fraction]]]:
    mean, spread = _scale(rng)
    scores = sorted((_short(rng), _short(rng)))
    if scores[1] - scores[0] < 1 or mean + scores[0] * spread <= 1:
        raise Retry  # two scores far enough apart; a rod has a length, given in the plural
    return mean, spread, [(mean + z * spread, z) for z in scores]


def _mean_and_deviation(rng: Rng) -> Draft:
    """Given two values with their scores; asked: mean and deviation: two linear equations."""
    mean, spread, points = _two_known_scores(rng)
    (a, y), (b, z) = points
    deviation = (b - a) / (z - y)
    centre = a - y * deviation

    def verify() -> str:
        equal(centre, _through((y, a), (z, b), 0))
        equal(centre + deviation, _through((y, a), (z, b), 1))
        equal((centre, deviation) == (mean, spread), True)
        return "two linear equations against the values at the scores 0 and 1"

    prompt = (
        f"{_SCORE} Among some rods, a length of {decimal(a)} centimetres has a standard score of "
        f"{given(y)}, and a length of {decimal(b)} centimetres has a standard score of {given(z)}. "
        "Let $m$ be the mean and $s$ the standard deviation of the lengths of these rods, in "
        "centimetres."
    )
    return several(prompt, ("m", "s"), (centre, deviation), verify)


def _third_score(rng: Rng) -> Draft:
    """Given two values with their scores; asked: the score of a third value."""
    mean, spread, points = _two_known_scores(rng)
    value = mean + rng.nonzero(-25, 25)
    if value in {points[0][0], points[1][0]}:
        raise Retry
    (a, y), (b, z) = points
    deviation = (b - a) / (z - y)
    answer = (value - (a - y * deviation)) / deviation

    def verify() -> str:
        equal(answer, _through(points[0], points[1], value))
        equal(answer * spread, value - mean)
        return "the mean and the deviation found first against the line through both scores"

    prompt = (
        f"{_SCORE} Among some rods, a length of {decimal(a)} centimetres has a standard score of "
        f"{given(y)}, and a length of {decimal(b)} centimetres has a standard score of {given(z)}. "
        f"What is the standard score of a length of {value} centimetres?"
    )
    return number(prompt, answer, verify)


def _score_to_reach(rng: Rng) -> Draft:
    """Given two tests and the wanted mean score; asked: the second value."""
    (m, s), (n, t) = _scale(rng), _scale(rng)
    first = m + rng.nonzero(-12, 20)
    goal = _short(rng, 2, 8)
    if s == t:
        raise Retry
    answer = n + (2 * goal - Fraction(first - m, s)) * t
    if answer.denominator > 40 or answer <= 0:
        raise Retry

    def verify() -> str:
        scores = [_through((m, 0), (m + s, 1), first), _through((n, 0), (n + t, 1), answer)]
        equal(average(scores), goal)
        return "a solved equation against the mean of both standard scores"

    prompt = (
        f"{_SCORE} The heights of some plants, in centimetres, have a mean of {m} and a standard "
        f"deviation of {s}; their weights, in grams, have a mean of {n} and a standard deviation "
        f"of {t}. One of the plants has a height of {first} centimetres. For which weight of this "
        f"plant, in grams, is the mean of its two standard scores equal to {decimal(goal)}?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "standard_scores")
def standard_scores(rng: Rng, level: int) -> Draft:
    """Values measured in standard deviations from the mean, and back."""
    return drawn(
        rng,
        {
            1: (_score_of_a_value, _value_of_a_score, _deviation_from_a_score),
            2: (_two_subjects, _new_scale, _score_in_a_population),
            3: (_score_in_a_sample, _mean_and_deviation, _third_score, _score_to_reach),
        }[level],
    )


# --------------------------------------------------------------------------
# The rule of 68, 95 and 99.7 percent
# --------------------------------------------------------------------------

#: The shares within 1, 2 and 3 standard deviations of the mean, as the question gives them.
_WITHIN = {
    0: Fraction(0),
    1: Fraction(68, 100),
    2: Fraction(95, 100),
    3: Fraction(997, 1000),
}
#: The same rule as the shares, in parts of ten thousand, of the eight zones between the ends
#: m - 3s, m - 2s, ..., m + 3s: a symmetric distribution has the same on both sides.
_ZONES = (15, 235, 1350, 3400, 3400, 1350, 235, 15)
_RULE = (
    "Use this rule, with its three percentages taken as exact: 68%, 95% and 99.7% of the values "
    "lie within 1, 2 and 3 standard deviations of the mean, respectively."
)
_BY_ZONES = "halves of the three shares against the sum of the eight zones between the ends"


def _spread_out(rng: Rng) -> tuple[int, int, str]:
    """Draw the mean and the deviation of a symmetric distribution, and their text."""
    mean, spread = rng.randint(40, 200), rng.randint(3, 12)
    what = rng.choice((
        "The weights of the apples, in grams,",
        "The heights of the plants, in centimetres,",
        "The daily sales, in euros,",
        "The lengths of the rods, in millimetres,",
    ))
    text = (
        f"{what} have a continuous distribution that is symmetric about its mean of {mean}, with a "
        f"standard deviation of {spread}. {_RULE}"
    )
    return mean, spread, text


def _up_to(steps: int) -> Fraction:
    """Return the share of the values below the mean plus a number of deviations."""
    half = _WITHIN[abs(steps)] / 2
    return Fraction(1, 2) + (half if steps >= 0 else -half)


def _zones(low: int | None, high: int | None) -> Fraction:
    """Return the share between two ends, in deviations from the mean, zone by zone."""
    first = 0 if low is None else low + 4
    last = 8 if high is None else high + 4
    return Fraction(sum(_ZONES[first:last]), 10_000)


def _part(low: int | None, high: int | None) -> Fraction:
    """Return the share between two ends from halves of the three shares; None is an open end."""
    return (1 if high is None else _up_to(high)) - (0 if low is None else _up_to(low))


def _where(mean: int, spread: int, low: int | None, high: int | None) -> str:
    """Return the words for the values between two ends, in deviations from the mean."""
    if low is None:
        return f"less than {mean + (high or 0) * spread}"
    if high is None:
        return f"greater than {mean + low * spread}"
    return f"between {mean + low * spread} and {mean + high * spread}"


#: Ranges, in deviations from the mean: open on one side; from the mean; as wide on both sides;
#: with the mean inside, but not in the middle; on one side of the mean.
_TAILS = ((1, None), (2, None), (3, None), (None, -1), (None, -2), (None, -3))
_MORE = ((-1, None), (-2, None), (-3, None), (None, 1), (None, 2), (None, 3))
_HALVES = ((0, 1), (0, 2), (0, 3), (-1, 0), (-2, 0), (-3, 0))
_EVEN = ((-1, 1), (-2, 2), (-3, 3))
_UNEVEN = ((-1, 2), (-2, 1), (-1, 3), (-3, 1), (-2, 3), (-3, 2))
_ONE_SIDE = ((1, 2), (-2, -1), (1, 3), (-3, -1), (2, 3), (-3, -2))
_Range = tuple[int | None, int | None]


def _share_question(rng: Rng, ranges: Sequence[_Range], outside: Sequence[_Range] = ()) -> Draft:
    """Return a question on the share of the values in a range, or outside one."""
    mean, spread, text = _spread_out(rng)
    beyond = bool(outside) and rng.chance(1, 2)
    low, high = rng.choice(outside if beyond else ranges)
    answer = 1 - _part(low, high) if beyond else _part(low, high)

    def verify() -> str:
        equal(answer, _zones(None, low) + _zones(high, None) if beyond else _zones(low, high))
        return _BY_ZONES

    where = _where(mean, spread, low, high)
    if low is None or high is None:
        asked = f"are {where}"
    else:
        asked = f"do not lie {where}" if beyond else f"lie {where}"
    prompt = f"{text} What share of the values {asked}, as a number between 0 and 1?"
    return number(prompt, answer, verify)


def _count_question(rng: Rng, ranges: Sequence[_Range], beyond: bool = False) -> Draft:
    """Return a question on the expected number of values in a range, or outside one."""
    mean, spread, text = _spread_out(rng)
    low, high = rng.choice(ranges)
    size = 200 * rng.randint(1, 50)
    answer = size * (1 - _part(low, high) if beyond else _part(low, high))
    if answer.denominator != 1:
        raise Retry

    def verify() -> str:
        shares = _zones(None, low) + _zones(high, None) if beyond else _zones(low, high)
        equal(answer, size * shares)
        return _BY_ZONES

    where = _where(mean, spread, low, high)
    prompt = (
        f"{text} Of {size} values chosen at random from this distribution, what is the expected "
        f"number of values that are {'not ' if beyond else ''}{where}?"
    )
    return number(prompt, answer, verify)


def _one_end(rng: Rng) -> Draft:
    """Given the rule; asked: the share beyond one end, or from the mean to it: halves of shares."""
    return _share_question(rng, (*_TAILS, *_MORE, *_HALVES))


def _expected_near_the_mean(rng: Rng) -> Draft:
    """Given the rule and N values; asked: the expected number within or outside m ± k s."""
    return _count_question(rng, _EVEN, rng.chance(1, 2))


def _expected_from_the_mean(rng: Rng) -> Draft:
    """Given the rule and N values; asked: the number from the mean to one end: N/2 of a share."""
    return _count_question(rng, _HALVES)


def _expected_in_a_tail(rng: Rng) -> Draft:
    """Given the rule and N values; asked: the expected number in a tail: N times a share."""
    return _count_question(rng, _TAILS)


def _two_ends(rng: Rng) -> Draft:
    """Given the rule; asked: the share in or outside an uneven range: sums of halves."""
    ranges = (*_UNEVEN, *_ONE_SIDE)
    return _share_question(rng, ranges, ranges)


def _expected_on_one_side(rng: Rng) -> Draft:
    """Given the rule and N values; asked: the number from m + i s to m + j s: a difference."""
    return _count_question(rng, _ONE_SIDE)


def _expected_outside(rng: Rng) -> Draft:
    """Given the rule and N values; asked: the number outside m - i s to m + j s: two tails."""
    return _count_question(rng, _UNEVEN, beyond=True)


def _expected_in_a_range(rng: Rng) -> Draft:
    """Given the rule and N values; asked: the expected number in an uneven range."""
    return _count_question(rng, _UNEVEN)


def _tail_of_a_tail(rng: Rng) -> Draft:
    """Given that a value lies above one end; asked: it lies above a further end: a quotient."""
    mean, spread, text = _spread_out(rng)
    i, j = rng.choice(((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3), (-1, 1), (-1, 2), (-2, 1)))
    answer = (1 - _up_to(j)) / (1 - _up_to(i))
    side = rng.choice((-1, 1))

    def verify() -> str:
        equal(answer, _zones(j, None) / _zones(i, None))
        return "a quotient of two tails from halves of the shares against the sums of zones"

    than = "greater" if side > 0 else "less"
    prompt = (
        f"{text} One value is chosen at random. Given that it is {than} than "
        f"{mean + side * i * spread}, what is the probability, as a number between 0 and 1, that "
        f"it is {than} than {mean + side * j * spread}?"
    )
    return number(prompt, answer, verify)


def _from_two_tails(rng: Rng) -> Draft:
    """Given the shares below two values; asked: mean and deviation: the ends of the rule."""
    mean, spread = rng.randint(40, 200), rng.randint(3, 12)
    i, j = sorted(rng.sample((-3, -2, -1, 1, 2, 3), 2))
    if i == -j:
        raise Retry
    a, b = mean + i * spread, mean + j * spread
    deviation = Fraction(b - a, j - i)
    centre = a - i * deviation
    shares = (_up_to(i), _up_to(j))

    def verify() -> str:
        # The only two ends, in whole deviations, that leave these shares below them.
        ends = [[k for k in range(-3, 4) if _zones(None, k) == share] for share in shares]
        holds(ends == [[i], [j]], "one end alone has each share")
        equal(centre + i * deviation, a)
        equal(centre + j * deviation, b)
        return "two linear equations against the zones that leave these shares below the values"

    prompt = (
        "The values of a population have a continuous distribution that is symmetric about its "
        f"mean. {_RULE} By this rule, {percent(shares[0])} of the values are less than {a}, and "
        f"{percent(shares[1])} of the values are less than {b}. Each of the numbers {a} and {b} "
        "differs from the mean by 1, 2 or 3 standard deviations. Let $m$ be the mean and $s$ the "
        "standard deviation."
    )
    return several(prompt, ("m", "s"), (centre, deviation), verify)


def _two_values_in_a_tail(rng: Rng) -> Draft:
    """Given the rule; asked: two independent values, both, one or none above an end."""
    mean, spread, text = _spread_out(rng)
    k = rng.choice((-2, -1, 1, 2))
    tail = 1 - _up_to(k)
    words, answer = rng.choice((
        ("both are", tail**2),
        ("at least one of them is", 1 - (1 - tail) ** 2),
        ("exactly one of them is", 2 * tail * (1 - tail)),
    ))

    def verify() -> str:
        above, below = _zones(k, None), _zones(None, k)
        equal(above + below, 1)
        two, one = above * above, above * below + below * above
        wanted = {"both are": two, "exactly one of them is": one}
        equal(answer, wanted.get(words, two + one))
        return "a square of a tail against the sum over the cases for the two values, by zones"

    prompt = (
        f"{text} Two values are chosen at random and independently of each other. What is the "
        f"probability, as a number between 0 and 1, that {words} greater than {mean + k * spread}?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "empirical_rule")
def empirical_rule(rng: Rng, level: int) -> Draft:
    """Shares and expected counts from the rule of 68, 95 and 99.7 percent."""
    return drawn(
        rng,
        {
            1: (
                _one_end,
                _expected_near_the_mean,
                _expected_from_the_mean,
                _expected_in_a_tail,
            ),
            2: (_two_ends, _expected_on_one_side, _expected_outside),
            3: (_expected_in_a_range, _tail_of_a_tail, _from_two_tails, _two_values_in_a_tail),
        }[level],
    )


# --------------------------------------------------------------------------
# Lines of best fit
# --------------------------------------------------------------------------

_LINE = (
    "Let $y = a + b x$ be the least-squares line, for which the sum of the squares of the "
    "vertical distances of the points from the line is as small as possible."
)
_NORMAL = "the slope from sums of deviations against the two equations for the least sum of squares"
_SUMS = (
    "$S_{xx} = \\sum (x_i - \\bar{x})^2$",
    "$S_{yy} = \\sum (y_i - \\bar{y})^2$",
    "$S_{xy} = \\sum (x_i - \\bar{x})(y_i - \\bar{y})$",
)
_BY_POINTS = "the formula with the three sums against three points that have these sums"


def _points(rng: Rng, low: int = 4, high: int = 6) -> list[tuple[int, int]]:
    """Draw points with different values of x, not on one line, and with a slope."""
    size = rng.randint(low, high)
    xs = sorted(rng.sample(range(0, size + 3), size))
    slope, start = rng.choice((-3, -2, -1, 1, 2, 3)), rng.randint(2, 6)
    lift = max(0, -slope * xs[-1])
    points = [(x, max(0, start + lift + slope * x + rng.randint(-2, 2))) for x in xs]
    xx, yy, xy = products(points)
    if xy == 0 or xx * yy == xy**2 or line(points)[1].denominator > 200:
        raise Retry
    return points


def _named(points: Sequence[tuple[int, int]]) -> str:
    return f"The data are the points {joined([f'$({x}, {y})$' for x, y in points])}."


def _agree_on_line(points: Sequence[tuple[int, int]], a: Any, b: Any) -> None:
    """Require a line to be the least-squares line by the two equations that define it."""
    first, second = line_by_equations(points)
    equal(a, first)
    equal(b, second)
    off = [y - a - b * x for x, y in points]
    equal(sum(off), 0)
    equal(sum(x * rest for (x, _), rest in zip(points, off, strict=True)), 0)


def _slope_of_points(rng: Rng) -> Draft:
    """Given four points; asked: the slope: S_xy/S_xx."""
    points = _points(rng, 4, 4)
    a, answer = line(points)

    def verify() -> str:
        _agree_on_line(points, a, answer)
        return _NORMAL

    return number(f"{_named(points)} {_LINE} What is the slope $b$?", answer, verify)


def _three_sums(rng: Rng) -> tuple[int, int, int]:
    """Draw the sums of squares and products of the deviations of some data."""
    xx, yy, xy = rng.randint(10, 80), rng.randint(20, 300), rng.nonzero(-120, 120)
    if not Fraction(1, 5) < Fraction(xy * xy, xx * yy) < Fraction(49, 50):
        raise Retry
    return xx, yy, xy


def _slope_from_sums(rng: Rng) -> Draft:
    """Given S_xx and S_xy; asked: the slope: S_xy/S_xx."""
    xx, yy, xy = _three_sums(rng)
    answer = Fraction(xy, xx)
    if answer.denominator == 1:
        raise Retry

    def verify() -> str:
        found = three_points(xx, yy, xy)
        (p, q), (r, s), (t, u) = found
        # The slope is a mean of the slopes between pairs, with the squares of x as weights.
        ways = [(r - p, s - q), (t - p, u - q), (t - r, u - s)]
        weight = mp.fsum(x * x for x, _ in ways)
        nearly(answer, mp.fsum(x * x * (y / x) for x, y in ways) / weight)
        return "the quotient of two sums against the slopes between three points with these sums"

    prompt = (
        f"Some points $(x_i, y_i)$ have means $\\bar{{x}}$ and $\\bar{{y}}$. The sums {_SUMS[0]} "
        f"and {_SUMS[2]}, taken over all points, are $S_{{xx}} = {xx}$ and $S_{{xy}} = {xy}$. "
        f"{_LINE} What is the slope $b$?"
    )
    return number(prompt, answer, verify)


def _from_slope_and_means(rng: Rng) -> Draft:
    """Given the slope and both means; asked: the intercept, or a predicted value."""
    slope = Fraction(rng.nonzero(-20, 20), rng.choice((4, 5, 10)))
    across, up = rng.randint(2, 20), rng.randint(10, 60)
    at = rng.randint(1, 30)
    whole = rng.chance(1, 2)
    if slope.denominator == 1 or at == across:
        raise Retry
    answer = up - slope * across + (0 if whole else slope * at)

    def verify() -> str:
        # Two points around the means, one on each side, on a line with this slope.
        points = [(across - 1, up - slope), (across + 1, up + slope)]
        a, b = line_by_equations(points)
        equal(b, slope)
        equal(answer, a if whole else a + b * at)
        return "the line through the point of the means against the line of two points around it"

    asked = (
        "What is the intercept $a$?"
        if whole
        else f"Which value of $y$ does the line predict for $x = {at}$?"
    )
    prompt = (
        f"For some data the mean of the values $x$ is {across} and the mean of the values $y$ is "
        f"{up}. {_LINE} Its slope is $b = {decimal(slope)}$. {asked}"
    )
    return number(prompt, answer, verify)


def _whole_line(rng: Rng) -> Draft:
    """Given 4 or 5 points; asked: intercept and slope of the least-squares line."""
    points = _points(rng, 4, 5)
    a, b = line(points)

    def verify() -> str:
        _agree_on_line(points, a, b)
        return _NORMAL

    return several(f"{_named(points)} {_LINE}", ("a", "b"), (a, b), verify, repeats=True)


def _prediction(rng: Rng) -> Draft:
    """Given 4 or 5 points; asked: the predicted value at a new x: a + b x."""
    points = _points(rng, 4, 5)
    a, b = line(points)
    at = rng.randint(0, 12)
    if at in {x for x, _ in points}:
        raise Retry
    answer = a + b * at

    def verify() -> str:
        _agree_on_line(points, a, b)
        first, second = line_by_equations(points)
        equal(answer, first + second * at)
        return _NORMAL

    prompt = f"{_named(points)} {_LINE} Which value of $y$ does this line predict for $x = {at}$?"
    return number(prompt, answer, verify)


def _one_residual(rng: Rng) -> Draft:
    """Given 4 or 5 points; asked: the residual of one of them: y - (a + b x)."""
    points = _points(rng, 4, 5)
    a, b = line(points)
    x, y = rng.choice(points)
    answer = y - a - b * x

    def verify() -> str:
        first, second = line_by_equations(points)
        off = [q - first - second * p for p, q in points]
        equal(answer, -sum(rest for (p, _), rest in zip(points, off, strict=True) if p != x))
        return "the residual itself against the sum of all others, which is its opposite"

    prompt = (
        f"{_named(points)} {_LINE} The residual of a point is its value $y$ minus the value that "
        f"the line predicts for its $x$. What is the residual of the point $({x}, {y})$?"
    )
    return number(prompt, answer, verify)


def _line_from_raw_sums(rng: Rng) -> Draft:
    """Given n and the four sums; asked: intercept and slope: the two normal equations."""
    points = _points(rng, 5, 6)
    x, y = sum(p for p, _ in points), sum(q for _, q in points)
    xx, xy = sum(p * p for p, _ in points), sum(p * q for p, q in points)
    a, b = line_by_equations(points)

    def verify() -> str:
        found = line(points)
        equal(a, found[0])
        equal(b, found[1])
        return "the two equations for the least sum of squares against a list with these sums"

    prompt = (
        f"For {len(points)} points $(x_i, y_i)$ the sums over all points are $\\sum x_i = {x}$, "
        f"$\\sum y_i = {y}$, $\\sum x_i^2 = {xx}$ and $\\sum x_i y_i = {xy}$. {_LINE}"
    )
    return several(prompt, ("a", "b"), (a, b), verify, repeats=True)


def _squared_residuals(rng: Rng) -> Draft:
    """Given 4 or 5 points; asked: the sum of the squared residuals: S_yy - S_xy^2/S_xx."""
    points = _points(rng, 4, 5)
    xx, yy, xy = products(points)
    answer = yy - xy**2 / xx

    def verify() -> str:
        a, b = line_by_equations(points)
        equal(answer, sum((y - a - b * x) ** 2 for x, y in points))
        return "the formula with the three sums against the residuals, one after another"

    prompt = (
        f"{_named(points)} {_LINE} The residual of a point is its value $y$ minus the value that "
        "the line predicts for its $x$. What is the sum of the squares of all residuals?"
    )
    return number(prompt, answer, verify)


def _residuals_from_sums(rng: Rng) -> Draft:
    """Given S_xx, S_yy, S_xy; asked: the sum of the squared residuals: S_yy - S_xy^2/S_xx."""
    xx, yy, xy = _three_sums(rng)
    answer = yy - Fraction(xy * xy, xx)

    def verify() -> str:
        points = three_points(xx, yy, xy)
        a, b = line_by_equations([(x, y) for x, y in points])
        nearly(answer, mp.fsum((y - a - b * x) ** 2 for x, y in points))
        return _BY_POINTS

    prompt = (
        f"Some points $(x_i, y_i)$ have means $\\bar{{x}}$ and $\\bar{{y}}$. The sums {_SUMS[0]}, "
        f"{_SUMS[1]} and {_SUMS[2]}, taken over all points, are $S_{{xx}} = {xx}$, $S_{{yy}} = "
        f"{yy}$ and $S_{{xy}} = {xy}$. {_LINE} The residual of a point is its value $y$ minus the "
        "value that the line predicts for its $x$. What is the sum of the squares of all "
        "residuals?"
    )
    return number(prompt, answer, verify)


def _point_from_slope(rng: Rng) -> Draft:
    """Given the slope and all points but one height; asked: this height: a linear equation."""
    points = _points(rng, 4, 5)
    k = rng.below(len(points))
    slope, size = line(points)[1], len(points)
    middle = Fraction(sum(x for x, _ in points), size)
    if points[k][0] == middle or slope.denominator > 40:
        raise Retry
    # The slope is a sum of (x - mean of x) y over S_xx, so it is linear in the height.
    xx = products(points)[0]
    others = sum((x - middle) * y for i, (x, y) in enumerate(points) if i != k)
    answer = (slope * xx - others) / (points[k][0] - middle)

    def verify() -> str:
        full = [(x, answer if i == k else Fraction(y)) for i, (x, y) in enumerate(points)]
        equal(line_by_equations(full)[1], slope)
        return "a linear equation for the height against the line of the completed points"

    named = joined([f"$({x}, {'k' if i == k else y})$" for i, (x, y) in enumerate(points)])
    text = f"b = \\frac{{{abs(slope.numerator)}}}{{{slope.denominator}}}"
    if slope.denominator == 1:
        text = f"b = {abs(slope.numerator)}"
    if slope < 0:
        text = text.replace("= ", "= -")
    prompt = (
        f"The data are the points {named}, where $k$ is an unknown number. {_LINE} Its slope is "
        f"${text}$. What is the value of $k$?"
    )
    return number(prompt, answer, verify)


def _line_in_new_units(rng: Rng) -> Draft:
    """Given a line and new units u = p x + q, v = r y; asked: the new line."""
    a, b = rng.randint(1, 20), Fraction(rng.nonzero(-12, 12), 2)
    p, q, r = rng.randint(2, 5), rng.nonzero(-9, 9), rng.randint(2, 6)
    slope = r * b / p
    start = r * a - slope * q

    def verify() -> str:
        points = [(x, a + b * x + off) for x, off in ((0, 1), (1, -1), (2, -1), (3, 1))]
        equal(line(points)[1], b)
        found = line_by_equations([(p * x + q, r * y) for x, y in points])
        equal(start, found[0])
        equal(slope, found[1])
        return "the line written in the new units against the line of four changed points"

    sign = "-" if b < 0 else "+"
    factor = "" if abs(b) == 1 else f"{decimal(abs(b))} "
    prompt = (
        "For some points $(x_i, y_i)$ the least-squares line, for which the sum of the squares of "
        f"the vertical distances is as small as possible, is $y = {a} {sign} {factor}x$. Each "
        f"$x_i$ is replaced by $u_i = {p} x_i {'-' if q < 0 else '+'} {abs(q)}$, and each $y_i$ by "
        f"$v_i = {r} y_i$. The least-squares line of the new points $(u_i, v_i)$ is $v = c + d u$."
    )
    return several(prompt, ("c", "d"), (start, slope), verify, repeats=True)


@statistics_template(SUBJECT, "lines_of_best_fit")
def lines_of_best_fit(rng: Rng, level: int) -> Draft:
    """The least-squares line of a few points: its slope, its predictions and its residuals."""
    return drawn(
        rng,
        {
            1: (_slope_of_points, _slope_from_sums, _from_slope_and_means),
            2: (_whole_line, _prediction, _one_residual, _line_from_raw_sums),
            3: (_squared_residuals, _residuals_from_sums, _point_from_slope, _line_in_new_units),
        }[level],
    )


# --------------------------------------------------------------------------
# Correlation
# --------------------------------------------------------------------------

_R = "the correlation coefficient $r$ (Pearson)"
_COSINE = "S_xy over the root of S_xx S_yy against the differences of all pairs of points"


def _r_from(xx: Any, yy: Any, xy: Any) -> Any:
    return rational(Fraction(xy)) / _root(Fraction(xx) * Fraction(yy))


def _r_by_pairs(points: Sequence[tuple[Any, Any]]) -> Any:
    xx, yy, xy = by_pairs(points)
    return mpf(xy) / mp.sqrt(mpf(xx) * mpf(yy))


def _r_from_sums(rng: Rng) -> Draft:
    """Given S_xx, S_yy, S_xy; asked: r = S_xy/sqrt(S_xx S_yy)."""
    xx, yy, xy = _three_sums(rng)
    answer = _r_from(xx, yy, xy)

    def verify() -> str:
        nearly(answer, _r_by_pairs(three_points(xx, yy, xy)))
        return _BY_POINTS

    prompt = (
        f"Some points $(x_i, y_i)$ have means $\\bar{{x}}$ and $\\bar{{y}}$. The sums {_SUMS[0]}, "
        f"{_SUMS[1]} and {_SUMS[2]}, taken over all points, are $S_{{xx}} = {xx}$, $S_{{yy}} = "
        f"{yy}$ and $S_{{xy}} = {xy}$. What is {_R}?"
    )
    return number(prompt, answer, verify)


def _r_from_covariance(rng: Rng) -> Draft:
    """Given the covariance and both deviations; asked: r = c/(s t)."""
    s, t = rng.randint(2, 15), rng.randint(2, 15)
    shared = rng.nonzero(-s * t + 1, s * t - 1)
    answer = Fraction(shared, s * t)

    def verify() -> str:
        # Three points: the divisor 2 = 3 - 1 gives the deviations and the covariance.
        nearly(answer, _r_by_pairs(three_points(2 * s * s, 2 * t * t, 2 * shared)))
        return "the covariance over both deviations against three points that have them"

    prompt = (
        f"In a sample of $n$ pairs $(x_i, y_i)$ the values $x_i$ have a standard deviation of {s}, "
        f"the values $y_i$ have a standard deviation of {t}, and the covariance of the two is "
        f"{given(shared)}, all with the divisor $n - 1$. What is {_R}?"
    )
    return number(prompt, answer, verify)


def _slope_from_r(rng: Rng) -> Draft:
    """Given r and both deviations; asked: the slope: r s_y/s_x."""
    s, t = rng.randint(2, 15), rng.randint(2, 15)
    r = Fraction(rng.nonzero(-19, 19), 20)
    if s == t:
        raise Retry
    answer = r * t / s

    def verify() -> str:
        points = three_points(s * s, t * t, r * s * t)
        nearly(answer, line_by_equations(points)[1])
        return "r times a quotient of deviations against the line of three points that have them"

    prompt = (
        f"For some data the values $x$ have a standard deviation of {s}, the values $y$ have a "
        f"standard deviation of {t}, and the correlation coefficient is $r = {decimal(r)}$. "
        f"{_LINE} What is the slope $b$?"
    )
    return number(prompt, answer, verify)


def _r_question(rng: Rng, low: int, high: int, square: bool) -> Draft:
    points = _points(rng, low, high)
    xx, yy, xy = products(points)
    answer = xy**2 / (xx * yy) if square else _r_from(xx, yy, xy)

    def verify() -> str:
        found = _r_by_pairs(points)
        nearly(answer, found**2 if square else found)
        return _COSINE

    asked = "the square $r^2$ of the correlation coefficient (Pearson)" if square else _R
    return number(f"{_named(points)} What is {asked}?", answer, verify)


def _r_of_points(rng: Rng) -> Draft:
    """Given 4 points; asked: r = S_xy/sqrt(S_xx S_yy)."""
    return _r_question(rng, 4, 4, False)


def _r_square_of_points(rng: Rng) -> Draft:
    """Given 4 or 5 points; asked: r^2 = S_xy^2/(S_xx S_yy)."""
    return _r_question(rng, 4, 5, True)


def _r_of_more_points(rng: Rng) -> Draft:
    """Given 5 or 6 points; asked: r = S_xy/sqrt(S_xx S_yy)."""
    return _r_question(rng, 5, 6, False)


def _r_from_raw_sums(rng: Rng) -> Draft:
    """Given n and the five sums; asked: r, by the formula with n times the sums."""
    points = _points(rng, 5, 6)
    n = len(points)
    x, y = sum(p for p, _ in points), sum(q for _, q in points)
    xx, yy = sum(p * p for p, _ in points), sum(q * q for _, q in points)
    xy = sum(p * q for p, q in points)
    answer = _r_from(n * xx - x * x, n * yy - y * y, n * xy - x * y)

    def verify() -> str:
        nearly(answer, _r_by_pairs(points))
        return "the formula with the five sums against the pairs of a list with these sums"

    prompt = (
        f"For {n} points $(x_i, y_i)$ the sums over all points are $\\sum x_i = {x}$, $\\sum y_i = "
        f"{y}$, $\\sum x_i^2 = {xx}$, $\\sum y_i^2 = {yy}$ and $\\sum x_i y_i = {xy}$. What is "
        f"{_R}?"
    )
    return number(prompt, answer, verify)


def _r_in_new_units(rng: Rng) -> Draft:
    """Given r, both deviations and new units; asked: the new covariance: -b d r s t."""
    r = Fraction(rng.nonzero(-19, 19), 20)
    a, b = rng.randint(1, 40), rng.randint(2, 9)
    c, d = rng.nonzero(-20, 20), rng.randint(2, 9)
    shift = f"{'-' if c < 0 else '+'} {abs(c)}"
    # One unit is turned round: r changes its sign, and so does the covariance.
    s, t = rng.randint(2, 9), rng.randint(2, 9)
    answer = -r * b * d * s * t

    def verify() -> str:
        points = three_points(2 * s * s, 2 * t * t, 2 * r * s * t)
        changed = [(a - b * x, d * y + c) for x, y in points]
        nearly(answer, by_pairs(changed)[2] / 2)
        nearly(-r, _r_by_pairs(changed))
        return "the rule for a change of units against three points that are changed"

    prompt = (
        f"In a sample of $n$ pairs $(x_i, y_i)$ the values $x_i$ have a standard deviation of {s}, "
        f"the values $y_i$ have a standard deviation of {t}, and their correlation coefficient is "
        f"$r = {decimal(r)}$. Each $x_i$ is replaced by $u_i = {a} - {b} x_i$, and each $y_i$ by "
        f"$v_i = {d} y_i {shift}$. All standard deviations and covariances have the divisor $n - "
        "1$. What is the covariance of the values $u_i$ and $v_i$?"
    )
    return number(prompt, answer, verify)


def _r_from_two_slopes(rng: Rng) -> Draft:
    """Given the slopes of y on x and of x on y; asked: r: the root of their product."""
    one, other = Fraction(rng.randint(1, 30), 10), Fraction(rng.randint(1, 30), 10)
    sign = rng.choice((-1, 1))
    if not Fraction(1, 20) < one * other < Fraction(19, 20) or one == other:
        raise Retry
    answer = sign * _root(one * other)

    def verify() -> str:
        # With S_xx = 1 the first slope is S_xy, and the second is S_xy/S_yy.
        points = three_points(1, one / other, sign * one)
        nearly(line_by_equations([(y, x) for x, y in points])[1], sign * other)
        nearly(answer, _r_by_pairs(points))
        return "the root of the product of the slopes against three points with both lines"

    prompt = (
        "For some points $(x_i, y_i)$ two least-squares lines are calculated. The line $y = a + b "
        f"x$, which predicts $y$ from $x$, has slope $b = {decimal(sign * one)}$. The line $x = c "
        f"+ d y$, which predicts $x$ from $y$, has slope $d = {decimal(sign * other)}$. What is "
        f"{_R} of $x$ and $y$?"
    )
    return number(prompt, answer, verify)


def _unexplained(rng: Rng) -> Draft:
    """Given r and S_yy; asked: the sum of the squared residuals: (1 - r^2) S_yy."""
    r, yy = Fraction(rng.nonzero(-19, 19), 20), 10 * rng.randint(3, 60)
    answer = (1 - r**2) * yy

    def verify() -> str:
        points = three_points(1, yy, mpf(r) * mp.sqrt(yy))
        a, b = line_by_equations(points)
        nearly(answer, mp.fsum((y - a - b * x) ** 2 for x, y in points))
        return "(1 − r²) S_yy against the residuals of three points with this r"

    prompt = (
        f"Some points $(x_i, y_i)$ have correlation coefficient $r = {decimal(r)}$, and the mean "
        f"of the values $y_i$ is $\\bar{{y}}$. The sum {_SUMS[1]}, taken over all points, is "
        f"$S_{{yy}} = {yy}$. {_LINE} The residual of a point is its value $y$ minus the value that "
        "the line predicts for its $x$. What is the sum of the squares of all residuals?"
    )
    return number(prompt, answer, verify)


def _r_from_variances(rng: Rng) -> Draft:
    """Given the variances of x, y and x + y, or x - y; asked: r: half of what is left over."""
    s, t = rng.randint(2, 12), rng.randint(2, 12)
    shared, sign = rng.nonzero(-60, 60), rng.choice((-1, 1))
    if abs(shared) >= s * t or s == t:
        raise Retry
    both = s * s + t * t + 2 * sign * shared
    answer = Fraction(sign * (both - s * s - t * t), 2 * s * t)

    def verify() -> str:
        points = three_points(2 * s * s, 2 * t * t, 2 * shared)
        nearly(both, squares_by_pairs([x + sign * y for x, y in points]) / 2)
        nearly(answer, _r_by_pairs(points))
        return "the rule for the variance of a sum against three points with these variances"

    name = "x_i + y_i" if sign > 0 else "x_i - y_i"
    prompt = (
        f"In a sample of $n$ pairs $(x_i, y_i)$ the values $x_i$ have a variance of {s * s}, the "
        f"values $y_i$ have a variance of {t * t}, and the values ${name}$ have a variance of "
        f"{both}, all with the divisor $n - 1$. What is {_R} of the values $x_i$ and $y_i$?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "correlation")
def correlation(rng: Rng, level: int) -> Draft:
    """The correlation coefficient of a few points, or from sums, slopes and variances."""
    return drawn(
        rng,
        {
            1: (_r_from_sums, _r_from_covariance, _slope_from_r),
            2: (_r_of_points, _r_square_of_points, _r_from_raw_sums, _r_in_new_units),
            3: (_r_of_more_points, _r_from_two_slopes, _unexplained, _r_from_variances),
        }[level],
    )


# --------------------------------------------------------------------------
# Means of samples
# --------------------------------------------------------------------------

_BY_COINS = "s/√n against the variance of a mean of n values, summed over all cases"
_SQUARES = (9, 16, 25, 36, 49, 64, 81, 100, 121, 144, 196, 225, 256, 400)


def _error(spread: Any, size: int) -> Any:
    """Return the standard deviation of the mean of independent observations."""
    return rational(Fraction(spread)) / sp.sqrt(size)


def _spread_of_a_mean(rng: Rng) -> Draft:
    """Given s and n; asked: the standard deviation of the mean: s/sqrt(n)."""
    spread, size = rng.randint(2, 60), rng.choice((*_SQUARES, 5, 8, 10, 12, 20, 50))
    answer = _error(spread, size)

    def verify() -> str:
        equal(answer**2, spread_of_mean(spread, size))
        return _BY_COINS

    prompt = (
        f"In an experiment, {size} independent observations are made of a variable with a standard "
        f"deviation of {spread}. What is the standard deviation of their mean?"
    )
    return number(prompt, answer, verify)


def _size_for_a_spread(rng: Rng) -> Draft:
    """Given s and the deviation of the mean; asked: n = (s/d)^2."""
    size = rng.choice(_SQUARES)
    spread = rng.randint(2, 80)
    error = Fraction(spread, math.isqrt(size))
    if error.denominator not in {1, 2, 4, 5, 10}:
        raise Retry
    answer = (spread / error) ** 2

    def verify() -> str:
        equal(spread_of_mean(spread, int(answer)), error**2)
        return "a solved equation against the variance of a mean of so many values, case by case"

    prompt = (
        f"Independent observations are made of a variable with a standard deviation of {spread}. "
        f"The mean of $n$ such observations has a standard deviation of {decimal(error)}. What is "
        "$n$?"
    )
    return number(prompt, answer, verify)


def _spread_behind_a_mean(rng: Rng) -> Draft:
    """Given n and the deviation of the mean; asked: the one of a single value: d sqrt(n)."""
    size, error = rng.choice(_SQUARES), Fraction(rng.randint(2, 40), rng.choice((1, 2, 4, 5)))
    answer = error * math.isqrt(size)

    def verify() -> str:
        equal(spread_of_mean(answer, size), error**2)
        return "a solved equation against the variance of a mean of values, case by case"

    prompt = (
        f"The mean of {size} independent observations of a variable has a standard deviation of "
        f"{decimal(error)}. What is the standard deviation of a single observation?"
    )
    return number(prompt, answer, verify)


def _score_of_a_mean(rng: Rng) -> Draft:
    """Given m, s, n and the sample mean; asked: its standard score: (x - m)/(s/sqrt(n))."""
    mean, spread, size = rng.randint(20, 200), rng.randint(2, 30), rng.choice(_SQUARES)
    seen = mean + Fraction(rng.nonzero(-30, 30), rng.choice((1, 2, 5)))
    answer = (seen - mean) * math.isqrt(size) / spread
    if abs(answer) > 4 or seen <= 0:
        raise Retry  # a mean that is written in the words of the question is above 0

    def verify() -> str:
        variance = spread_of_mean(spread, size)
        equal(answer**2, (seen - mean) ** 2 / variance)
        holds((answer > 0) == (seen > mean), "the score has the sign of the difference")
        return "the formula for the score against the variance of the mean, summed over all cases"

    prompt = (
        f"A variable has a mean of {mean} and a standard deviation of {spread}. The mean of {size} "
        f"independent observations of it is {decimal(seen)}. What is the standard score of this "
        "sample mean, that is its distance above the expected value of the sample mean, measured "
        "in standard deviations of the sample mean (negative if it lies below)?"
    )
    return number(prompt, answer, verify)


def _difference_of_means(rng: Rng) -> Draft:
    """Given two samples; asked: the deviation of the difference of the means: a root."""
    s, t = rng.randint(2, 20), rng.randint(2, 20)
    sizes = (4, 5, 8, 9, 10, 12, 15, 16, 18, 20, 24, 25, 30, 32, 36, 40, 45, 48, 50, 60)
    m, n = rng.sample(sizes, 2)
    variance = Fraction(s * s, m) + Fraction(t * t, n)
    if s == t or variance.numerator * variance.denominator > 5000:
        raise Retry
    answer = _root(variance)

    def verify() -> str:
        equal(sp.expand(answer**2), spread_of_mean(s, m) + spread_of_mean(t, n))
        return "the rule for independent means against both variances, summed over all cases"

    prompt = (
        f"A sample of {m} independent observations is taken from a population with a standard "
        f"deviation of {s}, and a sample of {n} independent observations from another population "
        f"with a standard deviation of {t}. The two samples are independent. What is the standard "
        "deviation of the difference of the two sample means?"
    )
    return number(prompt, answer, verify)


def _other_sample_size(rng: Rng) -> Draft:
    """Given the deviation of a mean of m values; asked: that of a mean of n: a factor sqrt(m/n)."""
    m, n = rng.sample(_SQUARES, 2)
    error = Fraction(rng.randint(2, 40), rng.choice((1, 2, 5)))
    answer = error * Fraction(math.isqrt(m), math.isqrt(n))

    def verify() -> str:
        single = error**2 / spread_of_mean(1, m)
        equal(answer**2, single * spread_of_mean(1, n))
        return "the factor √(m/n) against the variances of both means, summed over all cases"

    prompt = (
        f"The mean of {m} independent observations of a variable has a standard deviation of "
        f"{decimal(error)}. What is the standard deviation of the mean of {n} independent "
        "observations of the same variable?"
    )
    return number(prompt, answer, verify)


def _total_and_spread(rng: Rng) -> Draft:
    """Given m, s and n; asked: mean and deviation of the total: n m and s sqrt(n)."""
    mean, spread, size = rng.randint(5, 90), rng.randint(2, 20), rng.choice(_SQUARES[:10])
    answers = (Fraction(size * mean), Fraction(spread * math.isqrt(size)))

    def verify() -> str:
        # The total is n times the mean.
        equal(answers[1] ** 2, size**2 * spread_of_mean(spread, size))
        equal(answers[0], sum([mean] * size))
        return "n m and s√n against the variance of a sum of values, case by case"

    prompt = (
        f"The time that a clerk needs for a customer, in minutes, has a mean of {mean} and a "
        f"standard deviation of {spread}. The times for {size} customers are independent. Let $m$ "
        "be the expected value and $s$ the standard deviation, in minutes, of the total time for "
        f"these {size} customers."
    )
    return several(prompt, ("m", "s"), answers, verify)


def _population_listed(rng: Rng, again: bool) -> Draft:
    values = sorted(rng.sample(range(1, 25), rng.randint(4, 6)))
    size, n = len(values), rng.randint(2, 3)
    variance = squares(values) / size
    answer = variance / n * (1 if again else Fraction(size - n, size - 1))

    def verify() -> str:
        samples = product(values, repeat=n) if again else combinations(values, n)
        totals = [sum(sample) for sample in samples]
        count = len(totals)
        found = Fraction(sum(v * v for v in totals), count) - Fraction(sum(totals), count) ** 2
        equal(answer, found / n**2)
        way = "s²/n" if again else "s²/n · (N − n)/(N − 1)"
        return f"{way} against a list of the means of all samples"

    how = "with replacement" if again else "without replacement"
    prompt = (
        f"A population consists of the {size} values {listed(values)}. A sample of {word(n)} "
        f"values is drawn from it at random {how}. What is the variance of the sample mean, that "
        "is the variance of its distribution over all possible samples?"
    )
    return number(prompt, answer, verify)


def _samples_with_replacement(rng: Rng) -> Draft:
    """Given a small population, n draws with replacement; asked: the variance of the mean: v/n."""
    return _population_listed(rng, True)


def _samples_without_replacement(rng: Rng) -> Draft:
    """Given a small population, n draws without replacement; asked: v/n (N - n)/(N - 1)."""
    return _population_listed(rng, False)


def _score_of_a_total(rng: Rng) -> Draft:
    """Given m, s, n and an observed total; asked: its standard score: (T - n m)/(s sqrt(n))."""
    mean, spread, size = rng.randint(10, 90), rng.randint(2, 15), rng.choice(_SQUARES[:10])
    seen = size * mean + rng.nonzero(-200, 200)
    answer = Fraction(seen - size * mean, spread * math.isqrt(size))
    if not Fraction(1, 5) < abs(answer) < 4 or seen <= 1:
        raise Retry  # parcels have a weight, and the words give it in the plural

    def verify() -> str:
        off = Fraction(seen, size) - mean
        equal(answer**2, off**2 / spread_of_mean(spread, size))
        holds((answer > 0) == (off > 0), "the score has the sign of the difference")
        return "the score of the total against the score of the mean, with a variance case by case"

    prompt = (
        f"The weights of {size} parcels, in kilograms, are independent random variables. Each has "
        f"a mean of {mean} and a standard deviation of {spread}. The total weight of the parcels "
        f"is {seen} kilograms. What is the standard score of this total, that is its distance "
        "above the expected total, measured in standard deviations of the total (negative if it "
        "lies below)?"
    )
    return number(prompt, answer, verify)


def _limit_for_a_mean(rng: Rng) -> Draft:
    """Given m, s, n and a z value; asked: the sample mean with this score: m + z s/sqrt(n)."""
    mean, spread, size = rng.randint(20, 200), rng.randint(2, 40), rng.choice(_SQUARES)
    z = rng.choice(_Z)
    above = rng.chance(1, 2)
    step = z * Fraction(spread, math.isqrt(size))
    answer = mean + step if above else mean - step
    if answer <= 0:
        raise Retry  # like the mean itself, the number that is asked for is above 0

    def verify() -> str:
        equal((answer - mean) ** 2, z**2 * spread_of_mean(spread, size))
        holds((answer > mean) == above, "the value lies on the right side of the mean")
        return "m ± z s/√n against the variance of the mean, summed over all cases"

    prompt = (
        f"A variable has a normal distribution with a mean of {mean} and a standard deviation of "
        f"{spread}. A standard normal variable is greater than {decimal(z)} with probability "
        f"{decimal(_Z_TAILS[z])}; use this value as exact. {'Above' if above else 'Below'} which "
        f"number does the mean of {size} independent observations {'lie' if above else 'fall'} "
        f"with probability {decimal(_Z_TAILS[z])}?"
    )
    return number(prompt, answer, verify)


#: z values of the usual tables, with the probability of a greater value.
_Z_TAILS = {
    Fraction(128, 100): Fraction(10, 100),
    Fraction(1645, 1000): Fraction(5, 100),
    Fraction(196, 100): Fraction(25, 1000),
    Fraction(233, 100): Fraction(1, 100),
    Fraction(258, 100): Fraction(5, 1000),
}
_Z = tuple(_Z_TAILS)


@statistics_template(SUBJECT, "sample_means")
def sample_means(rng: Rng, level: int) -> Draft:
    """How the mean and the total of independent observations are spread."""
    return drawn(
        rng,
        {
            1: (_spread_of_a_mean, _size_for_a_spread, _spread_behind_a_mean),
            2: (_score_of_a_mean, _difference_of_means, _other_sample_size, _total_and_spread),
            3: (
                _samples_with_replacement,
                _samples_without_replacement,
                _score_of_a_total,
                _limit_for_a_mean,
            ),
        }[level],
    )


# --------------------------------------------------------------------------
# Confidence intervals
# --------------------------------------------------------------------------

_LEVELS = {
    Fraction(1645, 1000): 90,
    Fraction(196, 100): 95,
    Fraction(258, 100): 99,
}
_FOR_A_MEAN = (
    "from $\\bar{x} - z \\frac{\\sigma}{\\sqrt{n}}$ to $\\bar{x} + z \\frac{\\sigma}{\\sqrt{n}}$"
)
_FOR_A_SHARE = (
    "from $\\hat{p} - z \\sqrt{\\frac{\\hat{p} (1 - \\hat{p})}{n}}$ to $\\hat{p} + "
    "z \\sqrt{\\frac{\\hat{p} (1 - \\hat{p})}{n}}$"
)
_ENDS = "Let $a$ be the lower end and $b$ the upper end of the interval."
_BY_SCORE = "x̄ ± z σ/√n against the means with the score z, with a variance summed over all cases"


def _interval(rng: Rng) -> tuple[int, int, Fraction, Fraction]:
    """Draw a known deviation, a square sample size, a z value and the margin of error."""
    spread, size = rng.randint(2, 40), rng.choice(_SQUARES)
    z = rng.choice(tuple(_LEVELS))
    return spread, size, z, z * Fraction(spread, math.isqrt(size))


def _check_margin(margin: Any, z: Fraction, spread: Any, size: int) -> None:
    """Require a margin to be z standard deviations of the mean, from its variance."""
    equal(Fraction(margin) ** 2, z**2 * spread_of_mean(spread, size))


def _by_interval(z: Fraction) -> str:
    return f"With $z = {decimal(z)}$, the {_LEVELS[z]}% confidence interval for the mean goes"


def _margin(rng: Rng) -> Draft:
    """Given s, n and z; asked: the margin of error: z s/sqrt(n)."""
    spread, size, z, answer = _interval(rng)

    def verify() -> str:
        _check_margin(answer, z, spread, size)
        return "z σ/√n against the variance of the mean, summed over all cases"

    prompt = (
        f"A population has known standard deviation $\\sigma = {spread}$. For a sample of $n = "
        f"{size}$ independent observations, the {_LEVELS[z]}% confidence interval for the "
        "population mean is the sample mean plus or minus the margin of error $z "
        f"\\frac{{\\sigma}}{{\\sqrt{{n}}}}$, with $z = {decimal(z)}$. What is the margin of error?"
    )
    return number(prompt, answer, verify)


def _goes(seen: Any, margin: Fraction) -> str:
    """Return the ends of an interval as text, or ask for new numbers if they do not end."""
    if (10_000 * margin).denominator != 1:
        raise Retry
    return f"from {given(seen - margin)} to {given(seen + margin)}"


def _both_ends(rng: Rng) -> Draft:
    """Given the sample mean, s, n and z; asked: both ends of the interval."""
    spread, size, z, margin = _interval(rng)
    seen = rng.randint(20, 300)
    ends = (seen - margin, seen + margin)

    def verify() -> str:
        variance = spread_of_mean(spread, size)
        for end in ends:
            equal((seen - end) ** 2 / variance, z**2)
        holds(ends[0] < seen < ends[1], "the sample mean lies between the ends")
        return _BY_SCORE

    prompt = (
        f"A population has known standard deviation $\\sigma = {spread}$. A sample of $n = {size}$ "
        f"independent observations has mean $\\bar{{x}} = {seen}$. {_by_interval(z)} "
        f"{_FOR_A_MEAN}. {_ENDS}"
    )
    return several(prompt, ("a", "b"), ends, verify)


def _middle_and_margin(rng: Rng) -> Draft:
    """Given both ends; asked: the sample mean and the margin of error: half sum, half width."""
    middle = Fraction(rng.randint(200, 2000), 10)
    margin = Fraction(rng.randint(5, 150), 10)
    low, high = middle - margin, middle + margin

    def verify() -> str:
        found = sp.Matrix([[1, -1], [1, 1]]).LUsolve(sp.Matrix([rational(low), rational(high)]))
        equal(middle, found[0])
        equal(margin, found[1])
        return "half the sum and half the width against two linear equations"

    prompt = (
        f"A confidence interval for a population mean goes from {decimal(low)} to {decimal(high)}. "
        "It is the sample mean plus or minus the margin of error. Let $m$ be the sample mean and "
        "$e$ the margin of error."
    )
    return several(prompt, ("m", "e"), (middle, margin), verify)


def _share_interval(rng: Rng) -> tuple[int, Fraction, Fraction, Fraction]:
    """Draw n, a sample share, z and the margin of error, all with exact values."""
    share = Fraction(rng.choice((10, 20, 36, 50, 64, 80, 90)), 100)
    size, z = rng.choice((25, 36, 64, 100, 144, 225, 400, 625, 900)), rng.choice(tuple(_LEVELS))
    if (size * share).denominator != 1 or min(size * share, size * (1 - share)) < 5:
        raise Retry
    # The root of p(1 - p) is exact for these shares.
    root = Fraction(math.isqrt(int(10_000 * share * (1 - share))), 100)
    return size, share, z, z * root / math.isqrt(size)


_BY_COUNT = "the formula with the root against the variance of a count, summed over its values"


def _check_share_margin(margin: Fraction, z: Fraction, share: Fraction, size: int) -> None:
    equal(margin**2, z**2 * spread_of_count(share, size) / size**2)


def _share_margin(rng: Rng) -> Draft:
    """Given a share, n and z; asked: the margin of error: z sqrt(p(1 - p)/n)."""
    size, share, z, answer = _share_interval(rng)

    def verify() -> str:
        _check_share_margin(answer, z, share, size)
        return _BY_COUNT

    prompt = (
        f"In a random sample of $n = {size}$ people, {int(size * share)} are in favour of a plan; "
        "$\\hat{p}$ is their share in the sample. The margin of error for the share in the "
        "whole population is $z \\sqrt{\\frac{\\hat{p} (1 - \\hat{p})}{n}}$, with $z = "
        f"{decimal(z)}$. What is this margin of error, as a number between 0 and 1?"
    )
    return number(prompt, answer, verify)


def _share_ends(rng: Rng) -> Draft:
    """Given a count, n and z; asked: both ends of the interval for a share."""
    size, share, z, margin = _share_interval(rng)
    ends = (share - margin, share + margin)
    if ends[0] <= 0 or ends[1] >= 1:
        raise Retry

    def verify() -> str:
        for end in ends:
            _check_share_margin(abs(end - share), z, share, size)
        holds(ends[0] < share < ends[1], "the share lies between the ends")
        return _BY_COUNT

    prompt = (
        f"In a random sample of $n = {size}$ people, {int(size * share)} are in favour of a plan; "
        f"$\\hat{{p}}$ is their share in the sample. With $z = {decimal(z)}$, the {_LEVELS[z]}% "
        f"confidence interval for the share in the whole population goes {_FOR_A_SHARE}. {_ENDS}"
    )
    return several(prompt, ("a", "b"), ends, verify, note=", as numbers between 0 and 1")


def _size_behind(rng: Rng) -> Draft:
    """Given an interval, s and z; asked: n = (z s/margin)^2."""
    spread, size, z, margin = _interval(rng)
    seen = rng.randint(50, 300)
    answer = (z * spread / margin) ** 2

    def verify() -> str:
        _check_margin(margin, z, spread, int(answer))
        equal(answer, size)
        return "a solved equation against the variance of a mean of so many values, case by case"

    prompt = (
        f"A population has known standard deviation $\\sigma = {spread}$. {_by_interval(z)} "
        f"{_FOR_A_MEAN}, where $\\bar{{x}}$ is the sample mean and $n$ is the number of "
        f"independent observations. For a sample this interval goes {_goes(seen, margin)}. What is "
        "$n$?"
    )
    return number(prompt, answer, verify)


def _spread_behind(rng: Rng) -> Draft:
    """Given an interval, n and z; asked: the known deviation: margin sqrt(n)/z."""
    spread, size, z, margin = _interval(rng)
    seen = rng.randint(50, 300)
    width = 2 * margin
    answer = width / 2 * math.isqrt(size) / z

    def verify() -> str:
        _check_margin(margin, z, answer, size)
        equal(answer, spread)
        return "a solved equation against the variance of the mean, summed over all cases"

    prompt = (
        f"{_by_interval(z)} {_FOR_A_MEAN}, where $\\bar{{x}}$ is the sample mean, $\\sigma$ is the "
        "known standard deviation of the population and $n$ is the number of independent "
        f"observations. For a sample of $n = {size}$ independent observations this interval goes "
        f"{_goes(seen, margin)}. What is $\\sigma$?"
    )
    return number(prompt, answer, verify)


def _other_interval(rng: Rng) -> Draft:
    """Given one interval; asked: the ends with another n and another z: a scaled margin."""
    spread, size, z, margin = _interval(rng)
    other, new = rng.choice(_SQUARES), rng.choice(tuple(_LEVELS))
    seen = rng.randint(50, 300)
    if other == size or new == z:
        raise Retry
    changed = margin * (new / z) * Fraction(math.isqrt(size), math.isqrt(other))
    ends = (seen - changed, seen + changed)

    def verify() -> str:
        for end in ends:
            _check_margin(abs(end - seen), new, spread, other)
        holds(ends[0] < seen < ends[1], "the sample mean lies between the ends")
        return "the scaled margin against a new interval with a variance summed over all cases"

    prompt = (
        f"{_by_interval(z)} {_FOR_A_MEAN}, where $\\bar{{x}}$ is the sample mean, $\\sigma$ is the "
        "known standard deviation of the population and $n$ is the number of independent "
        f"observations. For a sample of $n = {size}$ independent observations this interval goes "
        f"{_goes(seen, margin)}. A second sample from the same population has {other} independent "
        f"observations and the same sample mean. For it the {_LEVELS[new]}% confidence interval is "
        f"calculated in the same way, with $z = {decimal(new)}$. Let $a$ be the lower end and $b$ "
        "the upper end of this second interval."
    )
    return several(prompt, ("a", "b"), ends, verify)


def _difference_interval(rng: Rng) -> Draft:
    """Given two samples; asked: the ends of the interval for the difference of the means."""
    z = rng.choice(tuple(_LEVELS))
    # Two standard errors and the root of their squares, as the sides of a right triangle.
    legs = rng.shuffled(rng.choice(((3, 4), (5, 12), (8, 15), (6, 8), (9, 12), (12, 16))))
    scale, m, n = Fraction(1, rng.choice((2, 4, 5, 10))), rng.choice(_SQUARES), rng.choice(_SQUARES)
    spreads = [leg * scale * math.isqrt(size) for leg, size in zip(legs, (m, n), strict=True)]
    if any(value.denominator > 1 or value > 60 for value in spreads):
        raise Retry
    s, t = (int(value) for value in spreads)
    root = _root(Fraction(s * s, m) + Fraction(t * t, n))
    first, second = rng.randint(40, 120), rng.randint(40, 120)
    if first <= second or s == t:
        raise Retry
    margin = z * Fraction(int(root.p), int(root.q))
    ends = (first - second - margin, first - second + margin)

    def verify() -> str:
        found = z**2 * (spread_of_mean(s, m) + spread_of_mean(t, n))
        for end in ends:
            equal((end - (first - second)) ** 2, found)
        holds(ends[0] < ends[1], "the ends are in order")
        return "the formula with the root against both variances, summed over all cases"

    prompt = (
        "Two independent samples come from two populations with known standard deviations. The "
        f"first has {m} independent observations with a sample mean of {first}, and its population "
        f"has a standard deviation of {s}. The second has {n} independent observations with a "
        f"sample mean of {second}, and its population has a standard deviation of {t}. The "
        f"{_LEVELS[z]}% confidence interval for the first population mean minus the second is the "
        "difference of the sample means plus or minus $z$ standard deviations of this difference, "
        f"with $z = {decimal(z)}$. {_ENDS}"
    )
    return several(prompt, ("a", "b"), ends, verify, repeats=True)


def _size_behind_a_share(rng: Rng) -> Draft:
    """Given an interval for a share and z; asked: n = z^2 p(1 - p)/margin^2."""
    size, share, z, margin = _share_interval(rng)
    low, high = share - margin, share + margin
    if low <= 0 or high >= 1:
        raise Retry
    middle = (low + high) / 2
    answer = z**2 * middle * (1 - middle) / ((high - low) / 2) ** 2

    def verify() -> str:
        equal(answer, size)
        _check_share_margin(margin, z, share, int(answer))
        return "a solved equation against the variance of a count, summed over its values"

    prompt = (
        f"With $z = {decimal(z)}$, the {_LEVELS[z]}% confidence interval for the share of a "
        f"population goes {_FOR_A_SHARE}, where $\\hat{{p}}$ is the share in a random sample of "
        f"$n$ people. For a sample this interval goes {_goes(share, margin)}. What is $n$?"
    )
    return number(prompt, answer, verify)


def _z_behind(rng: Rng) -> Draft:
    """Given an interval, s and n; asked: the z value: margin sqrt(n)/s."""
    spread, size = rng.randint(2, 40), rng.choice(_SQUARES)
    margin = Fraction(rng.randint(5, 200), rng.choice((2, 5, 10)))
    seen = rng.randint(50, 300)
    answer = margin * math.isqrt(size) / spread
    if not 1 < answer < 3 or 1000 % answer.denominator:
        raise Retry

    def verify() -> str:
        _check_margin(margin, answer, spread, size)
        return "a solved equation against the variance of the mean, summed over all cases"

    prompt = (
        f"A population has known standard deviation $\\sigma = {spread}$. For a sample of $n = "
        f"{size}$ independent observations with mean $\\bar{{x}}$, a confidence interval for the "
        f"population mean goes {_FOR_A_MEAN}. This interval goes {_goes(seen, margin)}. Which "
        "value of $z$ was used?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "confidence_intervals")
def confidence_intervals(rng: Rng, level: int) -> Draft:
    """Intervals for a mean, a share and a difference, and what lies behind an interval."""
    return drawn(
        rng,
        {
            1: (_margin, _both_ends, _middle_and_margin),
            2: (_share_margin, _share_ends, _size_behind, _spread_behind),
            3: (_other_interval, _difference_interval, _size_behind_a_share, _z_behind),
        }[level],
    )


# --------------------------------------------------------------------------
# Sample sizes
# --------------------------------------------------------------------------

_BY_STEPS = "the rounded-up solution against larger and larger samples until one is enough"
_MARGIN_OF_A_SHARE = "$z \\sqrt{\\frac{p (1 - p)}{n}}$"


def _enough(square: Fraction, margin: Fraction) -> int:
    """Return the least n with square/n at most the square of a margin, by trying each n."""
    wanted, one = square.numerator * margin.denominator**2, square.denominator * margin.numerator**2
    n = 1
    while n * one < wanted:
        n += 1
    return n


def _least(square: Fraction, margin: Fraction) -> int:
    """Return the same by solving for n and rounding up, or ask for a size that is worth it."""
    found = square / margin**2
    if not 10 < found < 4000 or found.denominator == 1 or found - math.floor(found) < 0.01:
        raise Retry
    return math.ceil(found)


def _goal(rng: Rng) -> tuple[int, Fraction, Fraction]:
    """Draw a known deviation, a z value and a margin of error."""
    margin = Fraction(rng.randint(2, 40), rng.choice((2, 4, 5, 10)))
    return rng.randint(3, 50), rng.choice(tuple(_LEVELS)), margin


def _about_a_mean(spread: Any, z: Fraction) -> str:
    return (
        "The mean of a population is estimated by the mean of $n$ independent observations. The "
        f"known standard deviation of the population is $\\sigma = {spread}$. The margin of error "
        f"is $z \\frac{{\\sigma}}{{\\sqrt{{n}}}}$, with $z = {decimal(z)}$."
    )


def _size_for_a_mean(rng: Rng) -> Draft:
    """Given s, z and a margin E; asked: the least n: (z s/E)^2, rounded up."""
    spread, z, margin = _goal(rng)
    answer = _least((z * spread) ** 2, margin)

    def verify() -> str:
        equal(answer, _enough((z * spread) ** 2, margin))
        return _BY_STEPS

    prompt = (
        f"{_about_a_mean(spread, z)} What is the least $n$ for which the margin of error is at "
        f"most {decimal(margin)}?"
    )
    return number(prompt, answer, verify)


def _planned(rng: Rng) -> tuple[Fraction, Fraction, Fraction]:
    """Draw a planning value for a share, a z value and a margin of error."""
    share = Fraction(5 * rng.randint(1, 19), 100)
    return share, rng.choice(tuple(_LEVELS)), Fraction(rng.randint(4, 24), 200)


def _about_a_share(share: Fraction, z: Fraction) -> str:
    return (
        "The share of a population that is in favour of a plan is estimated from a random sample "
        f"of $n$ people. The margin of error is {_MARGIN_OF_A_SHARE}, with $z = {decimal(z)}$ and "
        f"the planning value $p = {decimal(share)}$."
    )


def _size_for_a_share(rng: Rng) -> Draft:
    """Given a planning value p, z and a margin E; asked: the least n: z^2 p(1 - p)/E^2."""
    share, z, margin = _planned(rng)
    square = z**2 * share * (1 - share)
    answer = _least(square, margin)

    def verify() -> str:
        equal(answer, _enough(square, margin))
        return _BY_STEPS

    prompt = (
        f"{_about_a_share(share, z)} What is the least $n$ for which the margin of error is at "
        f"most {decimal(margin)}?"
    )
    return number(prompt, answer, verify)


def _size_for_an_error(rng: Rng) -> Draft:
    """Given s and a goal d for the deviation of the mean; asked: the least n: (s/d)^2."""
    spread, _, goal = _goal(rng)
    answer = _least(Fraction(spread**2), goal)

    def verify() -> str:
        equal(answer, _enough(Fraction(spread**2), goal))
        return _BY_STEPS

    prompt = (
        f"Independent observations are made of a variable with a standard deviation of {spread}. "
        "What is the least number of observations for which the standard deviation of their mean "
        f"is at most {decimal(goal)}?"
    )
    return number(prompt, answer, verify)


def _more_for_a_mean(rng: Rng) -> Draft:
    """Given a first sample, s, z and E; asked: how many more observations: the least n less m."""
    spread, z, margin = _goal(rng)
    needed = _least((z * spread) ** 2, margin)
    first = 5 * rng.randint(2, 40)
    if first >= needed - 3:
        raise Retry
    answer = needed - first

    def verify() -> str:
        square = Fraction((z * spread) ** 2)
        holds(square / (first + answer) <= margin**2, "so many more are enough")
        holds(square / (first + answer - 1) > margin**2, "one less is not enough")
        return "the rounded-up solution less the first sample against a test of the last step"

    prompt = (
        f"{_about_a_mean(spread, z)} There are {first} observations already. What is the least "
        "number of further observations for which the margin of error of all observations "
        f"together is at most {decimal(margin)}?"
    )
    return number(prompt, answer, verify)


def _size_for_a_length(rng: Rng) -> Draft:
    """Given s, z and the whole length L; asked: the least n: (2 z s/L)^2, rounded up."""
    spread, z, margin = _goal(rng)
    length = 2 * margin
    answer = _least((2 * z * spread) ** 2, length)

    def verify() -> str:
        equal(answer, _enough((z * spread) ** 2, margin))
        return _BY_STEPS

    prompt = (
        f"The {_LEVELS[z]}% confidence interval for the mean of a population goes {_FOR_A_MEAN}, "
        f"with $z = {decimal(z)}$, where $\\bar{{x}}$ is the sample mean, $\\sigma = {spread}$ is "
        "the known standard deviation of the population and $n$ is the number of independent "
        "observations. What is the least $n$ for which the length of the interval, from its lower "
        f"end to its upper end, is at most {decimal(length)}?"
    )
    return number(prompt, answer, verify)


def _saved_by_planning(rng: Rng) -> Draft:
    """Given a planning value p instead of 0.5; asked: by how much the least n is smaller."""
    share, z, margin = _planned(rng)
    if share == Fraction(1, 2):
        raise Retry
    safe, planned = z**2 / 4, z**2 * share * (1 - share)
    answer = _least(safe, margin) - _least(planned, margin)

    def verify() -> str:
        equal(answer, _enough(safe, margin) - _enough(planned, margin))
        return _BY_STEPS

    prompt = (
        "The share of a population that is in favour of a plan is estimated from a random sample "
        f"of $n$ people. The margin of error is {_MARGIN_OF_A_SHARE}, with $z = {decimal(z)}$ and "
        f"a planning value $p$. The margin of error is to be at most {decimal(margin)}. By how "
        f"much is the least possible $n$ for the planning value $p = {decimal(share)}$ smaller "
        f"than the least possible $n$ for $p = {decimal(Fraction(1, 2))}$?"
    )
    return number(prompt, answer, verify)


def _more_for_a_share(rng: Rng) -> Draft:
    """Given a first sample with its share, z and E; asked: how many more people."""
    share, z, margin = _planned(rng)
    needed = _least(z**2 * share * (1 - share), margin)
    first = 20 * rng.randint(1, 15)
    if first >= needed - 3:
        raise Retry
    answer = needed - first

    def verify() -> str:
        square = z**2 * share * (1 - share)
        holds(square / (first + answer) <= margin**2, "so many more are enough")
        holds(square / (first + answer - 1) > margin**2, "one less is not enough")
        return "the rounded-up solution less the first sample against a test of the last step"

    prompt = (
        f"In a first random sample of {first} people, {int(first * share)} are in favour of a "
        "plan. The share of the whole population in favour is to be estimated from this sample "
        "and further people together, $n$ people in all. The margin of error is "
        f"{_MARGIN_OF_A_SHARE}, with $z = {decimal(z)}$ and with the share in the first sample as "
        "the planning value $p$. What is the least number of further people for which the margin "
        f"of error is at most {decimal(margin)}?"
    )
    return number(prompt, answer, verify)


def _size_after_a_pilot(rng: Rng) -> Draft:
    """Given a pilot sample, z and E; asked: the least n with its sample deviation for s."""
    values = _values(rng, rng.randint(4, 5), 5, 40)
    z, margin = rng.choice(tuple(_LEVELS)), Fraction(rng.randint(2, 12), 4)
    square = z**2 * squares(values) / (len(values) - 1)
    answer = _least(square, margin)

    def verify() -> str:
        equal(answer, _enough(z**2 * squares_by_pairs(values) / (len(values) - 1), margin))
        return "deviations from the mean and a solved inequality against pairs and larger samples"

    prompt = (
        f"A first small sample has the values {listed(values)}. Let $s$ be its "
        f"{_SAMPLE_DEVIATION}. In a new study with $n$ independent observations, the margin of "
        f"error for the mean is $z \\frac{{s}}{{\\sqrt{{n}}}}$, with $z = {decimal(z)}$ and this "
        "value of $s$ from the first sample. What is the least $n$ for which the margin of error "
        f"is at most {decimal(margin)}?"
    )
    return number(prompt, answer, verify)


def _size_for_two_groups(rng: Rng) -> Draft:
    """Given two deviations, z and E; asked: the least equal size: z^2(s^2 + t^2)/E^2."""
    spread, z, margin = _goal(rng)
    other = rng.randint(3, 50)
    if spread == other:
        raise Retry
    square = z**2 * (spread**2 + other**2)
    answer = _least(square, margin)

    def verify() -> str:
        # The variance of a difference of two values with these deviations, from its cases.
        cases = [a * spread - b * other for a, b in product((-1, 1), repeat=2)]
        equal(answer, _enough(z**2 * squares(cases) / 4, margin))
        return _BY_STEPS

    prompt = (
        "The difference of the means of two populations is estimated by the difference of the "
        "means of two independent samples with $n$ independent observations each. The known "
        f"standard deviations of the populations are {spread} and {other}. The margin of error is "
        "$z$ times the standard deviation of the difference of the sample means, with $z = "
        f"{decimal(z)}$. What is the least $n$, the size of each sample, for which the margin of "
        f"error is at most {decimal(margin)}?"
    )
    return number(prompt, answer, verify)


def _size_for_two_goals(rng: Rng) -> Draft:
    """Given a goal for a mean and one for a share; asked: the least n for both: the larger one."""
    spread, z, margin = _goal(rng)
    share, _, other = _planned(rng)
    first = _least((z * spread) ** 2, margin)
    second = _least(z**2 * share * (1 - share), other)
    if first == second or max(first, second) > 4 * min(first, second):
        raise Retry
    answer = max(first, second)

    def verify() -> str:
        for n, enough in ((answer, True), (answer - 1, False)):
            one = (z * spread) ** 2 / n <= margin**2
            two = z**2 * share * (1 - share) / n <= other**2
            holds((one and two) == enough, "this is the least number for both goals")
        return (
            "the larger of two rounded-up solutions against a test of both goals at the last step"
        )

    prompt = (
        "In one survey, $n$ people are chosen independently and at random. The mean of a quantity "
        f"with known standard deviation $\\sigma = {spread}$ is estimated with the margin of error "
        "$z \\frac{\\sigma}{\\sqrt{n}}$, and a share with the planning value $p = "
        f"{decimal(share)}$ is estimated with the margin of error {_MARGIN_OF_A_SHARE}; both times "
        f"$z = {decimal(z)}$. What is the least $n$ for which the first margin of error is at most "
        f"{decimal(margin)} and the second is at most {decimal(other)}?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "sample_sizes")
def sample_sizes(rng: Rng, level: int) -> Draft:
    """The least number of observations for a wanted margin of error."""
    return drawn(
        rng,
        {
            1: (_size_for_a_mean, _size_for_a_share, _size_for_an_error),
            2: (_more_for_a_mean, _size_for_a_length, _saved_by_planning),
            3: (
                _more_for_a_share,
                _size_after_a_pilot,
                _size_for_two_groups,
                _size_for_two_goals,
            ),
        }[level],
    )


# --------------------------------------------------------------------------
# Test statistics
# --------------------------------------------------------------------------


def _sign_and_square(value: Any, square: Any, positive: bool) -> None:
    """Require a statistic to have a given square and a given sign."""
    equal(sp.sympify(rational(value) if isinstance(value, Fraction) else value) ** 2, square)
    holds(bool(value > 0) == positive, "the statistic has the sign of the difference")


def _z_of_a_mean(rng: Rng) -> Draft:
    """Given m0, s, n and the sample mean; asked: z = (x - m0)/(s/sqrt(n))."""
    mean, spread, size = rng.randint(20, 200), rng.randint(2, 30), rng.choice(_SQUARES)
    seen = mean + Fraction(rng.nonzero(-40, 40), rng.choice((2, 5, 10)))
    answer = (seen - mean) * math.isqrt(size) / spread
    if not Fraction(1, 2) < abs(answer) < 5:
        raise Retry

    def verify() -> str:
        _sign_and_square(answer, (seen - mean) ** 2 / spread_of_mean(spread, size), seen > mean)
        return "the formula for z against the variance of the mean, summed over all cases"

    prompt = (
        f"The null hypothesis is that a population has mean $\\mu_0 = {mean}$. The population has "
        f"known standard deviation $\\sigma = {spread}$. A sample of $n = {size}$ independent "
        f"observations has mean $\\bar{{x}} = {decimal(seen)}$. What is the value of the test "
        "statistic $z = \\frac{\\bar{x} - \\mu_0}{\\sigma / \\sqrt{n}}$?"
    )
    return number(prompt, answer, verify)


def _z_of_a_share(rng: Rng) -> Draft:
    """Given p0, n and a count; asked: z = (p - p0)/sqrt(p0(1 - p0)/n)."""
    share = Fraction(rng.choice((10, 20, 25, 36, 40, 50, 60, 64, 75, 80, 90)), 100)
    size = rng.choice((50, 100, 150, 200, 225, 400, 600, 900))
    expected = size * share
    count = math.floor(expected) + rng.nonzero(-40, 40)
    if not 0 < count < size or expected < 10 or size - expected < 10:
        raise Retry
    variance = size * share * (1 - share)
    answer = rational(count - expected) / _root(variance)
    if not 0.5 < abs(float(answer)) < 5:
        raise Retry

    def verify() -> str:
        found = Fraction(count - expected) ** 2 / spread_of_count(share, size)
        _sign_and_square(answer, found, count > expected)
        return "the formula for z against the variance of the count, summed over its values"

    prompt = (
        f"The null hypothesis is that a share of $p_0 = {decimal(share)}$ of a population has a "
        f"certain property. In a random sample of $n = {size}$ people, {count} have it; "
        "$\\hat{p}$ is their share in the sample. What is the value of the test statistic $z = "
        "\\frac{\\hat{p} - p_0}{\\sqrt{p_0 (1 - p_0) / n}}$?"
    )
    return number(prompt, answer, verify)


_T_TEXT = "What is the value of the test statistic $t = \\frac{\\bar{x} - \\mu_0}{s / \\sqrt{n}}$"


def _t_from_summary(rng: Rng) -> Draft:
    """Given m0, the sample mean, s and n; asked: t = (x - m0)/(s/sqrt(n))."""
    mean, spread, size = rng.randint(10, 100), rng.randint(2, 20), rng.randint(5, 25)
    seen = mean + Fraction(rng.nonzero(-20, 20), 2)
    answer = rational(seen - mean) * sp.sqrt(size) / spread
    if not 0.5 < abs(float(answer)) < 5:
        raise Retry

    def verify() -> str:
        # A sample with this mean and this deviation, tested from its values.
        values = group_like(size, seen, (size - 1) * spread**2)
        nearly(answer, _t_of([value - mean for value in values]))
        return "the formula for t against the values of a sample with this mean and deviation"

    prompt = (
        f"The null hypothesis is that a population has mean $\\mu_0 = {mean}$. A sample of $n = "
        f"{size}$ independent observations has mean $\\bar{{x}} = {decimal(seen)}$ and sample "
        f"standard deviation $s = {spread}$; the divisor of the sample variance is the number of "
        f"values minus 1. {_T_TEXT}?"
    )
    return number(prompt, answer, verify)


def _t_of(off: Sequence[Any]) -> Any:
    """Return t for the mean 0 from the values themselves: S1 over the root of what is left.

    With the sum S1 and the sum of squares S2, t^2 = (n - 1) S1^2/(n S2 - S1^2).
    """
    size = len(off)
    first, second = mpf(sum(off)), mpf(sum(value * value for value in off))
    return first * mp.sqrt((size - 1) / (size * second - first**2))


def _z_of_two_means(rng: Rng) -> Draft:
    """Given two samples; asked: z = (x - y)/sqrt(s^2/m + t^2/n)."""
    sizes = (10, 12, 15, 16, 18, 20, 24, 25, 30, 32, 36, 40, 45, 48, 50, 60, 64, 72, 75, 80, 90)
    (s, m), (t, n) = [(rng.randint(2, 30), rng.choice(sizes)) for _ in range(2)]
    first, second = rng.randint(40, 120), rng.randint(40, 120)
    variance = Fraction(s * s, m) + Fraction(t * t, n)
    if first == second or s == t or variance.numerator * variance.denominator > 5000:
        raise Retry
    answer = sp.Integer(first - second) / _root(variance)
    if not 0.5 < abs(float(answer)) < 6:
        raise Retry

    def verify() -> str:
        found = (first - second) ** 2 / (spread_of_mean(s, m) + spread_of_mean(t, n))
        _sign_and_square(answer, found, first > second)
        return "the formula for z against both variances, summed over all cases"

    prompt = (
        f"Two independent samples are taken. The first has $m = {m}$ independent observations and "
        f"mean $\\bar{{x}} = {first}$, from a population with known standard deviation $\\sigma_1 "
        f"= {s}$. The second has $n = {n}$ independent observations and mean $\\bar{{y}} = "
        f"{second}$, from a population with known standard deviation $\\sigma_2 = {t}$. What is "
        "the value of the test statistic $z = \\frac{\\bar{x} - "
        "\\bar{y}}{\\sqrt{\\sigma_1^2 / m + \\sigma_2^2 / n}}$?"
    )
    return number(prompt, answer, verify)


def _t_value(off: Sequence[int]) -> Any:
    """Return the exact t statistic of a list for the mean 0, by the formula of the course."""
    size = len(off)
    variance = squares(off) / (size - 1)
    if sum(off) == 0 or variance == 0:
        raise Retry
    found = rational(average(off)) * sp.sqrt(size) / _root(variance)
    if abs(float(found)) > 12:
        raise Retry
    return found


_BY_TWO_SUMS = "the mean over its standard error against the sum and the sum of squares alone"


def _t_of_differences(rng: Rng) -> Draft:
    """Given 4 to 6 paired differences; asked: t = d/(s/sqrt(n)): a root."""
    off = [rng.randint(-4, 9) for _ in range(rng.randint(4, 6))]
    answer = _t_value(off)

    def verify() -> str:
        nearly(answer, _t_of(off))
        return _BY_TWO_SUMS

    prompt = (
        f"For $n = {len(off)}$ people a value is measured before and after a training course. The "
        f"differences, after minus before, are {listed(off)}. Let $\\bar{{d}}$ be the mean of the "
        f"differences and $s$ their {_SAMPLE_DEVIATION}. What is the value of the test statistic "
        "$t = \\frac{\\bar{d}}{s / \\sqrt{n}}$?"
    )
    return number(prompt, answer, verify)


def _t_of_a_list(rng: Rng) -> Draft:
    """Given 4 to 6 values and m0; asked: t = (x - m0)/(s/sqrt(n)): a root."""
    values = _values(rng, rng.randint(4, 6), 5, 25)
    mean = rng.randint(5, 25)
    off = [value - mean for value in values]
    answer = _t_value(off)

    def verify() -> str:
        nearly(answer, _t_of(off))
        return _BY_TWO_SUMS

    prompt = (
        f"The null hypothesis is that a population has mean $\\mu_0 = {mean}$. A sample of $n = "
        f"{len(values)}$ independent observations has the values {listed(values)}. Let "
        f"$\\bar{{x}}$ be its mean and $s$ its {_SAMPLE_DEVIATION}. {_T_TEXT}?"
    )
    return number(prompt, answer, verify)


def _least_mean_to_reject(rng: Rng) -> Draft:
    """Given m0, s, n and the critical value; asked: the least mean: m0 + c s/sqrt(n)."""
    mean, spread, size = rng.randint(20, 200), rng.randint(2, 40), rng.choice(_SQUARES)
    critical = rng.choice(_Z)
    above = rng.chance(2, 3)
    step = critical * Fraction(spread, math.isqrt(size))
    answer = mean + step if above else mean - step

    def verify() -> str:
        found = (answer - mean) ** 2 / spread_of_mean(spread, size)
        _sign_and_square(critical if above else -critical, found, answer > mean)
        return "a solved equation against the variance of the mean, summed over all cases"

    rule = f"at least {decimal(critical)}" if above else f"at most ${decimal(-critical)}$"
    prompt = (
        f"The null hypothesis is that a population has mean $\\mu_0 = {mean}$. The population has "
        f"known standard deviation $\\sigma = {spread}$, and the sample has $n = {size}$ "
        "independent observations with mean $\\bar{x}$. The null hypothesis is rejected exactly "
        "when the test statistic $z = \\frac{\\bar{x} - \\mu_0}{\\sigma / \\sqrt{n}}$ is "
        f"{rule}. What is the {'least' if above else 'greatest'} sample mean $\\bar{{x}}$ for "
        "which it is rejected?"
    )
    return number(prompt, answer, verify)


def _before_and_after(rng: Rng) -> Draft:
    """Given the values before and after of 4 or 5 people; asked: t of the differences."""
    before = _values(rng, rng.randint(4, 5), 10, 30)
    after = [value + rng.randint(-3, 7) for value in before]
    off = [b - a for a, b in zip(before, after, strict=True)]
    answer = _t_value(off)

    def verify() -> str:
        nearly(answer, _t_of(off))
        return _BY_TWO_SUMS

    prompt = (
        f"For $n = {len(off)}$ people a value is measured before and after a training course. The "
        f"values before are {listed(before)}, and the values after, for the same people in the "
        f"same order, are {listed(after)}. For each person let $d$ be the value after minus the "
        "value before. Let $\\bar{d}$ be the mean of these differences and $s$ their "
        f"{_SAMPLE_DEVIATION}. What is the value of the test statistic $t = "
        "\\frac{\\bar{d}}{s / \\sqrt{n}}$?"
    )
    return number(prompt, answer, verify)


def _least_count_to_reject(rng: Rng) -> Draft:
    """Given p0, n and the critical value; asked: the least count that is rejected: rounded up."""
    share = Fraction(5 * rng.randint(2, 18), 100)
    size, critical = 10 * rng.randint(5, 40), rng.choice(_Z)
    expected, variance = size * share, size * share * (1 - share)
    border = float(expected) + float(critical) * math.sqrt(variance)
    answer = math.ceil(border)
    if variance < 10 or answer > size - 5 or abs(border - round(border)) < 0.01:
        raise Retry

    def verify() -> str:
        found = [
            count
            for count in range(size + 1)
            if count > expected and (count - expected) ** 2 >= critical**2 * variance
        ]
        equal(answer, found[0])
        return "a solved inequality, rounded up, against a test of each count, one after another"

    prompt = (
        f"The null hypothesis is that a share of $p_0 = {decimal(share)}$ of a population has a "
        f"certain property. In a random sample of $n = {size}$ people, $\\hat{{p}}$ is the share "
        "of those who have it. The null hypothesis is rejected exactly when the test statistic $z "
        "= \\frac{\\hat{p} - p_0}{\\sqrt{p_0 (1 - p_0) / n}}$ is at least "
        f"{decimal(critical)}. What is the least number of people with the property in the sample "
        "for which it is rejected?"
    )
    return number(prompt, answer, verify)


def _small_groups(rng: Rng, count: int, low: int, high: int) -> list[list[int]]:
    """Draw some small groups of values, not all with one mean, each with a spread."""
    groups = []
    for _ in range(count):
        centre = rng.randint(4, 16)
        groups.append([centre + rng.randint(-3, 3) for _ in range(rng.randint(low, high))])
    if len({average(group) for group in groups}) == 1 or any(len(set(g)) == 1 for g in groups):
        raise Retry
    return groups


def _pooled(rng: Rng) -> Draft:
    """Given two small samples; asked: t with the pooled variance: a root."""
    first, second = _small_groups(rng, 2, 3, 5)
    m, n = len(first), len(second)
    pooled = (squares(first) + squares(second)) / (m + n - 2)
    gap = average(first) - average(second)
    answer = rational(gap) / _root(pooled * (Fraction(1, m) + Fraction(1, n)))

    def verify() -> str:
        # The square of t is F for two groups: what the groups take off the total.
        within = squares_by_pairs(first) + squares_by_pairs(second)
        between = squares_by_pairs([*first, *second]) - within
        _sign_and_square(answer, between / (within / (m + n - 2)), gap > 0)
        return "the pooled formula against the analysis of variance, where t² = F"

    prompt = (
        "Two independent samples are taken from two populations with equal variances. The first "
        f"sample has the $m = {m}$ values {listed(first)}; the second has the $n = {n}$ values "
        f"{listed(second)}. Let $\\bar{{x}}$ and $\\bar{{y}}$ be their means. The pooled variance "
        "$s_p^2$ is the sum of the squared deviations of all values, each from the mean of its "
        "own sample, divided by $m + n - 2$. What is the value of the test statistic $t = "
        "\\frac{\\bar{x} - \\bar{y}}{\\sqrt{s_p^2 (1 / m + 1 / n)}}$?"
    )
    return number(prompt, answer, verify)


def _z_of_two_shares(rng: Rng) -> Draft:
    """Given two counts; asked: z with the share of both samples together: a root."""
    m, n = 10 * rng.randint(4, 30), 10 * rng.randint(4, 30)
    first, second = rng.randint(10, m - 10), rng.randint(10, n - 10)
    share = Fraction(first + second, m + n)
    gap = Fraction(first, m) - Fraction(second, n)
    if gap == 0 or share.denominator > 20:
        raise Retry
    answer = rational(gap) / _root(share * (1 - share) * (Fraction(1, m) + Fraction(1, n)))
    if not 0.5 < abs(float(answer)) < 5:
        raise Retry

    def verify() -> str:
        # The square of z is the chi-square statistic of the 2 by 2 table.
        table = [[first, m - first], [second, n - second]]
        _sign_and_square(answer, _by_table(table), gap > 0)
        return "the formula for z against the chi-square statistic of the table, where z² = χ²"

    prompt = (
        f"In a random sample of $m = {m}$ people from one city, {first} are in favour of a plan; "
        f"in an independent random sample of $n = {n}$ people from another city, {second} are in "
        "favour. Let $\\hat{p}_1$ and $\\hat{p}_2$ be the shares in the two samples, and "
        "$\\hat{p}$ the share in both samples together. What is the value of the test statistic "
        "$z = \\frac{\\hat{p}_1 - \\hat{p}_2}{\\sqrt{\\hat{p} (1 - \\hat{p}) (1 / m + "
        "1 / n)}}$?"
    )
    return number(prompt, answer, verify)


def _size_to_reject(rng: Rng) -> Draft:
    """Given m0, s, a sample mean and the critical value; asked: the least n that is rejected."""
    mean, spread, critical = rng.randint(20, 200), rng.randint(4, 40), rng.choice(_Z)
    gap = Fraction(rng.randint(2, 30), 2)
    answer = _least((critical * spread) ** 2, gap)

    def verify() -> str:
        equal(answer, _enough((critical * spread) ** 2, gap))
        return _BY_STEPS

    prompt = (
        f"The null hypothesis is that a population has mean $\\mu_0 = {mean}$. The population has "
        f"known standard deviation $\\sigma = {spread}$. The null hypothesis is rejected exactly "
        "when the test statistic $z = \\frac{\\bar{x} - \\mu_0}{\\sigma / \\sqrt{n}}$ of "
        f"$n$ independent observations with mean $\\bar{{x}}$ is at least {decimal(critical)}. "
        f"What is the least $n$ for which a sample mean of $\\bar{{x}} = {decimal(mean + gap)}$ "
        "leads to rejection?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "test_statistics")
def test_statistics(rng: Rng, level: int) -> Draft:
    """The z and t statistics of the usual tests, and the values that lead to rejection."""
    return drawn(
        rng,
        {
            1: (_z_of_a_mean, _z_of_a_share, _t_from_summary),
            2: (_z_of_two_means, _t_of_differences, _t_of_a_list, _least_mean_to_reject),
            3: (
                _before_and_after,
                _least_count_to_reject,
                _pooled,
                _z_of_two_shares,
                _size_to_reject,
            ),
        }[level],
    )


# --------------------------------------------------------------------------
# Chi-square statistics
# --------------------------------------------------------------------------

_CHI = (
    "The chi-square statistic is the sum of $\\frac{(O - E)^2}{E}$ over all classes, where "
    "$O$ is the observed and $E$ the expected number."
)
_CHI_TABLE = (
    "The chi-square statistic is the sum of $\\frac{(O - E)^2}{E}$ over all cells of the "
    "table, without a correction for continuity, where $O$ is the observed number and $E$ the "
    "number expected if the two features are independent, with the row totals and column totals "
    "of the table."
)
_BY_SQUARES = "the sum of (O − E)²/E against the sum of O²/E less the number of observations"


def _chi(observed: Sequence[int], expected: Sequence[Fraction]) -> Fraction:
    pairs = zip(observed, expected, strict=True)
    return sum(((o - e) ** 2 / e for o, e in pairs), Fraction(0))


def _chi_by_squares(observed: Sequence[int], expected: Sequence[Fraction]) -> Fraction:
    pairs = zip(observed, expected, strict=True)
    return sum((o * o / e for o, e in pairs), Fraction(0)) - sum(observed)


def _independent(table: Sequence[Sequence[int]]) -> list[list[Fraction]]:
    """Return the numbers that are expected if rows and columns are independent."""
    rows, columns = (
        [sum(row) for row in table],
        [sum(column) for column in zip(*table, strict=True)],
    )
    return [[Fraction(row * column, sum(rows)) for column in columns] for row in rows]


def _chi_of_table(table: Sequence[Sequence[int]]) -> Fraction:
    expected = _independent(table)
    return sum(
        (_chi(row, wanted) for row, wanted in zip(table, expected, strict=True)), Fraction(0)
    )


def _by_table(table: Sequence[Sequence[int]]) -> Fraction:
    """Return the same without any expected number: N (sum of O^2/(row column) - 1)."""
    rows, columns = (
        [sum(row) for row in table],
        [sum(column) for column in zip(*table, strict=True)],
    )
    found = sum(
        Fraction(count * count, rows[i] * columns[j])
        for i, row in enumerate(table)
        for j, count in enumerate(row)
    )
    return sum(rows) * (found - 1)


def _claimed(rng: Rng, kinds: int) -> tuple[list[int], int, list[Fraction]]:
    """Draw a claimed ratio, a number of observations and the numbers expected by it."""
    ratio = [rng.randint(1, 5) for _ in range(kinds)]
    size = 10 * rng.randint(6, 30)
    expected = [Fraction(size * part, sum(ratio)) for part in ratio]
    if len(set(ratio)) == 1 or math.gcd(*ratio) > 1 or any(e.denominator > 1 for e in expected):
        raise Retry
    if min(expected) < 5:
        raise Retry
    return ratio, size, expected


def _around(rng: Rng, expected: Sequence[Fraction]) -> list[int]:
    """Draw observed numbers near the expected ones, with the same total."""
    off = [rng.randint(-8, 8) for _ in expected[1:]]
    off.append(-sum(off))
    observed = [int(e) + d for e, d in zip(expected, off, strict=True)]
    if not any(off) or min(observed) < 1 or abs(off[-1]) > 12:
        raise Retry
    return observed


_KINDS = ("A", "B", "C", "D")


def _ratio_text(ratio: Sequence[int]) -> str:
    names = joined(_KINDS[: len(ratio)])
    return (
        f"By a theory, the types {names} of a plant occur in the ratio "
        f"{' : '.join(str(part) for part in ratio)}, in this order."
    )


def _seen_text(observed: Sequence[int]) -> str:
    named = [f"{count} of type {name}" for count, name in zip(observed, _KINDS, strict=False)]
    return f"Among {sum(observed)} plants there are {joined(named)}."


def _expected_in_class(rng: Rng) -> Draft:
    """Given a ratio and N; asked: the expected number in one class: N times its share."""
    ratio, size, _ = _claimed(rng, rng.randint(3, 4))
    k = rng.below(len(ratio))
    answer = size * Fraction(ratio[k], sum(ratio))

    def verify() -> str:
        # One full set of plants after another, each in the given ratio.
        sets, left = 0, size
        while left > 0:
            sets, left = sets + 1, left - sum(ratio)
        equal(left, 0)
        equal(answer, sets * ratio[k])
        return "N times a share against a count of full sets in the given ratio"

    prompt = (
        f"{_ratio_text(ratio)} The theory is tested with {size} plants. What is the expected "
        f"number of plants of type {_KINDS[k]} among them, if the theory is right?"
    )
    return number(prompt, answer, verify)


def _two_by_two(rng: Rng, columns: int = 2) -> list[list[int]]:
    """Draw a table with two rows and round totals, so that its statistic is a short fraction."""
    sums = [10 * rng.randint(3, 9) for _ in range(columns)]
    above = [rng.randint(8, value - 8) for value in sums[1:]]
    above.insert(0, 10 * rng.randint(3, sum(sums) // 10 - 3) - sum(above))
    table = [above, [value - count for value, count in zip(sums, above, strict=True)]]
    if min(map(min, table)) < 8 or sum(table[0]) == sum(table[1]):
        raise Retry
    # The statistic is a fraction over the product of all totals; it has to stay short.
    found = _by_table(table)
    if found == 0 or found.numerator > 99_999 or found.denominator > 9_999:
        raise Retry
    return table


def _table_text(table: Sequence[Sequence[int]]) -> str:
    """Return a table in sentences: two groups of people, and what they prefer."""
    drinks = ("tea", "coffee", "water")[: len(table[0])]
    rows = []
    for name, row in zip(("adults", "children"), table, strict=True):
        named = joined([
            f"{count} prefer {drink}" for count, drink in zip(row, drinks, strict=True)
        ])
        rows.append(f"Of {sum(row)} {name}, {named}.")
    return " ".join(rows)


def _expected_in_cell(rng: Rng) -> Draft:
    """Given a 2 by 2 table; asked: an expected number: row total times column total over N."""
    table = [[rng.randint(8, 60) for _ in range(2)] for _ in range(2)]
    if sum(map(sum, table)) % 10 or table[0][0] * table[1][1] == table[0][1] * table[1][0]:
        raise Retry
    i, j = rng.below(2), rng.below(2)
    answer = _independent(table)[i][j]

    def verify() -> str:
        # With this number in the cell, the totals fill the table, and its rows are proportional.
        row, column = sum(table[i]), table[0][j] + table[1][j]
        beside, below = row - answer, column - answer
        across = sum(map(sum, table)) - row - below
        equal(answer * across, beside * below)
        return "row total times column total over N against a table with proportional rows"

    who, what = ("adults", "children")[i], ("tea", "coffee")[j]
    prompt = (
        f"{_table_text(table)} The totals of the two groups and of the two drinks are kept. What "
        f"is the expected number of {who} who prefer {what}, if the preferred drink is independent "
        "of the group?"
    )
    return number(prompt, answer, verify)


def _equal_classes(rng: Rng, kinds: int) -> Draft:
    size = kinds * rng.randint(8, 40)
    expected = [Fraction(size, kinds)] * kinds
    observed = _around(rng, expected)
    answer = _chi(observed, expected)

    def verify() -> str:
        equal(answer, _chi_by_squares(observed, expected))
        return _BY_SQUARES

    named = [f"{count} in class {name}" for count, name in zip(observed, _KINDS, strict=False)]
    prompt = (
        f"Each of {size} observations falls into one of {word(kinds)} classes. The observed "
        f"numbers are {joined(named)}. The null hypothesis is that all {word(kinds)} classes have "
        f"the same probability. {_CHI} What is the value of the chi-square statistic?"
    )
    return number(prompt, answer, verify)


def _three_equal_classes(rng: Rng) -> Draft:
    """Given three counts, equal shares; asked: the statistic: the sum of (O - E)^2/E."""
    return _equal_classes(rng, 3)


def _four_equal_classes(rng: Rng) -> Draft:
    """Given four counts, equal shares; asked: the statistic: the sum of (O - E)^2/E."""
    return _equal_classes(rng, 4)


def _part_of_the_statistic(rng: Rng) -> Draft:
    """Given a ratio and the count of one class; asked: its part of the statistic: (O - E)^2/E."""
    ratio, size, expected = _claimed(rng, 3)
    k = rng.below(3)
    seen = int(expected[k]) + rng.nonzero(-9, 9)
    answer = (seen - expected[k]) ** 2 / expected[k]
    if seen < 1:
        raise Retry

    def verify() -> str:
        # (O - E)^2/E = O^2/E - 2 O + E, with the class counted plant by plant.
        share = Fraction(ratio[k], sum(ratio))
        equal(answer, seen * seen / (size * share) - 2 * seen + size * share)
        return "(O − E)²/E against O²/E − 2O + E"

    prompt = (
        f"{_ratio_text(ratio)} Among {size} plants there are {seen} of type {_KINDS[k]}. {_CHI} "
        f"What does the class of type {_KINDS[k]} alone add to the chi-square statistic?"
    )
    return number(prompt, answer, verify)


def _statistic_of_a_ratio(rng: Rng) -> Draft:
    """Given a ratio and 3 or 4 counts; asked: the statistic: the sum of (O - E)^2/E."""
    ratio, _, expected = _claimed(rng, rng.randint(3, 4))
    observed = _around(rng, expected)
    answer = _chi(observed, expected)
    if answer.denominator > 2000:
        raise Retry

    def verify() -> str:
        equal(answer, _chi_by_squares(observed, expected))
        return _BY_SQUARES

    prompt = (
        f"{_ratio_text(ratio)} {_seen_text(observed)} {_CHI} What is the value of the chi-square "
        "statistic for the test of the theory?"
    )
    return number(prompt, answer, verify)


def _statistic_of_two_by_two(rng: Rng) -> Draft:
    """Given a 2 by 2 table; asked: the statistic: the sum of (O - E)^2/E over the cells."""
    table = _two_by_two(rng)
    answer = _chi_of_table(table)

    def verify() -> str:
        (a, b), (c, d) = table
        below = (a + b) * (c + d) * (a + c) * (b + d)
        equal(answer, Fraction((a + b + c + d) * (a * d - b * c) ** 2, below))
        return "the sum over the four cells against N(ad − bc)² over the product of the totals"

    prompt = (
        f"{_table_text(table)} The two features are the group and the preferred drink. "
        f"{_CHI_TABLE} What is the value of the chi-square statistic?"
    )
    return number(prompt, answer, verify)


def _statistic_and_freedom(rng: Rng) -> Draft:
    """Given 3 or 4 counts and a ratio; asked: the statistic and its degrees of freedom: k - 1."""
    ratio, _, expected = _claimed(rng, rng.randint(3, 4))
    observed = _around(rng, expected)
    answer, freedom = _chi(observed, expected), len(ratio) - 1
    if answer.denominator > 2000:
        raise Retry

    def verify() -> str:
        equal(answer, _chi_by_squares(observed, expected))
        # The deviations O - E add up to 0, and no other equation holds for them.
        equal(freedom, len(ratio) - sp.ones(1, len(ratio)).rank())
        return f"{_BY_SQUARES}; the classes less the rank of their equations"

    prompt = (
        f"{_ratio_text(ratio)} {_seen_text(observed)} {_CHI} For the test of the theory, in which "
        "no parameter is estimated from the data, let $q$ be the value of the chi-square "
        "statistic and $f$ its number of degrees of freedom."
    )
    return several(prompt, ("q", "f"), (answer, freedom), verify, repeats=True)


def _statistic_of_two_by_three(rng: Rng) -> Draft:
    """Given a 2 by 3 table; asked: the statistic: the sum of (O - E)^2/E over six cells."""
    table = _two_by_two(rng, 3)
    answer = _chi_of_table(table)

    def verify() -> str:
        equal(answer, _by_table(table))
        return "the sum over the six cells against N(Σ O²/(row · column) − 1)"

    prompt = (
        f"{_table_text(table)} The two features are the group and the preferred drink. "
        f"{_CHI_TABLE} What is the value of the chi-square statistic?"
    )
    return number(prompt, answer, verify)


def _table_and_freedom(rng: Rng) -> Draft:
    """Given a 2 by 2 or 2 by 3 table; asked: the statistic and (r - 1)(c - 1)."""
    table = _two_by_two(rng, rng.randint(2, 3))
    answer, columns = _chi_of_table(table), len(table[0])
    freedom = columns - 1

    def verify() -> str:
        equal(answer, _by_table(table))
        # The cells less the rank of the equations for the totals of rows and columns.
        rows = [[int(k // columns == i) for k in range(2 * columns)] for i in range(2)]
        rows += [[int(k % columns == j) for k in range(2 * columns)] for j in range(columns)]
        equal(freedom, 2 * columns - sp.Matrix(rows).rank())
        return "the sum over the cells and (r − 1)(c − 1) against the totals and their equations"

    prompt = (
        f"{_table_text(table)} The two features are the group and the preferred drink. "
        f"{_CHI_TABLE} For the test of independence, let $q$ be the value of the chi-square "
        "statistic and $f$ its number of degrees of freedom."
    )
    return several(prompt, ("q", "f"), (answer, freedom), verify, repeats=True)


def _count_behind(rng: Rng) -> Draft:
    """Given the statistic for a coin and more heads than tails; asked: the number of heads."""
    half, off = 5 * rng.randint(4, 40), rng.randint(3, 25)
    if off >= half:
        raise Retry
    size, statistic = 2 * half, Fraction(2 * off * off, half)
    if statistic.denominator % 3 == 0 or (10_000 * statistic).denominator != 1:
        raise Retry
    # (O - E)^2/E twice, with E = N/2.
    answer = half + sp.sqrt(rational(statistic * half / 2))

    def verify() -> str:
        fair = [Fraction(half)] * 2
        found = [
            heads
            for heads in range(half + 1, size + 1)
            if _chi_by_squares([heads, size - heads], fair) == statistic
        ]
        holds(found == [answer], "one number of heads alone fits")
        return "a solved equation against a search of all numbers of heads above one half"

    prompt = (
        f"A coin is tossed {size} times, and it shows more heads than tails. The null hypothesis "
        "is that the coin is fair. There are two classes, heads and tails, and the chi-square "
        "statistic is the sum of $\\frac{(O - E)^2}{E}$ over both classes, where $O$ is the "
        f"observed and $E$ the expected number. Its value is {decimal(statistic)}. How many heads "
        "are there?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "chi_square_statistics")
def chi_square_statistics(rng: Rng, level: int) -> Draft:
    """Chi-square statistics for given shares and for the independence of two features."""
    return drawn(
        rng,
        {
            1: (
                _expected_in_class,
                _expected_in_cell,
                _three_equal_classes,
                _part_of_the_statistic,
            ),
            2: (
                _four_equal_classes,
                _statistic_of_a_ratio,
                _statistic_of_two_by_two,
                _statistic_and_freedom,
            ),
            3: (_statistic_of_two_by_three, _table_and_freedom, _count_behind),
        }[level],
    )


# --------------------------------------------------------------------------
# Analysis of variance
# --------------------------------------------------------------------------

_BETWEEN = (
    "the sum of squares between the groups (for each group, its size times the squared difference "
    "between its mean and the mean of all values, added up over the groups)"
)
_WITHIN_GROUPS = (
    "the sum of squares within the groups (the squared difference between each value and the mean "
    "of its own group, added up over all values)"
)
_F = (
    "The F statistic of the one-way analysis of variance is the mean square between the groups "
    "divided by the mean square within the groups; a mean square is a sum of squares divided by "
    "its degrees of freedom. Between the groups, these are the number of groups minus 1; within "
    "the groups, they are the number of all values minus the number of groups."
)
_FROM_PAIRS = "deviations from the means against squared differences of all pairs of values"


def _groups_text(groups: Sequence[Sequence[int]]) -> str:
    named = [f"group {k} has the values {listed(g)}" for k, g in enumerate(groups, start=1)]
    text = "; ".join(named)
    return f"{text[0].upper()}{text[1:]}."


def _flat(groups: Sequence[Sequence[Any]]) -> list[Any]:
    return [value for group in groups for value in group]


def _sums(groups: Sequence[Sequence[int]]) -> tuple[Fraction, Fraction]:
    """Return the sums of squares between and within the groups, from the means."""
    centre = average(_flat(groups))
    between = sum((len(g) * (average(g) - centre) ** 2 for g in groups), Fraction(0))
    return between, sum((squares(g) for g in groups), Fraction(0))


def _sums_by_pairs(groups: Sequence[Sequence[Any]]) -> tuple[Any, Any]:
    """Return the same two sums from differences of pairs: the total less what is within."""
    within = sum(squares_by_pairs(group) for group in groups)
    return squares_by_pairs(_flat(groups)) - within, within


def _freedom(groups: Sequence[Sequence[Any]]) -> tuple[int, int]:
    return len(groups) - 1, len(_flat(groups)) - len(groups)


def _between_groups(rng: Rng) -> Draft:
    """Given 2 or 3 groups; asked: the sum of squares between: n(g - m)^2, added up."""
    groups = _small_groups(rng, rng.randint(2, 3), 3, 4)
    answer = _sums(groups)[0]

    def verify() -> str:
        equal(answer, _sums_by_pairs(groups)[0])
        return _FROM_PAIRS

    return number(f"{_groups_text(groups)} What is {_BETWEEN}?", answer, verify)


def _within_groups(rng: Rng) -> Draft:
    """Given 2 or 3 groups; asked: the sum of squares within: squared deviations, added up."""
    groups = _small_groups(rng, rng.randint(2, 3), 3, 4)
    answer = _sums(groups)[1]

    def verify() -> str:
        equal(answer, _sums_by_pairs(groups)[1])
        return _FROM_PAIRS

    return number(f"{_groups_text(groups)} What is {_WITHIN_GROUPS}?", answer, verify)


def _groups_like(sizes: Sequence[int], between: Any, within: Any) -> list[list[Any]]:
    """Return groups with given sizes and given sums of squares between and within them."""
    # The first two means lie off the common mean, the others on it.
    m, n = sizes[0], sizes[1]
    off = mp.sqrt(mpf(between) / (m + mpf(m * m) / n))
    means = [off, -off * m / n, *[mp.mpf(0)] * (len(sizes) - 2)]
    around = [mpf(within), *[mp.mpf(0)] * (len(sizes) - 1)]
    return [group_like(*row) for row in zip(sizes, means, around, strict=True)]


def _f_by_pairs(groups: Sequence[Sequence[Any]]) -> Any:
    between, within = _sums_by_pairs(groups)
    first, second = _freedom(groups)
    return mpf(between) / first / (mpf(within) / second)


_BY_GROUPS = "the formula with the sums of squares against groups of values that have these sums"


def _f_from_sums(rng: Rng) -> Draft:
    """Given both sums of squares, k and n; asked: F = (B/(k - 1))/(W/(N - k))."""
    k, n = rng.randint(3, 4), rng.randint(3, 10)
    between, within = rng.randint(10, 200), rng.randint(20, 400)
    answer = Fraction(between, k - 1) / Fraction(within, k * n - k)
    if answer > 20:
        raise Retry

    def verify() -> str:
        nearly(answer, _f_by_pairs(_groups_like([n] * k, between, within)))
        return _BY_GROUPS

    prompt = (
        f"In a one-way analysis of variance there are {k} groups with {n} values each. The sum of "
        f"squares between the groups is {between}, and the sum of squares within the groups is "
        f"{within}. {_F} What is the F statistic?"
    )
    return number(prompt, answer, verify)


def _two_mean_squares(rng: Rng) -> Draft:
    """Given 2 or 3 groups; asked: both mean squares: sums over degrees of freedom."""
    groups = _small_groups(rng, rng.randint(2, 3), 3, 4)
    between, within = _sums(groups)
    first, second = _freedom(groups)
    answers = (between / first, within / second)

    def verify() -> str:
        found = _sums_by_pairs(groups)
        equal(answers[0] * first, found[0])
        equal(answers[1] * second, found[1])
        return _FROM_PAIRS

    prompt = (
        f"{_groups_text(groups)} In the one-way analysis of variance of these groups, let $b$ be "
        "the mean square between the groups and $w$ the mean square within the groups; a mean "
        "square is a sum of squares divided by its degrees of freedom. Between the groups, these "
        "are the number of groups minus 1; within the groups, they are the number of all values "
        "minus the number of groups."
    )
    return several(prompt, ("b", "w"), answers, verify, repeats=True)


def _f_question(rng: Rng, count: int, low: int, high: int) -> Draft:
    groups = _small_groups(rng, count, low, high)
    between, within = _sums(groups)
    first, second = _freedom(groups)
    answer = (between / first) / (within / second)
    if low != high and len({len(group) for group in groups}) == 1:
        raise Retry

    def verify() -> str:
        one, other = _sums_by_pairs(groups)
        equal(answer, Fraction(one * second, other * first))
        return _FROM_PAIRS

    return number(f"{_groups_text(groups)} {_F} What is the F statistic?", answer, verify)


def _f_of_equal_groups(rng: Rng) -> Draft:
    """Given 2 or 3 groups of 3 values; asked: the F statistic."""
    return _f_question(rng, rng.randint(2, 3), 3, 3)


def _f_of_uneven_groups(rng: Rng) -> Draft:
    """Given 3 or 4 groups of different sizes; asked: the F statistic."""
    return _f_question(rng, rng.randint(3, 4), 2, 4)


def _f_from_the_total(rng: Rng) -> Draft:
    """Given the total and one sum of squares, k and N; asked: F, with the other sum as the rest."""
    k, n = rng.randint(3, 4), rng.randint(3, 10)
    between, within = rng.randint(10, 200), rng.randint(20, 400)
    whole = between + within
    known_between = rng.chance(1, 2)
    left = whole - (between if known_between else within)
    top, bottom = (between, left) if known_between else (left, within)
    answer = Fraction(top * (k * n - k), bottom * (k - 1))
    if answer > 20:
        raise Retry

    def verify() -> str:
        groups = _groups_like([n] * k, between, within)
        nearly(whole, squares_by_pairs(_flat(groups)))
        nearly(answer, _f_by_pairs(groups))
        return _BY_GROUPS

    known = (
        f"between the groups is {between}" if known_between else f"within the groups is {within}"
    )
    prompt = (
        f"In a one-way analysis of variance there are {k} groups with {n} values each. The total "
        "sum of squares (the squared difference between each value and the mean of all values, "
        f"added up over all values) is {whole}, and the sum of squares {known}. {_F} What is the F "
        "statistic?"
    )
    return number(prompt, answer, verify)


def _f_from_summary(rng: Rng) -> Draft:
    """Given sizes, means and sample variances of three groups; asked: F."""
    sizes = [rng.randint(3, 10) for _ in range(3)]
    means = [rng.randint(5, 25) for _ in range(3)]
    variances = [rng.randint(2, 20) for _ in range(3)]
    size = sum(sizes)
    if len(set(sizes)) == 1 or len(set(means)) == 1:
        raise Retry
    centre = Fraction(sum(n * m for n, m in zip(sizes, means, strict=True)), size)
    between = sum(n * (m - centre) ** 2 for n, m in zip(sizes, means, strict=True))
    within = sum((n - 1) * v for n, v in zip(sizes, variances, strict=True))
    answer = Fraction(between) / 2 / Fraction(within, size - 3)
    if answer.numerator > 99_999 or answer.denominator > 99_999 or answer > 40:
        raise Retry

    def verify() -> str:
        groups = [
            group_like(n, m, (n - 1) * v) for n, m, v in zip(sizes, means, variances, strict=True)
        ]
        nearly(answer, _f_by_pairs(groups))
        return "the formula with means and variances against groups of values that have them"

    rows = "; ".join(
        f"group {k} has {n} values with a mean of {m} and a sample variance of {v}"
        for k, (n, m, v) in enumerate(zip(sizes, means, variances, strict=True), start=1)
    )
    prompt = (
        f"There are three groups. {rows[0].upper()}{rows[1:]}. The divisor of each sample variance "
        f"is the number of values in the group minus 1. {_F} What is the F statistic?"
    )
    return number(prompt, answer, verify)


def _within_from_f(rng: Rng) -> Draft:
    """Given F, one sum of squares, k and n; asked: the other sum of squares."""
    k, n = rng.randint(3, 4), rng.randint(3, 10)
    f, between = Fraction(rng.randint(4, 40), 4), 6 * rng.randint(3, 40)
    answer = Fraction(between, k - 1) / f * (k * n - k)
    if answer.denominator > 50:
        raise Retry

    def verify() -> str:
        nearly(f, _f_by_pairs(_groups_like([n] * k, between, answer)))
        return "a solved equation against the F statistic of groups that have these sums"

    prompt = (
        f"In a one-way analysis of variance there are {k} groups with {n} values each. {_F} The F "
        f"statistic is {decimal(f)}, and the sum of squares between the groups is {between}. What "
        "is the sum of squares within the groups?"
    )
    return number(prompt, answer, verify)


def _after_a_shift(rng: Rng) -> Draft:
    """Given 3 groups and a shift of the last one; asked: the new F: only the means change."""
    groups = _small_groups(rng, 3, 3, 3)
    shift = rng.nonzero(-5, 6)
    moved = [*groups[:2], [value + shift for value in groups[2]]]
    if min(moved[2]) < 0 or len({average(group) for group in moved}) == 1:
        raise Retry
    between, within = _sums(moved)[0], _sums(groups)[1]
    answer = (between / 2) / (within / 6)

    def verify() -> str:
        one, other = _sums_by_pairs(moved)
        equal(answer, Fraction(one * 6, other * 2))
        return "the unchanged part within the groups against the pairs of the changed values"

    change = f"{'increased' if shift > 0 else 'decreased'} by {abs(shift)}"
    prompt = (
        f"{_groups_text(groups)} Then each value of group 3 is {change}, and the other groups stay "
        f"as they are. {_F} What is the F statistic of the three groups after this change?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "analysis_of_variance")
def analysis_of_variance(rng: Rng, level: int) -> Draft:
    """Sums of squares, mean squares and the F statistic of a few small groups."""
    return drawn(
        rng,
        {
            1: (_between_groups, _within_groups, _f_from_sums),
            2: (_two_mean_squares, _f_of_equal_groups, _f_from_the_total),
            3: (_f_of_uneven_groups, _f_from_summary, _within_from_f, _after_a_shift),
        }[level],
    )
