"""The graph test: questions about a function that is given only by its graph.

Many exercises of a first course in calculus show the graph of a function and
ask for a value, a slope, an integral or the number of solutions of an
equation.  The arithmetic is short, and the answer is still wrong when the
model misreads the graph.  This test measures how often that happens.

Its pictures show the graph of a function f on a grid whose lines are numbered.
The graph is made of straight segments, and its corner points and its two end
points lie where grid lines cross.  There are four kinds of question: the value
f(a), the slope of the graph at a, the integral of f between two whole numbers,
and the number of solutions of f(x) = c.  Every question is put twice, in two
separate requests, as in the picture test (see `mostlyright.pictures`):

* with the picture, so that the graph has to be read in it;
* in words, with the corner points of the graph written out.

Both have the same answer and need the same arithmetic.  A model that is right
in words and wrong with the picture has most likely misread the graph.

The graphs depend only on the name and the salt of an edition, and their
pictures are drawn by this project (see `mostlyright.drawing`), without any
book, sheet or plotting program of others.  Every answer is computed in two
ways.  Before a picture is used, the numbers at its grid lines and the height
of the graph at every whole x are read again from its pixels, and the answer
is computed once more from what was read.
"""

from __future__ import annotations

import base64
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from math import floor
from typing import Any

from .answers.check import AnswerSpec
from .drawing import (
    UNIT,
    Drawing,
    Point,
    Stroke,
    pixel_digest,
    pixels,
    png,
    svg,
    width_of,
    written,
)
from .edition import Edition
from .pictures import PICTURE, WORDS
from .prng import Rng
from .questions.base import SEED_WORD, VerificationError

#: The version of the test: its pictures, its wording and its choice of graphs and
#: numbers.  A change to any of them needs a new version, and results of different
#: versions are not mixed.
GRAPH_VERSION = "1"

#: The kinds of question, and the number of questions of each kind.
VALUE, SLOPE, INTEGRAL, SOLUTIONS = "value", "slope", "integral", "solutions"
KINDS = (VALUE, SLOPE, INTEGRAL, SOLUTIONS)
PER_KIND = 30

#: The questions by the way of putting them, which is the same as in the picture
#: test: with the picture, and in words.
GRAPHS_ASKED = {PICTURE: PER_KIND * len(KINDS), WORDS: PER_KIND * len(KINDS)}

#: The names of the types of question, as the logs record them.
TEMPLATES = {kind: f"graph_{kind}" for kind in KINDS}

#: Every question of the test is of this level.
LEVEL = 1


def _piece(points: tuple[Point, ...], x: Fraction, *, inside: bool = False) -> tuple[Point, Point]:
    """Return the segment on which x lies; with ``inside``, not at one of its ends."""
    for start, end in pairwise(points):
        if start[0] < x < end[0] or (not inside and start[0] <= x <= end[0]):
            return start, end
    raise VerificationError(f"the graph has no segment {'around' if inside else 'at'} x = {x}")


@dataclass(frozen=True, slots=True)
class GraphExercise:
    """The graph of a function made of straight segments, and one question about it."""

    id: str
    #: One of `KINDS`.
    kind: str
    #: The corner points of the graph with its two end points, from left to right.
    points: tuple[Point, ...]
    #: The numbers of the question, as they are written in it: the x of a value or of
    #: a slope, the two ends of an integral, or the c of f(x) = c.
    asked: tuple[str, ...]

    @property
    def numbers(self) -> tuple[Fraction, ...]:
        """Return the numbers of the question."""
        return tuple(Fraction(text) for text in self.asked)

    @property
    def template(self) -> str:
        """Return the name of the type of question, as the logs record it."""
        return TEMPLATES[self.kind]

    @property
    def answer(self) -> str:
        """Return the reference answer, from the two ends of each segment."""
        return str(_by_segments(self))

    @property
    def spec(self) -> AnswerSpec:
        """Return what the checker needs to check an answer."""
        return AnswerSpec(kind="number", reference=self.answer, points_key=self.id)

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> GraphExercise:
        """Build a question from the record of it in a log or in a report."""
        return cls(
            id=str(record["id"]),
            kind=str(record["kind"]),
            points=tuple((int(x), int(y)) for x, y in record["points"]),
            asked=tuple(str(text) for text in record["asked"]),
        )


