"""Helpers shared by the question types of geometry.

The reference of a question is computed exactly.  The second computation puts the
figure into coordinates, or minimises, or integrates, with numbers of 40 digits.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from fractions import Fraction
from itertools import pairwise
from typing import Any

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import Draft, Retry, VerificationError, latex, rational
from ..units.tools import agree, mpf

#: Functions that an exact sine or cosine must not contain, by the names of the answer reader.
CIRCULAR = ("sin", "cos", "tan", "cot", "sec", "csc", "asin", "acos", "atan")

#: How long an answer may be: its terms, the numbers under its roots, its other numbers.
_MOST_TERMS, _LARGEST_ROOT, _LARGEST_NUMBER = 4, 1500, 100_000
_LARGEST_DENOMINATOR = 500
_TRIES = 40

Variant = Callable[[Rng], Draft]
Pair = tuple[Fraction, Fraction]


def drawn(rng: Rng, variants: Sequence[Variant]) -> Draft:
    """Choose one kind of exercise, and draw its numbers until they make a good question."""
    variant = rng.choice(variants)
    for _ in range(_TRIES):
        try:
            return variant(rng)
        except Retry:
            continue
    raise Retry


def settled(value: Any) -> Any:
    """Return an exact answer as a sum of terms, or ask for new numbers if it is not a good one.

    A good answer is above zero and short: rational numbers, roots of whole numbers and pi.
    The one root of a sum that is let through is that of a rational number plus a
    multiple of pi squared, the length of a path around a cylinder.

    Raises:
        Retry: the answer is zero or negative, has a root inside a root, or is too long.
    """
    found = sp.expand(sp.radsimp(sp.sqrtdenest(sp.expand(sp.sympify(value)))))
    if found.atoms(sp.Function) or not found.is_positive:
        raise Retry
    for power in found.atoms(sp.Pow):
        base = power.base
        if base == sp.pi:
            continue
        if power.exp != sp.Rational(1, 2):
            raise Retry
        if base.is_Integer:
            if base > _LARGEST_ROOT:
                raise Retry
        elif not (base.is_Add and base.atoms(sp.Pow) == {sp.pi**2}):
            raise Retry
    # An answer such as pi holds no rational number but its factor, 1.
    numbers = found.atoms(sp.Rational) | {sp.Integer(1)}
    if (
        len(sp.Add.make_args(found)) > _MOST_TERMS
        or max(abs(number.p) for number in numbers) > _LARGEST_NUMBER
        or max(number.q for number in numbers) > _LARGEST_DENOMINATOR
    ):
        raise Retry
    return found


def number(
    prompt: str, answer: Any, verify: Callable[[], str], *, forbid: tuple[str, ...] = ()
) -> Draft:
    """Return the draft of a question that asks for one exact number."""
    return Draft(prompt, "number", settled(answer), verify, forbid=forbid)


def shown(value: Any) -> str:
    """Return a number between dollar signs, as a question shows it."""
    return f"${latex(exact(value))}$"


def exact(value: Any) -> Any:
    """Return a whole number, a fraction of Python or a sympy number as a sympy number."""
    return rational(value) if isinstance(value, Fraction) else sp.sympify(value)


def point(name: str, *coordinates: Any) -> str:
    """Return a named point with its coordinates, as a question shows it."""
    return f"${name}({', '.join(latex(exact(value)) for value in coordinates)})$"


def linear(coefficients: Sequence[int], names: str) -> str:
    """Return the LaTeX of a sum such as 2 x - y + 3 z."""
    symbols = sp.symbols(" ".join(names))
    text = ""
    for coefficient, symbol in zip(coefficients, symbols, strict=True):
        if coefficient:
            sign = " - " if coefficient < 0 else " + "
            text += sign + latex(abs(coefficient) * symbol)
    return text[3:] if text.startswith(" + ") else "-" + text[3:]


def joined(items: Sequence[str]) -> str:
    """Return items as a list in words: a, b and c."""
    return f"{', '.join(items[:-1])} and {items[-1]}"


# --------------------------------------------------------------------------
# Figures in coordinates: a point is a sequence of two or three numbers
# --------------------------------------------------------------------------


def minus(first: Sequence[Any], second: Sequence[Any]) -> tuple[Any, ...]:
    """Return the vector from the second point to the first."""
    return tuple(one - other for one, other in zip(first, second, strict=True))


def along(start: Sequence[Any], end: Sequence[Any], share: Any) -> tuple[Any, ...]:
    """Return the point at a share of the way from one point to another."""
    return tuple(one + share * (other - one) for one, other in zip(start, end, strict=True))


def dot(first: Sequence[Any], second: Sequence[Any]) -> Any:
    """Return the scalar product of two vectors."""
    return sum(one * other for one, other in zip(first, second, strict=True))


def cross(first: Sequence[Any], second: Sequence[Any]) -> tuple[Any, Any, Any]:
    """Return the vector product of two vectors in space."""
    (a, b, c), (d, e, f) = first, second
    return b * f - c * e, c * d - a * f, a * e - b * d


def turned(first: Sequence[Any], second: Sequence[Any]) -> Any:
    """Return the signed area of the parallelogram of two vectors in the plane."""
    return first[0] * second[1] - first[1] * second[0]


def norm(vector: Sequence[Any]) -> Any:
    """Return the length of a vector as a number of mpmath."""
    return mp.sqrt(mp.fsum(mpf(value) ** 2 for value in vector))


def distance(first: Sequence[Any], second: Sequence[Any]) -> Any:
    """Return the distance of two points as a number of mpmath."""
    return norm([mpf(one) - mpf(other) for one, other in zip(first, second, strict=True)])


def shoelace(points: Sequence[Sequence[Any]]) -> Any:
    """Return the area of a polygon in the plane from its vertices in order."""
    double = sum(turned(points[k - 1], points[k]) for k in range(len(points)))
    return abs(double) / 2


def placed(a: Any, b: Any, c: Any) -> tuple[Any, Any, Any]:
    """Return the vertices A, B, C of a triangle with BC = a, CA = b and AB = c.

    B is the origin, C lies on the first axis, and A lies above it.
    """
    a, b, c = mpf(a), mpf(b), mpf(c)
    across = (a**2 + c**2 - b**2) / (2 * a)
    return (across, mp.sqrt(c**2 - across**2)), (mp.mpf(0), mp.mpf(0)), (a, mp.mpf(0))


def to_line(p: Sequence[Any], q: Sequence[Any], r: Sequence[Any]) -> Any:
    """Return the distance of a point p from the line through q and r, in the plane."""
    return abs(turned(minus(r, q), minus(p, q))) / distance(q, r)


def equidistant(points: Sequence[Sequence[Any]], extra: Sequence[Any] | None = None) -> Any:
    """Return the point whose distances d from some points are equal, or differ as given.

    One more point is given than there are coordinates.  With ``extra`` the distance from
    point k is extra[k]: the differences of the squares give linear equations.
    """
    wanted = [mpf(value) for value in extra] if extra else [mp.mpf(0)] * len(points)
    first = [mpf(value) for value in points[0]]
    rows, right = [], []
    for other, far in zip(points[1:], wanted[1:], strict=True):
        ahead = [mpf(value) for value in other]
        rows.append([2 * (one - two) for one, two in zip(ahead, first, strict=True)])
        squares = mp.fsum(v**2 for v in ahead) - mp.fsum(v**2 for v in first)
        right.append(squares - far**2 + wanted[0] ** 2)
    return tuple(mp.lu_solve(mp.matrix(rows), mp.matrix(right)))


def crossing(p: Sequence[Any], q: Sequence[Any], r: Sequence[Any], s: Sequence[Any]) -> Any:
    """Return the point where the line pq meets the line rs, in the plane."""
    first, second = minus(q, p), minus(s, r)
    share = turned(minus(r, p), second) / turned(first, second)
    return along(p, q, share)


def clipped(polygon: list[Pair], a: Fraction, b: Fraction, c: Fraction) -> list[Pair]:
    """Return the part of a convex polygon on which a x + b y + c is not negative."""
    kept: list[Pair] = []
    values = [a * x + b * y + c for x, y in polygon]
    for k in range(len(polygon)):
        before, here = values[k - 1], values[k]
        if (before < 0 < here) or (here < 0 < before):
            x, y = along(polygon[k - 1], polygon[k], before / (before - here))
            kept.append((x, y))
        if here >= 0:
            kept.append(polygon[k])
    return kept


# --------------------------------------------------------------------------
# Polyhedra: the vertices of each face, in order around it
# --------------------------------------------------------------------------


Solid = list[list[Sequence[Any]]]


def pyramid(base: Sequence[Sequence[Any]], apex: Sequence[Any]) -> Solid:
    """Return the faces of a pyramid: first the base, then the lateral faces."""
    return [list(base), *([base[k - 1], base[k], apex] for k in range(len(base)))]


def between(base: Sequence[Sequence[Any]], top: Sequence[Sequence[Any]]) -> Solid:
    """Return the faces of a prism or a frustum: the two bases, then the lateral faces."""
    sides = [[base[k - 1], base[k], top[k], top[k - 1]] for k in range(len(base))]
    return [list(base), list(top), *sides]


def area_vector(face: Sequence[Sequence[Any]]) -> tuple[Any, Any, Any]:
    """Return a vector across a flat face, as long as the area of the face."""
    parts = [cross(minus(one, face[0]), minus(two, face[0])) for one, two in pairwise(face[1:])]
    return tuple(sum(part[k] for part in parts) / 2 for k in range(3))  # type: ignore[return-value]


def surface(faces: Solid) -> Any:
    """Return the area of some flat faces."""
    return mp.fsum(norm(area_vector(face)) for face in faces)


def volume(faces: Solid) -> Any:
    """Return the volume of a convex solid: the pyramids over its faces from a point inside."""
    corners = [corner for face in faces for corner in face]
    inside = tuple(sum(corner[k] for corner in corners) / len(corners) for k in range(3))
    return sum(abs(dot(area_vector(face), minus(face[0], inside))) for face in faces) / 3


def to_plane(p: Sequence[Any], face: Sequence[Sequence[Any]]) -> Any:
    """Return the distance of a point from the plane of a face."""
    across = area_vector(face)
    return abs(mpf(dot(across, minus(p, face[0])))) / norm(across)


def around(count: int, radius: Any, height: Any = 0, start: Any = 0) -> list[tuple[Any, ...]]:
    """Return the vertices of a regular polygon at a height above the first two axes."""
    angles = [2 * mp.pi * k / count + start for k in range(count)]
    size = mpf(radius)
    return [(size * mp.cos(angle), size * mp.sin(angle), mpf(height)) for angle in angles]


def flat(count: int, radius: Any) -> list[tuple[Any, ...]]:
    """Return the vertices of a regular polygon in the plane."""
    return [corner[:2] for corner in around(count, radius)]


# --------------------------------------------------------------------------
# Greatest and least values, and integrals
# --------------------------------------------------------------------------


def extreme(function: Callable[[Any], Any], low: Any, high: Any, *, largest: bool = False) -> Any:
    """Return the least or the greatest value of a function with one valley or one hill.

    The golden section narrows the place down until the value is known to 25 digits or more.

    Raises:
        VerificationError: the value lies at an end of the interval.
    """
    sign = -1 if largest else 1
    left, right = mpf(low), mpf(high)
    ends = left, right
    share = (mp.sqrt(5) - 1) / 2
    one, two = right - share * (right - left), left + share * (right - left)
    at_one, at_two = sign * function(one), sign * function(two)
    for _ in range(75):
        if at_one < at_two:
            right, two, at_two = two, one, at_one
            one = right - share * (right - left)
            at_one = sign * function(one)
        else:
            left, one, at_one = one, two, at_two
            two = left + share * (right - left)
            at_two = sign * function(two)
    value = min(at_one, at_two)
    if value >= min(sign * function(end) for end in ends):
        raise VerificationError("the extreme value lies at an end of the interval")
    return sign * value


def integral(function: Callable[[Any], Any], *places: Any) -> Any:
    """Return an integral over neighbouring intervals, up to a steep end."""
    return mp.quad(function, [mpf(place) for place in places])


def pole(square: Any) -> Any:
    """Return a square root, and zero for a number that rounding made negative."""
    return mp.sqrt(square) if square > 0 else mp.mpf(0)


def nearly(first: Any, second: Any) -> None:
    """Require two numbers to agree as closely as an integral or a least value is known."""
    agree(first, second, 1e-18)


def triangle_like(a: int, b: int, c: int) -> bool:
    """Tell whether three lengths make a triangle that a reader can draw: no flat one."""
    sides = sorted((a, b, c))
    return 10 * sides[2] <= 9 * (sides[0] + sides[1])


#: Triangles with whole sides and a whole area, up to a side of 40.
HERONIAN = tuple(
    (a, b, c)
    for c in range(3, 41)
    for b in range(2, c + 1)
    for a in range(c - b + 1, b + 1)
    if triangle_like(a, b, c)
    and (square := (a + b + c) * (b + c - a) * (a + c - b) * (a + b - c)) % 16 == 0
    and math.isqrt(square // 16) ** 2 == square // 16
)


def sides(rng: Rng, low: int, high: int) -> tuple[int, int, int]:
    """Draw the three sides of a triangle, not all equal: half of them with a whole area."""
    if rng.chance(1, 2):
        a, b, c = rng.shuffled(rng.choice(HERONIAN))
        return a, b, c
    a, b, c = (rng.randint(low, high) for _ in range(3))
    if not triangle_like(a, b, c) or a == b == c:
        raise Retry
    return a, b, c


def has_right_angle(a: int, b: int, c: int) -> bool:
    """Tell whether a triangle with these three sides has a right angle."""
    low, middle, high = sorted((a, b, c))
    return low**2 + middle**2 == high**2


def slanted_sides(rng: Rng, low: int, high: int) -> tuple[int, int, int]:
    """Draw the three sides of a triangle without a right angle.

    With a right angle a question on the altitudes, the circles or the area of a triangle
    is answered at sight: an altitude is a side, the radius around it is half a side.
    """
    found = sides(rng, low, high)
    if has_right_angle(*found):
        raise Retry
    return found


def heron(a: Any, b: Any, c: Any) -> Any:
    """Return the exact area of a triangle from its three sides."""
    a, b, c = exact(a), exact(b), exact(c)
    return sp.sqrt(sp.expand((a + b + c) * (b + c - a) * (a + c - b) * (a + b - c))) / 4


def apart(p: Sequence[Any], q: Sequence[Any], from_p: Any, from_q: Any, side: int = 1) -> Any:
    """Return the point of the plane at given distances from p and from q.

    It lies to the left of the way from p to q, or to the right of it with side = -1.
    """
    far, one, two = distance(p, q), mpf(from_p), mpf(from_q)
    ahead = (one**2 - two**2 + far**2) / (2 * far)
    up = side * mp.sqrt(one**2 - ahead**2)
    (a, b), (c, d) = p, q
    right, above = (mpf(c) - mpf(a)) / far, (mpf(d) - mpf(b)) / far
    return mpf(a) + ahead * right - up * above, mpf(b) + ahead * above + up * right
