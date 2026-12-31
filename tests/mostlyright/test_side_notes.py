"""Short remarks that keep a figure, an answer or a rule from being misread.

Each of them stands only where it is true: beside some answers, for some sets of questions, in
some reports.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mostlyright import site as site_module
from mostlyright.answers.check import check_answer
from mostlyright.daily import Daily, DailyQuestion, Reply
from mostlyright.edition import load_edition, packaged_editions
from mostlyright.page import (
    Site,
    answer_note,
    main_set,
    method_rules,
    question_block,
    render_page,
)
from mostlyright.report import Report, rules_record
from mostlyright.site import BRIEF_ADDRESS, Fixed, render_site

from .test_found import _asked_again, _report, _run, _shown, _with_suggestions, _with_tests

SITE = Site("https://example.org/guide/")
CONSTANT = "The constant of integration is left out here; an answer with one counts as right too"
ABSOLUTE = ", and so does ln|u| in the place of ln(u)"


@pytest.fixture
def report(tmp_path: Path) -> Report:
    return _report(tmp_path, _run("plan/c"))


def _absolute(text: str) -> str:
    """Return a formula with ln|u| in the place of each log(u)."""
    before, found, rest = text.partition("log(")
    if not found:
        return text
    depth, end = 1, 0
    while depth:
        depth += {"(": 1, ")": -1}.get(rest[end], 0)
        end += 1
    return f"{before}ln|{rest[: end - 1]}|{_absolute(rest[end:])}"


def test_what_the_note_says_of_an_antiderivative_holds_for_every_one_at_hand() -> None:
    logarithms = 0
    for name in packaged_editions():
        for question in load_edition(name).questions:
            if not answer_note(question.template, question.answer):
                assert question.kind != "antiderivative", question.id
                continue
            written = [question.answer, f"{question.answer} + C", f"{question.answer} - 7"]
            if ABSOLUTE in answer_note(question.template, question.answer):
                logarithms += 1
                written.append(_absolute(question.answer))
                assert "ln|" in written[-1] and "log(" not in written[-1]
            for reply in written:
                verdict = check_answer(f"ANSWER: {reply}", question.spec())
                assert verdict.outcome.value == "correct", (question.id, reply, verdict.detail)
    assert logarithms > 20


@pytest.mark.parametrize(
    ("template", "answer", "note"),
    [
        ("antiderivative", "x**3/3 - 2*x", f"{CONSTANT}."),
        ("antiderivative", "x**2/2 + 4*log(x)", f"{CONSTANT}{ABSOLUTE}."),
        ("definite_integral", "log(2)", ""),
        ("", "x**2", ""),
    ],
)
def test_the_note_beside_an_answer_belongs_to_its_type(
    template: str, answer: str, note: str
) -> None:
    assert answer_note(template, answer) == note


def _question(**more: Any) -> DailyQuestion:
    given: dict[str, Any] = {
        "day": "2026-12-22",
        "id": "pilot/integral_calc/antiderivative/001",
        "subject": "integral_calc",
        "template": "antiderivative",
        "prompt": "Find an antiderivative of $1/x$.",
        "answer": "log(x)",
        "answer_latex": "",
        "replies": (Reply("plan/c", "correct", "ln(x)", "ANSWER: ln(x)"),),
        "turns": 0,
        "from_file": False,
    }
    return DailyQuestion(**{**given, **more})


def test_the_page_of_a_question_has_the_note_beside_the_right_answer(report: Report) -> None:
    right = r'<p class="right">The right answer is .*?</p>'
    [line] = re.findall(right, question_block(report, _question()))
    assert line.endswith(f"that agree. {CONSTANT}{ABSOLUTE}.</p>")
    # The author of a question file may count otherwise: the guide says nothing about it.
    for other in ({"from_file": True}, {"template": "definite_integral"}):
        [line] = re.findall(right, question_block(report, _question(**other)))
        assert "constant" not in line


def test_the_count_of_wrong_answers_is_not_said_twice(report: Report) -> None:
    def said(marks: bool, **more: Any) -> str:
        page = question_block(report, _question(**more), marks=marks)
        [found] = re.findall(r'<p class="today-try">(.*?)</p>', page)
        return str(found)

    alone = "Solve it yourself first."
    assert said(False) == f"{alone} No AI model has answered it wrongly so far."
    assert said(False, turns=3) == f"{alone} At least one AI model answered it wrongly."
    # The marks of the answers have their count beside them.
    assert said(True) == said(True, turns=3) == alone
    # Without an answer there are no marks.
    assert said(True, replies=()) == f"{alone} No AI model has answered it wrongly so far."


def test_the_main_set_is_named_only_beside_another_set_or_test(report: Report) -> None:
    words = " (the main set, edition pilot)"
    assert not main_set(report)
    assert main_set(_with_tests(report, [_shown("plan/c", 9)])) == words
    assert main_set(_with_tests(report, [], [_shown("plan/c", 9, graph=True)])) == words
    assert main_set(_with_suggestions(report, _asked_again("plan/c"))) == words


def test_the_language_is_a_limit_of_the_questions_of_the_guide_only() -> None:
    def limits(question_file: bool) -> str:
        return method_rules(rules_record(), 60, question_file=question_file).limits

    said = "<li>The questions are in English. How a model answers the same questions in another "
    assert limits(False).count(f"{said}language was not measured.</li>") == 1
    assert "English" not in limits(True)


def test_the_first_screen_leads_to_the_page_in_brief(report: Report) -> None:
    link = f'<a href="{BRIEF_ADDRESS}">The guide in brief</a>'
    page = render_page(report, site=SITE)
    screen = page.split('<p class="hero-apps">')[1].split("</p>")[0]
    assert link in screen and page.count(link) == 1
    assert f"{BRIEF_ADDRESS}index.html" in render_site(report, None, site=SITE)
    # A page that stands alone has no other page to lead to.
    assert link not in render_page(report)


def test_a_set_whose_rules_came_after_its_random_value_is_named() -> None:
    day = datetime(2027, 1, 9, 12, tzinfo=UTC)
    hour = timedelta(hours=1)

    def row(
        name: str, fixed: datetime | None, types: datetime | None = None, drawn: Any = day
    ) -> Any:
        came_in = fixed and Fixed("1234567", fixed, types and ("89abcde", types))
        return site_module._Compared(name.capitalize(), name, came_in, "", None, drawn)

    early = row("the early set", day - hour)
    split = row("the split set", day + hour, day - hour)
    late = row("the late set", day + hour)
    said = site_module._after_the_value
    # A commit in the second of the value did not come after it; without both times, nothing is
    # known.
    silent = [
        early,
        row("the set of that second", day),
        row("a set without a value", day + hour, drawn=None),
        row("a set without a commit", None),
    ]
    assert not said(silent) and not said([])
    types_first = (
        " For the split set, the commit came after that value; the question types were in the "
        "program before it."
    )
    assert said([*silent, split]) == types_first
    after = " For the late set, the commit came after that value."
    assert said([late, *silent]) == after
    assert said([late, split]) == f"{types_first}{after}"
    # Types that came in with the value itself were not there before it.
    assert said([row("the late set", day + hour, day)]) == after


def test_the_shade_of_a_wide_table_is_for_the_screen(report: Report) -> None:
    page = render_page(report)
    style = "".join(re.findall(r"<style>(.*?)</style>", page, re.DOTALL))
    none = ".scroll,.card-scroll{background-image:none}"
    assert (
        style.count(".scroll,.card-scroll{position:relative;\n  background:linear-gradient(") == 1
    )
    [paper] = re.findall(r"@media print\{\n  #tip,.*?\n\}", style, re.DOTALL)
    assert none in paper
    # A contrast theme replaces the colours, and not the colours of a gradient.
    [forced] = re.findall(r"@media \(forced-colors:active\)\{.*?\n\}", style, re.DOTALL)
    assert none in forced


@pytest.mark.parametrize("part", ["", "harder"])
def test_the_line_under_a_question_of_the_day_speaks_of_the_answers_that_are_counted(
    tmp_path: Path, part: str
) -> None:
    report = _report(tmp_path, _run("x/wrong", algebra=1))
    if part:
        other = replace(report.condition, edition="harder-x", edition_sha256="b" * 64)
        report = replace(report, harder=replace(report, condition=other))
    shown = report.harder if part else report
    assert shown is not None

    def line(turns: int, *left_out: str) -> str:
        question = _question(turns=turns)
        both = {"question": question, "harder": question if part else None}
        daily = Daily("2026-12-31", "", events=(), left_out=frozenset(left_out), **both)
        found = re.findall(r'<p class="today-turns">(.*?)</p>', render_page(report, daily=daily))
        return re.sub(r" ?<a .*", "", found[1 if part else 0])

    alone = {
        "": "Each day has its own question, taken in turn from the only question with a wrong "
        "answer in the tables so far.",
        "harder": "It is the only harder question with a wrong answer in the tables so far.",
    }[part]
    assert line(1) == alone
    assert line(3).endswith("at least one model answered wrongly.")
    # The logs hold answers that no table counts, and a model can have been wrong in them.
    more = " Only the answers that are counted stand here: the logs hold others."
    sha = shown.condition.edition_sha256
    assert line(1, sha) == f"{alone}{more}" and line(3, sha).endswith(f"wrongly.{more}")
    assert line(1, "pictures") == alone
