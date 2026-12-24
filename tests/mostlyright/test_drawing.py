"""The drawings: the pixels of a stroke, the characters, the PNG file and the SVG."""

from __future__ import annotations

import re
import struct
import zlib
from dataclasses import replace
from itertools import pairwise

import numpy as np
import pytest

from mostlyright.drawing import (
    UNIT,
    Drawing,
    Stroke,
    pixel_digest,
    pixels,
    png,
    svg,
    width_of,
    written,
)

TEXT = "0123456789ABC"


def _px(*places: tuple[float, float]) -> tuple[tuple[int, int], ...]:
    """Return points given in pixels as points in units."""
    return tuple((round(x * UNIT), round(y * UNIT)) for x, y in places)


def _gray(drawing: Drawing) -> np.ndarray:
    return np.frombuffer(pixels(drawing), dtype=np.uint8).reshape(drawing.height, drawing.width)


def _characters() -> Drawing:
    """Return every character, with a sloping line, a mark across it and a corner below them."""
    middle = (180 * UNIT, 25 * UNIT)
    strokes = [Stroke(points, 3 * UNIT) for points in written(TEXT, 24 * UNIT, middle)]
    strokes += [
        Stroke(_px((10, 78), (350, 52)), 3 * UNIT),
        Stroke(_px((178, 50), (181, 80)), 3 * UNIT),
        Stroke(_px((290, 88), (300, 70), (310, 88)), 5 * UNIT),
    ]
    return Drawing(360, 100, tuple(strokes))


def test_a_straight_stroke_covers_its_pixels_exactly() -> None:
    # Two pixels wide, in the middle of rows 4 and 5, from x = 10 to x = 20 with round ends.
    gray = _gray(Drawing(30, 10, (Stroke(_px((10, 5), (20, 5)), 2 * UNIT),)))
    assert (gray[4:6, 10:20] == 0).all()
    assert (gray[:3] == 255).all()
    assert (gray[7:] == 255).all()
    # The round ends reach one pixel farther and leave their corners light.
    assert ((gray[4:6, 9] > 0) & (gray[4:6, 9] < 255)).all()
    assert (gray[:, :9] == 255).all()
    # Half a pixel of a column is covered: half of the dark.
    half = _gray(Drawing(10, 12, (Stroke(_px((5.5, -3), (5.5, 20)), 2 * UNIT),)))
    assert (half[:, 5] == 0).all()
    assert (half[:, 4] == 255 - 128).all()
    assert (half[:, 6] == 255 - 128).all()


def test_the_pixels_agree_with_a_calculation_of_distances() -> None:
    """Compare every pixel with the share of 256 points in it that lie on a stroke."""
    drawing = _characters()
    fine = 16
    offsets = (np.arange(fine) + 0.5) / fine
    xs = (np.arange(drawing.width)[:, None] + offsets).ravel() * UNIT
    ys = (np.arange(drawing.height)[:, None] + offsets).ravel() * UNIT
    dark = np.zeros((len(ys), len(xs)), dtype=bool)
    for stroke in drawing.strokes:
        radius = stroke.width / 2
        for (ax, ay), (bx, by) in pairwise(stroke.points):
            near_x = (xs >= min(ax, bx) - radius) & (xs <= max(ax, bx) + radius)
            near_y = (ys >= min(ay, by) - radius) & (ys <= max(ay, by) + radius)
            x, y = np.meshgrid(xs[near_x], ys[near_y])
            dx, dy = bx - ax, by - ay
            along = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
            inside = np.hypot(x - ax - along * dx, y - ay - along * dy) <= radius
            dark[np.ix_(near_y, near_x)] |= inside
    share = dark.reshape(drawing.height, fine, drawing.width, fine).mean(axis=(1, 3))
    difference = np.abs(_gray(drawing) - 255 * (1 - share))
    # The rows are sampled four times, so an edge that is nearly level may be up to an
    # eighth of a pixel off.
    assert difference.max() <= 255 / 8 + 2
    assert difference.mean() < 1


