"""The mark of the guide: a percent sign whose slash is a tick, on a yellow tile.

Every result of the guide is a share of answers that were right, and the mark
says it in one sign.  Of its two rings the upper one is filled in and the
lower one is open: an answer that is right beside one that is still open.
The sign stands in the ink of the pages on a tile in their yellow, the same
in the light and in the dark theme.  It is drawn from the same numbers in
three ways: beside the name at the top of every page; as the icon of the
browser tab, written into each page, because a page loads no file; and as
two image files beside the main page, for the programs that look for an icon
there, such as feed readers and phones.

The images are drawn here, without a graphics library: each pixel is covered
by the share of it that lies inside the sign, which smooths the edges.
"""

from __future__ import annotations

import base64
import struct
import zlib
from functools import cache
from itertools import pairwise
from math import hypot
from urllib.parse import quote

#: The sign is drawn on a square of this side.
SIDE = 32
#: The centres of the two rings of the percent sign, their radius and the width of their line.
#: The first ring, the upper one, is filled in; the second one stays open.
RINGS = ((9.8, 9.0), (24.0, 23.6))
RADIUS = 3.9
RING_WIDTH = 3.2
#: The tick that stands for the slash: its three points, and the width of its line.
TICK = ((4.5, 18.5), (10.0, 24.5), (27.0, 5.5))
TICK_WIDTH = 3.8
#: The colours: a tile in the yellow of the pages, and the sign on it in their ink.
TILE = (0xFF, 0xD5, 0x4A)
SIGN = (0x1B, 0x25, 0x40)
#: The radius of the corners of the tile, and the size of the sign on it.
CORNER = 7.0
ON_TILE = 0.8
#: The size of the sign on the square image for phones, which round its corners themselves.
ON_SQUARE = 0.7
#: The sizes of the images in `favicon.ico`.
ICO_SIZES = (16, 32, 48)


def _number(value: float) -> str:
    return f"{value:g}"


def _hex(colour: tuple[int, int, int]) -> str:
    return "#" + "".join(f"{part:02x}" for part in colour)


def _shapes() -> str:
    """Return the two rings and the tick, for a line in the colour of the sign.

    Both rings are the same circle; the first one is filled in as well.
    """
    ring = f'r="{_number(RADIUS)}" stroke-width="{_number(RING_WIDTH)}"'
    (right_x, right_y), (open_x, open_y) = RINGS
    rings = (
        f'<circle cx="{_number(right_x)}" cy="{_number(right_y)}" {ring} fill="{_hex(SIGN)}"/>'
        f'<circle cx="{_number(open_x)}" cy="{_number(open_y)}" {ring}/>'
    )
    points = " ".join(f"{_number(x)} {_number(y)}" for x, y in TICK)
    return f'{rings}<path d="M{points}" stroke-width="{_number(TICK_WIDTH)}"/>'


_LINE = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'


def _on_tile() -> str:
    """Return the tile and the sign on it, as the shapes of a drawing."""
    offset = _number(SIDE * (1 - ON_TILE) / 2)
    return (
        f'<rect width="{SIDE}" height="{SIDE}" rx="{_number(CORNER)}" fill="{_hex(TILE)}"/>'
        f'<g transform="translate({offset} {offset}) scale({_number(ON_TILE)})" '
        f'stroke="{_hex(SIGN)}" {_LINE}>{_shapes()}</g>'
    )


def logo() -> str:
    """Return the sign as it stands beside the name: on its tile, the same in every theme."""
    return (
        f'<svg class="logo" viewBox="0 0 {SIDE} {SIDE}" aria-hidden="true" focusable="false">'
        f"{_on_tile()}</svg>"
    )


def icon_svg() -> str:
    """Return the icon as a drawing of its own: the sign on its tile."""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIDE} {SIDE}">{_on_tile()}</svg>'


