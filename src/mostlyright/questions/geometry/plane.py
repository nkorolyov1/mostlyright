"""Plane geometry: triangles, circles, polygons, similar figures and parts of a disc."""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import Draft, Retry, VerificationError, geometry_template, same
from ..units.tools import agree, mpf, root
from .tools import (
    HERONIAN,
    Pair,
    along,
    apart,
    clipped,
    crossing,
    distance,
    dot,
    drawn,
    equidistant,
    exact,
    extreme,
    flat,
    has_right_angle,
    heron,
    integral,
    joined,
    linear,
    minus,
    nearly,
    number,
    placed,
    point,
    pole,
    shoelace,
    shown,
    sides,
    slanted_sides,
    to_line,
    triangle_like,
    turned,
)

SUBJECT = "plane_geometry"
_ROOT3 = sp.sqrt(3)


# --------------------------------------------------------------------------
# Measures of a triangle
# --------------------------------------------------------------------------


def _triangle(a: int, b: int, c: int) -> str:
    return f"Triangle $ABC$ has sides $AB = {c}$, $BC = {a}$ and $CA = {b}$."


def _incentre(a: Any, b: Any, c: Any) -> tuple[Any, ...]:
    """Return the point that is equally far from the sides, from two bisectors of angles."""
    top, left, right = placed(a, b, c)
    foot = along(left, right, mpf(c) / (mpf(b) + mpf(c)))
    return along(top, foot, (mpf(b) + mpf(c)) / (mpf(a) + mpf(b) + mpf(c)))


def _area_from_sides(rng: Rng) -> Draft:
    a, b, c = sides(rng, 4, 20)

    def verify() -> str:
        nearly(answer, shoelace(placed(a, b, c)))
        return "Heron's formula against the area of the triangle placed in coordinates"

    answer = heron(a, b, c)
    return number(f"{_triangle(a, b, c)} What is the area of the triangle?", answer, verify)


def _median(rng: Rng) -> Draft:
    a, b, c = sides(rng, 4, 20)
    answer = sp.sqrt(2 * b**2 + 2 * c**2 - a**2) / 2

    def verify() -> str:
        top, left, right = placed(a, b, c)
        agree(answer, distance(top, along(left, right, mp.mpf(1) / 2)))
        return "the formula of a median against the triangle placed in coordinates"

    prompt = f"{_triangle(a, b, c)} What is the length of the median from $A$?"
    return number(prompt, answer, verify)


def _right_altitude(rng: Rng) -> Draft:
    a, b = rng.randint(3, 24), rng.randint(3, 24)
    if a == b:
        raise Retry
    answer = sp.Integer(a * b) / sp.sqrt(a**2 + b**2)

    def verify() -> str:
        agree(answer, to_line((0, 0), (a, 0), (0, b)))
        return "the area in two ways against the distance of a point from a line"

    prompt = (
        f"The two legs of a right triangle have lengths {a} and {b}. What is the length of "
        "the altitude to the hypotenuse?"
    )
    return number(prompt, answer, verify)


def _altitude(rng: Rng) -> Draft:
    a, b, c = slanted_sides(rng, 4, 24)

    def verify() -> str:
        agree(answer, to_line(*placed(a, b, c)))
        return "twice the area over the side against the triangle placed in coordinates"

    answer = 2 * heron(a, b, c) / a
    prompt = f"{_triangle(a, b, c)} What is the length of the altitude from $A$?"
    return number(prompt, answer, verify)


def _altitude_from_points(rng: Rng) -> Draft:
    points = [(rng.randint(-9, 9), rng.randint(-9, 9)) for _ in range(3)]
    p, q, r = points
    double = abs(turned(minus(q, p), minus(r, p)))
    if double < 12:
        raise Retry
    answer = sp.Integer(double) / sp.sqrt((q[0] - r[0]) ** 2 + (q[1] - r[1]) ** 2)

    def verify() -> str:
        way = minus(r, q)
        agree(answer, extreme(lambda t: distance(p, along(q, r, t)), *_around_foot(p, q, way)))
        return "twice the area over the side against the least distance from a point of the line"

    named = joined([point(name, *found) for name, found in zip("ABC", points, strict=True)])
    prompt = (
        f"A triangle has vertices {named}. What is the length of its altitude from $A$, "
        "which is the distance from $A$ to the line $BC$?"
    )
    return number(prompt, answer, verify)


def _around_foot(p: Any, q: Any, way: Any) -> tuple[Any, Any]:
    """Return two places on a line, before and behind its point that is nearest to p."""
    nearest = mpf(Fraction(dot(minus(p, q), way), dot(way, way)))
    return nearest - mp.mpf("1.3"), nearest + mp.mpf("1.7")


def _inradius(rng: Rng) -> Draft:
    a, b, c = slanted_sides(rng, 4, 24)
    answer = 2 * heron(a, b, c) / (a + b + c)

    def verify() -> str:
        top, left, right = placed(a, b, c)
        centre = _incentre(a, b, c)
        agree(answer, centre[1])
        agree(answer, to_line(centre, top, left))
        agree(answer, to_line(centre, top, right))
        return "the area over half the perimeter against the distances of the incentre to the sides"

    prompt = f"{_triangle(a, b, c)} What is the radius of its inscribed circle?"
    return number(prompt, answer, verify)


def _circumradius(rng: Rng) -> Draft:
    a, b, c = slanted_sides(rng, 4, 24)
    answer = a * b * c / (4 * heron(a, b, c))

    def verify() -> str:
        corners = placed(a, b, c)
        agree(answer, distance(equidistant(corners), corners[0]))
        return "abc over four times the area against the point equally far from the vertices"

    prompt = f"{_triangle(a, b, c)} What is the radius of its circumscribed circle?"
    return number(prompt, answer, verify)


def _bisector(rng: Rng) -> Draft:
    a, b, c = slanted_sides(rng, 4, 24)
    if b == c:
        raise Retry
    answer = sp.sqrt(b * c * ((b + c) ** 2 - a**2)) / (b + c)

    def verify() -> str:
        top, left, right = placed(a, b, c)
        # The bisector of the angle at A goes through the end of the sum of two unit vectors.
        ahead = [mpf(left[k] - top[k]) / c + mpf(right[k] - top[k]) / b for k in range(2)]
        foot = crossing(top, (top[0] + ahead[0], top[1] + ahead[1]), left, right)
        agree(answer, distance(top, foot))
        return "the formula of the bisector against its direction in coordinates"

    prompt = (
        f"{_triangle(a, b, c)} The bisector of the angle at $A$ meets the side $BC$ at $D$. "
        "What is the length of $AD$?"
    )
    return number(prompt, answer, verify)


def _stewart(rng: Rng) -> Draft:
    a, b, c = slanted_sides(rng, 6, 24)
    first = rng.randint(1, a - 1)
    rest = a - first
    if first == rest or first * b == rest * c:
        raise Retry  # a median or a bisector has a formula of its own
    answer = sp.sqrt(sp.Rational(b**2 * first + c**2 * rest, a) - first * rest)

    def verify() -> str:
        agree(answer, distance(placed(a, b, c)[0], (first, 0)))
        return "Stewart's theorem against the triangle placed in coordinates"

    prompt = (
        f"{_triangle(a, b, c)} The point $D$ lies on the side $BC$ with $BD = {first}$. "
        "What is the length of $AD$?"
    )
    return number(prompt, answer, verify)


def _two_centres(rng: Rng) -> Draft:
    a, b, c = slanted_sides(rng, 4, 26)
    area = heron(a, b, c)
    outer, inner = a * b * c / (4 * area), 2 * area / (a + b + c)
    ortho = rng.chance(1, 3)
    if ortho:
        answer = sp.sqrt(sp.radsimp(9 * outer**2) - a**2 - b**2 - c**2)
        asked = (
            "the distance between its orthocentre (the common point of the lines of its "
            "altitudes) and the centre of its circumscribed circle"
        )
    else:
        answer = sp.sqrt(sp.radsimp(outer**2 - 2 * outer * inner))
        asked = "the distance between the centres of its inscribed and its circumscribed circle"

    def verify() -> str:
        corners = placed(a, b, c)
        centre = equidistant(corners)
        if ortho:
            # The altitude from A is upright; the one from B is at right angles to CA.
            top, _, right = corners
            other = top[0], top[0] * (right[0] - top[0]) / top[1]
            agree(answer, distance(other, centre))
            return "OH² = 9R² − (a² + b² + c²) against the two points in coordinates"
        agree(answer, distance(_incentre(a, b, c), centre))
        return "Euler's theorem OI² = R(R − 2r) against the two centres in coordinates"

    return number(f"{_triangle(a, b, c)} What is {asked}?", answer, verify)


def _to_incentre(rng: Rng) -> Draft:
    a, b, c = slanted_sides(rng, 4, 26)
    answer = sp.sqrt(sp.Rational(b * c * (b + c - a), a + b + c))

    def verify() -> str:
        agree(answer, distance(placed(a, b, c)[0], _incentre(a, b, c)))
        return "the closed formula against the incentre in coordinates"

    prompt = (
        f"{_triangle(a, b, c)} Let $I$ be the centre of its inscribed circle. What is the length "
        "of $AI$?"
    )
    return number(prompt, answer, verify)


def _area_from_medians(rng: Rng) -> Draft:
    first, second, third = sides(rng, 6, 27)
    answer = sp.Rational(4, 3) * heron(first, second, third)

    def verify() -> str:
        found = [
            mp.sqrt(2 * mpf(one) ** 2 + 2 * mpf(two) ** 2 - mpf(own) ** 2) * 2 / 3
            for own, one, two in (
                (first, second, third),
                (second, third, first),
                (third, first, second),
            )
        ]
        corners = placed(*found)
        middles = [along(corners[k - 1], corners[k - 2], mp.mpf(1) / 2) for k in range(3)]
        for corner, middle, given in zip(corners, middles, (first, second, third), strict=True):
            agree(distance(corner, middle), given)
        nearly(answer, shoelace(corners))
        return "four thirds of Heron's formula against the triangle built from its medians"

    prompt = (
        f"The three medians of a triangle have lengths {first}, {second} and {third}. "
        "What is the area of the triangle?"
    )
    return number(prompt, answer, verify)


