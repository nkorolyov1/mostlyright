"""Templates for the subject "Precalculus review"."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import sympy as sp
from mpmath import mp

from ..prng import Rng
from .base import Draft, Retry, close, latex, numeric, same, template, tidy, x

SUBJECT = "precalculus_review"
_TRIG_NAMES = ("sin", "cos", "tan", "cot", "sec", "csc")


def _rational(value: Fraction) -> sp.Rational:
    return sp.Rational(value.numerator, value.denominator)


@template(SUBJECT, "quadratic_extreme_value")
def quadratic_extreme_value(rng: Rng, level: int) -> Draft:
    """The least or greatest value of a quadratic function."""
    if level == 1:
        a = Fraction(rng.choice((-3, -2, -1, 1, 2, 3)))
        b = Fraction(rng.nonzero(-9, 9))
        c = Fraction(rng.randint(-9, 9))
    elif level == 2:
        a = Fraction(rng.nonzero(-7, 7))
        b = Fraction(rng.nonzero(-15, 15))
        c = Fraction(rng.randint(-25, 25))
    else:
        a = Fraction(rng.nonzero(-7, 7), rng.choice((2, 3, 4)))
        b = Fraction(rng.nonzero(-9, 9), rng.choice((1, 2, 3)))
        c = Fraction(rng.randint(-15, 15), rng.choice((2, 3, 5)))
    f = _rational(a) * x**2 + _rational(b) * x + _rational(c)
    answer = _rational(c - b * b / (4 * a))  # the vertex formula, in exact fractions
    word = "minimum" if a > 0 else "maximum"

    def verify() -> str:
        (critical,) = sp.solve(sp.diff(f, x), x)
        same(f.subs(x, critical), answer)
        return "vertex formula against solving f'(x) = 0"

    prompt = f"Find the {word} value of the function $f(x) = {latex(f)}$."
    return Draft(prompt, "number", answer, verify)


@template(SUBJECT, "exponential_equation")
def exponential_equation(rng: Rng, level: int) -> Draft:
    """An equation with the unknown in an exponent."""
    if level == 1:
        base = rng.choice((2, 3, 5, 7))
        factor = rng.randint(2, 9)
        total = rng.randint(10, 99)
        answer = sp.log(sp.Rational(total, factor)) / sp.log(base)
        shown = f"{latex(factor * sp.Integer(base) ** x)} = {total}"

        def sides(t: Any) -> tuple[Any, Any]:
            return factor * mp.mpf(base) ** t, mp.mpf(total)

        task = f"Solve for $x$: ${shown}$."
        roots = [answer]
    elif level == 2:
        left, right = rng.sample((2, 3, 5, 6, 7, 10), 2)
        p = rng.nonzero(-3, 3)
        q = rng.nonzero(-3, 3)
        if p == q:
            raise Retry
        answer = (q * sp.log(right) - p * sp.log(left)) / (sp.log(left) - sp.log(right))
        shown = f"{latex(sp.Integer(left) ** (x + p))} = {latex(sp.Integer(right) ** (x + q))}"

        def sides(t: Any) -> tuple[Any, Any]:
            return mp.mpf(left) ** (t + p), mp.mpf(right) ** (t + q)

        task = f"Solve for $x$: ${shown}$."
        roots = [answer]
    else:
        base = rng.choice((2, 3, 5))
        r, s = sorted(rng.sample(range(2, 12), 2))
        answer = sp.log(r * s) / sp.log(base)
        expr = sp.Integer(base) ** (2 * x) - (r + s) * sp.Integer(base) ** x + r * s
        shown = f"{latex(expr)} = 0"

        def sides(t: Any) -> tuple[Any, Any]:
            power = mp.mpf(base) ** t
            return power * power + r * s, (r + s) * power

        task = f"Find the sum of all real solutions of the equation ${shown}$."
        roots = [sp.log(r) / sp.log(base), sp.log(s) / sp.log(base)]

    def verify() -> str:
        def gap(t: Any) -> Any:
            first, second = sides(t)
            return mp.log(first) - mp.log(second)

        starts = [numeric(root) for root in roots]
        width = mp.mpf(1)
        if len(starts) == 2:
            width = abs(starts[0] - starts[1]) / 2
        found = []
        for start in starts:
            close(*sides(start), 1e-30)
            bracket = (start - width * mp.mpf("0.9"), start + width * mp.mpf("0.8"))
            found.append(mp.findroot(gap, bracket, solver="illinois"))
        close(mp.fsum(found), numeric(answer), 1e-25)
        return "closed form against a numerical root search of the equation"

    return Draft(task, "number", answer, verify)


def _trig_term(rng: Rng, *, fine: bool, names: tuple[str, ...]) -> tuple[Any, str, Any]:
    """Return (exact value, LaTeX, numerical function) of one trigonometric term.

    The angle is a multiple of pi/12.  Without ``fine`` it is a multiple of
    pi/6 or of pi/4 that is not a multiple of pi/2; with ``fine`` it is an odd
    multiple of pi/12 that is not a multiple of pi/4 (the 15-degree family).
    """
    while True:
        k = rng.randint(-11, 35)
        if k % 6 == 0:
            continue
        in_fine_family = k % 2 == 1 and k % 3 != 0
        if fine != in_fine_family:
            continue
        name = rng.choice(names)
        angle = sp.Rational(k, 12) * sp.pi
        value = getattr(sp, name)(angle)
        if value.has(sp.zoo, sp.nan) or value == 0:
            continue
        shown = f"\\{name}\\left({latex(angle)}\\right)"
        numerator = k

        def compute(name: str = name, numerator: int = numerator) -> Any:
            t = numerator * mp.pi / 12
            return {
                "sin": mp.sin,
                "cos": mp.cos,
                "tan": mp.tan,
                "cot": mp.cot,
                "sec": mp.sec,
                "csc": mp.csc,
            }[name](t)

        return value, shown, compute


@template(SUBJECT, "trig_exact_value")
def trig_exact_value(rng: Rng, level: int) -> Draft:
    """The exact value of a trigonometric expression at special angles."""
    if level == 1:
        value, shown, compute = _trig_term(rng, fine=False, names=_TRIG_NAMES)
        expr, parts = value, [compute]
        combine = "single"
    elif level == 2:
        first = _trig_term(rng, fine=False, names=_TRIG_NAMES)
        second = _trig_term(rng, fine=False, names=_TRIG_NAMES)
        combine = rng.choice(("sum", "difference", "product"))
        if combine == "sum":
            expr, shown = first[0] + second[0], f"{first[1]} + {second[1]}"
        elif combine == "difference":
            expr, shown = first[0] - second[0], f"{first[1]} - {second[1]}"
        else:
            expr, shown = first[0] * second[0], f"{first[1]} \\cdot {second[1]}"
        parts = [first[2], second[2]]
    else:
        first = _trig_term(rng, fine=True, names=("sin", "cos", "tan"))
        second = _trig_term(rng, fine=rng.chance(1, 2), names=("sin", "cos"))
        combine = rng.choice(("sum", "product"))
        if combine == "sum":
            expr, shown = first[0] + second[0], f"{first[1]} + {second[1]}"
        else:
            expr, shown = first[0] * second[0], f"{first[1]} \\cdot {second[1]}"
        parts = [first[2], second[2]]
    answer = sp.radsimp(tidy(expr))
    if answer.has(*(getattr(sp, name) for name in _TRIG_NAMES)):
        raise Retry

    def verify() -> str:
        values = [part() for part in parts]
        if combine == "single":
            direct = values[0]
        elif combine == "sum":
            direct = values[0] + values[1]
        elif combine == "difference":
            direct = values[0] - values[1]
        else:
            direct = values[0] * values[1]
        close(direct, numeric(answer), 1e-30)
        return "exact value against a 40-digit numerical evaluation"

    prompt = f"Find the exact value of ${shown}$."
    return Draft(prompt, "number", answer, verify, forbid=_TRIG_NAMES)


@template(SUBJECT, "inverse_function_value")
def inverse_function_value(rng: Rng, level: int) -> Draft:
    """A value of the inverse of a linear or a linear-fractional function."""
    a = rng.nonzero(-7, 7)
    b = rng.nonzero(-9, 9)
    k = rng.randint(-6, 6)
    if level == 1:
        if abs(a) == 1:
            raise Retry
        c, d = 0, 1
    else:
        c = rng.nonzero(-5, 5)
        d = rng.nonzero(-9, 9)
        if a * d - b * c == 0:
            raise Retry
    if a - c * k == 0:
        raise Retry
    f = (a * x + b) / (c * x + d) if c else a * x + b
    solution = Fraction(d * k - b, a - c * k)  # solving (a x + b) = k (c x + d)
    if c * solution + d == 0:
        raise Retry
    if level == 3:
        p = rng.nonzero(-5, 5)
        q = rng.randint(-8, 8)
        g = p * x + q
        value = p * solution + q
        prompt = (
            f"Let $f(x) = {latex(f)}$ and $g(x) = {latex(g)}$. "
            f"Find $g\\left(f^{{-1}}({k})\\right)$."
        )
    else:
        g = x
        value = solution
        prompt = f"Let $f(x) = {latex(f)}$. Find $f^{{-1}}({k})$."
    answer = _rational(value)

    def verify() -> str:
        solutions = sp.solve(sp.Eq(f, k), x)
        if len(solutions) != 1:
            raise AssertionError("the equation f(x) = k does not have one solution")
        same(g.subs(x, solutions[0]), answer)
        same(f.subs(x, solutions[0]), k)
        return "formula in exact fractions against solving f(x) = k"

    return Draft(prompt, "number", answer, verify)
