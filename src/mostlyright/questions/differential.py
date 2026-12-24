"""Templates for the subject "Differential calculus"."""

from __future__ import annotations

from typing import Any

import sympy as sp
from mpmath import mp

from ..prng import Rng
from .base import Draft, Retry, close, function, latex, numeric, template, tidy, usable, x

SUBJECT = "differential_calc"
_HALF = sp.Rational(1, 2)


def _family(rng: Rng, level: int) -> tuple[Any, list[Any]]:  # ruff: ignore[too-many-return-statements, too-many-branches]
    """Return a function of x and points at which its derivative is a neat value."""
    if level == 1:
        kind = rng.choice(("poly_exp", "power_log", "linear_sin", "linear_cos", "cubic"))
        if kind == "poly_exp":
            k = rng.choice((-2, -1, 2, 3))
            quadratic = rng.randint(1, 4) * x**2 + rng.randint(-4, 4) * x + rng.randint(-5, 5)
            return quadratic * sp.exp(k * x), [-1, 1, 2, _HALF]
        if kind == "power_log":
            return x ** rng.randint(2, 4) * sp.log(x) + rng.nonzero(-5, 5) * x, [1, 2, 3, sp.E]
        if kind in ("linear_sin", "linear_cos"):
            k = rng.choice((2, 3, 4))
            wave = sp.sin(k * x) if kind == "linear_sin" else sp.cos(k * x)
            linear = rng.nonzero(-5, 5) * x + rng.randint(-5, 5)
            return linear * wave, [sp.pi / k, sp.pi / (2 * k), sp.pi / (3 * k), sp.pi / (4 * k)]
        cubic = (
            rng.nonzero(-4, 4) * x**3
            + rng.randint(-6, 6) * x**2
            + rng.randint(-9, 9) * x
            + rng.randint(-9, 9)
        )
        return cubic, [-2, -1, 2, 3, _HALF, -3 * _HALF]
    if level == 2:
        kind = rng.choice((
            "quotient",
            "root",
            "log_quadratic",
            "exp_quadratic",
            "power_linear",
            "sin_quadratic",
            "ratio_root",
        ))
        if kind == "quotient":
            top = rng.nonzero(-5, 5) * x + rng.randint(-6, 6)
            return top / (x**2 + rng.randint(1, 6)), [-2, -1, 1, 2, 3]
        if kind == "root":
            return sp.sqrt(rng.randint(1, 5) * x**2 + rng.randint(1, 9)), [-2, -1, 1, 2, 3]
        if kind == "log_quadratic":
            return sp.log(rng.randint(1, 5) * x**2 + rng.randint(1, 7)), [-2, -1, 1, 2, 3]
        if kind == "exp_quadratic":
            return sp.exp(rng.choice((-2, -1, 1)) * x**2 + rng.nonzero(-3, 3) * x), [
                -1,
                1,
                2,
                _HALF,
            ]
        if kind == "power_linear":
            a = rng.choice((-3, -2, 2, 3))
            return (a * x + rng.nonzero(-4, 4)) ** rng.choice((4, 5, 6)), [-1, 1, 2]
        if kind == "sin_quadratic":
            return sp.sin(rng.randint(1, 3) * x**2 + rng.randint(0, 4)), [-1, 1, 2]
        return x / sp.sqrt(x**2 + rng.randint(1, 8)), [-2, -1, 1, 2]
    kind = rng.choice((
        "exp_over_quadratic",
        "power_exp_cos",
        "log_root",
        "atan_power",
        "sin_over_quadratic",
        "root_log",
        "gauss_linear",
    ))
    if kind == "exp_over_quadratic":
        return sp.exp(rng.choice((-2, -1, 1, 2)) * x) / (x**2 + rng.randint(1, 5)), [-1, 1, 2]
    if kind == "power_exp_cos":
        b = rng.choice((1, 2, 3))
        f = x ** rng.choice((1, 2)) * sp.exp(rng.choice((-1, 1, 2)) * x) * sp.cos(b * x)
        return f, [sp.pi / b, sp.pi / (2 * b), sp.pi / (3 * b)]
    if kind == "log_root":
        return sp.log(x**2 + rng.randint(1, 4)) * sp.sqrt(x + rng.randint(2, 6)), [-1, 1, 2, 3]
    if kind == "atan_power":
        return x ** rng.choice((1, 2)) * sp.atan(rng.randint(1, 3) * x), [-1, 1, 2]
    if kind == "sin_over_quadratic":
        a = rng.choice((1, 2, 3))
        return sp.sin(a * x) / (x**2 + rng.randint(1, 4)), [sp.pi / a, sp.pi / (2 * a)]
    if kind == "root_log":
        return x ** rng.choice((1, 2)) * sp.sqrt(x) * sp.log(x), [1, 4, 9]
    linear = rng.nonzero(-4, 4) * x + rng.randint(-4, 4)
    return linear * sp.exp(-rng.randint(1, 3) * x**2), [-1, 1, _HALF]


