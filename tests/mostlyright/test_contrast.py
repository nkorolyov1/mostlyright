"""The colours of the pages: text and marks stand out from their ground in both themes.

The ratios are those of the Web Content Accessibility Guidelines 2.1: at least 4.5 to 1 for text,
and at least 3 to 1 for what a reader needs to see besides it.  The pairs below are the ones that
the rules of the style put together; a wash is laid over its ground first.
"""

from __future__ import annotations

import re

import pytest

from mostlyright import inner_style, page

#: What stands on what: a colour of the style, or a wash over a ground, written with a slash.
TEXT = {
    "--ink": (
        "--surface",
        "--band",
        "--grid",
        "--wash/--surface",
        "--accent-wash/--surface",
    ),
    "--ink-2": (
        "--surface",
        "--band",
        "--grid",
        "--wash/--surface",
        "--accent-wash/--surface",
        "--accent-wash/--band",
        "--good-wash/--surface",
        "--critical-wash/--surface",
    ),
    "--good": ("--surface", "--good-wash/--surface", "--critical-wash/--surface"),
    "--critical-ink": ("--surface", "--critical-wash/--surface"),
    "--wrong-ink": ("--surface", "--good-wash/--surface", "--critical-wash/--surface"),
    "--accent-ink": ("--accent",),
    "--surface": ("--ink", "--ink-2"),
    "--foot-ink": ("--foot",),
    "--foot-2": ("--foot",),
    "--foot-3": ("--foot",),
    "--notice-ink": ("--notice",),
}
#: Borders, the ring around what has the focus, underlines, the marks of the plots and the signs.
MARKS = {
    "--ink": ("--surface", "--band"),
    "--ink-2": ("--surface", "--band", "--track"),
    "--rule": ("--surface", "--band"),
    "--foot-ink": ("--foot",),
    # The three marks of an answer that was not right: the bars, the dots and their key.
    "--wrong": ("--surface",),
    "--declined": ("--surface",),
    "--unreadable": ("--surface",),
    "--critical": ("--surface", "--critical-wash/--surface"),
    "--good": ("--surface", "--good-wash/--surface"),
}

_Colour = tuple[float, float, float]


def _rules(start: str) -> dict[str, str]:
    """Return the colours that a block of the style sets, by their names."""
    style = page._STYLE
    block = style[style.index(start) + len(start) :]
    block = block[: block.index("}")]
    return dict(re.findall(r"(--[a-z0-9-]+):([^;]+);", block))


LIGHT = _rules("\n.guide{")
DARK = LIGHT | _rules('\n:root[data-theme="dark"] .guide{')


def _colour(text: str, ground: _Colour | None = None) -> _Colour:
    """Return a colour of the style, laid over the ground when it lets it through."""
    if text.startswith("#"):
        return tuple(int(text[at : at + 2], 16) for at in (1, 3, 5))  # type: ignore[return-value]
    *parts, share = (float(part) for part in re.findall(r"[\d.]+", text))
    assert ground is not None and len(parts) == 3
    return tuple(  # type: ignore[return-value]
        share * over + (1 - share) * under for over, under in zip(parts, ground, strict=True)
    )


def _light(colour: _Colour) -> float:
    red, green, blue = (
        part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
        for part in (value / 255 for value in colour)
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _ratio(theme: dict[str, str], front: str, ground: str) -> float:
    wash, _, under = ground.rpartition("/")
    back = _colour(theme[under])
    if wash:
        back = _colour(theme[wash], back)
    low, high = sorted((_light(_colour(theme[front], back)), _light(back)))
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("theme", [LIGHT, DARK], ids=["light", "dark"])
@pytest.mark.parametrize(("pairs", "least"), [(TEXT, 4.5), (MARKS, 3.0)], ids=["text", "marks"])
def test_every_colour_stands_out_from_its_ground(
    theme: dict[str, str], pairs: dict[str, tuple[str, ...]], least: float
) -> None:
    low = {
        f"{front} on {ground}": round(_ratio(theme, front, ground), 2)
        for front, grounds in pairs.items()
        for ground in grounds
        if _ratio(theme, front, ground) < least
    }
    assert not low


def test_the_ratio_is_that_of_the_guidelines() -> None:
    known = {"--a": "#ffffff", "--b": "#000000", "--c": "#777777", "--w": "rgba(0,0,0,.5)"}
    assert _ratio(known, "--a", "--b") == pytest.approx(21)
    assert _ratio(known, "--a", "--a") == 1
    assert _ratio(known, "--c", "--a") == pytest.approx(4.48, abs=0.005)
    # Half of black over white is the grey in the middle.
    assert _ratio(known, "--a", "--w/--a") == pytest.approx(3.98, abs=0.01)


def test_no_link_has_an_underline_that_is_hard_to_see() -> None:
    """An underline can be the one thing that tells a link from the text beside it."""
    styles = "\n".join(
        value
        for module in (page, inner_style)
        for name, value in vars(module).items()
        if name.endswith("_STYLE") and isinstance(value, str)
    )
    colours = set(re.findall(r"text-decoration-color:([^;}]+)", styles))
    assert colours and colours <= {"currentColor", "var(--ink)", "var(--ink-2)"}
    # The line of the axis is too light for it.
    assert _ratio(LIGHT, "--axis", "--surface") < 3
