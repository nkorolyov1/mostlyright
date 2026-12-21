"""Templates for the subject "Integral calculus"."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

import sympy as sp
from mpmath import mp

from ..prng import Rng
from .base import Draft, Retry, close, function, latex, numeric, template, tidy, usable, x

SUBJECT = "integral_calc"


def _shown(expr: Any) -> str:
    """Return LaTeX for an integrand, in brackets when it is a sum."""
    text = latex(expr)
    return f"\\left({text}\\right)" if expr.is_Add else text


def _definite_case(rng: Rng, level: int) -> tuple[Any, Any, Any]:
    """Return (integrand, lower limit, upper limit)."""
    a = rng.nonzero(-6, 6)
    b = rng.randint(-6, 6)
    if level == 1:
        if rng.chance(2, 3):
            f = a * x**3 + b * x**2 + rng.randint(-6, 6) * x + rng.randint(-6, 6)
            low = rng.randint(-3, 2)
            return f, sp.Integer(low), sp.Integer(low + rng.randint(1, 3))
        low, high = rng.choice(((0, 4), (1, 4), (1, 9), (0, 9), (4, 9)))
        return a * sp.sqrt(x) + rng.nonzero(-6, 6) * x, sp.Integer(low), sp.Integer(high)
    if level == 2:
        kind = rng.choice(("linear_exp", "trig_mix", "reciprocal"))
        if kind == "linear_exp":
            low, high = rng.choice(((0, 1), (0, 2), (-1, 1)))
            f = (a * x + b) * sp.exp(rng.choice((-2, -1, 1, 2)) * x)
            return f, sp.Integer(low), sp.Integer(high)
        if kind == "trig_mix":
            k = rng.choice((1, 2, 3))
            f = a * sp.cos(k * x) + rng.nonzero(-6, 6) * sp.sin(k * x)
            return f, sp.Integer(0), sp.pi / (rng.choice((1, 2, 3, 4, 6)) * k)
        shift = rng.randint(1, 4)
        low = rng.randint(0, 2)
        return a / (x + shift), sp.Integer(low), sp.Integer(low + rng.randint(1, 4))
    kind = rng.choice(("x2_exp", "x_cos", "x_log", "arctan", "x_root", "sin_squared", "log"))
    if kind == "x2_exp":
        return a * x**2 * sp.exp(-x), sp.Integer(0), sp.Integer(rng.choice((1, 2)))
    if kind == "x_cos":
        k = rng.choice((1, 2, 3))
        return a * x * sp.cos(k * x), sp.Integer(0), sp.pi / (rng.choice((1, 2)) * k)
    if kind == "x_log":
        return (
            x ** rng.choice((1, 2, 3)) * sp.log(x),
            sp.Integer(1),
            rng.choice((sp.E, sp.Integer(2))),
        )
    if kind == "arctan":
        c = rng.choice((1, 2, 3))
        high = rng.choice((sp.Integer(c), c * sp.sqrt(3)))
        return a / (x**2 + c * c), sp.Integer(0), high
    if kind == "x_root":
        return x * sp.sqrt(x**2 + rng.randint(1, 9)), sp.Integer(0), sp.Integer(rng.randint(1, 4))
    if kind == "sin_squared":
        k = rng.choice((1, 2, 3))
        return a * sp.sin(k * x) ** 2, sp.Integer(0), sp.pi / (rng.choice((1, 2, 4)) * k)
    return a * sp.log(x), sp.Integer(1), rng.choice((sp.E, sp.E**2, sp.Integer(2), sp.Integer(3)))


@template(SUBJECT, "definite_integral")
def definite_integral(rng: Rng, level: int) -> Draft:
    """The value of a definite integral."""
    f, low, high = _definite_case(rng, level)
    answer = usable(tidy(sp.integrate(f, (x, low, high))))

    def verify() -> str:
        area = mp.quad(function(f, x), [numeric(low), numeric(high)])
        close(area, numeric(answer), 1e-25)
        return "symbolic integral against numerical quadrature"

    prompt = (
        f"Evaluate the definite integral "
        f"$\\int_{{{latex(low)}}}^{{{latex(high)}}} {_shown(f)} \\, dx$."
    )
    return Draft(prompt, "number", answer, verify)


def _antiderivative_case(rng: Rng, level: int) -> Any:
    a = rng.nonzero(-6, 6)
    b = rng.randint(-6, 6)
    k = rng.choice((-3, -2, 2, 3))
    if level == 1:
        kind = rng.choice(("power_sum", "with_reciprocal", "root_sum"))
        if kind == "power_sum":
            return a * x ** rng.randint(3, 5) + rng.nonzero(-6, 6) * x ** rng.randint(1, 2) + b
        if kind == "with_reciprocal":
            return a * x**2 + b + rng.nonzero(-6, 6) / x
        return a * sp.sqrt(x) + rng.nonzero(-6, 6) / x**2
    if level == 2:
        kind = rng.choice(("linear_exp", "linear_cos", "linear_sin", "log_derivative", "arctan"))
        if kind == "linear_exp":
            return (a * x + b) * sp.exp(k * x)
        if kind == "linear_cos":
            return (a * x + b) * sp.cos(abs(k) * x)
        if kind == "linear_sin":
            return (a * x + b) * sp.sin(abs(k) * x)
        if kind == "log_derivative":
            p, q, r = rng.randint(1, 3), rng.randint(-4, 4), rng.randint(1, 9)
            if q * q - 4 * p * r >= 0:
                raise Retry
            return a * (2 * p * x + q) / (p * x**2 + q * x + r)
        return a / (x**2 + rng.choice((1, 2, 3, 4)) ** 2)
    kind = rng.choice((
        "x2_exp",
        "exp_sin",
        "exp_cos",
        "power_log",
        "squared",
        "partial_fractions",
        "x_over_root",
    ))
    if kind == "x2_exp":
        return x**2 * sp.exp(k * x)
    if kind == "exp_sin":
        return sp.exp(rng.choice((-2, -1, 1, 2)) * x) * sp.sin(rng.choice((1, 2, 3)) * x)
    if kind == "exp_cos":
        return sp.exp(rng.choice((-2, -1, 1, 2)) * x) * sp.cos(rng.choice((1, 2, 3)) * x)
    if kind == "power_log":
        return x ** rng.choice((1, 2, 3)) * sp.log(x)
    if kind == "squared":
        wave = rng.choice((sp.sin, sp.cos))
        return a * wave(rng.choice((1, 2, 3)) * x) ** 2
    if kind == "partial_fractions":
        first = rng.randint(1, 4)
        return a / ((x + first) * (x + first + rng.randint(1, 4)))
    return a * x / sp.sqrt(x**2 + rng.randint(1, 9))


@template(SUBJECT, "antiderivative")
def antiderivative(rng: Rng, level: int) -> Draft:
    """An indefinite integral."""
    f = _antiderivative_case(rng, level)
    answer = usable(sp.integrate(f, x))

    def verify() -> str:
        integrand, primitive = function(f, x), function(answer, x)
        for point in ("0.6", "1.3", "2.1"):
            t = mp.mpf(point)
            close(mp.diff(primitive, t), integrand(t), 1e-25)
        return "numerical derivative of the antiderivative against the integrand"

    prompt = f"Find the indefinite integral $\\int {_shown(f)} \\, dx$."
    return Draft(prompt, "antiderivative", answer, verify, variables=("x",), integrand=f)


@template(SUBJECT, "area_between_curves")
def area_between_curves(rng: Rng, level: int) -> Draft:
    """The area enclosed by two curves that cross at whole numbers."""
    count = 3 if level == 3 else 2
    roots = sorted(rng.sample(range(-4, 6), count))
    a = rng.choice((-2, -1, 1, 2))
    g = rng.randint(-4, 4) * x + rng.randint(-6, 6)
    if level == 2:
        other = rng.choice((-3, -2, -1, 1, 2, 3))
        if other + a == 0:
            raise Retry
        g = other * x**2 + g
    gap = a
    for root in roots:
        gap *= x - root
    f = sp.expand(g + gap)
    answer = sum(abs(sp.integrate(f - g, (x, low, high))) for low, high in pairwise(roots))

    def verify() -> str:
        upper, lower = function(f, x), function(g, x)
        area = mp.quad(lambda t: abs(upper(t) - lower(t)), [mp.mpf(root) for root in roots])
        close(area, numeric(answer), 1e-25)
        return "exact integrals between the crossings against quadrature of |f - g|"

    prompt = (
        f"Find the total area of the region enclosed by the curves $y = {latex(f)}$ "
        f"and $y = {latex(g)}$."
    )
    return Draft(prompt, "number", sp.sympify(answer), verify)


def _improper_case(rng: Rng, level: int) -> tuple[Any, Any, Any]:
    """Return (integrand, lower limit, upper limit)."""
    c = rng.nonzero(-6, 6)
    a = rng.randint(1, 4)
    zero, one = sp.Integer(0), sp.Integer(1)
    if level == 1:
        kind = rng.choice(("power_tail", "exp_decay", "inverse_square"))
        if kind == "power_tail":
            power = rng.choice((sp.Integer(2), sp.Integer(3), sp.Integer(4), sp.Rational(3, 2)))
            return c / x**power, one, sp.oo
        if kind == "exp_decay":
            return c * sp.exp(-a * x), zero, sp.oo
        return c / x**2, sp.Integer(rng.randint(2, 6)), sp.oo
    if level == 2:
        kind = rng.choice(("gamma", "arctan_tail", "root_singular", "power_log_unit"))
        if kind == "gamma":
            return x ** rng.choice((1, 2, 3)) * sp.exp(-a * x), zero, sp.oo
        if kind == "arctan_tail":
            return c / (x**2 + a * a), zero, sp.oo
        if kind == "root_singular":
            return c / sp.sqrt(x), zero, sp.Integer(rng.choice((1, 4, 9)))
        return x ** rng.choice((1, 2, 3)) * sp.log(x), zero, one
    kind = rng.choice(("exp_sin", "exp_cos", "gauss_x", "gauss_x2", "log_tail", "partial_tail"))
    b = rng.choice((1, 2, 3))
    if kind == "exp_sin":
        return sp.exp(-a * x) * sp.sin(b * x), zero, sp.oo
    if kind == "exp_cos":
        return sp.exp(-a * x) * sp.cos(b * x), zero, sp.oo
    if kind == "gauss_x":
        return c * x * sp.exp(-a * x**2), zero, sp.oo
    if kind == "gauss_x2":
        return x**2 * sp.exp(-a * x**2), zero, sp.oo
    if kind == "log_tail":
        return sp.log(x) / x ** rng.choice((2, 3)), one, sp.oo
    return c / ((x + a) * (x + a + rng.randint(1, 4))), zero, sp.oo


@template(SUBJECT, "improper_integral")
def improper_integral(rng: Rng, level: int) -> Draft:
    """The value of a convergent improper integral."""
    f, low, high = _improper_case(rng, level)
    answer = usable(tidy(sp.integrate(f, (x, low, high))))

    def verify() -> str:
        top = mp.inf if high == sp.oo else numeric(high)
        area = mp.quad(function(f, x), [numeric(low), top])
        close(area, numeric(answer), 1e-12)
        return "symbolic improper integral against numerical quadrature"

    prompt = (
        f"Evaluate the improper integral "
        f"$\\int_{{{latex(low)}}}^{{{latex(high)}}} {_shown(f)} \\, dx$."
    )
    return Draft(prompt, "number", answer, verify)
