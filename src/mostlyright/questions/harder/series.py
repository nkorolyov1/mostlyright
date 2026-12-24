"""Harder question types for the subject "Sequences and series"."""

from __future__ import annotations

from collections.abc import Callable
from fractions import Fraction
from itertools import pairwise
from typing import Any, NamedTuple

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import (
    Draft,
    Retry,
    VerificationError,
    close,
    displayed_equals,
    function,
    harder_template,
    latex,
    n,
    numeric,
    rational,
    tidy,
    usable,
    x,
)
from .tools import (
    Series,
    exponential,
    logarithm,
    power,
    prime_logs,
    read_back,
    series,
    sine_and_cosine,
    times,
)

SUBJECT = "sequences_series"

_SIGN = latex(sp.Integer(-1) ** n)


def _shown_top(top: Any, ratio: Fraction) -> str:
    """Return the numerator of a term: the power of -1, the factor, and the power of the base."""
    base = abs(ratio.numerator)
    if ratio > 0 and base == 1:
        return latex(top)
    parts = [_SIGN] if ratio < 0 else []
    if top != 1:
        text = latex(top)
        parts.append(f"\\left({text}\\right)" if top.is_Add or text.startswith("-") else text)
    if base > 1:
        parts.append(f"{base}^{{n}}")
    return " \\cdot ".join(parts)


def _direct_sum(term: Any, start: int, ratio: Fraction) -> Any:
    """Add the terms of a series that shrinks like ratio^n until the rest is negligible."""
    value = function(term, n)
    size = mp.mpf(abs(ratio).numerator) / abs(ratio).denominator
    count = int(60 * mp.log(10) / -mp.log(size)) + 80
    return mp.fsum(value(mp.mpf(index)) for index in range(start, start + count))


# --------------------------------------------------------------------------
# A polynomial times a power
# --------------------------------------------------------------------------


def _power_moments(r: Fraction) -> list[Fraction]:
    """Return the sums over n >= 0 of n^k r^n, for k = 0, 1, 2, 3."""
    s = 1 - r
    return [1 / s, r / s**2, r * (1 + r) / s**3, r * (1 + 4 * r + r * r) / s**4]


@harder_template(SUBJECT, "polynomial_series_sum")
def polynomial_series_sum(rng: Rng, level: int) -> Draft:
    """The sum of a series whose terms are a polynomial in n times a power."""
    q = rng.randint(2, 5)
    p = 1 if level == 1 else rng.randint(1, q - 1)
    if sp.gcd(p, q) != 1 or Fraction(p, q) > Fraction(3, 4):
        raise Retry
    negative = level > 1 and rng.chance(1, 2)
    degree = level
    coefficients = [rng.randint(-5, 5) for _ in range(degree)] + [rng.nonzero(-3, 3)]
    if level == 3:
        coefficients[1] = 0
    start = rng.randint(0, 2)
    ratio = Fraction(-p if negative else p, q)
    moments = _power_moments(ratio)
    total = sum((value * moments[k] for k, value in enumerate(coefficients)), Fraction(0))
    for index in range(start):
        total -= sum(value * index**k for k, value in enumerate(coefficients)) * ratio**index
    if total == 0:
        raise Retry
    polynomial = sum(value * n**k for k, value in enumerate(coefficients))
    term = polynomial * rational(ratio) ** n
    shown = f"\\frac{{{_shown_top(polynomial, ratio)}}}{{{q}^{{n}}}}"

    def verify() -> str:
        displayed_equals(shown, term, n, (1, 2, 3, 4))
        close(_direct_sum(term, start, ratio), numeric(rational(total)), 1e-30)
        return "closed formulas for the sums of n^k r^n against a direct sum of the terms"

    prompt = f"Find the sum of the series $\\sum_{{n={start}}}^{{\\infty}} {shown}$."
    return Draft(prompt, "number", rational(total), verify)


# --------------------------------------------------------------------------
# Coefficients of a Maclaurin series
# --------------------------------------------------------------------------


