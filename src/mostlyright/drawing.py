"""Line drawings that are the same on every computer.

A drawing is a list of strokes: lines of one width with round ends, black or
in a lighter shade.  A model gets it as pixels in a PNG file, and a page shows
the same strokes as SVG.
The pixels are computed with whole numbers only.  No font, no graphics library
and no rounding by a processor takes part, so anyone who builds a drawing again
gets the same pixels, and their digest proves it.
"""

from __future__ import annotations

import hashlib
import struct
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from html import escape
from itertools import groupby, pairwise
from math import isqrt

#: Lengths are counted in units, this many to a pixel.
UNIT = 64

#: Every row of pixels is computed from this many rows of samples.  Along a row
#: nothing is sampled: the length that a stroke covers is exact.
_ROWS = 4

_WHITE = 255

Point = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Stroke:
    """A line through two points or more, with round ends and corners.

    It is black unless ``gray`` says how light it is: 0 is black, and 255 would be
    the white of the paper.
    """

    points: tuple[Point, ...]
    width: int
    gray: int = 0


@dataclass(frozen=True, slots=True)
class Drawing:
    """Strokes on white paper; the width and the height are in pixels."""

    width: int
    height: int
    strokes: tuple[Stroke, ...]


# --------------------------------------------------------------------------
# Characters
# --------------------------------------------------------------------------

#: The box of a character: its width, its height, and the step to the next one.
_WIDE, _HIGH, _STEP = 60, 100, 78

#: The strokes of every character, each through a few points of its box: "x,y x,y ...",
#: with a slash between two strokes.
_SHAPES = {
    "0": (
        "56,50 55,65 51,78 45,88 38,95 30,97 22,95 15,88 9,78 5,65 4,50 5,35 9,22 15,12 22,5 "
        "30,3 38,5 45,12 51,22 55,35 56,50"
    ),
    "1": "11,21 34,3 34,97",
    "2": "5,24 8,16 14,9 21,5 30,3 39,5 46,9 52,16 55,24 55,34 52,42 5,97 56,97",
    "3": (
        "8,14 13,8 20,4 28,3 36,4 43,8 48,14 51,22 51,30 48,38 43,44 36,48 28,49 37,50 45,55 "
        "51,61 54,69 54,77 51,85 45,91 37,96 28,97 19,96 11,91 5,85"
    ),
    "4": "43,97 43,3 4,71 57,71",
    "5": (
        "51,3 13,3 9,46 14,41 22,36 30,35 39,37 46,43 51,50 54,60 55,70 52,80 47,88 40,94 "
        "32,97 24,96 16,93 9,86"
    ),
    "6": (
        "47,4 34,9 22,19 13,33 7,49 5,66 5,67 7,77 11,86 18,93 26,97 34,97 42,93 49,86 53,77 "
        "55,67 53,57 49,48 42,41 34,37 26,37 18,41 11,48 7,57 5,67"
    ),
    "7": "4,3 56,3 23,97",
    "8": (
        "30,49 23,48 17,44 12,38 9,30 9,22 12,14 17,8 23,4 30,3 37,4 43,8 48,14 51,22 51,30 "
        "48,38 43,44 37,48 30,49 / 30,49 38,50 45,54 51,59 55,66 56,73 55,80 51,87 45,92 "
        "38,96 30,97 22,96 15,92 9,87 5,80 4,73 5,66 9,59 15,54 22,50 30,49"
    ),
    "9": (
        "13,96 26,91 38,81 47,67 53,51 55,34 55,33 53,23 49,14 42,7 34,3 26,3 18,7 11,14 7,23 "
        "5,33 7,43 11,52 18,59 26,63 34,63 42,59 49,52 53,43 55,33"
    ),
    "A": "3,97 30,3 57,97 / 13,63 47,63",
    "B": (
        "8,97 8,3 31,3 39,4 45,8 50,14 53,21 53,29 50,36 45,42 39,46 31,47 8,47 / 31,47 39,48 "
        "46,52 51,57 55,64 56,72 55,80 51,87 46,92 39,96 31,97 8,97"
    ),
    "C": (
        "53,15 46,7 37,3 29,4 20,9 13,17 8,29 5,43 5,57 8,71 13,83 20,91 29,96 37,97 46,93 53,85"
    ),
    "-": "9,52 51,52",
    "x": "8,36 52,97 / 52,36 8,97",
    "y": "6,36 30,92 / 54,36 16,124",
}


