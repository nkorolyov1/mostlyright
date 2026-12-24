"""Templates for the subject "Multivariable calculus"."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import sympy as sp
from mpmath import mp

from ..prng import Rng
from .base import (
    Draft,
    Retry,
    VerificationError,
    close,
    function,
    latex,
    numeric,
    template,
    tidy,
    usable,
    x,
    y,
    z,
)

SUBJECT = "multivariable_calculus"

_TARGETS = {
    ((1, 0),): "\\frac{\\partial f}{\\partial x}",
    ((0, 1),): "\\frac{\\partial f}{\\partial y}",
    ((1, 1),): "\\frac{\\partial^2 f}{\\partial x \\, \\partial y}",
    ((2, 0), (0, 2)): (
        "\\frac{\\partial^2 f}{\\partial x^2} + \\frac{\\partial^2 f}{\\partial y^2}"
    ),
    ((1, 2),): "\\frac{\\partial^3 f}{\\partial x \\, \\partial y^2}",
}


def _partial(expr: Any, order: tuple[int, int]) -> Any:
    for symbol, count in zip((x, y), order, strict=True):
        for _ in range(count):
            expr = sp.diff(expr, symbol)
    return expr


@template(SUBJECT, "partial_derivative_value")
def partial_derivative_value(rng: Rng, level: int) -> Draft:
    """The value of a partial derivative at a point."""
    a, b, c = rng.nonzero(-4, 4), rng.nonzero(-4, 4), rng.nonzero(-4, 4)
    if level == 1:
        f = a * x**3 * y + b * x**2 * y**2 + c * x * y**3 + rng.randint(-5, 5) * x
        orders: tuple[tuple[int, int], ...] = rng.choice((((1, 0),), ((0, 1),)))
    elif level == 2:
        kind = rng.choice(("exp_product", "sin_product", "power_exp"))
        if kind == "exp_product":
            f = sp.exp(rng.choice((-1, 1, 2)) * x * y) * (b * x + c * y)
        elif kind == "sin_product":
            f = sp.sin(rng.choice((1, 2)) * x * y) + b * x**2 * y
        else:
            f = x ** rng.choice((1, 2)) * y**2 * sp.exp(rng.choice((-1, 1)) * x + y)
        orders = ((1, 1),)
    else:
        kind = rng.choice(("log", "quotient", "exp_cos", "root"))
        if kind == "log":
            f = sp.log(rng.randint(1, 3) * x**2 + rng.randint(1, 3) * y**2)
        elif kind == "quotient":
            f = a * x / (y**2 + rng.randint(1, 4))
        elif kind == "exp_cos":
            f = sp.exp(rng.choice((-1, 1, 2)) * x) * sp.cos(rng.choice((1, 2)) * y)
        else:
            f = sp.sqrt(x**2 + y**2 + rng.randint(1, 6))
        orders = rng.choice((((2, 0), (0, 2)), ((1, 2),)))
    point = (rng.choice((-2, -1, 1, 2)), rng.choice((-2, -1, 1, 2)))
    exact = sum(_partial(f, order) for order in orders)
    answer = usable(tidy(exact.subs({x: point[0], y: point[1]})))

    def verify() -> str:
        surface = function(f, x, y)
        total = mp.fsum(mp.diff(surface, (point[0], point[1]), order) for order in orders)
        close(total, numeric(answer), 1e-15)
        return "symbolic partial derivatives against numerical differentiation"

    prompt = (
        f"Let $f(x, y) = {latex(f)}$. Find ${_TARGETS[orders]}$ "
        f"at the point $({point[0]}, {point[1]})$."
    )
    return Draft(prompt, "number", answer, verify)


@template(SUBJECT, "directional_derivative")
def directional_derivative(rng: Rng, level: int) -> Draft:
    """A directional derivative at a point."""
    a, b = rng.nonzero(-4, 4), rng.nonzero(-4, 4)
    if level == 3:
        symbols: tuple[Any, ...] = (x, y, z)
        kind = rng.choice(("polynomial", "exp"))
        if kind == "polynomial":
            f = a * x * y * z + b * x**2 * z + rng.nonzero(-4, 4) * y * z**2
        else:
            f = sp.exp(rng.choice((-1, 1)) * x) * y * z + b * y**2
        direction = rng.choice((
            (1, 2, 2),
            (2, -1, 2),
            (2, 3, 6),
            (1, 1, 1),
            (4, -4, 7),
            (1, -2, 3),
        ))
        point = tuple(rng.choice((-2, -1, 1, 2)) for _ in symbols)
    else:
        symbols = (x, y)
        if level == 1:
            f = a * x**2 * y + b * x * y**2 + rng.randint(-5, 5) * x + rng.randint(-5, 5) * y
            point = (rng.choice((-2, -1, 1, 2, 3)), rng.choice((-2, -1, 1, 2, 3)))
        else:
            kind = rng.choice(("exp", "log", "norm"))
            if kind == "exp":
                f = sp.exp(rng.choice((-1, 1, 2)) * x) * y**2 + b * x * y
                point = (rng.choice((0, 1, -1)), rng.choice((-2, -1, 1, 2)))
            elif kind == "log":
                f = a * x * sp.log(y) + b * y
                point = (rng.choice((-2, -1, 1, 2)), rng.choice((1, 2, 3)))
            else:
                f = a * sp.sqrt(x**2 + y**2)
                point = rng.choice(((3, 4), (4, 3), (-3, 4), (5, 12), (6, -8)))
        direction = rng.choice((
            (3, 4),
            (4, 3),
            (-3, 4),
            (5, 12),
            (1, 1),
            (1, 2),
            (2, -1),
            (1, -1),
            (-4, 3),
            (2, 3),
        ))
    at = dict(zip(symbols, point, strict=True))
    length = sp.sqrt(sum(component**2 for component in direction))
    gradient = [sp.diff(f, symbol).subs(at) for symbol in symbols]
    dot = sum(g * v for g, v in zip(gradient, direction, strict=True))
    answer = usable(sp.radsimp(tidy(dot / length)))

    def verify() -> str:
        surface = function(f, *symbols)
        norm = mp.sqrt(mp.fsum(component**2 for component in direction))

        def along(t: Any) -> Any:
            return surface(*(p + t * v / norm for p, v in zip(point, direction, strict=True)))

        close(mp.diff(along, mp.mpf(0)), numeric(answer), 1e-25)
        return "gradient formula against the numerical derivative along the direction"

    names = ", ".join(str(symbol) for symbol in symbols)
    where = ", ".join(str(value) for value in point)
    vector = ", ".join(str(component) for component in direction)
    prompt = (
        f"Find the directional derivative of $f({names}) = {latex(f)}$ at the point "
        f"$({where})$ in the direction of the vector $\\langle {vector} \\rangle$."
    )
    return Draft(prompt, "number", answer, verify)


def _double_case(rng: Rng, level: int) -> tuple[Any, Any, Any, Any, Any]:
    """Return (integrand, x from, x to, y from, y to); the y limits may contain x."""
    a, b, c = rng.nonzero(-5, 5), rng.nonzero(-5, 5), rng.randint(-5, 5)
    zero, one = sp.Integer(0), sp.Integer(1)
    if level == 1:
        f = a * x**2 * y + b * x * y + c if rng.chance(1, 2) else a * x * y**2 + b * x + c * y
        left, bottom = rng.randint(-1, 1), rng.randint(-1, 1)
        return (
            f,
            sp.Integer(left),
            sp.Integer(left + rng.randint(1, 3)),
            sp.Integer(bottom),
            sp.Integer(bottom + rng.randint(1, 3)),
        )
    if level == 2:
        kind = rng.choice(("x_exp_xy", "x_cos_xy", "exp_sum", "inverse_square"))
        if kind == "x_exp_xy":
            return x * sp.exp(x * y), zero, sp.Integer(rng.choice((1, 2))), zero, one
        if kind == "x_cos_xy":
            return a * x * sp.cos(x * y), zero, one, zero, sp.pi / rng.choice((1, 2))
        if kind == "exp_sum":
            f = sp.exp(rng.choice((-2, -1, 1, 2)) * x + rng.choice((-2, -1, 1, 2)) * y)
            return f, zero, one, zero, sp.Integer(rng.choice((1, 2)))
        return (
            a / (x + y) ** 2,
            one,
            sp.Integer(rng.choice((2, 3))),
            one,
            sp.Integer(rng.choice((2, 3))),
        )
    kind = rng.choice(("parabola_line", "triangle", "root_region"))
    if kind == "parabola_line":
        return a * x + b * y, zero, one, x**2, x
    if kind == "triangle":
        return a * x**2 + b * x * y + c * y, zero, sp.Integer(rng.choice((1, 2, 3))), zero, x
    return a * x * y, zero, sp.Integer(rng.choice((1, 4))), zero, sp.sqrt(x)


@template(SUBJECT, "double_integral")
def double_integral(rng: Rng, level: int) -> Draft:
    """The value of an iterated double integral."""
    f, left, right, bottom, top = _double_case(rng, level)
    answer = usable(tidy(sp.integrate(f, (y, bottom, top), (x, left, right))))

    def verify() -> str:
        with mp.workdps(20):
            surface = function(f, x, y)
            low, high = function(bottom, x), function(top, x)

            def inner(s: Any) -> Any:
                return mp.quad(lambda t: surface(s, t), [low(s), high(s)])

            total = mp.quad(inner, [numeric(left), numeric(right)])
            close(total, numeric(answer), 1e-12)
        return "symbolic iterated integral against nested numerical quadrature"

    shown = latex(f)
    if f.is_Add:
        shown = f"\\left({shown}\\right)"
    prompt = (
        f"Evaluate the iterated integral $\\int_{{{latex(left)}}}^{{{latex(right)}}} "
        f"\\int_{{{latex(bottom)}}}^{{{latex(top)}}} {shown} \\, dy \\, dx$."
    )
    return Draft(prompt, "number", answer, verify)


@template(SUBJECT, "critical_point")
def critical_point(rng: Rng, level: int) -> Draft:
    """The only critical point of a quadratic function of two or three variables."""
    size = 3 if level == 3 else 2
    symbols = (x, y, z)[:size]
    # f = (1/2) v^T H v + linear . v + constant, with a symmetric whole-number H.
    hessian = [[0] * size for _ in range(size)]
    for i in range(size):
        hessian[i][i] = 2 * rng.nonzero(-4, 4)
        for j in range(i + 1, size):
            hessian[i][j] = hessian[j][i] = rng.randint(-4, 4)
    matrix = sp.Matrix(hessian)
    if matrix.det() == 0:
        raise Retry
    if level == 1:
        planned = [rng.randint(-5, 5) for _ in range(size)]
        linear = [-sum(h * v for h, v in zip(row, planned, strict=True)) for row in hessian]
    else:
        linear = [rng.randint(-9, 9) for _ in range(size)]
    f = sp.expand(
        sum(
            sp.Rational(hessian[i][j], 2) * symbols[i] * symbols[j]
            for i in range(size)
            for j in range(size)
        )
        + sum(coefficient * symbol for coefficient, symbol in zip(linear, symbols, strict=True))
        + rng.randint(-9, 9)
    )
    solutions = sp.solve([sp.diff(f, symbol) for symbol in symbols], list(symbols), dict=True)
    if len(solutions) != 1:
        raise Retry
    point = [solutions[0][symbol] for symbol in symbols]
    if level > 1 and (
        all(value.is_integer for value in point) or any(value.q > 60 for value in point)
    ):
        raise Retry

    def verify() -> str:
        values = [Fraction(int(value.p), int(value.q)) for value in point]
        for row, constant in zip(hessian, linear, strict=True):
            if sum(h * v for h, v in zip(row, values, strict=True)) + constant != 0:
                raise VerificationError("the gradient is not zero at the point")
        return "solution of grad f = 0 against the gradient evaluated in exact fractions"

    names = ", ".join(str(symbol) for symbol in symbols)
    prompt = (
        f"Find the critical point of the function $f({names}) = {latex(f)}$. "
        f"Give its coordinates $({names})$."
    )
    return Draft(prompt, "tuple", point, verify, names=tuple(str(symbol) for symbol in symbols))
