"""Harder question types for the subject "Integral calculus"."""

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
)
from .tools import clear_latex, gauss, prime_logs

SUBJECT = "integral_calc"


def _integral(shown: str, low: Any, high: Any) -> str:
    return f"\\int_{{{latex(low)}}}^{{{latex(high)}}} {shown} \\, dx"


def _checked_by_quadrature(f: Any, low: Any, high: Any, answer: Any) -> str:
    area = mp.quad(function(f, x), mp.linspace(numeric(low), numeric(high), 4))
    close(area, numeric(answer), 1e-20)
    return "closed form against numerical quadrature"


# --------------------------------------------------------------------------
# Rational functions
# --------------------------------------------------------------------------


@harder_template(SUBJECT, "rational_integral")
def rational_integral(rng: Rng, level: int) -> Draft:
    """The definite integral of a rational function, by partial fractions."""
    a, b, c = rng.nonzero(-4, 4), rng.nonzero(-4, 4), rng.nonzero(-4, 4)
    low = sp.Integer(rng.randint(0, 1))
    high = low + rng.randint(1, 3)
    if level == 1:
        first, second, third = sorted(rng.sample(range(1, 6), 3))
        parts = [(a, x + first), (b, x + second), (c, x + third)]
        bottom = (x + first) * (x + second) * (x + third)
        primitive = sum(value * sp.log(factor) for value, factor in parts)
        f = sum(value / factor for value, factor in parts)
    elif level == 2:
        first, width = rng.randint(1, 4), rng.randint(1, 3)
        low, high = sp.Integer(0), sp.Integer(rng.choice((width, 2, 1)))
        bottom = (x + first) * (x**2 + width**2)
        primitive = (
            a * sp.log(x + first)
            + sp.Rational(b, 2) * sp.log(x**2 + width**2)
            + sp.Rational(c, width) * sp.atan(x / width)
        )
        f = a / (x + first) + (b * x + c) / (x**2 + width**2)
    else:
        first, second = rng.sample(range(1, 5), 2)
        bottom = sp.expand((x + first) ** 2 * (x + second))
        primitive = a * sp.log(x + first) - b / (x + first) + c * sp.log(x + second)
        f = a / (x + first) + b / (x + first) ** 2 + c / (x + second)
    top = sp.expand(sp.cancel(f * bottom))
    if top.is_number or sp.degree(top, x) == 0:
        raise Retry
    shown = f"\\frac{{{latex(top)}}}{{{latex(bottom)}}}"
    answer = usable(prime_logs(primitive.subs(x, high) - primitive.subs(x, low)))

    def verify() -> str:
        return _checked_by_quadrature(top / bottom, low, high, answer)

    return Draft(
        f"Evaluate the integral ${_integral(shown, low, high)}$.", "number", answer, verify
    )


# --------------------------------------------------------------------------
# Solids of revolution
# --------------------------------------------------------------------------


@harder_template(SUBJECT, "volume_of_revolution")
def volume_of_revolution(rng: Rng, level: int) -> Draft:
    """The volume of a solid made by turning the region between two curves about a line."""
    first, second = sorted(rng.sample(range(-2, 5), 2))
    scale = rng.choice((-2, -1, 1, 2))
    line = rng.randint(-2, 2) * x + rng.randint(-3, 6)
    curve = sp.expand(line + scale * (x - first) * (x - second))
    top, bottom = (line, curve) if scale > 0 else (curve, line)
    heights = [
        g.subs(x, point)
        for g in (line, curve)
        for point in (first, second, *sp.solve(sp.diff(g, x), x))
        if first <= point <= second
    ]
    least, greatest = min(heights), max(heights)
    about_a_vertical_line = level == 3
    if about_a_vertical_line:
        left = first - rng.randint(0, 3)
        axis = left if rng.chance(1, 2) else second + rng.randint(0, 3)
        distance = x - axis if axis <= first else axis - x
        volume = 2 * sp.pi * sp.integrate(sp.expand(distance * (top - bottom)), (x, first, second))
        name = "the $y$-axis" if axis == 0 else f"the line $x = {axis}$"
    else:
        if level == 1:
            if least < 0:
                raise Retry
            axis = 0
        else:
            axis = rng.choice((
                sp.floor(least) - rng.randint(1, 3),
                sp.ceiling(greatest) + rng.randint(1, 3),
            ))
        rings = abs(
            sp.integrate(sp.expand((top - axis) ** 2 - (bottom - axis) ** 2), (x, first, second))
        )
        volume = sp.pi * rings
        name = "the $x$-axis" if axis == 0 else f"the line $y = {axis}$"
    ratio = volume / sp.pi
    if ratio.q > 60:
        raise Retry

    def verify() -> str:
        upper, lower = function(top, x), function(bottom, x)
        pole = mp.mpf(int(axis))

        def strip(s: Any) -> Any:
            if about_a_vertical_line:
                return abs(s - pole) * (upper(s) - lower(s))
            return gauss(lambda t: abs(t - pole), lower(s), upper(s))

        # Pappus: every small piece of the region goes once around the axis.
        close(2 * mp.pi * gauss(strip, first, second), numeric(volume), 1e-25)
        if about_a_vertical_line:
            _rings_about_a_vertical_line(curve, line, (first, second), axis, numeric(volume))
        return "exact integral against the second standard method, evaluated numerically"

    prompt = (
        f"The region bounded by the curves $y = {latex(curve)}$ and $y = {latex(line)}$ is rotated "
        f"about {name}. Find the volume of the solid."
    )
    return Draft(prompt, "number", volume, verify)