def _strokes(shape: str) -> tuple[tuple[Point, ...], ...]:
    lines = []
    for line in shape.split("/"):
        places = [point.split(",") for point in line.split()]
        lines.append(tuple((int(x), int(y)) for x, y in places))
    return tuple(lines)


_CHARACTERS = {character: _strokes(shape) for character, shape in _SHAPES.items()}


def written(text: str, height: int, center: Point) -> list[tuple[Point, ...]]:
    """Return the lines of a text around a point.

    A text holds digits, the minus sign and the letters A, B, C, x and y; the tail of
    a y reaches below the height of the text.
    """
    left, top = center[0] - width_of(text, height) // 2, center[1] - height // 2
    return [
        tuple(
            (left + (x + place * _STEP) * height // _HIGH, top + y * height // _HIGH)
            for x, y in line
        )
        for place, character in enumerate(text)
        for line in _CHARACTERS[character]
    ]


def width_of(text: str, height: int) -> int:
    """Return the width of a text of this height, without the space after its last character."""
    return ((len(text) - 1) * _STEP + _WIDE) * height // _HIGH


# --------------------------------------------------------------------------
# Pixels
# --------------------------------------------------------------------------


def _within(factor: int, low: int, high: int) -> tuple[int, int] | None:
    """Return the whole numbers u with low <= u * factor <= high, as first and last.

    None stands for no such number; when the factor is 0 and every number
    fits, the two are farther apart than any drawing is wide.
    """
    if factor == 0:
        return (-(1 << 40), 1 << 40) if low <= 0 <= high else None
    if factor < 0:
        factor, low, high = -factor, -high, -low
    first, last = -(-low // factor), high // factor
    return (first, last) if first <= last else None


def _covered(a: Point, b: Point, radius: int, row: int) -> tuple[int, int] | None:
    """Return the part of a row that a straight stroke with round ends covers."""
    parts = []
    for x, y in (a, b):
        rest = radius * radius - (row - y) ** 2
        if rest >= 0:
            half = isqrt(rest)
            parts.append((x - half, x + half))
    dx, dy = b[0] - a[0], b[1] - a[1]
    square = dx * dx + dy * dy
    if square:
        # The points beside the line itself: at most a radius away from it, and
        # not before its beginning or behind its end.
        down = row - a[1]
        reach = isqrt(radius * radius * square)
        beside = _within(dy, down * dx - reach, down * dx + reach)
        along = _within(dx, -down * dy, square - down * dy)
        if beside is not None and along is not None:
            first, last = max(beside[0], along[0]), min(beside[1], along[1])
            if first <= last:
                parts.append((a[0] + first, a[0] + last))
    # The shape has no hollow, so its parts in one row join.
    return (min(p[0] for p in parts), max(p[1] for p in parts)) if parts else None


def _straight(drawing: Drawing) -> Iterator[tuple[Point, Point, int, int]]:
    for stroke in drawing.strokes:
        radius = stroke.width // 2
        for a, b in pairwise(stroke.points):
            yield a, b, radius, stroke.gray


def _joined(parts: list[tuple[int, int]]) -> Iterator[tuple[int, int]]:
    """Yield the parts of a row from left to right, those that overlap as one."""
    first, last = 0, -1
    for start, end in sorted(parts):
        if last < first:
            first, last = start, end
        elif start <= last:
            last = max(last, end)
        else:
            yield first, last
            first, last = start, end
    if last >= first:
        yield first, last


@lru_cache(maxsize=1)  # what follows a drawing (a check, a digest, a file) needs the same pixels
def pixels(drawing: Drawing) -> bytes:
    """Return the drawing as gray values, one byte for each pixel, row by row from the top."""
    wide, high = drawing.width * UNIT, drawing.height
    # The straight strokes that reach each row of pixels.
    reached: list[list[tuple[Point, Point, int, int]]] = [[] for _ in range(high)]
    for a, b, radius, gray in _straight(drawing):
        top = (min(a[1], b[1]) - radius) // UNIT
        bottom = (max(a[1], b[1]) + radius) // UNIT
        for y in range(max(top, 0), min(bottom, high - 1) + 1):
            reached[y].append((a, b, radius, gray))
    full = UNIT * _ROWS
    empty = bytes([_WHITE]) * drawing.width
    picture = bytearray()
    for y, here in enumerate(reached):
        line = bytearray(empty)
        # The strokes of each shade are laid on the paper together, and where two
        # shades meet in a pixel, the darker one shows.
        for gray in sorted({shade for _, _, _, shade in here}):
            cover: dict[int, int] = {}
            for sample in range(_ROWS):
                row = y * UNIT + (2 * sample + 1) * UNIT // (2 * _ROWS)
                found = [
                    part
                    for a, b, r, shade in here
                    if shade == gray and (part := _covered(a, b, r, row)) is not None
                ]
                for start, end in _joined(found):
                    left, right = max(start, 0), min(end, wide)
                    for x in range(left // UNIT, (right - 1) // UNIT + 1):
                        inside = min(right, (x + 1) * UNIT) - max(left, x * UNIT)
                        cover[x] = cover.get(x, 0) + inside
            for x, part in cover.items():
                line[x] = min(line[x], _WHITE - ((_WHITE - gray) * part + full // 2) // full)
        picture += line
    return bytes(picture)


def pixel_digest(drawing: Drawing) -> str:
    """Return the SHA-256 digest of the size and the pixels of a drawing."""
    size = f"{drawing.width}x{drawing.height}:".encode("ascii")
    return hashlib.sha256(size + pixels(drawing)).hexdigest()


def _chunk(kind: bytes, content: bytes) -> bytes:
    checked = kind + content
    return struct.pack(">I", len(content)) + checked + struct.pack(">I", zlib.crc32(checked))


def png(drawing: Drawing) -> bytes:
    """Return the drawing as a PNG file in shades of gray.

    The pixels are always the same; how a computer packs them into the file
    depends on its zlib library, so files may differ where drawings do not.
    """
    gray = pixels(drawing)
    rows = b"".join(
        b"\0" + gray[start : start + drawing.width] for start in range(0, len(gray), drawing.width)
    )
    header = struct.pack(">IIBBBBB", drawing.width, drawing.height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(rows))
        + _chunk(b"IEND", b"")
    )


# --------------------------------------------------------------------------
# SVG
# --------------------------------------------------------------------------


def svg(drawing: Drawing, description: str) -> str:
    """Return the drawing for a page: the same strokes, in the colour of the text around it.

    The description is what a reader hears who cannot see the picture.  Every
    stroke is a path of its own: where two strokes of one path cross, a browser
    can leave the crossing too light.  Strokes of a lighter shade are a group that
    lets the page shine through as a whole, so their crossings are no darker.
    """
    groups = []
    for (width, gray), strokes in groupby(
        drawing.strokes, key=lambda stroke: (stroke.width, stroke.gray)
    ):
        paths = []
        for stroke in strokes:
            x, y = stroke.points[0]
            way = " ".join(f"{b[0] - a[0]} {b[1] - a[1]}" for a, b in pairwise(stroke.points))
            paths.append(f'<path d="M{x} {y}l{way}"/>')
        light = f' opacity="0.{(_WHITE - gray) * 100 // _WHITE:02}"' if gray else ""
        groups.append(f'<g stroke-width="{width}"{light}>{"".join(paths)}</g>')
    return (
        f'<svg viewBox="0 0 {drawing.width * UNIT} {drawing.height * UNIT}" '
        f'width="{drawing.width}" height="{drawing.height}" role="img" '
        f'aria-label="{escape(description, quote=True)}" fill="none" stroke="currentColor" '
        f'stroke-linecap="round" stroke-linejoin="round">{"".join(groups)}</svg>'
    )