def _composed(rng: Rng, level: int) -> tuple[Any, Series, int]:
    """Return a function, its Maclaurin coefficients, and the order that is asked for."""
    a, b = rng.nonzero(-3, 3), rng.nonzero(-3, 3)
    order = {1: 5, 2: 6, 3: 7}[level] + rng.randint(0, 1)
    straight = series([0, 1], order)
    if level == 1:
        kind = rng.choice(("fraction", "exp_quadratic", "exp_fraction", "square_fraction"))
        if kind == "fraction":
            found = power(series([1, -a, -b], order), -1)
            return 1 / (1 - a * x - b * x**2), found, order
        if kind == "exp_quadratic":
            return sp.exp(a * x + b * x**2), exponential(series([0, a, b], order)), order
        if kind == "exp_fraction":
            found = times(exponential(series([0, a], order)), power(series([1, -b], order), -1))
            return sp.exp(a * x) / (1 - b * x), found, order
        found = times(series([1, a], order), power(series([1, 0, -b], order), -2))
        return (1 + a * x) / (1 - b * x**2) ** 2, found, order
    if level == 2:
        kind = rng.choice(("log_quadratic", "root_quadratic", "exp_sin", "log_exp", "exp_cos"))
        if kind == "log_quadratic":
            return sp.log(1 + a * x + b * x**2), logarithm(series([1, a, b], order)), order
        if kind == "root_quadratic":
            found = power(series([1, 2 * a, 2 * b], order), Fraction(1, 2))
            return sp.sqrt(1 + 2 * a * x + 2 * b * x**2), found, order
        if kind == "exp_sin":
            sine, _ = sine_and_cosine(straight)
            return (
                sp.exp(sp.sin(x)) * (1 + a * x),
                times(exponential(sine), series([1, a], order)),
                order,
            )
        if kind == "log_exp":
            found = times(exponential(series([0, a], order)), logarithm(series([1, b], order)))
            return sp.exp(a * x) * sp.log(1 + b * x), found, order
        _, cosine = sine_and_cosine(series([0, 0, 1], order))
        return (
            sp.exp(a * x) * sp.cos(x**2),
            times(exponential(series([0, a], order)), cosine),
            order,
        )
    kind = rng.choice(("tan", "sec", "exp_tan", "log_cos", "sin_exp", "cos_log"))
    sine, cosine = sine_and_cosine(straight)
    reciprocal = power(cosine, -1)
    if kind == "tan":
        return (1 + a * x) * sp.tan(x), times(times(sine, reciprocal), series([1, a], order)), order
    if kind == "sec":
        return (
            sp.exp(a * x) / sp.cos(x),
            times(exponential(series([0, a], order)), reciprocal),
            order,
        )
    if kind == "exp_tan":
        return sp.exp(sp.tan(x)), exponential(times(sine, reciprocal)), order
    if kind == "log_cos":
        found = times(logarithm(cosine), exponential(series([0, a], order)))
        return sp.exp(a * x) * sp.log(sp.cos(x)), found, order
    inner = exponential(straight)
    inner[0] = Fraction(0)
    if kind == "sin_exp":
        return sp.sin(sp.exp(x) - 1), sine_and_cosine(inner)[0], order
    return sp.cos(sp.log(1 + x)), sine_and_cosine(logarithm(series([1, 1], order)))[1], order


@harder_template(SUBJECT, "composed_coefficient")
def composed_coefficient(rng: Rng, level: int) -> Draft:
    """A higher coefficient of the Maclaurin series of a product or a composition."""
    f, coefficients, order = _composed(rng, level)
    answer = coefficients[order]
    if answer == 0:
        raise Retry

    def verify() -> str:
        with mp.workdps(60):
            found = mp.taylor(function(f, x), 0, order)
            close(found[order], numeric(rational(answer)), 1e-20)
        return "power series in exact fractions against numerically computed Taylor coefficients"

    prompt = (
        f"Find the coefficient of $x^{{{order}}}$ in the Maclaurin series of $f(x) = {latex(f)}$."
    )
    return Draft(prompt, "number", rational(answer), verify)


# --------------------------------------------------------------------------
# Partial fractions with several factors, and with a power
# --------------------------------------------------------------------------


def _alternating_sum(term: Any) -> Any:
    """Add the terms of an alternating series: the means of its partial sums, again and again."""
    value, total, sums = function(term, n), mp.mpf(0), []
    for index in range(1, 181):
        total += value(mp.mpf(index))
        if index > 60:
            sums.append(total)
    while len(sums) > 1:
        sums = [(a + b) / 2 for a, b in pairwise(sums)]
    return sums[0]


