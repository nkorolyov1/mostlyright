"""Geometry questions solved from their printed text alone, for the tests.

This program shares only the reader of formulas with the question types.  It knows each
question by its sentences, puts the figure into coordinates, mostly in its own way, and
measures it in floating-point numbers.  On the way it checks that the figure can be drawn.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from itertools import combinations, pairwise, permutations

from mostlyright.answers.expr import evaluate, to_float
from mostlyright.answers.parse import normalize, parse_expression

Rule = Callable[..., float]
#: Each question is known by one sentence, in which `#` stands for a whole number, `@` for a
#: formula and an ellipsis for any words, and the function that solves it.
RULES: list[tuple[re.Pattern[str], Rule]] = []

pi, sqrt, hypot = math.pi, math.sqrt, math.hypot


def rule(sentence: str) -> Callable[[Rule], Rule]:
    """Register a function that solves the questions with a sentence."""
    pattern = re.escape(sentence).replace(r"\#", "#").replace(r"\ ", " ")
    pattern = pattern.replace("#", r"\$?(-?[0-9]+)\$?").replace("@", r"\$([^$]+)\$")
    pattern = pattern.replace("…", ".*?")

    def register(function: Rule) -> Rule:
        RULES.append((re.compile(pattern), function))
        return function

    return register


def value(text: str) -> float:
    """Return the value of a formula, as the reader of the answers reads it."""
    if re.fullmatch(r"-?[0-9]+", text):
        return int(text)
    node = parse_expression(normalize(text), variables=(), strict=True)[0].node
    return float(to_float(evaluate(node, {})))


def solve(prompt: str) -> float:
    """Return the answer to a question.

    Raises:
        LookupError: not exactly one rule knows the question.
    """
    found = [
        (pattern, rule_, match) for pattern, rule_ in RULES if (match := pattern.search(prompt))
    ]
    if len(found) != 1:
        raise LookupError(f"{len(found)} rules for: {prompt}")
    [(_, function, match)] = found
    numbers = [value(text) for text in match.groups()]
    asked = prompt.rstrip("?").rsplit(". ", maxsplit=1)[-1]
    if function.__code__.co_varnames[:1] == ("asked",):
        return function(asked, *numbers)
    if function.__code__.co_varnames[:1] == ("prompt",):
        return function(prompt, *numbers)
    return function(*numbers)


# --------------------------------------------------------------------------
# Tools: points of the plane are complex numbers, points of space are tuples
# --------------------------------------------------------------------------


def points(prompt: str) -> dict[str, tuple[float, ...]]:
    """Return the points that a question names with their coordinates."""
    found = re.findall(r"\$([A-Z])\((-?[0-9]+(?:, -?[0-9]+)+)\)\$", prompt)
    return {name: tuple(int(part) for part in text.split(",")) for name, text in found}


def area(corners: Sequence[complex]) -> float:
    """Return the area of a polygon."""
    return abs(sum((p.conjugate() * q).imag for p, q in closed(corners))) / 2


def closed(corners: Sequence[complex]) -> list[tuple[complex, complex]]:
    """Return the sides of a polygon."""
    return list(zip(corners, [*corners[1:], corners[0]], strict=True))


def triangle(c: float, a: float, b: float) -> tuple[complex, complex, complex]:
    """Return A, B, C of a triangle with AB = c, BC = a and CA = b, which is not flat."""
    long, *rest = sorted((a, b, c), reverse=True)
    assert 10 * long <= 9 * sum(rest) * (1 + 1e-12)  # the limit itself is allowed
    angle = math.acos((b * b + c * c - a * a) / (2 * b * c))
    return 0j, complex(c), b * complex(math.cos(angle), math.sin(angle))


def foot(p: complex, q: complex, r: complex) -> complex:
    """Return the foot of the perpendicular from p to the line through q and r."""
    way = (r - q) / abs(r - q)
    return q + way * ((p - q) * way.conjugate()).real


def middle(p: complex, q: complex, r: complex) -> complex:
    """Return the centre of the circle through three points."""
    u, v = q - p, r - p
    across = 2 * (u.conjugate() * v).imag
    return p + 1j * (v * abs(u) ** 2 - u * abs(v) ** 2) / -across


def meet(p: complex, q: complex, r: complex, s: complex) -> complex:
    """Return the common point of the lines pq and rs."""
    u, v = q - p, s - r
    return p + u * ((r - p).conjugate() * v).imag / (u.conjugate() * v).imag


def zero(function: Callable[[float], float], low: float, high: float) -> float:
    """Return the place between two ends where a function changes its sign."""
    up = function(high) > 0
    assert (function(low) > 0) != up
    for _ in range(200):
        half = (low + high) / 2
        if (function(half) > 0) == up:
            high = half
        else:
            low = half
    return (low + high) / 2


def least(function: Callable[[float], float], low: float, high: float) -> float:
    """Return the least value of a function with one valley, by thirds."""
    for _ in range(200):
        one, two = low + (high - low) / 3, high - (high - low) / 3
        low, high = (low, two) if function(one) < function(two) else (one, high)
    return function((low + high) / 2)


def total(function: Callable[[float], float], low: float, high: float) -> float:
    """Return an integral over an interval, also with a steep end.

    The places come closer and closer to the ends: x = (3 s - s^3) / 2 with s = sin t.
    """
    count, half, centre = 1500, (high - low) / 2, (high + low) / 2
    step = pi / count
    sines = [math.sin(-pi / 2 + (k + 0.5) * step) for k in range(count)]
    return (1.5 * half * step) * math.fsum(
        function(centre + half * (3 * s - s**3) / 2) * (1 - s * s) ** 1.5 for s in sines
    )


def up(square: float) -> float:
    """Return a square root, and zero below zero."""
    return sqrt(max(square, 0.0))


def minus(p: Sequence[float], q: Sequence[float]) -> tuple[float, ...]:
    return tuple(a - b for a, b in zip(p, q, strict=True))


def dot(p: Sequence[float], q: Sequence[float]) -> float:
    return sum(a * b for a, b in zip(p, q, strict=True))


def size(p: Sequence[float]) -> float:
    return hypot(*p)


def cross(p: Sequence[float], q: Sequence[float]) -> tuple[float, float, float]:
    return (
        p[1] * q[2] - p[2] * q[1],
        p[2] * q[0] - p[0] * q[2],
        p[0] * q[1] - p[1] * q[0],
    )


def triple(p: Sequence[float], q: Sequence[float], r: Sequence[float]) -> float:
    return dot(cross(p, q), r)


# --------------------------------------------------------------------------
# Triangles
# --------------------------------------------------------------------------


@rule("Triangle $ABC$ has sides $AB = #$, $BC = #$ and $CA = #$. ")
def _triangle(prompt: str, c: float, a: float, b: float) -> float:
    top, left, right = triangle(c, a, b)
    asked = prompt.partition(f"= {b}$. ")[2]
    inner = (a * top + b * left + c * right) / (a + b + c)
    outer = middle(top, left, right)
    radius = abs(inner - foot(inner, left, right))
    ends = foot(top, left, right), foot(left, right, top)
    height = abs(top - ends[0])
    bisector = meet(top, inner, left, right)
    simple = {
        "What is the area of the triangle?": lambda: area([top, left, right]),
        "What is the length of the median from $A$?": lambda: abs(top - (left + right) / 2),
        "What is the length of the altitude from $A$?": lambda: height,
        "What is the radius of its inscribed circle?": lambda: radius,
        "What is the radius of its circumscribed circle?": lambda: abs(outer - top),
        "What is the distance between the centres of its inscribed and its circumscribed "
        "circle?": lambda: abs(inner - outer),
        "Let $I$ be the centre of its inscribed circle. What is the length of $AI$?": lambda: abs(
            inner - top
        ),
        "The bisector of the angle at $A$ meets the side $BC$ at $D$. What is the length of "
        "$AD$?": lambda: abs(top - bisector),
        "The bisector of the angle at $A$ meets the side $BC$ at $D$. What is the length of "
        "$BD$?": lambda: abs(left - bisector),
        "It is rotated about the line $BC$ through a full turn. What is the volume of the solid "
        "that it sweeps out?": lambda: pi * height**2 * a / 3,
        "It is rotated about the line $BC$ through a full turn. What is the surface area of the "
        "solid that it sweeps out?": lambda: pi * height * (b + c),
    }
    if asked in simple:
        return simple[asked]()
    if "orthocentre" in asked:
        return abs(meet(top, ends[0], left, ends[1]) - outer)
    if "A square has two of its vertices on the side $BC$" in asked:
        # The feet of the square lie on BC between B and C.
        assert max(b, c) ** 2 < min(b, c) ** 2 + a**2
        return zero(lambda t: t - a * (1 - t / height), 0, height)
    found = re.fullmatch(
        r"The point \$D\$ lies on the side \$BC\$ with \$BD = (\d+)\$\. What is the length of "
        r"\$AD\$\?",
        asked,
    )
    assert found is not None, prompt
    assert 0 < int(found.group(1)) < a
    return abs(top - (left + (right - left) * int(found.group(1)) / a))


@rule("The two legs of a right triangle have lengths # and #. ")
def _legs(a: float, b: float) -> float:
    return abs(foot(0, a, 1j * b))


@rule("A triangle has vertices …What is the length of its altitude from $A$")
def _altitude(prompt: str) -> float:
    a, b, c = (complex(*p) for p in points(prompt).values())
    return abs(a - foot(a, b, c))


@rule("The three medians of a triangle have lengths #, # and #. ")
def _medians(a: float, b: float, c: float) -> float:
    # Two thirds of the medians make a triangle with a third of the area.
    return 3 * area(triangle(2 * a / 3, 2 * b / 3, 2 * c / 3))


@rule("The three altitudes of a triangle have lengths #, # and #. ")
def _altitudes(a: float, b: float, c: float) -> float:
    corners = triangle(1 / a, 1 / b, 1 / c)
    height = abs(corners[2] - foot(corners[2], corners[0], corners[1]))
    return area(corners) * (a / height) ** 2


# --------------------------------------------------------------------------
# Circles
# --------------------------------------------------------------------------


@rule("A circle has radius #. The point $P$ is at distance # from its centre. A tangent")
def _tangent(r: float, d: float) -> float:
    assert d > r
    return d * math.sin(math.acos(r / d))


@rule("and $PT = #$. The distance from $P$ to the centre of the circle is #. ")
def _radius_by_tangent(t: float, d: float) -> float:
    assert d > t
    return d * math.sin(math.acos(t / d))


@rule("A circle has radius #. A chord of it lies at distance # from the centre.")
def _chord(r: float, d: float) -> float:
    assert d < r
    return 2 * r * math.sin(math.acos(d / r))


@rule("A circle has radius #, and a chord of it has length #. ")
def _chord_away(r: float, chord: float) -> float:
    assert chord < 2 * r
    return r * math.cos(math.asin(chord / 2 / r))


@rule("A chord of a circle has length # and lies at distance # from the centre.")
def _radius_by_chord(chord: float, d: float) -> float:
    return abs(complex(chord / 2, d))


@rule("$AB$ is a diameter of a circle and has length #. The point $C$ …with $AC = #$.")
def _diameter(d: float, a: float) -> float:
    assert a < d
    return d * math.cos(math.asin(a / d))


@rule("Two circles with radii # and # are externally tangent. A common")
def _tangent_circles(asked: str, a: float, b: float) -> float:
    return 2 * sqrt(a * b)


@rule("Two circles have radii # and #, and their centres are # apart. A common")
def _common_tangent(prompt: str, a: float, b: float, d: float) -> float:
    assert d > a + b
    inner = "common internal tangent" in prompt
    assert inner == ("on different sides" in prompt) != ("on the same side" in prompt)
    angle = math.asin(((a + b) if inner else (a - b)) / d)
    return d * math.cos(angle)


@rule("$PA = #$ and $AB = #$. The distance from $P$ to the centre of the circle is #. ")
def _secant(near: float, inside: float, d: float) -> float:
    height = sqrt(d * d - (near + inside / 2) ** 2)
    assert height > 0
    return hypot(height, inside / 2)


@rule("$PA = #$ and $AB = #$. A tangent from $P$ touches the circle at $T$.")
def _secant_tangent(near: float, inside: float) -> float:
    r = hypot(5, inside / 2)
    return sqrt(hypot(5, near + inside / 2) ** 2 - r * r)


@rule("Two circles have radii # and #, and their centres are # apart. The circles meet")
def _common_chord(a: float, b: float, d: float) -> float:
    corners = triangle(d, b, a)
    return 2 * corners[2].imag


@rule("radii # and # are externally tangent to each other, and they touch a line on the same")
def _over_a_line(a: float, b: float) -> float:
    gap = 2 * sqrt(a * b)
    return zero(lambda r: 2 * sqrt(a * r) + 2 * sqrt(b * r) - gap, 0, min(a, b))


@rule("radii # and # are externally tangent to each other, and both are …of radius #. A fourth")
def _in_a_circle(a: float, b: float, whole: float) -> float:
    assert whole == a + b

    def gap(r: float) -> float:
        x = ((a + r) ** 2 - (b + r) ** 2 + whole**2) / (2 * whole)
        y = up((a + r) ** 2 - x * x)
        return hypot(x - b, y) - (whole - r)

    return zero(gap, 1e-9, min(a, b))


@rule("Three circles with radii #, # and # are externally tangent to one another. A fourth")
def _fourth_circle(prompt: str, a: float, b: float, c: float) -> float:
    one, two, three = 0j, complex(a + b), 0j
    angle = math.acos(((a + b) ** 2 + (a + c) ** 2 - (b + c) ** 2) / (2 * (a + b) * (a + c)))
    three = (a + c) * complex(math.cos(angle), math.sin(angle))
    around = "encloses the three circles" in prompt
    sign = -1 if around else 1

    def gap(r: float) -> float:
        far = [sign * r + own if not around else r - own for own in (a, b, c)]
        x = (far[0] ** 2 - far[1] ** 2 + abs(two) ** 2) / (2 * abs(two))
        y = up(far[0] ** 2 - x * x)
        return min(abs(complex(x, y) - three), 1e9) - far[2]

    if around:
        # The centre can lie on either side of the line of the first two centres.
        places = []
        for side in (1, -1):

            def outer(r: float, side: int = side) -> float:
                x = ((r - a) ** 2 - (r - b) ** 2 + abs(two) ** 2) / (2 * abs(two))
                y = side * up((r - a) ** 2 - x * x)
                return abs(complex(x, y) - three) - (r - c)

            low, high = max(a + b, b + c, a + c), 1e5
            if (outer(low) > 0) != (outer(high) > 0):
                places.append(zero(outer, low, high))
        assert places
        return min(places)
    assert abs(one) == 0
    return zero(gap, 1e-9, min(a, b, c))


@rule("A circle of radius # touches both sides of an angle of #°.")
def _in_an_angle(r: float, angle: float) -> float:
    sine = math.sin(math.radians(angle / 2))
    return zero(lambda t: r / sine - t / sine - r - t, 0, r)


@rule(
    "The square $ABCD$ has side #. A circle inside the square touches the sides $BC$ and $CD$ "
    "and is externally tangent to the circle with centre $A$ and radius #."
)
def _in_a_square_corner(side: float, r: float) -> float:
    assert side != r and r < side * sqrt(2)
    found = zero(lambda t: sqrt(2) * (side - t) - r - t, 0, side)
    assert 2 * found <= side
    return found


# --------------------------------------------------------------------------
# Figures in coordinates
# --------------------------------------------------------------------------


def _is_simple(corners: Sequence[complex]) -> bool:
    """Tell whether no two sides of a polygon meet apart from its corners."""

    def turn(p: complex, q: complex, r: complex) -> float:
        return ((q - p).conjugate() * (r - p)).imag

    walls = closed(corners)
    for (i, (p, q)), (j, (r, s)) in combinations(enumerate(walls), 2):
        if j - i in (1, len(walls) - 1):
            continue
        if turn(p, q, r) == 0 == turn(p, q, s):
            # Both on one line: they meet unless one ends before the other begins.
            way = (q - p).conjugate()
            one, two = sorted([0.0, abs(way) ** 2]), sorted(((x - p) * way).real for x in (r, s))
            if one[0] <= two[1] and two[0] <= one[1]:
                return False
        elif turn(p, q, r) * turn(p, q, s) <= 0 and turn(r, s, p) * turn(r, s, q) <= 0:
            return False
    return True


@rule("What is the area of the … with vertices $A(")
def _polygon(prompt: str) -> float:
    found = points(prompt)
    if len(next(iter(found.values()))) == 3:
        return _triangle_in_space(prompt)
    corners = [complex(*p) for p in found.values()]
    assert _is_simple(corners)
    if len(corners) > 3:
        name = {4: "quadrilateral $ABCD$", 5: "pentagon $ABCDE$", 6: "hexagon $ABCDEF$"}
        assert name[len(corners)] in prompt and "joined in this order" in prompt
    return area(corners)


def _line(text: str) -> tuple[float, ...]:
    """Return the numbers a, b, (c,) d of a line a x + b y = d or of a plane."""
    left, right = text.split(" = ")
    assert re.fullmatch(r"-?\d+", right)
    names = "xyz"
    found = dict.fromkeys(names, 0.0)
    for sign, number, name in re.findall(r"([+-]?) ?(\d*) ?([xyz])", left):
        found[name] = (-1 if sign == "-" else 1) * (int(number) if number else 1)
    return (*found.values(), int(right))


def _lines(prompt: str) -> list[tuple[float, ...]]:
    return [_line(text) for text in re.findall(r"\$([^$]*[xyz][^$]* = -?\d+)\$", prompt)]


@rule("What is the distance from the point $P(")
def _from_a_point(prompt: str) -> float:
    place = points(prompt)
    p = place["P"]
    if "to the line through the points" in prompt:
        a, b = place["A"], place["B"]
        way = minus(b, a)
        return least(
            lambda t: size(minus(p, tuple(x + t * w for x, w in zip(a, way, strict=True)))),
            -300,
            300,
        )
    [(a, b, c, d)] = _lines(prompt)
    p = (*p, 0)[:3]
    return abs(a * p[0] + b * p[1] + c * p[2] - d) / hypot(a, b, c)


@rule("What is the radius of the circle through the points $A(")
def _circle(prompt: str) -> float:
    a, b, c = (complex(*p) for p in points(prompt).values())
    return abs(middle(a, b, c) - a)


@rule("What is the area of the triangle that is bounded by the lines ")
def _three_lines(prompt: str) -> float:
    lines = _lines(prompt)
    corners = []
    for (a, b, _, c), (d, e, _, f) in combinations(lines, 2):
        assert a * e != b * d
        corners.append(
            complex((c * e - b * f) / (a * e - b * d), (a * f - c * d) / (a * e - b * d))
        )
    return area(corners)


@rule("lie on the same side of the line …What is the least value of $AP + PB$?")
def _mirror(prompt: str) -> float:
    a, b = (complex(*p) for p in points(prompt).values())
    [(m, n, _, c)] = _lines(prompt)
    normal = complex(m, n)
    heights = [(p * normal.conjugate()).real - c for p in (a, b)]
    assert heights[0] * heights[1] > 0
    start, way = c * normal / abs(normal) ** 2, 1j * normal / abs(normal)
    return least(lambda t: abs(a - start - t * way) + abs(b - start - t * way), -60, 60)


@rule("A path starts at $A(…goes to a point on the $x$-axis, from there to a point on the $y$-axis")
def _two_mirrors(prompt: str) -> float:
    a, b = (complex(*p) for p in points(prompt).values())
    # The straight way through the mirrored points meets the x-axis first, right of the origin.
    p, q = a.conjugate(), -b.conjugate()
    x = p.real - (p.real - q.real) * p.imag / (p.imag - q.imag)
    y = p.imag + (q.imag - p.imag) * p.real / (p.real - q.real)
    assert x > 0 and y > 0
    return abs(a - x) + abs(complex(x, -y)) + abs(b - 1j * y)


@rule("The rectangle $R$ is the set of the points $(x, y)$ with ")
def _overlap(prompt: str) -> float:
    corners = [complex(*p) for p in points(prompt).values()]
    left, right, low, high = map(
        int,
        re.findall(r"(-?\d+) \\le [xy] \\le (-?\d+)", prompt)[0]
        + re.findall(r"(-?\d+) \\le [xy] \\le (-?\d+)", prompt)[1],
    )
    # The part of the triangle to the left of x and below y, cut out by four lines.
    part = corners
    for keep in (
        lambda p: p.real - left,
        lambda p: right - p.real,
        lambda p: p.imag - low,
        lambda p: high - p.imag,
    ):
        cut = []
        for p, q in closed(part):
            one, two = keep(p), keep(q)
            if one >= 0:
                cut.append(p)
            if one * two < 0:
                cut.append(p + (q - p) * one / (one - two))
        part = cut
    return area(part)


# --------------------------------------------------------------------------
# Quadrilaterals and polygons
# --------------------------------------------------------------------------


def _sides_of(prompt: str) -> tuple[int, str]:
    """Return the number of sides of the regular polygon of a question, and its short name."""
    names = {
        "an equilateral triangle": (3, "triangle"),
        "a square": (4, "square"),
        "a regular hexagon": (6, "hexagon"),
        "a regular octagon": (8, "octagon"),
        "a regular polygon with 12 sides": (12, "polygon"),
    }
    [found] = [facts for name, facts in names.items() if name in prompt.lower()]
    return found


def _regular(prompt: str, r: float, count: int) -> float:
    """Return what a question asks for of a regular polygon in a circle of radius r."""
    corner = r * complex(math.cos(2 * pi / count), math.sin(2 * pi / count))
    side, inner = abs(corner - r), abs(corner + r) / 2
    asked = prompt.rsplit(". ", maxsplit=1)[-1]
    if "length of a side" in asked:
        return side
    if "circumscribed circle" in asked:
        return r
    return inner if "inscribed circle" in asked else count * side * inner / 2


@rule("The side of a … is #. What is")
def _regular_by_side(prompt: str, side: float) -> float:
    count, _ = _sides_of(prompt)
    return _regular(prompt, side / 2 / math.sin(pi / count), count)


@rule("The side of an … is #. What is")
def _regular_by_side_too(prompt: str, side: float) -> float:
    return _regular_by_side(prompt, side)


@rule("The circumscribed circle of a… has radius #. What is")
def _regular_by_outer(prompt: str, r: float) -> float:
    return _regular(prompt, r, _sides_of(prompt)[0])


@rule("The inscribed circle of a… has radius #. What is")
def _regular_by_inner(prompt: str, r: float) -> float:
    count, _ = _sides_of(prompt)
    return _regular(prompt, r / math.cos(pi / count), count)


@rule("The diagonals of a rhombus have lengths # and #.")
def _rhombus(asked: str, p: float, q: float) -> float:
    a, b, c = complex(p / 2), 1j * q / 2, complex(-p / 2)
    if "length of a side" in asked:
        return abs(a - b)
    assert "distance between two opposite sides" in asked
    return abs(c - foot(c, a, b))


@rule("an isosceles trapezoid have lengths # and #, and each of its two other sides has length #.")
def _isosceles(asked: str, long: float, short: float, leg: float) -> float:
    step = (long - short) / 2
    assert 0 < step < leg
    height = leg * math.sin(math.acos(step / leg))
    corners = [0, complex(long), complex(long - step, height), complex(step, height)]
    return area(corners) if "area" in asked else abs(corners[2])


@rule("$AB$ and $CD$ are parallel. $AB = #$, $BC = #$, $CD = #$ and $DA = #$.")
def _trapezoid(ab: float, bc: float, cd: float, da: float) -> float:
    assert ab > cd
    top = triangle(ab - cd, bc, da)[2]
    return area([0, complex(ab), top + cd, top])


@rule("In the parallelogram $ABCD$, $AB = #$, $AD = #$ and the diagonal $BD$ has length #.")
def _parallelogram(ab: float, ad: float, bd: float) -> float:
    return abs(triangle(ab, bd, ad)[2] + ab)


@rule("has a right angle at $B$. $AB = #$, $BC = #$, $CD = #$ and $DA = #$.")
def _right_corner(ab: float, bc: float, cd: float, da: float) -> float:
    a, b, c = 1j * ab, 0j, complex(bc)
    triangle(abs(a - c), cd, da)
    # D lies beyond AC, seen from B.
    way = (c - a) / abs(c - a)
    ahead = (da**2 - cd**2 + abs(c - a) ** 2) / 2 / abs(c - a)
    d = a + way * complex(ahead, sqrt(da**2 - ahead**2))
    corners = [a, b, c, d]
    bends = [
        ((q - p).conjugate() * (r - q)).imag
        for (p, q), (_, r) in zip(closed(corners), closed([b, c, d, a]), strict=True)
    ]
    assert min(bends) > 0
    return area(corners)


@rule("The parallel sides of a trapezoid have lengths # and #.")
def _parallel_to_sides(prompt: str, long: float, short: float) -> float:
    assert long > short
    if "where the diagonals meet" in prompt:
        a, b, c, d = 0j, complex(long), complex(short, 1), 1j
        place = meet(a, c, b, d).imag
        return long + (short - long) * place
    assert "two parts of equal area" in prompt
    return zero(lambda t: (long**2 - t**2) - (t**2 - short**2), long, short)


@rule("The regular polygon with # sides and vertices …of the triangle $A_1A_{#}A_{#}$?")
def _three_corners(prompt: str, count: float, two: float, three: float) -> float:
    r = int(re.search(r"circle of radius (\d+)", prompt).group(1))  # type: ignore[union-attr]
    assert 1 < two < three <= count
    return area([
        r * complex(math.cos(2 * pi * k / count), math.sin(2 * pi * k / count))
        for k in (0, two - 1, three - 1)
    ])


@rule(
    "The convex quadrilateral $ABCD$ is inscribed in a circle. $AB = #$, $BC = #$, $CD = #$ and $DA = #$. "
)
def _cyclic(asked: str, a: float, b: float, c: float, d: float) -> float:
    assert 2 * max(a, b, c, d) < a + b + c + d
    across = zero(
        lambda x: (
            math.acos(max(-1, min(1, (a * a + b * b - x * x) / (2 * a * b))))
            + math.acos(max(-1, min(1, (c * c + d * d - x * x) / (2 * c * d))))
            - pi
        ),
        max(abs(a - b), abs(c - d)),
        min(a + b, c + d),
    )
    angle = math.acos((a * a + b * b - across**2) / (2 * a * b))
    return {
        "What is the area of the quadrilateral": (a * b + c * d) * math.sin(angle) / 2,
        "What is the length of the diagonal $AC$": across,
        "What is the radius of the circle": across / 2 / math.sin(angle),
    }[asked]


@rule(
    "The convex quadrilateral $ABCD$ is inscribed in a circle, and its side $AD$ is a diameter of "
    "the circle. $AB = BC = #$ and $CD = #$."
)
def _half_circle(a: float, c: float) -> float:
    return zero(
        lambda d: 2 * math.asin(a / d) + math.asin(c / d) - pi / 2, max(a, c), 2 * a + c + 1
    )


@rule(
    "inside the equilateral triangle $ABC$ has distances $PA = #$, $PB = #$ and $PC = #$ from the vertices."
)
def _in_equilateral(p: float, q: float, r: float) -> float:
    def place(side: float) -> complex:
        x = (p * p - q * q + side * side) / (2 * side)
        return complex(x, up(p * p - x * x))

    def gap(side: float) -> float:
        return abs(place(side) - side * complex(0.5, sqrt(3) / 2)) - r

    # The largest triangle with these distances is the one with the point inside.
    side = zero(gap, max(p, q, r), p + q)
    inside, top = place(side), side * complex(0.5, sqrt(3) / 2)
    for one, two in closed([0j, complex(side), top]):
        assert ((two - one).conjugate() * (inside - one)).imag > 0
    return area([0j, complex(side), top])


# --------------------------------------------------------------------------
# Similar figures and ratios
# --------------------------------------------------------------------------

#: Some triangle ABC: every ratio of the questions is the same in any other.
_A, _B, _C = 2 + 7j, 0j, 9 + 1j


@rule("is parallel to $BC$. $AD = #$, $DB = #$ and $BC = #$.")
def _parallel(ad: float, db: float, bc: float) -> float:
    d, e = (_A + (p - _A) * ad / (ad + db) for p in (_B, _C))
    return bc * abs(d - e) / abs(_B - _C)


@rule("is parallel to $BC$. $AD = #$, $DB = #$ and $DE = #$.")
def _parallel_back(ad: float, db: float, de: float) -> float:
    return de**2 / _parallel(ad, db, de)


@rule("inside the circle. $AP = #$, $PB = #$ and $CP = #$.")
def _chords(a: float, b: float, c: float) -> float:
    centre = complex(0, 2 * (a + b))
    radius = hypot((a + b) / 2, 2 * (a + b))
    # P lies on AB; the power of P is the same for each chord through it.
    return (radius**2 - abs(complex(a - (a + b) / 2) - centre) ** 2) / c


@rule("inside the circle. $AP = #$, $PB = #$ and $CD = #$, and $CP$ is longer than $PD$.")
def _chord_parts(a: float, b: float, whole: float) -> float:
    return zero(lambda t: t * (whole - t) - a * b, whole / 2, whole)


@rule("meets the hypotenuse $AB$ at $D$, with $AD = #$ and $DB = #$.")
def _hypotenuse(asked: str, a: float, b: float) -> float:
    height = zero(lambda h: a * a + b * b + 2 * h * h - (a + b) ** 2, 0, a + b)
    return hypot(a, height) if "side $AC$" in asked else height


@rule("Two vertical poles with heights # and # stand")
def _poles(a: float, b: float) -> float:
    return meet(complex(0, a), 5, 0, complex(5, b)).imag


@rule("The triangle $ABO$ has area # and the triangle $CDO$ has area #.")
def _trapezoid(one: float, two: float) -> float:
    # AB = sqrt(one) and CD = sqrt(two), up to one scale; O divides the height alike.
    top, low = sqrt(two), sqrt(one)
    a, b, c, d = 0j, complex(low), complex(top, 1), 1j
    place = meet(a, c, b, d)
    return area([a, b, c, d]) * one / area([a, b, place])


def _shares(prompt: str) -> list[complex]:
    """Return the points that divide BC, CA and AB as a question says."""
    corners = {"A": _A, "B": _B, "C": _C}
    found = re.findall(r"\$([ABC])([DEF]) : \2([ABC]) = (\d+) : (\d+)\$", prompt)
    return [
        corners[one] + (corners[two] - corners[one]) * int(p) / (int(p) + int(q))
        for one, _, two, p, q in found
    ]


@rule("What is the ratio $AP : PD$, written as one number, the length of $AP$ divided by the")
def _ratio(prompt: str) -> float:
    d, e = _shares(prompt)
    place = meet(_A, d, _B, e)
    return abs(_A - place) / abs(place - d)


@rule("The triangle $ABC$ has area #. The points $D$, $E$ and $F$ lie")
def _small_triangle(prompt: str, whole: float) -> float:
    d, e, f = _shares(prompt)
    lines = (_A, d), (_B, e), (_C, f)
    corners = [meet(*lines[k], *lines[k - 1]) for k in range(3)]
    return whole * area(corners) / area([_A, _B, _C])


@rule("The triangle $ABC$ has area #. The point $D$ lies")
def _quadrilateral(prompt: str, whole: float) -> float:
    d, e = _shares(prompt)
    assert "What is the area of the quadrilateral $PDCE$?" in prompt
    return whole * area([meet(_A, d, _B, e), d, _C, e]) / area([_A, _B, _C])


@rule("The smaller triangles have areas #, # and #.")
def _parallels(a: float, b: float, c: float) -> float:
    # Each side of the large triangle is made of three pieces, as the small sides.
    return (sqrt(a) + sqrt(b) + sqrt(c)) ** 2


# --------------------------------------------------------------------------
# Parts of a disc
# --------------------------------------------------------------------------


@rule("A sector of a circle of radius # has a central angle of #°.")
def _sector(prompt: str, r: float, angle: float) -> float:
    arc = r * math.radians(angle)
    asked = prompt.split("°. ")[1]
    return {
        "What is the length of its arc?": arc,
        "What is the area of the sector?": arc * r / 2,
        "What is the perimeter of the sector, that is, the length of its arc and its two radii "
        "together?": arc + 2 * r,
    }[asked]


@rule("A sector of a circle has a central angle of #° and area @.")
def _sector_radius(angle: float, found: float) -> float:
    return sqrt(2 * found / math.radians(angle))


def _part(prompt: str, r: float, away: float) -> float:
    small = total(lambda x: 2 * up(r * r - x * x), away, r)
    return small if "area of the smaller part" in prompt else pi * r * r - small


@rule("A chord of a circle of radius # subtends an angle of #° at the centre.")
def _segment(prompt: str, r: float, angle: float) -> float:
    return _part(prompt, r, r * math.cos(math.radians(angle / 2)))


@rule("A chord of length @ divides a disc of radius # into two parts.")
def _segment_by_chord(prompt: str, chord: float, r: float) -> float:
    assert chord < 2 * r
    return _part(prompt, r, sqrt(r * r - chord**2 / 4))


@rule("touches the smaller circle and has length #.")
def _ring(chord: float) -> float:
    return pi * (chord / 2) ** 2


@rule("is inscribed in a circle of radius #. What is the area of the part of the disc")
def _outside_polygon(prompt: str, r: float) -> float:
    count, name = _sides_of(prompt)
    assert prompt.endswith(f"lies outside the {name}?")
    return pi * r * r - _regular("area", r, count)


@rule("A circle of radius # is inscribed in ")
def _outside_circle(prompt: str, r: float) -> float:
    count, name = _sides_of(prompt)
    assert f"the part of the {name} that lies outside the circle?" in prompt
    return _regular("area", r / math.cos(pi / count), count) - pi * r * r


def _lens(prompt: str, one: float, two: float, d: float) -> float:
    assert abs(one - two) < d < one + two
    x = (d * d + one**2 - two**2) / (2 * d)
    common = total(lambda t: 2 * up(one**2 - t * t), x, one)
    common += total(lambda t: 2 * up(two**2 - t * t), d - x, two)
    if "inside both circles" in prompt:
        return common
    if "inside at least one of the circles" in prompt:
        return pi * (one**2 + two**2) - common
    found = re.search(r"inside the circle of radius \$([^$]+)\$ and outside", prompt)
    assert found is not None
    return pi * value(found.group(1)) ** 2 - common


@rule("Two circles have the same radius @, and their centres are @ apart.")
def _equal_lens(prompt: str, r: float, d: float) -> float:
    return _lens(prompt, r, r, d)


@rule("Two circles have radii @ and @, and their centres are @ apart.")
def _other_lens(prompt: str, a: float, b: float, d: float) -> float:
    return _lens(prompt, a, b, d)


@rule("Three circles of radius # are externally tangent to one another. What is the area")
def _three_equal(r: float) -> float:
    return area(triangle(2 * r, 2 * r, 2 * r)) - pi * r * r / 2


def _under_circles(a: float, b: float) -> float:
    # A trapezoid between the centres and the line, without a sector of each circle.
    angle = math.acos((a - b) / (a + b))
    return (a + b) / 2 * 2 * sqrt(a * b) - a * a * angle / 2 - b * b * (pi - angle) / 2


@rule("Two circles of radius # are externally tangent, and both touch a line")
def _equal_on_a_line(r: float) -> float:
    return _under_circles(r, r)


@rule("Two circles with radii # and # are externally tangent, and both touch a line")
def _on_a_line(a: float, b: float) -> float:
    return _under_circles(a, b)


@rule("Two wheels with radii # and # lie in one plane, and their centres are # apart.")
def _belt(a: float, b: float, d: float) -> float:
    assert d > a + b
    angle = math.acos((a - b) / d)
    return 2 * d * math.sin(angle) + 2 * a * (pi - angle) + 2 * b * angle


@rule(
    "The square $ABCD$ has side #. What is the area of the region formed by the points of the "
    "square whose distances …are …#?"
)
def _near_corners(prompt: str, side: float, far: float) -> float:
    assert side == far
    quarter, third = pi / 4, pi / 6 - sqrt(3) / 4  # a quarter disc, and a segment over 60 degrees
    both = 2 * third + sqrt(3) / 4  # within reach of A and of B: a triangle and two segments
    neither = 1 - 2 * quarter + both
    share = {
        "from $A$ and from $C$ are both at most": 2 * quarter - 1,
        "from $A$ and from $B$ are both at most": both,
        "from $A$ and from $B$ are both greater than": neither,
        "from all four vertices are at most": 1 - 4 * (1 - quarter) + 4 * neither,
    }
    [found] = [number for words, number in share.items() if words in prompt]
    return found * side**2


# --------------------------------------------------------------------------
# Prisms and pyramids
# --------------------------------------------------------------------------


@rule("A rectangular box has edges of lengths #, # and #. What is the length of its space")
def _space_diagonal(a: float, b: float, c: float) -> float:
    return size((a, b, c))


@rule(
    "A rectangular box has a base with sides # and #, and its space diagonal, from a "
    "vertex to the opposite vertex, has length #. What is the volume"
)
def _box_volume(a: float, b: float, d: float) -> float:
    return a * b * zero(lambda h: size((a, b, h)) - d, 0, d)


def _ring_of(prompt: str, side: float) -> list[complex]:
    """Return the corners of a regular base with a given side."""
    names = {3: r"equilateral triangle|triangular", 4: r"\bsquare", 6: "hexagon"}
    [count] = [number for number, words in names.items() if re.search(words, prompt)]
    r = side / 2 / math.sin(pi / count)
    return [
        r * complex(math.cos(2 * pi * k / count), math.sin(2 * pi * k / count))
        for k in range(count)
    ]


@rule("The base of a right prism is a… with side #, and the height of the prism is #.")
def _prism(prompt: str, side: float, height: float) -> float:
    base = _ring_of(prompt, side)
    if "total surface area" in prompt:
        return 2 * area(base) + len(base) * side * height
    assert "volume" in prompt
    return area(base) * height


def _pyramid(prompt: str, side: float, height: float) -> float:
    """Return what a question asks for of a regular pyramid."""
    base = _ring_of(prompt, side)
    corner, slant = abs(base[0]), abs(base[0] + base[1]) / 2
    asked = prompt.rsplit(". ", maxsplit=1)[-1]
    lateral = len(base) * side * hypot(slant, height) / 2
    if "length of a lateral edge" in asked:
        return hypot(corner, height)
    if "What is its slant height" in asked:
        return hypot(slant, height)
    if "What is its height" in asked or "height of the pyramid" in asked:
        return height
    if "volume" in asked:
        return area(base) * height / 3
    if "total surface area" in asked:
        return lateral + area(base)
    if "lateral" in asked and "area" in asked:
        return lateral
    if "All its vertices lie on a sphere" in prompt:
        return hypot(corner, zero(lambda z: hypot(corner, z) - (height - z), -1e4, height))
    assert "touches its base and all its lateral faces" in prompt
    return zero(lambda r: (height - r) * slant / hypot(slant, height) - r, 0, height)


@rule("A regular … pyramid has a base with side #, and its height is #. ")
def _pyramid_by_height(prompt: str, side: float, height: float) -> float:
    return _pyramid(prompt, side, height)


@rule("A regular … pyramid has a base with side #, and each of its lateral edges has length #.")
def _pyramid_by_edge(prompt: str, side: float, edge: float) -> float:
    corner = abs(_ring_of(prompt, side)[0])
    assert edge > corner
    return _pyramid(prompt, side, edge * math.sin(math.acos(corner / edge)))


@rule("Its two square bases have sides # and #, and its height is #.")
def _square_frustum(asked: str, a: float, b: float, h: float) -> float:
    if "volume" in asked:
        # An integral of the square sections.
        return total(lambda z: (a + (b - a) * z / h) ** 2, 0, h)
    if "total area of its four lateral faces" in asked:
        return 4 * area([
            0,
            complex(a),
            complex((a + b) / 2, hypot(h, (a - b) / 2)),
            complex((a - b) / 2, hypot(h, (a - b) / 2)),
        ])
    assert "length of a lateral edge" in asked
    return size((h, (a - b) / 2, (a - b) / 2))


@rule("A regular octahedron has edges of length #.")
def _octahedron(asked: str, edge: float) -> float:
    tip = edge / sqrt(2)
    if "volume" in asked:
        return abs(triple((tip, 0, 0), (0, tip, 0), (0, 0, tip))) / 6 * 8
    if "distance between the planes" in asked:
        return 2 * tip / size((1, 1, 1))
    assert "distance between two opposite vertices" in asked
    return 2 * tip


def _tetrahedron_of(edge: float) -> list[tuple[float, ...]]:
    """Return a regular tetrahedron with its centre in the origin: four corners of a cube."""
    half = edge / sqrt(8)
    return [(half, half, half), (half, -half, -half), (-half, half, -half), (-half, -half, half)]


@rule("A regular tetrahedron has edges of length #.")
def _regular_tetrahedron(asked: str, edge: float) -> float:
    corners = _tetrahedron_of(edge)
    [p, q, r, s] = corners
    away = abs(triple(p, q, r)) / size(cross(minus(q, p), minus(r, p)))
    if "volume" in asked:
        return abs(triple(minus(q, p), minus(r, p), minus(s, p))) / 6
    if "inscribed in it" in asked:
        return away
    if "circumscribed" in asked or "through its vertices" in asked:
        return size(p)
    if "height" in asked or "altitude" in asked:
        return away + size(p)
    assert "opposite edges" in asked
    return 2 * p[0]


@rule("A sphere of radius # is circumscribed about a regular tetrahedron. What is the length")
def _edge_by_outer(r: float) -> float:
    return r / size(_tetrahedron_of(1)[0])


@rule("A sphere of radius # is inscribed in a regular tetrahedron. What is the length")
def _edge_by_inner(r: float) -> float:
    return r / _regular_tetrahedron("inscribed in it", 1)


def _solid_by_edges(ab: float, bc: float, ca: float, sa: float, sb: float, sc: float) -> float:
    """Return the volume of a pyramid on ABC with the apex S by its six edges."""
    a, b, c = triangle(ab, bc, ca)
    x = (sa**2 - sb**2 + ab**2) / (2 * ab)
    y = (sa**2 - sc**2 + abs(c) ** 2 - 2 * x * c.real) / (2 * c.imag)
    height = sa**2 - x * x - y * y
    assert height > 0
    return area([a, b, c]) * sqrt(height) / 3


@rule("$AB = CD = #$, $AC = BD = #$ and $AD = BC = #$.")
def _equal_faces(one: float, two: float, three: float) -> float:
    return _solid_by_edges(one, three, two, three, two, one)


@rule(
    "The base $ABC$ of a pyramid has sides $AB = #$, $BC = #$ and $CA = #$. Each of the "
    "three lateral edges has length #."
)
def _equal_edges(ab: float, bc: float, ca: float, edge: float) -> float:
    return _solid_by_edges(ab, bc, ca, edge, edge, edge)


@rule(
    "The base $ABC$ of a pyramid has sides $AB = #$, $BC = #$ and $CA = #$. The foot of "
    "the altitude from the apex lies inside the base, and each lateral face makes an angle of "
    "#° with the base."
)
def _equal_slopes(ab: float, bc: float, ca: float, angle: float) -> float:
    a, b, c = triangle(ab, bc, ca)
    centre = (bc * a + ca * b + ab * c) / (ab + bc + ca)
    height = abs(centre - foot(centre, a, b)) * math.tan(math.radians(angle))
    return area([a, b, c]) * height / 3


@rule("perpendicular to one another, with $OA = #$, $OB = #$ and $OC = #$.")
def _right_corner_solid(asked: str, a: float, b: float, c: float) -> float:
    front = size(cross((-a, b, 0), (-a, 0, c))) / 2
    if "total surface area" in asked:
        return front + (a * b + b * c + c * a) / 2
    slope = size((1 / a, 1 / b, 1 / c))
    if "distance from $O$ to the plane" in asked:
        return 1 / slope
    if "touches its four faces" in asked:
        # The centre (r, r, r) is r away from the plane x/a + y/b + z/c = 1.
        return zero(lambda r: (1 - r * (1 / a + 1 / b + 1 / c)) / slope - r, 0, min(a, b, c))
    if "area of the triangle $ABC$" in asked or "area of the face $ABC$" in asked:
        return front
    assert "vertices" in asked and "sphere" in asked
    return size((a, b, c)) / 2


# --------------------------------------------------------------------------
# Round solids
# --------------------------------------------------------------------------


def _turned(outline: Callable[[float], float], low: float, high: float) -> float:
    """Return the volume of a solid by its circles."""
    return total(lambda z: pi * outline(z) ** 2, low, high)


@rule("The surface of a sphere has area @. What is the volume")
def _ball(surface: float) -> float:
    r = zero(lambda t: 4 * pi * t * t - surface, 0, surface)
    return _turned(lambda z: up(r * r - z * z), -r, r)


@rule("A right circular cone has a base of radius # and height #. What is ")
def _cone(asked: str, r: float, h: float) -> float:
    if "volume" in asked:
        return _turned(lambda z: r * z / h, 0, h)
    side = pi * r * hypot(r, h)
    if "lateral surface, without the base" in asked:
        return side
    assert "total surface area" in asked
    return side + pi * r * r


@rule("A right circular cylinder has radius # and height #. What is ")
def _cylinder(asked: str, r: float, h: float) -> float:
    if "volume" in asked:
        return pi * r * r * h
    if "total surface area, with both bases" in asked:
        return 2 * pi * r * (r + h)
    assert "lateral surface" in asked
    return 2 * pi * r * h


@rule("A plane cuts a ball of radius # into two caps. One of the caps has height #, ")
def _cap(asked: str, r: float, h: float) -> float:
    if "volume" in asked:
        return _turned(lambda z: up(r * r - z * z), r - h, r)
    assert "curved part and its flat base together" in asked
    return 2 * pi * r * h + pi * (r * r - (r - h) ** 2)


@rule("A frustum of a right circular cone has bases with radii # and #, and its height is #.")
def _round_frustum(asked: str, a: float, b: float, h: float) -> float:
    if "volume" in asked:
        return _turned(lambda z: a + (b - a) * z / h, 0, h)
    assert "without the bases" in asked
    return pi * (a + b) * hypot(h, a - b)


@rule("A sector of a circle with radius # and central angle #° is rolled up")
def _rolled(asked: str, side: float, angle: float) -> float:
    r = side * angle / 360
    height = side * math.sin(math.acos(r / side))
    return height if "height" in asked else _turned(lambda z: r * z / height, 0, height)


@rule("A cylindrical hole of radius # is drilled through a ball of radius #. The axis")
def _hole(hole: float, r: float) -> float:
    top = sqrt(r * r - hole * hole)
    return total(lambda z: pi * (r * r - z * z - hole * hole), -top, top)


@rule("the wall of the hole, from one rim to the other, has length #.")
def _drilled(wall: float) -> float:
    r = wall  # any ball that is wide enough
    hole = sqrt(r * r - wall * wall / 4)
    return total(lambda z: pi * (r * r - z * z - hole**2), -wall / 2, wall / 2)


@rule("cut a ball of radius #. They lie on the same side of its centre, at distances # and #")
def _same_side(r: float, a: float, b: float) -> float:
    return _turned(lambda z: up(r * r - z * z), min(a, b), max(a, b))


@rule("cut a ball of radius #. They lie on different sides of its centre, at distances # and #")
def _other_sides(r: float, a: float, b: float) -> float:
    return _turned(lambda z: up(r * r - z * z), -a, b)


@rule("Two balls have radii # and #, and their centres are # apart.")
def _two_balls(prompt: str, a: float, b: float, d: float) -> float:
    assert abs(a - b) < d < a + b and "lies inside both balls" in prompt
    x = (d * d + a * a - b * b) / (2 * d)
    return _turned(lambda z: up(a * a - z * z), x, a) + _turned(
        lambda z: up(b * b - z * z), d - x, b
    )


# --------------------------------------------------------------------------
# Solids inside solids
# --------------------------------------------------------------------------


@rule("A cube is inscribed in a sphere of radius #.")
def _cube_inside(r: float) -> float:
    return 2 * r / size((1, 1, 1))


@rule("All vertices of a rectangular box with edges #, # and # lie on a sphere.")
def _around_a_box(a: float, b: float, c: float) -> float:
    return size((a / 2, b / 2, c / 2))


@rule("A right circular cylinder has radius # and height #. The circles of both its bases lie")
def _around_a_cylinder(r: float, h: float) -> float:
    return hypot(r, h / 2)


@rule(
    "a base of radius # and height #. A sphere is inscribed in the cone: it touches the base and, along a circle, the lateral"
)
def _in_a_cone(r: float, h: float) -> float:
    return zero(lambda t: (h - t) * r / hypot(r, h) - t, 0, h)


@rule("a base of radius # and height #. The apex and the circle of the base lie on a sphere")
def _around_a_cone(r: float, h: float) -> float:
    return abs(middle(complex(-r), complex(r), 1j * h) - r)


@rule("is inscribed in a sphere of radius #: … What is the largest possible")
def _largest(asked: str, r: float) -> float:
    if "volume of the cylinder" in asked:
        return -least(lambda z: -2 * pi * z * (r * r - z * z), 0, r)
    if "lateral surface of the cylinder" in asked:
        return -least(lambda z: -4 * pi * z * up(r * r - z * z), 0, r)
    assert "volume of the cone" in asked
    return -least(lambda z: -pi * (r * r - z * z) * (r + z) / 3, 0, r)


@rule("a base of radius # and height #. A right circular cylinder stands inside the cone")
def _largest_in_a_cone(asked: str, r: float, h: float) -> float:
    if "volume" in asked:
        return -least(lambda t: -pi * t * t * h * (1 - t / r), r / 3, r)
    assert "lateral surface of the cylinder, without its bases" in asked
    return -least(lambda t: -2 * pi * t * h * (1 - t / r), 0, r)


@rule("A ball of radius # is inscribed in a right circular cone: it touches the base and, along a")
def _smallest_cone(asked: str, r: float) -> float:
    assert "smallest possible volume" in asked
    # A cone of the height h around the ball has the radius r h / sqrt(h (h - 2 r)).
    return least(lambda h: pi * r * r * h * h / (h - 2 * r) / 3, 2.01 * r, 50 * r)


@rule("Four balls of radius # are placed so that each of them touches the three others.")
def _between_balls(asked: str, r: float) -> float:
    centre = size(_tetrahedron_of(2 * r)[0])
    if "smaller ball" in asked:
        return centre - r
    assert "encloses" in asked or "contains" in asked
    return centre + r


@rule("A ball is inscribed in a cube with edges of length #. A smaller ball lies in a corner")
def _corner_ball(edge: float) -> float:
    # Both centres lie on a diagonal of the cube.
    return zero(lambda r: size((edge / 2 - r,) * 3) - edge / 2 - r, 0, edge / 2)


@rule("All balls in this question have radius #.")
def _stacked(prompt: str, r: float) -> float:
    assert prompt.endswith("How high above the table is the highest point of the top ball?")
    count = 3 if "Three balls lie on a table, and each touches the two others" in prompt else 4
    assert count == 3 or "their centres at the vertices of a square" in prompt
    away = r / math.sin(pi / count)
    return r + zero(lambda z: hypot(away, z) - 2 * r, 0, 2 * r) + r


# --------------------------------------------------------------------------
# Shortest paths
# --------------------------------------------------------------------------


@rule(
    "A cylindrical post has a circumference of # and a height of #. A thread is wound around "
    "it exactly …, at"
)
def _thread(prompt: str, around: float, h: float) -> float:
    [words] = re.findall(r"exactly (once|twice|\d+ times), at", prompt)
    count = {"once": 1, "twice": 2}.get(words) or int(words.split()[0])
    return hypot(count * around, h)


@rule("A right circular cylinder has radius # and height #. The point $A$")
def _around_half(asked: str, r: float, h: float) -> float:
    return _half_way(asked, 2 * pi * r, h)


@rule("A right circular cylinder has a base of circumference # and height #. The point $A$")
def _half_way(asked: str, around: float, h: float) -> float:
    assert "on the lateral surface of the cylinder" in asked
    return hypot(around / 2, h)


@rule(
    "A cylindrical glass, open at the top, is # high, and its circumference is #. An ant sits on "
    "the outer wall, # below the rim. A drop of honey is on the inner wall, # below the rim, "
    "straight across the glass from the ant"
)
def _glass(high: float, around: float, out: float, inside: float) -> float:
    assert max(out, inside) < high
    return least(lambda x: hypot(x, out) + hypot(around / 2 - x, inside), 0, around / 2)


def _on_a_box(p: tuple[float, ...], q: tuple[float, ...], box: tuple[float, ...]) -> float:
    """Return the shortest way on a box: the best of all rows of faces."""
    faces = [(axis, end) for axis in range(3) for end in (0, box[axis])]

    def on(point: tuple[float, ...], face: tuple[int, float]) -> bool:
        return point[face[0]] == face[1]

    def next_to(one: tuple[int, float], two: tuple[int, float]) -> bool:
        return one[0] != two[0]

    best = math.inf
    for count in range(1, 6):
        for row in permutations(faces, count):
            if not on(p, row[0]) or not on(q, row[-1]):
                continue
            if all(next_to(one, two) for one, two in pairwise(row)):
                best = min(best, _along(p, q, box, row))
    return best


def _along(
    p: tuple[float, ...],
    q: tuple[float, ...],
    box: tuple[float, ...],
    row: tuple[tuple[int, float], ...],
) -> float:
    """Return the length of the shortest way over a row of faces, by unfolding them.

    Each face is laid into the plane beside the one before.  Where the straight line
    leaves the faces, another row holds the shortest way, so only true ways are counted.
    """
    axis, end = row[0]
    one, two = (k for k in range(3) if k != axis)
    # The plane of the drawing: a corner of the first face and two directions in space.
    place = {one: 1 + 0j, two: 1j}
    origin = [0.0, 0.0, 0.0]
    origin[axis] = end
    zero_at = 0j
    start = p[one] + 1j * p[two]
    doors = []
    for (axis, end), (new, wall) in pairwise(row):
        [along] = {0, 1, 2} - {axis, new}
        base = zero_at + place[new] * wall
        doors.append((base, base + place[along] * box[along]))
        # Beyond the edge, the old axis goes on in the direction of the new one.
        ahead = place[new] * (1 if wall else -1)
        turn = ahead * (-1 if end else 1)
        zero_at = base - turn * end
        place = {along: place[along], axis: turn}
    last = [k for k in range(3) if k != row[-1][0]]
    finish = zero_at + sum(place[k] * q[k] for k in last)
    for low, high in doors:
        left = ((finish - start).conjugate() * (low - start)).imag
        right = ((finish - start).conjugate() * (high - start)).imag
        if left * right > 1e-9:
            return math.inf
    return abs(finish - start)


@rule(
    "on the surface of a rectangular box with edges of lengths #, # and #, from a vertex "
    "to the opposite vertex"
)
def _corner_to_corner(a: float, b: float, c: float) -> float:
    return _on_a_box((0, 0, 0), (a, b, c), (a, b, c))


@rule("on the surface of a cube with edges of length #, from a vertex to the opposite vertex")
def _corner_to_corner_of_a_cube(edge: float) -> float:
    return _corner_to_corner(edge, edge, edge)


@rule("A solid box is the set of the points $(x, y, z)$ with ")
def _ant(prompt: str) -> float:
    found = points(prompt)
    ends = [
        (int(low), int(high))
        for low, high in re.findall(r"\$(-?\d+) \\le [xyz] \\le (-?\d+)\$", prompt)
    ]
    assert len(ends) == 3 and all(low == 0 for low, _ in ends)
    return _on_a_box(found["P"], found["Q"], tuple(high for _, high in ends))


@rule(
    "A room is a rectangular box, # long, # wide and # high. … and # below the ceiling. … and "
    "# above the floor."
)
def _spider(long: float, wide: float, high: float, down: float, over: float) -> float:
    return _on_a_box((0, wide / 2, high - down), (long, wide / 2, over), (long, wide, high))


@rule(
    "a base of radius #, and the distance from its apex $S$ to each point on the circle of the "
    "base is #. The points $A$ and $B$ lie on the lateral surface with $SA = #$ and $SB = #$"
)
def _across_a_cone(prompt: str, r: float, side: float, a: float, b: float) -> float:
    assert "on different sides of the axis" in prompt
    angle = pi * r / side
    assert angle < pi
    return abs(a - b * complex(math.cos(angle), math.sin(angle)))


@rule(
    "a base of radius #, and the distance from its apex $S$ to each point on the circle of the "
    "base is #. The point $A$ lies on the circle of the base, and the point $B$ lies on the "
    "segment $SA$ with $SB = #$."
)
def _once_around(prompt: str, r: float, side: float, b: float) -> float:
    assert "goes once around the cone and ends at $B$" in prompt
    angle = 2 * pi * r / side
    assert angle < pi
    return abs(side - b * complex(math.cos(angle), math.sin(angle)))


@rule(
    "a base of radius #, and the distance from its apex $S$ to each point on the circle of the "
    "base is #. A path on the lateral surface starts at a point $A$ on the circle of the base, "
    "goes once around the cone and ends at $A$."
)
def _back_again(r: float, side: float) -> float:
    angle = 2 * pi * r / side
    assert angle < pi
    return abs(side - side * complex(math.cos(angle), math.sin(angle)))


# --------------------------------------------------------------------------
# Points, lines and planes in space
# --------------------------------------------------------------------------


@rule("What is the volume of the tetrahedron with vertices ")
def _volume(prompt: str) -> float:
    a, b, c, d = points(prompt).values()
    return abs(triple(minus(b, a), minus(c, a), minus(d, a))) / 6


def _triangle_in_space(prompt: str) -> float:
    a, b, c = points(prompt).values()
    return size(cross(minus(b, a), minus(c, a))) / 2


@rule("which is the distance from $D$ to the plane $ABC$?")
def _altitude_in_space(prompt: str) -> float:
    a, b, c, d = points(prompt).values()
    normal = cross(minus(b, a), minus(c, a))
    return abs(dot(normal, minus(d, a))) / size(normal)


@rule("What is the cosine of the acute angle between the planes ")
def _planes(prompt: str) -> float:
    one, two = (found[:3] for found in _lines(prompt))
    return abs(dot(one, two)) / size(one) / size(two)


@rule("What is the distance between the line through $A(")
def _skew(prompt: str) -> float:
    a, b, c, d = points(prompt).values()
    normal = cross(minus(b, a), minus(d, c))
    return abs(dot(normal, minus(c, a))) / size(normal)


@rule("What is the sine of the angle between the line through $A(")
def _slope(prompt: str) -> float:
    a, b, c, d, e = points(prompt).values()
    normal, way = cross(minus(d, c), minus(e, c)), minus(b, a)
    return abs(dot(normal, way)) / size(normal) / size(way)


@rule("What is the radius of the sphere through the points $A(")
def _sphere(prompt: str) -> float:
    a, *others = points(prompt).values()
    rows = [minus(point, a) for point in others]
    halves = [dot(row, row) / 2 for row in rows]
    whole = triple(*rows)
    centre = [
        (
            halves[0] * cross(rows[1], rows[2])[k]
            + halves[1] * cross(rows[2], rows[0])[k]
            + halves[2] * cross(rows[0], rows[1])[k]
        )
        / whole
        for k in range(3)
    ]
    return size(centre)


# --------------------------------------------------------------------------
# Sections
# --------------------------------------------------------------------------


@rule("A plane cuts a ball of radius # at distance # from its centre.")
def _section_of_a_ball(r: float, d: float) -> float:
    return pi * (r * r - d * d)


@rule(
    "The base of a pyramid has area #, and the height of the pyramid is #. A plane "
    "parallel to the base cuts the pyramid at distance # from the apex."
)
def _section_of_a_pyramid(whole: float, h: float, d: float) -> float:
    return whole * (d / h) ** 2


@rule(
    "The base of a pyramid has area #, and the height of the pyramid is #. A plane "
    "parallel to the base cuts the pyramid in a section of area #."
)
def _place_of_a_section(whole: float, h: float, part: float) -> float:
    return zero(lambda d: whole * (d / h) ** 2 - part, 0, h)


@rule("has radius # and height #. A plane parallel to its axis cuts the cylinder at distance #")
def _section_of_a_cylinder(r: float, h: float, d: float) -> float:
    return 2 * r * math.sin(math.acos(d / r)) * h


@rule("A plane makes an angle of #° with the base of a right circular cylinder of radius #.")
def _slanted(angle: float, r: float) -> float:
    return pi * r * r / math.cos(math.radians(angle))


def _cut(
    corners: dict[str, tuple[float, ...]], edges: Sequence[str], plane: Sequence[tuple[float, ...]]
) -> float:
    """Return the area of the section of a solid by the plane through three points."""
    p, q, r = plane
    normal = cross(minus(q, p), minus(r, p))
    found: list[tuple[float, ...]] = []
    for edge in edges:
        a, b = (corners[name] for name in edge)
        one, two = dot(normal, minus(a, p)), dot(normal, minus(b, p))
        near = [a] * (abs(one) < 1e-9) + [b] * (abs(two) < 1e-9)
        if not near and one * two < 0:
            near = [tuple(x + (y - x) * one / (one - two) for x, y in zip(a, b, strict=True))]
        found += [new for new in near if all(size(minus(new, old)) > 1e-9 for old in found)]
    centre = tuple(sum(point[k] for point in found) / len(found) for k in range(3))
    across = minus(found[0], centre)
    up_ = cross(normal, across)
    found.sort(
        key=lambda v: math.atan2(
            dot(minus(v, centre), up_) / size(up_), dot(minus(v, centre), across) / size(across)
        )
    )
    parts = zip(found, [*found[1:], found[0]], strict=True)
    return sum(size(cross(minus(a, centre), minus(b, centre))) for a, b in parts) / 2


@rule("What is the area of the section of the … by the plane $KLM$?")
def _section_of_a_box(prompt: str) -> float:
    cube = re.search(r"has edges of length (\d+)\. \$ABCD\$ is its base", prompt)
    sides = re.search(r"\$AB = (\d+)\$, \$BC = (\d+)\$ and \$AA_1 = (\d+)\$", prompt)
    if cube is not None:
        x = y = z = int(cube.group(1))
    else:
        assert sides is not None
        x, y, z = (int(text) for text in sides.groups())
    base = {"A": (0, 0), "B": (x, 0), "C": (x, y), "D": (0, y)}
    corners: dict[str, tuple[float, ...]] = {}
    for name, (a, b) in base.items():
        corners[name], corners[name.lower()] = (a, b, 0), (a, b, z)
    text = re.sub(r"([A-D])_1", lambda found: found.group(1).lower(), prompt)
    plane = []
    for name, edge, start, far in re.findall(
        r"The point \$([KLM])\$ lies on the edge \$([A-Da-d]{2})\$ with \$([A-Da-d])[KLM] = (\d+)\$",
        text,
    ):
        assert "KLM"[len(plane)] == name and start == edge[0]
        a, b = corners[edge[0]], corners[edge[1]]
        length = size(minus(b, a))
        assert 0 < int(far) < length
        plane.append(tuple(p + (q - p) * int(far) / length for p, q in zip(a, b, strict=True)))
    edges = ["AB", "BC", "CD", "DA", "ab", "bc", "cd", "da", "Aa", "Bb", "Cc", "Dd"]
    return _cut(corners, edges, plane)


@rule(
    "is a square with side #, and the height of the pyramid is #. The point $M$ lies on the "
    "lateral edge $SC$ with $SM : MC = # : #$."
)
def _section_by_an_edge(prompt: str, side: float, h: float, p: float, q: float) -> float:
    half = side / 2
    corners = {
        "A": (-half, -half, 0),
        "B": (half, -half, 0),
        "C": (half, half, 0),
        "D": (-half, half, 0),
        "S": (0, 0, h),
    }
    apex, far = corners["S"], corners["C"]
    m = tuple(s + (c - s) * p / (p + q) for s, c in zip(apex, far, strict=True))
    a, b = corners["A"], corners["B"]
    if "A plane goes through the edge $AB$ and the point $M$." in prompt:
        plane = (a, b, m)
    else:
        assert "through the points $A$ and $M$, and it is parallel to the diagonal $BD$" in prompt
        way = minus(corners["D"], b)
        plane = (a, tuple(s + t for s, t in zip(a, way, strict=True)), m)
    return _cut(corners, ["AB", "BC", "CD", "DA", "SA", "SB", "SC", "SD"], plane)
