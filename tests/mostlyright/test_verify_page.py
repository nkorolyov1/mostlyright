"""The page "Check an answer": what it shows, and that what it says of its check is true.

The page says in words how its script checks: how many points, which functions,
which units.  Each such sentence is held against the script itself, which runs
with Node.js when it is installed.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from html import unescape
from pathlib import Path
from typing import Any, ClassVar

import pytest

from mostlyright import site
from mostlyright.page import (
    CHECK_SCRIPT,
    PAGES,
    VERIFY_ADDRESS,
    VERIFY_SCRIPT,
    framed,
    menu,
    verify_line,
)

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")


class _Condition:
    decline_option = True


class _Told:
    """As much of a report as the part "Your own question" reads."""

    condition = _Condition()
    #: Nothing is known of the models, so nothing of their chat apps either.
    labels: ClassVar[dict[str, dict[str, Any]]] = {}


_RUN = """
const fs = require("fs");
const folder = process.argv[1];
const parts = require(folder + "/check.js").parts;
const api = require(folder + "/verify.js")(parts);
const requests = JSON.parse(fs.readFileSync(folder + "/requests.json", "utf8"));
const out = requests.map((request) => {
  if (request.facts) { return api.facts; }
  if (request.unit) {
    try { return parts.readQuantity("1 " + request.unit)[0].readings.length; }
    catch (problem) { return 0; }
  }
  const found = api.verify(...request.verify);
  return { found, said: api.say(found) };
});
process.stdout.write(JSON.stringify(out));
"""


def _ask(requests: list[dict[str, Any]], folder: Path) -> list[Any]:
    assert NODE is not None
    (folder / "check.js").write_text(CHECK_SCRIPT, encoding="utf-8")
    (folder / "verify.js").write_text(VERIFY_SCRIPT, encoding="utf-8")
    (folder / "requests.json").write_text(json.dumps(requests), encoding="utf-8")
    done = subprocess.run(
        [NODE, "-e", _RUN, str(folder)], capture_output=True, text=True, check=False, timeout=120
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


@pytest.fixture(scope="module")
def page() -> str:
    """The page as it stands in the site."""
    return framed(site._written(site._check(), ""), "../")


def _blocks(page: str) -> dict[str, dict[str, str]]:
    """Return the boxes of each kind of exercise with the example that the button fills in."""
    found = {}
    blocks = re.findall(
        r'<div class="verify-fields" data-kind="([a-z]+)">(.*?)(?=<div class="verify-(?:fields|actions)")',
        page,
        flags=re.DOTALL,
    )
    for kind, block in blocks:
        found[kind] = {
            name: unescape(example)
            for name, example in re.findall(
                r'<input id="[^"]+" data-box="([a-z]+)" [^>]*?data-example="([^"]*)"', block
            )
        }
    return found


def test_the_page_has_its_place_in_the_menu() -> None:
    assert (VERIFY_ADDRESS, "Check an answer") in PAGES
    assert '<a href="../check/" aria-current="page">Check an answer</a>' in menu("check/", "../")
    assert '<a href="check/">Check an answer</a>' in verify_line("check/")


def test_your_own_question_leads_to_the_page_and_claims_no_more_than_is_true() -> None:
    # Now that an answer of the reader's can be tested, the part does not say that the
    # guide cannot check a question of the reader's own.
    for readers in (False, True):
        part = site._own_question(_Told(), readers=readers).html()
        assert f"</ol><p>{verify_line('../check/')}</p>" in part
        assert "cannot check" not in part
        assert "The guide does not ask the models a question of your own" in part


def test_the_form_waits_for_its_script_and_names_every_box(page: str) -> None:
    # Without scripts the form stays hidden, and the page says why nothing can be checked.
    assert page.count(" data-verify ") == 1
    assert '<div class="verify" data-verify hidden>' in page
    assert "<noscript>" in page and "needs scripts" in page
    # No box of the form has a name, and the choice of the kind stands outside the form:
    # a browser has nothing to send even if the form were submitted.
    assert page.count("<form") == 1
    form = page[page.index('<form class="verify-form">') : page.index("</form>")]
    assert " name=" not in form and "<fieldset" not in form
    assert page.index('<fieldset class="verify-kinds">') < page.index('<form class="verify-form">')
    assert re.findall(r'<input type="radio" name="kind" value="([a-z]+)"( checked)?>', page) == [
        ("derivative", " checked"),
        ("antiderivative", ""),
        ("equation", ""),
        ("equal", ""),
        ("number", ""),
    ]
    assert {kind: sorted(boxes) for kind, boxes in _blocks(page).items()} == {
        "derivative": ["answer", "function", "letters", "variable"],
        "antiderivative": ["answer", "function", "letters", "variable"],
        "equation": ["answer", "equation", "letters", "variable"],
        "equal": ["first", "letters", "second"],
        "number": ["first", "second"],
    }
    # Every box has a label of its own, and no box cuts a long text short without a word.
    ids = re.findall(r'<input id="(verify-[a-z-]+)" data-box=', page)
    assert len(ids) == len(set(ids)) == 17
    for ident in ids:
        assert f'<label for="{ident}">' in page
    assert "maxlength" not in page
    assert '<div class="verify-result" role="status"></div>' in page
    assert "Nothing you type is sent anywhere." in page


def test_the_script_of_the_page_comes_before_the_reader_of_formulas(page: str) -> None:
    # The reader of formulas hands its parts to the script of the page when it has run.
    assert page.count(VERIFY_SCRIPT) == 1 and page.count(CHECK_SCRIPT) == 1
    assert page.index(VERIFY_SCRIPT) < page.index(CHECK_SCRIPT)
    assert 'if (typeof MOSTLYRIGHT_VERIFY === "function")' in CHECK_SCRIPT
    # The page loads nothing: no address of another site in a script, a style or a form.
    assert "<script src" not in page and "action=" not in page
    assert not re.search(r"\b(?:fetch|XMLHttpRequest|sendBeacon|WebSocket)\b", VERIFY_SCRIPT)
    # What the script writes into the page is text, never HTML.
    assert "innerHTML" not in VERIFY_SCRIPT and "insertAdjacentHTML" not in VERIFY_SCRIPT
    assert not re.search(r"\beval\(|new Function\(", VERIFY_SCRIPT)


def test_other_pages_do_not_carry_the_script() -> None:
    use = framed(site._written(site._Page("How", "use/", "../", "use", "<h1>How</h1>", ""), ""), "")
    assert "MOSTLYRIGHT_VERIFY = " not in use


@needs_node
def test_every_example_of_the_page_is_a_right_one(page: str, tmp_path: Path) -> None:
    blocks = _blocks(page)
    answers = _ask([{"verify": [kind, boxes]} for kind, boxes in blocks.items()], tmp_path)
    for kind, answer in zip(blocks, answers, strict=True):
        assert answer["found"]["result"] == "none", (kind, answer["said"])
    # The hint under a box shows the example of that box.
    for boxes in blocks.values():
        for name in ("function", "answer", "equation", "first", "second"):
            if name in boxes:
                assert f"As in <code>{boxes[name]}</code>." in unescape(page), boxes[name]


@needs_node
def test_what_the_page_says_of_its_points_is_true(page: str, tmp_path: Path) -> None:
    facts = _ask([{"facts": True}], tmp_path)[0]
    text = unescape(re.sub(r"<[^>]+>", "", page))
    assert facts["points"] == 82 and "up to 82 points between \N{MINUS SIGN}30 and 100" in text
    assert facts["low"] >= -30 and facts["high"] <= 100
    assert facts["enough"] == 8 and facts["odd"] == 3
    assert "at least eight points, three of them not round numbers" in text
    assert facts["long"] == 13 and "two numbers of more than 13 figures" in text


@needs_node
def test_every_function_and_unit_that_the_page_names_is_read(page: str, tmp_path: Path) -> None:
    for name in site.VERIFY_FUNCTIONS:
        assert f"<code>{name}</code>" in page, name
    for unit in site.VERIFY_UNITS:
        assert f"<code>{unit}</code>" in page, unit
    functions = [
        {"verify": ["equal", {"first": f"{name}(x)", "second": f"{name}(x)", "letters": "x"}]}
        for name in site.VERIFY_FUNCTIONS
    ]
    written = [
        ("2x", "2*x"), ("3 sin(x)", "3*sin(x)"), ("(x+1)(x-1)", "x^2 - 1"),
        ("e^(2x)", "exp(2*x)"), ("1/(2x)", "0.5/x"), ("|x|", "abs(x)"),
        ("\\frac{1}{2} x", "x/2"), ("\\sqrt{x}", "sqrt(x)"), ("\\sin x", "sin(x)"),
        ("xy", "x*y"), ("pi x", "3.141592653589793 x"),
    ]  # fmt: skip
    same = [
        {"verify": ["equal", {"first": first, "second": second, "letters": "x y"}]}
        for first, second in written
    ]
    numbers = [
        {"verify": ["number", {"first": "72 km/h", "second": "20 m/s"}]},
        {"verify": ["number", {"first": "sqrt(8)", "second": "2 sqrt(2)"}]},
        {"verify": ["number", {"first": "1.2 kPa", "second": "1200 Pa"}]},
        {"verify": ["number", {"first": "25 °C", "second": "298.15 K"}]},
    ]
    units = [{"unit": unit} for unit in site.VERIFY_UNITS]
    answers = _ask(functions + same + numbers + units, tmp_path)
    checks = answers[: len(functions) + len(same) + len(numbers)]
    for request, answer in zip(functions + same + numbers, checks, strict=True):
        assert answer["found"]["result"] == "none", (request, answer["said"])
    for unit, readings in zip(site.VERIFY_UNITS, answers[len(checks) :], strict=True):
        assert readings >= 1, unit
    # What the page says is not the same, is not.
    apart = _ask(
        [
            {"verify": ["number", {"first": "0.333", "second": "1/3"}]},
            {"verify": ["equal", {"first": "1/2x", "second": "x/2", "letters": "x"}]},
            {"verify": ["equal", {"first": "log(x)", "second": "ln(x)", "letters": "x"}]},
        ],
        tmp_path,
    )
    assert apart[0]["found"]["result"] == "differs"
    # A text with two readings that give different results gets no verdict.
    for answer in apart[1:]:
        assert answer["found"]["other"] is True
        assert answer["said"]["tone"] == "unsure"
        assert answer["said"]["head"] == "This depends on how it is read."
        assert any("can be read in more than one way" in line for line in answer["said"]["lines"])