@harder_template(SUBJECT, "partial_fraction_series")
def partial_fraction_series(rng: Rng, level: int) -> Draft:
    """The sum of a series with two or three linear factors in the denominator."""
    shifts = sorted(rng.sample(range(5), 3 if level != 2 else 2))
    if level == 1 and shifts == list(range(shifts[0], shifts[0] + 3)):
        raise Retry
    top = sp.Integer(rng.randint(1, 6))
    if level != 2:
        top = rng.nonzero(-3, 3) * n + rng.nonzero(-5, 5)
    bottom = sp.prod([n + shift for shift in shifts])
    parts = {}
    for shift in shifts:
        others = sp.prod([other - shift for other in shifts if other != shift])
        value = top.subs(n, -shift) / others
        if value == 0:
            raise Retry
        parts[shift] = value
    if level == 1:
        ratio = Fraction(1)
        # The parts add up to zero, so only the first terms of each remain.
        answer = -sum(
            value * sum((sp.Rational(1, j) for j in range(1, shift + 1)), sp.Integer(0))
            for shift, value in parts.items()
        )
    else:
        ratio = rng.choice((
            Fraction(1, 2),
            Fraction(1, 3),
            Fraction(2, 3),
            Fraction(-1, 2),
            Fraction(-1, 3),
            Fraction(-1),
        ))
        r = rational(ratio)
        # The sum of r^n / (n + a) over n >= 1 is r^(-a) (-ln(1 - r) - r - ... - r^a / a).
        answer = sum(
            value
            * r ** (-shift)
            * (-sp.log(1 - r) - sum((r**j / j for j in range(1, shift + 1)), sp.Integer(0)))
            for shift, value in parts.items()
        )
    answer = usable(prime_logs(answer))
    if answer == 0:
        raise Retry
    term = top * rational(ratio) ** n / bottom
    factors = " ".join(
        "n" if shift == 0 and len(shifts) > 1 else f"\\left({latex(n + shift)}\\right)"
        for shift in shifts
    )
    lower = factors if ratio.denominator == 1 else f"{ratio.denominator}^{{n}} {factors}"
    shown = f"\\frac{{{_shown_top(top, ratio)}}}{{{lower}}}"

    def verify() -> str:
        displayed_equals(shown, term, n, (1, 2, 3, 4))
        if abs(ratio) < 1:
            total = _direct_sum(term, 1, ratio)
        elif ratio < 0:
            total = _alternating_sum(term)
        else:
            total = mp.nsum(function(term, n), [1, mp.inf], method="richardson")
        close(total, numeric(answer), 1e-12)
        return "partial fractions in exact numbers against a numerical sum of the series"

    prompt = f"Find the sum of the series $\\sum_{{n=1}}^{{\\infty}} {shown}$."
    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# Limits of sums
# --------------------------------------------------------------------------

_K = sp.Symbol("k", positive=True)


class _Sum(NamedTuple):
    """A sum over k from 1 to a multiple of n, with a factor in front of it."""

    factor: str
    term: str
    limit: Any
    last: int = 1


def _times_letter(value: int) -> str:
    """Return a factor in front of a letter: nothing for 1."""
    return "" if value == 1 else f"{value} "


def _simple_sum(rng: Rng, a: int, c: int) -> _Sum:
    kind = rng.choice(("arctan", "log_square", "root"))
    b = rng.randint(1, 3)
    if kind == "arctan":
        term = f"\\frac{{{_times_letter(a)}n}}{{n^{{2}} + {_times_letter(b * b)}k^{{2}}}}"
        return _Sum("", term, sp.Rational(a, b) * sp.atan(b))
    if kind == "log_square":
        term = f"\\frac{{{_times_letter(a)}k}}{{n^{{2}} + {_times_letter(c)}k^{{2}}}}"
        return _Sum("", term, sp.Rational(a, 2 * c) * sp.log(1 + c))
    term = f"\\sqrt{{1 + \\frac{{{_times_letter(c)}k}}{{n}}}}"
    return _Sum(f"\\frac{{{a}}}{{n}}", term, sp.Rational(2 * a, 3 * c) * (sp.sqrt(1 + c) ** 3 - 1))


def _longer_sum(rng: Rng, a: int, c: int) -> _Sum:
    kind = rng.choice(("long_harmonic", "long_square", "k_exp", "log"))
    last = rng.randint(2, 4)
    inside = f"\\frac{{{_times_letter(c)}k}}{{n}}"
    if kind == "long_harmonic":
        term = f"\\frac{{{a}}}{{{_times_letter(c)}n + k}}"
        return _Sum("", term, a * sp.log(sp.Rational(c + last, c)), last)
    if kind == "long_square":
        term = f"\\frac{{{_times_letter(a)}n}}{{\\left({_times_letter(c)}n + k\\right)^{{2}}}}"
        return _Sum("", term, sp.Rational(a * last, c * (c + last)), last)
    if kind == "k_exp":
        limit = ((c - 1) * sp.exp(c) + 1) / sp.Integer(c * c)
        return _Sum(latex(1 / n**2), f"k e^{{{inside}}}", limit)
    limit = sp.Rational(1 + c, c) * sp.log(1 + c) - 1
    return _Sum(latex(1 / n), f"\\ln\\left(1 + {inside}\\right)", limit)