def test_the_same_drawing_gives_the_same_pixels_everywhere() -> None:
    # A change of this digest changes every picture of the picture test: it then needs a
    # new version.
    assert pixel_digest(_characters()) == (
        "4d1b8f41423f727b29990a49f3b89310b33681b603b807dcf9bc1038d6103469"
    )


def test_a_stroke_beyond_the_edge_is_cut_off() -> None:
    outside = Drawing(20, 20, (Stroke(_px((-50, -50), (-10, -10)), 3 * UNIT),))
    assert (_gray(outside) == 255).all()
    across = _gray(Drawing(20, 20, (Stroke(_px((-50, 10), (70, 10)), 4 * UNIT),)))
    assert (across[8:12] == 0).all()
    assert (across[:7] == 255).all()


def test_a_text_stands_around_its_middle() -> None:
    for text in ("7", "150", "2380", TEXT):
        lines = written(text, 24 * UNIT, (0, 0))
        xs = [x for points in lines for x, _ in points]
        ys = [y for points in lines for _, y in points]
        wide = width_of(text, 24 * UNIT)
        assert -wide // 2 - 1 <= min(xs) < max(xs) <= wide // 2 + 1
        assert -12 * UNIT <= min(ys) < max(ys) <= 12 * UNIT
        # No character leans to one side by more than two pixels.
        assert abs(min(xs) + max(xs)) <= 4 * UNIT
    with pytest.raises(KeyError):
        written("D", 24 * UNIT, (0, 0))


def test_a_minus_sign_and_the_names_of_the_axes_can_be_written() -> None:
    """The characters that a grid needs besides the digits: -, x and y."""
    height = 24 * UNIT
    # A negative number is wider than the number by its sign, and the sign is one level stroke
    # at half the height of a digit.
    assert width_of("-7", height) > width_of("7", height)
    (sign,) = written("-", height, (0, 0))
    assert len({y for _, y in sign}) == 1
    assert abs(sign[0][1]) <= UNIT
    # The small letters begin lower than a digit, and only the tail of the y goes below the line.
    top_of_digit = min(y for points in written("7", height, (0, 0)) for _, y in points)
    for letter, below in (("x", False), ("y", True)):
        ys = [y for points in written(letter, height, (0, 0)) for _, y in points]
        assert min(ys) > top_of_digit + 4 * UNIT
        assert (max(ys) > 12 * UNIT) == below
    shown = {
        character: _gray(
            Drawing(
                40,
                48,
                tuple(
                    Stroke(points, 3 * UNIT)
                    for points in written(character, height, (20 * UNIT, 20 * UNIT))
                ),
            )
        ).astype(int)
        for character in (*TEXT, "-", "x", "y")
    }
    for one in ("-", "x", "y"):
        for other, pixels_of_other in shown.items():
            if one != other:
                assert np.abs(shown[one] - pixels_of_other).sum() > 25 * 255, (one, other)


def test_a_stroke_can_be_lighter_than_black() -> None:
    """A light line of a grid under a black line: each keeps its shade, the darker one on top."""
    light = Stroke(_px((2, 5.5), (28, 5.5)), UNIT, 200)
    dark = Stroke(_px((15.5, -3), (15.5, 20)), UNIT)
    gray = _gray(Drawing(30, 12, (light, dark)))
    assert (gray[5, 3:15] == 200).all()
    assert (gray[5, 16:27] == 200).all()
    assert (gray[:, 15] == 0).all()
    assert (gray[:5] == 255)[:, :15].all()
    # The order of the strokes does not matter, and two light strokes that cross are no
    # darker where they meet.
    assert pixels(Drawing(30, 12, (dark, light))) == gray.tobytes()
    crossed = _gray(Drawing(30, 12, (light, replace(dark, gray=200))))
    assert crossed[5, 15] == 200
    # Half a pixel of a column is covered: half of the way from white to the shade.
    half = _gray(Drawing(10, 12, (Stroke(_px((5.5, -3), (5.5, 20)), 2 * UNIT, 200),)))
    assert (half[:, 5] == 200).all()
    assert (half[:, 4] == 255 - 28).all()
    assert (half[:, 6] == 255 - 28).all()
    # A black stroke is what it was before strokes could have a shade.
    assert Stroke(_px((0, 0), (1, 1)), UNIT) == Stroke(_px((0, 0), (1, 1)), UNIT, 0)


