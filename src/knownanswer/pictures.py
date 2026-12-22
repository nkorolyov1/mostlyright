"""The picture test: questions whose numbers have to be read from a picture.

A student who gets stuck on an exercise often sends a photo of it to a
chatbot.  The arithmetic may be easy and the answer still wrong, because the
model misread the picture.  This test measures how often that happens.

Its pictures show number lines: marks at equal steps, two of them with their
number, and three arrows A, B and C.  The number at each arrow is asked for.
There are three levels: a short line; a longer one, which can stand upright;
and a sheet with four lines, turned a little as on a photo, with a question
about one of them.  Every question is put twice, in two separate requests:

* with the picture, so that the marks have to be counted in it;
* in words, with everything that has to be read from the picture written out.

Both have the same answer and need the same arithmetic.  A model that is right
in words and wrong with the picture has most likely misread the picture.

The lines depend only on the name and the salt of an edition, and their
pictures are drawn by this project (see `knownanswer.drawing`), without any
sheet, book or photo of others.  Before a picture is used, its marks and arrows
are counted again in its pixels, and the numbers are computed a second time
from that count.
"""

from __future__ import annotations

import base64
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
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
from .prng import Rng
from .questions import LEVELS
from .questions.base import SEED_WORD, VerificationError

#: The version of the test: its pictures, its wording and its choice of numbers.
#: A change to any of them needs a new version, and results of different versions
#: are not mixed.
PICTURE_VERSION = "1"

#: The number of pictures at each level.
PER_LEVEL = 40

#: The two ways of putting a question.  In the logs of this test they stand in the
#: place of the subject.
PICTURE = "picture"
WORDS = "words"
ASKED = {PICTURE: PER_LEVEL * len(LEVELS), WORDS: PER_LEVEL * len(LEVELS)}

#: The name of the type of question, as the logs record it.
TEMPLATE = "number_line"

#: Under this key a log holds the record of the lines of a question.
RECORD = "exercise"

LETTERS = ("A", "B", "C")

#: The direction of a line: so far to the right, so far down, and the length of
#: that step.  All three are whole numbers, so nothing is ever rounded.
Turn = tuple[int, int, int]
FLAT: Turn = (1, 0, 1)
UPRIGHT: Turn = (0, 1, 1)
#: The slopes of a sheet that was photographed by hand, from 4 to 11 degrees.
SLOPES: tuple[Turn, ...] = (
    *((364, 27, 365), (264, 23, 265), (180, 19, 181), (144, 17, 145), (84, 13, 85)),
    *((364, -27, 365), (264, -23, 265), (180, -19, 181), (144, -17, 145), (84, -13, 85)),
    *((60, 11, 61), (60, -11, 61)),
)


@dataclass(frozen=True, slots=True)
class NumberLine:
    """Marks at equal steps, two of them with their number, and three arrows.

    Marks are counted from 1, beginning at the left end, or at the top of an
    upright line.
    """

    marks: int
    #: The number of the first mark, and what is added from one mark to the next.
    first: int
    step: int
    #: The marks that carry their number, and the marks at the arrows A, B and C.
    printed: tuple[int, int]
    arrows: tuple[int, int, int]
    #: The distance between two marks, in pixels.
    spacing: int

    def number(self, mark: int) -> int:
        """Return the number that belongs to a mark."""
        return self.first + self.step * (mark - 1)

    @property
    def pair(self) -> frozenset[int]:
        """Return the two printed numbers."""
        return frozenset(self.number(mark) for mark in self.printed)