def _harder_sum(rng: Rng, a: int, c: int) -> _Sum:
    kind = rng.choice(("root_square", "sine", "inverse_root", "k_log"))
    if kind == "root_square":
        # For c = 1 the root ends in a vertical tangent, and the sum converges slowly.
        c += 1
        limit = (sp.sqrt(c * c - 1) + c * c * sp.asin(sp.Rational(1, c))) / 2
        return _Sum(latex(1 / n**2), f"\\sqrt{{{c * c} n^{{2}} - k^{{2}}}}", limit)
    if kind == "sine":
        b = rng.choice((2, 3, 4, 6))
        limit = b * b / sp.pi * sp.sin(sp.pi / b) - b * sp.cos(sp.pi / b)
        term = f"k \\sin\\left(\\frac{{k \\pi}}{{{b} n}}\\right)"
        return _Sum(latex(sp.pi / n**2), term, limit)
    if kind == "inverse_root":
        term = f"\\frac{{{a}}}{{\\sqrt{{n^{{2}} + {_times_letter(c)}n k}}}}"
        return _Sum("", term, sp.Rational(2 * a, c) * (sp.sqrt(1 + c) - 1))
    limit = a * (sp.Rational(c * c - 1, 2 * c * c) * sp.log(1 + c) - sp.Rational(c - 2, 4 * c))
    term = f"k \\ln\\left(1 + \\frac{{{_times_letter(c)}k}}{{n}}\\right)"
    return _Sum(f"\\frac{{{a}}}{{n^{{2}}}}", term, limit)


@harder_template(SUBJECT, "limit_of_sum")
def limit_of_sum(rng: Rng, level: int) -> Draft:
    """The limit of a sum that is a Riemann sum of an integral."""
    a, c = rng.randint(1, 5), rng.randint(1, 4)
    product = level == 3 and rng.chance(1, 4)
    if product:
        inside = f"1 + \\frac{{{_times_letter(c)}k}}{{n}}"
        case = _Sum(latex(1 / n), f"\\ln\\left({inside}\\right)", None)
        answer = (1 + c) * sp.Integer(1 + c) ** sp.Rational(1, c) / sp.E
        shown = f"\\left(\\prod_{{k=1}}^{{n}} \\left({inside}\\right)\\right)^{{\\frac{{1}}{{n}}}}"
    else:
        case = {1: _simple_sum, 2: _longer_sum, 3: _harder_sum}[level](rng, a, c)
        answer = case.limit
        front = f"{case.factor} " if case.factor else ""
        shown = f"{front}\\sum_{{k=1}}^{{{_times_letter(case.last)}n}} {case.term}"
    answer = usable(tidy(sp.expand(answer)))

    def verify() -> str:
        term = function(read_back(f"{case.factor or 1} \\cdot {case.term}", _K, n), _K, n)

        def total(count: int) -> Any:
            found = mp.fsum(term(k, mp.mpf(count)) for k in range(1, case.last * count + 1))
            return mp.exp(found) if product else found

        # The error is a series in 1/n: Richardson's scheme removes its terms in turn.
        row = [total(8 * 2**step) for step in range(7)]
        for order in range(1, len(row)):
            row = [b + (b - a) / (2**order - 1) for a, b in pairwise(row)]
        close(row[-1], numeric(answer), 1e-9)
        return "integral of the limit function against extrapolated values of the sum"

    prompt = f"Find the limit $\\lim_{{n \\to \\infty}} {shown}$."
    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# Which series converge
# --------------------------------------------------------------------------

_YES, _HALF, _NO = "absolutely", "conditionally", "not"
_LN = latex(sp.log(n))
_ROOT, _CUBE_ROOT = latex(sp.sqrt(n)), latex(sp.cbrt(n))


class _Case(NamedTuple):
    """A series: the size of its term, its first index, and what is known about it."""

    size: str
    start: int
    behaviour: str
    #: The term as it is shown, when its sign alternates.
    alternating: str = ""
    #: ln of the size, when the reader of formulas does not know the formula.
    logarithm: Callable[[Any], Any] | None = None


