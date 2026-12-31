"""The button "Copy the question": the text of a question as its edition holds it."""

from __future__ import annotations

import re

import pytest

from mostlyright.daily import PracticeQuestion, shown_answer
from mostlyright.edition import Edition, load_edition, packaged_editions
from mostlyright.page import COPY_SCRIPT, copy_marks, document, listed_question, text_with_math

from .copy_page import NODE, Click, clicks

needs_node = pytest.mark.skipif(NODE is None, reason="Node is not installed")

#: The line of a page for the copies of its questions, as an attribute of an element.
LINE = '<p class="meta" data-source="Question {question}, at #{anchor}">The licence.</p>'


def _listed(edition: Edition) -> str:
    """Return a page with every question of an edition."""
    items = "".join(
        listed_question(
            PracticeQuestion(
                question.id,
                question.subject,
                question.template,
                question.prompt,
                shown_answer(question.kind, question.answer),
                question.answer_latex,
                (),
            ),
            from_file=False,
            levels=False,
        )
        for question in edition.questions
    )
    return document("Questions", f'{LINE}<ol class="listed">{items}</ol>')


def _one(prompt: str, *, source: str = "", more: str = "") -> str:
    """Return a page with one question, whose text may be anything."""
    return document(
        "A question",
        f'{LINE}<section id="q-1"{copy_marks("a/1", prompt, source)}>'
        f'<div class="exercise"><p>{text_with_math(prompt)}</p></div>'
        f'<details class="reveal"><summary>The right answer</summary></details>{more}</section>',
    )


@needs_node
@pytest.mark.parametrize("name", packaged_editions())
def test_a_copy_has_the_question_as_its_edition_holds_it(name: str) -> None:
    edition = load_edition(name)
    found = clicks(_listed(edition))
    assert [click.question for click in found] == [question.id for question in edition.questions]
    for click, question in zip(found, edition.questions, strict=True):
        assert click.copied is not None
        text, line = click.copied.rsplit("\n\n", 1)
        assert text == question.prompt, question.id
        assert re.fullmatch(rf"Question {re.escape(question.id)}, at #[\w-]+", line), line
        # The formulas of these texts are LaTeX between $ signs, as the edition has them.
        assert "$" in text or "\\" not in text


@needs_node
@pytest.mark.parametrize(
    "prompt",
    [
        "Compute $\\frac{1}{2}$ of $x$.",
        "$x$$y$ and $$z^2$$ then $w$",
        "$$\\int_0^1 x\\,dx$$",
        "A formula of several lines:\n$$\nx +\ny\n$$\nCompute it.",
        "No formula, but <b> & \"quotes\" and 'more'.",
        "Is $a<b$ & $c>d$?",
        "A line\nand $x$\nanother.",
        "A formula that is not read: $\\unknown{x}$, and $y$.",
        "One sign $ alone.",
        "It costs \\$20 for $x$, and \\(y\\) or\n\\[z\\]\nfor 5\\%.",
    ],
)
def test_a_text_of_any_kind_comes_back_as_it_was(prompt: str) -> None:
    [click] = clicks(_one(prompt))
    assert click.copied == f"{prompt}\n\nQuestion a/1, at #q-1"


@needs_node
def test_a_text_that_the_page_shows_otherwise_than_it_is_written_is_carried_whole(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def carried(prompt: str) -> bool:
        [click] = clicks(_one(prompt))
        assert click.copied == f"{prompt}\n\nQuestion a/1, at #q-1"
        return " data-text=" in _one(prompt)

    # The sign that stands between two formulas is in a formula itself.
    assert carried("Compute $x\f+ y$.")
    assert not carried("Compute $x$, then $y$.")
    # One element more or one sign less: without the check, the formulas would be copied to
    # the wrong places, or a sign would be missing.
    prompt = "Compute $x$,\nthen $y$ for \\$2."
    as_now = text_with_math
    for sign, shown in (("\n", "<br>"), ("\\$", "$")):

        def drawn(text: str, sign: str = sign, shown: str = shown) -> str:
            return as_now(text).replace(sign, shown)

        with monkeypatch.context() as patched:
            patched.setattr("mostlyright.page.text_with_math", drawn)
            patched.setattr(f"{__name__}.text_with_math", drawn)
            assert carried(prompt), sign
            assert not carried("Compute $x$."), sign


def test_the_script_has_no_pattern_of_a_formula_of_its_own() -> None:
    # What a formula is stands in one place, `mathml`: the script cuts at a sign between them.
    assert '(question.getAttribute("data-tex") || "").split("\\f")' in COPY_SCRIPT
    assert "\\$" not in COPY_SCRIPT
    marks = copy_marks("a/1", "Of $x$, $y$ and $$z^2$$.")
    assert marks == ' data-question="a/1" data-tex="$x$\f$y$\f$$z^2$$"'


@needs_node
def test_the_button_says_what_it_did() -> None:
    page = _one("Compute $x$.")
    text = "Compute $x$.\n\nQuestion a/1, at #q-1"
    line = "copy-line"
    name = "Copy the question"
    assert clicks(page) == [
        Click("a/1", name, "Copied", False, "button", line, text, None, 0, "Copied")
    ]
    # Without a clipboard the text is shown and selected, once, and the button says no more;
    # a reader who hears the page is told that the text is selected.
    told = "The text is selected. Copy it from here."
    for clipboard in ("refuses", "none"):
        for times in (1, 3):
            assert clicks(page, clipboard, times) == [
                Click("a/1", name, name, False, "button", line, None, text, 1, told)
            ]


@needs_node
def test_the_button_stands_with_the_links_of_a_question() -> None:
    ways = '<p class="listed-links"><a href="x">Practise it</a></p>'
    [click] = clicks(_one("Compute $x$.", more=ways))
    assert click.line == "listed-links"
    [click] = clicks(_one("Compute $x$."))
    assert click.line == "copy-line"


@needs_node
def test_the_line_of_a_question_goes_before_that_of_the_page() -> None:
    [click] = clicks(_one("Compute $x$.", source='Question a/1, "here" & there'))
    assert click.copied == 'Compute $x$.\n\nQuestion a/1, "here" & there'


@needs_node
def test_a_question_without_a_line_on_its_source_gets_no_button() -> None:
    page = _one("Compute $x$.").replace(LINE, "")
    more = '<p id="words">A text.</p><button type="button" data-copy="words" hidden>Copy</button>'
    assert [click.name for click in clicks(page + more)] == ["Copy"]


@needs_node
def test_the_copy_buttons_of_a_text_work_as_before() -> None:
    page = document(
        "Cite",
        '<p id="words">A  citation, <a href="x">with a link</a> &amp; more.</p>'
        '<button type="button" data-copy="words" hidden>Copy the citation</button>'
        '<button type="button" data-copy="nothing" hidden>Copy what is not there</button>',
    )
    text = "A  citation, with a link & more."
    name = "Copy the citation"
    [click] = clicks(page)
    assert (click.name, click.after, click.hidden) == (name, "Copied", False)
    assert (click.copied, click.selected) == (text, None)
    for clipboard in ("refuses", "none"):
        [click] = clicks(page, clipboard)
        assert (click.name, click.after, click.hidden) == (name, name, False)
        assert (click.copied, click.selected) == (None, text)