def _area_from_altitudes(rng: Rng) -> Draft:
    if rng.chance(1, 2):
        a, b, c = rng.choice(HERONIAN)
        scale = Fraction(rng.randint(1, 6), 1) / math.gcd(a * b, b * c, c * a)
        found = [b * c * scale, a * c * scale, a * b * scale]
        if any(value.denominator > 1 for value in found) or max(found) > 80:
            raise Retry
        first, second, third = rng.shuffled([int(value) for value in found])
    else:
        first, second, third = (rng.randint(3, 20) for _ in range(3))
    inverse = [second * third, first * third, first * second]
    if not triangle_like(*inverse):
        raise Retry
    # The sides are as 1/h: with twice the area T they are T/h, and Heron's formula gives T.
    answer = sp.Integer((first * second * third) ** 2) / (4 * heron(*inverse))

    def verify() -> str:
        corners = placed(*(2 * mpf(answer) / height for height in (first, second, third)))
        nearly(answer, shoelace(corners))
        for k, height in enumerate((first, second, third)):
            agree(height, to_line(corners[k], corners[k - 1], corners[k - 2]))
        return "Heron's formula for the inverse altitudes against the triangle in coordinates"

    prompt = (
        f"The three altitudes of a triangle have lengths {first}, {second} and {third}. "
        "What is the area of the triangle?"
    )
    return number(prompt, answer, verify)


@geometry_template(SUBJECT, "triangle_measures")
def triangle_measures(rng: Rng, level: int) -> Draft:
    """Lengths and areas in a triangle that is given by its sides, vertices or other lines."""
    return drawn(
        rng,
        {
            1: (_area_from_sides, _median, _right_altitude),
            2: (_altitude, _altitude_from_points, _inradius, _circumradius, _bisector),
            3: (_stewart, _two_centres, _to_incentre, _area_from_medians, _area_from_altitudes),
        }[level],
    )


# --------------------------------------------------------------------------
# Circles and tangents
# --------------------------------------------------------------------------


def _tangent_from_point(rng: Rng) -> Draft:
    radius = rng.randint(2, 20)
    away = radius + rng.randint(1, 18)
    back = rng.chance(1, 3)
    length = sp.sqrt(away**2 - radius**2)
    if back:
        if not length.is_Integer:
            raise Retry
        prompt = (
            f"From a point $P$ outside a circle, a tangent touches the circle at $T$, and "
            f"$PT = {length}$. The distance from $P$ to the centre of the circle is {away}. "
            "What is the radius of the circle?"
        )
    else:
        prompt = (
            f"A circle has radius {radius}. The point $P$ is at distance {away} from its "
            "centre. A tangent from $P$ touches the circle at $T$. What is the length of $PT$?"
        )

    def verify() -> str:
        # T is the point at the angle whose cosine is r/d, seen from the centre.
        angle = mp.acos(mp.mpf(radius) / away)
        touch = radius * mp.cos(angle), radius * mp.sin(angle)
        agree(length, distance(touch, (away, 0)))
        agree(radius, distance(touch, (0, 0)))
        return "the theorem of Pythagoras against the point of contact in coordinates"

    return number(prompt, radius if back else length, verify)


def _chord(rng: Rng) -> Draft:
    radius = rng.randint(3, 26)
    away = rng.randint(1, radius - 1)
    half = sp.sqrt(radius**2 - away**2)
    asked = rng.choice(("chord", "distance", "radius"))
    if asked != "chord" and not half.is_Integer:
        raise Retry
    prompt, answer = {
        "chord": (
            f"A circle has radius {radius}. A chord of it lies at distance {away} from the "
            "centre. What is the length of the chord?",
            2 * half,
        ),
        "distance": (
            f"A circle has radius {radius}, and a chord of it has length {2 * half}. What is the "
            "distance from the centre of the circle to the chord?",
            away,
        ),
        "radius": (
            f"A chord of a circle has length {2 * half} and lies at distance {away} from the "
            "centre. What is the radius of the circle?",
            radius,
        ),
    }[asked]

    def verify() -> str:
        # Both ends of the chord at y = d are found as roots of the equation of the circle.
        end = root(lambda x: x**2 + mpf(away) ** 2 - mpf(radius) ** 2, 0, radius)
        agree(2 * half, distance((end, away), (-end, away)))
        agree(radius, distance((end, away), (0, 0)))
        return "the theorem of Pythagoras against the ends of the chord in coordinates"

    return number(prompt, answer, verify)


def _over_a_diameter(rng: Rng) -> Draft:
    width = rng.randint(5, 40)
    one = rng.randint(1, width - 1)
    answer = sp.sqrt(width**2 - one**2)

    def verify() -> str:
        # C is the common point of the circle and of the circle around A through C.
        found = apart((0, 0), (width, 0), one, answer)
        agree(distance(found, (mpf(width) / 2, 0)), mpf(width) / 2)
        return "the right angle over a diameter against the point placed on the circle"

    prompt = (
        f"$AB$ is a diameter of a circle and has length {width}. The point $C$ lies on the circle "
        f"with $AC = {one}$. What is the length of $BC$?"
    )
    return number(prompt, answer, verify)


def _common_tangent(rng: Rng) -> Draft:
    one, two = rng.randint(1, 15), rng.randint(1, 15)
    away = one + two + rng.randint(0, 15)
    inner = away > one + two and rng.chance(1, 2)
    if one == two and not inner:
        raise Retry
    if away == one + two:
        start = f"Two circles with radii {one} and {two} are externally tangent."
    else:
        start = f"Two circles have radii {one} and {two}, and their centres are {away} apart."
    if inner:
        kind = (
            "A common internal tangent is a line that touches both circles and has them on "
            "different sides."
        )
    else:
        kind = (
            "A common external tangent is a line that touches both circles and has them on the "
            "same side."
        )
    height = one + two if inner else one - two
    answer = sp.sqrt(away**2 - height**2)
    prompt = f"{start} {kind} What is the distance between its two points of contact?"

    def verify() -> str:
        # The radii to the points of contact have one direction, or opposite ones.
        cosine = mpf(height) / away
        sine = mp.sqrt(1 - cosine**2)
        sign = -1 if inner else 1
        first = one * cosine, one * sine
        second = away + sign * two * cosine, sign * two * sine
        agree(mpf(one), to_line((0, 0), first, second))
        agree(mpf(two), to_line((away, 0), first, second))
        agree(answer, distance(first, second))
        return "the theorem of Pythagoras against the points of contact in coordinates"

    return number(prompt, answer, verify)


def _secant(rng: Rng) -> Draft:
    near, inside = rng.randint(2, 16), rng.randint(2, 20)
    far = near + inside
    away = math.isqrt(near * far) + rng.randint(1, 8)
    start = (
        "A line through a point $P$ outside a circle meets the circle at $A$ and $B$, with $A$ "
        f"between $P$ and $B$. $PA = {near}$ and $AB = {inside}$."
    )
    radius = sp.sqrt(away**2 - near * far)
    # The centre is at the height h above the line, and its foot halves the chord.
    height = away**2 - mpf(near + Fraction(inside, 2)) ** 2
    by_centre = rng.chance(1, 2)
    if by_centre and height < 1:
        raise Retry  # the point and the centre are nearer than the middle of the chord
    if by_centre:
        prompt = (
            f"{start} The distance from $P$ to the centre of the circle is {away}. What is the "
            "radius of the circle?"
        )
    else:
        prompt = (
            f"{start} A tangent from $P$ touches the circle at $T$. What is the length of $PT$?"
        )

    def verify() -> str:
        middle = mpf(near) + mpf(inside) / 2
        up = mp.sqrt(mpf(away) ** 2 - middle**2) if by_centre else mp.mpf(3)
        around_ = distance((middle, up), (near, 0))
        if by_centre:
            agree(radius, around_)
        else:
            agree(sp.sqrt(near * far), mp.sqrt(distance((middle, up), (0, 0)) ** 2 - around_**2))
        return "the power of the point against the circle placed in coordinates"

    return number(prompt, radius if by_centre else sp.sqrt(near * far), verify)


def _common_chord(rng: Rng) -> Draft:
    away, two, one = sides(rng, 4, 25)
    if away**2 + min(one, two) ** 2 <= max(one, two) ** 2:
        raise Retry  # the centres lie on both sides of the chord
    answer = 4 * heron(away, one, two) / away

    def verify() -> str:
        up, down = (apart((0, 0), (away, 0), one, two, side) for side in (1, -1))
        agree(answer, distance(up, down))
        return "twice an altitude of a triangle against the two common points in coordinates"

    prompt = (
        f"Two circles have radii {one} and {two}, and their centres are {away} apart. The circles "
        "meet at two points. What is the length of their common chord?"
    )
    return number(prompt, answer, verify)


def _on_a_line(rng: Rng) -> Draft:
    scale = rng.randint(1, 8)
    if rng.chance(2, 3):
        one, two = scale * rng.randint(1, 6) ** 2, scale * rng.randint(1, 6) ** 2
    else:
        one, two = rng.randint(1, 30), rng.randint(1, 30)
    if one == two or max(one, two) > 80:
        raise Retry
    answer = sp.Integer(one * two) / (one + two + 2 * sp.sqrt(one * two))

    def verify() -> str:
        # The line is the first axis; the centres lie above it.
        centres = (0, mpf(one)), (2 * mp.sqrt(one * two), mpf(two))
        third = mpf(answer)
        across = root(lambda x: distance((x, third), centres[0]) - one - third, 0, centres[1][0])
        agree(distance((across, third), centres[1]), two + third)
        agree(distance(*centres), one + two)
        return "1/√r = 1/√a + 1/√b against the three circles placed in coordinates"

    prompt = (
        f"Two circles with radii {one} and {two} are externally tangent to each other, and they "
        "touch a line on the same side of it. A third circle lies in the region that is bounded "
        "by the line and the two circles. It touches the line and is externally tangent to both "
        "circles. What is the radius of the third circle?"
    )
    return number(prompt, answer, verify)