@dataclass(frozen=True, slots=True)
class Exercise:
    """A picture of one number line or of a sheet with several, and which line is asked about."""

    id: str
    level: int
    #: The lines of the picture, from top to bottom, and the direction of all of them.
    lines: tuple[NumberLine, ...]
    turn: Turn
    #: The line that is asked about, counted from 1.
    asked: int

    @property
    def line(self) -> NumberLine:
        """Return the line that is asked about."""
        return self.lines[self.asked - 1]

    @property
    def answer(self) -> str:
        """Return the numbers at the arrows, as a reference answer is written."""
        return "(" + ", ".join(str(self.line.number(mark)) for mark in self.line.arrows) + ")"

    @property
    def spec(self) -> AnswerSpec:
        """Return what the checker needs to check an answer."""
        return AnswerSpec(
            kind="tuple",
            reference=self.answer,
            variables=(),
            names=LETTERS,
            integrand=None,
            forbid=(),
            points_key=self.id,
        )

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> Exercise:
        """Build a question from the record of it in a log or in a report."""
        lines = []
        for line in record["lines"]:
            one, two = line["printed"]
            a, b, c = line["arrows"]
            lines.append(
                NumberLine(
                    marks=int(line["marks"]),
                    first=int(line["first"]),
                    step=int(line["step"]),
                    printed=(int(one), int(two)),
                    arrows=(int(a), int(b), int(c)),
                    spacing=int(line["spacing"]),
                )
            )
        right, down, length = record["turn"]
        return cls(
            id=str(record["id"]),
            level=int(record["level"]),
            lines=tuple(lines),
            turn=(int(right), int(down), int(length)),
            asked=int(record["asked"]),
        )


# --------------------------------------------------------------------------
# Choosing the numbers
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Kind:
    """What the pictures of a level have in common; ranges are given by their two ends."""

    #: The number of lines in the picture.
    lines: int
    marks: tuple[int, int]
    #: The number of steps between the two printed numbers of a line.
    apart: tuple[int, int]
    steps: tuple[int, ...]
    #: Every number is a multiple of this one; 0 stands for the step itself.
    multiple: int
    #: Numbers usually grow to the right, or upwards.  On this many of four lines
    #: they grow the other way.
    against: int
    #: The directions, each as likely as the others.
    turns: tuple[Turn, ...]


_KINDS = {
    1: _Kind(1, (8, 11), (4, 5), (10, 20, 50, 100), 0, 0, (FLAT,)),
    2: _Kind(1, (12, 21), (3, 8), (5, 20, 25, 50, 200, 250), 0, 1, (FLAT, FLAT, UPRIGHT)),
    3: _Kind(4, (10, 17), (3, 9), (5, 15, 25, 40, 75, 125, 150, 250), 5, 1, SLOPES),
}

#: The largest number on a line, the longest line and the distances between two
#: marks; the last two in pixels.
_LARGEST = 9_999
_LONGEST = 860
_SPACING = (42, 60)


