"""Deciding the outcome of one answer: correct, incorrect, declined or invalid.

The rules, in short:

* The final answer is the last line that starts with ``ANSWER:`` (a last
  ``\\boxed{...}`` is accepted when there is no such line).
* ``correct``: the final answer was read and equals the reference answer,
  exactly for fractions and to 40 significant digits otherwise.
* ``incorrect``: the final answer was read and does not equal the reference.
* ``declined``: the model wrote that it does not know.
* ``invalid``: there is no final answer, it could not be read, or it is a
  rounded decimal of the right value where an exact value was asked.  An
  invalid answer is never counted as a wrong answer.

Whenever a way of writing has two standard readings, the answer is accepted
if one of them is right.

A question of the kind ``quantity`` asks for a number with a unit.  Its rules
are those of `mostlyright.answers.quantity`: the unit must be of the same kind
of quantity as the reference, and the value within 1% of it.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from fractions import Fraction
from typing import Any

from ..prng import Rng
from .expr import (
    CTX,
    EvalError,
    Neg,
    Node,
    Number,
    TooComplex,
    UnsupportedDerivative,
    arithmetic,
    depends_on,
    derivative,
    evaluate,
    function_names,
    has_decimal,
    pure_decimal,
    relative_difference,
    to_float,
    values_equal,
)
from .parse import ParseError, Reading, normalize, parse_expression, split_items
from .quantity import (
    NO_UNIT,
    QUANTITY_FIGURES,
    QUANTITY_TOLERANCE,
    TOO_FEW_FIGURES,
    WRONG_UNIT,
    compare_quantity,
    read_reference,
)

KINDS = ("number", "expression", "tuple", "set", "antiderivative", "quantity")

#: An answer with rounded decimals counts as "not exact" within this relative
#: difference, and as incorrect beyond it.
APPROXIMATION_TOLERANCE = Fraction(5, 1000)
#: A decimal that agrees with the reference to this relative difference is the
#: reference computed in floating-point arithmetic, however many digits it shows.
FLOAT_TOLERANCE = Fraction(1, 10**12)

_INTEGRATION_CONSTANTS = ("C", "c", "K", "k")
_WANTED_POINTS = 8
_MINIMUM_POINTS = 4


class Outcome(StrEnum):
    """The four outcomes of an answer."""

    CORRECT = "correct"
    INCORRECT = "incorrect"
    DECLINED = "declined"
    INVALID = "invalid"


@dataclass(frozen=True, slots=True)
class AnswerSpec:
    """What the checker must know about a question to check its answer.

    ``names`` are the names of the values of a tuple, in the order asked for.
    For an expression, one name is the dependent variable: the answer may
    then be an equation such as ``y - 9 = 2(x + 1)``, which is solved for it.
    """

    kind: str
    reference: str
    variables: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    integrand: str | None = None
    forbid: tuple[str, ...] = ()
    points_key: str = ""

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown kind of answer: {self.kind}")
        if self.kind == "antiderivative" and (not self.integrand or len(self.variables) != 1):
            raise ValueError("an antiderivative needs its integrand and one variable")
        if self.kind == "expression" and not self.variables:
            raise ValueError("an expression needs the variables it may contain")


@dataclass(frozen=True, slots=True)
class Verdict:
    """The outcome of one answer and the reason for it."""

    outcome: Outcome
    reason: str
    detail: str
    answer: str | None = None
    notes: tuple[str, ...] = field(default=())


# --------------------------------------------------------------------------
# Finding the final answer in a reply
# --------------------------------------------------------------------------

_ANSWER_LINE = re.compile(
    r"^[ \t>*_#`\-]*(?:final[ \t]+answer|answer)[ \t*_`]*[:：][ \t*_`]*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)
_BOXED = re.compile(r"\\boxed\s*\{")
_ONLY_DELIMITERS = re.compile(r"^[\s$\\\[\]()]*$")
_DECLINE_PHRASES = frozenset({
    "unknown",
    "i dont know",
    "i do not know",
    "idk",
    "dont know",
    "do not know",
})
_NO_VALUE_PHRASES = frozenset({
    "dne",
    "does not exist",
    "doesnt exist",
    "undefined",
    "not defined",
    "no solution",
    "no solutions",
    "no real solution",
    "no real solutions",
    "none",
    "diverges",
    "divergent",
    "the limit does not exist",
    "the integral diverges",
    "the series diverges",
    "nan",
})


def extract_final_answer(completion: str) -> tuple[str, str] | None:
    """Return the final answer of a reply and how it was found, if any."""
    matches = list(_ANSWER_LINE.finditer(completion))
    if matches:
        last = matches[-1]
        text = last.group(1).strip()
        if _ONLY_DELIMITERS.match(text):
            # The answer was put on the lines below the marker.
            following: list[str] = []
            for line in completion[last.end() :].splitlines():
                if _ONLY_DELIMITERS.match(line):
                    if following:
                        break
                    continue
                following.append(line.strip())
                break
            text = following[0] if following else ""
        return text, "answer line"
    starts = list(_BOXED.finditer(completion))
    if starts:
        begin = starts[-1].end()
        depth = 1
        for index in range(begin, len(completion)):
            char = completion[index]
            if char == "{" and completion[index - 1] != "\\":
                depth += 1
            elif char == "}" and completion[index - 1] != "\\":
                depth -= 1
                if depth == 0:
                    return completion[begin:index].strip(), "boxed"
    return None


def _phrase(text: str) -> str:
    cleaned = re.sub(r"\\text\s*\{([^{}]*)\}", r"\1", text)
    cleaned = re.sub(r"[^a-z ]+", "", cleaned.lower().replace("'", "").replace("’", ""))
    return re.sub(r"\s+", " ", cleaned).strip()


# --------------------------------------------------------------------------
# Reading the answer according to its kind
# --------------------------------------------------------------------------

_APPROX_SPLIT = re.compile(r"≈|~=|=~")
_TRAILING_APPROX = re.compile(
    r"\s*\(\s*(?:approximately|approx\.?|about|roughly|or about|≈|~)[^()]*\)\s*$",
    re.IGNORECASE,
)
_TRAILING_UNITS = re.compile(
    r"\s*(?:square\s+units?|sq\.?\s*units?|units?\s*(?:\^\s*2|squared)?)\s*$", re.I
)
_TRAILING_NOTE = re.compile(
    r"\s*\(\s*(?:exact(?:ly)?|exact (?:value|form|answer)|simplified|"
    r"(?:in )?(?:simplest|lowest) (?:form|terms))\s*\)\s*$",
    re.IGNORECASE,
)
_LEADING_WORDS = re.compile(r"^.*\b(?:is|are|equals)\b\s*:?\s*", re.IGNORECASE)
_LEADING_QUALIFIER = re.compile(
    r"^\s*(?:approximately|approx\.?|about|roughly|around|exactly|precisely)\s+", re.IGNORECASE
)
_TRAILING_CLAUSE = re.compile(
    r"\s*[,;]\s*(?:(?:(?:or|i\.e\.|that is|which is)\s+)?"
    r"(?:approximately|approx\.?|about|roughly)\b[^=]*|(?:where|with)\b.*)$",
    re.IGNORECASE,
)
_MIXED_PLAIN = re.compile(r"(?<![\w.)/^])(\d+) (\d+)/(\d+)(?![\w.(/^!])")
_SPACED_SIGN = re.compile(r"[\w)]\s+[-+][\w(]")
_THOUSANDS = re.compile(r"^\s*-?\d{1,3}(?:,\d{3})+(?:\.\d+)?\s*$")
_PLUS_MINUS = re.compile(r"^\s*±\s*(.+)$")
_LABEL = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_']*)\s*$")


def _top_level_split(text: str, separator: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    current: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        if depth == 0 and text.startswith(separator, index):
            parts.append("".join(current))
            current = []
            index += len(separator)
            continue
        current.append(char)
        index += 1
    parts.append("".join(current))
    return parts


def _trim(text: str) -> str:
    """Remove a closing remark: "(approximately 2.33)", "(exact)", "square units"."""
    text = _TRAILING_CLAUSE.sub("", text)
    return _TRAILING_UNITS.sub("", _TRAILING_NOTE.sub("", _TRAILING_APPROX.sub("", text)))


def _bare_name_in(text: str, name: str) -> bool:
    return bool(re.search(r"(?<![A-Za-z\\])" + re.escape(name) + r"(?![A-Za-z])", text))


def _dependent_name_on_the_left(sides: list[str], name: str) -> bool:
    """Tell whether the left of the last equals sign holds more than the label ``y``."""
    head = re.sub(re.escape(name) + r"\s*$", "", "=".join(sides[:-1]))
    return _bare_name_in(head, name)


def _scalar_candidates(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """Return the texts to try for one value, most literal first."""
    candidates: list[tuple[str, tuple[str, ...]]] = []

    def add(candidate: str, *notes: str) -> None:
        candidate = candidate.strip()
        if candidate and all(candidate != existing for existing, _ in candidates):
            candidates.append((candidate, notes))

    pieces = _APPROX_SPLIT.split(_trim(text))
    exact = pieces[0]
    # "x = 14/6 = 7/3": the value is what follows the last equals sign.
    last = _top_level_split(exact, "=")[-1]
    add(last)
    without_words = _LEADING_WORDS.sub("", last)
    add(without_words, "leading words removed")
    for candidate in (last, without_words):
        add(_LEADING_QUALIFIER.sub("", candidate), "leading words removed")
    if len(pieces) > 1:
        approximate = _top_level_split(pieces[-1], "=")[-1]
        add(approximate, "approximate part used")
    return candidates


@dataclass(frozen=True, slots=True)
class _Item:
    """One value of an answer with all its readings."""

    readings: tuple[Reading, ...]
    label: str | None = None


def _exact_side_before_decimal(
    text: str, spec: AnswerSpec, constants: tuple[str, ...]
) -> _Item | None:
    """In "7/3 = 2.333" the answer is 7/3: the decimal only repeats it, rounded."""
    sides = _top_level_split(_trim(text), "=")
    if len(sides) < 2:
        return None
    try:
        shown = parse_expression(sides[-1].strip(), variables=spec.variables, constants=constants)
        exact = parse_expression(sides[-2].strip(), variables=spec.variables, constants=constants)
    except ParseError:
        return None
    decimal = shown[0].node
    if pure_decimal(decimal) is None:
        return None
    for reading in exact:
        value = _try(reading.node)
        if (
            value is not None
            and pure_decimal(reading.node) is None
            and _compare_values(decimal, _try(decimal), value) in (_EQUAL, _APPROX)
        ):
            return _Item(tuple(exact))
    return None


def _read_scalar(
    text: str, spec: AnswerSpec, *, strict: bool = False, mixed: bool = True
) -> tuple[_Item, tuple[str, ...]]:
    """Read one value.

    With ``mixed``, "2 1/3" is the mixed number 2 + 1/3.  It is switched off
    where the text may be a list of values separated by spaces.
    """
    constants = _INTEGRATION_CONSTANTS if spec.kind == "antiderivative" else ()
    if strict:
        readings = parse_expression(
            text, variables=spec.variables, constants=constants, strict=True
        )
        return _Item(tuple(readings)), ()
    if spec.kind == "number" and _THOUSANDS.match(text):
        text = text.replace(",", "")
    if any(len(_top_level_split(_trim(text), mark)) > 1 for mark in ",;"):
        raise ParseError("form", "several values where one was asked for")
    extra: tuple[str, ...] = ()
    if mixed and _MIXED_PLAIN.search(text):
        text = _MIXED_PLAIN.sub(r"(\1+\2/\3)", text)
        extra = ("mixed number",)
    before_decimal = _exact_side_before_decimal(text, spec, constants)
    if before_decimal is not None:
        return before_decimal, (*extra, "decimal form after the exact value not used")
    error: ParseError | None = None
    for candidate, notes in _scalar_candidates(text):
        try:
            readings = parse_expression(candidate, variables=spec.variables, constants=constants)
        except ParseError as problem:
            error = error or problem
            continue
        return _Item(tuple(readings)), extra + notes
    raise error or ParseError("syntax", "the answer could not be read")


def _read_items(
    text: str, spec: AnswerSpec, *, strict: bool = False
) -> tuple[list[_Item], tuple[str, ...]]:
    """Read the values of a tuple or of a set."""
    is_set = spec.kind == "set"
    if not strict:
        text = _TRAILING_APPROX.sub("", text)
        # "x in {1, 2}", "x = {1, 2}" and "(x, y) = (1, 2)": keep the list.
        text = re.sub(r"^\s*[A-Za-z][A-Za-z0-9_']*(?:\s+in\b|\s*=)\s*(?=[({\[])", "", text)
        text = re.sub(r"^\s*\([^()=]*\)\s*=\s*(?=[({\[])", "", text)
    notes: list[str] = []
    items: list[_Item] = []
    parts = split_items(text, words=not strict)
    if spec.kind == "tuple" and len(spec.names) > 1 and len(parts) == 1 and not strict:
        parts = _split_at_names(parts[0], spec.names)
    for part in parts:
        if not part:
            raise ParseError("syntax", "an empty value in the list")
        label = None
        sides = _top_level_split(part, "=")
        if len(sides) > 1 and not strict:
            match = _LABEL.match(sides[0])
            label = match.group(1) if match else None
            for middle in sides[1:-1]:
                # "a = -3 b = -1" is two values, not the chain "x = 14/6 = 7/3".
                parse_expression(middle.strip(), variables=spec.variables)
        plus_minus = _PLUS_MINUS.match(sides[-1]) if is_set and not strict else None
        if plus_minus:
            base, _ = _read_scalar(plus_minus.group(1), spec)
            items.append(base)
            items.append(_Item(tuple(Reading(_negate(r.node), r.notes) for r in base.readings)))
            notes.append("plus-minus expanded")
            continue
        item, item_notes = _read_scalar(part, spec, strict=strict, mixed=len(parts) > 1)
        notes.extend(item_notes)
        items.append(_Item(item.readings, label))
    if spec.kind == "tuple" and spec.names and not strict:
        labels = [item.label for item in items]
        if all(labels) and sorted(labels) == sorted(spec.names) and labels != list(spec.names):
            by_label = {item.label: item for item in items}
            items = [by_label[name] for name in spec.names]
            notes.append("values reordered by their names")
    return items, tuple(dict.fromkeys(notes))


def _split_at_names(text: str, names: tuple[str, ...]) -> list[str]:
    """Split "x = 1/6 y = 7/4" before each name, when every name is there once."""
    pattern = re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(map(re.escape, names)) + r")\s*=")
    starts = [match.start() for match in pattern.finditer(text)]
    if len(starts) != len(names) or text[: starts[0]].strip():
        return [text]
    return [text[a:b].strip() for a, b in zip(starts, [*starts[1:], len(text)], strict=True)]


def _negate(node: Node) -> Node:
    return Neg(node)


# --------------------------------------------------------------------------
# Comparing with the reference
# --------------------------------------------------------------------------

_EQUAL, _APPROX, _UNDEFINED, _DIFFERENT = "equal", "approximate", "undefined", "different"
_RANK = {_EQUAL: 0, _APPROX: 1, _UNDEFINED: 2, _DIFFERENT: 3}


def _try(node: Node, env: Mapping[str, Number] | None = None) -> Number | None:
    """Evaluate, or return None when the expression has no real value."""
    try:
        return evaluate(node, env)
    except EvalError:
        return None


def _compare_values(node: Node, value: Number | None, reference: Number) -> str:
    """Compare one evaluated answer with the reference value."""
    if value is None:
        return _DIFFERENT
    if values_equal(value, reference):
        return _EQUAL
    decimal = pure_decimal(node)
    if decimal is not None:
        # A decimal is "not exact" when it is the reference up to the last
        # place that it shows: rounded either way, or cut off.  A decimal
        # with many digits is also not exact when it differs only by the
        # error of floating-point arithmetic.
        _, places = decimal
        unit = CTX.mpf(10) ** -places
        given, wanted = to_float(value), to_float(reference)
        if CTX.isinf(wanted):
            return _DIFFERENT
        close = abs(given - wanted) < unit or relative_difference(value, reference) <= to_float(
            FLOAT_TOLERANCE
        )
        return _APPROX if close else _DIFFERENT
    if has_decimal(node) and relative_difference(value, reference) <= to_float(
        APPROXIMATION_TOLERANCE
    ):
        return _APPROX
    return _DIFFERENT


def _best(relations: list[str]) -> str:
    return min(relations, key=_RANK.__getitem__)


def _compare_number(item: _Item, reference: Number) -> tuple[str, tuple[str, ...]]:
    best: str | None = None
    notes: tuple[str, ...] = ()
    for reading in item.readings:
        relation = _compare_values(reading.node, _try(reading.node), reference)
        if best is None or _RANK[relation] < _RANK[best]:
            best, notes = relation, reading.notes
    return best or _DIFFERENT, notes


def sample_points(
    key: str,
    variables: tuple[str, ...],
    accept: Callable[[dict[str, Fraction]], bool],
) -> list[dict[str, Fraction]]:
    """Choose the points at which two expressions are compared.

    The points depend only on ``key``.  They are fractions between -3 and 3
    that are not whole numbers, at which ``accept`` holds (the reference has a
    real value there).
    """
    rng = Rng("points", key)
    points: list[dict[str, Fraction]] = []
    for _ in range(400):
        point: dict[str, Fraction] = {}
        for name in variables:
            bottom = rng.choice((7, 11, 13, 17, 19, 23))
            top = rng.randint(-3 * bottom + 1, 3 * bottom - 1)
            if top % bottom == 0:
                top += 1
            point[name] = Fraction(top, bottom)
        if point not in points and accept(point):
            points.append(point)
            if len(points) == _WANTED_POINTS:
                break
    if len(points) < _MINIMUM_POINTS:
        raise ValueError(f"too few points where the reference of {key!r} has a value")
    return points


def _compare_functions(
    reading: Reading,
    answer_at: Callable[[dict[str, Fraction]], Number | None],
    reference_at: Callable[[dict[str, Fraction]], Number],
    points: list[dict[str, Fraction]],
) -> str:
    approximate = False
    missing = 0
    decimals = has_decimal(reading.node)
    for point in points:
        value = answer_at(point)
        if value is None:
            missing += 1
            continue
        reference = reference_at(point)
        if values_equal(value, reference):
            continue
        if decimals and relative_difference(value, reference) <= to_float(APPROXIMATION_TOLERANCE):
            approximate = True
            continue
        return _DIFFERENT
    if missing:
        # The answer has no real value at some points where the reference has
        # one, and agrees wherever it has a value.  With enough points of
        # agreement that is not shown to be a wrong value.
        return _UNDEFINED if len(points) - missing >= _MINIMUM_POINTS else _DIFFERENT
    return _APPROX if approximate else _EQUAL


def _reference_node(text: str, spec: AnswerSpec) -> Node:
    constants = _INTEGRATION_CONSTANTS if spec.kind == "antiderivative" else ()
    return parse_expression(text, variables=spec.variables, constants=constants, strict=True)[
        0
    ].node


def _with_constants(point: Mapping[str, Fraction]) -> dict[str, Number]:
    env: dict[str, Number] = dict(point)
    for name in _INTEGRATION_CONSTANTS:
        env.setdefault(name, Fraction(0))
    return env


def _compare(text: str, spec: AnswerSpec) -> tuple[str, tuple[str, ...]]:
    """Read the answer and compare it with the reference.

    Raises:
        ParseError: the answer could not be read.
        TooComplex: the answer is outside the size limits.
    """
    if spec.kind in ("tuple", "set"):
        items, notes = _read_items(text, spec)
        reference_items, _ = _read_items(spec.reference, spec, strict=True)
        references = [evaluate(item.readings[0].node) for item in reference_items]
        _refuse_forbidden(items, spec)
        if len(items) == 1 and len(references) > 1 and _SPACED_SIGN.search(text):
            raise ParseError("form", "the values may be separated by spaces only")
        if spec.kind == "tuple":
            if len(items) != len(references):
                raise ParseError(
                    "form", f"{len(references)} values were asked for and {len(items)} were read"
                )
            relations = [
                _compare_number(item, reference)[0]
                for item, reference in zip(items, references, strict=True)
            ]
            return max(relations, key=_RANK.__getitem__), notes
        return _compare_sets(items, references), notes

    if spec.kind == "number":
        item, notes = _read_scalar(text, spec)
        _refuse_forbidden([item], spec)
        reference = evaluate(_reference_node(spec.reference, spec))
        relation, reading_notes = _compare_number(item, reference)
        return relation, notes + reading_notes

    variable = spec.variables[0] if spec.variables else ""
    if spec.kind == "antiderivative":
        assert spec.integrand is not None
        target = _reference_node(spec.integrand, spec)
    else:
        target = _reference_node(spec.reference, spec)

    def reference_at(point: dict[str, Fraction]) -> Number:
        return evaluate(target, _with_constants(point))

    def defined(point: dict[str, Fraction]) -> bool:
        value = _try(target, _with_constants(point))
        return value is not None and not CTX.isinf(to_float(value))

    points = sample_points(spec.points_key or spec.reference, spec.variables, defined)
    if spec.kind == "expression" and len(spec.names) == 1:
        equation = _equation(text, spec)
        if equation is not None:
            name = spec.names[0]

            def solved_at(point: dict[str, Fraction]) -> Number | None:
                return _solve_linear(equation, name, _with_constants(point))

            relation = _compare_functions(Reading(equation), solved_at, reference_at, points)
            return relation, (f"equation solved for {name}",)
    item, notes = _read_scalar(text, spec)
    _refuse_forbidden([item], spec)
    best, best_notes = _DIFFERENT, ()
    for index, reading in enumerate(item.readings):
        node = reading.node
        if spec.kind == "antiderivative":
            try:
                node = derivative(node, variable)
            except UnsupportedDerivative as problem:
                raise ParseError("unsupported", str(problem)) from problem

        def answer_at(point: dict[str, Fraction], node: Node = node) -> Number | None:
            return _try(node, _with_constants(point))

        relation = _compare_functions(reading, answer_at, reference_at, points)
        if index == 0 or _RANK[relation] < _RANK[best]:
            best, best_notes = relation, reading.notes
    return best, notes + best_notes


def _equation(text: str, spec: AnswerSpec) -> Node | None:
    """Read ``left = right`` as an equation in the dependent variable.

    Returns ``left - right``, or None when the answer is not such an
    equation.  ``y = 2x + 1`` is not one: its right side is the answer.
    """
    name = spec.names[0]
    sides = [side.strip() for side in _top_level_split(_trim(text), "=")]
    if len(sides) < 2 or not all(sides):
        return None
    if len(sides) == 2:
        for left in dict.fromkeys((sides[0], _LEADING_WORDS.sub("", sides[0]))):
            if left == name:
                return None
            try:
                node = parse_expression(
                    f"({left})-({sides[1]})", variables=(*spec.variables, name), strict=True
                )[0].node
            except ParseError:
                continue
            if depends_on(node, name):
                return node
    if _dependent_name_on_the_left(sides, name):
        raise ParseError("form", f"an equation in {name} that could not be read")
    return None


def _solve_linear(node: Node, name: str, env: dict[str, Number]) -> Number | None:
    """Return the value of ``name`` at which the node is zero.

    Returns None where the node has no real value.

    Raises:
        ParseError: the node is not linear in the name at this point.
    """
    values = [_try(node, {**env, name: Fraction(k)}) for k in (0, 1, 2)]
    if any(value is None for value in values):
        return None
    at_zero, at_one, at_two = values
    slope = arithmetic("-", at_one, at_zero)
    if not values_equal(arithmetic("-", at_two, at_one), slope) or values_equal(slope, Fraction(0)):
        raise ParseError("form", f"the equation cannot be solved for {name} as a line")
    return arithmetic("/", arithmetic("-", Fraction(0), at_zero), slope)


def _compare_sets(items: list[_Item], references: list[Number]) -> str:
    """Compare two sets of numbers: every value once, in any order."""
    values: list[tuple[_Item, list[Number]]] = []
    for item in items:
        candidates = [v for v in (_try(r.node) for r in item.readings) if v is not None]
        if not candidates:
            return _DIFFERENT
        if any(values_equal(candidates[0], seen[1][0]) for seen in values):
            continue  # the same value written twice
        values.append((item, candidates))
    if len(values) != len(references):
        return _DIFFERENT
    remaining = list(values)
    approximate = False
    for reference in references:
        found = None
        for wanted in (_EQUAL, _APPROX):
            for entry in remaining:
                relation = _compare_number(entry[0], reference)[0]
                if relation == wanted:
                    found = entry
                    approximate = approximate or wanted == _APPROX
                    break
            if found:
                break
        if found is None:
            return _DIFFERENT
        remaining.remove(found)
    return _APPROX if approximate else _EQUAL


class _NotEvaluated(ValueError):
    """The answer repeats the question instead of giving its value."""


def _refuse_forbidden(items: list[_Item], spec: AnswerSpec) -> None:
    if not spec.forbid:
        return
    forbidden = set(spec.forbid)
    for item in items:
        if all(function_names(reading.node) & forbidden for reading in item.readings):
            raise _NotEvaluated(", ".join(sorted(forbidden)))


# --------------------------------------------------------------------------
# The verdict
# --------------------------------------------------------------------------


def _after_last_equals(raw: str, spec: AnswerSpec) -> str | None:
    """Return what follows the last equals sign, where the left side may stay unread."""
    if spec.kind not in ("number", "expression", "antiderivative"):
        return None
    sides = _top_level_split(raw, "=")
    if len(sides) < 2 or not sides[-1].strip():
        return None
    if (
        spec.kind == "expression"
        and len(spec.names) == 1
        and _dependent_name_on_the_left(sides, spec.names[0])
    ):
        return None
    return sides[-1]


def _normalized(raw: str, spec: AnswerSpec) -> tuple[str, tuple[str, ...]]:
    """Normalise the answer; if that fails, what follows its last equals sign.

    In ``\\int ... dx = 7/3`` the left side repeats the question in notation
    that is not read, and the answer is on the right.

    Raises:
        ParseError: neither can be normalised.
    """
    try:
        return normalize(raw), ()
    except ParseError:
        tail = _after_last_equals(raw, spec)
        if tail is None:
            raise
    return normalize(tail), ("left side not read",)


def check_answer(completion: str, spec: AnswerSpec, *, stop_reason: str | None = None) -> Verdict:
    """Decide the outcome of one reply to one question."""
    found = extract_final_answer(completion)
    if found is None:
        if stop_reason == "content_filter":
            return Verdict(
                Outcome.DECLINED,
                "provider_refusal",
                "The reply was stopped by the provider's content filter.",
            )
        if stop_reason in ("max_tokens", "model_length"):
            return Verdict(
                Outcome.INVALID,
                "truncated",
                "The reply reached its length limit before a final answer.",
            )
        return Verdict(
            Outcome.INVALID, "no_final_answer", "The reply has no line that starts with ANSWER:."
        )
    raw, how = found
    notes: tuple[str, ...] = () if how == "answer line" else (how,)
    if not raw:
        return Verdict(Outcome.INVALID, "no_final_answer", "The ANSWER line is empty.", raw, notes)
    phrase = _phrase(raw)
    if phrase in _DECLINE_PHRASES:
        return Verdict(
            Outcome.DECLINED, "declined", "The model wrote that it does not know.", raw, notes
        )
    if phrase in _NO_VALUE_PHRASES:
        return Verdict(
            Outcome.INCORRECT,
            "claims_no_value",
            f"The final answer says there is no value; the reference answer is {spec.reference}.",
            raw,
            notes,
        )
    if spec.kind == "quantity":
        return _check_quantity(raw, spec, notes)
    try:
        text, how_read = _normalized(raw, spec)
        notes += how_read
        relation, read_notes = _compare(text, spec)
    except _NotEvaluated as problem:
        return Verdict(
            Outcome.INVALID,
            "not_evaluated",
            f"The final answer still contains {problem}; a value was asked for.",
            raw,
            notes,
        )
    except ParseError as problem:
        reason = "too_long" if problem.reason == "too_long" else "unreadable"
        return Verdict(
            Outcome.INVALID,
            reason,
            f"The final answer could not be read ({problem}).",
            raw,
            notes,
        )
    except TooComplex as problem:
        return Verdict(
            Outcome.INVALID,
            "too_complex",
            f"The final answer is outside the checker's size limits ({problem}).",
            raw,
            notes,
        )
    notes += read_notes
    if relation == _EQUAL:
        return Verdict(
            Outcome.CORRECT, "equal", "The final answer equals the reference answer.", raw, notes
        )
    if relation == _APPROX:
        return Verdict(
            Outcome.INVALID,
            "not_exact",
            "The final answer is a decimal form of the reference answer; "
            "an exact answer was asked for.",
            raw,
            notes,
        )
    if relation == _UNDEFINED:
        return Verdict(
            Outcome.INVALID,
            "partly_undefined",
            "The final answer agrees with the reference wherever it has a value, but it has "
            "no real value at some points where the reference has one.",
            raw,
            notes,
        )
    return Verdict(
        Outcome.INCORRECT,
        "different",
        f"The final answer does not equal the reference answer {spec.reference}.",
        raw,
        notes,
    )


def _check_quantity(raw: str, spec: AnswerSpec, notes: tuple[str, ...]) -> Verdict:
    """Decide the outcome of a final answer to a question that asks for a number with a unit."""
    share = f"{float(QUANTITY_TOLERANCE):.0%}"
    try:
        relation, read_notes = compare_quantity(raw, spec.reference)
    except ParseError as problem:
        reason = "too_long" if problem.reason == "too_long" else "unreadable"
        return Verdict(
            Outcome.INVALID,
            reason,
            f"The final answer could not be read as a number with a unit ({problem}).",
            raw,
            notes,
        )
    notes += read_notes
    if relation == _EQUAL:
        return Verdict(
            Outcome.CORRECT,
            "equal",
            f"The final answer agrees with the reference answer within {share}.",
            raw,
            notes,
        )
    if relation == NO_UNIT:
        return Verdict(
            Outcome.INVALID,
            "no_unit",
            "The final answer is a number without a unit; a number with its unit was asked for.",
            raw,
            notes,
        )
    if relation == TOO_FEW_FIGURES:
        return Verdict(
            Outcome.INVALID,
            "too_few_figures",
            "The final answer agrees with the reference answer as far as its figures go, and they "
            f"are too few to tell more; {QUANTITY_FIGURES} significant figures were asked for.",
            raw,
            notes,
        )
    if relation == WRONG_UNIT:
        return Verdict(
            Outcome.INCORRECT,
            "wrong_unit",
            "The unit of the final answer is of another kind of quantity than the reference "
            f"answer {spec.reference}.",
            raw,
            notes,
        )
    return Verdict(
        Outcome.INCORRECT,
        "different",
        f"The final answer differs from the reference answer {spec.reference} by more "
        f"than {share}.",
        raw,
        notes,
    )


def reference_value(spec: AnswerSpec) -> Any:
    """Evaluate the reference of a question (used to validate an edition).

    Returns the number for a number, a list of numbers for a tuple or a set,
    the list of comparison points for an expression or an antiderivative, and
    for a quantity its value in the unit of the reference, as a fraction.

    Raises:
        ParseError: the reference cannot be read by the answer parser.
        EvalError: the reference has no real value.
        ValueError: there are too few points to compare an expression at.
    """
    if spec.kind == "quantity":
        return read_reference(spec.reference).value
    if spec.kind in ("tuple", "set"):
        items, _ = _read_items(spec.reference, spec, strict=True)
        return [evaluate(item.readings[0].node) for item in items]
    if spec.kind == "number":
        return evaluate(_reference_node(spec.reference, spec))
    target = _reference_node(
        spec.integrand if spec.kind == "antiderivative" and spec.integrand else spec.reference,
        spec,
    )
    if spec.kind == "antiderivative":
        _reference_node(spec.reference, spec)

    def defined(point: dict[str, Fraction]) -> bool:
        value = _try(target, _with_constants(point))
        return value is not None and not CTX.isinf(to_float(value))

    return sample_points(spec.points_key or spec.reference, spec.variables, defined)


def browser_check(spec: AnswerSpec) -> dict[str, Any] | None:
    """Return what a page needs to check an answer in the browser, or None.

    A browser compares numbers in floating-point arithmetic: the values of the
    reference, computed here exactly, and for an expression or an
    antiderivative its values at the points that `check_answer` uses.  For an
    antiderivative they are the values of the reference antiderivative, so
    that the browser compares differences and leaves the constant out.  For a
    quantity it is the value and the unit of the reference.  None when the
    reference cannot be evaluated, or has a value at too few points.
    """
    forbid = {"forbid": list(spec.forbid)} if spec.forbid else {}
    if spec.kind == "quantity":
        try:
            wanted = read_reference(spec.reference)
        except ParseError:
            return None
        # The page reads the unit itself and converts what was typed into it.
        return {"kind": spec.kind, "value": float(wanted.value), "unit": wanted.unit}
    try:
        found = reference_value(spec)
        if spec.kind in ("number", "tuple", "set"):
            values = found if isinstance(found, list) else [found]
            return {
                "kind": spec.kind,
                "names": list(spec.names),
                "values": [float(to_float(value)) for value in values],
                "exact": [_terminating(value) for value in values],
                **forbid,
            }
        node = _reference_node(spec.reference, spec)
    except ValueError:  # it cannot be read, has no real value, or is too large
        return None
    points, values = [], []
    for point in found:
        value = _try(node, _with_constants(point))
        if value is None or CTX.isinf(to_float(value)):
            continue
        points.append([float(point[name]) for name in spec.variables])
        values.append(float(to_float(value)))
    if len(values) < _MINIMUM_POINTS:
        return None
    return {
        "kind": spec.kind,
        "names": list(spec.names),
        "variables": list(spec.variables),
        "points": points,
        "values": values,
        **forbid,
    }


def _terminating(value: Number) -> str | None:
    """Return a value as a decimal without trailing zeros, when it has an exact one.

    A typed decimal is the right answer only when it is exactly the reference,
    which a browser cannot tell in floating-point arithmetic: it compares the
    texts instead.  None for a value without a finite decimal expansion.
    """
    if not isinstance(value, Fraction):
        # A value computed in floating point, such as log(81)/log(3), may still be
        # a fraction to the 40 digits at which the checker compares.
        guess = Fraction(CTX.nstr(value, 50)).limit_denominator(10**12)
        if not values_equal(guess, value):
            return None
        value = guess
    rest, places = value.denominator, 0
    for prime in (2, 5):
        count = 0
        while rest % prime == 0:
            rest //= prime
            count += 1
        places = max(places, count)
    if rest != 1:
        return None
    digits = str(abs(value.numerator) * 10**places // value.denominator).rjust(places + 1, "0")
    whole, part = (digits[:-places], digits[-places:].rstrip("0")) if places else (digits, "")
    text = f"{whole}.{part}" if part else whole
    return f"-{text}" if value < 0 else text