# --------------------------------------------------------------------------
# The answer, in two ways
# --------------------------------------------------------------------------


def solutions(exercise: GraphExercise) -> list[Fraction]:
    """Return every x with f(x) = c, from left to right, for a question about them."""
    (level,) = exercise.numbers
    found: set[Fraction] = set()
    for (left, low), (right, high) in pairwise(exercise.points):
        if low == high:
            if low == level:
                raise VerificationError(f"{exercise.id}: a horizontal segment at the height asked")
            continue
        x = left + (level - low) * (right - left) / (high - low)
        if left <= x <= right:
            found.add(x)
    return sorted(found)


def _by_segments(exercise: GraphExercise) -> Fraction:
    """Return the answer from the equation of the line through the two ends of a segment."""
    points, numbers = exercise.points, exercise.numbers
    if exercise.kind in (VALUE, SLOPE):
        (x,) = numbers
        (left, low), (right, high) = _piece(points, x, inside=exercise.kind == SLOPE)
        slope = Fraction(high - low, right - left)
        return slope if exercise.kind == SLOPE else low + slope * (x - left)
    if exercise.kind == INTEGRAL:
        first, last = numbers
        total = Fraction(0)
        for (left, low), (right, high) in pairwise(points):
            a, b = max(first, Fraction(left)), min(last, Fraction(right))
            if a < b:
                # On this segment f(x) = slope * x + rest, with the antiderivative
                # slope * x^2 / 2 + rest * x.
                slope = Fraction(high - low, right - left)
                rest = low - slope * left
                total += slope * (b * b - a * a) / 2 + rest * (b - a)
        return total
    return Fraction(len(solutions(exercise)))


def _steps(points: tuple[Point, ...]) -> dict[int, Fraction]:
    """Return f at every whole x, found by going along the graph one unit at a time."""
    values = {points[0][0]: Fraction(points[0][1])}
    for (left, low), (right, high) in pairwise(points):
        for x in range(left + 1, right + 1):
            values[x] = values[x - 1] + Fraction(high - low, right - left)
        if values[right] != high:
            raise VerificationError(f"the steps from {left} do not arrive at ({right}, {high})")
    return values


def _by_steps(values: Mapping[int, Fraction], exercise: GraphExercise) -> Fraction:
    """Return the answer from the values of f at the whole numbers alone.

    The corner points of a graph have whole coordinates, so f is a straight line
    from each whole x to the next.
    """
    numbers = exercise.numbers
    if exercise.kind in (VALUE, SLOPE):
        (x,) = numbers
        left = floor(x)
        if x != left:
            rise = values[left + 1] - values[left]
            return rise if exercise.kind == SLOPE else values[left] + rise * (x - left)
        if exercise.kind == VALUE:
            return values[left]
        before, after = values[left] - values[left - 1], values[left + 1] - values[left]
        if before != after:
            raise VerificationError(f"{exercise.id}: the slope is asked for at a corner")
        return after
    if exercise.kind == INTEGRAL:
        first, last = (int(number) for number in numbers)
        return sum(((values[x] + values[x + 1]) / 2 for x in range(first, last)), start=Fraction(0))
    (level,) = numbers
    places = sorted(values)
    if any(values[x] == level == values[x + 1] for x in places[:-1]):
        raise VerificationError(f"{exercise.id}: a horizontal segment at the height asked")
    met = sum(1 for x in places if values[x] == level)
    crossed = sum(1 for x in places[:-1] if (values[x] - level) * (values[x + 1] - level) < 0)
    return Fraction(met + crossed)


