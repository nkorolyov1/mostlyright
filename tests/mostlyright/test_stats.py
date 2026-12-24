"""Intervals and exact tests, against values worked out independently."""

from __future__ import annotations

from fractions import Fraction
from math import comb

import pytest

from mostlyright.stats import (
    binomial_upper_tail,
    mcnemar_exact,
    smallest_count_with_tail_below,
    wilson_interval,
)


def test_wilson_interval_known_values() -> None:
    low, high = wilson_interval(50, 100)
    assert low == pytest.approx(0.40383, abs=1e-5)
    assert high == pytest.approx(0.59617, abs=1e-5)
    low, high = wilson_interval(0, 10)
    assert low == 0.0
    assert high == pytest.approx(0.27753, abs=1e-5)
    low, high = wilson_interval(10, 10)
    assert low == pytest.approx(1 - 0.27753, abs=1e-5)
    assert high == 1.0


def test_wilson_interval_contains_the_share_and_narrows() -> None:
    for count, total in ((1, 20), (7, 20), (19, 20), (70, 200), (190, 200)):
        low, high = wilson_interval(count, total)
        assert 0 <= low < count / total < high <= 1
    assert wilson_interval(100, 1000)[1] - wilson_interval(100, 1000)[0] < (
        wilson_interval(10, 100)[1] - wilson_interval(10, 100)[0]
    )


@pytest.mark.parametrize(("count", "total"), [(-1, 10), (11, 10), (1, 0)])
def test_wilson_interval_refuses_impossible_counts(count: int, total: int) -> None:
    with pytest.raises(ValueError):
        wilson_interval(count, total)


def test_binomial_tail_equals_a_direct_sum() -> None:
    probability = Fraction(1, 10)
    for total in (1, 7, 40):
        for count in range(total + 2):
            direct = sum(
                Fraction(comb(total, i)) * probability**i * (1 - probability) ** (total - i)
                for i in range(count, total + 1)
            )
            assert binomial_upper_tail(count, total, probability) == direct


def test_binomial_tail_edges() -> None:
    assert binomial_upper_tail(0, 10, Fraction(1, 10)) == 1
    assert binomial_upper_tail(11, 10, Fraction(1, 10)) == 0
    assert binomial_upper_tail(10, 10, Fraction(1, 2)) == Fraction(1, 1024)


def test_number_of_wrong_answers_needed_for_a_warning() -> None:
    threshold = Fraction(1, 10)
    level = Fraction(1, 20) / 60
    needed = smallest_count_with_tail_below(200, threshold, level)
    assert needed == 35
    assert binomial_upper_tail(needed, 200, threshold) <= level
    assert binomial_upper_tail(needed - 1, 200, threshold) > level
    assert smallest_count_with_tail_below(3, threshold, level) is None


def test_mcnemar_known_values() -> None:
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(5, 0) == pytest.approx(2 / 32)
    assert mcnemar_exact(10, 2) == pytest.approx(2 * (1 + 12 + 66) / 4096)
    assert mcnemar_exact(2, 10) == mcnemar_exact(10, 2)
    assert mcnemar_exact(6, 6) == 1.0
    with pytest.raises(ValueError):
        mcnemar_exact(-1, 3)
