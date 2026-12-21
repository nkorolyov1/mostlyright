"""The mark of the guide, as a drawing in the page and as image files."""

from __future__ import annotations

import struct
import zlib
from xml.etree import ElementTree

import pytest

from knownanswer import icon


def _pixels(data: bytes) -> tuple[int, int, list[bytes]]:
    """Return the size, the colour type and the rows of a PNG image that this module wrote."""
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    position, chunks = 8, {}
    while position < len(data):
        (length,) = struct.unpack(">I", data[position : position + 4])
        kind = data[position + 4 : position + 8]
        body = data[position + 8 : position + 8 + length]
        (check,) = struct.unpack(">I", data[position + 8 + length : position + 12 + length])
        assert check == zlib.crc32(kind + body), kind
        chunks[kind] = body
        position += 12 + length
    assert list(chunks) == [b"IHDR", b"IDAT", b"IEND"]
    width, height, depth, colour, *_ = struct.unpack(">IIBBBBB", chunks[b"IHDR"])
    assert width == height and depth == 8
    channels = 4 if colour == 6 else 3
    raw = zlib.decompress(chunks[b"IDAT"])
    step = 1 + width * channels
    rows = [raw[start : start + step] for start in range(0, len(raw), step)]
    assert len(rows) == height and all(row[0] == 0 for row in rows)
    return width, colour, [row[1:] for row in rows]


def _at(rows: list[bytes], x: float, y: float, size: int, channels: int) -> tuple[int, ...]:
    """Return the pixel under a point of the 32-unit square of the icon."""
    column, row = int(x * size / icon.SIDE), int(y * size / icon.SIDE)
    return tuple(rows[row][column * channels : (column + 1) * channels])


def _on_tile(x: float, y: float) -> tuple[float, float]:
    """Return where a point of the sign falls on the tile of the icon."""
    offset = icon.SIDE * (1 - icon.ON_TILE) / 2
    return offset + icon.ON_TILE * x, offset + icon.ON_TILE * y


def test_the_image_draws_the_sign_of_the_drawing() -> None:
    size, colour, rows = _pixels(icon.png(64))
    assert (size, colour) == (64, 6)
    white, tile = (*icon.SIGN, 255), (*icon.TILE, 255)
    (cx, cy), _ = icon.RINGS
    # On the line of a ring, in its hole, on the long stroke of the tick, and below the
    # corner of the tick, clear of every line.
    assert _at(rows, *_on_tile(cx + icon.RADIUS, cy), 64, 4) == white
    assert _at(rows, *_on_tile(cx, cy), 64, 4) == tile
    (_, _), (bx, by), (ex, ey) = icon.TICK
    assert _at(rows, *_on_tile((bx + ex) / 2, (by + ey) / 2), 64, 4) == white
    assert icon.sign_distance(16, 26) > 2
    assert _at(rows, *_on_tile(16, 26), 64, 4) == tile
    # The corners around the round tile are clear; its edges are not.
    assert _at(rows, 0.1, 0.1, 64, 4)[3] == 0
    assert _at(rows, 16, 0.1, 64, 4) == tile
    assert icon.sign_distance(cx + icon.RADIUS, cy) == pytest.approx(-icon.RING_WIDTH / 2)


def test_the_image_for_phones_fills_its_square() -> None:
    size, colour, rows = _pixels(icon.png(180, tile=False))
    assert (size, colour) == (180, 2)
    assert _at(rows, 0.1, 0.1, 180, 3) == icon.TILE
    assert icon.files()["apple-touch-icon.png"] == icon.png(180, tile=False)


def test_the_icon_file_holds_an_image_of_each_size() -> None:
    data = icon.files()["favicon.ico"]
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind, count) == (0, 1, len(icon.ICO_SIZES))
    for number, size in enumerate(icon.ICO_SIZES):
        entry = struct.unpack("<BBBBHHII", data[6 + 16 * number : 22 + 16 * number])
        width, height, _, _, planes, bits, length, start = entry
        assert (width, height, planes, bits) == (size, size, 1, 32)
        assert data[start : start + length] == icon.png(size)


def test_the_page_carries_its_icon_and_its_sign() -> None:
    links = icon.icon_links()
    assert links.count('<link rel="icon" href="data:') == 2
    assert 'sizes="32x32"' in links and 'type="image/svg+xml"' in links
    # Nothing that a page may not hold: an address, a file to load, an image from elsewhere.
    for absent in ("http://", "https://", " src=", "url("):
        assert absent not in links, absent
    drawing = ElementTree.fromstring(icon.icon_svg())
    assert drawing.get("viewBox") == f"0 0 {icon.SIDE} {icon.SIDE}"
    sign = icon.logo()
    assert sign.startswith('<svg class="logo"') and 'aria-hidden="true"' in sign
    assert 'stroke="currentColor"' in sign and "xmlns" not in sign
    assert sign.count("<circle") == len(icon.RINGS) == 2