@template(SUBJECT, "derivative_value")
def derivative_value(rng: Rng, level: int) -> Draft:
    """The value of a derivative at a point."""
    f, points = _family(rng, level)
    point = sp.sympify(rng.choice(points))
    answer = usable(tidy(sp.diff(f, x).subs(x, point)))

    def verify() -> str:
        slope = mp.diff(function(f, x), numeric(point))
        close(slope, numeric(answer), 1e-25)
        return "symbolic derivative against numerical differentiation"

    prompt = f"Let $f(x) = {latex(f)}$. Find $f'\\left({latex(point)}\\right)$."
    return Draft(prompt, "number", answer, verify)


@template(SUBJECT, "derivative_expression")
def derivative_expression(rng: Rng, level: int) -> Draft:
    """The derivative of a function, as an expression."""
    f, _ = _family(rng, level)
    answer = usable(sp.diff(f, x))

    def verify() -> str:
        original, derived = function(f, x), function(answer, x)
        for point in ("0.37", "0.91", "1.63", "2.29"):
            t = mp.mpf(point)
            close(mp.diff(original, t), derived(t), 1e-25)
        return "symbolic derivative against numerical differentiation at four points"

    prompt = f"Find the derivative of $f(x) = {latex(f)}$ with respect to $x$."
    return Draft(prompt, "expression", answer, verify, variables=("x",))


def _limit_case(rng: Rng, level: int) -> tuple[Any, Any]:  # ruff: ignore[too-many-return-statements, too-many-branches]
    """Return (expression, point) for a limit question."""
    a = rng.nonzero(-6, 6)
    b = rng.nonzero(-6, 6)
    if level == 1:
        kind = rng.choice(("removable", "at_infinity", "conjugate"))
        if kind == "removable":
            p, q, r = rng.sample(range(-6, 7), 3)
            return sp.expand((x - p) * (x - q)) / sp.expand((x - p) * (x - r)), sp.Integer(p)
        if kind == "at_infinity":
            top = a * x**2 + rng.randint(-9, 9) * x + rng.randint(-9, 9)
            bottom = b * x**2 + rng.randint(-9, 9) * x + rng.nonzero(-9, 9)
            return top / bottom, sp.oo
        p = rng.choice((2, 3, 4, 5, 6, 7, 9))
        return (sp.sqrt(x) - sp.sqrt(p)) / (x - p), sp.Integer(p)
    if level == 2:
        kind = rng.choice((
            "sin_ratio",
            "exp_ratio",
            "cos_ratio",
            "tan_sin",
            "log_ratio",
            "sin_sin",
        ))
        if kind == "sin_ratio":
            return sp.sin(a * x) / (b * x), sp.Integer(0)
        if kind == "exp_ratio":
            return (sp.exp(a * x) - 1) / (b * x), sp.Integer(0)
        if kind == "cos_ratio":
            return (1 - sp.cos(a * x)) / (b * x**2), sp.Integer(0)
        if kind == "tan_sin":
            return sp.tan(a * x) / sp.sin(b * x), sp.Integer(0)
        if kind == "log_ratio":
            return sp.log(1 + a * x) / (b * x), sp.Integer(0)
        if abs(a) == abs(b):
            raise Retry
        return sp.sin(a * x) / sp.sin(b * x), sp.Integer(0)
    kind = rng.choice((
        "exp_second",
        "x_minus_sin",
        "root_at_infinity",
        "binomial_root",
        "cos_difference",
        "log_at_infinity",
        "tan_minus",
    ))
    if kind == "exp_second":
        return (sp.exp(a * x) - 1 - a * x) / (b * x**2), sp.Integer(0)
    if kind == "x_minus_sin":
        return b * (a * x - sp.sin(a * x)) / x**3, sp.Integer(0)
    if kind == "root_at_infinity":
        return sp.sqrt(x**2 + a * x + rng.randint(-9, 9)) - x, sp.oo
    if kind == "binomial_root":
        m = rng.choice((2, 3, 4))
        return ((1 + a * x) ** sp.Rational(1, m) - 1) / (b * x), sp.Integer(0)
    if kind == "cos_difference":
        if abs(a) == abs(b):
            raise Retry
        return (sp.cos(a * x) - sp.cos(b * x)) / x**2, sp.Integer(0)
    if kind == "log_at_infinity":
        return x * (sp.log(x + abs(a)) - sp.log(x)), sp.oo
    return (sp.tan(a * x) - a * x) / (b * x**3), sp.Integer(0)


