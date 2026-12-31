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
from mostlyright.answers.quantity import (
    quantity_latex,
    read_reference,
    rounded_quantity,
    shown_quantity,
    units_table,
)
from mostlyright.edition import build_edition, load_edition
from mostlyright.graphs import KINDS, graph_exercises
from mostlyright.page import CHECK_SCRIPT
from mostlyright.questions import UNITS_GENERATOR_VERSION, wrong_answers

from .quantities import (
    ACCELERATION,
    COMMA_READINGS,
    COMMAS,
    FAR,
    JUDGED,
    NAMED,
    NO_POWERS,
    NUMBERS,
    ON_A_LIMIT,
    RIGHT,
    ROUNDINGS,
    SQUARE_METRES,
    TEMPERATURES,
    TWO_READINGS,
    USUAL,
    WRITTEN,
)

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")

#: What the box may say for each outcome of the checker.
AGREES = {
    "correct": {"equal"},
    "incorrect": {"different"},
    "invalid": {"approx", "undefined", "unread", "count", "separate", "forbidden", "empty"},
    "declined": {"unread", "empty"},
}
#: What the box says of a number with a unit, for each outcome and reason of the checker.
QUANTITY_AGREES = {
    ("correct", "equal"): {"equal"},
    ("incorrect", "different"): {"different"},
    ("incorrect", "wrong_unit"): {"wrong_unit"},
    ("invalid", "no_unit"): {"no_unit"},
    ("invalid", "too_few_figures"): {"too_few_figures"},
    ("invalid", "unreadable"): {"unread"},
    ("invalid", "too_long"): {"unread"},
    ("invalid", "no_final_answer"): {"empty", "unread"},
    # The box reads a number with a unit and nothing else: words that decline to answer,
    # or that say there is no value, are words that it cannot read.
    ("declined", "declined"): {"unread"},
    ("incorrect", "claims_no_value"): {"unread"},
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
SINES = AnswerSpec("set", "sin(1), cos(1)", points_key="s")
CORNER = AnswerSpec("tuple", "(asin(1/3), 2)", points_key="t")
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
    # A list may begin with a sine: the end of that name is not the word "in".
    (SINES, "sin(1), cos(1)", "equal"),
    (SINES, "sin (1) or cos (1)", "equal"),
    (SINES, "\\sin(1), \\cos(1)", "equal"),
    (SINES, "sin(2), cos(1)", "different"),
    (CORNER, "arcsin(1/3), 2", "equal"),
    (CORNER, "x in (arcsin(1/3), 2)", "equal"),
    (CORNER, "x in(arcsin(1/3), 2)", "equal"),
    (CORNER, "x=(arcsin(1/3), 2)", "equal"),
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


def _quantity_differences(
    pairs: list[tuple[AnswerSpec, str]], folder: Path
) -> tuple[list[tuple[str, str, str, str, str]], list[str]]:
    """Return the answers on which the box and the checker differ, and all that the box said."""
    cases, expected = [], []
    for spec, text in pairs:
        found = browser_check(spec)
        assert found is not None, spec.reference
        verdict = check_answer(f"ANSWER: {text}", spec)
        cases.append((text, found))
        expected.append((spec.reference, text, verdict.outcome.value, verdict.reason))
    said = _judge(cases, folder)
    differ = [
        (reference, text, outcome, reason, result)
        for (reference, text, outcome, reason), result in zip(expected, said, strict=True)
        if result not in QUANTITY_AGREES[outcome, reason]
    ]
    return differ, said


def _as(reference: str) -> AnswerSpec:
    return AnswerSpec("quantity", reference)


def test_the_box_holds_the_table_of_units_and_the_numbers_of_the_checker(tmp_path: Path) -> None:
    script = tmp_path / "check.js"
    script.write_text(CHECK_SCRIPT, encoding="utf-8")
    done = subprocess.run(
        [
            str(NODE),
            "-e",
            "process.stdout.write(JSON.stringify(require(process.argv[1]).quantity));",
            str(script),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    # Every unit with its size, its dimension, its prefixes and its names; the prefixes;
    # the other ways of writing; the tolerance, the number of figures and 0 °C in kelvins.
    assert json.loads(done.stdout) == units_table()


def test_the_box_judges_a_number_with_a_unit_as_the_checker_does(tmp_path: Path) -> None:
    """Every answer of the tests of the reader, with the very result for its outcome and reason."""
    pairs = [(ACCELERATION, text) for text in RIGHT]
    pairs += [(spec, text) for spec, text, _, _ in JUDGED]
    pairs += [(spec, text) for spec, text, _, _ in TEMPERATURES]
    pairs += [(spec, text) for spec, text, _, _ in TWO_READINGS]
    pairs += [(spec, text) for spec, text in USUAL]
    pairs += [(_as(reference), text) for reference, text, _ in ROUNDINGS]
    pairs += [(FAR, text) for text, _ in NUMBERS]
    pairs += [(_as(reference), text) for reference, text, _, _, _ in COMMAS]
    pairs += [(_as(f"{values[-1]} m"), text) for text, values in COMMA_READINGS]
    pairs += [(_as(f"1 {same}"), f"1.00 {text}") for text, same in NAMED + WRITTEN]
    pairs += [(_as("1 m^2"), f"1.00 {text}") for text in SQUARE_METRES + NO_POWERS]
    pairs += [(FAR, text) for text in ("", "   ", "12,5 km", "1e401 m", "9" * 61 + " m")]
    pairs += [(FAR, "12500 m " + "(so) " * 100), (FAR, "1 m/" + "(" * 25 + "s" + ")" * 25)]
    differ, said = _quantity_differences(pairs, tmp_path)
    assert not differ
    assert set(said) == {
        "equal",
        "different",
        "wrong_unit",
        "no_unit",
        "too_few_figures",
        "unread",
        "empty",
    }
    assert len(pairs) > 700


def test_the_box_falls_on_the_side_of_the_checker_when_an_answer_is_exactly_on_a_limit(
    tmp_path: Path,
) -> None:
    # The checker computes in fractions, and the box in floating point: 0.202 km is not
    # exactly 202 m there.  The box takes a limit with the grain of its numbers.
    pairs = [(_as(reference), text) for reference, text, _ in ON_A_LIMIT]
    differ, said = _quantity_differences(pairs, tmp_path)
    assert not differ
    assert said == [
        "too_few_figures" if relation == "too_few_figures" else relation
        for _, _, relation in ON_A_LIMIT
    ]
    # A number beyond what floating point holds is no right answer and breaks nothing.
    huge = [(FAR, "1e400 m"), (FAR, "1e400 Gm"), (FAR, "1e-400 m"), (_as("1e300 m"), "1e400 pm")]
    differ, said = _quantity_differences(huge, tmp_path)
    assert not differ and set(said) == {"different"}


def test_the_box_judges_answers_to_questions_with_a_unit_as_the_checker_does(
    tmp_path: Path,
) -> None:
    """Two questions of each type of physics and chemistry, each with many typed answers."""
    edition = build_edition(
        "units-box", per_template=2, salt="box", generator=UNITS_GENERATOR_VERSION
    )
    assert len(edition.questions) == 40
    pairs, right = [], []
    for question in edition.questions:
        spec = question.spec()
        wanted = read_reference(question.answer)
        shown = shown_quantity(question.answer)
        number = shown.split(" ")[0]
        texts = [
            question.answer,
            shown,
            f"${quantity_latex(question.answer)}$",
            rounded_quantity(wanted.value, wanted.unit),
        ]
        right += [(spec, text) for text in texts]
        texts += wrong_answers(question)
        texts += [
            number,
            f"{number} foo",
            f"x = {shown}",
            f"{shown} (rounded)",
            f"about {shown}",
            f"{shown}, {shown}",
            rounded_quantity(wanted.value * 2, wanted.unit),
            rounded_quantity(-wanted.value, wanted.unit),
            f"{float(wanted.value):.1g} {wanted.unit}",
            f"{float(wanted.value) * 1.004:.6g} {wanted.unit}",
            f"{float(wanted.value) * 0.985:.6g} {wanted.unit}",
            "",
            "abc",
        ]
        pairs += [(spec, text) for text in dict.fromkeys(texts)]
    differ, said = _quantity_differences(pairs, tmp_path)
    assert not differ
    assert {"equal", "different", "wrong_unit", "no_unit", "too_few_figures", "unread"} <= set(said)
    # The answer as it is stored, as a page shows it and as a model may write it is right.
    differ, said = _quantity_differences(right, tmp_path)
    assert not differ and set(said) == {"equal"}


#: A page with the answer box of one question, as far as the script looks at it: what the
#: box says after each step, and how it marks what it says.  A step types a text and then
#: presses the button, or a key in the field; or it breaks a function of the browser.
_BOX = """
const [script, data, steps] = process.argv.slice(1);
function part(more) {
  return { ...more, on: {}, addEventListener(type, heard) { this.on[type] = heard; } };
}
const said = { textContent: "", className: "" };
const input = part({ value: "" });
const button = part({});
const box = {
  hidden: true,
  getAttribute: (name) => (name === "data-check" ? data : null),
  querySelector: (s) => ({ input, button, ".try-result": said })[s] || null,
};
global.document = { querySelectorAll: (s) => (s === ".try[data-check]" ? [box] : []) };
require(script);
let stopped = 0;
const seen = JSON.parse(steps).map((step) => {
  input.value = step.text;
  if (step.breaks) { String.prototype.normalize = () => { throw new TypeError("broken"); }; }
  if (step.key) {
    input.on.keydown({ ...step.key, preventDefault() { stopped += 1; } });
  } else {
    button.on.click();
  }
  return [said.textContent, said.className];
});
process.stdout.write(JSON.stringify({ hidden: box.hidden, stopped, seen }));
"""


def _box(spec: AnswerSpec, steps: list[dict[str, Any]], folder: Path) -> dict[str, Any]:
    """Return what the box of a question shows after each step."""
    script = folder / "check.js"
    script.write_text(CHECK_SCRIPT, encoding="utf-8")
    data = json.dumps(browser_check(spec))
    done = subprocess.run(
        [str(NODE), "-e", _BOX, str(script), data, json.dumps(steps)],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return dict(json.loads(done.stdout))


IS_RIGHT = ["Right.", "try-result try-right"]
NOT_RIGHT = ["Not right. Try again, or open the answers below.", "try-result try-wrong"]
NOT_READ = ["This could not be read. Write it in the form described under the box.", "try-result"]


def test_the_box_writes_its_message_anew_on_every_try(tmp_path: Path) -> None:
    point = AnswerSpec("tuple", "(4, -4)", names=("x", "y"), points_key="t")
    typed = {
        "x = 4, y = -4": IS_RIGHT,
        # A name that is there twice: no verdict of an earlier try stays.
        "x = 4, x = 5": NOT_RIGHT,
        "x = 4, x = -4": IS_RIGHT,
        "5, 5": NOT_RIGHT,
        "x=4 y=-4": IS_RIGHT,
        "x = 4": ["Give 2 values, in the order asked for.", "try-result"],
        "4, -4,": IS_RIGHT,
        "four": NOT_READ,
        "4 -4": ["Separate the values with commas.", "try-result"],
        "": ["Write your answer first.", "try-result"],
    }
    found = _box(point, [{"text": text} for text in typed], tmp_path)
    assert found["seen"] == list(typed.values())
    assert found["hidden"] is False


def test_an_error_of_the_script_leaves_no_verdict_of_an_earlier_try(tmp_path: Path) -> None:
    steps = [{"text": "7/3"}, {"text": "2", "breaks": True}]
    assert _box(SEVEN_THIRDS, steps, tmp_path)["seen"] == [IS_RIGHT, NOT_READ]


def test_the_enter_key_checks_an_answer_and_no_other_key_does(tmp_path: Path) -> None:
    enter, letter = {"key": "Enter"}, {"key": "3"}
    # While a text is put together from several keys, Enter ends that and no more.
    composed = {"key": "Enter", "isComposing": True}
    steps = [
        {"text": "7/3", "key": letter},
        {"text": "7/3", "key": composed},
        {"text": "7/3", "key": enter},
        {"text": "8/3", "key": letter},
        {"text": "8/3", "key": enter},
    ]
    found = _box(SEVEN_THIRDS, steps, tmp_path)
    assert found["seen"] == [["", ""], ["", ""], IS_RIGHT, IS_RIGHT, NOT_RIGHT]
    assert found["stopped"] == 2


def _told(base: str) -> list[str]:
    """Return what the box says of a wrong answer with a logarithm written as log3(9)."""
    [words, css] = NOT_RIGHT
    told = (
        f" Your log{base}(\N{HORIZONTAL ELLIPSIS}) was read as log({base})*(\N{HORIZONTAL ELLIPSIS})."
        f" Write log_{base}(\N{HORIZONTAL ELLIPSIS}) for a logarithm to base {base}."
    )
    return [words + told, css]


def test_the_box_says_how_it_read_log3(tmp_path: Path) -> None:
    """As the checker reads it, log3(9) is log(3) times 9: a reader who means a base is told."""
    typed = {
        "log3(45/4)": _told("3"),
        "\\log3 (45/4)": _told("3"),
        "\\log3\\left(\\frac{45}{4}\\right)": _told("3"),
        "log\N{SUBSCRIPT THREE}(45/4)": _told("3"),
        "x = log3(45/4)": _told("3"),
        "log03(45/4)": _told("3"),
        "2^log12(5)": _told("12"),
        # Only a bracket directly after the name makes log2 the logarithm to base 2.
        "\\log2(45/4)": _told("2"),
        "log_3(45/4)": IS_RIGHT,
        "log_{3}(5)": NOT_RIGHT,
        "log2(45/4)": NOT_RIGHT,
        "log10(45/4)": NOT_RIGHT,
        "log(3)": NOT_RIGHT,
        "2": NOT_RIGHT,
    }
    assert _box(LOG, [{"text": text} for text in typed], tmp_path)["seen"] == list(typed.values())


def test_the_box_says_nothing_of_a_base_that_it_did_not_leave_out(tmp_path: Path) -> None:
    """A raised 3 is a power, and what stands before the last sign = is not the answer."""
    cube, fourth = "log\N{SUPERSCRIPT THREE}", "log\N{SUPERSCRIPT FOUR}"
    typed = [
        f"{cube}(5)", f"{fourth} (5)", "log^3(5)", f"3 {cube}(5)/7",
        "x = log3(9) = 5", "log3(9) = 5", "log3(9) is 5", "log3.5(9)", "log(3)(9)",
    ]  # fmt: skip
    found = _box(LOG, [{"text": text} for text in typed], tmp_path)
    assert dict(zip(typed, found["seen"], strict=True)) == dict.fromkeys(typed, NOT_RIGHT)
    # So it is for every kind of answer: a function, a line, an antiderivative and several values.
    square = AnswerSpec("expression", "3*log(x)**2/x", variables=("x",), points_key="q")
    for spec, power, base in (
        (square, f"3 {cube}(x)/x", "3 log3(x)/x"),
        (LINE, f"y = {cube}(x)", "y - log3(x) = 2"),
        (PRIMITIVE, f"{cube}(x) + C", "log3(x) + C"),
        (POINT, f"{cube}(9), 5", "log3(9), 5"),
        (ROOTS, f"{cube}(9), 5, 7", "log3(9), 5, 7"),
        (ROOTS, f"{cube}(9), 5", "log3(9), 5"),
    ):
        seen = _box(spec, [{"text": power}, {"text": base}], tmp_path)["seen"]
        assert seen == [NOT_RIGHT, _told("3")], (spec.reference, power, base)


def test_the_box_says_in_plain_words_what_it_found_in_a_number_with_a_unit(
    tmp_path: Path,
) -> None:
    typed = {
        "12.5 m/s": ("Right.", "try-result try-right"),
        "45.0 km/h": ("Right.", "try-result try-right"),
        "12,5 m/s": ("Right.", "try-result try-right"),
        "0,0125 km/s": ("Right.", "try-result try-right"),
        "12,500 m/s": ("Right.", "try-result try-right"),
        "13,5 m/s": ("Not right. Try again, or open the answers below.", "try-result try-wrong"),
        "12,5": ("Give your number with its unit, for example 12.5 m/s.", "try-result"),
        "13.5 m/s": ("Not right. Try again, or open the answers below.", "try-result try-wrong"),
        "12.5 s": ("That unit does not fit what is asked for.", "try-result try-wrong"),
        "12.5": ("Give your number with its unit, for example 12.5 m/s.", "try-result"),
        "1e1 m/s": ("Right as far as it goes: give three significant figures.", "try-result"),
        "twelve": (
            "This could not be read. Write it in the form described under the box.",
            "try-result",
        ),
        " ": ("Write your answer first.", "try-result"),
    }
    found = _box(_as("12.5 m/s"), [{"text": text} for text in typed], tmp_path)
    assert found["hidden"] is False
    assert [tuple(pair) for pair in found["seen"]] == list(typed.values())


#: A page with a practice box of three questions, as far as the script looks at it, and what
#: happens there.  The steps: "load" = the page has loaded, "turn" = the browser has come to
#: what the script left for later, "next" = the reader asks for the next question.
_PRACTICE = """
const [script, hash, ...steps] = process.argv.slice(1);
const written = [], later = [], listening = [];
function button() { return { on: {}, addEventListener(type, heard) { this.on[type] = heard; } }; }
const items = ["q-1", "q-2", "q-3"].map((id) => {
  const head = { focused: 0, focus() { this.focused += 1; } };
  return { id, hidden: false, head, hasAttribute: () => false, querySelector: (s) => (s === "h2" ? head : null) };
});
const next = button(), back = button(), only = Object.assign(button(), { checked: false });
const parts = {
  ".practice-bar": { hidden: true },
  ".practice-position": { textContent: "" },
  ".practice-only input": only,
  ".practice-steps": { hidden: true, querySelector: (s) => (s === ".practice-next" ? next : back) },
};
const box = {
  classList: { add() {} },
  querySelectorAll: (s) => (s === ".practice-item" ? items : []),
  querySelector: (s) => parts[s] || null,
};
global.window = {
  location: { hash },
  history: { replaceState(state, title, address) { written.push(address); global.window.location.hash = address; } },
  addEventListener(type, heard) { if (type === "load") { listening.push(heard); } },
  setTimeout(task) { later.push(task); },
};
global.document = {
  readyState: "loading",
  querySelectorAll: (s) => (s === "[data-practice]" ? [box] : []),
  getElementById: (id) => items.find((item) => item.id === id) || null,
};
Math.random = () => 0.5;
require(script);
const seen = [];
function look() {
  seen.push({
    shown: items.filter((item) => !item.hidden).map((item) => item.id),
    written: written.slice(),
    focused: items.filter((item) => item.head.focused).map((item) => item.id),
    position: parts[".practice-position"].textContent,
  });
}
look();
for (const step of steps) {
  if (step === "load") { listening.splice(0).forEach((heard) => heard()); }
  if (step === "turn") { later.splice(0).forEach((task) => task()); }
  if (step === "next") { next.on.click(); }
  look();
}
process.stdout.write(JSON.stringify(seen));
"""


def _practise(folder: Path, name: str, *steps: str) -> list[dict[str, Any]]:
    """Return what a practice page shows and writes: when it is read, then after each step."""
    script = folder / "check.js"
    script.write_text(CHECK_SCRIPT, encoding="utf-8")
    done = subprocess.run(
        [str(NODE), "-e", _PRACTICE, str(script), name, *steps],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return list(json.loads(done.stdout))


def test_a_practice_page_names_its_question_in_the_address_only_once_it_has_loaded(
    tmp_path: Path,
) -> None:
    # A browser scrolls down to the question that the address names while the page loads, and
    # the title of the page is then out of sight.  So nothing is written before the page has
    # loaded, and not in the turn of the event either: a browser may look again right after it.
    read, loaded, turned, stepped = _practise(tmp_path, "", "load", "turn", "next")
    assert read["shown"] == ["q-2"]
    assert read["position"] == "Question 2 of 3"
    assert read["written"] == loaded["written"] == []
    assert turned["written"] == ["#q-2"]
    assert turned["shown"] == ["q-2"]
    assert turned["focused"] == []
    # From then on the address follows the reader at once.
    assert stepped["shown"] == ["q-3"]
    assert stepped["written"] == ["#q-2", "#q-3"]
    assert stepped["focused"] == ["q-3"]


def test_a_practice_page_opens_at_the_question_that_its_address_names(tmp_path: Path) -> None:
    # The address names the question already: nothing is written.
    read, _, turned = _practise(tmp_path, "#q-3", "load", "turn")
    assert read["shown"] == turned["shown"] == ["q-3"]
    assert read["written"] == turned["written"] == []
    # A name that belongs to no question leaves the choice to the page.
    read, _, turned = _practise(tmp_path, "#elsewhere", "load", "turn")
    assert read["shown"] == ["q-2"]
    assert turned["written"] == ["#q-2"]


def test_a_practice_page_names_at_once_the_question_that_a_reader_asks_for(
    tmp_path: Path,
) -> None:
    # Also while the page still loads: the reader has asked for that question, and when the
    # page has loaded there is nothing left to write.
    read, stepped, loaded, turned = _practise(tmp_path, "", "next", "load", "turn")
    assert read["shown"] == ["q-2"]
    assert read["written"] == []
    assert stepped["shown"] == ["q-3"]
    assert stepped["focused"] == ["q-3"]
    assert stepped["written"] == loaded["written"] == turned["written"] == ["#q-3"]
