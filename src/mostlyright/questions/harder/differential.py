"""Harder question types for the subject "Differential calculus"."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import (
    Draft,
    Retry,
    VerificationError,
    close,
    function,
    harder_template,
    latex,
    numeric,
    tidy,
    usable,
    x,
    y,
)
from .tools import read_back

SUBJECT = "differential_calc"
_HALF = sp.Rational(1, 2)


# --------------------------------------------------------------------------
# Implicit differentiation
# --------------------------------------------------------------------------


def _curve(rng: Rng, level: int) -> tuple[Any, tuple[int, int]]:
    """Return the left side F(x, y) of a curve F(x, y) = c, and a point on it."""
    a, b, c = rng.nonzero(-3, 3), rng.nonzero(-4, 4), rng.nonzero(-3, 3)
    if level == 2:
        kind = rng.choice(("exp_y", "log_y", "exp_product", "sin_y"))
        u = rng.nonzero(-3, 3)
        if kind == "exp_y":
            return a * x**2 + b * x * y + c * x * sp.exp(y), (u, 0)
        if kind == "log_y":
            return a * x**2 * y + b * sp.log(y) + c * y**2, (u, 1)
        if kind == "exp_product":
            return a * sp.exp(x * y) + b * x + c * y**2, (0, u)
        return a * x**2 + b * sp.sin(y) + c * x * y, (u, 0)
    kind = rng.choice(("cubic", "mixed", "folium"))
    point = (rng.nonzero(-2, 2), rng.nonzero(-2, 2))
    if kind == "cubic":
        return a * x**3 + b * x * y + c * y**2, point
    if kind == "mixed":
        return a * x**2 * y + b * x * y**2 + c * y**3 + rng.randint(-3, 3) * x, point
    return a * x**3 + b * x * y + c * y**3, point


def _implicit_coefficients(curve: Any, point: tuple[int, int], order: int) -> list[Any]:
    """Return the Taylor coefficients of y(x), found one after the other.

    y = y0 + c1 t + c2 t^2 + ... is put into the equation, and each unknown
    coefficient follows from the power of t at which it first appears.
    """
    t, unknown = sp.symbols("t unknown")
    height = sp.Integer(point[1])
    for power in range(1, order + 1):
        inside = curve.subs({x: point[0] + t, y: height + unknown * t**power}, simultaneous=True)
        term = sp.diff(inside, t, power).subs(t, 0) / sp.factorial(power)
        found = sp.solve(sp.expand(term), unknown)
        if len(found) != 1:
            raise VerificationError("a coefficient of the series is not determined")
        height += found[0] * t**power
    return [height.coeff(t, power) for power in range(order + 1)]


@harder_template(SUBJECT, "implicit_second_derivative")
def implicit_second_derivative(rng: Rng, level: int) -> Draft:
    """The second or the third derivative of a function given by an equation."""
    curve, point = _curve(rng, level)
    at = {x: point[0], y: point[1]}
    slope_below = sp.diff(curve, y).subs(at)
    if slope_below == 0:
        raise Retry
    order = 3 if level == 3 else 2
    first = -sp.diff(curve, x) / sp.diff(curve, y)
    found = first
    for _ in range(order - 1):
        found = sp.diff(found, x) + sp.diff(found, y) * first
    answer = sp.nsimplify(found.subs(at))
    if not answer.is_rational or answer == 0 or first.subs(at) == 0:
        raise Retry
    if abs(answer) > 2000 or answer.q > 5000:
        raise Retry  # the curve is almost vertical here, and only the numbers are hard

    def verify() -> str:
        coefficients = _implicit_coefficients(curve, point, order)
        if sp.simplify(coefficients[order] * sp.factorial(order) - answer) != 0:
            raise VerificationError("the series solution gives another derivative")
        return "implicit differentiation against the power series that solves the equation"

    symbol = f"\\frac{{d^{{{order}}} y}}{{d x^{{{order}}}}}"
    prompt = (
        f"The equation ${latex(curve)} = {latex(curve.subs(at))}$ defines $y$ as a function of "
        f"$x$ near the point $({point[0]}, {point[1]})$. Find ${symbol}$ at this point."
    )
    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# Higher derivatives
# --------------------------------------------------------------------------


def _third_order(rng: Rng, a: int, b: int) -> tuple[Any, list[Any]]:
    """Return a function for a third derivative, and points at which its value is neat."""
    kind = rng.choice(("power_log", "gauss", "power_exp", "fraction", "root"))
    if kind == "power_log":
        return a * x ** rng.randint(3, 5) * sp.log(x), [1, 2, 3]
    if kind == "gauss":
        return (a * x + b) * sp.exp(-(x**2)), [0, 1, -1]
    if kind == "power_exp":
        return (x**2 + a * x + b) * sp.exp(rng.choice((-2, 2, 3)) * x), [0, 1, -1]
    if kind == "fraction":
        return (a * x + b) / (x**2 + 1), [0, 1, -1]
    return a * x * sp.sqrt(2 * x + rng.choice((1, 2, 7))), [1]


def _fourth_order(rng: Rng, a: int, b: int) -> tuple[Any, list[Any]]:
    """Return a function for a fourth derivative, and points at which its value is neat."""
    kind = rng.choice(("exp_sin", "exp_cos", "log_quadratic", "gauss_cos", "root", "atan"))
    if kind == "exp_sin":
        return sp.exp(a * x) * sp.sin((b + 1) * x), [0, sp.pi / (b + 1)]
    if kind == "exp_cos":
        return x * sp.exp(a * x) * sp.cos(b * x), [0, sp.pi / b]
    if kind == "log_quadratic":
        return sp.log(x**2 + b), [1, -1, 2]
    if kind == "gauss_cos":
        return sp.exp(-(x**2)) * sp.cos((b + 1) * x), [0]
    if kind == "root":
        return sp.sqrt(x**2 + rng.choice((1, 3, 8))), [1, -1]
    return x * sp.atan(b * x), [1, -1]


def _fifth_order(rng: Rng, a: int, b: int) -> tuple[Any, list[Any]]:
    """Return a function for a fifth derivative, and points at which its value is neat."""
    kind = rng.choice(("fraction_exp", "log_exp", "atan_exp", "square_sin", "root_log", "tan"))
    if kind == "fraction_exp":
        return sp.exp(a * x) / (1 + b * x), [0]
    if kind == "log_exp":
        return sp.exp(a * x) * sp.log(1 + b * x), [0]
    if kind == "atan_exp":
        return sp.exp(a * x) * sp.atan(b * x), [0]
    if kind == "square_sin":
        return x**2 * sp.exp(a * x) * sp.sin(b * x), [0, sp.pi / b]
    if kind == "root_log":
        return a * sp.sqrt(x) * sp.log(x), [1, 4]
    return a * x * sp.tan(x), [sp.pi / 4, sp.pi / 3]


@harder_template(SUBJECT, "higher_derivative_value")
def higher_derivative_value(rng: Rng, level: int) -> Draft:
    """The value of the third, fourth or fifth derivative at a point."""
    order = level + 2
    make = {3: _third_order, 4: _fourth_order, 5: _fifth_order}[order]
    f, points = make(rng, rng.nonzero(-3, 3), rng.randint(1, 3))
    point = sp.sympify(rng.choice(points))
    answer = usable(tidy(sp.diff(f, x, order).subs(x, point)))
    if answer == 0:
        raise Retry

    def verify() -> str:
        with mp.workdps(60):
            coefficients = mp.taylor(function(f, x), numeric(point), order)
            close(coefficients[order] * mp.factorial(order), numeric(answer), 1e-15)
        return "symbolic derivative against numerically computed Taylor coefficients"

    mark = "'''" if order == 3 else f"^{{({order})}}"
    prompt = f"Let $f(x) = {latex(f)}$. Find $f{mark}\\left({latex(point)}\\right)$."
    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# Limits that need an expansion
# --------------------------------------------------------------------------


def _flat_cubic(rng: Rng, a: int) -> tuple[Any, Any]:
    """Return a function that starts with a cubic term at 0, and that coefficient."""
    third = sp.Rational(a**3, 6)
    return rng.choice((
        (sp.tan(a * x) - a * x, 2 * third),
        (a * x - sp.sin(a * x), third),
        (a * x - sp.atan(a * x), 2 * third),
        (sp.tan(a * x) - sp.sin(a * x), 3 * third),
        (sp.sin(a * x) - a * x * sp.cos(a * x), 2 * third),
        (sp.exp(a * x) - 1 - a * x - sp.Rational(a * a, 2) * x**2, third),
        (sp.log(1 + a * x) - a * x + sp.Rational(a * a, 2) * x**2, 2 * third),
    ))


def _flat_quartic(rng: Rng, a: int) -> tuple[Any, Any]:
    """Return a function that starts with a term of degree 4 at 0, and that coefficient."""
    fourth = sp.Rational(a**4, 24)
    return rng.choice((
        (sp.cos(a * x) - 1 + sp.Rational(a * a, 2) * x**2, fourth),
        (sp.log(sp.cos(a * x)) + sp.Rational(a * a, 2) * x**2, -2 * fourth),
        (sp.sin(a * x) ** 2 - a * a * x**2, -8 * fourth),
        (sp.exp(a * x**2) - 1 - a * x**2, sp.Rational(a * a, 2)),
        (sp.sqrt(1 + 2 * a * x**2) - 1 - a * x**2, -sp.Rational(a * a, 2)),
        (sp.cos(a * x) - sp.exp(-sp.Rational(a * a, 2) * x**2), -2 * fourth),
        (a * x * sp.sin(a * x) + 2 * sp.cos(a * x) - 2, -2 * fourth),
    ))


def _indeterminate(rng: Rng) -> tuple[str, Any, Any]:
    """Return the LaTeX of an expression of another indeterminate form, the point, the limit."""
    a, b = rng.randint(1, 4), rng.nonzero(-3, 3)
    kind = rng.choice((
        "cos_power",
        "sine_ratio_power",
        "euler_error",
        "euler_second_error",
        "cotangent",
        "exp_reciprocal",
        "log_reciprocal",
        "log_at_infinity",
    ))
    zero = sp.Integer(0)
    power = f"^{{{latex(b / x**2)}}}"
    euler = f"\\left({latex(1 + b * x)}\\right)^{{\\frac{{1}}{{x}}}} - {latex(sp.exp(b))}"
    if kind == "cos_power":
        shown = f"\\left({latex(sp.cos(a * x))}\\right){power}"
        return shown, zero, sp.exp(-sp.Rational(a * a * b, 2))
    if kind == "sine_ratio_power":
        shown = f"\\left({latex(sp.sin(a * x) / (a * x))}\\right){power}"
        return shown, zero, sp.exp(-sp.Rational(a * a * b, 6))
    if kind == "euler_error":
        limit = -sp.Rational(b * b, 2 * a) * sp.exp(b)
        return f"\\frac{{{euler}}}{{{latex(a * x)}}}", zero, limit
    if kind == "euler_second_error":
        # (1 + b x)^(1/x) = e^b (1 - b^2 x / 2 + (b^3 / 3 + b^4 / 8) x^2 + ...)
        first = latex(sp.Rational(b * b, 2) * sp.exp(b) * x)
        limit = sp.exp(b) * (sp.Rational(b**3, 3) + sp.Rational(b**4, 8))
        return f"\\frac{{{euler} + {first}}}{{x^{{2}}}}", zero, limit
    if kind == "cotangent":
        shown = f"\\frac{{1}}{{x^{{2}}}} - {latex(a * sp.cot(a * x) / x)}"
        return f"\\left({shown}\\right)", zero, sp.Rational(a * a, 3)
    b = abs(b)
    rest = latex(sp.Rational(b, a) / x)
    if kind == "exp_reciprocal":
        shown = f"\\frac{{{b}}}{{{latex(sp.exp(a * x) - 1)}}} - {rest}"
        return f"\\left({shown}\\right)", zero, -sp.Rational(b, 2)
    if kind == "log_reciprocal":
        shown = f"\\frac{{{b}}}{{{latex(sp.log(1 + a * x))}}} - {rest}"
        return f"\\left({shown}\\right)", zero, sp.Rational(b, 2)
    shown = f"{latex(a * x)} - x^{{2}} \\ln\\left(1 + \\frac{{{a}}}{{x}}\\right)"
    return f"\\left({shown}\\right)", sp.oo, sp.Rational(a * a, 2)


@harder_template(SUBJECT, "limit_by_expansion")
def limit_by_expansion(rng: Rng, level: int) -> Draft:
    """A limit for which several terms of an expansion are needed."""
    a, b = rng.nonzero(-3, 3), rng.nonzero(-3, 3)
    point: Any = sp.Integer(0)
    if level == 1:
        top, first = _flat_cubic(rng, a)
        shown, answer = f"\\frac{{{latex(top)}}}{{{latex(abs(b) * x**3)}}}", first / abs(b)
    elif level == 2:
        make = rng.choice((_flat_cubic, _flat_quartic))
        top, first = make(rng, a)
        bottom, second = make(rng, b)
        shown, answer = f"\\frac{{{latex(top)}}}{{{latex(bottom)}}}", first / second
        if abs(numeric((top / bottom).subs(x, _HALF / 5)) - numeric(answer)) < mp.mpf(10) ** -12:
            raise Retry  # the two functions are multiples of each other
    else:
        shown, point, answer = _indeterminate(rng)
    answer = usable(answer)

    def verify() -> str:
        with mp.workdps(150):
            f, wanted = function(read_back(shown, x), x), numeric(answer)
            if point == sp.oo:
                close(f(mp.mpf(10) ** 12), wanted, 1e-8)
            else:
                step = mp.mpf(10) ** -12
                close(f(step), wanted, 1e-8)
                close(f(-step), wanted, 1e-8)
        return "coefficients of the expansions against 150-digit evaluation next to the point"

    prompt = f"Evaluate the limit $\\lim_{{x \\to {latex(point)}}} {shown}$."
    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# The largest and the smallest value on an interval
# --------------------------------------------------------------------------


def _interval_case(rng: Rng, level: int) -> tuple[Any, list[Any], Any, Any]:
    """Return a function, its critical points, and the ends of an interval."""
    if level == 1:
        first, second = sorted(rng.sample(range(-3, 5), 2))
        scale = rng.choice((-2, -1, 1, 2)) * (1 if (first + second) % 2 == 0 else 2)
        slope = 3 * scale * (x - first) * (x - second)
        f = sp.expand(sp.integrate(sp.expand(slope), x)) + rng.randint(-9, 9)
        low = rng.randint(-5, first + 1)
        return (
            f,
            [sp.Integer(first), sp.Integer(second)],
            sp.Integer(low),
            sp.Integer(low + rng.randint(3, 7)),
        )
    if level == 2:
        # (x^2 + p x + q) e^(k x) with whole critical points.
        k = rng.choice((-1, 1))
        first, second = sorted(rng.sample(range(-4, 5), 2))
        p = -(first + second) - 2 * k
        q = first * second - k * p
        f = (x**2 + p * x + q) * sp.exp(k * x)
        low = rng.randint(-5, first + 1)
        return (
            f,
            [sp.Integer(first), sp.Integer(second)],
            sp.Integer(low),
            sp.Integer(low + rng.randint(3, 7)),
        )
    kind = rng.choice(("wave", "fraction", "log", "root"))
    if kind == "wave":
        # x + c sin x or x + c cos x, with cos x or sin x equal to 1/2 or to sqrt(3)/2.
        c = rng.choice((sp.Integer(2), sp.Integer(-2), 2 * sp.sqrt(3) / 3, sp.sqrt(2)))
        f = x + c * rng.choice((sp.sin(x), sp.cos(x)))
        points = sorted(
            sp.solveset(sp.diff(f, x), x, sp.Interval(0, 2 * sp.pi)),
            key=numeric,
        )
        return f, points, sp.Integer(0), 2 * sp.pi
    if kind == "fraction":
        c = rng.choice((1, 2, 3))
        shift = rng.nonzero(-4, 4)
        f = (2 * c * x + shift * 2) / (x**2 + rng.randint(1, 12))
        points = [root for root in sp.solve(sp.diff(f, x), x) if root.is_real]
        low = rng.randint(-4, 1)
        return f, points, sp.Integer(low), sp.Integer(low + rng.randint(3, 6))
    if kind == "log":
        a, c = rng.randint(1, 3), rng.randint(2, 9)
        f = a * x**2 - 2 * c * sp.log(x)
        return f, [sp.sqrt(sp.Rational(c, a))], sp.Integer(1), sp.Integer(rng.randint(3, 5))
    root = rng.choice((3, 4, 5))
    f = rng.choice((-1, 1)) * x * sp.sqrt(2 * root**2 - x**2) + rng.nonzero(-3, 3)
    low = sp.Integer(rng.randint(-2, 1))
    return f, [-sp.Integer(root), sp.Integer(root)], low, sp.Integer(root + 1)


@harder_template(SUBJECT, "absolute_extremum")
def absolute_extremum(rng: Rng, level: int) -> Draft:
    """The greatest or the least value on an interval, or their difference."""
    f, critical, low, high = _interval_case(rng, level)
    left, right = numeric(low), numeric(high)
    inside = [point for point in critical if left < numeric(point) < right]
    if not inside:
        raise Retry
    values = {point: usable(tidy(f.subs(x, point))) for point in (low, *inside, high)}
    ordered = sorted(values.values(), key=numeric)
    if any(abs(numeric(a) - numeric(b)) < mp.mpf(1) / 1000 for a, b in pairwise(ordered)):
        raise Retry
    least, greatest = ordered[0], ordered[-1]
    if level == 3:
        answer = usable(tidy(greatest - least))
        task = (
            "Let $M$ be the greatest and $m$ the least value of the function "
            f"$f(x) = {latex(f)}$ on the interval $[{latex(low)}, {latex(high)}]$. Find $M - m$."
        )
    else:
        wanted = rng.choice(("greatest", "least"))
        answer = greatest if wanted == "greatest" else least
        task = (
            f"Find the {wanted} value of the function $f(x) = {latex(f)}$ on the interval "
            f"$[{latex(low)}, {latex(high)}]$."
        )

    def verify() -> str:
        # Each sixtieth of the interval is searched for a turning point on its own.
        g = function(f, x)
        slope = function(sp.diff(f, x), x)
        start, end = numeric(low), numeric(high)
        grid = [start + (end - start) * index / 60 for index in range(60)] + [end]
        found = [g(end)]
        for a, b in pairwise(grid):
            if slope(a) * slope(b) < 0:
                found.append(g(mp.findroot(slope, (a, b), solver="anderson", verify=False)))
            found.append(g(a))
        close(max(found), numeric(greatest), 1e-20)
        close(min(found), numeric(least), 1e-20)
        return "exact values at the ends and the critical points against a search on the interval"

    return Draft(task, "number", answer, verify)


# --------------------------------------------------------------------------
# Tangent lines through a point outside the curve
# --------------------------------------------------------------------------


def _real_solutions(equation: Any) -> list[Any]:
    """Return the real solutions of a polynomial equation of which all but two are rational."""
    left = sp.Poly(equation, x)
    found = []
    for value, count in left.ground_roots().items():
        if count > 1:
            raise Retry
        found.append(value)
        left = sp.quo(left, sp.Poly(x - value, x))
    if left.degree() > 2:
        raise Retry
    if left.degree() == 2:
        a, b, c = left.all_coeffs()
        inside = b * b - 4 * a * c
        if inside > 0:
            found += [sp.expand((sign * sp.sqrt(inside) - b) / (2 * a)) for sign in (-1, 1)]
    return sorted(found, key=numeric)


def _curve_and_point(rng: Rng, level: int) -> tuple[Any, Any, tuple[int, int]]:
    """Return a curve, the factor that makes its contact condition a polynomial, and a point."""
    b, c, p, q = (rng.randint(-5, 5) for _ in range(4))
    contact = rng.nonzero(-3, 3)
    if level == 1:
        if rng.chance(1, 2):
            return rng.choice((-2, -1, 1, 2)) * x**2 + b * x + c, sp.Integer(1), (p, q)
        return rng.nonzero(-6, 6) / x + b, x**2, (p, q)
    if level == 2:
        f = x**3 + b * x**2 + c * x
        slope = sp.diff(f, x).subs(x, contact)
        return f, sp.Integer(1), (p, int(f.subs(x, contact) + slope * (p - contact)))
    # The tangent at the contact point meets the x-axis at a whole number.
    top = x**2 + b * x + c
    height = top.subs(x, contact)
    slope = height + sp.diff(top, x).subs(x, contact)
    if slope == 0 or height % slope != 0:
        raise Retry
    return top * sp.exp(x), sp.exp(-x), (int(contact - height / slope), 0)


@harder_template(SUBJECT, "tangents_through_point")
def tangents_through_point(rng: Rng, level: int) -> Draft:
    """The points of a curve whose tangent lines pass through a point outside the curve."""
    f, factor, (p, q) = _curve_and_point(rng, level)
    if abs(q) > 60 or (f.has(1 / x) and p == 0) or f.subs(x, p) == q:
        raise Retry
    condition = sp.expand(factor * (f + sp.diff(f, x) * (p - x) - q))
    values = _real_solutions(condition)
    if len(values) < 2 or any(
        abs(number.p) > 200 or number.q > 20 for v in values for number in v.atoms(sp.Rational)
    ):
        raise Retry
    if any(numeric(b) - numeric(a) < mp.mpf(1) / 4 for a, b in pairwise(values)):
        raise Retry

    def verify() -> str:
        curve = function(f, x)

        def miss(t: Any) -> Any:
            """Return how far above the point the tangent line at t passes."""
            return curve(t) + mp.diff(curve, t) * (p - t) - q

        for value in values:
            close(miss(numeric(value)), mp.mpf(0), 1e-15)
        with mp.workdps(20):
            # No solution lies on this grid: they are algebraic numbers, and pi is not.
            signs = [mp.sign(miss(mp.pi * (2 * index + 1) / 64)) for index in range(-420, 420)]
        if sum(1 for a, b in pairwise(signs) if a * b < 0) != len(values):
            raise VerificationError("a search finds another number of tangent lines")
        return "contact condition solved exactly against tangent lines with a numerical slope"

    prompt = (
        "Find the $x$-coordinates of all points at which the tangent line to the curve "
        f"$y = {latex(f)}$ passes through the point $({p}, {q})$."
    )
    return Draft(prompt, "set", values, verify)
