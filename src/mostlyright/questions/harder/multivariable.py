"""Harder question types for the subject "Multivariable calculus"."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from fractions import Fraction
from itertools import pairwise
from math import lcm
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
    rational,
    usable,
    x,
    y,
    z,
)
from .tools import gauss, turn

SUBJECT = "multivariable_calculus"


# --------------------------------------------------------------------------
# Polynomials over a disc and over solids with a circular section
# --------------------------------------------------------------------------


def _double_factorial(count: int) -> int:
    return 1 if count <= 0 else count * _double_factorial(count - 2)


def _round(i: int, j: int) -> Fraction:
    """Return the integral of cos^i sin^j over a full turn, in units of pi."""
    if i % 2 or j % 2:
        return Fraction(0)
    return Fraction(
        2 * _double_factorial(i - 1) * _double_factorial(j - 1), _double_factorial(i + j)
    )


def _terms(expr: Any) -> list[tuple[tuple[int, int, int], Fraction]]:
    """Return the terms of a polynomial in x, y and z: the powers and the coefficient."""
    found = sp.Poly(sp.expand(expr), x, y, z).terms()
    return [(powers, Fraction(int(value.p), int(value.q))) for powers, value in found]


def _over_disc(expr: Any, square: Fraction | int) -> Any:
    """Return the integral of a polynomial in x and y over the disc x^2 + y^2 <= square."""
    total = Fraction(0)
    for (i, j, _), value in _terms(expr):
        half = (i + j) // 2
        total += value * _round(i, j) * Fraction(square) ** (half + 1) / (i + j + 2)
    return rational(total) * sp.pi


def _monomial(rng: Rng, choices: Sequence[Any]) -> Any:
    return rng.nonzero(-3, 3) * rng.choice(choices)


def _shown_sum(expr: Any) -> str:
    text = latex(expr)
    return f"\\left({text}\\right)" if expr.is_Add else text


# --------------------------------------------------------------------------
# Extrema under a constraint
# --------------------------------------------------------------------------


def _greatest_on_a_curve(f: Any, a: int, b: int, c: int) -> Any:
    """Return the greatest value of f(x, y) on a x^2 + b y^2 = c, found numerically."""
    surface = function(f, x, y)
    wide, high = mp.sqrt(mp.mpf(c) / a), mp.sqrt(mp.mpf(c) / b)

    def along(t: Any) -> Any:
        return surface(wide * mp.cos(t), high * mp.sin(t))

    steps = 180
    values = [along(2 * mp.pi * index / steps) for index in range(steps)]
    best = 2 * mp.pi * values.index(max(values)) / steps
    top = mp.findroot(lambda t: mp.diff(along, t), best)
    return max(along(top), *values)


@harder_template(SUBJECT, "constrained_extremum")
def constrained_extremum(rng: Rng, level: int) -> Draft:
    """The greatest or the least value of a function on an ellipse or an ellipsoid."""
    a, b, c = rng.randint(1, 4), rng.randint(1, 4), rng.randint(1, 4)
    size = rng.choice((1, 2, 3, 4, 6, 8, 9, 12))
    if level == 1:
        u, v = rng.nonzero(-5, 5), rng.nonzero(-5, 5)
        f, symbols, side = u * x + v * y, (x, y), a * x**2 + b * y**2
        greatest = sp.sqrt(size * (sp.Rational(u * u, a) + sp.Rational(v * v, b)))
        word, answer = rng.choice((("maximum", greatest), ("minimum", -greatest)))
    elif level == 2:
        powers = rng.choice(((2, 1, 0), (1, 2, 0), (3, 1, 0), (1, 1, 1), (2, 1, 1), (1, 1, 2)))
        weight = rng.nonzero(-3, 3)
        symbols = (x, y, z) if powers[2] else (x, y)
        f = weight * x ** powers[0] * y ** powers[1] * z ** powers[2]
        side = sum(k * s**2 for k, s in zip((a, b, c), symbols, strict=False))
        degree = sum(powers)
        # At the extremum each term of the constraint is in proportion to its power.
        answer = sp.Integer(abs(weight))
        for power, factor in zip(powers, (a, b, c), strict=True):
            if power:
                answer *= sp.sqrt(sp.Rational(size * power, factor * degree)) ** power
        word = "maximum"
    else:
        u, v, w = rng.nonzero(-5, 5), rng.nonzero(-6, 6), rng.nonzero(-5, 5)
        f, symbols, side = u * x**2 + v * x * y + w * y**2, (x, y), a * x**2 + b * y**2
        inside = (u * b - w * a) ** 2 + a * b * v * v
        sign, word = rng.choice(((1, "maximum"), (-1, "minimum")))
        answer = size * (u * b + w * a + sign * sp.sqrt(inside)) / (2 * a * b)
    answer = usable(sp.radsimp(sp.expand(answer)))

    def verify() -> str:
        flip = -1 if word == "minimum" else 1
        if len(symbols) == 2:
            close(_greatest_on_a_curve(flip * f, a, b, size), flip * numeric(answer), 1e-20)
            return "Lagrange's condition against a numerical search along the curve"
        surface = function(f, *symbols)
        axes = [mp.sqrt(mp.mpf(size) / k) for k in (a, b, c)]
        best = -mp.inf
        for i in range(1, 60):
            for j in range(120):
                s, t = mp.pi * i / 60, 2 * mp.pi * j / 120
                best = max(
                    best,
                    surface(
                        axes[0] * mp.sin(s) * mp.cos(t),
                        axes[1] * mp.sin(s) * mp.sin(t),
                        axes[2] * mp.cos(s),
                    ),
                )
        wanted = numeric(answer)
        if best > wanted * (1 + mp.mpf(10) ** -25) or best < wanted * mp.mpf("0.99"):
            raise VerificationError("the values on the surface do not agree with the maximum")
        return "Lagrange's condition against the values at 7,080 points of the surface"

    names = ", ".join(str(symbol) for symbol in symbols)
    prompt = (
        f"Find the {word} value of the function $f({names}) = {latex(f)}$ subject to the "
        f"constraint ${latex(side)} = {size}$."
    )
    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# Triple integrals
# --------------------------------------------------------------------------

_INTEGRANDS = (x, y, z, x * y, x * z, y * z, x**2, y**2, z**2, x * y * z)


def _two_terms(rng: Rng, choices: Sequence[Any]) -> Any:
    first, second = rng.sample(choices, 2)
    return rng.nonzero(-3, 3) * first + rng.nonzero(-3, 3) * second


def _tetrahedron(rng: Rng) -> tuple[Any, str, Any, Callable[[Any], Any]]:
    a, b, c = (rng.randint(1, 4) for _ in range(3))
    f = _two_terms(rng, _INTEGRANDS)
    total = Fraction(0)
    for (i, j, k), value in _terms(f):
        # The integral of x^i y^j z^k over x/a + y/b + z/c <= 1 (Dirichlet).
        total += (
            value
            * a ** (i + 1)
            * b ** (j + 1)
            * c ** (k + 1)
            * Fraction(
                int(sp.factorial(i) * sp.factorial(j) * sp.factorial(k)),
                int(sp.factorial(i + j + k + 3)),
            )
        )
    size = lcm(a, b, c)
    plane = f"{latex(size // a * x + size // b * y + size // c * z)} = {size}"
    where = f"the tetrahedron bounded by the coordinate planes and the plane ${plane}$"

    def check(g: Any) -> Any:
        def over_z(s: Any, t: Any) -> Any:
            return gauss(lambda r: g(s, t, r), 0, c * (1 - s / a - t / b), 6)

        def over_y(s: Any) -> Any:
            return gauss(lambda t: over_z(s, t), 0, b * (1 - s / a), 6)

        return gauss(over_y, 0, a, 6)

    return f, where, rational(total), check


def _under_a_surface(rng: Rng) -> tuple[Any, str, Any, Callable[[Any], Any]]:
    a, b = rng.randint(1, 3), rng.randint(1, 3)
    top = rng.choice((
        x + y + rng.randint(0, 3),
        x**2 + y**2,
        x * y + rng.randint(1, 3),
        rng.randint(1, 3) * x + y**2,
        x**2 + rng.randint(1, 3),
    ))
    f = _two_terms(rng, _INTEGRANDS)
    # The triangle (0, 0), (a, 0), (a, b), or the triangle (0, 0), (0, b), (a, b).
    lower = rng.chance(1, 2)
    slope = sp.Rational(b, a) * x
    limits = (sp.Integer(0), slope) if lower else (slope, sp.Integer(b))
    corner = f"({a}, 0)" if lower else f"(0, {b})"
    inner = sp.integrate(f, (z, 0, top))
    total = sp.integrate(sp.expand(sp.integrate(sp.expand(inner), (y, *limits))), (x, 0, a))
    where = (
        f"the solid below the surface $z = {latex(top)}$ and above the triangle in the "
        f"$xy$-plane with the vertices $(0, 0)$, ${corner}$ and $({a}, {b})$"
    )

    def check(g: Any) -> Any:
        height = function(top, x, y)
        bottom, end = function(limits[0], x), function(limits[1], x)

        def over_z(s: Any, t: Any) -> Any:
            return gauss(lambda r: g(s, t, r), 0, height(s, t), 6)

        return gauss(lambda s: gauss(lambda t: over_z(s, t), bottom(s), end(s), 10), 0, a, 12)

    return f, where, total, check


def _round_solid(rng: Rng) -> tuple[Any, str, Any, Callable[[Any], Any]]:
    kind = rng.choice(("paraboloid", "half_ball", "cone"))
    size = rng.randint(1, 4) if kind == "paraboloid" else rng.randint(1, 3)
    even = (z, x**2, y**2, z**2, x**2 * z, y**2 * z, x**2 + y**2)
    f = rng.nonzero(-3, 3) * rng.choice(even) + rng.nonzero(-3, 3) * rng.choice((
        *even,
        x * y,
        x * z,
        y,
    ))
    total: Any = sp.Integer(0)
    edge = sp.Integer(0) if kind == "half_ball" else sp.sqrt(2) / 2
    w = sp.Symbol("w")
    for (i, j, k), value in _terms(f):
        half, turned = (i + j) // 2, _round(i, j)
        if turned == 0:
            continue
        if kind == "paraboloid":
            # With u = r^2: half the integral of u^half (size^(k+1) - u^(k+1)) / (k+1).
            power = Fraction(size) ** (half + k + 2)
            part = rational(
                power * (Fraction(1, half + 1) - Fraction(1, half + k + 2)) / (2 * (k + 1))
            )
        else:
            # In spherical coordinates, with w the cosine of the angle from the z-axis.
            around = sp.integrate(sp.expand((1 - w**2) ** half * w**k), (w, edge, 1))
            degree = i + j + k + 3
            part = sp.Rational(size**degree, degree) * around
        total += rational(value * turned) * part
    where = {
        "paraboloid": (
            f"the solid bounded by the paraboloid $z = x^{{2}} + y^{{2}}$ and the plane "
            f"$z = {size}$"
        ),
        "half_ball": (f"the half ball $x^{{2}} + y^{{2}} + z^{{2}} \\le {size**2}$, $z \\ge 0$"),
        "cone": (
            f"the solid above the cone $z = \\sqrt{{x^{{2}} + y^{{2}}}}$ and inside the sphere "
            f"$x^{{2}} + y^{{2}} + z^{{2}} = {size**2}$"
        ),
    }[kind]

    def check(g: Any) -> Any:
        if kind == "paraboloid":

            def strip(r: Any) -> Any:
                return gauss(
                    lambda h: turn(lambda t: r * g(r * mp.cos(t), r * mp.sin(t), h), 8),
                    r * r,
                    size,
                    6,
                )

            return gauss(strip, 0, mp.sqrt(size), 10)
        widest = mp.pi / 2 if kind == "half_ball" else mp.pi / 4

        def shell(p: Any) -> Any:
            s, c = mp.sin(p), mp.cos(p)

            def ray(t: Any) -> Any:
                u, v = s * mp.cos(t), s * mp.sin(t)
                return gauss(lambda r: r * r * g(r * u, r * v, r * c), 0, size, 6)

            return s * turn(ray, 8)

        return gauss(shell, 0, widest, 22)

    return f, where, sp.expand(total) * sp.pi, check


@harder_template(SUBJECT, "triple_integral")
def triple_integral(rng: Rng, level: int) -> Draft:
    """The integral of a polynomial over a solid that is described in words."""
    make = {1: _tetrahedron, 2: _under_a_surface, 3: _round_solid}[level]
    f, where, answer, check = make(rng)
    answer = usable(answer)
    if answer == 0 or f == 0:
        raise Retry

    def verify() -> str:
        with mp.workdps(25):
            close(check(function(f, x, y, z)), numeric(answer), 1e-18)
        return "exact formula for each term against nested numerical quadrature"

    integral = f"\\iiint_{{E}} {_shown_sum(f)} \\, dV"
    prompt = f"Evaluate the triple integral ${integral}$, where $E$ is {where}."
    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# Line integrals along closed curves
# --------------------------------------------------------------------------


def _twice_area(points: Sequence[tuple[int, int]]) -> int:
    """Return twice the area of a polygon, positive when it is traversed counterclockwise."""
    return sum(
        a[0] * b[1] - a[1] * b[0] for a, b in zip(points, [*points[1:], points[0]], strict=True)
    )


def _over_triangle(expr: Any, points: Sequence[tuple[int, int]]) -> Any:
    """Return the integral of a polynomial over a triangle, exactly."""
    (a, b), (c, d), (e, f) = points
    s, t = sp.symbols("s t")
    at = {x: a + s * (c - a) + t * (e - a), y: b + s * (d - b) + t * (f - b)}
    inner = sp.integrate(sp.expand(expr.subs(at, simultaneous=True)), (t, 0, 1 - s))
    return abs(_twice_area(points)) * sp.integrate(sp.expand(inner), (s, 0, 1))


@harder_template(SUBJECT, "closed_line_integral")
def closed_line_integral(rng: Rng, level: int) -> Draft:
    """A line integral once around a closed curve, in a given direction."""
    in_x = (x * y, y**2, y, x * y**2, y**3, x**2 * y)
    in_y = (x * y, x**2, x, x**2 * y, x**3, x * y**2)
    p = _two_terms(rng, in_x[:3] if level == 1 else in_x)
    q = _two_terms(rng, in_y[:3] if level == 1 else in_y)
    swirl = sp.expand(sp.diff(q, x) - sp.diff(p, y))
    if swirl.is_number:
        raise Retry
    # Terms that do nothing around a closed curve, but cannot be integrated by hand.
    if level > 1:
        p += rng.choice((sp.exp(x**2), sp.sin(x**2), sp.sqrt(1 + x**4), sp.log(1 + x**2)))
        q += rng.choice((sp.exp(-(y**2)), sp.cos(y**2), sp.sqrt(4 + y**4), sp.atan(y**2)))
    forward = level == 1 or rng.chance(1, 2)
    path: list[tuple[Callable[[Any], tuple[Any, Any, Any, Any]], Any, Any]] = []
    if level < 3:
        points = [(rng.randint(-2, 4), rng.randint(-2, 4)) for _ in range(3)]
        size = _twice_area(points)
        if abs(size) < 4 or abs(size) > 24:
            raise Retry
        if (size > 0) != forward:
            points.reverse()
        area = _over_triangle(swirl, points)
        listed = f"$({points[0][0]}, {points[0][1]})$ to $({points[1][0]}, {points[1][1]})$ to "
        where = (
            f"the triangle that goes from {listed}$({points[2][0]}, {points[2][1]})$ "
            f"and back to $({points[0][0]}, {points[0][1]})$"
        )

        def edge(start: tuple[int, int], end: tuple[int, int]) -> Any:
            dx, dy = end[0] - start[0], end[1] - start[1]
            return lambda t: (start[0] + t * dx, start[1] + t * dy, dx, dy)

        for start, end in zip(points, [*points[1:], points[0]], strict=True):
            path.append((edge(start, end), 0, 1))
    else:
        radius, h, k = rng.randint(1, 3), rng.randint(-2, 2), rng.randint(-2, 2)
        area = _over_disc(swirl.subs({x: x + h, y: y + k}, simultaneous=True), radius**2)
        side = f"{latex((x - h) ** 2)} + {latex((y - k) ** 2)} = {radius**2}"
        where = (
            f"the circle ${side}$, traversed once {'counterclockwise' if forward else 'clockwise'}"
        )
        sign = 1 if forward else -1

        def around(t: Any) -> tuple[Any, Any, Any, Any]:
            c, s = mp.cos(t), sign * mp.sin(t)
            return h + radius * c, k + radius * s, -radius * mp.sin(t), sign * radius * c

        path.append((around, 0, 2 * mp.pi))
    answer = usable(area if forward else -area)
    if answer == 0:
        raise Retry

    def verify() -> str:
        with mp.workdps(20):
            first, second = function(p, x, y), function(q, x, y)
            total = mp.mpf(0)
            for place, low, high in path:

                def along(t: Any, place: Any = place) -> Any:
                    a, b, da, db = place(t)
                    return first(a, b) * da + second(a, b) * db

                total += mp.quad(along, mp.linspace(low, high, 5))
            close(total, numeric(answer), 1e-10)
        return "Green's theorem in exact numbers against numerical integration along the curve"

    prompt = (
        f"Let $C$ be {where}. Evaluate the line integral "
        f"$\\oint_{{C}} {_shown_sum(p)} \\, dx + {_shown_sum(q)} \\, dy$."
    )
    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# Flux through a surface
# --------------------------------------------------------------------------

Field = tuple[Callable[..., Any], Callable[..., Any], Callable[..., Any]]


def _through_box(field: Field, a: int, b: int, c: int) -> Any:
    """Return the flux out of the box 0 <= x <= a, 0 <= y <= b, 0 <= z <= c."""
    p, q, r = field

    def face(f: Callable[[Any, Any], Any], wide: int, high: int) -> Any:
        return gauss(lambda s: gauss(lambda t: f(s, t), 0, high, 24), 0, wide, 24)

    return (
        face(lambda s, t: p(mp.mpf(a), s, t) - p(mp.mpf(0), s, t), b, c)
        + face(lambda s, t: q(s, mp.mpf(b), t) - q(s, mp.mpf(0), t), a, c)
        + face(lambda s, t: r(s, t, mp.mpf(c)) - r(s, t, mp.mpf(0)), a, b)
    )


def _through_cylinder(field: Field, radius: int, height: int) -> Any:
    """Return the flux out of the solid cylinder x^2 + y^2 <= radius^2, 0 <= z <= height."""
    p, q, r = field

    def side(h: Any) -> Any:
        def out(t: Any) -> Any:
            c, s = mp.cos(t), mp.sin(t)
            return p(radius * c, radius * s, h) * c + q(radius * c, radius * s, h) * s

        return radius * turn(out, 16)

    def ends(rho: Any) -> Any:
        def out(t: Any) -> Any:
            a, b = rho * mp.cos(t), rho * mp.sin(t)
            return r(a, b, mp.mpf(height)) - r(a, b, mp.mpf(0))

        return rho * turn(out, 16)

    return gauss(side, 0, height, 10) + gauss(ends, 0, radius, 10)


@harder_template(SUBJECT, "surface_flux")
def surface_flux(rng: Rng, level: int) -> Draft:
    """The flux of a vector field through a closed surface, or through an open one."""
    pool = (x, y, z, x * y, x * z, y * z, x**2, y**2, z**2)
    p, q, r = (_monomial(rng, pool) for _ in range(3))
    if level < 3:
        p += _monomial(rng, (x, x**2, x * y, x * z))
        r += _monomial(rng, (z, z**2, x * z, y * z))
    else:
        r += rng.nonzero(-3, 3)
    spread = sp.expand(sp.diff(p, x) + sp.diff(q, y) + sp.diff(r, z))
    if spread.is_number:
        raise Retry
    if level == 1:
        # These terms do not change the divergence.
        p += rng.choice((sp.sin(y * z), sp.exp(z), sp.cos(y)))
        q += rng.choice((sp.exp(x), sp.cos(x * z), sp.sin(z)))
        a, b, c = (rng.randint(1, 3) for _ in range(3))
        volume = sp.integrate(sp.integrate(sp.integrate(spread, (x, 0, a)), (y, 0, b)), (z, 0, c))
        where = (
            f"the closed surface of the box $0 \\le x \\le {a}$, $0 \\le y \\le {b}$, "
            f"$0 \\le z \\le {c}$, with the normal vector pointing outward"
        )
        answer = volume
    elif level == 2:
        radius, height = rng.randint(1, 3), rng.randint(1, 4)
        answer = _over_disc(sp.integrate(spread, (z, 0, height)), radius**2)
        where = (
            f"the closed surface of the solid cylinder $x^{{2}} + y^{{2}} \\le {radius**2}$, "
            f"$0 \\le z \\le {height}$, with the normal vector pointing outward"
        )
    else:
        base, depth = rng.randint(0, 2), rng.randint(1, 4)
        top = base + depth
        lifted = 2 * x * p + 2 * y * q + r
        answer = _over_disc(lifted.subs(z, top - x**2 - y**2), depth)
        plane = "the $xy$-plane" if base == 0 else f"the plane $z = {base}$"
        where = (
            f"the part of the paraboloid $z = {top} - x^{{2}} - y^{{2}}$ that lies above {plane}, "
            "with the normal vector pointing upward (the surface is open: it has no base)"
        )
    answer = usable(answer)
    if answer == 0:
        raise Retry

    def verify() -> str:
        with mp.workdps(20):
            field = tuple(function(part, x, y, z) for part in (p, q, r))
            if level == 1:
                close(_through_box(field, a, b, c), numeric(answer), 1e-14)
                return "divergence theorem against the flux through the six faces"
            if level == 2:
                close(_through_cylinder(field, radius, height), numeric(answer), 1e-14)
                return "divergence theorem against the flux through the side and the two ends"
            inside, lowest = function(spread, x, y, z), mp.mpf(base)

            def ring(rho: Any) -> Any:
                def spoke(t: Any) -> Any:
                    u, v = rho * mp.cos(t), rho * mp.sin(t)
                    column = gauss(lambda h: inside(u, v, h), lowest, top - rho * rho, 6)
                    return column + field[2](u, v, lowest)

                return rho * turn(spoke, 12)

            close(gauss(ring, 0, mp.sqrt(depth), 12), numeric(answer), 1e-14)
        return "surface integral against the divergence theorem with the base put back"

    vector = ", ".join(latex(part) for part in (p, q, r))
    prompt = (
        f"Find the flux of the vector field $F(x, y, z) = \\langle {vector} \\rangle$ through "
        f"{where}."
    )
    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# The greatest and the least value on a region with corners
# --------------------------------------------------------------------------

Corner = tuple[int, int]


def _polynomial_roots(equation: Any, symbol: Any) -> list[tuple[Any, Any]]:
    """Return the real roots of a polynomial of degree 3 or less, each with its exact form.

    The exact form is None for the roots of a cubic without a rational root.
    """
    left = sp.Poly(equation, symbol)
    if left.degree() < 1:
        return []
    found = []
    if left.degree() == 3:
        whole = list(left.ground_roots())
        if not whole:
            roots = mp.polyroots([numeric(c) for c in left.all_coeffs()], maxsteps=200)
            return [(mp.re(root), None) for root in roots if abs(mp.im(root)) < mp.mpf(10) ** -12]
        found.append(whole[0])
        left = sp.quo(left, sp.Poly(symbol - whole[0], symbol))
    if left.degree() == 1:
        found.append(-left.all_coeffs()[1] / left.all_coeffs()[0])
    else:
        a, b, c = left.all_coeffs()
        if b * b - 4 * a * c >= 0:
            root = sp.sqrt(b * b - 4 * a * c)
            found += [(-b - root) / (2 * a), (-b + root) / (2 * a)]
    return [(numeric(value), value) for value in found]


def _edges(corners: Sequence[Corner]) -> list[tuple[Corner, Corner]]:
    return list(pairwise([*corners, corners[0]]))


def _candidates(f: Any, corners: Sequence[Corner]) -> list[tuple[Any, Any, str]]:
    """Return the values that can be the greatest or the least, with their exact forms."""
    t = sp.Symbol("t", real=True)
    found = []
    for (a, b), (c, d) in _edges(corners):
        value = sp.sympify(f).subs({x: a, y: b})
        found.append((numeric(value), value, "corner"))
        along = sp.expand(f.subs({x: a + t * (c - a), y: b + t * (d - b)}, simultaneous=True))
        for place, exact in _polynomial_roots(sp.diff(along, t), t):
            if 0 < place < 1:
                found.append((function(along, t)(place), along.subs(t, exact), "edge"))
    # The slope in y is linear in y: it gives y, and the other slope is left with x alone.
    bend, rest = sp.diff(f, y, 2), sp.diff(f, y).subs(y, 0)
    height = -rest / bend
    for place, exact in _polynomial_roots(sp.expand(sp.diff(f, x).subs(y, height)), x):
        up = function(height, x)(place)
        sides = [(c - a) * (up - b) - (d - b) * (place - a) for (a, b), (c, d) in _edges(corners)]
        if min(sides) * max(sides) > 0:
            value = None if exact is None else f.subs(y, height).subs(x, exact)
            found.append((function(f, x, y)(place, up), value, "inside"))
    return found


def _search(f: Any, corners: Sequence[Corner], sign: int) -> float:
    """Return the greatest or the least value on a region, by finer and finer grids."""
    g = sp.lambdify((x, y), f, modules="math")
    (a, b), (c, d), (p, q) = corners[:3]
    triangle = len(corners) == 3

    def value(s: float, u: float) -> float:
        # The unit square covers the rectangle, or the triangle with one side drawn together.
        v = s * u if triangle else u
        return sign * g(a + s * (c - a) + v * (p - c), b + s * (d - b) + v * (q - d))

    best, s, u, reach, count = -1e300, 0.5, 0.5, 0.5, 50
    for _ in range(46):
        steps = [reach * index / count for index in range(-count, count + 1)]
        across = [min(max(s + step, 0.0), 1.0) for step in steps]
        along = [min(max(u + step, 0.0), 1.0) for step in steps]
        best, s, u = max((value(i, j), i, j) for i in across for j in along)
        reach, count = reach * (3 / count if count == 50 else 0.6), 6
    return sign * best


def _region_with_corners(rng: Rng, count: int) -> tuple[list[Corner], str]:
    """Return the corners of a rectangle or of a triangle, and the words for it."""
    if count == 4:
        (left, right), (low, high) = (sorted(rng.sample(range(-3, 5), 2)) for _ in range(2))
        corners = [(left, low), (right, low), (right, high), (left, high)]
        words = f"rectangle ${left} \\le x \\le {right}$, ${low} \\le y \\le {high}$"
    else:
        corners = [(rng.randint(-3, 4), rng.randint(-3, 4)) for _ in range(3)]
        first, second, third = (f"$({p}, {q})$" for p, q in corners)
        words = f"triangle with the vertices {first}, {second} and {third}, edges included"
    if abs(_twice_area(corners[:3])) < 8:
        raise Retry
    return corners, words


@harder_template(SUBJECT, "extremum_on_region")
def extremum_on_region(rng: Rng, level: int) -> Draft:
    """The greatest or the least value of f(x, y) on a rectangle or a triangle."""
    a, b, c = rng.nonzero(-3, 3), rng.nonzero(-3, 3), rng.nonzero(-3, 3)
    f = a * x**2 + b * x * y + c * y**2 + rng.randint(-6, 6) * x + rng.randint(-6, 6) * y
    if level == 3:
        f += rng.choice((-1, 1)) * x**2 * y
    corners, region = _region_with_corners(rng, 4 if level == 1 else 3)
    word, sign = rng.choice((("greatest", 1), ("least", -1)))
    found = sorted(_candidates(f, corners), key=lambda item: -sign * item[0])
    (best, exact, place), (second, _, _) = found[:2]
    # Most of the time the value is not simply at a corner.
    if exact is None or abs(best - second) < 0.1 or (place == "corner" and rng.chance(4, 5)):
        raise Retry
    answer = sp.expand(sp.radsimp(sp.expand(exact)))
    if any(abs(number.p) > 3000 or number.q > 600 for number in answer.atoms(sp.Rational)):
        raise Retry

    def verify() -> str:
        close(mp.mpf(_search(f, corners, sign)), numeric(answer), 1e-7)
        return "exact values at corners, on edges and inside against a search on finer grids"

    prompt = f"Find the {word} value of the function $f(x, y) = {latex(f)}$ on the {region}."
    return Draft(prompt, "number", answer, verify)