def _rings_about_a_vertical_line(
    curve: Any, line: Any, ends: tuple[int, int], axis: int, volume: Any
) -> None:
    """Check a volume with rings: for each height, the region is cut by a horizontal line."""
    f, g = function(curve, x), function(line, x)
    lead = curve.coeff(x, 2)
    middle = numeric(-curve.coeff(x, 1) / (2 * lead))
    first, second = map(mp.mpf, ends)
    levels = {f(first), f(second)}
    if first < middle < second:
        levels.add(f(middle))
    levels = sorted(levels)

    def ring(height: Any) -> Any:
        # The points of the region at this height lie between the curve and the line.
        reach = mp.sqrt(max((height - f(middle)) / numeric(lead), mp.mpf(0)))
        cuts = [first, second, middle - reach, middle + reach]
        slope = g(mp.mpf(1)) - g(mp.mpf(0))
        if slope != 0:
            cuts.append((height - g(mp.mpf(0))) / slope)
        cuts = sorted(min(max(cut, first), second) for cut in cuts)
        total = mp.mpf(0)
        for a, b in pairwise(cuts):
            t = (a + b) / 2
            if b > a and (f(t) - height) * (g(t) - height) < 0:
                total += abs((b - axis) ** 2 - (a - axis) ** 2)
        return total

    with mp.workdps(20):
        found = mp.pi * mp.quad(ring, levels)
        close(found, volume, 1e-9)


# --------------------------------------------------------------------------
# Integration by parts, more than once
# --------------------------------------------------------------------------


def _parts_case(rng: Rng, level: int) -> tuple[Any, Any, Any]:
    """Return (integrand, lower limit, upper limit)."""
    zero, one = sp.Integer(0), sp.Integer(1)
    a, b = rng.nonzero(-3, 3), rng.randint(1, 3)
    if level == 1:
        kind = rng.choice(("cube_exp", "square_sin", "square_cos", "square_log"))
        if kind == "cube_exp":
            return x**3 * sp.exp(a * x), zero, sp.Integer(rng.choice((1, 2)))
        if kind == "square_log":
            return x ** rng.randint(1, 3) * sp.log(x) ** 2, one, rng.choice((sp.E, sp.Integer(2)))
        wave = sp.sin if kind == "square_sin" else sp.cos
        return (x**2 + rng.nonzero(-3, 3) * x) * wave(b * x), zero, sp.pi / b
    if level == 2:
        kind = rng.choice(("x_exp_sin", "x_exp_cos", "x_atan", "x2_atan", "x_asin"))
        if kind in ("x_exp_sin", "x_exp_cos"):
            wave = sp.sin if kind == "x_exp_sin" else sp.cos
            return x * sp.exp(rng.choice((-2, -1, 1, 2)) * x) * wave(b * x), zero, sp.pi / b
        if kind == "x_atan":
            return x * sp.atan(b * x), zero, one
        if kind == "x2_atan":
            return x ** rng.choice((2, 3)) * sp.atan(x), zero, rng.choice((one, sp.sqrt(3)))
        return x ** rng.choice((1, 2)) * sp.asin(x), zero, rng.choice((one, sp.Rational(1, 2)))
    kind = rng.choice(("x2_exp_sin", "x2_exp_cos", "log_cube", "exp_sin_squared", "x3_sin"))
    if kind in ("x2_exp_sin", "x2_exp_cos"):
        wave = sp.sin if kind == "x2_exp_sin" else sp.cos
        return x**2 * sp.exp(rng.choice((-1, 1)) * x) * wave(b * x), zero, sp.pi / b
    if kind == "log_cube":
        return x ** rng.randint(1, 3) * sp.log(x) ** 3, one, sp.E
    if kind == "exp_sin_squared":
        return x * sp.exp(rng.choice((-1, 1)) * x) * sp.sin(x) ** 2, zero, sp.pi
    return (x**3 + rng.nonzero(-3, 3) * x**2) * sp.sin(b * x), zero, sp.pi / b


