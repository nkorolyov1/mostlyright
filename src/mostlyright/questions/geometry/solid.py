"""Solid geometry: polyhedra, round solids, paths on surfaces, vectors and plane sections."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from fractions import Fraction
from itertools import pairwise
from typing import Any

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import Draft, Retry, VerificationError, geometry_template
from ..units.tools import agree, mpf, root
from .tools import (
    CIRCULAR,
    Pair,
    Solid,
    along,
    area_vector,
    around,
    between,
    clipped,
    cross,
    distance,
    dot,
    drawn,
    equidistant,
    exact,
    extreme,
    heron,
    integral,
    joined,
    linear,
    minus,
    nearly,
    norm,
    number,
    placed,
    point,
    pole,
    pyramid,
    shoelace,
    shown,
    sides,
    slanted_sides,
    surface,
    to_plane,
    volume,
)

SUBJECT = "solid_geometry"
_ROOT2, _ROOT3 = sp.sqrt(2), sp.sqrt(3)

# --------------------------------------------------------------------------
# Prisms, pyramids and regular solids
# --------------------------------------------------------------------------

#: The base of a regular prism or pyramid: its name, and for a side of length 1 the exact
#: area, the radius of the circle around it and the radius of the circle inside it.
_BASES = {
    3: ("triangular", _ROOT3 / 4, 1 / _ROOT3, _ROOT3 / 6),
    4: ("square", sp.Integer(1), _ROOT2 / 2, sp.Rational(1, 2)),
    6: ("hexagonal", 3 * _ROOT3 / 2, sp.Integer(1), _ROOT3 / 2),
}


def _box_corners(a: Any, b: Any, c: Any) -> tuple[list[Any], list[Any]]:
    """Return the base and the top of a box with one vertex at the origin."""
    base = [(0, 0, 0), (a, 0, 0), (a, b, 0), (0, b, 0)]
    return base, [(x, y, c) for x, y, _ in base]


def _box(rng: Rng) -> Draft:
    a, b, c = sorted(rng.randint(2, 15) for _ in range(3))
    if a == c:
        raise Retry
    asked = rng.choice(("diagonal", "edge"))
    whole = sp.sqrt(a**2 + b**2 + c**2)
    if asked == "edge" and not whole.is_Integer:
        raise Retry
    if asked == "diagonal":
        prompt = (
            f"A rectangular box has edges of lengths {a}, {b} and {c}. What is the length of "
            "its space diagonal, from a vertex to the opposite vertex?"
        )
        answer = whole
    else:
        prompt = (
            f"A rectangular box has a base with sides {a} and {b}, and its space diagonal, "
            f"from a vertex to the opposite vertex, has length {whole}. What is the volume of the "
            "box?"
        )
        answer = sp.Integer(a * b * c)

    def verify() -> str:
        base, top = _box_corners(a, b, c)
        agree(whole, distance(base[0], top[2]))
        agree(a * b * c, volume(between(base, top)))
        return "the theorem of Pythagoras against the box in coordinates"

    return number(prompt, answer, verify)


def _prism(rng: Rng) -> Draft:
    count = rng.choice((3, 6))
    side, height = rng.randint(2, 14), rng.randint(2, 16)
    unit = _BASES[count][1]
    asked = rng.choice(("volume", "surface"))
    answer = {
        "volume": unit * side**2 * height,
        "surface": 2 * unit * side**2 + count * side * height,
    }[asked]

    def verify() -> str:
        radius = side / (2 * mp.sin(mp.pi / count))
        faces = between(around(count, radius), around(count, radius, height))
        agree(answer, volume(faces) if asked == "volume" else surface(faces))
        return "the formula with the area of the base against the prism in coordinates"

    base = "an equilateral triangle" if count == 3 else "a regular hexagon"
    prompt = (
        f"The base of a right prism is {base} with side {side}, and the height of the prism is "
        f"{height}. What is the "
        + ("volume of the prism?" if asked == "volume" else "total surface area of the prism?")
    )
    return number(prompt, answer, verify)


def _regular_pyramid(rng: Rng) -> tuple[int, int, int, str]:
    count = rng.choice((3, 4, 4, 6))
    side, height = rng.randint(2, 16), rng.randint(2, 20)
    return count, side, height, _BASES[count][0]


def _pyramid_corners(count: int, side: Any, height: Any) -> tuple[list[Any], Any]:
    """Return the base and the apex of a regular pyramid."""
    radius = mpf(side) / (2 * mp.sin(mp.pi / count))
    return around(count, radius), (mp.mpf(0), mp.mpf(0), mpf(height))


def _pyramid(rng: Rng) -> Draft:
    count, side, height, name = _regular_pyramid(rng)
    _, unit, outer, inner = _BASES[count]
    asked = rng.choice(("volume", "slant", "edge"))
    question, answer = {
        "volume": ("What is the volume of the pyramid?", unit * side**2 * height / 3),
        "slant": (
            "What is its slant height, that is, the altitude of a lateral face drawn from the "
            "apex?",
            sp.sqrt(height**2 + (inner * side) ** 2),
        ),
        "edge": (
            "What is the length of a lateral edge, from the apex to a vertex of the base?",
            sp.sqrt(height**2 + (outer * side) ** 2),
        ),
    }[asked]

    def verify() -> str:
        base, apex = _pyramid_corners(count, side, height)
        middle = along(base[0], base[1], mp.mpf(1) / 2)
        found = {
            "volume": lambda: volume(pyramid(base, apex)),
            "slant": lambda: distance(apex, middle),
            "edge": lambda: distance(apex, base[0]),
        }[asked]()
        agree(answer, found)
        return "the formula with the base against the pyramid in coordinates"

    prompt = (
        f"A regular {name} pyramid has a base with side {side}, and its height is {height}. "
        f"{question}"
    )
    return number(prompt, answer, verify)


def _pyramid_by_edge(rng: Rng) -> Draft:
    count, side, edge, name = _regular_pyramid(rng)
    _, unit, outer, _ = _BASES[count]
    square = edge**2 - (outer * side) ** 2
    if not square > 1:
        raise Retry
    height = sp.sqrt(square)
    asked = rng.choice(("volume", "surface"))
    slant = sp.sqrt(edge**2 - sp.Rational(side**2, 4))
    answer = {
        "volume": unit * side**2 * height / 3,
        "surface": unit * side**2 + count * side * slant / 2,
    }[asked]

    def verify() -> str:
        base, apex = _pyramid_corners(count, side, height)
        agree(edge, distance(apex, base[0]))
        faces = pyramid(base, apex)
        agree(answer, volume(faces) if asked == "volume" else surface(faces))
        return "the theorem of Pythagoras in the pyramid against its faces in coordinates"

    prompt = (
        f"A regular {name} pyramid has a base with side {side}, and each of its lateral edges has "
        f"length {edge}. What is the "
        + ("volume" if asked == "volume" else "total surface area, with the base,")
        + " of the pyramid?"
    )
    return number(prompt, answer, verify)


def _frustum(rng: Rng) -> Draft:
    top, step, height = rng.randint(1, 12), rng.randint(1, 8), rng.randint(2, 15)
    base = top + 2 * step
    asked = rng.choice(("volume", "lateral", "edge"))
    question, answer = {
        "volume": (
            "What is its volume?",
            sp.Rational(height * (base**2 + base * top + top**2), 3),
        ),
        "lateral": (
            "What is the total area of its four lateral faces?",
            2 * (base + top) * sp.sqrt(height**2 + step**2),
        ),
        "edge": (
            "What is the length of a lateral edge?",
            sp.sqrt(height**2 + 2 * step**2),
        ),
    }[asked]

    def verify() -> str:
        size = mp.sqrt(2) / 2
        low, high = around(4, base * size), around(4, top * size, height)
        faces = between(low, high)
        found = {
            "volume": lambda: volume(faces),
            "lateral": lambda: surface(faces[2:]),
            "edge": lambda: distance(low[0], high[0]),
        }[asked]()
        agree(answer, found)
        return "the formula of a frustum against its faces in coordinates"

    prompt = (
        "A frustum is cut from a regular square pyramid by a plane parallel to the base. Its two "
        f"square bases have sides {base} and {top}, and its height is {height}. {question}"
    )
    return number(prompt, answer, verify)


def _regular_solid(rng: Rng) -> Draft:
    edge = rng.randint(1, 20)
    solid = rng.choice(("tetrahedron", "octahedron"))
    asked = rng.choice(
        ("volume", "height", "opposite") if solid == "tetrahedron" else ("volume", "faces")
    )
    question, share = {
        ("tetrahedron", "volume"): ("What is its volume?", edge**2 * _ROOT2 / 12),
        ("tetrahedron", "height"): (
            "What is its height, that is, the distance from a vertex to the opposite face?",
            sp.sqrt(6) / 3,
        ),
        ("tetrahedron", "opposite"): (
            "What is the distance between the lines through two opposite edges?",
            _ROOT2 / 2,
        ),
        ("octahedron", "volume"): ("What is its volume?", edge**2 * _ROOT2 / 3),
        ("octahedron", "faces"): (
            "What is the distance between the planes of two opposite faces?",
            sp.sqrt(6) / 3,
        ),
    }[solid, asked]
    answer = share * edge

    def verify() -> str:
        size = edge / mp.sqrt(2)
        if solid == "tetrahedron":
            # Four vertices of a cube, no two of them on one edge.
            a, b, c, d = [
                tuple(size * value for value in corner)
                for corner in ((0, 0, 0), (1, 1, 0), (1, 0, 1), (0, 1, 1))
            ]
            agree(edge, distance(a, b))
            found = {
                "volume": lambda: volume(pyramid([a, b, c], d)),
                "height": lambda: to_plane(d, [a, b, c]),
                "opposite": lambda: _between_lines(a, minus(b, a), c, minus(d, c)),
            }[asked]()
        else:
            ring = around(4, size)
            up, down = (0, 0, size), (0, 0, -size)
            halves = [volume(pyramid(ring, end)) for end in (up, down)]
            agree(edge, distance(ring[0], up))
            face = [ring[2], ring[3], down]
            found = sum(halves) if asked == "volume" else to_plane(ring[0], face)
        agree(answer, found)
        return "the formula of the regular solid against its vertices in coordinates"

    prompt = f"A regular {solid} has edges of length {edge}. {question}"
    return number(prompt, answer, verify)


def _between_lines(p: Any, u: Any, q: Any, v: Any) -> Any:
    """Return the least distance of two lines, from the equations for its two ends."""
    p, u, q, v = ([mpf(value) for value in found] for found in (p, u, q, v))
    ahead = minus(q, p)
    rows = mp.matrix([[dot(u, u), -dot(u, v)], [dot(u, v), -dot(v, v)]])
    s, t = mp.lu_solve(rows, mp.matrix([dot(ahead, u), dot(ahead, v)]))
    return distance(
        [one + s * way for one, way in zip(p, u, strict=True)],
        [one + t * way for one, way in zip(q, v, strict=True)],
    )


def _equal_faces(rng: Rng) -> Draft:
    a, b, c = sides(rng, 4, 20)
    squares = [b**2 + c**2 - a**2, c**2 + a**2 - b**2, a**2 + b**2 - c**2]
    if min(squares) < 2:
        raise Retry  # the faces of such a tetrahedron are acute triangles
    answer = sp.sqrt(sp.Rational(math.prod(squares), 72))

    def verify() -> str:
        # Four vertices of a box, no two of them on one edge.
        x, y, z = (mp.sqrt(mp.mpf(value) / 2) for value in squares)
        corners = [(0, 0, 0), (0, y, z), (x, 0, z), (x, y, 0)]
        for (one, two), wanted in zip(
            ((0, 1), (2, 3), (0, 2), (1, 3), (0, 3), (1, 2)), (a, a, b, b, c, c), strict=True
        ):
            agree(distance(corners[one], corners[two]), wanted)
        agree(answer, volume(pyramid(corners[:3], corners[3])))
        return "the closed formula against the tetrahedron inside a box in coordinates"

    prompt = (
        f"In the tetrahedron $ABCD$ opposite edges have equal lengths: $AB = CD = {a}$, "
        f"$AC = BD = {b}$ and $AD = BC = {c}$. What is the volume of the tetrahedron?"
    )
    return number(prompt, answer, verify)


def _over_a_triangle(rng: Rng) -> Draft:
    a, b, c = slanted_sides(rng, 4, 20)
    area = heron(a, b, c)
    by_edges = rng.chance(1, 2)
    start = f"The base $ABC$ of a pyramid has sides $AB = {c}$, $BC = {a}$ and $CA = {b}$."
    if by_edges:
        edge = rng.randint(5, 30)
        square = edge**2 - sp.Rational((a * b * c) ** 2, 16 * area**2)
        if not square > 1:
            raise Retry
        height = sp.sqrt(square)
        prompt = f"{start} Each of the three lateral edges has length {edge}."
    else:
        lean = rng.choice((30, 45, 60))
        height = sp.tan(sp.pi * lean / 180) * 2 * area / (a + b + c)
        prompt = (
            f"{start} The foot of the altitude from the apex lies inside the base, and each "
            f"lateral face makes an angle of {lean}° with the base."
        )
    answer = area * height / 3

    def verify() -> str:
        corners = placed(a, b, c)
        base = [(*corner, mp.mpf(0)) for corner in corners]
        if by_edges:
            foot = equidistant(corners)
            apex = (*foot, mp.sqrt(mpf(edge) ** 2 - distance(foot, corners[0]) ** 2))
        else:
            weights = [mpf(value) / (a + b + c) for value in (a, b, c)]
            foot = [
                mp.fsum(w * corner[k] for w, corner in zip(weights, corners, strict=True))
                for k in range(2)
            ]
            apex = (*foot, mpf(height))
            for k in range(3):
                # The cosine of the angle of two planes, from the vectors across them.
                across = area_vector([base[k - 1], base[k], apex])
                agree(mp.cos(mp.pi * lean / 180), abs(across[2]) / norm(across))
        agree(answer, volume(pyramid(base, apex)))
        return "the foot of the altitude as a centre of the base against the pyramid in coordinates"

    return number(f"{prompt} What is the volume of the pyramid?", answer, verify)


def _right_corner(rng: Rng) -> Draft:
    a, b, c = (rng.randint(1, 15) for _ in range(3))
    if a == b == c:
        raise Retry
    root_ = sp.sqrt((a * b) ** 2 + (b * c) ** 2 + (c * a) ** 2)
    surface_ = rng.chance(1, 3)
    answer = sp.Rational(a * b + b * c + c * a, 2) + root_ / 2 if surface_ else a * b * c / root_
    question = (
        "What is the total surface area of the tetrahedron?"
        if surface_
        else "What is the distance from $O$ to the plane $ABC$?"
    )

    def verify() -> str:
        ends = [(a, 0, 0), (0, b, 0), (0, 0, c)]
        if surface_:
            agree(answer, surface(pyramid(ends, (0, 0, 0))))
        else:
            agree(answer, to_plane((0, 0, 0), ends))
        return "the volume and the areas of the faces against the tetrahedron in coordinates"

    prompt = (
        "In the tetrahedron $OABC$ the edges $OA$, $OB$ and $OC$ are perpendicular to one another, "
        f"with $OA = {a}$, $OB = {b}$ and $OC = {c}$. {question}"
    )
    return number(prompt, answer, verify)


@geometry_template(SUBJECT, "prisms_and_pyramids")
def prisms_and_pyramids(rng: Rng, level: int) -> Draft:
    """Volumes, surfaces and lengths of prisms, pyramids, frustums and regular solids."""
    return drawn(
        rng,
        {
            1: (_box, _prism, _pyramid),
            2: (_pyramid_by_edge, _frustum, _regular_solid),
            3: (_equal_faces, _over_a_triangle, _over_a_triangle, _right_corner),
        }[level],
    )


# --------------------------------------------------------------------------
# Spheres, cylinders and cones
# --------------------------------------------------------------------------


def _turned_volume(radius: Callable[[Any], Any], *places: Any) -> Any:
    """Return the volume of a solid of revolution from the radius at each height."""
    return integral(lambda t: mp.pi * radius(t) ** 2, *places)


def _round_solid(rng: Rng) -> Draft:
    solid = rng.choice(("cone", "cone", "cylinder", "sphere"))
    radius, height = rng.randint(2, 15), rng.randint(2, 20)
    slant = sp.sqrt(radius**2 + height**2)
    asked = rng.choice(("volume", "surface"))
    if solid == "sphere":
        start = f"The surface of a sphere has area {shown(4 * sp.pi * radius**2)}."
        question, answer = "What is the volume of the ball?", sp.Rational(4, 3) * sp.pi * radius**3
        asked = "volume"
    elif solid == "cylinder":
        start = f"A right circular cylinder has radius {radius} and height {height}."
        question, answer = {
            "volume": ("What is its volume?", sp.pi * radius**2 * height),
            "surface": (
                "What is its total surface area, with both bases?",
                2 * sp.pi * radius * (radius + height),
            ),
        }[asked]
    else:
        start = f"A right circular cone has a base of radius {radius} and height {height}."
        question, answer = {
            "volume": ("What is its volume?", sp.pi * radius**2 * sp.Rational(height, 3)),
            "surface": (
                "What is the area of its lateral surface, without the base?",
                sp.pi * radius * slant,
            ),
        }[asked]

    def verify() -> str:
        if solid == "sphere":
            nearly(answer, _turned_volume(lambda t: pole(radius**2 - t**2), -radius, radius))
        elif asked == "volume":
            nearly(
                answer,
                _turned_volume(
                    lambda t: radius * (1 - t / height) if solid == "cone" else mpf(radius),
                    0,
                    height,
                ),
            )
        elif solid == "cylinder":
            rings = integral(lambda r: 2 * mp.pi * r, 0, radius)
            nearly(answer, 2 * rings + integral(lambda _: 2 * mp.pi * mpf(radius), 0, height))
        else:
            # Rings of the cone, along its slant.
            nearly(answer, integral(lambda t: 2 * mp.pi * radius * t / mpf(slant), 0, slant))
        return "the formula of the solid against an integral over its circles"

    return number(f"{start} {question}", answer, verify)


def _cap(rng: Rng) -> Draft:
    radius = rng.randint(2, 18)
    height = rng.randint(1, 2 * radius - 1)
    if height == radius:
        raise Retry
    asked = rng.choice(("volume", "volume", "curved"))
    question, answer = {
        "volume": (
            "What is the volume of this cap?",
            sp.pi * height**2 * sp.Rational(3 * radius - height, 3),
        ),
        "curved": (
            "What is the total surface area of this cap, that is, its curved part and its flat "
            "base together?",
            2 * sp.pi * radius * height + sp.pi * height * (2 * radius - height),
        ),
    }[asked]

    def verify() -> str:
        low = radius - height
        if asked == "volume":
            nearly(answer, _turned_volume(lambda t: pole(radius**2 - t**2), low, radius))
        else:
            # Rings of the sphere by their angle from the pole, and the rings of the base.
            angle = mp.acos(mpf(low) / radius)
            curved = integral(lambda t: 2 * mp.pi * radius**2 * mp.sin(t), 0, angle)
            flat_ = integral(lambda r: 2 * mp.pi * r, 0, radius * mp.sin(angle))
            nearly(answer, curved + flat_)
        return "the formula of the cap against an integral over its circles"

    prompt = (
        f"A plane cuts a ball of radius {radius} into two caps. One of the caps has height "
        f"{height}, measured at right angles to the plane. {question}"
    )
    return number(prompt, answer, verify)


def _cone_frustum(rng: Rng) -> Draft:
    top, step, height = rng.randint(1, 12), rng.randint(1, 10), rng.randint(2, 18)
    base = top + step
    lateral = rng.chance(1, 2)
    answer = (
        sp.pi * (base + top) * sp.sqrt(height**2 + step**2)
        if lateral
        else sp.pi * sp.Rational(height * (base**2 + base * top + top**2), 3)
    )

    def verify() -> str:
        def radius(t: Any) -> Any:
            return base - mpf(step) * t / height

        if lateral:
            stretch = mp.sqrt(1 + (mpf(step) / height) ** 2)
            nearly(answer, integral(lambda t: 2 * mp.pi * radius(t) * stretch, 0, height))
        else:
            nearly(answer, _turned_volume(radius, 0, height))
        return "the formula of a frustum against an integral over its circles"

    prompt = (
        "A frustum of a right circular cone has bases with radii "
        f"{base} and {top}, and its height is {height}. What is "
        + ("the area of its lateral surface, without the bases?" if lateral else "its volume?")
    )
    return number(prompt, answer, verify)


def _rolled_cone(rng: Rng) -> Draft:
    angle = rng.choice((60, 90, 120, 144, 150, 180, 216, 240, 270, 288, 300))
    slant = rng.randint(2, 24)
    base = sp.Rational(slant * angle, 360)
    if base.q > 2:
        raise Retry
    height = sp.sqrt(slant**2 - base**2)
    volume_ = rng.chance(2, 3)
    answer = sp.pi * base**2 * height / 3 if volume_ else height

    def verify() -> str:
        # The rim of the cone is as long as the arc of the sector.
        rim = integral(lambda _: mpf(slant), 0, mp.pi * angle / 180)
        radius = rim / (2 * mp.pi)
        up = root(lambda t: radius**2 + t**2 - mpf(slant) ** 2, 0, slant)
        found = _turned_volume(lambda t: radius * (1 - t / up), 0, up) if volume_ else up
        nearly(answer, found)
        return "the formula of the cone against the length of the arc and an integral"

    prompt = (
        f"A sector of a circle with radius {slant} and central angle {angle}° is rolled up, so "
        "that its two straight edges meet, into the lateral surface of a right circular cone. "
        f"What is the {'volume' if volume_ else 'height'} of the cone?"
    )
    return number(prompt, answer, verify)


def _drilled(rng: Rng) -> Draft:
    if rng.chance(1, 2):
        length = 2 * rng.randint(1, 15)
        answer = sp.pi * sp.Rational(length**3, 6)
        given = None
        prompt = (
            "A cylindrical hole is drilled through a ball. The axis of the hole goes through the "
            "centre of the ball, and the wall of the hole, from one rim to the other, has "
            f"length {length}. What is the volume of the part of the ball that is left?"
        )
    else:
        radius, hole = rng.randint(3, 20), rng.randint(1, 18)
        if hole >= radius:
            raise Retry
        given = radius, hole
        answer = sp.Rational(4, 3) * sp.pi * sp.sqrt(radius**2 - hole**2) ** 3
        prompt = (
            f"A cylindrical hole of radius {hole} is drilled through a ball of radius {radius}. "
            "The axis of the hole goes through the centre of the ball. What is the volume of the "
            "part of the ball that is left?"
        )

    def verify() -> str:
        # Rings around the axis: each is 2 pi r wide and as high as the ball at r.
        for large, small in (given,) if given else ((None, 1), (None, 5)):
            whole = mpf(large) if large else mp.sqrt(mpf(length) ** 2 / 4 + small**2)
            nearly(
                answer,
                integral(lambda r, w=whole: 4 * mp.pi * r * pole(w**2 - r**2), small, whole),
            )
        return "the formula of the ring against an integral over cylinders around the axis"

    return number(prompt, answer, verify)


def _between_planes(rng: Rng) -> Draft:
    radius = rng.randint(3, 18)
    one, two = rng.randint(1, radius - 1), rng.randint(1, radius - 1)
    if one == two:
        raise Retry
    same_side = rng.chance(1, 2)
    low, high = (min(one, two), max(one, two)) if same_side else (-one, two)

    def below(t: int) -> Any:
        return sp.pi * (radius**2 * t - sp.Rational(t**3, 3))

    answer = below(high) - below(low)
    where = "on the same side" if same_side else "on different sides"
    prompt = (
        f"Two parallel planes cut a ball of radius {radius}. They lie {where} of its centre, at "
        f"distances {one} and {two} from it. What is the volume of the part of the ball "
        "between the two planes?"
    )

    def verify() -> str:
        # The ball without the two caps, or one cap without the other.
        def cap(away: int) -> Any:
            height = mpf(radius - away)
            return mp.pi * height**2 * (3 * radius - height) / 3

        if same_side:
            found = cap(low) - cap(high)
        else:
            found = 4 * mp.pi * mpf(radius) ** 3 / 3 - cap(one) - cap(two)
        nearly(answer, found)
        return "an exact integral over the sections against the ball without its caps"

    return number(prompt, answer, verify)


def _two_balls(rng: Rng) -> Draft:
    away, one, two = rng.randint(2, 24), rng.randint(2, 18), rng.randint(2, 18)
    if not abs(one - two) < away < one + two:
        raise Retry
    answer = sp.pi * sp.Rational(
        (one + two - away) ** 2 * (away**2 + 2 * away * (one + two) - 3 * (one - two) ** 2),
        12 * away,
    )

    def verify() -> str:
        meeting = (mpf(away) ** 2 + one**2 - two**2) / (2 * away)
        first = _turned_volume(lambda t: pole(two**2 - (t - away) ** 2), away - two, meeting)
        second = _turned_volume(lambda t: pole(one**2 - t**2), meeting, one)
        nearly(answer, first + second)
        return "the formula of two caps against an integral over the circles of the common part"

    prompt = (
        f"Two balls have radii {one} and {two}, and their centres are {away} apart. What is "
        "the volume of the region that lies inside both balls?"
    )
    return number(prompt, answer, verify)


def _turned_triangle(rng: Rng) -> Draft:
    a, b, c = slanted_sides(rng, 4, 24)
    area = heron(a, b, c)
    whole = rng.chance(1, 2)
    height = 2 * area / a
    answer = sp.pi * height * (b + c) if whole else sp.pi * height**2 * sp.Rational(a, 3)

    def verify() -> str:
        # Guldin's theorems: the way of the centre of mass of the area, or of the two sides.
        top, left, right = placed(a, b, c)
        if whole:
            way = 2 * mp.pi * (top[1] + left[1]) / 2 * distance(top, left)
            way += 2 * mp.pi * (top[1] + right[1]) / 2 * distance(top, right)
        else:
            way = 2 * mp.pi * (top[1] + left[1] + right[1]) / 3 * shoelace([top, left, right])
        nearly(answer, way)
        return "two cones on one axis against the theorems of Guldin"

    prompt = (
        f"Triangle $ABC$ has sides $AB = {c}$, $BC = {a}$ and $CA = {b}$. It is rotated about the "
        "line $BC$ through a full turn. What is the "
        + ("surface area" if whole else "volume")
        + " of the solid that it sweeps out?"
    )
    return number(prompt, answer, verify)


@geometry_template(SUBJECT, "spheres_cylinders_cones")
def spheres_cylinders_cones(rng: Rng, level: int) -> Draft:
    """Volumes and surfaces of balls, cylinders and cones, and of their parts."""
    return drawn(
        rng,
        {
            1: (_round_solid,),
            2: (_cap, _cone_frustum, _rolled_cone),
            3: (_drilled, _between_planes, _two_balls, _turned_triangle),
        }[level],
    )


# --------------------------------------------------------------------------
# Solids inside other solids
# --------------------------------------------------------------------------


def _ball_and_box(rng: Rng) -> Draft:
    kind = rng.choice(("box", "box", "cube", "cylinder"))
    if kind == "box":
        a, b, c = (rng.randint(1, 16) for _ in range(3))
        if a == b == c:
            raise Retry
        answer = sp.sqrt(a**2 + b**2 + c**2) / 2
        prompt = (
            f"All vertices of a rectangular box with edges {a}, {b} and {c} lie on a sphere. "
            "What is the radius of the sphere?"
        )
        corners = [(0, 0, 0), (a, 0, 0), (0, b, 0), (0, 0, c)]
    elif kind == "cube":
        a = rng.randint(1, 30)
        answer = 2 * a / _ROOT3
        prompt = f"A cube is inscribed in a sphere of radius {a}. What is the length of an edge?"
        corners = [(0, 0, 0), (answer, 0, 0), (0, answer, 0), (0, 0, answer)]
    else:
        a, b = rng.randint(1, 15), rng.randint(1, 25)
        answer = sp.sqrt(4 * a**2 + b**2) / 2
        prompt = (
            f"A right circular cylinder has radius {a} and height {b}. The circles of both its "
            "bases lie on a sphere. What is the radius of the sphere?"
        )
        corners = [(a, 0, 0), (-a, 0, 0), (0, a, 0), (a, 0, b)]

    def verify() -> str:
        centre = equidistant(corners)
        agree(a if kind == "cube" else answer, distance(centre, corners[0]))
        return "half of a diagonal against the point equally far from four points of the solid"

    return number(prompt, answer, verify)


def _ball_in_cone(rng: Rng) -> Draft:
    radius, height = rng.randint(1, 15), rng.randint(2, 24)
    around_ = rng.chance(1, 2)
    slant = sp.sqrt(radius**2 + height**2)
    if around_:
        answer = sp.Rational(radius**2 + height**2, 2 * height)
        asked = (
            "The apex and the circle of the base lie on a sphere. What is the radius of the sphere?"
        )
    else:
        answer = radius * height / (radius + slant)
        asked = (
            "A sphere is inscribed in the cone: it touches the base and, along a circle, the "
            "lateral surface. What is the radius of the sphere?"
        )

    def verify() -> str:
        # In a plane through the axis: a triangle, and the point on the axis that fits.
        if around_:
            found = root(lambda t: (height - t) - mp.sqrt(radius**2 + t**2), -400, height)
            agree(answer, height - found)
        else:

            def gap(t: Any) -> Any:
                return radius * (height - t) / mp.sqrt(mpf(radius) ** 2 + mpf(height) ** 2) - t

            agree(answer, root(gap, 0, height))
        return "similar triangles against the point of the axis that is equally far from both"

    prompt = f"A right circular cone has a base of radius {radius} and height {height}. {asked}"
    return number(prompt, answer, verify)


def _ball_and_pyramid(rng: Rng) -> Draft:
    count, side, height, name = _regular_pyramid(rng)
    _, _, outer, inner = _BASES[count]
    around_ = rng.chance(1, 2)
    if around_:
        answer = ((outer * side) ** 2 + height**2) / (2 * height)
        asked = "All its vertices lie on a sphere."
    else:
        slant = sp.sqrt(height**2 + (inner * side) ** 2)
        answer = inner * side * height / (inner * side + slant)
        asked = "A sphere inside the pyramid touches its base and all its lateral faces."

    def verify() -> str:
        base, apex = _pyramid_corners(count, side, height)
        if around_:
            centre = equidistant([*base[:3], apex])
            for corner in (*base, apex):
                agree(answer, distance(centre, corner))
            return "the theorem of Pythagoras against the point equally far from the vertices"
        # The radius is three times the volume over the surface.
        faces = pyramid(base, apex)
        agree(answer, 3 * volume(faces) / surface(faces))
        return "similar triangles against three times the volume over the surface"

    prompt = (
        f"A regular {name} pyramid has a base with side {side}, and its height is {height}. "
        f"{asked} What is the radius of the sphere?"
    )
    return number(prompt, answer, verify)


def _ball_and_tetrahedron(rng: Rng) -> Draft:
    size = rng.randint(1, 30)
    inside = rng.chance(1, 2)
    back = rng.chance(1, 2)
    share = sp.sqrt(6) / 12 if inside else sp.sqrt(6) / 4
    where = "inscribed in" if inside else "circumscribed about"
    if back:
        answer = size / share
        prompt = (
            f"A sphere of radius {size} is {where} a regular tetrahedron. What is the length of "
            "an edge of the tetrahedron?"
        )
    else:
        answer = size * share
        prompt = (
            f"A regular tetrahedron has edges of length {size}. What is the radius of the sphere "
            f"{where} it?"
        )

    def verify() -> str:
        edge = mpf(answer) if back else mpf(size)
        scale = edge / mp.sqrt(2)
        corners = [
            tuple(scale * value for value in corner)
            for corner in ((0, 0, 0), (1, 1, 0), (1, 0, 1), (0, 1, 1))
        ]
        centre = equidistant(corners)
        far = to_plane(centre, corners[:3]) if inside else distance(centre, corners[3])
        agree(size if back else answer, far)
        return "the formula of the tetrahedron against its centre in coordinates"

    return number(prompt, answer, verify)


def _largest_cylinder(rng: Rng) -> Draft:
    radius, height = rng.randint(1, 18), rng.randint(1, 24)
    solid, asked = rng.choice((
        ("cone", "volume"),
        ("cone", "lateral"),
        ("sphere", "volume"),
        ("sphere", "lateral"),
        ("sphere", "cone"),
    ))
    answer = {
        ("cone", "volume"): sp.pi * sp.Rational(4 * radius**2 * height, 27),
        ("cone", "lateral"): sp.pi * sp.Rational(radius * height, 2),
        ("sphere", "volume"): 4 * sp.pi * radius**3 / (3 * _ROOT3),
        ("sphere", "lateral"): 2 * sp.pi * radius**2,
        ("sphere", "cone"): sp.pi * sp.Rational(32 * radius**3, 81),
    }[solid, asked]
    if solid == "cone":
        prompt = (
            f"A right circular cone has a base of radius {radius} and height {height}. A right "
            "circular cylinder stands inside the cone, with one base in the base of the cone and "
            "the circle of the other base on the lateral surface."
        )
    elif asked == "cone":
        prompt = (
            f"A right circular cone is inscribed in a sphere of radius {radius}: its apex and the "
            "circle of its base lie on the sphere."
        )
    else:
        prompt = (
            f"A right circular cylinder is inscribed in a sphere of radius {radius}: the circles "
            "of both its bases lie on the sphere."
        )
    prompt += {
        "volume": " What is the largest possible volume of the cylinder?",
        "lateral": (
            " What is the largest possible area of the lateral surface of the cylinder, without "
            "its bases?"
        ),
        "cone": " What is the largest possible volume of the cone?",
    }[asked]

    def verify() -> str:
        def measure(t: Any) -> Any:
            if solid == "cone":  # t is the radius of the cylinder
                up = height * (1 - t / radius)
                return mp.pi * t * up * (t if asked == "volume" else 2)
            if asked == "cone":  # t is the height of the cone
                return mp.pi * (2 * radius * t - t**2) * t / 3
            across = pole(radius**2 - t**2 / 4)  # t is the height of the cylinder
            return mp.pi * across * t * (across if asked == "volume" else 2)

        end = radius if solid == "cone" else 2 * radius
        agree(answer, extreme(measure, 0, end, largest=True), 1e-22)
        return "the place where the derivative is zero against the greatest value found numerically"

    return number(prompt, answer, verify)


def _smallest_cone(rng: Rng) -> Draft:
    radius = rng.randint(1, 24)
    answer = sp.pi * sp.Rational(8 * radius**3, 3)

    def verify() -> str:
        def around_the_ball(up: Any) -> Any:
            # The cone of height h around a ball of radius r has the base radius² r²h/(h − 2r).
            return mp.pi * mpf(radius) ** 2 * up**2 / (up - 2 * radius) / 3

        agree(answer, extreme(around_the_ball, mpf(radius) * 2.01, 40 * radius), 1e-22)
        return "the place where the derivative is zero against the least value found numerically"

    prompt = (
        f"A ball of radius {radius} is inscribed in a right circular cone: it touches the base "
        "and, along a circle, the lateral surface. What is the smallest possible volume of such a "
        "cone?"
    )
    return number(prompt, answer, verify)


def _in_a_corner(rng: Rng) -> Draft:
    if rng.chance(1, 3):
        size = rng.randint(2, 30)
        answer = sp.Rational(size, 2) * (2 - _ROOT3)
        prompt = (
            f"A ball is inscribed in a cube with edges of length {size}. A smaller ball lies in a "
            "corner of the cube: it touches the three faces that meet at a vertex, and it is "
            "externally tangent to the inscribed ball. What is the radius of the smaller ball?"
        )

        def verify() -> str:
            small, large = mpf(answer), mpf(size) / 2
            agree(distance([small] * 3, [large] * 3), small + large)
            return "distances along the diagonal of the cube against the centres in coordinates"

        return number(prompt, answer, verify)
    a, b, c = (rng.randint(1, 16) for _ in range(3))
    if a == b == c:
        raise Retry
    flat_ = a * b + b * c + c * a
    answer = a * b * c / (flat_ + sp.sqrt((a * b) ** 2 + (b * c) ** 2 + (c * a) ** 2))
    prompt = (
        "In the tetrahedron $OABC$ the edges $OA$, $OB$ and $OC$ are perpendicular to one another, "
        f"with $OA = {a}$, $OB = {b}$ and $OC = {c}$. What is the radius of the sphere that lies "
        "inside the tetrahedron and touches its four faces?"
    )

    def verify_tangent() -> str:
        centre = [mpf(answer)] * 3
        agree(answer, to_plane(centre, [(a, 0, 0), (0, b, 0), (0, 0, c)]))
        if not dot(centre, [mp.mpf(1) / value for value in (a, b, c)]) < 1:
            raise VerificationError("the centre lies outside the tetrahedron")
        return "three times the volume over the surface against the distances from the centre"

    return number(prompt, answer, verify_tangent)


def _stacked_balls(rng: Rng) -> Draft:
    radius = rng.randint(1, 24)
    kind = rng.choice(("three", "four", "gap"))
    if kind == "gap":
        answer = radius * (sp.sqrt(6) / 2 - 1)
        prompt = (
            f"Four balls of radius {radius} are placed so that each of them touches the three "
            "others. A smaller ball lies in the space between them and touches all four. What is "
            "the radius of the smaller ball?"
        )
    else:
        three = kind == "three"
        answer = 2 * radius + 2 * radius * (sp.sqrt(6) / 3 if three else _ROOT2 / 2)
        below = (
            "Three balls lie on a table, and each touches the two others."
            if three
            else "Four balls lie on a table, with their centres at the vertices of a square, and "
            "each touches its two neighbours."
        )
        prompt = (
            f"All balls in this question have radius {radius}. {below} One more ball lies on top "
            "and touches all of them. How high above the table is the highest point of the top "
            "ball?"
        )

    def verify() -> str:
        size = mpf(radius)
        count = 4 if kind == "four" else 3
        ring = around(count, size / mp.sin(mp.pi / count), size)
        agree(distance(ring[0], ring[1]), 2 * size)
        top = root(lambda t: distance((0, 0, t), ring[0]) - 2 * size, size, 3 * size)
        if kind != "gap":
            agree(answer, top + size)
        else:
            centre = equidistant([*ring, (mp.mpf(0), mp.mpf(0), top)])
            agree(answer, distance(centre, ring[0]) - size)
        return "the height of a regular pyramid against the centres of the balls in coordinates"

    return number(prompt, answer, verify)


@geometry_template(SUBJECT, "inscribed_solids")
def inscribed_solids(rng: Rng, level: int) -> Draft:
    """Spheres inside and around solids, and the largest solid that fits into another."""
    return drawn(
        rng,
        {
            1: (_ball_and_box, _ball_and_box, _ball_and_tetrahedron),
            2: (_ball_in_cone, _ball_and_pyramid),
            3: (_largest_cylinder, _smallest_cone, _in_a_corner, _in_a_corner, _stacked_balls),
        }[level],
    )


# --------------------------------------------------------------------------
# Shortest paths on surfaces
# --------------------------------------------------------------------------

Place = tuple[Fraction, ...]
#: A face of a box: the axis across it, and 0 or 1 for its lower or its upper end.
Face = tuple[int, int]


def _faces_at(place: Place, box: Place) -> list[Face]:
    """Return the faces of a box on which a point lies."""
    return [(k, end) for k in range(3) for end in (0, 1) if place[k] == end * box[k]]


def _face_paths(start: list[Face], end: list[Face]) -> list[list[Face]]:
    """Return every row of neighbouring faces, none twice, from one of a list to one of another."""
    found: list[list[Face]] = []
    rows = [[face] for face in start]
    while rows:
        row = rows.pop()
        if row[-1] in end:
            found.append(row)
        for axis in range(3):
            for side in (0, 1):
                if axis != row[-1][0] and (axis, side) not in row:
                    rows.append([*row, (axis, side)])
    return found


def _unfolded(p: Place, q: Place, box: Place, row: list[Face]) -> Fraction | None:
    """Return the square of the straight way from p to q over a row of unfolded faces.

    The ways of the three axes in the plane are kept, and each face is turned about the edge
    that it shares with the one before.  Without a straight way inside the faces there is none.
    """
    axis = row[0][0]
    one, two = (k for k in range(3) if k != axis)
    ways = {one: (1, 0), two: (0, 1)}
    # The place in the plane of a point of space: that of `anchor` plus its steps along the axes.
    anchor, there = p, (Fraction(0), Fraction(0))

    def image(place: Place) -> Pair:
        steps = [(place[k] - anchor[k], way) for k, way in ways.items()]
        return (
            there[0] + sum(step * way[0] for step, way in steps),
            there[1] + sum(step * way[1] for step, way in steps),
        )

    gates = []
    for (across, side), (ahead, end) in pairwise(row):
        shared = 3 - across - ahead
        corner = [Fraction(0)] * 3
        corner[across], corner[ahead] = side * box[across], end * box[ahead]
        other = list(corner)
        other[shared] = box[shared]
        gate = image(tuple(corner)), image(tuple(other))
        gates.append(gate)
        # Beyond the edge the way goes on in the plane as it left the face before.
        outward = 1 if end else -1
        inward = -1 if side else 1
        turned_way = tuple(outward * inward * step for step in ways[ahead])
        ways = {shared: ways[shared], across: turned_way}  # type: ignore[dict-item]
        anchor, there = tuple(corner), gate[0]
    goal = image(q)
    for one_end, other_end in gates:
        # The straight way from (0, 0) to the goal meets the edge between its two ends.
        left = goal[0] * one_end[1] - goal[1] * one_end[0]
        right = goal[0] * other_end[1] - goal[1] * other_end[0]
        if left * right > 0 or left == right == 0:
            return None
    return goal[0] ** 2 + goal[1] ** 2


def _on_box(p: Place, q: Place, box: Place) -> tuple[Fraction, list[list[Face]]]:
    """Return the square of the shortest way on a box, and the rows of faces that lead to q."""
    rows = _face_paths(_faces_at(p, box), _faces_at(q, box))
    ways = [found for row in rows if (found := _unfolded(p, q, box, row)) is not None]
    if not ways:
        raise Retry
    return min(ways), rows


def _short_ways(p: Place, q: Place, box: Place, rows: list[list[Face]]) -> list[Fraction | None]:
    """Return the squares of the straight ways over three faces at most."""
    return [_unfolded(p, q, box, row) for row in rows if len(row) <= 3]


def _tightened(p: Place, q: Place, box: Place, row: list[Face]) -> Any:
    """Return the length of the shortest way in space over a row of faces, without unfolding.

    The way is a chain of points on the shared edges.  Each point in turn moves to the best
    place between its neighbours, until the chain is tight; then Newton's method settles it.
    """
    size = [float(value) for value in box]
    ends = [float(value) for value in p], [float(value) for value in q]
    chain, axes = [], []
    for (across, side), (ahead, end) in pairwise(row):
        shared = 3 - across - ahead
        place = [0.0] * 3
        place[across], place[ahead] = side * size[across], end * size[ahead]
        place[shared] = size[shared] / 2
        chain.append(place)
        axes.append(shared)
    for _ in range(400):
        moved = 0.0
        for k, axis in enumerate(axes):
            before = chain[k - 1] if k else ends[0]
            after = chain[k + 1] if k + 1 < len(chain) else ends[1]
            far = [
                math.sqrt(sum((other[m] - chain[k][m]) ** 2 for m in range(3) if m != axis))
                for other in (before, after)
            ]
            share = far[0] / (far[0] + far[1]) if far[0] + far[1] else 0.5
            goal = before[axis] + (after[axis] - before[axis]) * share
            goal = min(max(goal, 0.0), size[axis])
            moved = max(moved, abs(goal - chain[k][axis]))
            chain[k][axis] = goal
        if moved < 1e-13:
            break
    return _length_of(chain, axes, p, q)


def _length_of(
    chain: list[list[float]], axes: list[int], p: Place, q: Place
) -> tuple[Any, Callable[[], Any]]:
    """Return the length of a chain of points, and how to find it to 30 digits."""
    points = [[float(value) for value in p], *chain, [float(value) for value in q]]
    rough = sum(math.dist(one, two) for one, two in pairwise(points))

    def settle() -> Any:
        def full(places: Sequence[Any]) -> list[list[Any]]:
            found = [[mpf(value) for value in p]]
            for point_, axis, place in zip(chain, axes, places, strict=True):
                own = [mp.mpf(value) for value in point_]
                own[axis] = place
                found.append(own)
            return [*found, [mpf(value) for value in q]]

        def pull(*places: Any) -> list[Any]:
            """Return the derivative of the length by the place of each point."""
            found = full(places)
            return [
                sum(
                    (found[k + 1][axis] - found[other][axis]) / distance(found[k + 1], found[other])
                    for other in (k, k + 2)
                )
                for k, axis in enumerate(axes)
            ]

        start = [mp.mpf(point_[axis]) for point_, axis in zip(chain, axes, strict=True)]
        if len(start) == 1:
            start = [mp.findroot(lambda place: pull(place)[0], start[0])]
        elif start:
            start = list(mp.findroot(pull, start))
        return mp.fsum(distance(one, two) for one, two in pairwise(full(start)))

    return rough, settle


def _check_on_box(p: Place, q: Place, box: Place, rows: list[list[Face]], answer: Any) -> None:
    """Require the shortest chain of points over all rows of faces to be as long as the answer."""
    found = sorted(
        ((*_tightened(p, q, box, row), len(row)) for row in rows),
        key=lambda item: (round(item[0], 9), item[2]),
    )
    agree(answer, found[0][1]())


def _whole(*values: int) -> Place:
    return tuple(Fraction(value) for value in values)


def _opposite_corners(rng: Rng) -> Draft:
    a, b, c = (rng.randint(1, 16) for _ in range(3))
    low, middle, high = sorted((a, b, c))
    answer = sp.sqrt((low + middle) ** 2 + high**2)
    p, q, box = _whole(0, 0, 0), _whole(a, b, c), _whole(a, b, c)

    def verify() -> str:
        least, rows = _on_box(p, q, box)
        agree(answer, mp.sqrt(mpf(least)))
        _check_on_box(p, q, box, rows, answer)
        return "the shortest of the unfoldings against the least length of a path in space"

    solid = (
        f"a cube with edges of length {a}"
        if a == b == c
        else f"a rectangular box with edges of lengths {a}, {b} and {c}"
    )
    prompt = (
        f"An ant walks on the surface of {solid}, from a vertex to the opposite vertex, the one "
        "at the other end of a space diagonal. What is the length of the shortest path?"
    )
    return number(prompt, answer, verify)


def _wound_thread(rng: Rng) -> Draft:
    round_, height, turns = rng.randint(2, 12), rng.randint(3, 40), rng.randint(1, 6)
    answer = sp.sqrt((turns * round_) ** 2 + height**2)
    times = {1: "once", 2: "twice"}.get(turns, f"{turns} times")

    def verify() -> str:
        _check_winding(turns * mpf(round_), height, mpf(round_) / (2 * mp.pi), answer)
        return "the unrolled cylinder against the length of the curve in space by an integral"

    prompt = (
        f"A cylindrical post has a circumference of {round_} and a height of {height}. A thread "
        f"is wound around it exactly {times}, at a constant slope, from a point on the lower rim "
        "to the point on the upper rim straight above it. What is the length of the "
        "thread?"
    )
    return number(prompt, answer, verify)


def _check_winding(way: Any, height: Any, radius: Any, answer: Any) -> None:
    """Require the length of a screw line, and that a curve beside it is longer."""
    turn = mpf(way) / radius

    def length(bend: Any) -> Any:
        def speed(t: Any) -> Any:
            # The angle runs evenly; the height runs a little ahead of it, or not.
            up = height * (1 + bend * mp.pi * mp.cos(mp.pi * t))
            east, north = -radius * turn * mp.sin(turn * t), radius * turn * mp.cos(turn * t)
            return mp.sqrt(east**2 + north**2 + up**2)

        return integral(speed, 0, mp.mpf(1) / 2, 1)

    nearly(answer, length(0))
    if not length(mp.mpf(1) / 50) > mpf(answer) < length(-mp.mpf(1) / 50):
        raise VerificationError("a path beside the shortest one is not longer")


def _across_a_cylinder(rng: Rng) -> Draft:
    if rng.chance(1, 2):
        radius, height = rng.randint(1, 9), rng.randint(2, 24)
        way = sp.pi * radius
        given = f"radius {radius}"
    else:
        half, height = rng.randint(2, 20), rng.randint(2, 24)
        way = sp.Integer(half)
        given = f"a base of circumference {2 * half}"
    answer = sp.sqrt(way**2 + height**2)

    def verify() -> str:
        _check_winding(mpf(way), height, mpf(way) / mp.pi, answer)
        return "the unrolled cylinder against the length of the curve in space by an integral"

    prompt = (
        f"A right circular cylinder has {given} and height {height}. The point $A$ lies on "
        "the circle of the lower base. The point $B$ lies on the circle of the upper base, "
        "diametrically opposite to the point straight above $A$. What is the length of the "
        "shortest path from $A$ to $B$ on the lateral surface of the cylinder?"
    )
    return number(prompt, answer, verify)


def _over_the_rim(rng: Rng) -> Draft:
    half, height = rng.randint(2, 18), rng.randint(5, 24)
    outside, inside = rng.randint(1, height - 1), rng.randint(1, height - 1)
    answer = sp.sqrt(half**2 + (outside + inside) ** 2)
    if not outside + 2 * height - inside > mpf(answer):
        raise Retry  # a way over the bottom of the glass cannot be shorter

    def verify() -> str:
        def length(t: Any) -> Any:
            return distance((0, -outside), (t, 0)) + distance((t, 0), (half, -inside))

        agree(answer, extreme(length, -1, half + 1), 1e-22)
        return "the reflection in the rim against the least length found numerically"

    prompt = (
        f"A cylindrical glass, open at the top, is {height} high, and its circumference is "
        f"{2 * half}. An ant sits on the outer wall, {outside} below the rim. A drop of honey is "
        f"on the inner wall, {inside} below the rim, straight across the glass from the ant: seen "
        "from above, the two are at the ends of a diameter. Neglect the thickness of the wall. "
        "What is the length of the shortest path of the ant, over the rim, to the honey?"
    )
    return number(prompt, answer, verify)


def _on_a_box(rng: Rng) -> Draft:
    a, b, c = (rng.randint(3, 12) for _ in range(3))
    kind = rng.choice(("edge", "face"))
    box = _whole(a, b, c)
    p = _whole(0, 0, 0)
    if kind == "edge":
        up = rng.randint(1, c - 1)
        q = _whole(a, b, up)
    else:
        q = _whole(rng.randint(1, a - 1), rng.randint(1, b - 1), c)
    least, rows = _on_box(p, q, box)
    answer = _bent(least)

    def verify() -> str:
        _check_on_box(p, q, box, rows, answer)
        return "the shortest of the unfoldings against the least length of a path in space"

    return number(_box_question(box, p, q), answer, verify)


def _bent(least: Fraction) -> Any:
    """Return the length of a path from its square, and refuse a rational one.

    Two points that share a coordinate are joined along a straight strip of the faces: the
    length is a plain sum such as 6 + 1, and the question is too easy.
    """
    length = sp.sqrt(exact(least))
    if length.is_Rational:
        raise Retry
    return length


def _box_question(box: Place, p: Place, q: Place) -> str:
    a, b, c = box
    return (
        f"A solid box is the set of the points $(x, y, z)$ with $0 \\le x \\le {a}$, "
        f"$0 \\le y \\le {b}$ and $0 \\le z \\le {c}$. An ant walks on the surface of the box from "
        f"{point('P', *p)} to {point('Q', *q)}. It may use all six faces. What is the length of "
        "the shortest path?"
    )


def _between_faces(rng: Rng) -> Draft:
    a, b, c = (rng.randint(3, 12) for _ in range(3))
    box = _whole(a, b, c)
    p = _whole(rng.randint(1, a - 1), rng.randint(1, b - 1), 0)
    if rng.chance(1, 2):
        q = _whole(rng.randint(1, a - 1), rng.randint(1, b - 1), c)
    else:
        q = _whole(a, rng.randint(1, b - 1), rng.randint(1, c - 1))
    least, rows = _on_box(p, q, box)
    # On opposite faces a path over two side faces is wanted more often than one over a single
    # side face; on neighbouring faces, one that goes over a third face.
    if q[2] == c:
        plain = least in _short_ways(p, q, box, rows)
    else:
        plain = least == _unfolded(p, q, box, [(2, 0), (0, 1)])
    if plain and rng.chance(2, 3):
        raise Retry
    answer = _bent(least)

    def verify() -> str:
        _check_on_box(p, q, box, rows, answer)
        return "the shortest of the unfoldings against the least length of a path in space"

    return number(_box_question(box, p, q), answer, verify)


def _spider(rng: Rng) -> Draft:
    width, height = 2 * rng.randint(2, 9), 2 * rng.randint(2, 9)
    length = rng.randint(8, 40)
    down, up = rng.randint(1, 4), rng.randint(1, 4)
    if down + up >= height or length <= width:
        raise Retry
    box = _whole(length, width, height)
    p, q = _whole(0, width // 2, height - down), _whole(length, width // 2, up)
    least, rows = _on_box(p, q, box)
    if least in _short_ways(p, q, box, rows):
        raise Retry  # the shortest path goes over the ceiling or the floor and a side wall
    answer = sp.sqrt(exact(least))

    def verify() -> str:
        _check_on_box(p, q, box, rows, answer)
        return "the shortest of the unfoldings against the least length of a path in space"

    prompt = (
        f"A room is a rectangular box, {length} long, {width} wide and {height} high. The two "
        f"end walls are {width} wide and {height} high. A spider sits on one end wall, halfway "
        f"between the side walls and {down} below the ceiling. A fly sits on the other end wall, "
        f"halfway between the side walls and {up} above the floor. The spider walks to the fly on "
        "the walls, the ceiling and the floor. What is the length of the shortest path?"
    )
    return number(prompt, answer, verify)


def _on_a_cone(rng: Rng) -> Draft:
    kind = rng.choice(("around", "opposite"))
    angle = rng.choice((60, 90, 120))
    # The angle between the two places on the unrolled cone, and the share r/s of the cone.
    share = Fraction(angle, 360 if kind == "around" else 180)
    slant = share.denominator * rng.randint(1, 8)
    base = int(share * slant)
    if kind == "around":
        near, far = rng.randint(1, slant), slant
        cosine = sp.cos(sp.pi * angle / 180)
    else:
        near, far = rng.randint(1, slant), rng.randint(1, slant)
        cosine = sp.cos(sp.pi * angle / 180)
    answer = sp.sqrt(near**2 + far**2 - 2 * near * far * cosine)
    start = (
        f"A right circular cone has a base of radius {base}, and the distance from its apex $S$ to "
        f"each point on the circle of the base is {slant}."
    )
    if kind == "around" and near == far:
        prompt = (
            f"{start} A path on the lateral surface starts at a point $A$ on the circle of the "
            "base, goes once around the cone and ends at $A$. What is the least possible length "
            "of such a path?"
        )
    elif kind == "around":
        prompt = (
            f"{start} The point $A$ lies on the circle of the base, and the point $B$ lies on the "
            f"segment $SA$ with $SB = {near}$. A path on the lateral surface starts at $A$, goes "
            "once around the cone and ends at $B$. What is the least possible length of such a "
            "path?"
        )
    else:
        prompt = (
            f"{start} The points $A$ and $B$ lie on the lateral surface with $SA = {far}$ and "
            f"$SB = {near}$, and the plane through $A$, $B$ and $S$ contains the axis of the cone, "
            "with $A$ and $B$ on different sides of the axis. What is the length of the shortest "
            "path from $A$ to $B$ on the lateral surface?"
        )

    def verify() -> str:
        wide = mpf(share)  # the radius of the cone at distance 1 from the apex
        tall = mp.sqrt(1 - wide**2)
        whole = mp.pi * angle / 180
        turn = whole / wide
        # The straight line on the unrolled cone, as a distance from the apex at each angle.
        first, last = (mpf(far), mp.mpf(0)), (near * mp.cos(whole), near * mp.sin(whole))
        way = minus(last, first)

        def curve(t: Any, bend: Any) -> tuple[Any, ...]:
            place = along(first, last, t)
            away = distance(place, (0, 0)) * (1 + bend * mp.sin(mp.pi * t))
            around_ = mp.atan2(place[1], place[0]) / wide
            return away * wide * mp.cos(around_), away * wide * mp.sin(around_), away * tall

        def length(bend: Any) -> Any:
            places = [curve(mp.mpf(k) / 240, bend) for k in range(241)]
            return mp.fsum(distance(one, two) for one, two in pairwise(places))

        def speed(t: Any) -> Any:
            place = along(first, last, t)
            away = distance(place, (0, 0))
            outward = dot(place, way) / away
            sideways = (place[0] * way[1] - place[1] * way[0]) / away**2 / wide
            # In space: along the slant, and around the axis at the radius of the cone there.
            return mp.sqrt(outward**2 * (wide**2 + tall**2) + (sideways * away * wide) ** 2)

        end = curve(mp.mpf(1), 0)
        opposite = 1 if kind == "around" else -1
        agree(end[0], opposite * near * wide)
        agree(turn, 2 * mp.pi if kind == "around" else mp.pi)
        nearly(answer, integral(speed, 0, mp.mpf(1) / 2, 1))
        with mp.workdps(20):
            straight = length(0)
            if not length(mp.mpf(1) / 20) > straight < length(-mp.mpf(1) / 20):
                raise VerificationError("a path beside the shortest one is not longer")
            agree(answer, straight, 1e-3)
        return "the law of cosines on the unrolled cone against the length of the curve in space"

    return number(prompt, answer, verify)


@geometry_template(SUBJECT, "shortest_paths_on_surfaces")
def shortest_paths_on_surfaces(rng: Rng, level: int) -> Draft:
    """The shortest path between two points on the surface of a box, a cylinder or a cone."""
    return drawn(
        rng,
        {
            1: (_opposite_corners, _wound_thread),
            2: (_across_a_cylinder, _over_the_rim, _on_a_box),
            3: (_between_faces, _spider, _on_a_cone),
        }[level],
    )


# --------------------------------------------------------------------------
# Vectors in space
# --------------------------------------------------------------------------


def _places(rng: Rng, count: int, size: int) -> list[tuple[int, int, int]]:
    found = [
        (rng.randint(-size, size), rng.randint(-size, size), rng.randint(-size, size))
        for _ in range(count)
    ]
    if len(set(found)) < count:
        raise Retry
    return found


def _named(points: Sequence[Sequence[int]], names: str = "ABCD") -> str:
    return joined([point(name, *p) for name, p in zip(names, points, strict=False)])


def _normal(rng: Rng, size: int) -> tuple[int, int, int]:
    """Draw the coefficients of a plane, without a common factor and at most one of them zero."""
    a, b, c = (rng.randint(-size, size) for _ in range(3))
    if math.gcd(a, b, c) != 1 or [a, b, c].count(0) > 1:
        raise Retry
    first = next(value for value in (a, b, c) if value)
    return (a, b, c) if first > 0 else (-a, -b, -c)


def _point_and_plane(rng: Rng) -> Draft:
    a, b, c = (
        rng.choice(((1, 2, 2), (2, -1, 2), (2, 3, 6), (1, 4, -8), (4, 4, 7), (2, -6, 9)))
        if rng.chance(1, 2)
        else _normal(rng, 5)
    )
    d = rng.randint(-20, 20)
    x, y, z = rng.randint(-6, 6), rng.randint(-6, 6), rng.randint(-6, 6)
    answer = sp.Abs(a * x + b * y + c * z - d) / sp.sqrt(a**2 + b**2 + c**2)

    def verify() -> str:
        # The foot F of the perpendicular and the step t along it: F + t n = P, and n F = d.
        rows = mp.matrix([[1, 0, 0, a], [0, 1, 0, b], [0, 0, 1, c], [a, b, c, 0]])
        foot = mp.lu_solve(rows, mp.matrix([x, y, z, d]))
        agree(answer, distance((x, y, z), tuple(foot)[:3]))
        return "the formula of the distance against the foot of the perpendicular"

    prompt = (
        f"What is the distance from the point {point('P', x, y, z)} to the plane "
        f"${linear((a, b, c), 'xyz')} = {d}$?"
    )
    return number(prompt, answer, verify)


def _triangle_in_space(rng: Rng) -> Draft:
    a, b, c = points = _places(rng, 3, 6)
    across = cross(minus(b, a), minus(c, a))
    if dot(across, across) < 16:
        raise Retry
    answer = sp.sqrt(dot(across, across)) / 2

    def verify() -> str:
        lengths = [distance(b, c), distance(c, a), distance(a, b)]
        nearly(answer, shoelace(placed(*lengths)))
        return "half the length of the vector product against a triangle with these three sides"

    prompt = f"What is the area of the triangle with vertices {_named(points)}?"
    return number(prompt, answer, verify)


def _tetrahedron(rng: Rng) -> Draft:
    a, b, c, d = points = _places(rng, 4, 6)
    six = abs(dot(cross(minus(b, a), minus(c, a)), minus(d, a)))
    if six < 6:
        raise Retry
    answer = sp.Rational(six, 6)

    def verify() -> str:
        # The formula of Cayley and Menger needs only the six distances.
        rows = [[0, 1, 1, 1, 1]]
        rows += [[1, *(dot(minus(p, q), minus(p, q)) for q in points)] for p in points]
        agree(answer, mp.sqrt(mpf(sp.Matrix(rows).det()) / 288))
        return "a sixth of the triple product against the formula with the six edges"

    prompt = f"What is the volume of the tetrahedron with vertices {_named(points)}?"
    return number(prompt, answer, verify)


def _altitude_in_space(rng: Rng) -> Draft:
    a, b, c, d = points = _places(rng, 4, 5)
    across = cross(minus(b, a), minus(c, a))
    six = abs(dot(across, minus(d, a)))
    if six < 6 or dot(across, across) < 16:
        raise Retry
    answer = six / sp.sqrt(dot(across, across))

    def verify() -> str:
        # The point A + s AB + t AC of the plane that is nearest to D.
        u, v, w = minus(b, a), minus(c, a), minus(d, a)
        rows = mp.matrix([[dot(u, u), dot(u, v)], [dot(u, v), dot(v, v)]])
        s, t = mp.lu_solve(rows, mp.matrix([dot(w, u), dot(w, v)]))
        near = [a[k] + s * u[k] + t * v[k] for k in range(3)]
        agree(answer, distance(d, near))
        return "the triple product over the area against the nearest point of the plane"

    prompt = (
        f"A tetrahedron has vertices {_named(points)}. What is the length of its altitude from "
        "$D$, which is the distance from $D$ to the plane $ABC$?"
    )
    return number(prompt, answer, verify)


def _point_and_line(rng: Rng) -> Draft:
    p, a, b = _places(rng, 3, 6)
    way = minus(b, a)
    across = cross(way, minus(p, a))
    if dot(across, across) < 4:
        raise Retry
    answer = sp.sqrt(sp.Rational(dot(across, across), dot(way, way)))

    def verify() -> str:
        near = mpf(Fraction(dot(minus(p, a), way), dot(way, way)))
        found = extreme(lambda t: distance(p, along(a, b, t)), near - 1.3, near + 1.7)
        agree(answer, found, 1e-22)
        return "the vector product against the least distance found numerically"

    prompt = (
        f"What is the distance from the point {point('P', *p)} to the line through the points "
        f"{point('A', *a)} and {point('B', *b)}?"
    )
    return number(prompt, answer, verify)


def _sphere_through_points(rng: Rng) -> Draft:
    points = _places(rng, 4, 5)
    a, b, c, d = points
    if abs(dot(cross(minus(b, a), minus(c, a)), minus(d, a))) < 6:
        raise Retry
    rows = sp.Matrix([[2 * v for v in minus(p, a)] for p in (b, c, d)])
    right = sp.Matrix([dot(p, p) - dot(a, a) for p in (b, c, d)])
    centre = rows.LUsolve(right)
    answer = sp.sqrt(sum((centre[k] - a[k]) ** 2 for k in range(3)))

    def verify() -> str:
        # Six times the volume times the radius, from the products of opposite edges.
        u, v, w = (
            distance(a, b) * distance(c, d),
            distance(a, c) * distance(b, d),
            distance(a, d) * distance(b, c),
        )
        product = mp.sqrt((u + v + w) * (v + w - u) * (u + w - v) * (u + v - w)) / 4
        six = abs(dot(cross(minus(b, a), minus(c, a)), minus(d, a)))
        agree(answer, product / six)
        return "the centre from linear equations against Crelle's formula with the six edges"

    prompt = f"What is the radius of the sphere through the points {_named(points)}?"
    return number(prompt, answer, verify)


def _skew_lines(rng: Rng) -> Draft:
    a, b, c, d = _places(rng, 4, 5)
    across = cross(minus(b, a), minus(d, c))
    gap = abs(dot(across, minus(c, a)))
    if gap == 0 or dot(across, across) < 4:
        raise Retry
    answer = gap / sp.sqrt(dot(across, across))

    def verify() -> str:
        agree(answer, _between_lines(a, minus(b, a), c, minus(d, c)))
        return "the triple product against the two nearest points of the lines"

    prompt = (
        f"What is the distance between the line through {point('A', *a)} and {point('B', *b)} and "
        f"the line through {point('C', *c)} and {point('D', *d)}?"
    )
    return number(prompt, answer, verify)


def _line_and_plane(rng: Rng) -> Draft:
    a, b, c, d, e = _places(rng, 5, 5)
    way, across = minus(b, a), cross(minus(d, c), minus(e, c))
    size, product = dot(across, across), abs(dot(way, across))
    if size < 4 or product == 0:
        raise Retry
    answer = product / sp.sqrt(dot(way, way) * size)
    if answer == 1:
        raise Retry

    def verify() -> str:
        # The sine is the cosine of the angle to the perpendicular: project AB onto the plane.
        u, v = minus(d, c), minus(e, c)
        rows = mp.matrix([[dot(u, u), dot(u, v)], [dot(u, v), dot(v, v)]])
        s, t = mp.lu_solve(rows, mp.matrix([dot(way, u), dot(way, v)]))
        shadow = [s * u[k] + t * v[k] for k in range(3)]
        agree(answer, norm(minus([mpf(value) for value in way], shadow)) / norm(way))
        return "the scalar product with the normal against the projection onto the plane"

    prompt = (
        f"What is the sine of the angle between the line through {point('A', *a)} and "
        f"{point('B', *b)} and the plane through {point('C', *c)}, {point('D', *d)} and "
        f"{point('E', *e)}?"
    )
    return number(prompt, answer, verify, forbid=CIRCULAR)


def _two_planes(rng: Rng) -> Draft:
    one, two = _normal(rng, 5), _normal(rng, 5)
    product = abs(dot(one, two))
    line = cross(one, two)
    if product == 0 or line == (0, 0, 0):
        raise Retry
    answer = product / sp.sqrt(dot(one, one) * dot(two, two))
    first, second = rng.randint(-9, 9), rng.randint(-9, 9)

    def verify() -> str:
        # In each plane, the direction at right angles to the common line.
        u, v = cross(one, line), cross(two, line)
        lengths = norm(u), norm(v)
        apart_ = distance([x / lengths[0] for x in u], [x / lengths[1] for x in v])
        agree(answer, abs(1 - apart_**2 / 2))
        return "the scalar product of the normals against two directions across the common line"

    prompt = (
        f"What is the cosine of the acute angle between the planes "
        f"${linear(one, 'xyz')} = {first}$ and ${linear(two, 'xyz')} = {second}$?"
    )
    return number(prompt, answer, verify, forbid=CIRCULAR)


@geometry_template(SUBJECT, "vectors_in_space")
def vectors_in_space(rng: Rng, level: int) -> Draft:
    """Distances, areas, volumes and angles of figures given by points in space."""
    return drawn(
        rng,
        {
            1: (_point_and_plane, _triangle_in_space, _tetrahedron),
            2: (_altitude_in_space, _point_and_line, _two_planes),
            3: (_skew_lines, _skew_lines, _line_and_plane, _sphere_through_points),
        }[level],
    )


# --------------------------------------------------------------------------
# Plane sections of solids
# --------------------------------------------------------------------------


def _simple_section(rng: Rng) -> Draft:
    kind = rng.choice(("sphere", "sphere", "pyramid", "cylinder"))
    if kind == "sphere":
        radius = rng.randint(3, 25)
        away = rng.randint(1, radius - 1)
        answer = sp.pi * (radius**2 - away**2)
        prompt = (
            f"A plane cuts a ball of radius {radius} at distance {away} from its centre. What "
            "is the area of the section?"
        )
    elif kind == "pyramid":
        radius, height = rng.randint(6, 300), rng.randint(3, 20)  # the area of the base
        away = rng.randint(1, height - 1)
        answer = radius * sp.Rational(away, height) ** 2
        if answer.q > 50:
            raise Retry
        prompt = (
            f"The base of a pyramid has area {radius}, and the height of the pyramid is "
            f"{height}. A plane parallel to the base cuts the pyramid at distance {away} from "
            "the apex. What is the area of the section?"
        )
    else:
        radius, height = rng.randint(3, 20), rng.randint(2, 24)
        away = rng.randint(1, radius - 1)
        answer = 2 * height * sp.sqrt(radius**2 - away**2)
        prompt = (
            f"A right circular cylinder has radius {radius} and height {height}. A plane parallel "
            f"to its axis cuts the cylinder at distance {away} from the axis. What is the area "
            "of the section?"
        )

    def verify() -> str:
        if kind == "pyramid":
            # A pyramid over a square, cut point by point.
            corners = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
            share = 1 - mpf(away) / height
            cut = [along(corner, (0, 0, height), share) for corner in corners]
            agree(answer, radius * norm(area_vector(cut)))
            return "the square of the ratio against a pyramid in coordinates"
        half = root(lambda t: t**2 + mpf(away) ** 2 - mpf(radius) ** 2, 0, radius)
        if kind == "sphere":
            nearly(answer, integral(lambda t: 2 * pole(half**2 - t**2), -half, half))
        else:
            corners = [
                (-half, away, 0),
                (half, away, 0),
                (half, away, height),
                (-half, away, height),
            ]
            agree(answer, norm(area_vector(corners)))
        return "the theorem of Pythagoras against the section measured in coordinates"

    return number(prompt, answer, verify)


def _slanted(rng: Rng) -> Draft:
    radius = rng.randint(1, 20)
    lean = rng.choice((30, 45, 60))
    answer = sp.pi * radius**2 / sp.cos(sp.pi * lean / 180)

    def verify() -> str:
        # In the plane of the section: the chord at each place along the steepest line.
        stretch = 1 / mp.cos(mp.pi * lean / 180)
        found = integral(
            lambda t: 2 * pole(radius**2 - (t / stretch) ** 2), -radius * stretch, radius * stretch
        )
        nearly(answer, found)
        return "the area of the base over a cosine against an integral across the ellipse"

    prompt = (
        f"A plane makes an angle of {lean}° with the base of a right circular cylinder of radius "
        f"{radius}. It cuts the lateral surface all around and meets neither of the two bases. "
        "What is the area of the section?"
    )
    return number(prompt, answer, verify)


def _parallel_cut(rng: Rng) -> Draft:
    whole, near = rng.randint(3, 12), rng.randint(1, 11)
    if near >= whole or math.gcd(whole, near) > 1:
        raise Retry
    scale = rng.randint(1, 6)
    large, small = scale * whole**2, scale * near**2
    height = whole * rng.randint(1, 5)
    answer = sp.Rational(height * near, whole)
    prompt = (
        f"The base of a pyramid has area {large}, and the height of the pyramid is {height}. A "
        f"plane parallel to the base cuts the pyramid in a section of area {small}. What is "
        "the distance from the apex to this plane?"
    )

    def verify() -> str:
        # Some pyramid with this base and this height, cut at the height that is found.
        size = mp.sqrt(large)
        corners = [(0, 0, 0), (size, 0, 0), (size, size, 0), (0, size, 0)]

        def section(t: Any) -> Any:
            return norm(area_vector([along((0, 0, height), corner, t) for corner in corners]))

        share = root(lambda t: section(t) - small, mp.mpf(1) / 1000, 1)
        agree(answer, share * height)
        return "the square of the ratio against the place where a pyramid has this section"

    return number(prompt, answer, verify)


Half = tuple[Fraction, Fraction, Fraction, Fraction]


def _cut(faces: Solid, plane: Sequence[Any]) -> list[Any]:
    """Return the corners of the section of a convex solid by a plane, in order around it."""
    a, b, c, d = plane
    found: list[Any] = []
    for face in faces:
        for k in range(len(face)):
            p, q = face[k - 1], face[k]
            one, two = dot((a, b, c), p) - d, dot((a, b, c), q) - d
            if one == 0 and tuple(p) not in found:
                found.append(tuple(p))
            if one * two < 0:
                place = along(p, q, Fraction(one) / Fraction(one - two))
                if place not in found:
                    found.append(place)
    if len(found) < 3:
        raise Retry
    middle = tuple(sum(place[k] for place in found) / Fraction(len(found)) for k in range(3))
    first = minus(found[0], middle)
    second = cross((a, b, c), first)

    def angle(place: Any) -> float:
        arm = minus(place, middle)
        # Both parts are scaled alike: the two directions have a known ratio of lengths.
        ratio = math.sqrt(a * a + b * b + c * c)
        return math.atan2(float(dot(arm, second)) / ratio, float(dot(arm, first)))

    return sorted(found, key=angle)


def _projected(faces: Solid, plane: Sequence[Any]) -> Any:
    """Return the area of a section from its shadow, cut out of a large square by the faces."""
    a, b, c, d = (Fraction(value) for value in plane)
    # Project along an axis that the plane is not parallel to: here it becomes the third one.
    axis = next(k for k in (2, 1, 0) if (a, b, c)[k] != 0)
    one, two = (k for k in range(3) if k != axis)
    normal = (a, b, c)
    wide = Fraction(1000)
    shadow: list[Pair] = [(-wide, -wide), (wide, -wide), (wide, wide), (-wide, wide)]
    corners = [corner for face in faces for corner in face]
    inside = tuple(sum(Fraction(corner[k]) for corner in corners) / len(corners) for k in range(3))
    for face in faces:
        across = area_vector([[Fraction(value) for value in corner] for corner in face])
        level = dot(across, face[0])
        sign = 1 if dot(across, inside) > level else -1
        # sign (across · X − level) >= 0, with the third coordinate from the plane.
        tilt = across[axis] / normal[axis]
        shadow = clipped(
            shadow,
            sign * (across[one] - tilt * normal[one]),
            sign * (across[two] - tilt * normal[two]),
            sign * (tilt * d - level),
        )
    return mpf(shoelace(shadow)) * norm(normal) / abs(mpf(normal[axis]))


def _through(places: Sequence[Sequence[Any]]) -> tuple[Any, ...]:
    """Return the plane a x + b y + c z = d through three points."""
    p, q, r = places
    across = cross(minus(q, p), minus(r, p))
    if across == (0, 0, 0):
        raise Retry
    return (*across, dot(across, p))


_CUBE = "$ABCDA_1B_1C_1D_1$"
_CUBE_NAMES = ("A", "B", "C", "D", "A_1", "B_1", "C_1", "D_1")
_CUBE_EDGES = (
    (0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7),
)  # fmt: skip


def _telling(plane: Sequence[Any], edges: Sequence[Sequence[Any]]) -> None:
    """Require a plane through points of three edges that every one of the points decides.

    Raises:
        Retry: the plane is parallel to a face, so that the section is that face again, or it
            contains a whole edge, so that the place of the point on it does not matter.
    """
    normal, level = plane[:3], plane[3]
    if sum(value != 0 for value in normal) == 1:
        raise Retry
    if any(all(dot(normal, end) == level for end in edge) for edge in edges):
        raise Retry


def _points_on_edges(
    rng: Rng, vertices: Sequence[Any]
) -> tuple[list[Any], list[str], list[tuple[Any, Any]]]:
    """Draw three points on different edges of a box: the places, their words and the edges."""
    places, words, edges = [], [], []
    for name, index in zip("KLM", rng.sample(range(12), 3), strict=True):
        one, two = _CUBE_EDGES[index]
        long = max(minus(vertices[two], vertices[one]), key=abs)
        if rng.chance(1, 3) and long % 2 == 0:
            cut = abs(long) // 2
        else:
            cut = rng.randint(1, abs(long) - 1)
        places.append(along(vertices[one], vertices[two], Fraction(cut, abs(long))))
        words.append(
            f"The point ${name}$ lies on the edge ${_CUBE_NAMES[one]}{_CUBE_NAMES[two]}$ with "
            f"${_CUBE_NAMES[one]}{name} = {cut}$"
        )
        edges.append((vertices[one], vertices[two]))
    return places, words, edges


def _of_a_box(rng: Rng, corners: tuple[int, ...]) -> Draft:
    """Draw a section of a cube or of a box by three points of its edges."""
    cube = rng.chance(2, 3)
    a = 2 * rng.randint(2, 6)  # with edges of length 2, every point would be a midpoint
    b, c = (a, a) if cube else (rng.randint(2, 12), rng.randint(2, 12))
    base, top = _box_corners(a, b, c)
    places, words, edges = _points_on_edges(rng, base + top)
    plane = _through(places)
    _telling(plane, edges)
    faces = between(base, top)
    section = _cut(faces, plane)
    if len(section) not in corners:
        raise Retry
    answer = _exact_area(section)
    if cube:
        start = f"The cube {_CUBE} has edges of length {a}."
    else:
        start = f"The rectangular box {_CUBE} has $AB = {a}$, $BC = {b}$ and $AA_1 = {c}$."
    prompt = (
        f"{start} $ABCD$ is its base, and $AA_1$, $BB_1$, $CC_1$ and $DD_1$ are its edges "
        f"perpendicular to the base. {'. '.join(words)}. What is the area of the section of the "
        f"{'cube' if cube else 'box'} by the plane $KLM$?"
    )

    def verify() -> str:
        nearly(answer, _projected(faces, plane))
        return "the corners of the section on the edges against its shadow on a face of the solid"

    return number(prompt, answer, verify)


def _exact_area(section: Sequence[Sequence[Any]]) -> Any:
    across = area_vector([[Fraction(value) for value in corner] for corner in section])
    return sp.sqrt(exact(Fraction(dot(across, across))))


def _box_cut_short(rng: Rng) -> Draft:
    return _of_a_box(rng, (3, 4))


def _box_cut_long(rng: Rng) -> Draft:
    return _of_a_box(rng, (5, 6))


def _pyramid_cut(rng: Rng) -> Draft:
    side, height = 2 * rng.randint(1, 8), rng.randint(2, 16)
    half = side // 2
    base = [(-half, -half, 0), (half, -half, 0), (half, half, 0), (-half, half, 0)]
    apex = (0, 0, height)
    p, q = _parts(rng)
    place = along(apex, base[2], Fraction(p, p + q))
    through_edge = rng.chance(1, 2)
    if through_edge:
        plane = _through([base[0], base[1], place])
        where = "the edge $AB$ and the point $M$"
    else:
        # Through A and M, and parallel to the diagonal BD of the base.
        beside = tuple(base[0][k] + base[3][k] - base[1][k] for k in range(3))
        plane = _through([base[0], place, beside])
        where = "the points $A$ and $M$, and it is parallel to the diagonal $BD$ of the base"
    faces = pyramid(base, apex)
    section = _cut(faces, plane)
    if len(section) != 4:
        raise Retry
    answer = _exact_area(section)

    def verify() -> str:
        nearly(answer, _projected(faces, plane))
        return "the corners of the section on the edges against its shadow on the base"

    prompt = (
        f"The base $ABCD$ of a regular pyramid with apex $S$ is a square with side {side}, and "
        f"the height of the pyramid is {height}. The point $M$ lies on the lateral edge $SC$ with "
        f"$SM : MC = {p} : {q}$. A plane goes through {where}. What is the area of the section of "
        "the pyramid by this plane?"
    )
    return number(prompt, answer, verify)


def _parts(rng: Rng) -> tuple[int, int]:
    one, two = rng.randint(1, 4), rng.randint(1, 4)
    if math.gcd(one, two) > 1:
        raise Retry
    return one, two


@geometry_template(SUBJECT, "sections_of_solids")
def sections_of_solids(rng: Rng, level: int) -> Draft:
    """The area of the section of a solid by a plane."""
    return drawn(
        rng,
        {
            1: (_simple_section,),
            2: (_slanted, _parallel_cut, _box_cut_short, _box_cut_short),
            3: (_box_cut_long, _box_cut_long, _pyramid_cut),
        }[level],
    )