def _line(rng: Rng, kind: _Kind, turn: Turn) -> NumberLine:
    while True:
        marks, apart = rng.randint(*kind.marks), rng.randint(*kind.apart)
        if apart > marks - 2:
            continue
        step = rng.choice(kind.steps)
        multiple = kind.multiple or step
        lowest = multiple * rng.randint(0, _LARGEST // multiple)
        highest = lowest + step * (marks - 1)
        if highest > _LARGEST:
            continue
        # The first mark is the left one or the top one.
        falling = rng.chance(kind.against, 4) != (turn == UPRIGHT)
        left = rng.randint(1, marks - apart)
        printed = (left, left + apart)
        free = [mark for mark in range(1, marks + 1) if mark not in printed]
        arrows = sorted(rng.sample(free, len(LETTERS)))
        if not any(printed[0] < mark < printed[1] for mark in arrows):
            continue  # at least one arrow points between the printed numbers
        return NumberLine(
            marks=marks,
            first=highest if falling else lowest,
            step=-step if falling else step,
            printed=printed,
            arrows=(arrows[0], arrows[1], arrows[2]),
            spacing=rng.randint(_SPACING[0], min(_SPACING[1], _LONGEST // (marks - 1))),
        )


_MADE: dict[str, tuple[Exercise, ...]] = {}


def exercises(edition: Edition) -> tuple[Exercise, ...]:
    """Return the questions of the test that belongs to an edition; the levels alternate.

    No two lines of the test have the same pair of printed numbers.
    """
    found = _MADE.get(edition.sha256)
    if found is None:
        made: list[Exercise] = []
        taken: set[frozenset[int]] = set()
        rng = Rng(SEED_WORD, f"pictures-{PICTURE_VERSION}", edition.name, edition.salt)
        for place in range(ASKED[PICTURE]):
            level = LEVELS[place % len(LEVELS)]
            kind = _KINDS[level]
            turn = rng.choice(kind.turns)
            lines: list[NumberLine] = []
            while len(lines) < kind.lines:
                line = _line(rng, kind, turn)
                if line.pair not in taken:
                    taken.add(line.pair)
                    lines.append(line)
            key = f"{edition.name}/{TEMPLATE}/{place:03}"
            made.append(Exercise(key, level, tuple(lines), turn, rng.randint(1, len(lines))))
        found = _MADE[edition.sha256] = tuple(made)
    return found


# --------------------------------------------------------------------------
# The question, with the picture and in words
# --------------------------------------------------------------------------

_ASK = "Which numbers belong to the marks at the arrows A, B and C?"

#: The instruction on the form of the answer, the same for both ways of asking.
FORM_HINT = (
    "Give the three numbers in this order, inside brackets and without thousands separators, "
    "for example (120, 150, 260)."
)

_NUMBER_WORDS = {2: "two", 3: "three", 4: "four"}


def picture_prompt(exercise: Exercise) -> str:
    """Return the question that goes with the picture; the picture holds all the numbers."""
    if len(exercise.lines) == 1:
        return (
            "The picture shows a number line. Its marks are at equal steps, and two of them "
            f"carry their number. {_ASK}"
        )
    return (
        f"The picture shows {_NUMBER_WORDS[len(exercise.lines)]} number lines, 1 to "
        f"{len(exercise.lines)}. The marks of each line are at equal steps, and two of them "
        f"carry their number. Look at line {exercise.asked}. {_ASK}"
    )


def _ordinal(number: int) -> str:
    ending = "th" if number in range(11, 14) else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{ending}"


def _described(name: str, exercise: Exercise) -> str:
    """Return everything that has to be read from the picture to answer, in words."""
    line, end = exercise.line, "top" if exercise.turn == UPRIGHT else "left"
    one, two = line.printed
    a, b, c = (_ordinal(mark) for mark in line.arrows)
    return (
        f"{name} has {line.marks} marks at equal steps. Counted from the {end}, "
        f"the {_ordinal(one)} mark is {line.number(one)} and the {_ordinal(two)} mark is "
        f"{line.number(two)}. The arrows A, B and C point at the {a}, the {b} and the {c} mark."
    )


def words_prompt(exercise: Exercise) -> str:
    """Return the question for a model that is not shown the picture."""
    name = "An upright number line" if exercise.turn == UPRIGHT else "A number line"
    return f"{_described(name, exercise)} {_ASK}"


def description(exercise: Exercise) -> str:
    """Return the picture in words, for a reader who cannot see it."""
    if len(exercise.lines) == 1:
        return words_prompt(exercise).removesuffix(f" {_ASK}")
    sheet = f"a sheet with {_NUMBER_WORDS[len(exercise.lines)]} number lines"
    return _described(f"Line {exercise.asked} of {sheet}", exercise)


def way_to_answer(exercise: Exercise) -> str:
    """Return how the numbers at the arrows are found, for a reader who learns it."""
    line = exercise.line
    one, two = line.printed
    low, high = sorted((line.number(one), line.number(two)))
    apart, step = two - one, abs(line.step)
    onward, back = "to the right", "to the left"
    if exercise.turn == UPRIGHT:
        onward, back = "further down", "further up"
    return (
        f"From {low} to {high} there are {apart} steps. {high} \u2212 {low} = {high - low}, and "
        f"{high - low} \u00f7 {apart} = {step}: each mark {onward if line.step > 0 else back} "
        f"adds {step}."
    )


# --------------------------------------------------------------------------
# The picture
# --------------------------------------------------------------------------

# Lengths in pixels.  "Across" is counted from a line towards its arrows; the
# printed numbers stand on the other side.
_LINE_WIDTH = 3
_OVER = 18  # a line goes on this far beyond its first and its last mark
_MARK = 15  # a mark reaches this far to both sides of the line
_TEXT = 24  # the height of numbers and letters; a number stays between the neighbours of its mark
_GAP = 12  # between a mark and its number, and between an arrow and its letter
_TIP, _TAIL = 21, 60  # where an arrow begins and ends
_HEAD = (7, 12)  # the head of an arrow: half its width, and its length
_ROW = 205  # from one line of a sheet to the next
_NAME = 60  # from the end of a line to the middle of its number, well apart from the first mark
_MARGIN = 34
_SMALLEST = 240  # no side of a picture is shorter


def _place(turn: Turn, along: int, across: int) -> Point:
    """Return a point given by its way along the lines and across them, in units."""
    right, down, length = turn
    return (right * along - down * across) // length, (down * along + right * across) // length


def _beside(text: str, turn: Turn) -> int:
    """Return how far a text reaches from its middle towards the line, in units."""
    right, down, length = turn
    wide, high = width_of(text, _TEXT * UNIT), _TEXT * UNIT
    return (wide * abs(down) + high * abs(right)) // (2 * length)


def _strokes(line: NumberLine, turn: Turn, row: int) -> Iterator[Stroke]:
    """Yield the strokes of a line that lies this far across, in units."""
    width = _LINE_WIDTH * UNIT

    def at(along: int, across: int) -> Point:
        return _place(turn, along, row + across)

    def text(characters: str, along: int, edge: int, side: int) -> Iterator[Stroke]:
        middle = at(along, side * (edge * UNIT + _beside(characters, turn)))
        for points in written(characters, _TEXT * UNIT, middle):
            yield Stroke(points, width)

    places = [mark * line.spacing * UNIT for mark in range(line.marks)]
    over = _OVER * UNIT
    yield Stroke((at(-over, 0), at(places[-1] + over, 0)), width)
    for place in places:
        yield Stroke((at(place, -_MARK * UNIT), at(place, _MARK * UNIT)), width)
    for mark in line.printed:
        yield from text(str(line.number(mark)), places[mark - 1], _MARK + _GAP, -1)
    tip, half, back = _TIP * UNIT, _HEAD[0] * UNIT, (_TIP + _HEAD[1]) * UNIT
    for mark, letter in zip(line.arrows, LETTERS, strict=True):
        place = places[mark - 1]
        yield Stroke((at(place, tip), at(place, _TAIL * UNIT)), width)
        yield Stroke((at(place - half, back), at(place, tip), at(place + half, back)), width)
        yield from text(letter, place, _TAIL + _GAP, 1)


def _draw(exercise: Exercise) -> tuple[Drawing, tuple[Point, ...]]:
    """Return the picture, and where the first mark of every line is in it."""
    turn, width = exercise.turn, _LINE_WIDTH * UNIT
    strokes = []
    for index, line in enumerate(exercise.lines):
        strokes += _strokes(line, turn, index * _ROW * UNIT)
        if len(exercise.lines) > 1:
            middle = _place(turn, -(_OVER + _NAME) * UNIT, index * _ROW * UNIT)
            strokes += [
                Stroke(points, width) for points in written(str(index + 1), _TEXT * UNIT, middle)
            ]
    # Everything is moved to the middle of a sheet with a margin around it.
    sides, moves = [], []
    for axis in (0, 1):
        values = [point[axis] for stroke in strokes for point in stroke.points]
        low, high = min(values), max(values)
        sides.append(max(-((low - high) // UNIT) + 2 * _MARGIN, _SMALLEST))
        moves.append((sides[-1] * UNIT - high - low) // 2)
    moved = tuple(
        Stroke(tuple((x + moves[0], y + moves[1]) for x, y in stroke.points), stroke.width)
        for stroke in strokes
    )
    starts = []
    for index in range(len(exercise.lines)):
        x, y = _place(turn, 0, index * _ROW * UNIT)
        starts.append((x + moves[0], y + moves[1]))
    return Drawing(sides[0], sides[1], moved), tuple(starts)


# --------------------------------------------------------------------------
# The second way: count in the finished picture
# --------------------------------------------------------------------------

_DARK = 128


@dataclass(frozen=True, slots=True)
class _Seen:
    """What the pixels show of a line: how many marks, and which have a number or an arrow."""

    marks: int
    printed: tuple[int, ...]
    arrows: tuple[int, ...]


def _dark_parts(
    drawing: Drawing, start: Point, turn: Turn, way: range, across: range, join: int
) -> Iterator[int]:
    """Walk beside a line and yield the middle of everything dark, by the way along the line.

    ``way`` is the way along the line, and ``across`` gives the distances from it
    that are looked at together; dark places that are at most ``join`` apart are
    one.  Lengths are in pixels.
    """
    gray = pixels(drawing)
    first = last = None
    for along in way:
        for side in across:
            dx, dy = _place(turn, along * UNIT, side * UNIT)
            x, y = (start[0] + dx) // UNIT, (start[1] + dy) // UNIT
            inside = 0 <= x < drawing.width and 0 <= y < drawing.height
            if inside and gray[y * drawing.width + x] < _DARK:
                if first is not None and last is not None and along - last > join:
                    yield (first + last) // 2
                    first = along
                first, last = along if first is None else first, along
                break
    if first is not None and last is not None:
        yield (first + last) // 2


def _count(drawing: Drawing, start: Point, line: NumberLine, turn: Turn) -> _Seen:
    """Return what the pixels show of a line."""
    end, step = (line.marks - 1) * line.spacing, line.spacing
    # A step beyond both ends, where a mark too many would be; the number of the line
    # on a sheet begins behind that.
    way = range(-step - 4, end + step + 5)
    marks = list(_dark_parts(drawing, start, turn, way, range(-_MARK + 4, -_MARK + 5), 1))
    if any(abs(b - a - step) > 1 for a, b in pairwise(marks)):
        raise VerificationError("the marks in the picture are not at equal steps")

    def nearest(place: int) -> int:
        index = min(range(len(marks)), key=lambda i: abs(marks[i] - place))
        if 4 * abs(marks[index] - place) > step:
            raise VerificationError("something in the picture stands between two marks")
        return index + 1

    reach = max(_beside(str(line.number(mark)), turn) for mark in line.printed) // UNIT
    beside = range(-_MARK - _GAP - 2 * reach, -_MARK - _GAP // 2, 2)
    farther = range(-2 * step, end + 2 * step + 1)  # a number can reach over the end of the line
    numbers = _dark_parts(drawing, start, turn, farther, beside, step // 2)
    shafts = _dark_parts(drawing, start, turn, way, range(_TAIL - 6, _TAIL - 5), 1)
    return _Seen(len(marks), tuple(map(nearest, numbers)), tuple(map(nearest, shafts)))


def picture_svg(exercise: Exercise) -> str:
    """Return the picture for a page: the strokes that a model gets as pixels."""
    return svg(_draw(exercise)[0], description(exercise))


def checked_drawing(exercise: Exercise) -> Drawing:
    """Return the picture of a question, once the count in its pixels gives the same answer.

    Every line of the picture is counted.  The numbers at the arrows of the line
    that is asked about are computed a second time, by proportion from its two
    printed numbers and from what was counted.
    """
    drawing, starts = _draw(exercise)
    seen = [
        _count(drawing, start, line, exercise.turn)
        for start, line in zip(starts, exercise.lines, strict=True)
    ]
    for line, found in zip(exercise.lines, seen, strict=True):
        if found != _Seen(line.marks, line.printed, line.arrows):
            raise VerificationError(f"{exercise.id}: the picture shows {found}, not {line}")
    line, found = exercise.line, seen[exercise.asked - 1]
    low, high = (line.number(mark) for mark in line.printed)
    one = Fraction(high - low, found.printed[1] - found.printed[0])
    again = ", ".join(str(low + one * (mark - found.printed[0])) for mark in found.arrows)
    if f"({again})" != exercise.answer:
        raise VerificationError(f"{exercise.id}: ({again}) from the picture, not {exercise.answer}")
    return drawing


@dataclass(frozen=True, slots=True)
class Picture:
    """A question with its picture, as a model gets it."""

    exercise: Exercise
    #: The PNG file as a data address, and the digest of its size and its pixels.
    address: str
    digest: str


_DRAWN: dict[str, tuple[Picture, ...]] = {}


def pictures(edition: Edition) -> tuple[Picture, ...]:
    """Return the questions of the test with their pictures, each counted again in its pixels.

    They are kept for the digest of the edition: a session that builds the test
    for several models draws them once.
    """
    found = _DRAWN.get(edition.sha256)
    if found is None:
        drawn = []
        for exercise in exercises(edition):
            drawing = checked_drawing(exercise)
            file = base64.b64encode(png(drawing)).decode("ascii")
            address = f"data:image/png;base64,{file}"
            drawn.append(Picture(exercise, address, pixel_digest(drawing)))
        found = _DRAWN[edition.sha256] = tuple(drawn)
    return found