def areas(exercise: GraphExercise) -> tuple[Fraction, Fraction]:
    """Return the area that the graph of an integral encloses above the x-axis, and below it."""
    first, last = (int(number) for number in exercise.numbers)
    values = _steps(exercise.points)
    above = below = Fraction(0)
    for x in range(first, last):
        here, there = values[x], values[x + 1]
        if here * there < 0:
            # The graph crosses the axis after this share of the unit: two triangles.
            share = here / (here - there)
            one, other = abs(here) * share / 2, abs(there) * (1 - share) / 2
            above += one if here > 0 else other
            below += other if here > 0 else one
        elif here + there > 0:
            above += (here + there) / 2
        else:
            below -= (here + there) / 2
    return above, below


# --------------------------------------------------------------------------
# Choosing the graphs and the numbers
# --------------------------------------------------------------------------

#: Ranges are given by their two ends.  A graph has so many segments, each so many
#: units wide, and covers an interval of so many units, with 0 inside it.
_SEGMENTS = (3, 5)
_RUN = (1, 4)
_WIDTH = (6, 9)
#: No corner point is higher or lower than this, no segment is steeper than this,
#: and the highest point of a graph lies so many units above its lowest.
_HIGHEST = 5
_STEEPEST = 3
_HEIGHT = (3, 8)


def _graph(rng: Rng) -> tuple[Point, ...]:
    """Return the corner points of a graph.

    Every slope is a multiple of one half, so f at a whole number is a whole
    number or a half, and two segments that meet have different slopes.
    """
    while True:
        runs = [rng.randint(*_RUN) for _ in range(rng.randint(*_SEGMENTS))]
        width = sum(runs)
        if not _WIDTH[0] <= width <= _WIDTH[1]:
            continue
        x, y = -rng.randint(1, width - 1), rng.randint(1 - _HIGHEST, _HIGHEST - 1)
        points, slope = [(x, y)], None
        for run in runs:
            rises = [
                rise
                for rise in range(-_STEEPEST * run, _STEEPEST * run + 1)
                if 2 * rise % run == 0
                and abs(y + rise) <= _HIGHEST
                and Fraction(rise, run) != slope
            ]
            if not rises:
                break
            rise = rng.choice(rises)
            x, y, slope = x + run, y + rise, Fraction(rise, run)
            points.append((x, y))
        heights = [height for _, height in points]
        if len(points) > len(runs) and _HEIGHT[0] <= max(heights) - min(heights) <= _HEIGHT[1]:
            return tuple(points)


def _number(value: Fraction) -> str:
    """Return a whole number or a half as a question writes it, such as -3 or 2.5."""
    if value.denominator == 1:
        return str(value.numerator)
    if value.denominator != 2:
        raise VerificationError(f"{value} is neither a whole number nor a half")
    return f"{'-' if value < 0 else ''}{abs(value.numerator) // 2}.5"


def _asked(rng: Rng, kind: str, points: tuple[Point, ...]) -> tuple[str, ...]:
    """Return the numbers of a question of this kind about a graph."""
    left, right = points[0][0], points[-1][0]
    halves = [Fraction(2 * x + 1, 2) for x in range(left, right)]
    if kind == VALUE:
        # At a grid line, or half-way between two of them.
        whole = Fraction(rng.randint(left, right))
        return (_number(whole if rng.chance(1, 2) else rng.choice(halves)),)
    if kind == SLOPE:
        corners = {x for x, _ in points}
        between = [Fraction(x) for x in range(left, right) if x not in corners]
        return (_number(rng.choice(between if between and rng.chance(1, 2) else halves)),)
    if kind == INTEGRAL:
        first = rng.randint(left, right - 2)
        return (str(first), str(rng.randint(first + 2, right)))
    heights = [height for _, height in points]
    flat = {low for (_, low), (_, high) in pairwise(points) if low == high}
    free = [height for height in range(min(heights), max(heights) + 1) if height not in flat]
    return (str(rng.choice(free)),)


_MADE: dict[str, tuple[GraphExercise, ...]] = {}