def _whole_or(ok: bool) -> str:
    return _YES if ok else _NO


def _root_of_a_power(rng: Rng) -> _Case:
    """Return (n + a) over a root: it falls like a power of n."""
    root, top = rng.choice(((2, 3), (2, 4), (2, 5), (3, 5), (3, 6), (3, 7)))
    sign = "\\sqrt" if root == 2 else f"\\sqrt[{root}]"
    shown = f"\\frac{{n + {rng.randint(1, 5)}}}{{{sign}{{n^{{{top}}} + {rng.randint(1, 5)}}}}}"
    return _Case(shown, 1, _whole_or(top > 2 * root))


def _quotient_to_the_n(rng: Rng) -> _Case:
    """Return ((an + b) / (cn + d))^n: the root test, or a limit that is not 0."""
    a, c = rng.randint(2, 5), rng.randint(2, 5)
    b, d = rng.sample(range(1, 5), 2)
    return _Case(f"\\left(\\frac{{{a} n + {b}}}{{{c} n + {d}}}\\right)^{{n}}", 1, _whole_or(a < c))


def _power_times_exponential(rng: Rng) -> _Case:
    a, c = rng.sample(range(2, 7), 2)
    return _Case(
        f"\\frac{{n^{{{rng.randint(2, 6)}}} \\cdot {a}^{{n}}}}{{{c}^{{n}}}}", 1, _whole_or(a < c)
    )


def _factorial_over_power(rng: Rng) -> _Case:
    """Return c^n n! / n^n, whose quotients tend to c/e."""
    c = rng.randint(2, 4)
    return _Case(
        f"\\frac{{{c}^{{n}} n!}}{{n^{{n}}}}",
        1,
        _whole_or(c < 2.7),
        logarithm=lambda m: m * mp.log(c) + mp.loggamma(m + 1) - m * mp.log(m),
    )


def _logarithm_below(rng: Rng) -> _Case:
    """Return 1 / (n (ln n)^c), for the integral test."""
    c = rng.randint(1, 3)
    below = _LN if c == 1 else f"\\left({_LN}\\right)^{{{c}}}"
    return _Case(f"\\frac{{1}}{{n {below}}}", 2, _whole_or(c > 1))


def _logarithm_above(rng: Rng) -> _Case:
    """Return ln n over a power of n."""
    below, ok = rng.choice(((_ROOT, False), ("n", False), ("n^{2}", True), ("n^{3}", True)))
    return _Case(f"\\frac{{{_LN}}}{{{below}}}", 1 if ok else 2, _whole_or(ok))


def _small_angle(rng: Rng) -> _Case:
    """Return a function of a/n near 0, for the limit comparison test."""
    a = rng.randint(2, 5)
    shown, ok = rng.choice((
        (f"\\left(1 - \\cos{{\\left(\\frac{{{a}}}{{n}} \\right)}}\\right)", True),
        (f"\\sin{{\\left(\\frac{{1}}{{{a} n}} \\right)}}", False),
        (f"n \\sin{{\\left(\\frac{{{a}}}{{n}} \\right)}}", False),
        (f"\\ln{{\\left(1 + \\frac{{{a}}}{{n^{{2}}}} \\right)}}", True),
        (f"\\ln{{\\left(1 + \\frac{{{a}}}{{n}} \\right)}}", False),
    ))
    return _Case(shown, 1, _whole_or(ok))


def _difference_of_roots(rng: Rng) -> _Case:
    a, ok = rng.randint(1, 7), rng.chance(1, 2)
    inside, rest = ("n^{4}", "n^{2}") if ok else ("n^{2}", "n")
    return _Case(f"\\left(\\sqrt{{{inside} + {a}}} - {rest}\\right)", 1, _whole_or(ok))


def _power_of_n_squared(rng: Rng) -> _Case:
    """Return (1 - a/n)^(n^2), which falls like e^(-an)."""
    a = rng.randint(1, 4)
    return _Case(f"\\left(1 - \\frac{{{a}}}{{n}}\\right)^{{n^{{2}}}}", a + 1, _YES)


def _with_signs(top: str, below: str, start: int, behaviour: str) -> _Case:
    """Return a quotient whose sign alternates."""
    shown = f"\\frac{{(-1)^{{n}}{'' if top == '1' else ' ' + top}}}{{{below}}}"
    return _Case(f"\\frac{{{top}}}{{{below}}}", start, behaviour, alternating=shown)