def _in_a_circle(rng: Rng) -> Draft:
    one, two = rng.randint(1, 20), rng.randint(1, 20)
    if one == two:
        raise Retry
    whole = one + two
    answer = sp.Rational(one * two * whole, one**2 + one * two + two**2)

    def verify() -> str:
        third = mpf(answer)
        centres = (0, 0), (-two, 0), (one, 0)  # of the large circle and of the two given ones
        found = apart(centres[1], centres[2], one + third, two + third)
        agree(distance(found, centres[0]), whole - third)
        return "Descartes' theorem for four circles against the centres in coordinates"

    prompt = (
        f"Two circles with radii {one} and {two} are externally tangent to each other, and both "
        f"are internally tangent to a circle of radius {whole}. A fourth circle is internally "
        f"tangent to the circle of radius {whole} and externally tangent to both smaller circles. "
        "What is the radius of the fourth circle?"
    )
    return number(prompt, answer, verify)


def _three_circles(rng: Rng) -> Draft:
    if rng.chance(1, 3):
        one = two = rng.randint(1, 9)
        three = rng.randint(1, 12)
    else:
        one, two, three = (rng.randint(1, 15) for _ in range(3))
    outside = rng.chance(1, 3)
    pairs = one * two + two * three + three * one
    twice = 2 * sp.sqrt(one * two * three * (one + two + three))
    if outside:
        if not mpf(twice - pairs) > mpf(pairs) / 10:
            raise Retry  # no circle, or a very large one, goes around the three
        answer = one * two * three / (twice - pairs)
        asked = (
            "A fourth circle encloses the three circles, and each of them is internally tangent "
            "to it."
        )
    else:
        answer = one * two * three / (pairs + twice)
        asked = (
            "A fourth circle lies in the region enclosed between the three circles and is "
            "externally tangent to each of them."
        )

    def verify() -> str:
        corners = placed(two + three, three + one, one + two)
        fourth = mpf(answer)
        far = [abs(fourth - own) if outside else fourth + own for own in (one, two, three)]
        found = equidistant(corners, far)
        for corner, wanted in zip(corners, far, strict=True):
            agree(distance(found, corner), wanted)
        return "Descartes' theorem for four circles against the centres in coordinates"

    prompt = (
        f"Three circles with radii {one}, {two} and {three} are externally tangent to one another. "
        f"{asked} What is the radius of the fourth circle?"
    )
    return number(prompt, answer, verify)