def graph_exercises(edition: Edition) -> tuple[GraphExercise, ...]:
    """Return the questions of the test that belongs to an edition; the kinds alternate.

    No two questions have the same graph.  A question is used only when its two
    computations give the same answer.
    """
    found = _MADE.get(edition.sha256)
    if found is None:
        made: list[GraphExercise] = []
        taken: set[tuple[Point, ...]] = set()
        rng = Rng(SEED_WORD, f"graphs-{GRAPH_VERSION}", edition.name, edition.salt)
        for place in range(GRAPHS_ASKED[PICTURE]):
            kind = KINDS[place % len(KINDS)]
            points = _graph(rng)
            while points in taken:
                points = _graph(rng)
            taken.add(points)
            key = f"{edition.name}/{TEMPLATES[kind]}/{place:03}"
            exercise = GraphExercise(key, kind, points, _asked(rng, kind, points))
            again = _by_steps(_steps(points), exercise)
            if str(again) != exercise.answer:
                raise VerificationError(
                    f"{key}: {exercise.answer} from the segments, and {again} step by step"
                )
            made.append(exercise)
        found = _MADE[edition.sha256] = tuple(made)
    return found


# --------------------------------------------------------------------------
# The question, with the picture and in words
# --------------------------------------------------------------------------

_SHOWN = (
    "The picture shows the graph of a function f on a grid. The numbers along the lower edge "
    "are the values of x at the grid lines, and the numbers along the left edge are the values "
    "of y. The graph is made of straight segments, and its corner points and its two end "
    "points lie where grid lines cross. The function is defined only on the interval that the "
    "graph covers, with both ends."
)

#: The instructions on the form of the answer, the same for both ways of asking.
_EXACT = "Give one exact number, for example 3, -5/2 or 7/4. Do not give a rounded decimal."
_COUNT = "Give one whole number without any words, for example 3."


def graph_hint(exercise: GraphExercise) -> str:
    """Return the instruction on the form of the answer to a question."""
    return _COUNT if exercise.kind == SOLUTIONS else _EXACT


def _question(exercise: GraphExercise) -> str:
    asked = exercise.asked
    if exercise.kind == VALUE:
        return f"What is f({asked[0]})?"
    if exercise.kind == SLOPE:
        return f"What is the slope of the graph at x = {asked[0]}?"
    if exercise.kind == INTEGRAL:
        return (
            f"What is the integral of f from x = {asked[0]} to x = {asked[1]}? Area between the "
            "graph and the x-axis counts as positive where the graph lies above the axis, and "
            "as negative where it lies below."
        )
    return (
        f"How many solutions does the equation f(x) = {asked[0]} have? A solution at an end of "
        "the interval counts too."
    )


def graph_prompt(exercise: GraphExercise) -> str:
    """Return the question that goes with the picture; the picture holds the graph."""
    return f"{_SHOWN} {_question(exercise)}"


def graph_description(exercise: GraphExercise) -> str:
    """Return everything that has to be read from the picture to answer, in words."""
    points = ", ".join(f"({x}, {y})" for x, y in exercise.points)
    left, right = exercise.points[0][0], exercise.points[-1][0]
    return (
        "The graph of a function f is made of straight segments that join these points in "
        f"this order: {points}. The function is defined only for x from {left} to {right}, "
        "with both ends."
    )


def graph_words(exercise: GraphExercise) -> str:
    """Return the question for a model that is not shown the picture."""
    return f"{graph_description(exercise)} {_question(exercise)}"


def _plain(value: Fraction | int | str) -> str:
    """Return a number for a reader of the page, with a true minus sign."""
    return str(value).replace("-", "\u2212")


def _bracketed(value: Fraction | int) -> str:
    """Return a number for a place after a sign: in brackets when it is negative."""
    return f"({_plain(value)})" if value < 0 else _plain(value)


def _point(point: Point) -> str:
    return f"({_plain(point[0])}, {_plain(point[1])})"