@harder_template(SUBJECT, "repeated_parts")
def repeated_parts(rng: Rng, level: int) -> Draft:
    """A definite integral that needs integration by parts more than once."""
    f, low, high = _parts_case(rng, level)
    answer = usable(sp.expand(sp.integrate(sp.expand(f), (x, low, high))))
    answer = usable(tidy(answer))
    prompt = f"Evaluate the integral ${_integral(clear_latex(f), low, high)}$."

    def verify() -> str:
        return _checked_by_quadrature(f, low, high, answer)

    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# Powers of sine and cosine, and trigonometric substitution
# --------------------------------------------------------------------------

_ANGLES = (sp.pi / 6, sp.pi / 4, sp.pi / 3, sp.pi / 2)


def _power_of_waves(rng: Rng, m: int, n: int) -> tuple[Any, Any, Any, Any]:
    """Return sin^m cos^n, its limits, and the integral by the reduction formulas."""
    low, high = sorted(rng.sample((sp.Integer(0), *_ANGLES), 2), key=numeric)
    s, c = sp.sin(x), sp.cos(x)

    def primitive(p: int, q: int) -> Any:
        # Lower the power of the sine, then that of the cosine, by two at a time.
        if p >= 2:
            return -(s ** (p - 1)) * c ** (q + 1) / (p + q) + sp.Rational(p - 1, p + q) * primitive(
                p - 2, q
            )
        if p == 1:
            return -(c ** (q + 1)) / (q + 1)
        if q >= 2:
            return c ** (q - 1) * s / q + sp.Rational(q - 1, q) * primitive(0, q - 2)
        return s if q == 1 else x

    found = primitive(m, n)
    return s**m * c**n, low, high, found.subs(x, high) - found.subs(x, low)


def _substitution(rng: Rng) -> tuple[Any, Any, Any, Any]:
    """Return an integrand with a square root or a square, its limits, and the integral."""
    a = rng.randint(1, 4)
    angle = rng.choice(_ANGLES[:3])
    s, c, t = sp.sin(angle), sp.cos(angle), sp.tan(angle)
    zero = sp.Integer(0)
    kind = rng.choice((
        "square_over_root",
        "inverse_square",
        "square_times_root",
        "root_over_x",
        "inverse_with_root",
        "root_cubed",
        "shifted",
    ))
    if kind == "square_over_root":
        f = x**2 / sp.sqrt(a**2 - x**2)
        return f, zero, a * s, sp.Rational(a**2, 2) * (angle - s * c)
    if kind == "inverse_square":
        return 1 / (x**2 + a**2) ** 2, zero, a * t, (angle + s * c) / (2 * a**3)
    if kind == "square_times_root":
        value = sp.Rational(a**4, 8) * (angle - sp.sin(4 * angle) / 4)
        return x**2 * sp.sqrt(a**2 - x**2), zero, a * s, value
    if kind == "root_over_x":
        return sp.sqrt(x**2 - a**2) / x, sp.Integer(a), a / c, a * (t - angle)
    if kind == "inverse_with_root":
        f = 1 / (x**2 * sp.sqrt(x**2 + a**2))
        low, high = a * sp.sqrt(3) / 3, a * rng.choice((sp.Integer(1), sp.sqrt(3)))
        value = (sp.sqrt(low**2 + a**2) / low - sp.sqrt(high**2 + a**2) / high) / a**2
        return f, low, high, value
    if kind == "root_cubed":
        value = a**4 * (3 * angle / 8 + sp.sin(2 * angle) / 4 + sp.sin(4 * angle) / 32)
        return (a**2 - x**2) ** sp.Rational(3, 2), zero, a * s, value
    shift = rng.nonzero(-3, 3)
    f = 1 / sp.expand((x + shift) ** 2 + a**2) ** 2
    return f, sp.Integer(-shift), a * t - shift, (angle + s * c) / (2 * a**3)


