"""Templates for the subject "Sequences and series"."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import sympy as sp
from mpmath import mp

from ..prng import Rng
from .base import (
    Draft,
    Retry,
    close,
    displayed_equals,
    function,
    latex,
    n,
    numeric,
    template,
    tidy,
    usable,
    x,
)

SUBJECT = "sequences_series"


def _rational(value: Fraction) -> sp.Rational:
    return sp.Rational(value.numerator, value.denominator)


@template(SUBJECT, "geometric_series")
def geometric_series(rng: Rng, level: int) -> Draft:
    """The sum of a convergent geometric series."""
    a = rng.nonzero(-9, 9)
    q = rng.randint(3, 7)
    if level == 1:
        p = rng.nonzero(-q + 1, q - 1)
        start = 0
        term = a * sp.Rational(p, q) ** n
        shown = latex(term)
        ratio = Fraction(p, q)
        total = Fraction(a) / (1 - ratio)
    elif level == 2:
        p = rng.randint(2, q - 1)
        start = rng.randint(1, 3)
        shift = rng.randint(0, 2)
        term = a * sp.Integer(p) ** n / sp.Integer(q) ** (n + shift)
        exponent = "n" if shift == 0 else f"n + {shift}"
        shown = f"\\frac{{{a} \\cdot {p}^{{n}}}}{{{q}^{{{exponent}}}}}"
        ratio = Fraction(p, q)
        total = Fraction(a, q**shift) * ratio**start / (1 - ratio)
    elif rng.chance(1, 2):
        p, s = rng.sample(range(1, q), 2)
        b = rng.nonzero(-9, 9)
        start = 1
        term = (a * sp.Integer(p) ** n + b * sp.Integer(s) ** n) / sp.Integer(q) ** n
        sign = "+" if b > 0 else "-"
        shown = f"\\frac{{{a} \\cdot {p}^{{n}} {sign} {abs(b)} \\cdot {s}^{{n}}}}{{{q}^{{n}}}}"
        first, second = Fraction(p, q), Fraction(s, q)
        total = a * first / (1 - first) + b * second / (1 - second)
        ratio = max(first, second)
    else:
        p = rng.randint(1, q - 1)
        start = 0
        term = sp.Integer(-1) ** n * a * sp.Integer(p) ** n / sp.Integer(q) ** n
        shown = f"\\frac{{(-1)^{{n}} \\cdot {a} \\cdot {p}^{{n}}}}{{{q}^{{n}}}}"
        ratio = Fraction(p, q)
        total = Fraction(a) / (1 + ratio)
    answer = _rational(total)

    def verify() -> str:
        displayed_equals(shown, term, n, (1, 2, 3, 5))
        # Add terms until the rest is below 1e-45: no extrapolation is involved.
        count = int(
            45 * mp.log(10) / -mp.log(mp.mpf(abs(ratio).numerator) / abs(ratio).denominator)
        )
        value = function(term, n)
        partial = mp.fsum(value(mp.mpf(index)) for index in range(start, start + count + 60))
        close(partial, numeric(answer), 1e-30)
        return "closed formula against a direct sum of the terms"

    prompt = f"Find the sum of the series $\\sum_{{n={start}}}^{{\\infty}} {shown}$."
    return Draft(prompt, "number", answer, verify)


@template(SUBJECT, "telescoping_series")
def telescoping_series(rng: Rng, level: int) -> Draft:
    """The sum of a series whose terms split into partial fractions."""
    c = rng.nonzero(-6, 6)
    if level == 1:
        k = rng.choice((1, 2, 3))
        term = c / (n * (n + k))
        total = Fraction(c, k) * sum(Fraction(1, j) for j in range(1, k + 1))
    elif level == 2:
        a = rng.randint(1, 4)
        k = rng.choice((1, 2, 3))
        term = c / ((n + a) * (n + a + k))
        total = Fraction(c, k) * sum(Fraction(1, a + j) for j in range(1, k + 1))
    else:
        p = rng.choice((2, 3))
        q = rng.choice((-1, 1, 2, 3))
        if p + q == 0:
            raise Retry
        term = c / ((p * n + q) * (p * n + q + p))
        total = Fraction(c, p * (p + q))
    answer = _rational(total)

    def verify() -> str:
        value = function(term, n)
        close(mp.nsum(value, [1, mp.inf]), numeric(answer), 1e-12)
        return "partial-fraction formula against a numerical sum of the series"

    prompt = f"Find the sum of the series $\\sum_{{n=1}}^{{\\infty}} {latex(term)}$."
    return Draft(prompt, "number", answer, verify)


def _sequence_case(rng: Rng, level: int) -> Any:
    a = rng.nonzero(-6, 6)
    b = rng.nonzero(-6, 6)
    positive = rng.randint(1, 9)
    if level == 1:
        kind = rng.choice(("quadratic_ratio", "cubic_ratio", "root_ratio"))
        if kind == "quadratic_ratio":
            top = a * n**2 + rng.randint(-9, 9) * n + rng.randint(-9, 9)
            return top / (b * n**2 + rng.randint(-9, 9) * n + rng.randint(1, 9))
        if kind == "cubic_ratio":
            return (a * n**3 + rng.randint(-9, 9) * n) / (b * n**3 + rng.randint(1, 9) * n**2 + 1)
        inside = rng.choice((1, 2, 3, 4, 5, 9)) * n**2 + positive * n + rng.randint(0, 9)
        return sp.sqrt(inside) / (b * n + rng.randint(1, 9))
    if level == 2:
        kind = rng.choice(("euler", "root_difference", "root_linear", "n_sin", "ratio_root"))
        if kind == "euler":
            return (1 + sp.Rational(a, 1) / n) ** (rng.randint(1, 3) * n)
        if kind == "root_difference":
            return n * (sp.sqrt(n**2 + positive) - n)
        if kind == "root_linear":
            return sp.sqrt(n**2 + positive * n) - n
        if kind == "n_sin":
            return n * sp.sin(sp.Integer(a) / n)
        return (a * n + rng.randint(-9, 9)) / sp.sqrt(
            rng.choice((1, 2, 3, 4, 5, 9)) * n**2 + positive
        )
    kind = rng.choice(("euler_shift", "n2_cos", "n_exp", "n_log", "ratio_power", "n_root"))
    if kind == "euler_shift":
        power = rng.randint(1, 3) * n + rng.randint(-4, 4)
        return (1 + sp.Integer(a) / (n + rng.randint(1, 5))) ** power
    if kind == "n2_cos":
        return n**2 * (1 - sp.cos(sp.Integer(a) / n))
    if kind == "n_exp":
        return n * (sp.exp(sp.Integer(a) / n) - 1)
    if kind == "n_log":
        return n * sp.log(1 + sp.Integer(positive) / n)
    if kind == "ratio_power":
        first, second = rng.sample(range(1, 8), 2)
        return ((n + first) / (n + second)) ** (rng.randint(1, 3) * n)
    return n * (sp.Integer(rng.choice((2, 3, 5, 7))) ** (1 / n) - 1)


@template(SUBJECT, "sequence_limit")
def sequence_limit(rng: Rng, level: int) -> Draft:
    """The limit of a sequence."""
    expr = _sequence_case(rng, level)
    answer = usable(tidy(sp.limit(expr, n, sp.oo)))

    def verify() -> str:
        with mp.workdps(60):
            close(function(expr, n)(mp.mpf(10) ** 12), numeric(answer), 1e-6)
        return "symbolic limit against the 60-digit value of the term for n = 10^12"

    prompt = f"Find the limit of the sequence $a_n = {latex(expr)}$ as $n \\to \\infty$."
    return Draft(prompt, "number", answer, verify)


def _taylor_case(rng: Rng, level: int) -> tuple[Any, int]:  # ruff: ignore[too-many-return-statements, too-many-branches]
    """Return (function, order of the coefficient)."""
    a = rng.nonzero(-4, 4)
    b = rng.choice((1, 2, 3))
    if level == 1:
        kind = rng.choice(("exp", "geometric", "log", "sin", "cos", "even_geometric"))
        if kind == "exp":
            return sp.exp(a * x), rng.randint(2, 5)
        if kind == "geometric":
            return 1 / (1 - a * x), rng.randint(2, 6)
        if kind == "log":
            return sp.log(1 + a * x), rng.randint(2, 5)
        if kind == "sin":
            return sp.sin(a * x), rng.choice((3, 5))
        if kind == "cos":
            return sp.cos(a * x), rng.choice((2, 4, 6))
        return 1 / (1 + a * x**2), rng.choice((2, 4, 6))
    order = rng.randint(2, 5) if level == 2 else rng.randint(3, 5)
    if level == 2:
        kind = rng.choice((
            "exp_cos",
            "exp_sin",
            "x2_exp",
            "geometric_squared",
            "root",
            "inverse_root",
        ))
        if kind == "exp_cos":
            return sp.exp(a * x) * sp.cos(b * x), order
        if kind == "exp_sin":
            return sp.exp(a * x) * sp.sin(b * x), order
        if kind == "x2_exp":
            return x**2 * sp.exp(a * x), order
        if kind == "geometric_squared":
            return 1 / (1 - a * x) ** 2, order
        if kind == "root":
            return sp.sqrt(1 + a * x), order
        return 1 / sp.sqrt(1 + a * x), order
    kind = rng.choice((
        "exp_geometric",
        "log_exp",
        "root_sin",
        "atan_geometric",
        "tan",
        "exp_quadratic",
    ))
    if kind == "exp_geometric":
        return sp.exp(a * x) / (1 - b * x), order
    if kind == "log_exp":
        return sp.log(1 + x) * sp.exp(a * x), order
    if kind == "root_sin":
        return sp.sqrt(1 + a * x) * sp.sin(b * x), order
    if kind == "atan_geometric":
        return sp.atan(a * x) / (1 - x), order
    if kind == "tan":
        return sp.tan(a * x), rng.choice((3, 5))
    return sp.exp(a * x**2 + x), order


@template(SUBJECT, "taylor_coefficient")
def taylor_coefficient(rng: Rng, level: int) -> Draft:
    """One coefficient of a Maclaurin series."""
    f, order = _taylor_case(rng, level)
    answer = sp.series(f, x, 0, order + 1).removeO().coeff(x, order)
    if answer == 0:
        raise Retry
    answer = usable(sp.nsimplify(answer))

    def verify() -> str:
        coefficients = mp.taylor(function(f, x), 0, order)
        close(coefficients[order], numeric(answer), 1e-15)
        return "symbolic series against numerically computed Taylor coefficients"

    prompt = (
        f"Find the coefficient of $x^{{{order}}}$ in the Maclaurin series of $f(x) = {latex(f)}$."
    )
    return Draft(prompt, "number", answer, verify)