@template(SUBJECT, "limit_value")
def limit_value(rng: Rng, level: int) -> Draft:
    """The value of a limit."""
    expr, point = _limit_case(rng, level)
    found = sp.limit(expr, x, sp.oo) if point == sp.oo else sp.limit(expr, x, point, dir="+-")
    answer = usable(tidy(found))

    def verify() -> str:
        with mp.workdps(60):
            f = function(expr, x)
            wanted = numeric(answer)
            if point == sp.oo:
                close(f(mp.mpf(10) ** 12), wanted, 1e-6)
            else:
                step = mp.mpf(10) ** -10
                close(f(numeric(point) + step), wanted, 1e-6)
                close(f(numeric(point) - step), wanted, 1e-6)
        return "symbolic limit against 60-digit evaluation next to the point"

    shown = latex(expr)
    if expr.is_Add:
        shown = f"\\left({shown}\\right)"
    prompt = f"Evaluate the limit $\\lim_{{x \\to {latex(point)}}} {shown}$."
    return Draft(prompt, "number", answer, verify)


def _tangent_case(rng: Rng, level: int) -> tuple[Any, Any]:
    """Return (function, point) for a tangent-line question."""
    if level == 1:
        cubic = (
            rng.nonzero(-3, 3) * x**3
            + rng.randint(-5, 5) * x**2
            + rng.randint(-6, 6) * x
            + rng.randint(-6, 6)
        )
        return cubic, sp.Integer(rng.choice((-2, -1, 1, 2)))
    if level == 2:
        kind = rng.choice(("root", "quotient", "reciprocal"))
        if kind == "root":
            a = rng.randint(1, 4)
            point = rng.choice((-1, 1, 2, 3))
            value = rng.randint(2, 5)
            return sp.sqrt(a * x + value * value - a * point), sp.Integer(point)
        if kind == "quotient":
            a, b, c = rng.nonzero(-4, 4), rng.randint(-5, 5), rng.nonzero(-4, 4)
            point = rng.choice((-2, -1, 1, 2, 3))
            if point + c == 0 or a * c - b == 0:
                raise Retry
            return (a * x + b) / (x + c), sp.Integer(point)
        return rng.nonzero(-6, 6) / (x**2 + rng.randint(1, 5)), sp.Integer(
            rng.choice((-2, -1, 1, 2))
        )
    kind = rng.choice(("exp_linear", "log_linear", "power_log", "sine", "gauss"))
    if kind == "exp_linear":
        linear = rng.nonzero(-3, 3) * x + rng.randint(-3, 3)
        return linear * sp.exp(rng.choice((-2, -1, 1, 2)) * x), sp.Integer(rng.choice((-1, 0, 1)))
    if kind == "log_linear":
        inner = rng.randint(1, 4) * x + rng.randint(0, 5)
        return rng.nonzero(-4, 4) * sp.log(inner) + rng.randint(-3, 3) * x, sp.Integer(
            rng.choice((1, 2))
        )
    if kind == "power_log":
        return x ** rng.choice((1, 2)) * sp.log(x), rng.choice((sp.Integer(1), sp.Integer(2), sp.E))
    if kind == "sine":
        k = rng.choice((1, 2, 3))
        f = rng.nonzero(-3, 3) * sp.sin(k * x) + x
        return f, rng.choice((sp.Integer(0), sp.pi / k, sp.pi / (2 * k), sp.pi / (3 * k)))
    return rng.nonzero(-4, 4) * sp.exp(rng.choice((-1, 1)) * x**2), sp.Integer(rng.choice((-1, 1)))


@template(SUBJECT, "tangent_line")
def tangent_line(rng: Rng, level: int) -> Draft:
    """The equation of a tangent line."""
    f, point = _tangent_case(rng, level)
    slope = tidy(sp.diff(f, x).subs(x, point))
    intercept = tidy(f.subs(x, point) - slope * point)
    answer = usable(sp.expand(slope * x + intercept))

    def verify() -> str:
        original, line = function(f, x), function(answer, x)
        at = numeric(point)
        close(line(at), original(at), 1e-25)
        close(line(at + 1) - line(at), mp.diff(original, at), 1e-25)
        return "symbolic tangent line against a numerical value and slope at the point"

    prompt = (
        f"Find the equation of the tangent line to the curve $y = {latex(f)}$ at the point "
        f"where $x = {latex(point)}$. Write it in the form $y = m x + b$."
    )
    return Draft(prompt, "expression", answer, verify, variables=("x",), names=("y",))