def _in_a_corner(rng: Rng) -> Draft:
    kind = rng.choice(("angle", "angle", "square"))
    side, radius = rng.randint(4, 30), rng.randint(2, 30)
    if kind == "square":
        # With the side as its radius, the circle would touch BC and CD: an angle of 90 degrees.
        radius = rng.randint((side + 1) // 2, 5 * side // 4)
        if radius == side:
            raise Retry
        answer = 2 * side + radius - (side + radius) * sp.sqrt(2)
        prompt = (
            f"The square $ABCD$ has side {side}. A circle inside the square touches the sides "
            f"$BC$ and $CD$ and is externally tangent to the circle with centre $A$ and radius "
            f"{radius}. What is the radius of the circle inside the square?"
        )
    else:
        angle = rng.choice((60, 90, 120))
        sine = sp.sin(sp.pi * angle / 360)
        answer = radius * sp.radsimp((1 - sine) / (1 + sine))
        prompt = (
            f"A circle of radius {radius} touches both sides of an angle of {angle}°. A smaller "
            "circle also touches both sides of the angle and is externally tangent to the first "
            "circle. What is the radius of the smaller circle?"
        )

    def verify() -> str:
        small = mpf(answer)
        if kind == "square":
            agree(distance((0, 0), (side - small, side - small)), radius + small)
            if not 0 < small <= mpf(side) / 2:
                raise VerificationError("the circle does not lie inside the square")
        else:
            # One side of the angle is the first axis; both centres lie on the bisector.
            half = mp.pi * angle / 360
            large, little = ((own / mp.tan(half), own) for own in (radius, small))
            agree(distance(large, little), radius + small)
            other = (mp.cos(2 * half), mp.sin(2 * half))
            agree(to_line(little, (0, 0), other), small)
        return "the distances along the bisector against the circles placed in coordinates"

    return number(prompt, answer, verify)


@geometry_template(SUBJECT, "circles_and_tangents")
def circles_and_tangents(rng: Rng, level: int) -> Draft:
    """Tangents, chords and circles that touch lines and other circles."""
    return drawn(
        rng,
        {
            1: (_tangent_from_point, _chord, _over_a_diameter),
            2: (_common_tangent, _secant, _common_chord),
            3: (_on_a_line, _in_a_circle, _three_circles, _in_a_corner),
        }[level],
    )


# --------------------------------------------------------------------------
# Figures given by coordinates
# --------------------------------------------------------------------------


def _polygon(rng: Rng, count: int, size: int) -> list[tuple[int, int]]:
    """Draw a polygon whose sides do not cross, with corners at every vertex."""
    points = [(rng.randint(-size, size), rng.randint(-size, size)) for _ in range(count)]
    middle = sum(p[0] for p in points), sum(p[1] for p in points)
    arms = [(count * p[0] - middle[0], count * p[1] - middle[1]) for p in points]
    if any(arm == (0, 0) for arm in arms):
        raise Retry
    order = sorted(range(count), key=lambda k: _bearing(arms[k]))
    points = [points[k] for k in order]
    for k in range(count):
        # The way around turns to the left as seen from the middle, by less than half a turn.
        one, two = arms[order[k - 1]], arms[order[k]]
        if turned(one, two) <= 0:
            raise Retry
        before, here, after = points[k - 2], points[k - 1], points[k]
        if turned(minus(here, before), minus(after, here)) == 0:
            raise Retry
    first = rng.below(count)
    points = points[first:] + points[:first]
    return points if rng.chance(1, 2) else points[::-1]


def _bearing(arm: tuple[int, int]) -> tuple[int, int, Fraction]:
    """Return a key that puts directions in order around a point, in exact fractions."""
    across, up = arm
    below = up < 0 or (up == 0 and across < 0)
    return int(below), int(up != 0), Fraction(-across, up) if up else Fraction(0)


def _inside_count(points: list[tuple[int, int]]) -> tuple[int, int]:
    """Return how many points with whole coordinates lie inside a polygon, and on its border."""
    border = sum(
        math.gcd(points[k][0] - points[k - 1][0], points[k][1] - points[k - 1][1])
        for k in range(len(points))
    )
    inside = 0
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    for x in range(min(xs), max(xs) + 1):
        for y in range(min(ys), max(ys) + 1):
            left, on_border = 0, False
            for k in range(len(points)):
                p, q = points[k - 1], points[k]
                side = turned(minus(q, p), (x - p[0], y - p[1]))
                if (
                    side == 0
                    and min(p[0], q[0]) <= x <= max(p[0], q[0])
                    and min(p[1], q[1]) <= y <= max(p[1], q[1])
                ):
                    on_border = True
                    break
                # A ray to the right crosses the side.
                if (p[1] > y) != (q[1] > y) and (side > 0) == (q[1] > p[1]):
                    left += 1
            inside += not on_border and left % 2 == 1
    return inside, border


def _area_of_polygon(rng: Rng, count: int, size: int) -> Draft:
    points = _polygon(rng, count, size)
    answer = shoelace([(Fraction(p[0]), Fraction(p[1])) for p in points])
    if answer < 6:
        raise Retry

    def verify() -> str:
        inside, border = _inside_count(points)
        same(exact(answer), exact(inside + Fraction(border, 2) - 1))
        return "the shoelace formula against Pick's theorem, with the lattice points counted"

    names = "ABCDEF"[:count]
    kind = {3: "triangle", 4: "quadrilateral", 5: "pentagon", 6: "hexagon"}[count]
    listed = joined([point(name, *found) for name, found in zip(names, points, strict=True)])
    prompt = f"What is the area of the {kind} ${names}$ with vertices {listed}"
    prompt += "?" if count == 3 else ", joined in this order?"
    return number(prompt, exact(answer), verify)


def _small_polygon(rng: Rng) -> Draft:
    return _area_of_polygon(rng, rng.choice((3, 4)), 9)


def _large_polygon(rng: Rng) -> Draft:
    return _area_of_polygon(rng, rng.choice((5, 6)), 9)


def _line(rng: Rng, size: int = 9) -> tuple[int, int, int]:
    """Draw a line a x + b y = c with no common factor and neither a nor b zero."""
    a, b, c = rng.randint(1, size), rng.nonzero(-size, size), rng.randint(-20, 20)
    if math.gcd(a, b) > 1:
        raise Retry
    return a, b, c


def _point_and_line(rng: Rng) -> Draft:
    a, b, c = rng.choice(((3, 4, 0), (4, -3, 0), (5, 12, 0), (8, -15, 0), _line(rng)))
    c = c or rng.randint(-20, 20)
    x, y = rng.randint(-9, 9), rng.randint(-9, 9)
    answer = sp.Abs(a * x + b * y - c) / sp.sqrt(a**2 + b**2)

    def verify() -> str:
        # A point of the line and its direction; the foot of the perpendicular is solved for.
        foot = mp.lu_solve(mp.matrix([[a, b], [-b, a]]), mp.matrix([c, a * y - b * x]))
        agree(answer, distance((x, y), tuple(foot)))
        return "the formula of the distance against the foot of the perpendicular"

    prompt = (
        f"What is the distance from the point {point('P', x, y)} to the line "
        f"${linear((a, b), 'xy')} = {c}$?"
    )
    return number(prompt, answer, verify)


def _circle_through_points(rng: Rng) -> Draft:
    points = [(rng.randint(-9, 9), rng.randint(-9, 9)) for _ in range(3)]
    p, q, r = points
    double = abs(turned(minus(q, p), minus(r, p)))
    if double < 8:
        raise Retry
    squares = [
        (one[0] - two[0]) ** 2 + (one[1] - two[1]) ** 2 for one, two in ((p, q), (q, r), (r, p))
    ]
    answer = sp.sqrt(math.prod(squares)) / (2 * double)

    def verify() -> str:
        centre = equidistant(points)
        for found in points:
            agree(answer, distance(centre, found))
        return "abc over four times the area against the centre of the circle in coordinates"

    listed = joined([point(name, *found) for name, found in zip("ABC", points, strict=True)])
    prompt = f"What is the radius of the circle through the points {listed}?"
    return number(prompt, answer, verify)


def _three_lines(rng: Rng) -> Draft:
    lines = [_line(rng, 4) for _ in range(3)]
    corners = []
    for k in range(3):
        (a, b, c), (d, e, f) = lines[k - 1], lines[k]
        below = a * e - b * d
        if below == 0:
            raise Retry
        corners.append((Fraction(c * e - b * f, below), Fraction(a * f - c * d, below)))
    answer = shoelace(corners)
    if not 1 <= answer <= 400 or answer.denominator > 60:
        raise Retry
    if any(abs(value) > 30 for corner in corners for value in corner):
        raise Retry

    def verify() -> str:
        rows = sp.Matrix(lines)
        below = math.prod(
            lines[k - 1][0] * lines[k][1] - lines[k - 1][1] * lines[k][0] for k in range(3)
        )
        same(exact(answer), sp.Rational(rows.det() ** 2, 2 * abs(below)))
        return "the vertices of the triangle against the formula with the determinant of the lines"

    listed = joined([f"${linear((a, b), 'xy')} = {c}$" for a, b, c in lines])
    prompt = f"What is the area of the triangle that is bounded by the lines {listed}?"
    return number(prompt, exact(answer), verify)


def _mirror(rng: Rng) -> Draft:
    a, b, c = rng.choice(((1, 1, 0), (1, -1, 0), (1, 2, 0), (2, -1, 0), (0, 1, 0), (1, 0, 0)))
    c = rng.randint(-8, 8)
    one = rng.randint(-9, 9), rng.randint(-9, 9)
    two = rng.randint(-9, 9), rng.randint(-9, 9)
    heights = [a * p[0] + b * p[1] - c for p in (one, two)]
    if heights[0] * heights[1] <= 0 or heights[0] == heights[1]:
        raise Retry  # the points lie on one side of the line, not equally far from it
    size = a**2 + b**2
    apart_ = (one[0] - two[0]) ** 2 + (one[1] - two[1]) ** 2
    if (a * (one[1] - two[1]) - b * (one[0] - two[0])) == 0:
        raise Retry  # both on one perpendicular: the path goes to the line and back
    answer = sp.sqrt(sp.Rational(4 * heights[0] * heights[1], size) + apart_)

    def verify() -> str:
        # Points of the line, by their distance from the foot of a perpendicular.
        start = [mpf(c) * a / size, mpf(c) * b / size]

        def length(t: Any) -> Any:
            place = start[0] - t * b, start[1] + t * a
            return distance(one, place) + distance(place, two)

        agree(answer, extreme(length, -60, 70), 1e-22)
        return "the reflection of a point in the line against the least length found numerically"

    line = f"{linear((a, b), 'xy')} = {c}"
    prompt = (
        f"The points {point('A', *one)} and {point('B', *two)} lie on the same side of the line "
        f"${line}$. The point $P$ moves along this line. What is the least value of $AP + PB$?"
    )
    return number(prompt, answer, verify)


def _two_mirrors(rng: Rng) -> Draft:
    (a, b), (c, d) = ((rng.randint(1, 12), rng.randint(1, 12)) for _ in range(2))
    if a * d <= c * b or (a, b) == (c, d):
        raise Retry  # the shortest path must meet the x-axis and then the y-axis
    answer = sp.sqrt((a + c) ** 2 + (b + d) ** 2)

    def verify() -> str:
        def from_floor(x: Any) -> Any:
            return distance((a, b), (x, 0)) + extreme(
                lambda y: distance((x, 0), (0, y)) + distance((0, y), (c, d)), -40, 41
            )

        with mp.workdps(26):
            agree(answer, extreme(from_floor, -30, 41), 1e-16)
        return "two reflections against the least length found numerically"

    prompt = (
        f"A path starts at {point('A', a, b)}, goes to a point on the $x$-axis, from there to a "
        f"point on the $y$-axis, and from there to {point('B', c, d)}. What is the least possible "
        "length of such a path?"
    )
    return number(prompt, answer, verify)


def _slice(polygon: list[Pair], x: Fraction) -> tuple[Fraction, Fraction]:
    """Return the lowest and the highest point of a convex polygon at a place x that it covers."""
    found = []
    for k in range(len(polygon)):
        (a, b), (c, d) = polygon[k - 1], polygon[k]
        if a == c == x:
            found += [b, d]
        elif a != c and min(a, c) <= x <= max(a, c):
            found.append(b + (d - b) * (x - a) / (c - a))
    return min(found), max(found)


def _overlap(rng: Rng) -> Draft:
    left, low = rng.randint(-5, 2), rng.randint(-5, 2)
    right, high = left + rng.randint(4, 9), low + rng.randint(4, 9)
    corners = [(rng.randint(-9, 9), rng.randint(-9, 9)) for _ in range(3)]
    double = turned(minus(corners[1], corners[0]), minus(corners[2], corners[0]))
    if abs(double) < 30:
        raise Retry
    corners = corners if double > 0 else corners[::-1]
    triangle = [(Fraction(x), Fraction(y)) for x, y in corners]
    box = [(Fraction(x), Fraction(y)) for x, y in ((left, low), (right, low), (right, high))]
    box.append((Fraction(left), Fraction(high)))
    part = box
    for k in range(3):
        (a, b), (c, d) = triangle[k - 1], triangle[k]
        part = clipped(part, b - d, c - a, a * d - b * c)
    if len(set(part)) < 5:
        raise Retry  # the common part has at least five sides
    answer = shoelace(part)
    if answer < 4 or answer.denominator > 120:
        raise Retry

    def verify() -> str:
        # The height of the common part above each x is a broken line: a sum of trapezoids.
        places = {x for x, _ in triangle + box}
        for k in range(3):
            for m in range(4):
                p, q, r, s = triangle[k - 1], triangle[k], box[m - 1], box[m]
                if turned(minus(q, p), minus(s, r)):
                    places.add(crossing(p, q, r, s)[0])
        start = max(min(x for x, _ in triangle), Fraction(left))
        end = min(max(x for x, _ in triangle), Fraction(right))
        steps = sorted({x for x in places if start <= x <= end} | {start, end})
        heights = []
        for x in steps:
            (one, two), (three, four) = _slice(triangle, x), _slice(box, x)
            heights.append(max(Fraction(0), min(two, four) - max(one, three)))
        total = sum(
            (steps[k + 1] - steps[k]) * (heights[k] + heights[k + 1]) / 2
            for k in range(len(steps) - 1)
        )
        same(exact(answer), exact(total))
        return "the common polygon, cut out side by side, against a sum of upright strips"

    names = joined([point(name, *found) for name, found in zip("ABC", corners, strict=True)])
    prompt = (
        f"The triangle $ABC$ has vertices {names}. The rectangle $R$ is the set of the points "
        f"$(x, y)$ with ${left} \\le x \\le {right}$ and ${low} \\le y \\le {high}$. What is the "
        "area of the region that the triangle and the rectangle have in common?"
    )
    return number(prompt, exact(answer), verify)


@geometry_template(SUBJECT, "coordinate_figures")
def coordinate_figures(rng: Rng, level: int) -> Draft:
    """Areas, distances and shortest paths of figures that are given by coordinates."""
    return drawn(
        rng,
        {
            1: (_small_polygon, _point_and_line),
            2: (_large_polygon, _circle_through_points, _three_lines),
            3: (_mirror, _two_mirrors, _overlap),
        }[level],
    )


# --------------------------------------------------------------------------
# Quadrilaterals and regular polygons
# --------------------------------------------------------------------------

#: Regular polygons by their number of sides: with an article, and as a word of its own.
_POLYGONS = {
    3: ("an equilateral triangle", "triangle"),
    4: ("a square", "square"),
    6: ("a regular hexagon", "hexagon"),
    8: ("a regular octagon", "octagon"),
    12: ("a regular polygon with 12 sides", "polygon"),
}


def _regular(rng: Rng) -> Draft:
    count = rng.choice((3, 4, 6, 8, 12))
    size = rng.randint(2, 20)
    half = sp.pi / count
    given, asked = rng.sample(("side", "outer", "inner", "area"), 2)
    if given == "area" or (count == 4 and {given, asked} != {"side", "outer"}):
        raise Retry
    if count == 6 and {given, asked} == {"side", "outer"}:
        raise Retry  # they are equal
    outer = {
        "side": size / (2 * sp.sin(half)),
        "outer": sp.Integer(size),
        "inner": size / sp.cos(half),
    }[given]
    answer = {
        "side": 2 * outer * sp.sin(half),
        "outer": outer,
        "inner": outer * sp.cos(half),
        "area": count * outer**2 * sp.sin(2 * half) / 2,
    }[asked]
    words = {
        "side": "side",
        "outer": "the radius of its circumscribed circle",
        "inner": "the radius of its inscribed circle",
        "area": "the area",
    }
    name, word = _POLYGONS[count]
    if given == "side":
        start = f"The side of {name} is {size}."
    elif given == "outer":
        start = f"The circumscribed circle of {name} has radius {size}."
    else:
        start = f"The inscribed circle of {name} has radius {size}."
    question = {
        "side": f"What is the length of a side of the {word}?",
        "area": f"What is the area of the {word}?",
    }.get(asked, f"What is {words[asked]}?")

    def verify() -> str:
        corners = flat(count, outer)
        middle = along(corners[0], corners[1], mp.mpf(1) / 2)
        found = {
            "side": distance(corners[0], corners[1]),
            "outer": distance(corners[0], (0, 0)),
            "inner": distance(middle, (0, 0)),
            "area": shoelace(corners),
        }
        agree(size, found[given])
        nearly(answer, found[asked])
        return "exact sines and cosines against the polygon placed in coordinates"

    return number(f"{start} {question}", answer, verify)


def _rhombus(rng: Rng) -> Draft:
    one, two = 2 * rng.randint(2, 20), 2 * rng.randint(2, 20)
    if one == two:
        raise Retry
    side = sp.sqrt(one**2 + two**2) / 2
    height = rng.chance(1, 2)
    answer = sp.Rational(one * two, 2) / side if height else side
    asked = "distance between two opposite sides" if height else "length of a side"

    def verify() -> str:
        a, b, c, d = (one / 2, 0), (0, two / 2), (-one / 2, 0), (0, -two / 2)
        agree(answer, to_line(a, c, d) if height else distance(a, b))
        return "the theorem of Pythagoras against the rhombus placed in coordinates"

    prompt = f"The diagonals of a rhombus have lengths {one} and {two}. What is the {asked}?"
    return number(prompt, answer, verify)


def _isosceles_trapezoid(rng: Rng) -> Draft:
    short, step, leg = rng.randint(2, 15), rng.randint(1, 10), rng.randint(3, 20)
    long = short + 2 * step
    if leg <= step:
        raise Retry
    height = sp.sqrt(leg**2 - step**2)
    asked = rng.choice(("area", "diagonal"))
    answer = {
        "area": (short + step) * height,
        "diagonal": sp.sqrt(height**2 + (short + step) ** 2),
    }[asked]

    def verify() -> str:
        a, b = (mp.mpf(0), mp.mpf(0)), (mp.mpf(long), mp.mpf(0))
        up = mp.sqrt(mpf(leg) ** 2 - mpf(step) ** 2)
        c, d = (mp.mpf(long - step), up), (mp.mpf(step), up)
        agree(distance(c, d), short)
        nearly(answer, shoelace([a, b, c, d]) if asked == "area" else distance(a, c))
        return "the formula with the height against the trapezoid placed in coordinates"

    prompt = (
        f"The parallel sides of an isosceles trapezoid have lengths {long} and {short}, and "
        f"each of its two other sides has length {leg}. What is the "
        + ("area of the trapezoid?" if asked == "area" else "length of a diagonal?")
    )
    return number(prompt, answer, verify)


def _trapezoid(rng: Rng) -> Draft:
    base, one, two = sides(rng, 3, 20)
    short = rng.randint(2, 18)
    long = short + base
    answer = heron(base, one, two) * (long + short) / base

    def verify() -> str:
        # A parallel to one leg cuts off a triangle; here the four vertices are placed.
        d = apart((0, 0), (base, 0), one, two)
        corners = [(mp.mpf(0), mp.mpf(0)), (mp.mpf(long), mp.mpf(0)), (d[0] + short, d[1]), d]
        agree(distance(corners[1], corners[2]), two)
        nearly(answer, shoelace(corners))
        return "the triangle cut off by a parallel against the trapezoid in coordinates"

    prompt = (
        f"In the trapezoid $ABCD$ the sides $AB$ and $CD$ are parallel. $AB = {long}$, "
        f"$BC = {two}$, $CD = {short}$ and $DA = {one}$. What is the area of the trapezoid?"
    )
    return number(prompt, answer, verify)


def _parallelogram(rng: Rng) -> Draft:
    diagonal, one, two = sides(rng, 4, 22)
    if one == two or has_right_angle(diagonal, one, two):
        raise Retry  # a rhombus or a rectangle, or half of it is a right triangle
    answer = sp.sqrt(2 * one**2 + 2 * two**2 - diagonal**2)

    def verify() -> str:
        # With AB on the first axis and BD given, D is found and then C.
        d = apart((0, 0), (one, 0), two, diagonal)
        agree(answer, distance((0, 0), (d[0] + one, d[1])))
        return "the parallelogram law against the parallelogram placed in coordinates"

    prompt = (
        f"In the parallelogram $ABCD$, $AB = {one}$, $AD = {two}$ and the diagonal $BD$ has "
        f"length {diagonal}. What is the length of the diagonal $AC$?"
    )
    return number(prompt, answer, verify)


def _right_corner(rng: Rng) -> Draft:
    one, two, across = rng.choice((
        (3, 4, 5),
        (6, 8, 10),
        (5, 12, 13),
        (9, 12, 15),
        (8, 15, 17),
        (12, 16, 20),
        (7, 24, 25),
        (15, 20, 25),
    ))
    one, two = (one, two) if rng.chance(1, 2) else (two, one)
    known = [found for found in HERONIAN if across in found]
    if rng.chance(1, 2) and known:
        rest = list(rng.choice(known))
        rest.remove(across)
        three, four = rng.shuffled(rest)
    else:
        three, four = rng.randint(3, 26), rng.randint(3, 26)
    if not triangle_like(across, three, four):
        raise Retry
    c, b, a = (two, 0), (0, 0), (0, one)
    d = apart(a, c, four, three)
    corners = [a, b, c, d]
    for k in range(4):
        before, here, after = corners[k - 2], corners[k - 1], corners[k]
        if turned(minus(here, before), minus(after, here)) < 1:
            raise Retry  # the quadrilateral must be convex
    answer = sp.Rational(one * two, 2) + heron(across, three, four)

    def verify() -> str:
        fourth = apart(a, c, four, three)
        nearly(answer, shoelace([a, b, c, fourth]))
        return "two triangles with a common side against the quadrilateral in coordinates"

    prompt = (
        f"The convex quadrilateral $ABCD$ has a right angle at $B$. $AB = {one}$, $BC = {two}$, "
        f"$CD = {three}$ and $DA = {four}$. What is the area of the quadrilateral?"
    )
    return number(prompt, answer, verify)


def _halving_segment(rng: Rng) -> Draft:
    short, long = rng.randint(1, 20), rng.randint(2, 40)
    if long - short < 2:
        raise Retry
    through = rng.chance(1, 2)
    answer = (
        sp.Rational(2 * short * long, short + long)
        if through
        else sp.sqrt(sp.Rational(short**2 + long**2, 2))
    )
    start = f"The parallel sides of a trapezoid have lengths {long} and {short}."
    if through:
        prompt = (
            f"{start} A line parallel to them goes through the point where the diagonals meet. "
            "What is the length of the part of this line that lies inside the trapezoid?"
        )
    else:
        prompt = (
            f"{start} A segment parallel to them, with its ends on the two other sides, divides "
            "the trapezoid into two parts of equal area. What is the length of this segment?"
        )

    def verify() -> str:
        # Some trapezoid with these sides: the length at the height t falls evenly.
        a, b, c, d = (0, 0), (long, 0), (short + 3, 7), (3, 7)

        def width(up: Any) -> Any:
            return long - (long - short) * up / 7

        if through:
            place = crossing(*(tuple(map(mpf, corner)) for corner in (a, c, b, d)))
            agree(answer, width(place[1]))
            return "the harmonic mean against a trapezoid with these sides in coordinates"
        half = root(lambda up: up * (long + width(up)) / 2 - mp.mpf(7) * (long + short) / 4, 0, 7)
        agree(answer, width(half))
        return "the quadratic mean against the height that halves a trapezoid with these sides"

    return number(prompt, answer, verify)


def _three_vertices(rng: Rng) -> Draft:
    count = rng.choice((6, 8, 12))
    size = rng.randint(1, 14)
    places = sorted(rng.sample(range(2, count + 1), 2))
    arcs = [places[0] - 1, places[1] - places[0], count + 1 - places[1]]
    sine = [sp.sin(sp.pi * arc / count) for arc in arcs]
    answer = 2 * size**2 * sine[0] * sine[1] * sine[2]

    def verify() -> str:
        corners = flat(count, size)
        nearly(answer, shoelace([corners[0], corners[places[0] - 1], corners[places[1] - 1]]))
        return "2R² sin α sin β sin γ against the shoelace formula"

    name = f"$A_1A_{{{places[0]}}}A_{{{places[1]}}}$"
    prompt = (
        f"The regular polygon with {count} sides and vertices $A_1$, $A_2$, up to "
        f"$A_{{{count}}}$, in order, is inscribed in a circle of radius {size}. What is the area "
        f"of the triangle {name}?"
    )
    return number(prompt, answer, verify)


def _cyclic(rng: Rng) -> Draft:
    a, b, c, d = (rng.randint(2, 20) for _ in range(4))
    if 10 * max(a, b, c, d) > 8 * (a + b + c + d - max(a, b, c, d)):
        raise Retry
    if a == b == c == d or (a == c and b == d):
        raise Retry  # a rectangle
    half = sp.Rational(a + b + c + d, 2)
    area = sp.sqrt((half - a) * (half - b) * (half - c) * (half - d))
    first, second, third = a * b + c * d, a * c + b * d, a * d + b * c
    asked = rng.choice(("area", "diagonal", "radius"))
    question, answer, name = {
        "area": ("What is the area of the quadrilateral?", area, "Brahmagupta's formula"),
        "diagonal": (
            "What is the length of the diagonal $AC$?",
            sp.sqrt(sp.Rational(second * third, first)),
            "Ptolemy's theorem with the ratio of the diagonals",
        ),
        "radius": (
            "What is the radius of the circle?",
            sp.sqrt(first * second * third) / (4 * area),
            "Parameshvara's formula",
        ),
    }[asked]

    def verify() -> str:
        # The angle at B is the one for which the angle at D completes it to 180 degrees.
        def gap(cosine: Any) -> Any:
            return a**2 + b**2 - 2 * a * b * cosine - (c**2 + d**2 + 2 * c * d * cosine)

        cosine = root(gap, -1, 1)
        across = mp.sqrt(a**2 + b**2 - 2 * a * b * cosine)
        start, end = (mp.mpf(0), mp.mpf(0)), (across, mp.mpf(0))
        up, down = apart(start, end, a, b), apart(start, end, d, c, -1)
        centre = equidistant([start, up, end])
        agree(distance(centre, down), distance(centre, start))
        found = {
            "area": lambda: shoelace([start, up, end, down]),
            "diagonal": lambda: across,
            "radius": lambda: distance(centre, start),
        }[asked]()
        nearly(answer, found)
        return f"{name} against the quadrilateral placed on its circle in coordinates"

    prompt = (
        f"The convex quadrilateral $ABCD$ is inscribed in a circle. $AB = {a}$, $BC = {b}$, "
        f"$CD = {c}$ and $DA = {d}$. {question}"
    )
    return number(prompt, answer, verify)


def _on_a_diameter(rng: Rng) -> Draft:
    side, last = rng.randint(1, 24), rng.randint(1, 30)
    if side == last:
        raise Retry
    answer = (last + sp.sqrt(last**2 + 8 * side**2)) / 2

    def verify() -> str:
        # Three chords fill a half circle: the half angles over them add up to 90 degrees.
        found = root(
            lambda width: 2 * mp.asin(side / width) + mp.asin(last / width) - mp.pi / 2,
            max(side, last),
            2 * side + last,
        )
        agree(answer, found)
        return "a quadratic equation against the sum of the angles over the three chords"

    prompt = (
        "The convex quadrilateral $ABCD$ is inscribed in a circle, and its side $AD$ is a "
        f"diameter of the circle. $AB = BC = {side}$ and $CD = {last}$. What is the length of $AD$?"
    )
    return number(prompt, answer, verify)


def _point_in_equilateral(rng: Rng) -> Draft:
    p, q, r = sides(rng, 3, 20)
    core = heron(p, q, r)
    answer = _ROOT3 * (p**2 + q**2 + r**2) / 8 + sp.Rational(3, 2) * core

    def place() -> tuple[Any, Any, Any, Any]:
        side = mp.sqrt(4 * mpf(answer) / mp.sqrt(3))
        a, b = (mp.mpf(0), mp.mpf(0)), (side, mp.mpf(0))
        return a, b, apart(a, b, side, side), apart(a, b, p, q)

    a, b, c, inside = place()
    if abs(distance(c, inside) - r) > mp.mpf(10) ** -6:
        raise Retry  # below AB lies another point with these distances, outside the triangle
    corners = (a, b), (b, c), (c, a)
    if any(turned(minus(two, one), minus(inside, one)) < 1 for one, two in corners):
        raise Retry

    def verify() -> str:
        *_, top, found = place()
        agree(distance(top, found), r)
        return "a rotation by 60 degrees against the triangle and the point in coordinates"

    prompt = (
        f"A point $P$ inside the equilateral triangle $ABC$ has distances $PA = {p}$, "
        f"$PB = {q}$ and $PC = {r}$ from the vertices. What is the area of the "
        "triangle $ABC$?"
    )
    return number(prompt, answer, verify)


@geometry_template(SUBJECT, "quadrilaterals_and_polygons")
def quadrilaterals_and_polygons(rng: Rng, level: int) -> Draft:
    """Regular polygons, trapezoids, parallelograms and quadrilaterals inscribed in a circle."""
    return drawn(
        rng,
        {
            1: (_regular, _rhombus, _isosceles_trapezoid),
            2: (_trapezoid, _parallelogram, _right_corner, _halving_segment, _three_vertices),
            3: (_cyclic, _cyclic, _on_a_diameter, _point_in_equilateral),
        }[level],
    )


# --------------------------------------------------------------------------
# Similar triangles and ratios
# --------------------------------------------------------------------------

#: A triangle in which ratios and areas are measured: any other would give the same.
_SAMPLE = ((Fraction(1), Fraction(9)), (Fraction(-3), Fraction(-2)), (Fraction(8), Fraction(1)))


def _parallel_segment(rng: Rng) -> Draft:
    near, rest, base = rng.randint(2, 15), rng.randint(2, 15), rng.randint(4, 40)
    answer = sp.Rational(near * base, near + rest)
    back = rng.chance(1, 2)
    start = (
        "In triangle $ABC$ the point $D$ lies on the side $AB$ and the point $E$ on the side "
        f"$AC$, and $DE$ is parallel to $BC$. $AD = {near}$, $DB = {rest}$ and "
    )
    if back:
        answer = sp.Rational(base * (near + rest), near)
        prompt = f"{start}$DE = {base}$. What is the length of $BC$?"
    else:
        prompt = f"{start}$BC = {base}$. What is the length of $DE$?"

    def verify() -> str:
        top, left, right = _SAMPLE
        share = Fraction(near, near + rest)
        d, e = along(top, left, share), along(top, right, share)
        ratio = distance(d, e) / distance(left, right)
        agree(answer, base / ratio if back else base * ratio)
        return "the ratio of similar triangles against distances in coordinates"

    return number(prompt, answer, verify)


def _bisector_foot(rng: Rng) -> Draft:
    a, b, c = sides(rng, 4, 24)
    if b == c:
        raise Retry
    answer = sp.Rational(a * c, b + c)

    def verify() -> str:
        # The foot is the point of BC that is equally far from the lines AB and AC.
        top, left, right = placed(a, b, c)
        found = root(
            lambda t: to_line((t, mp.mpf(0)), top, left) - to_line((t, mp.mpf(0)), top, right), 0, a
        )
        agree(answer, found)
        return "the theorem of the bisector against the point equally far from two sides"

    prompt = (
        f"{_triangle(a, b, c)} The bisector of the angle at $A$ meets the side $BC$ at $D$. "
        "What is the length of $BD$?"
    )
    return number(prompt, answer, verify)


def _chords(rng: Rng, total: bool) -> Draft:
    one, two, three = (rng.randint(2, 18) for _ in range(3))
    start = "The chords $AB$ and $CD$ of a circle meet at the point $P$ inside the circle."
    if total:
        whole = rng.randint(4, 40)
        square = whole**2 - 4 * one * two
        if square <= 0:
            raise Retry
        answer = (whole + sp.sqrt(square)) / 2
        if answer in (one, two):
            raise Retry  # the two chords have the same parts
        prompt = (
            f"{start} $AP = {one}$, $PB = {two}$ and $CD = {whole}$, and $CP$ is longer than $PD$. "
            "What is the length of $CP$?"
        )
    else:
        answer = sp.Rational(one * two, three)
        if answer in (one, two, three):
            raise Retry
        prompt = (
            f"{start} $AP = {one}$, $PB = {two}$ and $CP = {three}$. What is the length of $PD$?"
        )

    def verify() -> str:
        # Some circle through A and B, and a chord through P in the direction that fits.
        first = mpf(answer) if total else mpf(three)
        p, a, b = (mp.mpf(0), mp.mpf(0)), (mpf(-one), mp.mpf(0)), (mpf(two), mp.mpf(0))
        c = first * mp.mpf(3) / 5, first * mp.mpf(4) / 5
        centre = equidistant([a, b, c])
        # The second end of the chord: the reflection of C in the foot of the centre.
        share = (centre[0] * 3 + centre[1] * 4) / 5
        second = first - 2 * share
        agree(distance((-second * 3 / 5, -second * 4 / 5), centre), distance(a, centre))
        agree(distance(p, a) + distance(p, b), one + two)
        agree(whole - first if total else mpf(answer), second)
        return "the product of the parts of a chord against a circle in coordinates"

    return number(prompt, answer, verify)


def _two_chords(rng: Rng) -> Draft:
    return _chords(rng, total=False)


def _chord_of_known_length(rng: Rng) -> Draft:
    return _chords(rng, total=True)


def _parts_of_hypotenuse(rng: Rng) -> Draft:
    one, two = rng.randint(1, 30), rng.randint(1, 30)
    if one == two:
        raise Retry
    leg = rng.chance(1, 2)
    answer = sp.sqrt(one * (one + two)) if leg else sp.sqrt(one * two)
    asked = "side $AC$" if leg else "altitude $CD$"

    def verify() -> str:
        # The right angle lies on the circle whose diameter is the hypotenuse.
        radius = mpf(one + two) / 2
        corner = mpf(one), mp.sqrt(radius**2 - (radius - one) ** 2)
        agree(distance(corner, (0, 0)) ** 2 + distance(corner, (one + two, 0)) ** 2, 4 * radius**2)
        agree(answer, distance(corner, (0, 0)) if leg else corner[1])
        return "similar right triangles against the circle over the hypotenuse"

    prompt = (
        "The triangle $ABC$ has a right angle at $C$. The altitude from $C$ meets the hypotenuse "
        f"$AB$ at $D$, with $AD = {one}$ and $DB = {two}$. What is the length of the {asked}?"
    )
    return number(prompt, answer, verify)


def _poles(rng: Rng) -> Draft:
    one, two = rng.randint(2, 30), rng.randint(2, 30)
    if one == two:
        raise Retry
    answer = sp.Rational(one * two, one + two)

    def verify() -> str:
        apart_ = Fraction(11)
        zero = Fraction(0)
        place = crossing(
            (zero, Fraction(one)), (apart_, zero), (zero, zero), (apart_, Fraction(two))
        )
        same(answer, exact(place[1]))
        return "1/h = 1/a + 1/b against the crossing of the two lines in coordinates"

    prompt = (
        f"Two vertical poles with heights {one} and {two} stand on level ground. A straight "
        "rope joins the top of each pole to the foot of the other one. At what height above the "
        "ground do the ropes cross?"
    )
    return number(prompt, answer, verify)


def _trapezoid_parts(rng: Rng) -> Draft:
    scale = rng.randint(1, 6)
    one, two = rng.randint(1, 9), rng.randint(1, 9)
    if one == two:
        raise Retry
    answer = sp.Integer(scale * (one + two) ** 2)

    def verify() -> str:
        # A trapezoid with parallel sides as p : q, measured in coordinates.
        a, b = (Fraction(0), Fraction(0)), (Fraction(one), Fraction(0))
        c, d = (Fraction(two + 2), Fraction(5)), (Fraction(2), Fraction(5))
        middle = crossing(a, c, b, d)
        same(Fraction(one**2, two**2), shoelace([a, b, middle]) / shoelace([c, d, middle]))
        unit = Fraction(scale * one**2) / shoelace([a, b, middle])
        same(answer, exact(unit * shoelace([a, b, c, d])))
        return "the sum of two square roots against the ratios of areas in coordinates"

    prompt = (
        "In the trapezoid $ABCD$ the sides $AB$ and $CD$ are parallel, and the diagonals meet at "
        f"$O$. The triangle $ABO$ has area {scale * one**2} and the triangle $CDO$ has area "
        f"{scale * two**2}. What is the area of the trapezoid?"
    )
    return number(prompt, answer, verify)


def _parts(rng: Rng, high: int = 5) -> tuple[int, int]:
    """Draw a ratio of two small numbers without a common factor."""
    one, two = rng.randint(1, high), rng.randint(1, high)
    if math.gcd(one, two) > 1:
        raise Retry
    return one, two


def _part_of_a_cevian(rng: Rng) -> Draft:
    (p, q), (r, s) = _parts(rng), _parts(rng)
    answer = sp.Rational(s * (p + q), r * p)

    def verify() -> str:
        top, left, right = _SAMPLE
        d = along(left, right, Fraction(p, p + q))
        e = along(right, top, Fraction(r, r + s))
        place = crossing(top, d, left, e)
        same(answer, exact(minus(place, top)[1] / minus(d, place)[1]))
        return "the theorem of Menelaus against the crossing of two lines in coordinates"

    prompt = (
        f"In triangle $ABC$ the point $D$ lies on the side $BC$ with $BD : DC = {p} : {q}$, and "
        f"the point $E$ lies on the side $CA$ with $CE : EA = {r} : {s}$. The segments $AD$ and "
        "$BE$ meet at $P$. What is the ratio $AP : PD$, written as one number, the length of $AP$ "
        "divided by the length of $PD$?"
    )
    return number(prompt, answer, verify)


def _whole_area(rng: Rng, share: Fraction, limit: int = 60) -> int:
    """Draw the area of a triangle: a multiple of the denominator of a share, where it is small."""
    if share.denominator <= limit:
        return share.denominator * rng.randint(1, max(1, 120 // share.denominator))
    return rng.randint(1, 60)


def _three_cevians(rng: Rng) -> Draft:
    ratios = [_parts(rng, 4) for _ in range(3)]
    x, y, z = (Fraction(q, p) for p, q in ratios)
    if x * y * z == 1:
        raise Retry  # the three segments meet in one point
    share = (x * y * z - 1) ** 2 / ((x * y + y + 1) * (y * z + z + 1) * (z * x + x + 1))
    if share < Fraction(1, 200):
        raise Retry
    area = _whole_area(rng, share)
    answer = exact(share * area)

    def verify() -> str:
        top, left, right = _SAMPLE
        feet = [
            along(one, two, Fraction(p, p + q))
            for (one, two), (p, q) in zip(
                ((left, right), (right, top), (top, left)), ratios, strict=True
            )
        ]
        lines = [(top, feet[0]), (left, feet[1]), (right, feet[2])]
        corners = [crossing(*lines[k - 1], *lines[k]) for k in range(3)]
        same(answer, exact(area * shoelace(corners) / shoelace(_SAMPLE)))
        return "Routh's theorem against the three crossings in coordinates"

    (p, q), (r, s), (t, u) = ratios
    prompt = (
        f"The triangle $ABC$ has area {area}. The points $D$, $E$ and $F$ lie on the sides $BC$, "
        f"$CA$ and $AB$, with $BD : DC = {p} : {q}$, $CE : EA = {r} : {s}$ and "
        f"$AF : FB = {t} : {u}$. The segments $AD$, $BE$ and $CF$ bound a small triangle inside "
        "$ABC$. What is its area?"
    )
    return number(prompt, answer, verify)


def _corner_quadrilateral(rng: Rng) -> Draft:
    (p, q), (r, s) = _parts(rng), _parts(rng)
    d, e = Fraction(q, p + q), Fraction(r, r + s)
    share = d * e * (2 - d - e) / (1 - d * e)
    area = _whole_area(rng, share)
    answer = exact(share * area)

    def verify() -> str:
        top, left, right = _SAMPLE
        one = along(left, right, Fraction(p, p + q))
        two = along(right, top, Fraction(r, r + s))
        place = crossing(top, one, left, two)
        same(answer, exact(area * shoelace([place, one, right, two]) / shoelace(_SAMPLE)))
        return "ratios of areas against the shoelace formula in coordinates"

    prompt = (
        f"The triangle $ABC$ has area {area}. The point $D$ lies on the side $BC$ with "
        f"$BD : DC = {p} : {q}$, and the point $E$ lies on the side $CA$ with "
        f"$CE : EA = {r} : {s}$. The segments $AD$ and $BE$ meet at $P$. What is the area of the "
        "quadrilateral $PDCE$?"
    )
    return number(prompt, answer, verify)


def _square_in_triangle(rng: Rng) -> Draft:
    a, b, c = slanted_sides(rng, 5, 28)
    if abs(b**2 - c**2) >= a**2:
        raise Retry  # the angles at B and C are acute, so that the square fits
    height = 2 * heron(a, b, c) / a
    answer = a * height / (a + height)

    def verify() -> str:
        top, left, right = placed(a, b, c)

        # The width of the triangle at the height t is t for the square.
        def gap(up: Any) -> Any:
            level = (mp.mpf(0), up), (mp.mpf(1), up)
            return crossing(top, right, *level)[0] - crossing(top, left, *level)[0] - up

        agree(answer, root(gap, 0, top[1]))
        return "similar triangles against the height at which the triangle is as wide as high"

    prompt = (
        f"{_triangle(a, b, c)} A square has two of its vertices on the side $BC$, one on the side "
        "$AB$ and one on the side $CA$. What is the length of a side of the square?"
    )
    return number(prompt, answer, verify)


def _three_parallels(rng: Rng) -> Draft:
    scale = rng.randint(1, 4)
    roots = [rng.randint(1, 8) for _ in range(3)]
    if len(set(roots)) < 2:
        raise Retry
    whole = sum(roots)
    answer = sp.Integer(scale * whole**2)

    def verify() -> str:
        # The point whose distances from the sides are in the ratio of the three roots.
        weights = [Fraction(value, whole) for value in roots]
        inside = tuple(
            sum(w * corner[k] for w, corner in zip(weights, _SAMPLE, strict=True)) for k in range(2)
        )
        total = shoelace(_SAMPLE)
        for k in range(3):
            away, one, two = _SAMPLE[k], _SAMPLE[k - 1], _SAMPLE[k - 2]
            # The parallels to the two sides through `away` cut a triangle from the third side.
            ends = [
                crossing(
                    one, two, inside, (inside[0] + away[0] - end[0], inside[1] + away[1] - end[1])
                )
                for end in (one, two)
            ]
            same(exact(scale * roots[k] ** 2), exact(answer * shoelace([inside, *ends]) / total))
        return "the square of a sum of roots against the three small triangles in coordinates"

    listed = joined([str(scale * value**2) for value in roots])
    prompt = (
        "Through a point inside a triangle, three lines are drawn parallel to its three sides. "
        "They divide the triangle into three parallelograms and three smaller triangles. The "
        f"smaller triangles have areas {listed}. What is the area of the large triangle?"
    )
    return number(prompt, answer, verify)


@geometry_template(SUBJECT, "similarity_and_ratios")
def similarity_and_ratios(rng: Rng, level: int) -> Draft:
    """Similar triangles, bisectors, chords that meet, and areas cut off by segments."""
    return drawn(
        rng,
        {
            1: (_parallel_segment, _bisector_foot, _two_chords),
            2: (
                _chord_of_known_length,
                _parts_of_hypotenuse,
                _poles,
                _trapezoid_parts,
                _part_of_a_cevian,
            ),
            3: (_three_cevians, _corner_quadrilateral, _square_in_triangle, _three_parallels),
        }[level],
    )


# --------------------------------------------------------------------------
# Sectors, segments and areas between circles
# --------------------------------------------------------------------------


def _turn(angle: int) -> Any:
    """Return an angle given in degrees as an exact number of radians."""
    return sp.pi * sp.Rational(angle, 180)


def _sector(rng: Rng) -> Draft:
    radius, angle = rng.randint(2, 24), 10 * rng.randint(2, 33)
    if angle == 180:
        raise Retry
    asked = rng.choice(("arc", "area", "perimeter", "radius"))
    arc, area = radius * _turn(angle), radius**2 * _turn(angle) / 2
    if asked == "radius" and radius**2 * angle % 360:
        raise Retry
    start = f"A sector of a circle of radius {radius} has a central angle of {angle}°."
    question, answer = {
        "arc": ("What is the length of its arc?", arc),
        "area": ("What is the area of the sector?", area),
        "perimeter": (
            "What is the perimeter of the sector, that is, the length of its arc and its two radii "
            "together?",
            arc + 2 * radius,
        ),
        "radius": ("What is the radius of the circle?", sp.Integer(radius)),
    }[asked]
    if asked == "radius":
        start = f"A sector of a circle has a central angle of {angle}° and area {shown(area)}."

    def verify() -> str:
        turn = mp.pi * angle / 180
        if asked in ("area", "radius"):
            nearly(area, integral(lambda r: r * turn, 0, radius))
            return "the share of the full circle against an integral over the radius"
        long = integral(
            lambda t: distance((radius * mp.sin(t), radius * mp.cos(t)), (0, 0)), 0, turn
        )
        nearly(answer, long + (2 * radius if asked == "perimeter" else 0))
        return "the share of the full circle against an integral along the arc"

    return number(f"{start} {question}", answer, verify)


def _segment(rng: Rng) -> Draft:
    radius = rng.randint(1, 24)
    angle = rng.choice((30, 45, 60, 90, 120, 135, 150))
    answer = radius**2 * (_turn(angle) - sp.sin(_turn(angle))) / 2
    larger = rng.chance(1, 4)
    if larger:
        answer = sp.pi * radius**2 - answer
    by_chord = angle in (60, 90, 120) and rng.chance(1, 2)
    chord = 2 * radius * sp.sin(_turn(angle) / 2)
    if by_chord:
        start = (
            f"A chord of length {shown(chord)} divides a disc of radius {radius} into two parts."
        )
    else:
        start = (
            f"A chord of a circle of radius {radius} subtends an angle of {angle}° at the centre. "
            "The chord divides the disc into two parts."
        )
    part = "larger" if larger else "smaller"

    def verify() -> str:
        # The part lies beyond the chord, at the distance r cos(half the angle).
        away = radius * mp.cos(mp.pi * angle / 360)
        agree(chord, 2 * mp.sqrt(radius**2 - away**2))
        ends = (-radius, away) if larger else (away, radius)
        nearly(answer, integral(lambda x: 2 * pole(radius**2 - x**2), *ends))
        return "the sector without its triangle against an integral across the disc"

    return number(f"{start} What is the area of the {part} part?", answer, verify)


def _ring(rng: Rng) -> Draft:
    half = Fraction(rng.randint(3, 60), 2)
    chord = 2 * half
    answer = sp.pi * exact(half) ** 2

    def verify() -> str:
        # Two rings with this chord, a narrow and a wide one, have the same area.
        for small in (mp.mpf(1), mp.mpf(7)):
            large = distance((mpf(half), small), (0, 0))
            nearly(answer, integral(lambda r: 2 * mp.pi * r, small, large))
        return "the theorem of Pythagoras against integrals over two different rings"

    prompt = (
        f"Two circles have the same centre. A chord of the larger circle touches the smaller "
        f"circle and has length {chord}. What is the area of the ring between the circles?"
    )
    return number(prompt, answer, verify)


def _polygon_and_circle(rng: Rng) -> Draft:
    count = rng.choice((3, 4, 6, 12))
    size = rng.randint(1, 16)
    inside = rng.chance(1, 2)
    half = sp.pi / count
    name, word = _POLYGONS[count]
    if inside:
        answer = sp.pi * size**2 - count * size**2 * sp.sin(2 * half) / 2
        prompt = (
            f"{name[0].upper()}{name[1:]} is inscribed in a circle of "
            f"radius {size}. What is the area of the part of the disc that lies outside the {word}?"
        )
    else:
        answer = count * size**2 * sp.tan(half) - sp.pi * size**2
        prompt = (
            f"A circle of radius {size} is inscribed in {name}. What is the area of the part "
            f"of the {word} that lies outside the circle?"
        )

    def verify() -> str:
        # In polar coordinates the side is r = d / cos(t), between -pi/n and pi/n.
        near = size * mp.cos(mp.pi / count) if inside else mp.mpf(size)

        def between_them(t: Any) -> Any:
            return abs(mpf(size) ** 2 - (near / mp.cos(t)) ** 2) / 2

        nearly(answer, count * integral(between_them, -mp.pi / count, 0, mp.pi / count))
        return "the difference of two areas against an integral in polar coordinates"

    return number(prompt, answer, verify)


#: Two circles whose common chord is seen under round angles: the squares of the radii and of
#: the distance of the centres, and the half angles at the two centres, in degrees.
_LENSES = (
    (1, 1, 3, 30, 30),
    (1, 1, 2, 45, 45),
    (1, 1, 1, 60, 60),
    (3, 1, 4, 30, 60),
    (4, 1, 3, 30, 90),
    (2, 1, 1, 45, 90),
    (3, 1, 1, 30, 120),
    (4, 3, 1, 60, 90),
)


def _lens(rng: Rng) -> Draft:
    one, two, away, first, second = rng.choice(_LENSES)
    square = rng.randint(1, 12) ** 2 if rng.chance(2, 3) else rng.randint(2, 40)
    large, small, far = (sp.sqrt(square * value) for value in (one, two, away))
    if any(not value.is_Integer and value.as_coeff_Mul()[1] ** 2 > 40 for value in (large, small)):
        raise Retry
    common = sum(
        radius**2 * (_turn(angle) - sp.sin(_turn(angle)) * sp.cos(_turn(angle)))
        for radius, angle in ((large, first), (small, second))
    )
    asked = rng.choice(("common", "common", "union", "outside"))
    question, answer = {
        "common": ("What is the area of the region that lies inside both circles?", common),
        "union": (
            "What is the area of the region that lies inside at least one of the circles?",
            sp.pi * (large**2 + small**2) - common,
        ),
        "outside": (
            f"What is the area of the region that lies inside the circle of radius {shown(small)} "
            f"and outside the circle of radius {shown(large)}?",
            sp.pi * small**2 - common,
        ),
    }[asked]
    if large == small:
        if asked == "outside":
            raise Retry
        start = f"Two circles have the same radius {shown(large)}"
    else:
        start = f"Two circles have radii {shown(large)} and {shown(small)}"

    def verify() -> str:
        big, little, gap = mpf(large), mpf(small), mpf(far)
        meeting = (gap**2 + big**2 - little**2) / (2 * gap)
        found = integral(
            lambda x: 2 * pole(min(big**2 - x**2, little**2 - (x - gap) ** 2)),
            gap - little,
            meeting,
            big,
        )
        both = mp.pi * (big**2 + little**2)
        nearly(
            answer,
            {"common": found, "union": both - found, "outside": mp.pi * little**2 - found}[asked],
        )
        return "two segments of circles against an integral across the common region"

    prompt = f"{start}, and their centres are {shown(far)} apart. {question}"
    return number(prompt, answer, verify)


def _gap(rng: Rng) -> Draft:
    small = rng.randint(1, 16)
    kind = rng.choice(("three", "line", "line of two sizes"))
    if kind == "three":
        answer = small**2 * (_ROOT3 - sp.pi / 2)
        prompt = (
            f"Three circles of radius {small} are externally tangent to one another. What is the "
            "area of the region that is enclosed between the three circles?"
        )
    elif kind == "line":
        answer = small**2 * (2 - sp.pi / 2)
        prompt = (
            f"Two circles of radius {small} are externally tangent, and both touch a line on the "
            "same side of it. What is the area of the region that is bounded by the line and the "
            "two circles?"
        )
    else:
        answer = small**2 * (4 * _ROOT3 - 11 * sp.pi / 6)
        prompt = (
            f"Two circles with radii {3 * small} and {small} are externally tangent, and both "
            "touch a line on the same side of it. What is the area of the region that is bounded "
            "by the line and the two circles?"
        )

    def verify() -> str:
        r = mpf(small)
        if kind == "three":

            def height(x: Any) -> Any:
                top = mp.sqrt(3) * r - pole(r**2 - (x - r) ** 2)
                return top - pole(r**2 - x**2) - pole(r**2 - (x - 2 * r) ** 2)

            found = integral(height, r / 2, r, 3 * r / 2)
        else:
            big = r if kind == "line" else 3 * r
            away = 2 * mp.sqrt(big * r)
            touch = away * big / (big + r)

            def under(x: Any) -> Any:
                """Return the height under the first circle, without the part of the second."""
                return big - pole(big**2 - x**2) - 2 * pole(r**2 - (x - away) ** 2)

            found = (
                integral(under, 0, away - r, touch)
                if touch > away - r
                else integral(under, 0, touch)
            )
            found += integral(lambda x: r - pole(r**2 - (x - away) ** 2), touch, away)
        nearly(answer, found)
        return "a polygon without its sectors against an integral across the region"

    return number(prompt, answer, verify)


def _belt(rng: Rng) -> Draft:
    small = rng.randint(1, 9)
    large = 3 * small + rng.randint(1, 15)
    away = 2 * (large - small)
    answer = away * _ROOT3 + sp.pi * sp.Rational(4 * large + 2 * small, 3)

    def verify() -> str:
        # The length of a tight belt is the integral of the distance of its tangents.
        def support(t: Any) -> Any:
            return max(mpf(large), away * mp.cos(t) + small)

        nearly(answer, 2 * integral(support, 0, mp.pi / 3, mp.pi))
        return "tangents and arcs against the integral of the distances of the tangents"

    prompt = (
        f"Two wheels with radii {large} and {small} lie in one plane, and their centres are {away} "
        "apart. A belt is stretched tightly around both wheels and does not cross itself. What "
        "is the length of the belt?"
    )
    return number(prompt, answer, verify)


def _in_a_square(rng: Rng) -> Draft:
    side = rng.randint(1, 20)
    kind = rng.choice(("opposite", "all", "neighbours", "neither"))
    share = {
        "opposite": sp.pi / 2 - 1,
        "all": 1 + sp.pi / 3 - _ROOT3,
        "neighbours": sp.pi / 3 - _ROOT3 / 4,
        "neither": 1 - _ROOT3 / 4 - sp.pi / 6,
    }[kind]
    where = {
        "opposite": "whose distances from $A$ and from $C$ are both at most",
        "all": "whose distances from all four vertices are at most",
        "neighbours": "whose distances from $A$ and from $B$ are both at most",
        "neither": "whose distances from $A$ and from $B$ are both greater than",
    }[kind]
    prompt = (
        f"The square $ABCD$ has side {side}. What is the area of the region formed by the points "
        f"of the square {where} {side}?"
    )

    def verify() -> str:
        s = mpf(side)

        def left(x: Any) -> Any:  # the height of the arc around the vertex at x = 0
            return pole(s**2 - x**2)

        def right(x: Any) -> Any:
            return pole(s**2 - (s - x) ** 2)

        if kind == "opposite":
            found = integral(lambda x: left(x) + right(x) - s, 0, s)
        elif kind == "all":
            found = 2 * integral(lambda x: 2 * right(x) - s, s * (1 - mp.sqrt(3) / 2), s / 2)
        elif kind == "neighbours":
            found = 2 * integral(right, 0, s / 2)
        else:
            found = 2 * integral(lambda x: s - left(x), 0, s / 2)
        nearly(share * side**2, found)
        return "sectors and triangles against an integral across the region"

    return number(prompt, share * side**2, verify)


@geometry_template(SUBJECT, "sectors_and_segments")
def sectors_and_segments(rng: Rng, level: int) -> Draft:
    """Arcs, sectors and segments of a circle, and areas between circles."""
    return drawn(
        rng,
        {
            1: (_sector,),
            2: (_segment, _ring, _polygon_and_circle),
            3: (_lens, _lens, _gap, _belt, _in_a_square),
        }[level],
    )