def graph_way(exercise: GraphExercise) -> str:
    """Return how the answer is found, for a reader who learns it."""
    numbers, answer = exercise.numbers, _plain(Fraction(exercise.answer))
    if exercise.kind in (VALUE, SLOPE):
        (x,) = numbers
        shown = _plain(exercise.asked[0])
        if exercise.kind == VALUE and (x, Fraction(exercise.answer)) in set(exercise.points):
            return f"The graph passes through the point ({shown}, {answer})."
        start, end = _piece(exercise.points, x, inside=exercise.kind == SLOPE)
        slope = Fraction(end[1] - start[1], end[0] - start[0])
        line = (
            f"x = {shown} lies on the segment from {_point(start)} to {_point(end)}. Its slope "
            f"is ({_plain(end[1])} \u2212 {_bracketed(start[1])}) \u00f7 ({_plain(end[0])} \u2212 "
            f"{_bracketed(start[0])}) = {_plain(slope)}."
        )
        if exercise.kind == SLOPE:
            return line
        return (
            f"{line} So f({shown}) = {_plain(start[1])} + {_bracketed(slope)} \u00d7 "
            f"{_plain(_number(x - start[0]))} = {answer}."
        )
    if exercise.kind == INTEGRAL:
        above, below = areas(exercise)
        between = f"Between x = {_plain(numbers[0])} and x = {_plain(numbers[1])} the graph"
        if not above and not below:
            return f"{between} lies on the x-axis, so the integral is 0."
        encloses = f"{between} and the x-axis enclose an area of"
        if not below:
            return f"{encloses} {_plain(above)}, above the axis: the integral is {answer}."
        if not above:
            return (
                f"{encloses} {_plain(below)}, below the axis, which counts as negative: the "
                f"integral is {answer}."
            )
        return (
            f"{encloses} {_plain(above)} above the axis and an area of {_plain(below)} below "
            f"it: the integral is {_plain(above)} \u2212 {_plain(below)} = {answer}."
        )
    found = [f"x = {_plain(x)}" for x in solutions(exercise)]
    line = f"The horizontal line y = {_plain(numbers[0])} meets the graph"
    if len(found) == 1:
        return f"{line} only at {found[0]}."
    return f"{line} at {', '.join(found[:-1])} and {found[-1]}."


# --------------------------------------------------------------------------
# The picture
# --------------------------------------------------------------------------

# Lengths in pixels.  The lines of the grid are a cell apart, and each lies in the
# middle of a column or a row of pixels.
_CELL = 40
#: The widths of a line of the grid, of an axis and of the graph, and the shades of the
#: first two.  Only the graph is as dark as its shade here or darker.
_GRID, _GRID_GRAY = 1, 200
_AXIS, _AXIS_GRAY = 2, 100
_CURVE = 5
_DOT = 11  # the width of the dot at each end of the graph
_TEXT, _PEN = 18, 2  # the height of the numbers and of the letters x and y, and their stroke
_GAP, _DROP = 12, 16  # between the grid and the numbers to its left, and those under it
_OVER = 16  # an axis goes on this far beyond the grid
_HEAD = (4, 9)  # the head of its arrow: half its width, and its length
_LETTER = 5  # between the arrow and the letter that names the axis
_MARGIN = 14
#: The numbers that a grid line can carry.
_NUMBERS = range(-9, 10)


