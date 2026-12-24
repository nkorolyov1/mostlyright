"""The answer box of the pages judges a typed answer as the checker of the guide does.

The box runs in the browser, in JavaScript (check.js).  These tests run it with
Node.js, when it is installed, on answers that the checker also judges.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from mostlyright.answers.check import AnswerSpec, browser_check, check_answer
from mostlyright.edition import load_edition
from mostlyright.graphs import KINDS, graph_exercises
from mostlyright.page import CHECK_SCRIPT

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")

#: What the box may say for each outcome of the checker.
AGREES = {
    "correct": {"equal"},
    "incorrect": {"different"},
    "invalid": {"approx", "undefined", "unread", "count", "separate", "forbidden", "empty"},
    "declined": {"unread", "empty"},
}

_RUN = """
const { check } = require(process.argv[1]);
const cases = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
process.stdout.write(JSON.stringify(cases.map((c) => check(c.text, c.data).result)));
"""


def _judge(cases: list[tuple[str, dict[str, Any]]], folder: Path) -> list[str]:
    """Return what the box says to each typed answer."""
    script = folder / "check.js"
    script.write_text(CHECK_SCRIPT, encoding="utf-8")
    data = folder / "cases.json"
    data.write_text(
        json.dumps([{"text": text, "data": found} for text, found in cases]), encoding="utf-8"
    )
    done = subprocess.run(
        [str(NODE), "-e", _RUN, str(script), str(data)],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return list(json.loads(done.stdout))


def _typed(answer: str, latex: str, found: dict[str, Any], forbid: bool) -> list[str]:
    """Return answers that a reader may type to a question: right, wrong and in other forms."""
    texts = [answer, latex, f"${latex}$", "", "abc", f"({answer}) + 1", f"2*({answer})"]
    if found["kind"] == "number":
        value, exact = found["values"][0], found["exact"][0]
        texts += [f"{value:.3f}", f"{value:.1f}", repr(value), f"{value + 1:.3f}"]
        texts += [f"x = {answer}", f"{answer} = {value:.4f}", f"{answer}, {answer}"]
        if exact is not None:
            texts += [exact, f"{exact}000" if "." in exact else f"{exact}.0"]
        if forbid:
            texts += ["sin(pi/2)", "cos(0)", "asin(1)"]
    elif found["kind"] in ("tuple", "set"):
        values = [str(Fraction(value).limit_denominator(1000)) for value in found["values"]]
        texts += [
            ", ".join(values),
            "(" + ", ".join(values) + ")",
            ", ".join(reversed(values)),
            " ".join(values),
            values[0],
            ", ".join([*values, values[0]]),
            " and ".join(values),
            ", ".join(f"{value:.3f}" for value in found["values"]),
        ]
        if found["names"]:
            pairs = list(zip(found["names"], values, strict=True))
            texts += [
                ", ".join(f"{name} = {value}" for name, value in pairs),
                ", ".join(f"{name} = {value}" for name, value in reversed(pairs)),
            ]
    else:
        variable = found["variables"][0]
        texts += [f"{answer} + {variable}", f"({answer})*1.001", f"y = {answer}", f"{answer} + 7"]
        if found["kind"] == "antiderivative":
            texts.append(f"{answer} + C")
        if found["names"]:
            texts += [f"y - ({answer}) = 0", f"2*y = 2*({answer})"]
    return list(dict.fromkeys(texts))


def test_the_box_judges_typed_answers_as_the_checker_does(tmp_path: Path) -> None:
    """Two questions of each topic of the pilot edition, each with many typed answers."""
    seen: dict[str, int] = {}
    cases, expected = [], []
    for question in load_edition("pilot").questions:
        seen[question.template] = seen.get(question.template, 0) + 1
        if seen[question.template] > 2:
            continue
        spec = question.spec()
        found = browser_check(spec)
        assert found is not None, question.id
        for text in _typed(question.answer, question.answer_latex, found, bool(question.forbid)):
            cases.append((text, found))
            expected.append((question.id, text, check_answer(f"ANSWER: {text}", spec).outcome))
    said = _judge(cases, tmp_path)
    differ = [
        (key, text, outcome.value, result)
        for (key, text, outcome), result in zip(expected, said, strict=True)
        if result not in AGREES[outcome.value]
    ]
    assert not differ
    assert {"equal", "different", "approx", "count", "forbidden"} <= set(said)


def test_the_box_judges_answers_about_a_graph_as_the_checker_does(tmp_path: Path) -> None:
    """Eight questions of each kind of the graph test, each with many typed answers."""
    exercises = graph_exercises(load_edition("pilot"))
    cases, expected = [], []
    for x in (x for kind in KINDS for x in [x for x in exercises if x.kind == kind][:8]):
        found = browser_check(x.spec)
        assert found is not None, x.id
        right = Fraction(x.answer)
        texts = _typed(x.answer, x.answer, found, False)
        texts += [f"{x.answer} solutions", f"f = {x.answer}", str(right + 1), str(-right - 1)]
        if right.denominator > 1:
            whole, rest = divmod(abs(right), 1)
            texts.append(f"{'-' if right < 0 else ''}{whole} {rest}")
        for text in dict.fromkeys(texts):
            cases.append((text, found))
            expected.append((x.id, text, check_answer(f"ANSWER: {text}", x.spec).outcome))
    said = _judge(cases, tmp_path)
    differ = [
        (key, text, outcome.value, result)
        for (key, text, outcome), result in zip(expected, said, strict=True)
        if result not in AGREES[outcome.value]
    ]
    assert not differ
    assert {"equal", "different", "approx"} <= set(said)
    # A fraction is right as a mixed number and in its exact decimal form, in the box too.
    outcomes = {(key, text): outcome.value for key, text, outcome in expected}
    key = "pilot/graph_value/000"
    for text in ("-3/2", "-1.5", "-1 1/2"):
        assert outcomes[key, text] == "correct", text
    assert outcomes[key, "-1/2"] == "incorrect"


SEVEN_THIRDS = AnswerSpec("number", "7/3", points_key="n")
HALF = AnswerSpec("number", "1/2", points_key="n")
ROOT_THREE = AnswerSpec("number", "sqrt(3)/2", forbid=("sin", "cos", "tan"), points_key="n")
LOG = AnswerSpec("number", "log(45/4)/log(3)", points_key="n")
POINT = AnswerSpec("tuple", "(2, -1/3)", names=("x", "y"), points_key="t")
ROOTS = AnswerSpec("set", "-2, 1/2, 5", points_key="s")
LINE = AnswerSpec("expression", "2*x - 4", variables=("x",), names=("y",), points_key="l")
DERIVATIVE = AnswerSpec(
    "expression", "3*x**2*exp(3*x) + 2*x*exp(3*x)", variables=("x",), points_key="d"
)
PRIMITIVE = AnswerSpec(
    "antiderivative",
    "x**3/3 - 6*x - 6*log(x)",
    variables=("x",),
    integrand="x**2 - 6 - 6/x",
    points_key="p",
)

COMMON = [
    (SEVEN_THIRDS, "7/3", "equal"),
    (SEVEN_THIRDS, "14/6", "equal"),
    (SEVEN_THIRDS, "\\frac{7}{3}", "equal"),
    (SEVEN_THIRDS, "2 1/3", "equal"),
    (SEVEN_THIRDS, "7/3 = 2.333", "equal"),
    (SEVEN_THIRDS, "The answer is 7/3.", "equal"),
    (SEVEN_THIRDS, "2.333", "approx"),
    (SEVEN_THIRDS, "2.5", "different"),
    (SEVEN_THIRDS, "7/3, 8/3", "count"),
    (SEVEN_THIRDS, "", "empty"),
    (SEVEN_THIRDS, "seven thirds", "unread"),
    (HALF, "0.5", "equal"),
    (HALF, "0,5", "equal"),
    (HALF, "5e-1", "equal"),
    (HALF, "\u00bd", "equal"),
    (SEVEN_THIRDS, "2\u2153", "equal"),
    (ROOT_THREE, "sqrt(3)/2", "equal"),
    (ROOT_THREE, "\u221a3/2", "equal"),
    (ROOT_THREE, "sin(pi/3)", "forbidden"),
    (ROOT_THREE, "0.866", "approx"),
    (LOG, "ln(45/4)/ln(3)", "equal"),
    (LOG, "log_3(45/4)", "equal"),
    (LOG, "log(45/4)/log(3)", "equal"),
    (LOG, "2 + log_3(5/4)", "equal"),
    (POINT, "(2, -1/3)", "equal"),
    (POINT, "x = 2, y = -1/3", "equal"),
    (POINT, "y = -1/3, x = 2", "equal"),
    (POINT, "(-1/3, 2)", "different"),
    (POINT, "2 -1/3", "separate"),
    (POINT, "2", "count"),
    (ROOTS, "5, -2, 1/2", "equal"),
    (ROOTS, "x = -2 or x = 1/2 or x = 5", "equal"),
    (ROOTS, "{-2, 1/2, 5}", "equal"),
    (ROOTS, "-2, 1/2", "different"),
    (LINE, "y = 2x - 4", "equal"),
    (LINE, "2x - y = 4", "equal"),
    (LINE, "2x - 4", "equal"),
    (LINE, "y = 2x + 4", "different"),
    (DERIVATIVE, "3x^2e^(3x) + 2xe^(3x)", "equal"),
    (DERIVATIVE, "(3x^2 + 2x) e^(3x)", "equal"),
    (DERIVATIVE, "0.5*(6x^2 + 4x)*e^(3x)", "equal"),
    (DERIVATIVE, "x^2 e^(3x)", "different"),
    (PRIMITIVE, "x^3/3 - 6x - 6ln(x)", "equal"),
    (PRIMITIVE, "x^3/3 - 6x - 6 ln|x| + C", "equal"),
    (PRIMITIVE, "x^3/3 - 6x - 6ln(x) + 5", "equal"),
    (PRIMITIVE, "x^3/3 - 6x", "different"),
]


def test_the_box_reads_the_common_ways_of_writing(tmp_path: Path) -> None:
    cases = []
    for spec, text, _ in COMMON:
        found = browser_check(spec)
        assert found is not None, spec
        cases.append((text, found))
    said = _judge(cases, tmp_path)
    assert said == [result for _, _, result in COMMON]
    # The checker of the guide comes to the same verdict on each of them, but for one: a
    # reader may write a decimal comma, which a model is not given to use.
    for spec, text, result in COMMON:
        outcome = check_answer(f"ANSWER: {text}", spec).outcome.value
        if text == "0,5":
            assert (outcome, result) == ("invalid", "equal")
        else:
            assert result in AGREES[outcome], (text, outcome, result)
