"""Statistics for shares of answers: intervals and exact tests.

Only the standard library is used, and the two tests are exact: they are sums
of binomial probabilities computed with whole numbers, not approximations.
"""

from __future__ import annotations

from fractions import Fraction
from math import comb, sqrt
from statistics import NormalDist


def wilson_interval(count: int, total: int, confidence: float = 0.95) -> tuple[float, float]:
    """Return the Wilson score interval for a share ``count / total``."""
    if total <= 0:
        raise ValueError("total must be positive")
    if not 0 <= count <= total:
        raise ValueError("count must be between 0 and total")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    z = NormalDist().inv_cdf(1 - (1 - confidence) / 2)
    share = count / total
    denominator = 1 + z * z / total
    centre = (share + z * z / (2 * total)) / denominator
    half = z * sqrt(share * (1 - share) / total + z * z / (4 * total * total)) / denominator
    low = 0.0 if count == 0 else max(0.0, centre - half)
    high = 1.0 if count == total else min(1.0, centre + half)
    return low, high


def _binomial_weights(total: int, probability: Fraction) -> tuple[list[int], int]:
    """Return the whole-number weights of Binomial(total, probability) and their sum."""
    if not 0 <= probability <= 1:
        raise ValueError("probability must be between 0 and 1")
    a, b = probability.numerator, probability.denominator
    weights = [comb(total, i) * a**i * (b - a) ** (total - i) for i in range(total + 1)]
    return weights, b**total


def binomial_upper_tail(count: int, total: int, probability: Fraction) -> Fraction:
    """Return P(X >= count) exactly, for X ~ Binomial(total, probability)."""
    if total < 0:
        raise ValueError("total must not be negative")
    if count <= 0:
        return Fraction(1)
    if count > total:
        return Fraction(0)
    weights, whole = _binomial_weights(total, probability)
    return Fraction(sum(weights[count:]), whole)


def smallest_count_with_tail_below(
    total: int, probability: Fraction, level: Fraction
) -> int | None:
    """Return the smallest count whose upper tail is at most ``level``.

    This is the number of wrong answers from which a warning is given.  The
    result is None when even ``total`` wrong answers out of ``total`` would
    not be enough.
    """
    weights, whole = _binomial_weights(total, probability)
    tail = 0
    answer: int | None = None
    for count in range(total, -1, -1):
        tail += weights[count]
        if Fraction(tail, whole) <= level:
            answer = count
        else:
            break
    return answer


def mcnemar_exact(first_only: int, second_only: int) -> float:
    """Return the exact two-sided McNemar p-value for paired outcomes.

    ``first_only`` counts the questions that only the first model answered
    correctly, ``second_only`` those that only the second model did.
    """
    if first_only < 0 or second_only < 0:
        raise ValueError("counts must not be negative")
    discordant = first_only + second_only
    if discordant == 0:
        return 1.0
    smaller = min(first_only, second_only)
    tail = sum(comb(discordant, i) for i in range(smaller + 1))
    return float(min(Fraction(1), Fraction(2 * tail, 2**discordant)))