def _wide(text: str) -> int:
    """Return the width of a text in whole pixels."""
    return -(-width_of(text, _TEXT * UNIT) // UNIT)


#: The left edge of the grid, behind the widest number, and its upper edge, under the
#: letter y and the arrow of its axis.
_WIDEST = max(_wide(str(number)) for number in _NUMBERS)
_LEFT = _MARGIN + _WIDEST + _GAP
_TOP = _MARGIN + _TEXT + _LETTER + _OVER


def _text(characters: str, left: int, top: int) -> Iterator[Stroke]:
    """Yield the strokes of a text whose box begins at this pixel.

    The box always begins at a whole pixel, so a text has the same pixels wherever
    it stands.
    """
    high = _TEXT * UNIT
    middle = (left * UNIT + width_of(characters, high) // 2, top * UNIT + high // 2)
    for points in written(characters, high, middle):
        yield Stroke(points, _PEN * UNIT)


def _window(points: tuple[Point, ...]) -> tuple[int, int, int, int]:
    """Return the grid of a graph: its lowest and highest x, and its lowest and highest y.

    The graph keeps a cell away from every edge, and both axes lie inside.
    """
    heights = [height for _, height in points]
    return points[0][0] - 1, points[-1][0] + 1, min(*heights, 0) - 1, max(*heights, 0) + 1


@dataclass(frozen=True, slots=True)
class _Frame:
    """Where the grid of a picture is: its upper left crossing in pixels, and its lines."""

    left: int
    top: int
    #: The number of lines from left to right, and from top to bottom.
    across: int
    down: int


def _draw(exercise: GraphExercise) -> tuple[Drawing, _Frame]:
    """Return the picture, and where its grid is."""
    lowest, highest, bottom, top = _window(exercise.points)
    frame = _Frame(_LEFT, _TOP, highest - lowest + 1, top - bottom + 1)
    right, foot = _LEFT + (highest - lowest) * _CELL, _TOP + (top - bottom) * _CELL

    def at(x: int, y: int) -> Point:
        """Return the middle of the pixel at these lengths from the upper left corner."""
        return x * UNIT + UNIT // 2, y * UNIT + UNIT // 2

    def place(x: int, y: int) -> Point:
        """Return the place of a point of the plane."""
        return at(_LEFT + (x - lowest) * _CELL, _TOP + (top - y) * _CELL)

    grid = _GRID * UNIT
    strokes = [
        Stroke((place(x, bottom), place(x, top)), grid, _GRID_GRAY)
        for x in range(lowest, highest + 1)
    ]
    strokes += [
        Stroke((place(lowest, y), place(highest, y)), grid, _GRID_GRAY)
        for y in range(bottom, top + 1)
    ]
    # The two axes, each with an arrow beyond the grid and its letter behind that.
    half, back = _HEAD
    zero = place(0, 0)
    tip = at(right + _OVER, 0)[0], zero[1]
    barbs = tuple((tip[0] - back * UNIT, tip[1] + side * half * UNIT) for side in (-1, 1))
    strokes += [
        Stroke((place(lowest, 0), tip), _AXIS * UNIT, _AXIS_GRAY),
        Stroke((barbs[0], tip, barbs[1]), _AXIS * UNIT, _AXIS_GRAY),
    ]
    peak = zero[0], at(0, _TOP - _OVER)[1]
    barbs = tuple((peak[0] + side * half * UNIT, peak[1] + back * UNIT) for side in (-1, 1))
    strokes += [
        Stroke((place(0, bottom), peak), _AXIS * UNIT, _AXIS_GRAY),
        Stroke((barbs[0], peak, barbs[1]), _AXIS * UNIT, _AXIS_GRAY),
    ]
    # The numbers: under the lowest line of the grid, and to the left of its first line.
    for x in range(lowest, highest + 1):
        text = str(x)
        strokes += _text(text, _LEFT + (x - lowest) * _CELL - (_wide(text) - 1) // 2, foot + _DROP)
    for y in range(bottom, top + 1):
        text = str(y)
        strokes += _text(
            text, _LEFT - _GAP - _wide(text), _TOP + (top - y) * _CELL - (_TEXT - 1) // 2
        )
    # The letter x stands with its middle on its axis; the tail of the y ends above its arrow.
    strokes += _text("x", right + _OVER + _LETTER, _TOP + top * _CELL - 2 * _TEXT // 3)
    strokes += _text("y", _LEFT - lowest * _CELL - (_wide("y") - 1) // 2, _MARGIN - _TEXT // 4)
    curve = tuple(place(x, y) for x, y in exercise.points)
    strokes.append(Stroke(curve, _CURVE * UNIT))
    # A dot at each end: the end points belong to the graph.
    strokes += [Stroke((end, (end[0] + 1, end[1])), _DOT * UNIT) for end in (curve[0], curve[-1])]
    width = right + _OVER + _LETTER + _wide("x") + _MARGIN
    return Drawing(width, foot + _DROP + _TEXT + _MARGIN, tuple(strokes)), frame


# --------------------------------------------------------------------------
# The picture, read again from its pixels
# --------------------------------------------------------------------------

_WHITE = 255
#: Darker than this is the ink of a number; darker than the next, an axis or the graph;
#: and darker than the last, the graph alone.
_INK = 128
_SHADED = 160
_HEAVY = 64
#: The graph is read at a grid line as a whole number or a half when it lies no farther
#: from one than this share of a cell, and half-way between two lines it lies no
#: farther than the second share from the straight line between them.
_NEAR = Fraction(1, 8)
_STRAIGHT = Fraction(1, 16)

#: A shape of dark pixels, each given by its place in the smallest box around them.
_Shape = tuple[Point, ...]


def _shape(gray: bytes, wide: int, columns: range, rows: range) -> _Shape:
    """Return the pixels of a part of a picture that are as dark as the ink of a number."""
    dark = [(x, y) for y in rows for x in columns if gray[y * wide + x] < _INK]
    if not dark:
        return ()
    left, top = min(x for x, _ in dark), min(y for _, y in dark)
    return tuple((x - left, y - top) for x, y in dark)


_KNOWN: dict[_Shape, int] = {}


def _known() -> dict[_Shape, int]:
    """Return every number that a grid line can carry, by the shape of its pixels."""
    if not _KNOWN:
        wide, high = _WIDEST + 2 * _PEN, _TEXT + 2 * _PEN
        for number in _NUMBERS:
            alone = Drawing(wide, high, tuple(_text(str(number), _PEN, _PEN)))
            _KNOWN[_shape(pixels(alone), wide, range(wide), range(high))] = number
        if len(_KNOWN) != len(_NUMBERS):
            raise VerificationError("two numbers of a grid have the same pixels")
    return _KNOWN


def _runs(gray: bytes, wide: int, x: int, rows: range) -> list[tuple[int, int]]:
    """Return the parts of a column of pixels that are as dark as the graph, each by its ends."""
    found: list[tuple[int, int]] = []
    for y in rows:
        if gray[y * wide + x] < _HEAVY:
            if found and found[-1][1] == y - 1:
                found[-1] = (found[-1][0], y)
            else:
                found.append((y, y))
    return found


def _read(drawing: Drawing, frame: _Frame) -> dict[int, Fraction]:
    """Return what the pixels of a picture show: f at every whole x that the graph covers.

    The numbers of the grid lines are read from the pixels as well, and so is the
    place of the two axes.
    """
    known = _known()  # before the pixels of the picture: only the latest drawing is kept
    gray, wide = pixels(drawing), drawing.width
    columns = [frame.left + _CELL * line for line in range(frame.across)]
    rows = [frame.top + _CELL * line for line in range(frame.down)]
    span, drop = range(columns[0], columns[-1] + 1), range(rows[0], rows[-1] + 1)

    def number(columns: range, rows: range) -> int:
        found = known.get(_shape(gray, wide, columns, rows))
        if found is None:
            raise VerificationError("a number at the grid of the picture cannot be read")
        return found

    # Every line of the grid is there from end to end, and its number stands at it.
    if any(gray[y * wide + x] == _WHITE for x in columns for y in drop) or any(
        gray[y * wide + x] == _WHITE for y in rows for x in span
    ):
        raise VerificationError("a line of the grid is missing in the picture")
    # A number stands in the strip under the grid or in the strip to its left, nearer to
    # its own line than to the next one.
    near = range(1 - _CELL // 2, _CELL // 2)
    under = range(rows[-1] + _DROP - _PEN, rows[-1] + _DROP + _TEXT + _PEN)
    beside = range(columns[0] - _GAP - _WIDEST - _PEN, columns[0] - _GAP + _PEN)
    across = [number(range(x + near.start, x + near.stop), under) for x in columns]
    down = [number(beside, range(y + near.start, y + near.stop)) for y in rows]
    if any(b - a != 1 for a, b in pairwise(across)) or any(a - b != 1 for a, b in pairwise(down)):
        raise VerificationError(f"the grid of the picture is numbered {across} and {down}")
    # The axes are the two lines that are dark from end to end, and they carry the 0.
    upright = [
        at
        for at, x in zip(across, columns, strict=True)
        if all(gray[y * wide + x] < _SHADED for y in drop)
    ]
    level = [
        at
        for at, y in zip(down, rows, strict=True)
        if all(gray[y * wide + x] < _SHADED for x in span)
    ]
    if (upright, level) != ([0], [0]):
        raise VerificationError(f"the axes of the picture are at x = {upright} and y = {level}")

    def height(x: int) -> Fraction | None:
        """Return where the graph is in a column of pixels, by the numbers of the grid."""
        found = _runs(gray, wide, x, drop)
        if len(found) > 1:
            raise VerificationError("the graph of the picture has two heights at one x")
        if not found:
            return None
        first, last = found[0]
        return down[0] - Fraction(first + last - 2 * rows[0], 2 * _CELL)

    values: dict[int, Fraction] = {}
    for at, x in zip(across, columns, strict=True):
        seen = height(x)
        if seen is None:
            continue
        values[at] = Fraction(round(2 * seen), 2)
        if abs(seen - values[at]) > _NEAR:
            raise VerificationError(f"the graph of the picture is at {float(seen)} at x = {at}")
    if not values or sorted(values) != list(range(min(values), max(values) + 1)):
        raise VerificationError(f"the graph of the picture covers {sorted(values)}")
    for at, x in zip(across, columns, strict=True):
        if at in values and at + 1 in values:
            seen, straight = height(x + _CELL // 2), (values[at] + values[at + 1]) / 2
            if seen is None or abs(seen - straight) > _STRAIGHT:
                raise VerificationError(f"the graph of the picture bends after x = {at}")
    return values


def _corners(values: Mapping[int, Fraction]) -> tuple[tuple[int, Fraction], ...]:
    """Return the two ends of a graph and the points between them at which its slope changes."""
    places = sorted(values)
    return tuple(
        (x, values[x])
        for x in places
        if x in (places[0], places[-1]) or values[x] - values[x - 1] != values[x + 1] - values[x]
    )


def graph_svg(exercise: GraphExercise) -> str:
    """Return the picture for a page: the strokes that a model gets as pixels."""
    return svg(_draw(exercise)[0], graph_description(exercise))


def checked_graph(exercise: GraphExercise) -> Drawing:
    """Return the picture of a question, once its pixels give the same graph and answer.

    The graph that the pixels show must have the corner points of the question,
    which the question in words names, and the answer is computed again from the
    heights that were read.
    """
    drawing, frame = _draw(exercise)
    values = _read(drawing, frame)
    seen = _corners(values)
    if seen != tuple((x, Fraction(y)) for x, y in exercise.points):
        shown = ", ".join(f"({x}, {y})" for x, y in seen)
        raise VerificationError(f"{exercise.id}: the picture shows {shown}")
    again = str(_by_steps(values, exercise))
    if again != exercise.answer:
        raise VerificationError(f"{exercise.id}: {again} from the picture, not {exercise.answer}")
    return drawing


@dataclass(frozen=True, slots=True)
class GraphPicture:
    """A question with its picture, as a model gets it."""

    exercise: GraphExercise
    #: The PNG file as a data address, and the digest of its size and its pixels.
    address: str
    digest: str


_DRAWN: dict[str, tuple[GraphPicture, ...]] = {}


def graph_pictures(edition: Edition) -> tuple[GraphPicture, ...]:
    """Return the questions of the test with their pictures, each read again from its pixels.

    They are kept for the digest of the edition: a session that builds the test
    for several models draws them once.
    """
    found = _DRAWN.get(edition.sha256)
    if found is None:
        drawn = []
        for exercise in graph_exercises(edition):
            drawing = checked_graph(exercise)
            file = base64.b64encode(png(drawing)).decode("ascii")
            address = f"data:image/png;base64,{file}"
            drawn.append(GraphPicture(exercise, address, pixel_digest(drawing)))
        found = _DRAWN[edition.sha256] = tuple(drawn)
    return found
