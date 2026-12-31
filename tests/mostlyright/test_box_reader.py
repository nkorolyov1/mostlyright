"""The answer box reads a text as the checker of the guide reads it.

The box runs in the browser, in JavaScript (check.js).  These tests run it with Node.js,
when it is installed: its reader against that of the checker (answers/parse.py), reading by
reading, and its verdicts against those of the checker for the ways of writing that have
gone wrong or that have more than one reading, on questions of five packaged editions.
"""

from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from mostlyright.answers.check import AnswerSpec, browser_check, check_answer
from mostlyright.answers.expr import Bin, Call, Const, Fact, Inf, Neg, Node, Num, Sym
from mostlyright.answers.parse import ParseError, normalize, parse_expression
from mostlyright.edition import load_edition
from mostlyright.page import CHECK_SCRIPT

from .test_check_js import AGREES

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")

EDITIONS = ("pilot", "second-2026-12", "harder-2026-12", "geometry-2026-12", "statistics-2026-12")


def _node(script: str, asked: object, folder: Path) -> Any:
    """Return what a script makes of `asked`: it gets the path of check.js and that of a file."""
    assert NODE is not None
    (folder / "check.js").write_text(CHECK_SCRIPT, encoding="utf-8")
    (folder / "asked.json").write_text(json.dumps(asked), encoding="utf-8")
    done = subprocess.run(
        [NODE, "-e", script, str(folder / "check.js"), str(folder / "asked.json")],
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


#: What the box says to each text; a script that fails on one of them fails the test.
_SAID = """
const { check } = require(process.argv[1]);
const asked = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
process.stdout.write(JSON.stringify(asked.map((one) => check(one.text, one.data).result)));
"""


def _said(pairs: list[tuple[AnswerSpec, str]], folder: Path) -> list[str]:
    """Return what the box says to each typed answer."""
    asked = [{"text": text, "data": browser_check(spec)} for spec, text in pairs]
    return list(_node(_SAID, asked, folder))


def _differences(pairs: list[tuple[AnswerSpec, str]], folder: Path) -> list[tuple[str, ...]]:
    """Return the typed answers on which the box and the checker do not agree."""
    outcomes = [check_answer(f"ANSWER: {text}", spec).outcome.value for spec, text in pairs]
    return [
        (spec.reference, text, outcome, result)
        for (spec, text), outcome, result in zip(pairs, outcomes, _said(pairs, folder), strict=True)
        if result not in AGREES[outcome]
    ]


def _number(reference: str) -> AnswerSpec:
    return AnswerSpec("number", reference, points_key="n")


def _in(reference: str, *variables: str) -> AnswerSpec:
    return AnswerSpec("expression", reference, variables=variables, points_key="e")


POINT = AnswerSpec("tuple", "(4, -4)", names=("x", "y"), points_key="t")

#: A right answer, what a reader types, and what the box says to it.
TYPED = [
    # log2 and log10 name a base directly before a bracket, and nowhere else.
    (_number("3"), "log2(8)", "equal"),
    (_number("3"), "log2 (8)", "equal"),
    (_number("3"), "log10(1000)", "equal"),
    (_number("3"), "\\lg(1000)", "equal"),
    (_number("3"), "log2(9)", "different"),
    (_number("3"), "log2 8", "unread"),
    (_number("log(16)"), "log2(8)", "different"),
    (_number("log(30)/log(2)"), "log2(30)", "equal"),
    (_in("log(x)/log(2)", "x"), "log2(x)", "equal"),
    (_in("log(x)/log(10)", "x"), "log10(x)", "equal"),
    (_in("log(2*x)", "x"), "log2(x)", "different"),
    (_in("log(2*x)", "x"), "log2x", "equal"),
    (_in("log(2*x)", "x"), "log2 x", "equal"),
    (_in("log(10*x)", "x"), "log10 x", "equal"),
    # Another base stands after a low line.  Without it, 3 is a factor.
    (_number("2"), "log_3(9)", "equal"),
    (_number("2"), "log3(9)", "different"),
    (_number("9*log(3)"), "log3(9)", "equal"),
    (_number("9*2**log(3)"), "2^log3(9)", "equal"),
    (_number("log(5)**3"), "log\N{SUPERSCRIPT THREE}(5)", "equal"),
    (_number("log(2)*8"), "\\log2(8)", "equal"),
    # A negative number has a real power when the exponent has an odd bottom.
    (_number("-2"), "\\sqrt[3]{-8}", "equal"),
    (_number("-2"), "\\sqrt[5]{-32}", "equal"),
    (_number("-2"), "(-8)^(1/3)", "equal"),
    (_number("-2"), "(-8)^{1/3}", "equal"),
    (_number("-2"), "(-32)^0.2", "equal"),
    (_number("-2"), "root(-8, 3)", "equal"),
    (_number("-1/2"), "(-8)^(-1/3)", "equal"),
    (_number("4"), "(-8)^(2/3)", "equal"),
    (_number("4"), "(-8)^(2/6)", "different"),
    (_number("2"), "(-8)^(1/3)", "different"),
    (_number("4"), "(-16)^(1/2)", "different"),
    (_number("4"), "\\sqrt[4]{-256}", "different"),
    (_in("x**(1/3)", "x"), "x^(1/3)", "equal"),
    (_in("x**(1/3)", "x"), "\\sqrt[3]{x}", "equal"),
    (_in("x**(2/3)", "x"), "x^(2/3)", "equal"),
    (_in("x**(2/3)", "x"), "x^(1/3)", "different"),
    # A power after the name of a root belongs to the root, as it does after sin.
    (_number("2"), "root(8, 3)", "equal"),
    (_number("4"), "root(8, 3)^2", "equal"),
    (_number("4"), "root^2(8, 3)", "equal"),
    (_number("4"), "root^{2}(8, 3)", "equal"),
    (_number("4"), "root\N{SUPERSCRIPT TWO}(-8, 3)", "equal"),
    (_number("2"), "root^2(8, 3)", "different"),
    (_in("x**(2/3)", "x"), "root^2(x, 3)", "equal"),
    (_in("x**(1/3)", "x"), "root^2(x, 3)", "different"),
    (_number("1/2"), "root^-1(8, 3)", "unread"),
    # What stands beside a number in an exponent may belong to it.
    (_in("exp(2*x)", "x"), "e^2x", "equal"),
    (_in("x*exp(2)", "x"), "e^2x", "equal"),
    (_in("2*exp(2*x)", "x"), "2e^2x", "equal"),
    (_in("exp(-2*x)", "x"), "e^-2x", "equal"),
    (_in("2**(3*x)", "x"), "2^3x", "equal"),
    (_in("(x + 1)*exp(2*x)", "x"), "e^2x(x+1)", "equal"),
    (_in("exp(3*x)", "x"), "e^2x", "different"),
    (_in("exp(2*x)", "x"), "e^2 x", "different"),
    (_in("x**2*y", "x", "y"), "x^2y", "equal"),
    # The power -1 of a function has two meanings, and the checker takes neither.
    (_number("pi/4"), "\\tan^{-1}(1)", "unread"),
    (_number("pi/4"), "tan^(-1)(1)", "unread"),
    (_number("1/tan(1)"), "tan^{-1}(1)", "unread"),
    (_number("pi/4"), "arctan(1)", "equal"),
    # A number directly after another one, and a power of ten.
    (_number("1250"), "1 250", "unread"),
    (_number("1/4"), "2.5e-1", "equal"),
    (_number("25/4"), "2½2½", "equal"),
    (_number("3/5"), "1.2½", "equal"),
    (_number("7/3"), "**7/3**", "equal"),
    (_number("7/3"), "`7/3`", "equal"),
    # Values with names: in the order of the names when each is there once.
    (POINT, "x = 4, y = -4", "equal"),
    (POINT, "y = -4, x = 4", "equal"),
    (POINT, "x = -4, y = 4", "different"),
    (POINT, "x = 4, x = 5", "different"),
    (POINT, "x = 4, x = -4", "equal"),
    (POINT, "y = -4, y = -4", "different"),
    (POINT, "x=4 y=-4", "equal"),
    (POINT, "y=-4 x=4", "equal"),
    (POINT, "4, -4,", "equal"),
]


def test_the_box_reads_these_ways_of_writing_as_the_checker_does(tmp_path: Path) -> None:
    pairs = [(spec, text) for spec, text, _ in TYPED]
    assert _said(pairs, tmp_path) == [result for _, _, result in TYPED]
    assert not _differences(pairs, tmp_path)


#: The trees of every reading of each text, or null for a text that the box does not read.
_TREES = """
const { parts } = require(process.argv[1]);
const texts = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
function tree(node, log10) {
  if (node.op === "num" && node.text !== undefined) { return [node.text, node.tens]; }
  if (node.op === "num") { return node.value === Math.PI ? "pi" : node.value === Math.E ? "e" : "oo"; }
  if (node.op === "var") { return node.name; }
  const log = node.name === "log" ? (log10 ? "log10" : "ln") : node.name;
  const inner = (node.b ? [node.a, node.b] : [node.a]).map((part) => tree(part, log10));
  return { [node.op === "fn" ? log : node.op]: inner };
}
process.stdout.write(JSON.stringify(texts.map((text) => {
  try {
    const found = parts.readings(parts.normal(text), ["x", "t"], false, false);
    return found.map((one) => tree(one.node, one.log10));
  } catch (problem) {
    if (problem instanceof parts.Unread) { return null; }
    throw problem;
  }
})));
"""


def _box_tree(found: Any) -> object:
    """Return a tree of the box with its numbers as fractions."""
    if isinstance(found, list):
        return Fraction(found[0].removesuffix(".")) * Fraction(10) ** found[1]
    if isinstance(found, dict):
        [(name, parts)] = found.items()
        return name, *map(_box_tree, parts)
    return found


def _checker_tree(node: Node) -> object:
    """Return a tree of the checker in the same form."""
    match node:
        case Num():
            return node.value
        case Sym() | Const():
            return node.name
        case Inf():
            return "oo"
        case Neg():
            return "neg", _checker_tree(node.arg)
        case Fact():
            return "!", _checker_tree(node.arg)
        case Bin():
            return node.op, _checker_tree(node.left), _checker_tree(node.right)
        case Call(name="logb"):
            base, argument = map(_checker_tree, node.args)
            return "/", ("ln", argument), ("ln", base)
        case Call(name="root"):
            argument, index = map(_checker_tree, node.args)
            return "^", argument, ("/", Fraction(1), index)
        case Call():
            return node.name, *map(_checker_tree, node.args)
    raise AssertionError(node)


def _checker_trees(text: str) -> list[object] | None:
    try:
        found = parse_expression(normalize(text), variables=["x", "t"])
    except ParseError:
        return None
    return [_checker_tree(one.node) for one in found]


NUMBERS = [
    "1", "2", "3", "8", "10", "0.5", "2.5", ".2", "1/3", "2/3", "\\frac{1}{2}", "\\frac12", "1e-1",
    "2.5e-1", "3e2", "3!", "2½", "2\\frac{1}{3}",
]  # fmt: skip
FUNCTIONS = [
    "sin", "cos", "tan", "ln", "log", "sqrt", "cbrt", "exp", "arctan", "sinh", "log2", "log10",
    "log_2", "log_{10}", "log3", "log³", "\\sin", "\\ln ", "\\lg ", "\\log2", "√", "sin^2", "cos^{3}",
    "tan^-1", "sin^{-1}", "cos⁻¹",
]  # fmt: skip
#: The name of a root of two arguments, with a power and without.
ROOTS = ["root", "root", "root^2", "root^{3}", "root²", "root^-1"]
BARE = ["x", "2x", "2 x", "2", "x^2", "3x^2", "pi x", "x t", "2xt", "0.5x"]
POWERS = [
    "^2", "^3", "²", "^-1", "^(1/3)", "^(-2/3)", "^0.2", "^{2}", "^(1/2)", "^{\\frac{1}{3}}", "^2x",
    "^3x", "^-2x", "^x", "^2pi", "^2x^2", "^(2x)", "^{2x}", "^2 x", "^xt", "**2",
]  # fmt: skip
BETWEEN = ["+", "-", "*", "/", " + ", " - ", "", "", " ", "·", "\\cdot ", "−", "⁄"]


def _atom(rng: random.Random, depth: int) -> str:
    kind = rng.random()
    if kind < 0.25:
        return rng.choice(["x", "x", "t", "pi", "e", "π"])
    if kind < 0.5 or not depth:
        return rng.choice(NUMBERS)
    if kind < 0.65:
        return f"({_formula(rng, depth - 1)})"
    if kind < 0.7:
        return f"|{_formula(rng, depth - 1)}|"
    if kind < 0.92:
        name = rng.choice(FUNCTIONS)
        inner = f"({_formula(rng, depth - 1)})"
        return name + rng.choice([inner, f" {inner}", f" {rng.choice(BARE)}"])
    if kind < 0.94:
        return f"{rng.choice(ROOTS)}({_formula(rng, depth - 1)}, {rng.choice('345')})"
    if kind < 0.96:
        return f"\\sqrt[{rng.choice('345')}]{{{_formula(rng, depth - 1)}}}"
    return f"\\frac{{{_formula(rng, depth - 1)}}}{{{_formula(rng, depth - 1)}}}"


def _formula(rng: random.Random, depth: int) -> str:
    """Return a formula as a reader may type it, with every sign and bracket or without some."""
    out = ""
    for place in range(rng.choice([1, 2, 2, 3, 4])):
        out += rng.choice(BETWEEN) if place else rng.choice(["", "", "-"])
        out += _atom(rng, depth) + (rng.choice(POWERS) if rng.random() < 0.35 else "")
    return out


def test_the_box_has_the_readings_of_the_checker(tmp_path: Path) -> None:
    """Random formulas: the same trees in the same order, and none where the checker has none."""
    rng = random.Random(20261230)
    texts = list(dict.fromkeys(_formula(rng, rng.choice([0, 1, 2])) for _ in range(3000)))
    split = refused = roots = 0
    for text, found in zip(texts, _node(_TREES, texts, tmp_path), strict=True):
        right = _checker_trees(text)
        read = None if found is None else [_box_tree(one) for one in found]
        assert read == right, text
        split += right is not None and len(right) > 1
        refused += right is None
        roots += right is not None and re.search(r"root(?:\^|²)", text) is not None
    # The test is worth its name only when it sees enough of each kind.
    assert split > 500 and refused > 300 and len(texts) - refused > 1500 and roots > 20


def _spaced(number: str) -> str:
    """Return a whole number with a space before its last three figures: 1250 is 1 250."""
    return f"{number[:-3]} {number[-3:]}" if re.fullmatch(r"\d{4,6}", number) else number


def _other_ways(answer: str, found: dict[str, Any]) -> list[str]:
    """Return a right answer in the ways of writing that this file is about, and slips in them."""
    logarithm = r"log\((\w+(?:/\w+)?)\)/log\((\w+)\)"
    exponential = r"exp\((-?)(\d+)\*(\w)\)"
    texts = [
        re.sub(logarithm, r"log_\2(\1)", answer),
        re.sub(logarithm, r"log_{\2}(\1)", answer),
        re.sub(logarithm, r"log\2(\1)", answer),
        re.sub(logarithm, r"log\2 \1", answer),
        re.sub(logarithm, r"log\2(2*\1)", answer),
        re.sub(exponential, r"e^\1\2\3", answer),
        re.sub(exponential, r"e^\1\2 \3", answer),
        re.sub(exponential, r"e^(\1\2\3)", answer),
        re.sub(r"\bexp\(", "e^(", answer),
        re.sub(r"\b(\w+)\(", r"\1^{-1}(", answer, count=1),
        f"**{answer}**",
        f"`{answer}`",
        f"{answer},",
        f"({answer})^(1/1)",
        f"-((-1)^(1/3))*({answer})",
        f"((-1)^(2/3))*({answer})",
        f"log2(2)*({answer})",
        f"log10(10)*({answer})",
        f"log2(4)*({answer})",
        _spaced(answer),
    ]
    values = [str(Fraction(value).limit_denominator(1000)) for value in found["values"]]
    names = found["names"]
    if found["kind"] == "tuple" and names:
        texts += [
            " ".join(f"{name} = {value}" for name, value in zip(names, values, strict=True)),
            " ".join(f"{name}={value}" for name, value in zip(names[::-1], values, strict=True)),
            ", ".join(f"{names[0]} = {value}" for value in values),
            ", ".join(f"{names[-1]} = {value}" for value in values[::-1]),
            ", ".join(f"{names[0]} = {values[0]}" for _ in values),
            ", ".join(values) + ",",
        ]
    return list(dict.fromkeys(texts))


def test_the_box_judges_these_ways_of_writing_in_the_packaged_editions(tmp_path: Path) -> None:
    """One question of each type of the five editions, and every one with exp(kx) or two logs."""
    pairs, seen = [], set()
    exponentials = logarithms = 0
    for name in EDITIONS:
        for question in load_edition(name).questions:
            exponential = bool(re.search(r"exp\(-?\d+\*\w\)", question.answer))
            logarithm = bool(re.search(r"log\([\w/]+\)/log\(", question.answer))
            exponentials += exponential
            logarithms += logarithm
            if (name, question.template) in seen and not exponential and not logarithm:
                continue
            seen.add((name, question.template))
            spec = question.spec()
            found = browser_check(spec)
            if found is None or found["kind"] == "quantity":
                continue
            pairs += [(spec, text) for text in _other_ways(question.answer, found)]
    assert exponentials > 20 and logarithms > 60 and len(pairs) > 2000
    assert not _differences(pairs, tmp_path)


def test_the_box_takes_a_right_answer_with_e_to_the_kx(tmp_path: Path) -> None:
    """The right answer of every question with exp(kx) is right when it is typed as e^kx."""
    pairs = []
    for name in EDITIONS:
        for question in load_edition(name).questions:
            typed = re.sub(r"exp\((-?)(\d+)\*(\w)\)", r"e^\1\2\3", question.answer)
            if typed != question.answer:
                pairs.append((question.spec(), typed))
    assert len(pairs) > 20
    assert set(_said(pairs, tmp_path)) == {"equal"}


def test_no_text_makes_the_box_fail(tmp_path: Path) -> None:
    """Whatever is typed, the box has a word for it."""
    rng = random.Random(8)
    signs = [
        *"xyt0123456789+-*/^()|.,;= eE!?%$\\{}[]<>_'\"`\N{MINUS SIGN}\N{MIDDLE DOT}",
        "sin", "ln", "log", "log2(", "log3(", "sqrt", "root(", "pi", "\\frac", "\\sqrt[3]", "oo",
        "x = ", "y = ", "x = 4", "tan^{-1}", "e^2x", "\N{SQUARE ROOT}", "½", "⁻¹", " m/s", "°C",
        "e-5", "1e400", "é", "中", "\u0000", "\n", "\u229e",
    ]  # fmt: skip
    specs = [
        _number("7/3"),
        _in("exp(2*x)", "x"),
        POINT,
        AnswerSpec("set", "-2, 1/2, 5", points_key="s"),
        AnswerSpec("expression", "2*x - 4", variables=("x",), names=("y",), points_key="l"),
        AnswerSpec("antiderivative", "x**2", variables=("x",), integrand="2*x", points_key="p"),
        AnswerSpec("quantity", "12.5 m/s"),
    ]
    pairs = [
        (spec, "".join(rng.choice(signs) for _ in range(rng.randint(0, 12))))
        for spec in specs
        for _ in range(400)
    ]
    more = ["x = 4, x = 5", "y = 4 y = 4", "x = , y = ", "(" * 401, "(" * 200 + "x", "x^" * 199]
    pairs += [(spec, text) for spec in specs for text in more]
    words = {"equal", "approx", "undefined", "different", "count", "separate", "forbidden"}
    words |= {"unread", "empty", "too_few_figures", "wrong_unit", "no_unit"}
    assert set(_said(pairs, tmp_path)) <= words