@harder_template(SUBJECT, "trig_integral")
def trig_integral(rng: Rng, level: int) -> Draft:
    """Powers of sine and cosine, or a substitution that brings them in."""
    if level == 3:
        f, low, high, value = _substitution(rng)
    else:
        powers = (
            ((3, 2), (2, 3), (5, 0), (0, 5), (3, 4), (3, 3))
            if level == 1
            else (
                (2, 2),
                (4, 0),
                (0, 4),
                (4, 2),
                (2, 4),
                (0, 6),
            )
        )
        f, low, high, value = _power_of_waves(rng, *rng.choice(powers))
    answer = usable(sp.expand(sp.radsimp(value)))
    if answer == 0:
        raise Retry

    def verify() -> str:
        return _checked_by_quadrature(f, low, high, answer)

    return Draft(
        f"Evaluate the integral ${_integral(latex(f), low, high)}$.", "number", answer, verify
    )


# --------------------------------------------------------------------------
# Areas made of several regions, and areas in polar coordinates
# --------------------------------------------------------------------------


def _between_polynomials(rng: Rng, crossings: int) -> Draft:
    """The total area between two curves that cross three or four times."""
    places = sorted(rng.sample(range(-3, 5), crossings))
    second = sum(rng.randint(-4, 4) * x**power for power in range(3))
    gap = sp.expand(rng.choice((-2, -1, 1, 2)) * sp.prod([x - place for place in places]))
    if second == 0:
        raise Retry
    first = sp.expand(second + gap)
    area = sum(abs(sp.integrate(gap, (x, a, b))) for a, b in pairwise(places))

    def verify() -> str:
        roots = mp.polyroots([mp.mpf(int(c)) for c in sp.Poly(first - second, x).all_coeffs()])
        ends = sorted(mp.re(root) for root in roots)
        f, g = function(first, x), function(second, x)
        total = sum(abs(gauss(lambda t: f(t) - g(t), a, b, 6)) for a, b in pairwise(ends))
        close(total, numeric(area), 1e-25)
        return "exact integrals between whole crossings against roots and quadrature"

    prompt = (
        "Find the total area of the regions enclosed by the curves "
        f"$y = {latex(first)}$ and $y = {latex(second)}$."
    )
    return Draft(prompt, "number", area, verify)


def _between_polar_curves(rng: Rng) -> Draft:
    """The area inside one polar curve and outside another."""
    turn = sp.Symbol("theta", real=True)
    wave, middle = rng.choice(((sp.cos, sp.Integer(0)), (sp.sin, sp.pi / 2)))
    base, swing = rng.randint(1, 6), rng.randint(1, 6)
    if swing > base:
        raise Retry
    if rng.chance(1, 2):
        # A circle through the pole meets the other curve where its wave is 1/2.
        inside, outside = (2 * base + swing) * wave(turn), base + swing * wave(turn)
        half = sp.pi / 3
    else:
        part, half = rng.choice((
            (sp.Rational(1, 2), sp.pi / 3),
            (sp.Integer(0), sp.pi / 2),
            (-sp.Rational(1, 2), 2 * sp.pi / 3),
        ))
        inside, outside = base + swing * wave(turn), base + swing * part
        if not sp.sympify(outside).is_integer:
            raise Retry
    span = (turn, middle - half, middle + half)
    area = usable(tidy(sp.integrate(sp.expand(inside**2 - outside**2), span) / 2))

    def verify() -> str:
        f, g = function(inside, turn), function(outside, turn)

        def ring(t: Any) -> Any:
            """Return twice the area for each unit of angle that lies between the curves."""
            return max(max(f(t), 0) ** 2 - max(g(t), 0) ** 2, 0)

        low, high = numeric(span[1]), numeric(span[2])
        close(mp.quad(ring, mp.linspace(low, high, 5)) / 2, numeric(area), 1e-20)
        rest = 2 * mp.pi - (high - low)
        if any(ring(high + rest * index / 40) > mp.mpf(10) ** -20 for index in range(41)):
            raise VerificationError("the curves enclose another region")
        return "exact integral over the angles against quadrature of the ring between the curves"

    prompt = (
        "Find the area of the region that lies inside the curve "
        f"$r = {latex(inside)}$ and outside the curve $r = {latex(outside)}$ in polar coordinates."
    )
    return Draft(prompt, "number", area, verify)


@harder_template(SUBJECT, "total_area")
def total_area(rng: Rng, level: int) -> Draft:
    """An area made of several regions, or bounded by curves in polar coordinates."""
    if level == 2:
        return _between_polar_curves(rng)
    return _between_polynomials(rng, 3 if level == 1 else 4)