def _signs_and_a_root(rng: Rng) -> _Case:
    below = f"{rng.choice((_ROOT, _CUBE_ROOT))} + {rng.randint(1, 6)}"
    return _with_signs("1", below, 1, _HALF)


def _signs_and_a_quotient(rng: Rng) -> _Case:
    """Return n over n^2 + a or over n^3 + a, with signs."""
    power = rng.randint(2, 3)
    return _with_signs(
        "n", f"n^{{{power}}} + {rng.randint(1, 6)}", 1, _HALF if power == 2 else _YES
    )


def _signs_and_a_limit(rng: Rng) -> _Case:
    """Return a quotient that does not tend to 0, with signs."""
    a, c = rng.sample(range(2, 7), 2)
    return _with_signs(f"({a} n + {rng.randint(1, 5)})", f"{c} n + {rng.randint(1, 5)}", 1, _NO)


def _signs_and_a_logarithm(rng: Rng) -> _Case:
    top, below = rng.choice((("1", _LN), (_LN, "n"), ("1", f"n {_LN}")))
    return _with_signs(top, below, 2, _HALF)


def _signs_and_an_exponential(rng: Rng) -> _Case:
    a = rng.randint(2, 5)
    return _with_signs(f"n^{{{rng.randint(2, 5)}}}", f"{a}^{{n}}", 1, _YES)


_FIRST_TESTS = (
    _root_of_a_power,
    _quotient_to_the_n,
    _power_times_exponential,
    _logarithm_above,
    _signs_and_a_root,
    _signs_and_a_limit,
)
_FINER_TESTS = (
    _root_of_a_power,
    _factorial_over_power,
    _logarithm_below,
    _small_angle,
    _difference_of_roots,
    _power_of_n_squared,
)
_WITH_SIGNS = (
    _signs_and_a_root,
    _signs_and_a_quotient,
    _signs_and_a_limit,
    _signs_and_a_logarithm,
    _signs_and_an_exponential,
)


def _behaviour(case: _Case) -> str:
    """Return how a series behaves, from the sizes of its terms at some very large numbers.

    The quotient of two neighbours decides first.  Then the power of n with
    which the terms fall decides, and, when that power is 1, the power of ln n.
    """
    if case.logarithm:
        size = case.logarithm
    else:
        term = function(read_back(case.size, n), n)

        def size(m: Any) -> Any:
            return mp.log(term(m))

    with mp.workdps(400):
        step = size(mp.mpf(10_001)) - size(mp.mpf(10_000))
        if abs(step) > 0.01:
            return _YES if step < 0 else _NO
        near, far = mp.mpf(10) ** 40, mp.mpf(10) ** 80
        fall = (size(near) - size(far)) / mp.log(far / near)
        if abs(fall - 1) < 0.05:
            rest = size(near) + mp.log(near) - size(far) - mp.log(far)
            fall = rest / mp.log(mp.log(far) / mp.log(near))
        if fall > 1.05:
            return _YES
        return _HALF if case.alternating and size(far) < -3 else _NO


@harder_template(SUBJECT, "convergence_tests")
def convergence_tests(rng: Rng, level: int) -> Draft:
    """Which series of a list converge; the answer adds up their numbers."""
    if level == 3:
        kinds = [*rng.sample(_WITH_SIGNS, 4), *rng.sample(_FINER_TESTS, 2)]
    else:
        kinds = rng.sample(_FIRST_TESTS, 5) if level == 1 else rng.sample(_FINER_TESTS, 6)
    cases = [kind(rng) for kind in rng.shuffled(kinds)]
    good = [case.behaviour == _HALF if level == 3 else case.behaviour != _NO for case in cases]
    if not 2 <= sum(good) <= len(good) - 2:
        raise Retry
    answer = sum(2**place for place, wanted in enumerate(good) if wanted)

    def verify() -> str:
        for case in cases:
            if _behaviour(case) != case.behaviour:
                raise VerificationError(f"the terms {case.size} behave in another way")
        return "convergence tests against the fall of the terms at very large numbers"

    listed = "; ".join(
        f"({2**place}) $\\sum_{{n={case.start}}}^{{\\infty}} {case.alternating or case.size}$"
        for place, case in enumerate(cases)
    )
    wanted = (
        "converge conditionally (they converge, but not absolutely)" if level == 3 else "converge"
    )
    prompt = (
        f"Each of these series has a number in front of it: {listed}. "
        f"Add up the numbers in front of all series that {wanted}."
    )
    return Draft(prompt, "number", sp.Integer(answer), verify)
