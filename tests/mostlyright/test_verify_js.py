"""The page "Check an answer" says only what is true of the two things that it compares.

Its script (verify.js) runs in the browser.  These tests run it with Node.js, when it
is installed, and hold what it finds against computation done here: mpmath at 60 and
at 110 digits on formulas written as trees, and the rules of differentiation written
out a second time (formula_trees).  Nothing of the script decides what is true.
"""

from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
from collections.abc import Callable
from itertools import permutations
from pathlib import Path
from typing import Any

import mpmath as mp
import pytest

from mostlyright.page import CHECK_SCRIPT, VERIFY_SCRIPT

from . import formula_trees as trees
from .verify_known import KNOWN, SAID, SAME_IN_BOTH, SEVERAL_VALUES, TWO_READINGS, _solved

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")

#: Run requests through the script: a check, a formula at a point, or the figures of the check.
_RUN = """
const fs = require("fs");
const folder = process.argv[1];
const api = require(folder + "/verify.js")(require(folder + "/check.js").parts);
const requests = JSON.parse(fs.readFileSync(folder + "/requests.json", "utf8"));
const plain = (key, value) =>
  (typeof value === "number" && !isFinite(value) ? String(value) : value);
const out = requests.map((request) => {
  if (request.probe) { return api.probe(...request.probe); }
  if (request.facts) { return api.facts; }
  if (request.narrow) {
    const parts = require(folder + "/check.js").parts;
    try { return parts.readings(parts.normal(request.narrow), ["x"], false).length; }
    catch (problem) { return problem instanceof parts.Unread ? "unread" : String(problem); }
  }
  const found = api.verify(...request.verify);
  return { found, said: api.say(found) };
});
process.stdout.write(JSON.stringify(out, plain));
"""
RESULTS = {"none", "differs", "cannot", "unread", "empty"}
TONES = {"right", "wrong", "unsure", "plain"}


