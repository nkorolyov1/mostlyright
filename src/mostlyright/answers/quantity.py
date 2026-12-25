"""A number with a unit: reading it, converting it, and comparing it with a reference.

The questions of physics and chemistry ask for a quantity, such as ``12.5 m/s``.
This module reads such an answer in plain text, in Unicode or in LaTeX, knows a
table of units, and compares the answer with the reference of a question.

The rules, in short:

* The unit must be one of the same kind of quantity as the reference: of the same
  dimension.  Any such unit of the table is accepted, so ``0.5 km`` is ``500 m``.
* The value is right when it differs from the reference by at most 1% of the
  reference (`QUANTITY_TOLERANCE`).
* A number that shows fewer than three significant figures (`QUANTITY_FIGURES`)
  and is less than one unit of its last place away from the reference is not
  counted as wrong: it is right as far as it goes.  A number whose last place is
  larger than the reference itself must be the reference rounded to that place.
* A number without a unit is not an answer to such a question.
* A comma in a number stands between groups of three digits (``12,500``).  A number
  with one comma and no point is also read with a decimal comma (``3,18``, ``0,500``),
  and where both readings exist (``1,234``) the answer is right if one of them is.
* A bare ``°C`` is a temperature level, 273.15 above the same number of kelvins;
  inside a product or a quotient it counts as the kelvin.  For a reference in
  ``°C`` the 1% is taken of the number of degrees Celsius.

Where a way of writing a unit has two standard readings, both are tried, and the
answer is right if one of them is:

* after a ``/``, several factors without brackets (``J/mol K``): all of them
  below the line, or only the first;
* a prefixed symbol whose prefix letter is itself a unit (``ms^-1``): the
  standard reading, and ``m·s^-1`` when the standard reading is of another kind
  of quantity than the reference; in the same way a capital ``K`` before a
  symbol (``Kg``, ``KJ``) as the prefix kilo, and a bare ``C`` as ``°C`` where a
  temperature is asked for;
* a run of letters that is no symbol as a whole is split into symbols when that
  can be done in exactly one way (``Nm``, ``kgm/s``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from itertools import product
from typing import Any

from .parse import MAX_ANSWER_CHARS, ParseError

#: An answer is right when it differs from the reference by at most this share of it.
QUANTITY_TOLERANCE = Fraction(1, 100)
#: The number of significant figures that a question asks for.
QUANTITY_FIGURES = 3
#: 0 °C in kelvins.
CELSIUS_OFFSET = Fraction(27315, 100)
#: The significant digits of a stored reference.
REFERENCE_DIGITS = 12

#: The relations of an answer to a reference.
EQUAL = "equal"
TOO_FEW_FIGURES = "too_few_figures"
DIFFERENT = "different"
WRONG_UNIT = "wrong_unit"
NO_UNIT = "no_unit"
_RANK = {EQUAL: 0, TOO_FEW_FIGURES: 1, DIFFERENT: 2, WRONG_UNIT: 3, NO_UNIT: 4}
#: The note of an answer whose number was read with a decimal comma.
DECIMAL_COMMA = "the comma read as a decimal comma"

_MAX_DIGITS = 60
_MAX_EXPONENT = 400
_MAX_READINGS = 64

#: A dimension: the powers of length, mass, time, electric current, temperature
#: and amount of substance.
Dimension = tuple[int, int, int, int, int, int]
_NO_DIMENSION: Dimension = (0, 0, 0, 0, 0, 0)


def _dimension(
    length: int = 0,
    mass: int = 0,
    time: int = 0,
    current: int = 0,
    temperature: int = 0,
    amount: int = 0,
) -> Dimension:
    return (length, mass, time, current, temperature, amount)


@dataclass(frozen=True, slots=True)
class Unit:
    """A unit of the table.

    ``factor`` is its size in the coherent SI unit of its dimension (m, kg, s, A, K,
    mol and their products).  ``prefixes`` holds the letters of the prefixes that
    its symbol takes, and ``names`` its names in lower case, in the singular.
    ``level`` marks the degree Celsius, which has an offset when it stands alone.
    """

    factor: Fraction
    dimension: Dimension
    prefixes: str = ""
    names: tuple[str, ...] = ()
    level: bool = False


#: The prefixes, by their letter, as powers of ten.  A ``u`` or the micro sign
#: before a symbol is read as ``μ``.
PREFIXES: dict[str, int] = {
    "p": -12,
    "n": -9,
    "μ": -6,
    "m": -3,
    "c": -2,
    "d": -1,
    "h": 2,
    "k": 3,
    "M": 6,
    "G": 9,
}
#: The prefixes written out, with their letter.
PREFIX_NAMES: dict[str, str] = {
    "pico": "p",
    "nano": "n",
    "micro": "μ",
    "milli": "m",
    "centi": "c",
    "deci": "d",
    "hecto": "h",
    "kilo": "k",
    "mega": "M",
    "giga": "G",
}

_ENERGY = _dimension(length=2, mass=1, time=-2)
_PRESSURE = _dimension(length=-1, mass=1, time=-2)

#: The table of units, by symbol.  The symbols are read as they are written:
#: ``M`` is mol/L and ``m`` the metre.
UNITS: dict[str, Unit] = {
    "m": Unit(Fraction(1), _dimension(length=1), "pnμmcdkMG", ("metre", "meter")),
    "g": Unit(Fraction(1, 1000), _dimension(mass=1), "pnμmkMG", ("gram", "gramme")),
    "t": Unit(Fraction(1000), _dimension(mass=1), "kMG", ("tonne",)),
    "s": Unit(Fraction(1), _dimension(time=1), "pnμm", ("second",)),
    "min": Unit(Fraction(60), _dimension(time=1), "", ("minute",)),
    "h": Unit(Fraction(3600), _dimension(time=1), "", ("hour",)),
    "d": Unit(Fraction(86400), _dimension(time=1), "", ("day",)),
    "yr": Unit(Fraction(31557600), _dimension(time=1), "", ("year",)),
    "N": Unit(Fraction(1), _dimension(length=1, mass=1, time=-2), "nμmkMG", ("newton",)),
    "J": Unit(Fraction(1), _ENERGY, "pnμmkMG", ("joule",)),
    "eV": Unit(Fraction(1602176634, 10**28), _ENERGY, "mkMG", ("electronvolt",)),
    "cal": Unit(Fraction(4184, 1000), _ENERGY, "k", ("calorie",)),
    "Wh": Unit(Fraction(3600), _ENERGY, "mkMG", ()),
    "W": Unit(Fraction(1), _dimension(length=2, mass=1, time=-3), "pnμmkMG", ("watt",)),
    "Pa": Unit(Fraction(1), _PRESSURE, "μmhkMG", ("pascal",)),
    "bar": Unit(Fraction(100000), _PRESSURE, "μmk", ("bar",)),
    "atm": Unit(Fraction(101325), _PRESSURE, "", ("atmosphere",)),
    "Torr": Unit(Fraction(101325, 760), _PRESSURE, "", ("torr",)),
    "mmHg": Unit(Fraction(133322387415, 10**9), _PRESSURE, "", ()),
    "L": Unit(Fraction(1, 1000), _dimension(length=3), "nμmcdhk", ("litre", "liter")),
    "cc": Unit(Fraction(1, 10**6), _dimension(length=3), "", ()),
    "mol": Unit(Fraction(1), _dimension(amount=1), "pnμmk", ("mole",)),
    "M": Unit(Fraction(1000), _dimension(length=-3, amount=1), "pnμm", ("molar",)),
    "A": Unit(Fraction(1), _dimension(current=1), "pnμmk", ("ampere", "amp")),
    "V": Unit(Fraction(1), _dimension(length=2, mass=1, time=-3, current=-1), "nμmkM", ("volt",)),
    "Ω": Unit(Fraction(1), _dimension(length=2, mass=1, time=-3, current=-2), "μmkMG", ("ohm",)),
    "C": Unit(Fraction(1), _dimension(time=1, current=1), "pnμmk", ("coulomb",)),
    "F": Unit(Fraction(1), _dimension(length=-2, mass=-1, time=4, current=2), "pnμm", ("farad",)),
    "T": Unit(Fraction(1), _dimension(mass=1, time=-2, current=-1), "nμm", ("tesla",)),
    "H": Unit(Fraction(1), _dimension(length=2, mass=1, time=-2, current=-2), "nμm", ("henry",)),
    "Wb": Unit(Fraction(1), _dimension(length=2, mass=1, time=-2, current=-1), "μm", ("weber",)),
    "Hz": Unit(Fraction(1), _dimension(time=-1), "mkMG", ("hertz",)),
    "K": Unit(Fraction(1), _dimension(temperature=1), "μm", ("kelvin",)),
    "°C": Unit(Fraction(1), _dimension(temperature=1), "", (), level=True),
    "rad": Unit(Fraction(1), _NO_DIMENSION, "μm", ("radian",)),
}
#: Other ways of writing a symbol of the table.
ALIASES: dict[str, str] = {
    "l": "L",
    "gs": "g",
    "sec": "s",
    "secs": "s",
    "hr": "h",
    "hrs": "h",
    "mins": "min",
    "yrs": "yr",
    "mols": "mol",
    "torr": "Torr",
}
#: Plurals that are not the name with an s.
_PLURALS = {"henries": "henry", "hertz": "hertz"}
#: Words for a speed in kilometres an hour, which are no products of symbols.
LOOSE: dict[str, tuple[Fraction, Dimension]] = {
    word: (Fraction(10, 36), _dimension(length=1, time=-1)) for word in ("kph", "kmh", "kmph")
}


def _names() -> dict[str, str]:
    found: dict[str, str] = {}
    for symbol, unit in UNITS.items():
        for name in unit.names:
            found[name] = symbol
            found[f"{name}s"] = symbol
    for plural, name in _PLURALS.items():
        found[plural] = found[name]
    return found


#: The names of the units, singular and plural, with their symbol.
NAMES: dict[str, str] = _names()

#: One reading of a symbol: its factor, its dimension, and whether it is a level.
_Read = tuple[Fraction, Dimension, bool]


def units_table() -> dict[str, Any]:
    """Return the table of units as plain data, for the tests that hold the page script to it."""
    return {
        "units": {
            symbol: {
                "factor": float(unit.factor),
                "dimension": list(unit.dimension),
                "prefixes": unit.prefixes,
                "names": list(unit.names),
                "level": unit.level,
            }
            for symbol, unit in UNITS.items()
        },
        "prefixes": dict(PREFIXES),
        "prefix_names": dict(PREFIX_NAMES),
        "aliases": dict(ALIASES),
        "plurals": dict(_PLURALS),
        "loose": {
            word: [float(factor), list(dimension)] for word, (factor, dimension) in LOOSE.items()
        },
        "tolerance": float(QUANTITY_TOLERANCE),
        "figures": QUANTITY_FIGURES,
        "offset": float(CELSIUS_OFFSET),
    }


# --------------------------------------------------------------------------
# Cleaning
# --------------------------------------------------------------------------

_SUPERSCRIPTS = {
    "⁰": "0",
    "¹": "1",
    "²": "2",
    "³": "3",
    "⁴": "4",
    "⁵": "5",
    "⁶": "6",
    "⁷": "7",
    "⁸": "8",
    "⁹": "9",
    "⁻": "-",
    "⁺": "+",
}
_SUPERSCRIPT_RUN = re.compile("[" + "".join(_SUPERSCRIPTS) + "]+")
_SIGNS = {
    "−": "-",
    "–": "-",
    "‐": "-",
    "‑": "-",
    "—": "-",
    "×": "*",
    "✕": "*",
    "·": "*",
    "⋅": "*",
    "∙": "*",
    "∗": "*",
    "•": "*",
    "÷": "/",
    "⁄": "/",
    "∕": "/",
    "µ": "μ",
    "\u2126": "Ω",
    "℃": "°C",
    "º": "°",
    "˚": "°",
    "≃": "≈",
    "≅": "≈",
    "∼": "≈",
    "[": "(",
    "]": ")",
    "~": " ",
    "$": "",
    "\u00a0": " ",
    "\u2009": " ",
    "\u202f": " ",
    "\u2006": " ",
    "\u2005": " ",
    "\u200a": " ",
}
_LATEX_LETTERS = re.compile(r"[A-Za-z]+")
_LATEX_UNWRAP = frozenset({
    "text",
    "textrm",
    "textup",
    "textbf",
    "textit",
    "mathrm",
    "mathit",
    "mathbf",
    "mathsf",
    "operatorname",
    "boxed",
    "mbox",
})
_LATEX_FRACTIONS = frozenset({"frac", "dfrac", "tfrac"})
_LATEX_DROP = frozenset({"left", "right", "displaystyle", "textstyle", "big", "Big", "rm"})
_LATEX_WORDS = {
    "times": "*",
    "cdot": "*",
    "cdotp": "*",
    "ast": "*",
    "div": "/",
    "mu": "μ",
    "Omega": "Ω",
    "ohm": "Ω",
    "circ": "°",
    "degree": "°",
    "textdegree": "°",
    "celsius": "°C",
    "degreeCelsius": "°C",
    "approx": "≈",
    "simeq": "≈",
    "sim": "≈",
    "quad": " ",
    "qquad": " ",
}
_LATEX_SIGNS = {
    ",": " ",
    ";": " ",
    ":": " ",
    ">": " ",
    " ": " ",
    "!": "",
    "(": "",
    ")": "",
    "[": "",
    "]": "",
    "{": "(",
    "}": ")",
    "%": "%",
    "$": "",
    "\\": " ",
}
_MAX_DEPTH = 20


def _group(text: str, start: int) -> tuple[str, int]:
    """Read one argument of a LaTeX command from ``start``: a group in braces, or one sign."""
    index = start
    while index < len(text) and text[index] == " ":
        index += 1
    if index >= len(text):
        raise ParseError("syntax", "a LaTeX command lacks its argument")
    if text[index] != "{":
        if text[index] == "\\":
            match = _LATEX_LETTERS.match(text, index + 1)
            end = match.end() if match else index + 2
            return text[index:end], end
        return text[index], index + 1
    depth = 0
    for end in range(index, len(text)):
        if text[end] == "{" and text[end - 1 : end] != "\\":
            depth += 1
        elif text[end] == "}" and text[end - 1 : end] != "\\":
            depth -= 1
            if depth == 0:
                return text[index + 1 : end], end + 1
    raise ParseError("syntax", "an opening brace is never closed")


def _latex(text: str, depth: int = 0) -> str:
    """Return LaTeX as plain text: ``\\mathrm{m}`` is m, ``\\frac{a}{b}`` is (a)/(b)."""
    if depth > _MAX_DEPTH:
        raise ParseError("too_complex", "the LaTeX is nested too deeply")
    out: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char in "{}":
            out.append("(" if char == "{" else ")")
            index += 1
            continue
        if char != "\\":
            out.append(char)
            index += 1
            continue
        match = _LATEX_LETTERS.match(text, index + 1)
        if not match:
            sign = text[index + 1 : index + 2]
            if sign not in _LATEX_SIGNS:
                raise ParseError("syntax", f"unexpected LaTeX '\\{sign}'")
            out.append(_LATEX_SIGNS[sign])
            index += 2
            continue
        name, index = match.group(0), match.end()
        if name in _LATEX_DROP:
            continue
        if name in _LATEX_UNWRAP:
            inner, index = _group(text, index)
            out.append(f" {_latex(inner, depth + 1)} ")
        elif name in _LATEX_FRACTIONS:
            top, index = _group(text, index)
            bottom, index = _group(text, index)
            out.append(f"(({_latex(top, depth + 1)})/({_latex(bottom, depth + 1)}))")
        elif name in _LATEX_WORDS:
            out.append(_LATEX_WORDS[name])
        else:
            raise ParseError("unknown_command", f"\\{name}")
    return "".join(out)


# The patterns below are written so that the page script (check.js) can hold the very
# same ones: digits and letters are named outright, and a pattern that depends on the
# sign before it takes that sign into its first group and puts it back.
_EMPHASIS = re.compile(r"^[\s*_`]+|[\s*_`]+$")
_POWER_STARS = re.compile(r"([0-9A-Za-z_)])\s*\*\*\s*(?=[-+(]?\s*[0-9])")
_RAISED_DEGREE = re.compile(r"\^\s*\(\s*°\s*(C?)\s*\)|\^\s*°")
_CELSIUS_SIGN = re.compile(r"°\s*(?:C|[Cc]elsius|[Cc]entigrade)(?![A-Za-z])")
_CELSIUS_WORD = re.compile(
    r"(^|[^A-Za-z])(?:deg(?:rees?)?\.?\s*(?:C|[Cc]elsius|[Cc]entigrade)|[Cc]elsius|[Cc]entigrade)"
    r"(?![A-Za-z])"
)
_KELVIN = re.compile(r"°\s*K(?![A-Za-z])")
_OHM = re.compile(r"(^|[^A-Za-z])([pnuμmkMG]?)[Oo]hms?(?![A-Za-z])")
_LONE_PREFIX = re.compile(r"(^|[^A-Za-zμΩ])([pnμmkMG])\s+Ω")
_LONE_MICRO = re.compile(r"μ\s+(?=[A-Za-zΩ])")
_MERCURY = re.compile(r"(^|[^A-Za-z])mm\s+Hg(?![A-Za-z])")


def _normal(raw: str) -> str:
    """Return an answer in the plain form that the reader below takes.

    Raises:
        ParseError: the text is empty, too long, or uses notation that is not read.
    """
    text = raw.strip()
    if not text:
        raise ParseError("empty", "there is no answer text")
    if len(text) > MAX_ANSWER_CHARS:
        raise ParseError("too_long", f"the answer is longer than {MAX_ANSWER_CHARS} characters")
    text = _EMPHASIS.sub("", text).replace("{,}", ",")
    text = _POWER_STARS.sub(r"\1^", text).replace("**", "")
    if "\\" in text or "{" in text:
        text = _latex(text)
    for sign, plain in _SIGNS.items():
        text = text.replace(sign, plain)
    text = _SUPERSCRIPT_RUN.sub(
        lambda match: "^" + "".join(_SUPERSCRIPTS[char] for char in match.group(0)), text
    )
    text = _RAISED_DEGREE.sub(r"°\1", text.replace("()", ""))
    text = _CELSIUS_WORD.sub(r"\1°C", _CELSIUS_SIGN.sub("°C", text))
    text = _OHM.sub(r"\1\2Ω", _KELVIN.sub("K", text))
    text = _LONE_MICRO.sub("μ", _LONE_PREFIX.sub(r"\1\2Ω", text))
    text = _MERCURY.sub(r"\1mmHg", text)
    return re.sub(r"\s+", " ", text).strip()


# --------------------------------------------------------------------------
# The number
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Number:
    """A number as it was written: its value, its significant figures and its last place."""

    value: Fraction
    figures: int
    #: One unit of the last place that the number shows.
    last: Fraction
    #: Whether its comma was read as a decimal comma: 3,18 as 3.18.
    comma: bool = False


_SIGNED = r"[-+]?\s*[0-9]+"
#: A power: ^2, ^-2, ^(-2).  A closing bracket belongs to it only when it opened one.
_POWER = r"\^\s*(?:\(\s*(?P<{name}_in>" + _SIGNED + r")\s*\)|(?P<{name}>" + _SIGNED + r"))"
_POWER_OF_TEN = r"10\s*" + _POWER
#: Groups of three digits with commas or with spaces between them, after a first group
#: of one to three digits that does not begin with a zero: 12,500 and 12 500.
_GROUPS = r"[1-9][0-9]{0,2}(?:(?:,[0-9]{3})+|(?: [0-9]{3})+)"
#: The digits of a number end where no digit follows, alone or after a point or a comma.
_DIGITS_END = r"(?![.,]?[0-9])"
_TIMES_TEN = r"(?:[eE](?P<e>[-+]?[0-9]+)|\s*[*xX]\s*" + _POWER_OF_TEN.format(name="power") + r")?"
_NUMBER = re.compile(
    r"(?P<sign>[-+]?)\s*(?:"
    + _POWER_OF_TEN.format(name="bare")
    + r"|(?P<mantissa>(?:"
    + _GROUPS
    + r"|[0-9]+)(?:\.[0-9]*)?|\.[0-9]+)"
    + _DIGITS_END
    + _TIMES_TEN
    + r")"
)
#: A number with a decimal comma: it has one comma and no point.
_COMMA_NUMBER = re.compile(
    r"(?P<sign>[-+]?)\s*(?P<mantissa>(?:[1-9][0-9]{0,2}(?: [0-9]{3})+|[0-9]+),[0-9]+)"
    + _DIGITS_END
    + _TIMES_TEN
)


def _written(match: re.Match[str], comma: bool) -> Number:
    """Return the number that a pattern found, with its comma as a decimal comma or not."""
    parts = match.groupdict()
    exponent_text = (
        parts.get("bare")
        or parts.get("bare_in")
        or parts["e"]
        or parts["power"]
        or parts["power_in"]
        or "0"
    )
    exponent = int(exponent_text.replace(" ", ""))
    mantissa = (parts["mantissa"] or "1").replace(" ", "").replace(",", "." if comma else "")
    digits = mantissa.replace(".", "")
    if len(digits) > _MAX_DIGITS or abs(exponent) > _MAX_EXPONENT:
        raise ParseError("too_long", "the number is beyond the size limits")
    decimals = len(mantissa) - mantissa.index(".") - 1 if "." in mantissa else 0
    value = Fraction(int(digits), 10**decimals) * Fraction(10) ** exponent
    if parts["sign"] == "-":
        value = -value
    shown = digits.lstrip("0")
    return Number(value, len(shown) or 1, Fraction(10) ** (exponent - decimals), comma)


def _numbers(text: str) -> list[tuple[Number, str]]:
    """Return the readings of the number at the start of a text, each with what follows it.

    A comma stands between groups of three digits where the groups are proper: 12,500.
    A number with one comma and no point is also read with a decimal comma, so 3,18 is
    3.18, and 1,234 is 1234 and then 1.234.  The list is empty when the text does not
    begin with a number.
    """
    found = []
    for pattern, comma in ((_NUMBER, False), (_COMMA_NUMBER, True)):
        match = pattern.match(text)
        if match is not None:
            found.append((_written(match, comma), text[match.end() :].strip()))
    return found


# --------------------------------------------------------------------------
# The unit
# --------------------------------------------------------------------------


def _direct(word: str) -> Unit | None:
    return UNITS.get(ALIASES.get(word, word))


def _symbol(word: str) -> _Read | None:
    """Return the unit that a symbol names, alone or with a prefix, or None."""
    unit = _direct(word)
    if unit is not None:
        return unit.factor, unit.dimension, unit.level
    head = "μ" if word[:1] == "u" else word[:1]
    unit = _direct(word[1:]) if len(word) > 1 else None
    if unit is not None and head in unit.prefixes:
        return unit.factor * Fraction(10) ** PREFIXES[head], unit.dimension, False
    return None


def _named(word: str) -> _Read | None:
    """Return the unit that a name gives, alone or after a prefix written out, or None."""
    lower = word.lower()
    if lower in NAMES:
        unit = UNITS[NAMES[lower]]
        return unit.factor, unit.dimension, unit.level
    for prefix, letter in PREFIX_NAMES.items():
        rest = lower[len(prefix) :]
        if lower.startswith(prefix) and rest in NAMES and letter in UNITS[NAMES[rest]].prefixes:
            unit = UNITS[NAMES[rest]]
            return unit.factor * Fraction(10) ** PREFIXES[letter], unit.dimension, False
    return None


def _splits(word: str) -> list[tuple[_Read, ...]]:
    """Return the ways of splitting a run of letters into symbols: at most two of them."""
    ways: list[tuple[_Read, ...]] = []
    found: list[_Read] = []

    def walk(start: int) -> None:
        if len(ways) >= 2:
            return
        if start == len(word):
            ways.append(tuple(found))
            return
        for end in range(start + 1, len(word) + 1):
            unit = _symbol(word[start:end])
            if unit is not None:
                found.append(unit)
                walk(end)
                found.pop()

    walk(0)
    return ways


def _word_readings(word: str) -> list[tuple[_Read, ...]]:
    """Return the readings of a run of letters, the standard one first.

    Each reading is a product of units; a power after the run belongs to the last.

    Raises:
        ParseError: the run names no unit.
    """
    readings: list[tuple[_Read, ...]] = []
    whole = _symbol(word)
    rest = _direct(word[1:]) if len(word) > 1 else None
    if whole is not None:
        readings.append((whole,))
        if word[0] == "m" and _direct(word) is None and rest is not None and word != "mm":
            # "ms" is the millisecond; some write the metre and the second so.
            metre = UNITS["m"]
            readings.append((
                (metre.factor, metre.dimension, False),
                (rest.factor, rest.dimension, False),
            ))
        return readings
    named = _named(word)
    if named is not None:
        return [(named,)]
    if word[0] == "K" and rest is not None and "k" in rest.prefixes:
        # "Kg" and "KJ": a capital K written for the prefix kilo.
        readings.append(((rest.factor * 1000, rest.dimension, False),))
    ways = _splits(word)
    if len(ways) == 1:
        readings.append(ways[0])
    if word in LOOSE:
        readings.append(((*LOOSE[word], False),))
    if not readings:
        raise ParseError("unit", f"'{word}' is not a unit that the checker knows")
    return readings


_UNIT_TOKEN = re.compile(
    r"(?P<space>\s+)"
    r"|(?P<word>°C|[A-Za-zμΩ]+)"
    r"|" + _POWER.format(name="power") + r"|(?P<digits>[-+]?[0-9]+)"
    r"|(?P<sign>[*/().-])"
)
_BEFORE = {"square": 2, "sq": 2, "cubic": 3, "cu": 3}
_AFTER = {"squared": 2, "cubed": 3}


@dataclass(slots=True)
class _Factor:
    """A factor of a unit: a run of letters, a group in brackets, or the number one."""

    #: The index of the run of letters among those of the unit; None for a group or 1.
    word: int | None
    group: list[tuple[bool, _Factor]] | None
    power: int = 1


class _UnitParser:
    """A reader of the text of a unit into factors with the signs between them."""

    def __init__(self, text: str) -> None:
        self.tokens: list[tuple[str, str, bool]] = []
        index, spaced = 0, False
        while index < len(text):
            match = _UNIT_TOKEN.match(text, index)
            if match is None:
                raise ParseError("unit", f"unexpected '{text[index]}' in a unit")
            index = match.end()
            kind = str(match.lastgroup)
            if kind == "space":
                spaced = True
                continue
            found = match.group(kind).replace(" ", "")
            self.tokens.append((kind.removesuffix("_in"), found, spaced))
            spaced = False
        self.at = 0
        self.words: list[str] = []
        #: Whether a factor follows, without a sign of division, one below a line.
        self.open_quotient = False

    def peek(self) -> tuple[str, str, bool] | None:
        return self.tokens[self.at] if self.at < len(self.tokens) else None

    def sequence(self, depth: int = 0) -> list[tuple[bool, _Factor]]:
        if depth > _MAX_DEPTH:
            raise ParseError("too_complex", "the unit is nested too deeply")
        items: list[tuple[bool, _Factor]] = []
        divided = False
        while (token := self.peek()) is not None and token[:2] != ("sign", ")"):
            divides = False
            if token[:2] == ("sign", "/") or (
                token[0] == "word" and token[1].lower() == "per" and self.at + 1 < len(self.tokens)
            ):
                self.at += 1
                divides = True
            elif token[0] == "sign" and token[1] in "*.-":
                if not items:
                    raise ParseError("unit", "a unit begins with a sign")
                self.at += 1
            items.append((divides, self.factor(depth)))
            self.open_quotient = self.open_quotient or (divided and not divides)
            divided = divided or divides
        if not items:
            raise ParseError("unit", "an empty unit")
        return items

    def factor(self, depth: int) -> _Factor:
        token = self.peek()
        if token is None:
            raise ParseError("unit", "a unit ends with a sign")
        before = 1
        following = self.tokens[self.at + 1] if self.at + 1 < len(self.tokens) else None
        if (
            token[0] == "word"
            and token[1].lower() in _BEFORE
            and following is not None
            and following[0] == "word"
        ):
            before = _BEFORE[token[1].lower()]
            self.at += 1
            token = following
        self.at += 1
        if token[:2] == ("sign", "("):
            found = _Factor(None, self.sequence(depth + 1))
            if self.peek() is None or self.peek()[:2] != ("sign", ")"):  # type: ignore[index]
                raise ParseError("unit", "a bracket is never closed")
            self.at += 1
        elif token[0] == "word":
            self.words.append(token[1])
            found = _Factor(len(self.words) - 1, None)
        elif token[:2] == ("digits", "1"):
            found = _Factor(None, None)
        else:
            raise ParseError("unit", f"unexpected '{token[1]}' in a unit")
        after = self.peek()
        if after is not None and (
            after[0] == "power"
            or (after[0] == "digits" and not after[2] and found.word is not None)
        ):
            found.power = int(after[1])
            self.at += 1
        elif after is not None and after[0] == "word" and after[1].lower() in _AFTER:
            found.power = _AFTER[after[1].lower()]
            self.at += 1
        if abs(found.power) > 9:
            raise ParseError("unit", "a power beyond the size limits")
        found.power *= before
        return found


@dataclass(frozen=True, slots=True)
class UnitReading:
    """One reading of a unit: its size in SI units, its dimension, and whether it is a level."""

    factor: Fraction
    dimension: Dimension
    level: bool = False


def _value(
    items: list[tuple[bool, _Factor]],
    words: list[tuple[_Read, ...]],
    all_below: bool,
) -> tuple[Fraction, Dimension]:
    """Return the size and the dimension of a sequence of factors, read in one way."""
    factor, powers = Fraction(1), [0] * 6
    below = False
    for divides, item in items:
        below = below or divides
        if item.group is not None:
            parts = [(*_value(item.group, words, all_below), item.power)]
        elif item.word is None:
            parts = []
        else:
            units = words[item.word]
            parts = [(unit[0], unit[1], 1) for unit in units[:-1]]
            parts.append((units[-1][0], units[-1][1], item.power))
        sign = -1 if divides or (all_below and below) else 1
        for size, dimension, power in parts:
            factor *= size ** (sign * power)
            for index in range(6):
                powers[index] += sign * power * dimension[index]
    return factor, (powers[0], powers[1], powers[2], powers[3], powers[4], powers[5])


def unit_readings(text: str) -> list[UnitReading]:
    """Return the readings of the text of a unit, the standard one first.

    Raises:
        ParseError: the text is not a unit that the checker knows.
    """
    parser = _UnitParser(text)
    items = parser.sequence()
    if parser.peek() is not None:
        raise ParseError("unit", "a bracket is closed that was never opened")
    choices = [_word_readings(word) for word in parser.words]
    lone = items
    while len(lone) == 1 and not lone[0][0] and lone[0][1].group and lone[0][1].power == 1:
        lone = lone[0][1].group  # brackets around the whole unit: "25.0 [°C]"
    alone = len(lone) == 1 and not lone[0][0] and lone[0][1].word is not None
    found: list[UnitReading] = []
    ways = product(*choices, (False, True) if parser.open_quotient else (False,))
    for count, (*words, all_below) in enumerate(ways):
        if count >= _MAX_READINGS:
            break
        factor, dimension = _value(items, words, bool(all_below))
        level = (
            alone
            and lone[0][1].power == 1
            and len(words[0]) == 1
            and words[0][0][2]  # the degree Celsius, standing alone
        )
        reading = UnitReading(factor, dimension, bool(level))
        if reading not in found:
            found.append(reading)
    return found


# --------------------------------------------------------------------------
# Reading an answer
# --------------------------------------------------------------------------

_LEADING_WORDS = re.compile(
    r"^(?:.*[^0-9A-Za-z_])?(?:is|are|equals)(?![0-9A-Za-z_]) *:? *", re.IGNORECASE | re.ASCII
)
_LEADING_QUALIFIER = re.compile(
    r"^ *(?:approximately|approx\.?|about|roughly|around|exactly|precisely) +",
    re.IGNORECASE | re.ASCII,
)
_SEVERAL = re.compile(r"=[^=]*[;,]\s*[A-Za-z_][0-9A-Za-z_']*\s*=")
#: A remark in words after the quantity: "12.5 m/s, directed downward".
_CLAUSE = re.compile(r"\s*[;,]\s+(?=[^0-9])")


def _without_last_bracket(text: str) -> str | None:
    """Return the text without a closing remark in brackets, or None when it has none."""
    if not text.endswith(")"):
        return None
    depth = 0
    for index in range(len(text) - 1, -1, -1):
        if text[index] == ")":
            depth += 1
        elif text[index] == "(":
            depth -= 1
            if depth == 0:
                return text[:index].strip() or None
    return None


def _attempts(text: str) -> list[str]:
    """Return the texts to try for one quantity, the most literal first."""
    found: list[str] = []

    def add(candidate: str | None) -> None:
        candidate = (candidate or "").strip().rstrip(".").strip()
        if candidate and candidate not in found:
            found.append(candidate)

    pieces = text.split("≈")
    sides = [pieces[0].rsplit("=", 1)[-1]]
    if len(pieces) > 1:
        sides.append(pieces[-1].rsplit("=", 1)[-1])
    for side in sides:
        for start in dict.fromkeys((
            side,
            _LEADING_WORDS.sub("", side),
            _LEADING_QUALIFIER.sub("", side),
            _LEADING_QUALIFIER.sub("", _LEADING_WORDS.sub("", side)),
        )):
            add(start)
            add(_without_last_bracket(start.strip().rstrip(".").strip()))
            add(_CLAUSE.split(start, maxsplit=1)[0])
    return found


#: An answer as it was read: the number, the text of the unit, the readings of the unit.
Quantity = tuple[Number, str, list[UnitReading]]


def _one(attempt: str) -> list[Quantity]:
    """Return a text as a number with a unit or alone, in every way of reading its number."""
    found: list[Quantity] = []
    error = ParseError("syntax", "the answer does not begin with a number")
    for place, (number, rest) in enumerate(_numbers(attempt)):
        try:
            found.append((number, rest, unit_readings(rest) if rest else []))
        except ParseError as problem:
            if place == 0:
                error = problem
    if not found:
        raise error
    return found


def read_quantities(raw: str) -> list[Quantity]:
    """Read an answer as a number and a unit, in every way of reading its number.

    Returns for each reading the number, the text of the unit (empty when there is
    none) and the readings of the unit.  The usual reading of the number comes first,
    and the one with a decimal comma after it.

    Raises:
        ParseError: the answer is not a number, alone or with a unit that is known.
    """
    text = _normal(raw)
    if _SEVERAL.search(text):
        raise ParseError("form", "several values where one was asked for")
    error: ParseError | None = None
    bare: list[Quantity] = []
    for attempt in _attempts(text):
        try:
            found = _one(attempt)
        except ParseError as problem:
            error = error or problem
            continue
        with_unit = [reading for reading in found if reading[1]]
        if with_unit:
            return with_unit
        bare = bare or found
    if bare:
        return bare
    raise error or ParseError("syntax", "the answer could not be read")


def read_quantity(raw: str) -> Quantity:
    """Read an answer as a number and a unit: the first reading of `read_quantities`.

    Raises:
        ParseError: the answer is not a number, alone or with a unit that is known.
    """
    return read_quantities(raw)[0]


@dataclass(frozen=True, slots=True)
class Reference:
    """The reference of a question: a value in a unit."""

    value: Fraction
    unit: str
    reading: UnitReading

    @property
    def absolute(self) -> Fraction:
        """Return the value in SI units, with the offset of a temperature level."""
        return self.value * self.reading.factor + (CELSIUS_OFFSET if self.reading.level else 0)


def read_reference(text: str) -> Reference:
    """Read the reference of a question: a number, a space, and a unit in its plain form.

    Raises:
        ParseError: the text is not such a reference.
    """
    head, _, unit = text.strip().partition(" ")
    found = _numbers(head)
    if "," in head or not found or found[0][1] or not unit.strip():
        raise ParseError("syntax", f"'{text}' is not a number with a unit")
    readings = unit_readings(_normal(unit))
    return Reference(found[0][0].value, unit.strip(), readings[0])


def compare_quantity(raw: str, reference: str) -> tuple[str, tuple[str, ...]]:
    """Read an answer and compare it with the reference of its question.

    Returns one of `EQUAL`, `TOO_FEW_FIGURES`, `DIFFERENT`, `WRONG_UNIT` and
    `NO_UNIT`, and the notes of the reader.  Where the number has two readings, such
    as 1,234, the better outcome of the two counts, and the first of two that are alike.

    Raises:
        ParseError: the answer could not be read.
    """
    wanted = read_reference(reference)
    best: tuple[str, tuple[str, ...]] | None = None
    for number, unit, readings in read_quantities(raw):
        relation, notes = _compare(number, unit, readings, wanted)
        if number.comma:
            notes += (DECIMAL_COMMA,)
        if best is None or _RANK[relation] < _RANK[best[0]]:
            best = (relation, notes)
    if best is None:  # no reading: `read_quantities` raises instead
        raise ParseError("syntax", "the answer could not be read")
    return best


def _compare(
    number: Number, unit: str, readings: list[UnitReading], wanted: Reference
) -> tuple[str, tuple[str, ...]]:
    """Compare one reading of an answer with the reference: the relation and the notes."""
    if not unit:
        return NO_UNIT, ()
    dimension = wanted.reading.dimension
    fitting = [reading for reading in readings if reading.dimension == dimension]
    notes: tuple[str, ...] = ()
    if fitting and fitting[0] != readings[0]:
        notes = ("the unit read in its second way",)
    if not fitting and unit == "C" and dimension == UNITS["°C"].dimension:
        # A bare C where a temperature is asked for: the degree Celsius without its sign.
        fitting, notes = [UnitReading(Fraction(1), dimension, True)], ("C read as °C",)
    if not fitting:
        return WRONG_UNIT, ()
    allowed = QUANTITY_TOLERANCE * abs(wanted.value) * wanted.reading.factor
    best = DIFFERENT
    for reading in fitting:
        offset = CELSIUS_OFFSET if reading.level else 0
        gap = abs(number.value * reading.factor + offset - wanted.absolute)
        if gap <= allowed:
            relation = EQUAL
        elif _as_far_as_it_goes(number, reading, wanted, gap):
            relation = TOO_FEW_FIGURES
        else:
            relation = DIFFERENT
        if _RANK[relation] < _RANK[best]:
            best = relation
    return best, notes


def _as_far_as_it_goes(
    number: Number, reading: UnitReading, wanted: Reference, gap: Fraction
) -> bool:
    """Tell whether a number that is not within the tolerance is right as far as its figures go.

    It shows fewer figures than were asked for, and the reference is less than one unit
    of its last place away.  A temperature on the other scale, such as 298 K for
    25.3 °C, is in that position even with three figures.  A number whose last place is
    larger than the reference itself, such as 0.0001 for 0.0000369, tells nothing about
    its figures: it must be the reference rounded to that place.
    """
    if number.figures >= QUANTITY_FIGURES and reading.level == wanted.reading.level:
        return False
    last = number.last * reading.factor
    # The reference as a number on the scale of the answer.
    size = abs(wanted.absolute - (CELSIUS_OFFSET if reading.level else 0))
    return gap < last and (last <= size or 2 * gap <= last)


# --------------------------------------------------------------------------
# Writing a quantity
# --------------------------------------------------------------------------


def number_text(value: Fraction | Decimal | str) -> str:
    """Return a value as the decimal of a reference: at most 12 significant digits."""
    with localcontext() as context:
        context.prec = REFERENCE_DIGITS
        context.rounding = ROUND_HALF_EVEN
        if isinstance(value, Fraction):
            number = Decimal(value.numerator) / Decimal(value.denominator)
        else:
            number = +Decimal(value)
    if number == 0:
        return "0"
    number = number.normalize()
    if -7 <= number.adjusted() <= REFERENCE_DIGITS - 1:
        return format(number, "f")
    sign, digits, _ = number.as_tuple()
    mantissa = str(digits[0]) + ("." + "".join(map(str, digits[1:])) if len(digits) > 1 else "")
    return f"{'-' if sign else ''}{mantissa}e{number.adjusted()}"


def quantity_text(value: Fraction | Decimal | str, unit: str) -> str:
    """Return the reference of a question: the number, a space, and the unit in its plain form."""
    return f"{number_text(value)} {unit}"


def _three_figures(number: str | Decimal) -> Decimal:
    """Return a number rounded to three significant figures, with its zeros."""
    value = Decimal(number)
    if value == 0:
        return Decimal("0.00")
    exact = value.quantize(
        Decimal(1).scaleb(value.adjusted() - QUANTITY_FIGURES + 1), ROUND_HALF_UP
    )
    if exact.adjusted() != value.adjusted():  # 9.996 becomes 10.0
        exact = exact.quantize(Decimal(1).scaleb(exact.adjusted() - QUANTITY_FIGURES + 1))
    return exact


_TO_SUPERSCRIPT = {plain: sign for sign, plain in _SUPERSCRIPTS.items()}
_PLAIN_POWER = re.compile(r"\^(?:\((-?[0-9]+)\)|(-?[0-9]+))")
_PLAIN_WORD = re.compile(r"[A-Za-z]+")


def _superscript(power: str) -> str:
    return "".join(_TO_SUPERSCRIPT[char] for char in power)


def _shown_word(match: re.Match[str]) -> str:
    word = match.group(0)
    if word == "degC":
        return "°C"
    if word.endswith("ohm"):
        word = word[:-3] + "Ω"
    if len(word) > 1 and word[0] == "u" and _symbol(word) is not None and _direct(word) is None:
        word = "μ" + word[1:]
    return word


def shown_unit(unit: str) -> str:
    """Return a unit in its usual signs: ``m/s^2`` as m/s², ``J/(mol*K)`` as J/(mol·K)."""
    text = _PLAIN_WORD.sub(_shown_word, unit)
    text = _PLAIN_POWER.sub(lambda match: _superscript(match.group(1) or match.group(2)), text)
    return text.replace("*", "·")


def shown_number(number: str) -> str:
    """Return a number rounded to three significant figures, as a page shows it."""
    value = _three_figures(number)
    sign = "\u2212" if value < 0 else ""
    value = abs(value)
    if value == 0 or -3 <= value.adjusted() <= 3:
        return sign + format(value, "f")
    mantissa = value.scaleb(-value.adjusted())
    return f"{sign}{mantissa:f} × 10{_superscript(str(value.adjusted()))}"


def shown_quantity(text: str) -> str:
    """Return a reference as a page shows it: three significant figures and the usual signs.

    ``45.2356181347 m/s^2`` becomes ``45.2 m/s²``.  A text that is no reference is
    returned as it is.
    """
    number, _, unit = text.strip().partition(" ")
    try:
        return f"{shown_number(number)} {shown_unit(unit.strip())}"
    except ArithmeticError:
        return text


def rounded_quantity(value: Fraction, unit: str) -> str:
    """Return a value in a unit as an answer in plain text, with three significant figures.

    A very small or large number is written as ``4.20*10^-3``.
    """
    number = _three_figures(Decimal(value.numerator) / Decimal(value.denominator))
    if number == 0 or -3 <= number.adjusted() <= 3:
        return f"{number:f} {unit}"
    return f"{number.scaleb(-number.adjusted()):f}*10^{number.adjusted()} {unit}"


def _latex_word(match: re.Match[str]) -> str:
    word = match.group(0)
    if word == "degC":
        return "^{\\circ}C"
    if word.endswith("ohm"):
        word = word[:-3] + "\\Omega "
    if len(word) > 1 and word[0] == "u" and _symbol(word) is not None and _direct(word) is None:
        word = "\\mu " + word[1:]
    return word


def quantity_latex(text: str) -> str:
    """Return a reference in LaTeX, with three significant figures: ``45.2\\,\\mathrm{m/s^{2}}``."""
    number, _, unit = text.strip().partition(" ")
    value = _three_figures(number)
    if value == 0 or -3 <= value.adjusted() <= 3:
        shown = format(value, "f")
    else:
        shown = f"{value.scaleb(-value.adjusted()):f} \\times 10^{{{value.adjusted()}}}"
    plain = _PLAIN_WORD.sub(_latex_word, unit.strip())
    plain = _PLAIN_POWER.sub(lambda match: f"^{{{match.group(1) or match.group(2)}}}", plain)
    body = plain.replace("*", "\\cdot ")
    return f"{shown}\\,\\mathrm{{{body}}}"