def _segment(x: float, y: float, start: tuple[float, float], end: tuple[float, float]) -> float:
    """Return the distance from a point to a straight piece of line."""
    (ax, ay), (bx, by) = start, end
    dx, dy = bx - ax, by - ay
    along = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    return hypot(x - ax - along * dx, y - ay - along * dy)


def sign_distance(x: float, y: float) -> float:
    """Return how far a point lies outside the sign, on its square; less than 0 inside it.

    The ends and the corner of the tick come out round, as the drawing gives them.  The
    ring that is filled in is a disc as wide as the other ring with its line.
    """
    (right_x, right_y), (open_x, open_y) = RINGS
    right = hypot(x - right_x, y - right_y) - RADIUS - RING_WIDTH / 2
    still_open = abs(hypot(x - open_x, y - open_y) - RADIUS) - RING_WIDTH / 2
    tick = min(_segment(x, y, start, end) for start, end in pairwise(TICK)) - TICK_WIDTH / 2
    return min(right, still_open, tick)


def _tile_distance(x: float, y: float) -> float:
    """Return how far a point lies outside the tile with its round corners."""
    half = SIDE / 2
    across = abs(x - half) - (half - CORNER)
    down = abs(y - half) - (half - CORNER)
    return hypot(max(across, 0.0), max(down, 0.0)) + min(max(across, down), 0.0) - CORNER


def _covered(distance: float, pixel: float) -> float:
    """Return the share of a pixel inside a shape, from the distance of its centre to the edge."""
    return min(1.0, max(0.0, 0.5 - distance / pixel))


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


@cache
def png(size: int, *, tile: bool = True) -> bytes:
    """Return the icon as a PNG image of size by size pixels.

    With tile, the sign stands on a tile with round corners, and the corners
    around it are clear.  Without, the tile fills the whole square, for
    phones, which round the corners themselves and want no clear pixel.
    """
    pixel = SIDE / size
    scale = ON_TILE if tile else ON_SQUARE
    offset = SIDE * (1 - scale) / 2
    rows = []
    for row in range(size):
        y = (row + 0.5) * pixel
        line = bytearray([0])  # each row starts with its filter type: none
        for column in range(size):
            x = (column + 0.5) * pixel
            inside = _covered(
                sign_distance((x - offset) / scale, (y - offset) / scale) * scale, pixel
            )
            line.extend(
                round(back + (front - back) * inside)
                for back, front in zip(TILE, SIGN, strict=True)
            )
            if tile:
                line.append(round(255 * _covered(_tile_distance(x, y), pixel)))
        rows.append(bytes(line))
    header = struct.pack(">IIBBBBB", size, size, 8, 6 if tile else 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
        + _chunk(b"IEND", b"")
    )


def ico(sizes: tuple[int, ...] = ICO_SIZES) -> bytes:
    """Return the icon as a `favicon.ico` file, which holds a PNG image of each size."""
    images = [png(size) for size in sizes]
    offset = 6 + 16 * len(images)
    entries = []
    for size, image in zip(sizes, images, strict=True):
        # Width and height, a palette of none, planes, bits per pixel, length, where it starts.
        entries.append(
            struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), offset)
        )
        offset += len(image)
    return struct.pack("<HHH", 0, 1, len(images)) + b"".join(entries) + b"".join(images)


@cache
def icon_links() -> str:
    """Return the links that give a page its icon, written into the page.

    A small image comes first, with its size, for the browsers that cannot
    read a drawing; the drawing follows, and the browsers that read one take it.
    """
    image = base64.b64encode(png(32)).decode("ascii")
    return (
        f'<link rel="icon" href="data:image/png;base64,{image}" sizes="32x32">'
        f'<link rel="icon" href="data:image/svg+xml,{quote(icon_svg())}" type="image/svg+xml">'
    )


def files() -> dict[str, bytes]:
    """Return the icon files that live beside the main page, by name."""
    return {"favicon.ico": ico(), "apple-touch-icon.png": png(180, tile=False)}