def _ask(requests: list[dict[str, Any]], folder: Path) -> list[Any]:
    """Return what the script answers to each request.  A request that throws fails the test."""
    assert NODE is not None
    (folder / "check.js").write_text(CHECK_SCRIPT, encoding="utf-8")
    (folder / "verify.js").write_text(VERIFY_SCRIPT, encoding="utf-8")
    (folder / "requests.json").write_text(json.dumps(requests), encoding="utf-8")
    done = subprocess.run(
        [NODE, "-e", _RUN, str(folder)], capture_output=True, text=True, check=False, timeout=600
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


def _shown(text: str) -> tuple[Any, int]:
    """Return a number as the page shows it, such as "about 1.66" or a power of ten, and its figures."""
    plain = text.replace("about ", "").replace("\N{MINUS SIGN}", "-")
    found = re.fullmatch(r"(-?[0-9.]+)(?: \N{MULTIPLICATION SIGN} 10\^(-?[0-9]+))?", plain)
    assert found is not None, text
    figures = len(found.group(1).replace("-", "").replace(".", "").lstrip("0")) or 1
    return mp.mpf(found.group(1)) * mp.mpf(10) ** int(found.group(2) or 0), figures


def test_exercises_with_a_known_result(tmp_path: Path) -> None:
    answers = _ask([{"verify": [kind, boxes]} for kind, boxes, _ in KNOWN], tmp_path)
    wrong = [
        (kind, boxes, wanted, answer["found"]["result"], answer["said"]["head"])
        for (kind, boxes, wanted), answer in zip(KNOWN, answers, strict=True)
        if answer["found"]["result"] != wanted
    ]
    assert not wrong
    for answer in answers:
        said = answer["said"]
        assert said["tone"] in TONES
        assert said["head"].strip()
        assert all(isinstance(line, str) and line.strip() for line in said["lines"])


def test_every_result_has_its_tone_and_its_reading(tmp_path: Path) -> None:
    tones = {"none": "right", "differs": "wrong", "cannot": "unsure"}
    answers = _ask([{"verify": [kind, boxes]} for kind, boxes, _ in KNOWN], tmp_path)
    split = 0
    for (kind, _, wanted), answer in zip(KNOWN, answers, strict=True):
        said = answer["said"]
        if answer["found"].get("other"):
            # Two readings with different results: the page gives no verdict.
            split += 1
            assert said["tone"] == "unsure"
            assert said["head"] == "This depends on how it is read."
            assert any("can be read in more than one way" in line for line in said["lines"])
            assert said["read"]
            continue
        assert said["tone"] == tones.get(wanted, "plain")
        # What was read is shown for every formula that was compared.
        if wanted in tones and kind != "number":
            assert said["read"], (kind, said)
        if wanted == "none":
            assert said["head"] in {
                "No difference found.",
                "The value fits the equation.",
                "Both values fit the equation.",
            }
    assert split >= 3


def test_a_text_with_two_readings_gets_no_verdict(tmp_path: Path) -> None:
    """The result depends on how e^2x, tan^(-1) or log3(x) is read, and the page says so."""
    answers = _ask([{"verify": [kind, boxes]} for kind, boxes, _ in TWO_READINGS], tmp_path)
    for (kind, boxes, told), answer in zip(TWO_READINGS, answers, strict=True):
        said = answer["said"]
        assert said["head"] == "This depends on how it is read.", (kind, boxes, said)
        assert said["tone"] == "unsure" and said["read"], (kind, boxes)
        [line] = [line for line in said["lines"] if "in more than one way" in line]
        if told:
            start = f"What you typed can be read in more than one way: {told} This is what the page"
            assert line.startswith(start), (kind, boxes, line)
            assert "the other one gives a different result. Write " in line, (kind, boxes, line)
        else:
            assert "another reading gives a different result. Write brackets" in line, (kind, boxes)


def test_two_readings_with_one_result_get_that_result(tmp_path: Path) -> None:
    answers = _ask([{"verify": [kind, boxes]} for kind, boxes, _ in SAME_IN_BOTH], tmp_path)
    for (kind, boxes, wanted), answer in zip(SAME_IN_BOTH, answers, strict=True):
        assert answer["found"]["result"] == wanted, (kind, boxes, answer)
        assert answer["found"]["other"] is False, (kind, boxes, answer)
        assert answer["said"]["head"] != "This depends on how it is read.", (kind, boxes)


def test_several_values_are_judged_in_the_one_reading_that_the_page_shows(tmp_path: Path) -> None:
    """Whatever the order of the values, and with a verdict on none: another reading differs."""
    asked = [
        ({**boxes, "answer": ", ".join(value for value, _ in order)}, read, order)
        for boxes, read, results in SEVERAL_VALUES
        for order in permutations(zip(boxes["answer"].split(", "), results, strict=True))
    ]
    answers = _ask([{"verify": ["equation", boxes]} for boxes, _, _ in asked], tmp_path)
    for (boxes, read, order), answer in zip(asked, answers, strict=True):
        found, said = answer["found"], answer["said"]
        assert found["read"] == [["equation", read]], (boxes, found)
        assert [one["result"] for one in found["each"]] == [result for _, result in order], boxes
        assert said["head"] == "This depends on how it is read.", (boxes, said)
        assert said["tone"] == "unsure" and said["read"] == [["The equation", read]], boxes


#: Equations of which most can be read in several ways, and values to put into them.
_EQUATIONS = [
    "log5(x) + log5(x-4) = 1", "e^2x - 3e^x = -2", "e^2x = 5", "log(x) = 2", "1/2x = 3",
    "x^2x = 16", "tan^-1(x) = 1", "sin 2x cos x = 0", "2^3x = 8", "log3(x) = 1/2x", "x+2e-1 = 1",
    "x^2 - 5x + 6 = 0",
]  # fmt: skip
_VALUES = [
    "5", "-1", "0", "ln(2)", "ln(5)/2", "5/e^2", "100", "e^2", "1/6", "6", "2", "tan(1)", "1/2e",
    "log(100)", "log3(9)", "2e-1", "pi/2", "1", "3 1/2",
]  # fmt: skip


def test_the_line_about_each_value_agrees_with_the_equation_that_is_shown(tmp_path: Path) -> None:
    """Each value alone, put into the equation as the page shows it, gets the same line."""
    rng = random.Random(20261231)
    lists = [
        _solved(equation, ", ".join(rng.sample(_VALUES, rng.choice([2, 2, 3, 6]))))
        for equation in _EQUATIONS
        for _ in range(40)
    ]
    answers = _ask([{"verify": ["equation", boxes]} for boxes in lists], tmp_path)
    asked = [
        {"verify": ["equation", _solved(answer["found"]["read"][0][1], one["value"])]}
        for answer in answers
        for one in answer["found"]["each"]
    ]
    again = iter(_ask(asked, tmp_path))
    fits = several = 0
    for boxes, answer in zip(lists, answers, strict=True):
        for one, line in zip(answer["found"]["each"], answer["said"]["lines"], strict=False):
            found, said = (alone := next(again))["found"], alone["said"]
            [same] = found["each"]
            told = (one["value"], one["result"], one.get("values"))
            assert (same["value"], same["result"], same.get("values")) == told, (boxes, answer)
            assert said["lines"][0] == line and not found["other"], (boxes, answer)
            fits += one["result"] == "none"
        results = {one["result"] for one in answer["found"]["each"]}
        several += len(results) > 1 and answer["found"]["other"]
    assert next(again, None) is None
    # The test is worth its name only when it sees enough of each kind.
    assert fits > 100 and several > 60, (fits, several)


def test_the_page_says_why_a_text_has_no_one_meaning(tmp_path: Path) -> None:
    answers = _ask([{"verify": [kind, boxes]} for kind, boxes, _ in SAID], tmp_path)
    for (kind, boxes, line), answer in zip(SAID, answers, strict=True):
        assert line in answer["said"]["lines"], (kind, boxes, answer["said"])
        assert answer["said"]["head"].startswith("This c"), (kind, boxes)
        # A sentence has no empty place.
        assert not any("  " in text or " ." in text for text in answer["said"]["lines"])


def _functions(seed: int, count: int, size: int = 120) -> list[tuple[trees.Tree, bool]]:
    rng = random.Random(seed)
    made: list[tuple[trees.Tree, bool]] = []
    while len(made) < count:
        two = rng.random() < 0.25
        made_tree = trees.tree(rng, rng.choice([1, 2, 2, 3, 3]), two)
        if trees.has(made_tree, "x") and len(trees.text(made_tree)) <= size:
            made.append((made_tree, two))
    return made


POINTS = [
    "2", "3", "0.5", "-1", "-2", "5", "0.25", "1.5", "0", "1", "0.37", "-0.64", "7.29",
    "-3.18", "0.9", "41.6", "0.6180339", "-2.7182818", "100", "0.01",
]  # fmt: skip
PARAMETERS = ["3", "0.5", "2.5", "-1.7", "4.2"]


def test_the_bound_of_every_value_holds(tmp_path: Path) -> None:
    """The value and the derivative that the page computes lie within their bounds.

    Random formulas at round and other points: the true value, from mpmath, is never
    further from the value of the page than the bound that the page gives it; and
    the page finds no value exactly where there is none.
    """
    rng = random.Random(20261229)
    cases = []
    for made, two in _functions(71, 300, size=280):
        for _ in range(4):
            px, pa = rng.choice(POINTS), rng.choice(PARAMETERS)
            cases.append((made, ["x", "a"] if two else ["x"], [px, pa] if two else [px]))
    requests = [
        {"probe": [trees.text(made), letters, [float(v) for v in values], False]}
        for made, letters, values in cases
    ]
    checked = 0
    for (made, letters, values), answer in zip(cases, _ask(requests, tmp_path), strict=True):
        assert len(answer) == 1, trees.text(made)
        env = dict(zip(letters, values, strict=True)) | ({} if len(letters) > 1 else {"a": "1"})
        here = trees.at(made, env)
        for which, true in (("x", here), ("d", trees.slope(made, env))):
            got = answer[0][which]
            if got == "vague":
                continue
            if got == "none":
                assert which == "d" or true is None, (trees.text(made), values, true)
                continue
            value, bound = got
            if true is None:
                assert which == "d", (trees.text(made), values, value)
                continue
            error = abs(true - mp.mpf(value))
            if which == "d":
                # mpmath differentiates numerically: allow for its own error.
                error -= mp.mpf("1e-40") * max(1, abs(true), abs(here) if here is not None else 0)
            assert error <= bound, (which, trees.text(made), values, value, bound, mp.nstr(error))
            checked += 1
    assert checked > 1500


def _verdicts(seed: int, count: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return checks of random functions and what is true of each.

    For every function: its derivative by the rules, as an answer and as a function
    to integrate; answers with the usual slips; and the function beside itself and
    beside its slips.
    """
    rng = random.Random(seed)
    requests: list[dict[str, Any]] = []
    notes: list[dict[str, Any]] = []

    def ask(kind: str, boxes: dict[str, str], left: trees.Tree, right: trees.Tree) -> None:
        requests.append({"verify": [kind, boxes]})
        notes.append({"left": left, "right": right, "truth": trees.compared(left, right)})

    for made, two in _functions(seed, count):
        slope = trees.derived(made)
        if len(trees.text(slope)) > 290:
            continue
        letters = {"variable": "x", "letters": "a" if two else ""}
        both = {"letters": "x a" if two else "x"}
        f, d = trees.text(made), trees.text(slope)
        ask("derivative", {"function": f, "answer": d, **letters}, slope, slope)
        ask("antiderivative", {"function": d, "answer": f, **letters}, slope, slope)
        ask("equal", {"first": f, "second": f, **both}, made, made)
        for wrong in trees.slips(rng, slope):
            if len(trees.text(wrong)) <= 295:
                boxes = {"function": f, "answer": trees.text(wrong), **letters}
                ask("derivative", boxes, slope, wrong)
        for wrong in trees.slips(rng, made)[:4]:
            if len(trees.text(wrong)) <= 295:
                boxes = {"function": d, "answer": trees.text(wrong), **letters}
                ask("antiderivative", boxes, trees.derived(wrong), slope)
                ask("equal", {"first": f, "second": trees.text(wrong), **both}, made, wrong)
    return requests, notes


def test_no_verdict_is_false(tmp_path: Path) -> None:
    """A difference is shown at a point where the two really differ, by the values shown.

    And no difference is found only where there is none to find: an answer that is
    clearly another function is never left without a difference.
    """
    requests, notes = _verdicts(20261229, 160)
    seen: dict[tuple[str, str], int] = {}
    for request, note, answer in zip(requests, notes, _ask(requests, tmp_path), strict=True):
        found = answer["found"]
        assert found["result"] in {"none", "differs", "cannot"}, (request, found)
        seen[note["truth"], found["result"]] = seen.get((note["truth"], found["result"]), 0) + 1
        assert not (note["truth"] == "differ" and found["result"] == "none"), request
        assert not (note["truth"] == "same" and found["result"] == "differs"), request
        if found["result"] != "differs":
            continue
        env = {"x": "0", "a": "0"}
        for piece in found["at"].split(", "):
            name, shown = piece.split(" = ")
            env[name] = str(_shown(shown)[0])
        left, right = trees.at(note["left"], env), trees.at(note["right"], env)
        assert left is not None and right is not None, (request, found["at"])
        assert trees.apart(left, right) > 0, (request, found["at"], found["values"])
        for shown, true in zip(found["values"], (left, right), strict=True):
            value, figures = _shown(shown)
            off = abs(true) * mp.mpf(10) ** (1 - figures) + mp.mpf("1e-300")
            assert abs(value - true) <= off, (request, found["at"], shown, mp.nstr(true, 20))
    # The test is worth its name only when it sees enough of each kind.
    assert seen.get(("differ", "differs"), 0) > 1000
    assert seen.get(("same", "none"), 0) > 400


def test_what_the_page_shows_as_read_has_one_reading(tmp_path: Path) -> None:
    """The line says which reading was taken: typed again, it is read as itself and no other."""
    rng = random.Random(20261231)
    bits = [
        "x", "2x", "1/2x", "e^2x", "x^2x", "log(x)", "log3(x)", "tan^-1(x)", "sin 2x cos x", "2^3x",
        "x^2y", "2e-1", "2e-7", "-3.5e-8", "6.02e23", "1.50", "3 1/2", "2½", "|x|", "root(x, 3)",
        "ln x^2", "e^x^2", "-x^2", "x^-2", "pi",
    ]  # fmt: skip
    texts = list(bits)
    while len(texts) < 400:
        chosen = [rng.choice(bits) for _ in range(rng.choice([2, 2, 3]))]
        texts.append(rng.choice([" + ", " - ", "*", "/", "^"]).join(chosen))
    pairs = [{"first": text, "second": text, "letters": "x, y"} for text in texts]
    first = _ask([{"verify": ["equal", pair]} for pair in pairs], tmp_path)
    shown = [answer["found"]["read"][0][1] for answer in first if "read" in answer["found"]]
    assert len(shown) > 300
    pairs = [{"first": text, "second": text, "letters": "x, y"} for text in shown]
    for text, answer in zip(
        shown, _ask([{"verify": ["equal", p]} for p in pairs], tmp_path), strict=True
    ):
        assert [read for _, read in answer["found"]["read"]] == [text, text], text
        assert not answer["found"]["other"], text
    # A very small or large number is no text that could mean 2 times e minus 7.
    by_text = dict(zip(texts, first, strict=True))
    for typed, read in (
        ("2e-7", "2·10^(-7)"), ("-3.5e-8", "-(3.5·10^(-8))"), ("6.02e23", "6.02·10^23"),
        ("2e-1", "0.2"),
    ):  # fmt: skip
        assert by_text[typed]["found"]["read"][0][1] == read, typed


#: Functions u with their inverse as text and as a function: u = p has the solution given.
_INVERSES: list[tuple[str, str, Callable[[Any], Any]]] = [
    ("e^x", "ln({})", mp.log),
    ("3^x", "ln({})/ln(3)", lambda p: mp.log(p) / mp.log(3)),
    ("ln(x)", "e^{}", mp.exp),
    ("sqrt(x)", "{}^2", lambda p: p**2),
    ("x^2", "sqrt({})", mp.sqrt),
    ("arctan(x)", "tan({}/10)", lambda p: mp.tan(p / 10)),
    ("1/x", "1/{}", lambda p: 1 / p),
]


def test_a_value_fits_only_when_it_is_right_to_about_twelve_figures(tmp_path: Path) -> None:
    """Equations in which the terms cancel, with their solutions exact, rounded and shifted.

    Each is k(u - p)(u - q) = 0 written out, where u is a function of x, so the solutions
    are known.  An exact one is never said not to fit, one that is off by more than one part
    in 10^10 is never said to fit, and nearly always the page can tell.
    """
    rng = random.Random(20261231)
    requests, off = [], []
    with mp.workdps(60):
        for _ in range(700):
            u, inverse, solve = rng.choice(_INVERSES)
            p, q = rng.sample([2, 3, 5, 6, 7, 10, 11], 2)
            k = rng.choice([1, 2, 7, 100, 1000, 12345])
            scale = 10 if u == "arctan(x)" else 1
            squared = f"{k * scale**2}*({u})^2 - {k * scale * (p + q)}*{u} + {k * p * q}"
            exact = solve(mp.mpf(p))
            typed = [inverse.format(p), mp.nstr(exact, rng.randint(4, 15), min_fixed=-99)]
            typed.append(f"{inverse.format(p)}*(1 + 1/10^{rng.randint(2, 15)})")
            for equation in (f"{squared} = 0", f"0 = {squared}"):
                requests.append({"verify": ["equation", _solved(equation, ", ".join(typed))]})
                shift = mp.mpf(10) ** -int(typed[2].split("^")[-1].rstrip(")"))
                off.append([mp.mpf(0), abs(mp.mpf(typed[1]) / exact - 1), shift])
    seen: dict[tuple[str, str], int] = {}
    for request, errors, answer in zip(requests, off, _ask(requests, tmp_path), strict=True):
        assert not answer["found"]["other"], request
        for error, one in zip(errors, answer["found"]["each"], strict=True):
            kind = "exact" if error == 0 else "off" if error > mp.mpf("1e-10") else "near"
            seen[kind, one["result"]] = seen.get((kind, one["result"]), 0) + 1
            assert (kind, one["result"]) not in {("exact", "differs"), ("off", "none")}, request
            if one["result"] == "none":
                assert error < mp.mpf("5e-12"), (request, one, mp.nstr(error))
    assert seen["exact", "none"] > 1300 and seen["off", "differs"] > 1300, seen
    assert seen.get(("exact", "cannot"), 0) < 30 and seen.get(("off", "cannot"), 0) < 10, seen


def test_what_was_read_reads_back_as_the_same_formula(tmp_path: Path) -> None:
    """The reading that the page shows is a formula with the same values."""
    made = [tree for tree, two in _functions(5, 120) if not two]
    first = _ask(
        [
            {"verify": ["equal", {"first": trees.text(t), "second": trees.text(t), "letters": "x"}]}
            for t in made
        ],
        tmp_path,
    )
    shown = [answer["found"]["read"][0][1] for answer in first]
    points = [0.37, 2.0, -1.62]
    requests = [
        {"probe": [text, ["x"], [point], False]}
        for t, read in zip(made, shown, strict=True)
        for text in (trees.text(t), read)
        for point in points
    ]
    answers = _ask(requests, tmp_path)
    for k in range(0, len(answers), 2 * len(points)):
        for typed, read in zip(
            answers[k : k + len(points)],
            answers[k + len(points) : k + 2 * len(points)],
            strict=True,
        ):
            was, now = typed[0]["x"], read[0]["x"]
            where = (requests[k], requests[k + len(points)])
            if isinstance(was, str) or isinstance(now, str):
                assert was == now, where
            else:
                # The same formula with other brackets rounds in another order.
                assert abs(was[0] - now[0]) <= was[1] + now[1], where


def test_any_text_gets_an_answer(tmp_path: Path) -> None:
    """Whatever is typed, the page answers with one of its results and never fails."""
    rng = random.Random(7)
    signs = [
        *"xyabt0123456789+-*/^()|.,= eE!?%$\\{}[]<>_'\"\N{MINUS SIGN}\N{MIDDLE DOT}",
        "sin", "ln", "log", "sqrt", "pi", "\\frac", "\\sqrt", "arcsin", "oo", "infinity",
        "\N{GREEK SMALL LETTER PI}", "\N{SQUARE ROOT}", " m/s", " kg", "°C", "e-5", "1e400",
        "é", "中", "\u0000", "\n", "\t",
    ]  # fmt: skip
    kinds = ["derivative", "antiderivative", "equation", "equal", "number", "other"]
    requests = []
    for _ in range(900):
        boxes = {
            name: "".join(rng.choice(signs) for _ in range(rng.randint(0, 14)))
            for name in ("function", "answer", "equation", "first", "second")
        }
        boxes["variable"] = rng.choice(["x", "t", "", "xy", "e", "1", "+"])
        boxes["letters"] = rng.choice(["", "a", "a, b", "x", "a b c d e f g", "é", "12"])
        requests.append({"verify": [rng.choice(kinds), boxes]})
    # What a form never sends, but a script could: no boxes at all, and a box that is no text.
    requests.append({"verify": ["derivative", {}]})
    requests.append({"verify": ["number", {"first": 5, "second": None}]})
    for answer in _ask(requests, tmp_path):
        assert answer["found"]["result"] in RESULTS
        assert answer["said"]["tone"] in TONES
        assert answer["said"]["head"].strip()


def test_long_and_deep_texts_are_refused_not_computed(tmp_path: Path) -> None:
    deep = "(" * 140 + "x" + ")" * 140
    tower = "^".join(["x"] * 60)
    long_sum = " + ".join(["x"] * 160)
    answers = _ask(
        [
            {"verify": ["equal", {"first": deep, "second": "x", "letters": "x"}]},
            {"verify": ["equal", {"first": tower, "second": "x", "letters": "x"}]},
            {"verify": ["equal", {"first": long_sum, "second": "160 x", "letters": "x"}]},
            {"verify": ["equal", {"first": "x" * 301, "second": "x", "letters": "x"}]},
            {"verify": ["number", {"first": "9" * 301, "second": "1"}]},
        ],
        tmp_path,
    )
    assert answers[0]["found"]["result"] == "none"
    assert answers[1]["found"]["result"] in {"cannot", "differs"}
    assert answers[2]["found"]["result"] == "unread"
    assert answers[2]["found"]["reason"] == "long"
    assert answers[3]["found"]["result"] == "unread"
    assert answers[3]["found"]["reason"] == "long"
    assert answers[4]["found"]["result"] == "unread"


def test_the_answer_boxes_read_no_more_than_before(tmp_path: Path) -> None:
    """The further functions are read on the page "Check an answer" only."""
    narrow = ["sech(x)", "log10(x)", "arcsec(x)", "coth(x) + 1", "log2(x)"]
    wide = [
        {"verify": ["equal", {"first": text, "second": text, "letters": "x"}]} for text in narrow
    ]
    answers = _ask([{"narrow": text} for text in narrow] + wide, tmp_path)
    for text, answer in zip(narrow, answers[: len(narrow)], strict=True):
        # An answer box reads log10(x) and log2(x) as the checker does: in one way, as the
        # logarithms to these bases.
        assert answer == (1 if text.startswith("log") else "unread"), text
    for answer in answers[len(narrow) :]:
        assert answer["found"]["result"] == "none"