def test_every_character_looks_different() -> None:
    found = {
        character: _gray(
            Drawing(
                40,
                40,
                tuple(
                    Stroke(points, 3 * UNIT)
                    for points in written(character, 24 * UNIT, (20 * UNIT, 20 * UNIT))
                ),
            )
        ).astype(int)
        for character in TEXT
    }
    for one in TEXT:
        for other in TEXT:
            if one < other:
                # The two most alike, 8 and B, differ in the dark of more than 25 pixels.
                assert np.abs(found[one] - found[other]).sum() > 25 * 255, (one, other)


def test_the_file_holds_the_pixels() -> None:
    drawing = _characters()
    file = png(drawing)
    assert file[:8] == b"\x89PNG\r\n\x1a\n"
    chunks, at = {}, 8
    while at < len(file):
        (size,) = struct.unpack(">I", file[at : at + 4])
        kind, content = file[at + 4 : at + 8], file[at + 8 : at + 8 + size]
        (checksum,) = struct.unpack(">I", file[at + 8 + size : at + 12 + size])
        assert checksum == zlib.crc32(kind + content)
        chunks[kind] = content
        at += 12 + size
    assert list(chunks) == [b"IHDR", b"IDAT", b"IEND"]
    assert struct.unpack(">IIBBBBB", chunks[b"IHDR"]) == (360, 100, 8, 0, 0, 0, 0)
    rows = np.frombuffer(zlib.decompress(chunks[b"IDAT"]), dtype=np.uint8).reshape(100, 361)
    assert (rows[:, 0] == 0).all()  # no filter in any row
    assert rows[:, 1:].tobytes() == pixels(drawing)


def test_the_page_gets_the_same_strokes() -> None:
    drawing = _characters()
    text = svg(drawing, 'A "drawing" of <characters> & lines')
    assert text.startswith(f'<svg viewBox="0 0 {360 * UNIT} {100 * UNIT}" width="360" height="100"')
    assert 'aria-label="A &quot;drawing&quot; of &lt;characters&gt; &amp; lines"' in text
    found = []
    for width, group in re.findall(r'<g stroke-width="(\d+)">(.*?)</g>', text):
        for start, steps in re.findall(r'<path d="M(-?\d+ -?\d+)l([-\d ]+)"/>', group):
            x, y = map(int, start.split())
            points, numbers = [(x, y)], list(map(int, steps.split()))
            for right, down in zip(numbers[::2], numbers[1::2], strict=True):
                x, y = x + right, y + down
                points.append((x, y))
            found.append(Stroke(tuple(points), int(width)))
    assert tuple(found) == drawing.strokes
    assert text.count("<path") == len(drawing.strokes)
    assert "opacity" not in text


def test_the_page_shows_a_lighter_stroke_lighter() -> None:
    strokes = (
        Stroke(_px((2, 5), (28, 5)), UNIT, 200),
        Stroke(_px((2, 9), (28, 9)), UNIT, 200),
        Stroke(_px((15, 0), (15, 12)), 2 * UNIT, 100),
        Stroke(_px((4, 2), (20, 10)), 2 * UNIT),
    )
    text = svg(Drawing(30, 12, strokes), "three shades")
    groups = re.findall(r"<g stroke-width=\"(\d+)\"( opacity=\"0\.\d\d\")?>(.*?)</g>", text)
    assert [(int(width), light, group.count("<path")) for width, light, group in groups] == [
        (UNIT, ' opacity="0.21"', 2),
        (2 * UNIT, ' opacity="0.60"', 1),
        (2 * UNIT, "", 1),
    ]
