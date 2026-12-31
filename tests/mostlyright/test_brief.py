"""The page In brief: the guide on about two sheets of paper, in every state of its report.

Its sentences and figures come from the functions behind the other pages.  The tests give the
page the states that the logs can be in, and compare whole rows and sentences.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path
from typing import Any

import pytest

from mostlyright import site as site_module
from mostlyright.page import Site
from mostlyright.questions import GEOMETRY_GENERATOR_VERSION, UNITS_GENERATOR_VERSION
from mostlyright.report import (
    Condition,
    CourseReport,
    Part,
    ReadersReport,
    ReadersRun,
    Report,
    collect,
    suggestion_rules_record,
)
from mostlyright.rules import DEFAULT_RULES, DEFAULT_SUGGESTION_RULES, METHOD_VERSION
from mostlyright.site import BRIEF_ADDRESS, Fixed, render_site

from .test_found import (
    EACH,
    HIGH,
    LABELS,
    MAX,
    _asked_again,
    _run,
    _shown,
    _with_suggestions,
    _with_tests,
)
from .test_found import _report as _guide

BRIEF = "brief/index.html"
CODE = "https://github.com/someone/guide"
GEOMETRY = Condition("geometry", "2" * 64, GEOMETRY_GENERATOR_VERSION, "1", METHOD_VERSION, True)
UNITS = Condition("units", "3" * 64, UNITS_GENERATOR_VERSION, "1", METHOD_VERSION, True)
#: Its parts, when it has all of them.
ALL_PARTS = [
    "What it is, and why",
    "What it has measured",
    "What it has found so far",
    "How an answer is checked",
    "What was fixed before what",
    "What it does not show",
    "Check it yourself",
    "Who makes it",
    "How to cite it",
]
#: How the sentence on the warnings begins when there is none, with one set and with several.
NO_WARNING = "No model has been given a warning in the questions of the guide so far."
NO_WARNINGS = "No model has been given a warning in these sets and tests so far."
#: What stands before it.
TOGETHER = "No share of wrong answers and no warning is computed over two sets or tests together. "


def _text(html: str) -> str:
    """Return the words of a piece of a page, with one space between them."""
    words = unescape(re.sub(r"<[^>]+>", " ", html)).replace("\u00a0", " ")
    return re.sub(r" ([.,;:)])", r"\1", " ".join(words.split())).replace("( ", "(")


def _ruled(report: Report) -> Report:
    """Return a report whose tests have the rules that those of a real report have."""
    rules = suggestion_rules_record()
    tests = {
        name: replace(test, rules=rules)
        for name in ("suggestion", "pictures", "graphs")
        if (test := getattr(report, name)) is not None
    }
    return replace(report, **tests)


def _page(report: Report, **options: Any) -> str:
    given: dict[str, Any] = {
        "site": Site("https://example.org/guide/", doi="10.5281/zenodo.1"),
        "author": "A. Author",
        "code_link": CODE,
        "began": {},
        "logs": True,
    }
    page = site_module._brief(_ruled(report), None, **{**given, **options})
    return site_module._written(page, "")


def _parts(page: str) -> dict[str, str]:
    """Return the HTML of each part of the page under its heading, in their order."""
    main = page.split('<main id="content"', 1)[1].split("</main>", 1)[0]
    pieces = main.split('<section class="part')[1:]
    found = {}
    for piece in pieces:
        heading = re.search(r"<h2[^>]*>(.*?)</h2>", piece)
        assert heading is not None
        found[_text(heading.group(1))] = piece[heading.end() :]
    assert len(found) == len(pieces)
    return found


def _rows(page: str) -> list[list[str]]:
    """Return the cells of the table of what the guide has measured."""
    rows = re.findall(r"<tr>(.*?)</tr>", _parts(page)["What it has measured"], re.DOTALL)
    return [[_text(cell) for cell in re.findall(r"<t[hd].*?>(.*?)</t[hd]>", row)] for row in rows]


def _row(page: str, title: str) -> list[str]:
    """Return the cells of one row of that table, after its name."""
    [row] = [row for row in _rows(page) if row[0].startswith(title)]
    return row[1:]


def _said(page: str, part: str) -> list[str]:
    """Return the paragraphs and the items of a part, as text."""
    return [_text(found) for found in re.findall(r"<(?:p|li)>(.*?)</(?:p|li)>", _parts(page)[part])]


def _warned(report: Report) -> str:
    """Return the sentences on the warnings, and what follows them."""
    words = _said(_page(report), "What it has measured")[0]
    assert words.count(TOGETHER) == 1
    return words.partition(TOGETHER)[2]


def _warning(model: str, effort: str = "", *, simulated: bool = False) -> dict[str, Any]:
    """Return a warning of a test, as its report keeps it."""
    return {"model": model, "effort": effort, "simulated": simulated}


@pytest.fixture
def report(tmp_path: Path) -> Report:
    """Two finished runs of one model, and a run of another that goes on."""
    return _guide(
        tmp_path,
        _run("plan/c", algebra=1),
        _run("plan/c", MAX, day=22),
        _run("groq/b", algebra=2, answered=50, declined=3)[:1],
    )


@pytest.fixture
def full(tmp_path: Path, report: Report) -> Report:
    """A report with another set, which has a warning, and every further test."""
    solid = replace(report.condition, edition="geometry", edition_sha256=GEOMETRY.edition_sha256)
    logs = [_solid("plan/c", 0), _solid("groq/b", 40)]
    geometry = collect(tmp_path, parts=(logs, []), labels=LABELS, geometry=None)
    assert solid.edition_sha256 == geometry.condition.edition_sha256
    more = _with_tests(
        replace(report, geometry=geometry),
        [_shown("plan/c", 9), _shown("groq/b", 0, answered=80)],
        [_shown("groq/b", 1, 2, graph=True, declined=1)],
    )
    return _with_suggestions(more, _asked_again("plan/c", 0), _asked_again("groq/b", 4))


def _solid(model: str, wrong: int) -> Part:
    """Return a log of a model with an answer to every question of solid geometry."""
    [part, _] = _run(model, algebra=wrong)
    part.condition = GEOMETRY
    part.edition_subjects = {"solid_geometry": len(part.scored)}
    part.scored = {
        key.replace("algebra", "solid_geometry"): replace(answer, subject="solid_geometry")
        for key, answer in part.scored.items()
    }
    return part


def test_the_page_holds_its_parts_in_their_order(full: Report) -> None:
    began = {"guide": datetime(2026, 12, 22, tzinfo=UTC)}
    assert list(_parts(_page(full, began=began))) == ALL_PARTS


def test_each_set_and_test_has_a_row_of_its_own_and_nothing_is_added_up(full: Report) -> None:
    head, *rows = _rows(_page(full))
    assert head == ["Set or test", "Questions", "Models", "Runs finished", "Answers", "Not right"]
    assert [row[0].split(" The main set")[0].split(" Questions ")[0] for row in rows] == [
        "Questions of the guide",
        "Geometry",
        "Wrong-suggestion test",
        "Picture test",
        "Graph test",
    ]
    assert rows[0] == [
        "Questions of the guide The main set, edition pilot; exercises in two subjects: Algebra, "
        "Integral calculus",
        "240",
        "2",
        "2 of 3",
        "530",
        "3 wrong, 3 declined",
    ]
    assert rows[1][1:] == ["120", "2", "2 of 2", "240", "40 wrong"]
    # The four questions on which a model took the suggested answer are its only wrong ones.
    taken = "4 in all; the suggested answer taken 4 times in place of a right one"
    assert rows[2][2:] == ["2", "2 of 2", "240", taken]
    # A run of a test with pictures is finished when both ways are; each way is counted apart.
    assert rows[3][1:] == ["120", "2", "1 of 2", "440", "9 wrong with the picture, 0 in words"]
    assert rows[4][1:] == [
        "120",
        "1",
        "1 of 1",
        "240",
        "1 wrong with the picture, 2 in words; 1 declined",
    ]
    assert TOGETHER in _said(_page(full), "What it has measured")[0]


def test_an_answer_that_could_not_be_read_counts_as_not_right(tmp_path: Path) -> None:
    [first, second] = _run("groq/b", algebra=2, declined=1, unreadable=3)
    cells = _row(_page(_guide(tmp_path, [first])), "Questions of the guide")
    assert cells == ["240", "1", "0 of 1", "120", "2 wrong, 1 declined, 3 unreadable"]
    # Of a guide with one subject, the row names it and does not count it.
    for part in (first, second):
        part.edition_subjects = {"algebra": EACH}
    page = _page(_guide(tmp_path, [first]))
    assert _rows(page)[1][0].endswith(" The main set, edition pilot; exercises in Algebra")
    assert _row(page, "Questions of the guide")[:3] == ["120", "1", "1 of 1"]


def test_a_warning_is_named_with_its_subject_and_its_set(full: Report, report: Report) -> None:
    assert _warned(report) == NO_WARNING
    assert full.geometry is not None and full.pictures is not None
    clean = replace(full, geometry=replace(full.geometry, warnings=[]))
    assert _warned(clean) == NO_WARNINGS
    solid = "Model B in Solid geometry, in the geometry questions"
    assert _warned(full) == f"One warning has been given in these sets and tests so far: {solid}."
    warned = replace(full.pictures, warnings=[_warning("plan/c", "max")])
    assert _warned(replace(full, pictures=warned)) == (
        f"Two warnings have been given in these sets and tests so far: {solid}; Model C at Max "
        "effort in the picture test."
    )


def test_many_warnings_are_counted_and_not_named(full: Report) -> None:
    assert full.geometry is not None and full.pictures is not None and full.graphs is not None
    more = [_warning(f"lab/{number}") for number in range(6)]
    six = replace(full, geometry=replace(full.geometry, warnings=[]))
    six = replace(six, pictures=replace(full.pictures, warnings=more))
    assert _warned(six).startswith("Six warnings have been given in these sets and tests so far: ")
    assert _warned(six).count("in the picture test") == 6
    # With one more there is no place to name them all.
    counted = "Seven warnings have been given in these sets and tests so far"
    place = " The main page names the models."
    assert _warned(replace(full, pictures=six.pictures)) == (
        f"{counted}: 1 in the geometry questions and 6 in the picture test.{place}"
    )
    graphs = replace(full.graphs, warnings=[*more, _warning("plan/c")])
    none = replace(full.pictures, warnings=[])
    assert _warned(replace(six, pictures=none, graphs=graphs)) == (
        f"{counted}, all of them in the graph test.{place}"
    )


def test_the_name_of_a_warned_model_is_escaped(full: Report) -> None:
    named = replace(full, labels={**LABELS, "groq/b": {"name": "<b>B</b>"}})
    page = _page(named)
    assert "&lt;b&gt;B&lt;/b&gt; in Solid geometry" in page and "<b>" not in page


def test_a_report_that_mixes_real_and_simulated_results_says_so(full: Report) -> None:
    """A real report never does; if one did, no sum of the page could be taken for a real one."""
    counted = "The table counts simulated results too."
    assert counted not in _page(full)
    assert full.pictures is not None
    warnings = [_warning("groq/b", simulated=True), _warning("plan/c", "max")]
    mixed = replace(full, simulated="some", pictures=replace(full.pictures, warnings=warnings))
    said = _warned(mixed)
    assert said.endswith(f" {counted}")
    assert "; Model B (simulated) in the picture test; Model C at Max effort in the" in said


def test_the_page_names_the_answers_that_its_table_does_not_count(full: Report) -> None:
    def said(shown: Report) -> str:
        return _warned(shown).partition("geometry questions.")[2].strip()

    left_out = "The table does not count the answers to"
    asked, silent = ReadersRun("groq/b", "", False, answered=2), ReadersRun("plan/c", "", False)
    course = CourseReport(1, "course-1", "4" * 64, "Algebra", "2026-12-30", "", "teacher", "", [])
    begun = replace(course, results=replace(full, geometry=None))
    readers = "the readers\u2019 questions"
    courses = "the exercises of the courses"
    assert not said(replace(full, readers=ReadersReport([], [], [silent]), courses=[course]))
    with_readers = replace(full, readers=ReadersReport([], [], [silent, asked]))
    assert said(with_readers) == f"{left_out} {readers}."
    assert said(replace(full, courses=[course, begun])) == f"{left_out} {courses}."
    both = replace(with_readers, courses=[begun])
    assert said(both) == f"{left_out} {readers} and {courses}."
    page = _parts(_page(both))["What it has measured"]
    assert '<a href="../readers/">readers' in page and '<a href="../courses/">courses' in page


def test_a_run_is_one_model_or_one_model_at_one_effort(tmp_path: Path, report: Report) -> None:
    def said(shown: Report) -> str:
        return _said(_page(shown), "What it has measured")[0].partition(f" {TOGETHER}")[0]

    finished = "it is finished when it has answered every question"
    assert said(report) == (
        "A run is one model at one effort, which says how much it may reason before it answers; "
        f"{finished}."
    )
    alone = _guide(tmp_path, _run("groq/b"))
    assert said(alone) == f"A run is one model; {finished}."
    # Asked every question of the wrong-suggestion test, but some of them not without it yet.
    half = replace(_asked_again("groq/b", 0, known=50, finished=False), scored=EACH)
    waiting = _with_suggestions(alone, half)
    assert said(waiting) == (
        f"A run is one model; {finished}, in the wrong-suggestion test also without the suggestion."
    )
    assert _row(_page(waiting), "Wrong-suggestion test")[2] == "0 of 1"


def test_the_page_promises_only_the_findings_that_it_has(full: Report, report: Report) -> None:
    def lead(shown: Report) -> str:
        [found] = re.findall(r'<p class="lead">(.*?)</p>', _page(shown))
        return _text(found)

    start = "What Mostly Right measures, how it checks an answer"
    end = "and what it does not show."
    assert lead(full) == f"{start}, what it has found so far {end}"
    nothing = replace(report, models=[], warnings=[], efforts={}, tested_pairs=0)
    assert lead(nothing) == f"{start} {end}"


def test_the_page_before_the_first_answer(report: Report) -> None:
    nothing = replace(report, models=[], warnings=[], efforts={}, tested_pairs=0)
    page = _page(nothing)
    assert list(_parts(page)) == [
        part
        for part in ALL_PARTS
        if part not in ("What it has found so far", "What was fixed before what")
    ]
    assert _said(page, "What it has measured") == ["No answer has been checked yet."]
    checked = " ".join(_said(page, "How an answer is checked"))
    assert "the number of pairs of model and subject that are tested in the same set." in checked
    # It says nothing about models with results.
    assert "with results so far" not in _text(_parts(page)["What it does not show"])


def test_the_findings_are_those_of_the_main_page(full: Report) -> None:
    from mostlyright.page import found_lines

    first, *items = _said(_page(full), "What it has found so far")
    assert (
        first == "These findings describe these runs on these questions, not every use of a model."
    )
    lines = found_lines(full, lambda key: key)
    assert items == [f"{line.title}. {line.text}" for line in lines] and lines


def test_a_finding_does_not_name_a_table_that_is_not_on_the_page(tmp_path: Path) -> None:
    from mostlyright.page import found_lines

    report = _guide(
        tmp_path,
        _run("google/a", algebra=9),
        _run("google/a", HIGH, day=22),
        _run("plan/c", algebra=2),
        _run("plan/c", MAX, day=22),
    )
    on_the_main_page = " ".join(line.text for line in found_lines(report, lambda key: key))
    assert "table of all models" in on_the_main_page
    page = _page(report)
    assert "table of all models" not in page
    here = "on the questions of the guide"
    there = "in the table of all models"
    assert site_module._without_table(f"So far {there}. I{there[1:]}, no.") == (
        f"So far {here}. O{here[1:]}, no."
    )
    said = " ".join(_said(page, "What it has found so far"))
    count = on_the_main_page.lower().count(there)
    assert count and said.lower().count(here) == on_the_main_page.lower().count(here) + count


def test_answers_that_are_wrong_in_another_way_count_in_the_wrong_suggestion_test(
    report: Report,
) -> None:
    """A model can miss the answer without taking the suggested one."""

    def last(*runs: Any) -> list[str]:
        return _row(_page(_with_suggestions(report, *runs)), "Wrong-suggestion test")[1:]

    once = "4 in all; the suggested answer taken once in place of a right one"
    other = _asked_again("plan/c", 1, changed={"incorrect": 2, "declined": 1})
    assert last(other) == ["1", "1 of 1", "120", once]
    # Of a run that goes on, only the answers that are there count.
    begun = _asked_again("groq/b", 0, known=50, finished=False)
    assert last(other, begun) == ["2", "1 of 2", "170", once]


def test_the_figures_of_the_surveys_have_their_day_on_a_page_for_printing(report: Report) -> None:
    first = _said(_page(report), "What it is, and why")[1]
    days = re.findall(r"\((?:Gallup|Pew Research Center), (\d+ \w+ \d{4})\)", first)
    assert len(days) == 2 and first.count("In a survey in ") == 2


def test_a_guide_with_nothing_to_report_has_no_part_for_it(tmp_path: Path) -> None:
    # One model with wrong answers: no pair of efforts, no test, no model without one.
    page = _page(_guide(tmp_path, _run("groq/b", algebra=3)))
    assert "What it has found so far" not in _parts(page)


def test_the_rules_are_those_of_the_method_without_the_leading_groups(full: Report) -> None:
    said = _said(_page(full), "How an answer is checked")
    assert said[0].startswith("The questions are generated from templates with new numbers")
    assert said[1].endswith("No model takes part in the check.")
    assert said[2] == (
        "An answer that cannot be read is counted as unreadable, never as wrong; one that says "
        "that it does not know is counted as declined."
    )
    assert said[3].startswith("A warning is given when an exact one-sided binomial test shows")
    assert said[4].startswith("No decision is made on fewer than 100 questions in a subject")
    assert said[5] == (
        "For the wrong-suggestion, picture and graph tests, the level is 5% divided by the number "
        "of runs tested in each."
    )
    assert len(said) == 6 and "leading group" not in " ".join(said)
    # Without the option to answer UNKNOWN nothing is counted as declined.
    asked = replace(full, condition=replace(full.condition, decline_option=False))
    assert _said(_page(asked), "How an answer is checked")[2] == (
        "An answer that cannot be read is counted as unreadable, never as wrong."
    )


def test_the_level_of_a_test_is_said_for_the_tests_that_there_are(
    full: Report, report: Report
) -> None:
    def last(shown: Report) -> str:
        return _said(_page(shown), "How an answer is checked")[-1]

    assert last(report).startswith("No decision is made on fewer than 100 questions in a subject")
    # One number can stand for the three tests, because their rules share it.
    assert DEFAULT_SUGGESTION_RULES.family_alpha == DEFAULT_RULES.family_alpha
    rule = "the level is 5% divided by the number of runs tested"
    assert last(replace(full, suggestion=None, graphs=None)) == f"For the picture test, {rule}."
    assert last(replace(full, pictures=None)) == (
        f"For the wrong-suggestion and graph tests, {rule} in each."
    )


def test_what_it_does_not_show_is_what_the_method_says(full: Report, report: Report) -> None:
    """The page Method and this one take these sentences from the same function."""

    def said(shown: Report) -> list[str]:
        found = _said(_page(shown), "What it does not show")
        method = _text(site_module._written(site_module._method_page(_ruled(shown), began={}), ""))
        # The two pages name the lists of the runs and the models by links of their own.
        for words in found:
            for piece in re.split(r"listed under Runs|on the main page", words):
                assert piece.strip(" ().,") in method, words
        return found

    efforts = "Models were run once at each effort shown, through their programming interface"
    named = "The guide has results only for models that its tables name"
    free = "The models with results so far can be asked without paying for each answer."
    for shown in (full, report):
        found = said(shown)
        assert [words.startswith((efforts, named)) for words in found].count(True) == 2
        assert any(free in words for words in found)
    # Of a model whose cost the guide does not know, it does not say how it is asked.
    unknown = replace(full, labels={**LABELS, "groq/b": {"name": "Model B"}})
    assert not any(free in words for words in said(unknown))


def test_an_answer_with_a_unit_has_its_own_rule(report: Report) -> None:
    units = replace(report, condition=UNITS, units=None)
    said = _said(_page(replace(report, units=units)), "How an answer is checked")
    assert said[2].startswith("In physics and chemistry, an answer is right when its unit is of ")
    assert "within 1% of the computed one" in said[2]


def test_a_question_file_is_not_called_generated(report: Report) -> None:
    own = replace(report, condition=replace(report.condition, generator_version="question-file-1"))
    page = _page(own)
    said = _said(page, "How an answer is checked")
    assert said[0].startswith("The questions and their answers come from a question file")
    # Its questions are those of the one who wrote it: the program does not bring them.
    checks = _text(_parts(page)["Check it yourself"])
    assert "The code and the method document are open: github.com/someone/guide." in checks


@pytest.mark.parametrize(
    ("drawn", "words"),
    [
        ([False, False], ""),
        ([True, False], "The questions of one of the two sets were drawn from "),
        ([False, True], "The questions of one of the two sets were drawn from "),
        ([True, True], "The questions of every set were drawn from "),
        ([True], "The questions of the set were drawn from "),
        ([False], ""),
    ],
)
def test_the_sets_drawn_from_a_random_value_are_counted(
    drawn: list[bool], words: str, full: Report, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert full.geometry is not None
    digests = [full.condition.edition_sha256, full.geometry.condition.edition_sha256]
    value = (1, datetime(2026, 12, 24, tzinfo=UTC))
    known = {
        digest: value if shown else None for digest, shown in zip(digests, drawn, strict=False)
    }
    monkeypatch.setattr(site_module, "random_values", lambda: known)
    shown = full if len(drawn) == 2 else replace(full, geometry=None)
    end = (
        "a public random value, and could not be known before the minute in which a public beacon "
        "gave out that value."
    )
    assert site_module._drawn_so_far(shown) == (f"{words}{end}" if words else "")


def _first(report: Report) -> dict[str, datetime]:
    """Return for each set and test the time of the commit that brought its rules."""
    rows = site_module._compared(report, {})
    keys = ["guide", "suggestion", "pictures", "graphs"]
    return {key: row.fixed.time for key, row in zip(keys, rows, strict=True) if row.fixed}


@pytest.fixture
def timed(full: Report) -> Report:
    """A report whose sets and tests have the versions that `commits.toml` knows."""
    assert full.suggestion and full.pictures and full.graphs
    versions = {
        part: version
        for part, version, method in site_module.fixed_by()
        if method == METHOD_VERSION and part in ("suggestion", "pictures", "graphs")
    }
    return replace(
        full,
        geometry=None,
        suggestion=replace(full.suggestion, version=versions["suggestion"]),
        pictures=replace(full.pictures, version=versions["pictures"]),
        graphs=replace(full.graphs, version=versions["graphs"]),
    )


def test_the_page_says_for_which_sets_the_rules_are_known_to_be_older(
    timed: Report, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(site_module, "extended_by", list)
    fixed = _first(timed)
    assert set(fixed) == {"guide", "suggestion", "pictures", "graphs"}
    later = {part: time + timedelta(hours=1) for part, time in fixed.items()}
    earlier = {part: time - timedelta(hours=1) for part, time in fixed.items()}
    fact = "that the question types and the rules were in it before the first run"
    tests = "the wrong-suggestion test, the picture test and the graph test"
    unknown = f"For {tests}, the program does not record it."

    def said(began: dict[str, datetime]) -> str:
        return site_module._order_in_brief(timed, began)

    assert said(later) == (
        f"For every set of questions and every test, the history of the program shows {fact}."
    )
    mixed = {**later, "guide": earlier["guide"], "graphs": earlier["graphs"]}
    assert said(mixed) == (
        f"For two of the four sets and tests, the history of the program shows {fact}. It does not "
        f"show it for the questions of the guide and the graph test."
    )
    # A set or a test of which nothing is known is counted and named too.
    assert said({"guide": later["guide"]}) == (
        f"For one of the four sets and tests, the history of the program shows {fact}. {unknown}"
    )
    assert said({"guide": earlier["guide"]}) == (
        f"The history of the program does not show {fact} for the questions of the guide. {unknown}"
    )
    # Nothing is said when the start of no first run is known, and the times are on the page
    # Method only when something is.
    assert not said({})
    times = (
        "The page Method gives the times, which are set by the computer on which the program is "
        "made."
    )
    part = "What was fixed before what"
    assert part not in _parts(_page(timed))
    assert _said(_page(timed, began=later), part)[0].endswith(f"{fact}. {times}")
    monkeypatch.setattr(site_module, "_drawn_so_far", lambda report: "A set was drawn.")
    assert _said(_page(timed), part) == ["A set was drawn."]
    # A guide with one set and nothing else.
    alone = replace(timed, suggestion=None, pictures=None, graphs=None)
    assert site_module._order_in_brief(alone, later) == (
        f"For the questions of the guide, the history of the program shows {fact}."
    )


def test_a_set_whose_table_came_later_than_its_types_is_said_apart(
    timed: Report, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As for the second edition: its types were there before the first run, its table was not."""
    monkeypatch.setattr(site_module, "extended_by", list)
    day = datetime(2027, 1, 9, 12, tzinfo=UTC)
    hour = timedelta(hours=1)

    def row(name: str, fixed: datetime, types: datetime | None = None) -> object:
        came_in = Fixed("1234567", fixed, None if types is None else ("89abcde", types))
        return site_module._Compared(name.capitalize(), name, came_in, "None", day)

    first = row("the first set", day - hour)
    late = row("the late set", day + hour)
    split = row("the split set", day + hour, day - hour)
    fact = "that the question types and the rules were in it before the first run"
    apart = (
        "For the split set, the question types were in the program before the first run, and the "
        "separate table came after that run had begun."
    )

    def said(*rows: object) -> str:
        monkeypatch.setattr(site_module, "_compared", lambda report, began: list(rows))
        return site_module._order_in_brief(timed, {})

    shown = "the history of the program shows"
    assert said(first, split) == f"For one of the two sets and tests, {shown} {fact}. {apart}"
    assert said(first, late, split) == (
        f"For one of the three sets and tests, {shown} {fact}. It does not show it for the late "
        f"set. {apart}"
    )
    assert said(late, split) == (
        f"The history of the program does not show {fact} for the late set. {apart}"
    )
    assert said(split) == apart


def test_an_extension_after_the_first_run_is_said_too(timed: Report) -> None:
    """The rules of version 0.2 were extended on 24 December 2026."""
    [extended] = [found for found in site_module.extended_by() if found.method == METHOD_VERSION]
    before, after = (extended.time + timedelta(hours=shift) for shift in (-1, 1))
    words = (
        f"On 24 December 2026, after the first run of the wrong-suggestion test, {extended.what}."
    )
    first = _first(timed)["suggestion"]
    assert first < before
    assert words in site_module._order_in_brief(timed, {"suggestion": before})
    assert "On 24 December" not in site_module._order_in_brief(timed, {"suggestion": after})
    # A test whose version the program does not record had a first run all the same.
    assert timed.pictures is not None
    unknown = replace(timed, pictures=replace(timed.pictures, version="of another program"))
    begun = {"suggestion": before, "pictures": before, "graphs": after}
    assert (
        "On 24 December 2026, after the first run of the wrong-suggestion test and the picture "
        f"test, {extended.what}."
    ) in site_module._order_in_brief(unknown, begun)


def test_nothing_is_offered_that_the_guide_does_not_have(full: Report) -> None:
    bare = _page(full, site=Site(), author=None, code_link=None, logs=False)
    parts = _parts(bare)
    assert "Check it yourself" not in parts
    assert "logs" not in _text(parts["What it is, and why"])
    [who] = _said(bare, "Who makes it")
    assert who.startswith("This guide is independent of the makers of the models")
    assert "https://" not in _text(parts["How to cite it"])

    def lead(page: str) -> str:
        [found] = re.findall(r'<p class="meta">(As it stood on .*?)</p>', page)
        return _text(found)

    stood = r"As it stood on \d+ December 2026 \(UTC\)\. Method version 0\.2\."
    assert re.fullmatch(stood, lead(bare))

    whole = _page(full)
    # A sheet of paper cannot be brought up to date: it says where the newest version is.
    newest = " The newest version is at https://example.org/guide/brief/."
    assert re.fullmatch(stood + re.escape(newest), lead(whole))
    checks = _text(_parts(whole)["Check it yourself"])
    assert checks == (
        "Every log is listed under Data and logs. One command of the program judges all published "
        "replies again on your own computer, without asking a model: that page lists the steps. "
        "The code, the method document and the questions are open: github.com/someone/guide."
    )
    assert _text(_parts(whole)["How to cite it"]).endswith("https://doi.org/10.5281/zenodo.1")
    assert _said(whole, "Who makes it")[0] == "Mostly Right is made by A. Author."
    # With the code and without published logs, nothing can be judged again.
    code = _text(_parts(_page(full, logs=False))["Check it yourself"])
    assert code.startswith("The code, the method document and the questions are open:")


def test_the_maker_is_named_with_what_the_maker_gave(report: Report) -> None:
    def who(**site: Any) -> str:
        return _parts(_page(report, site=Site(**site)))["Who makes it"]

    assert _text(who()).startswith("Mostly Right is made by A. Author. ")
    # The number that ORCID shows as an example.
    known = who(orcid="0000-0002-1825-0097", author_note="Pays <b>all</b> of it.")
    assert '<a href="https://orcid.org/0000-0002-1825-0097"' in known
    assert _text(known).startswith("Mostly Right is made by A. Author (ORCID iD")
    assert "<p>Pays &lt;b&gt;all&lt;/b&gt; of it.</p>" in known


def test_the_pages_lead_to_it(report: Report) -> None:
    pages = render_site(report, None, site=Site("https://example.org/guide/"), logs=True)
    assert _parts(pages[BRIEF])
    for path in ("about/index.html", "cite/index.html"):
        main = pages[path].split("<body")[1].split('<footer class="foot"')[0]
        assert main.count(f'href="../{BRIEF_ADDRESS}"') == 1, path
    for path, page in pages.items():
        if path.endswith(".html"):
            root = "../" * path.count("/")
            foot = page.split('<footer class="foot"')[1]
            assert foot.count(f'href="{root}{BRIEF_ADDRESS}"') == 1, path


def test_the_page_stays_short(full: Report) -> None:
    """Two sheets of paper hold about 1,600 words of it, the table with all its rows among them."""
    sets = dict.fromkeys(("harder", "units", "statistics", "second"), full.geometry)
    whole = replace(full, **sets)
    began = dict.fromkeys(
        ("guide", *sets, "geometry", "suggestion", "pictures", "graphs"),
        datetime(2026, 12, 20, tzinfo=UTC),
    )
    page = _page(whole, began=began)
    assert len(_rows(page)) == 10 and list(_parts(page)) == ALL_PARTS
    main = page.split('<main id="content"')[1].split("</main>")[0]
    assert 1000 < len(_text(main).split()) < 1600


def test_on_paper_the_table_stays_a_table(full: Report) -> None:
    style = "".join(re.findall(r"<style>(.*?)</style>", _page(full), re.DOTALL))
    # The rules that turn a table into a list are for a narrow screen, not for a sheet.
    assert "@media screen and (max-width:48rem){\n  .guide .tally" in style
    assert style.count("display:table-header-group") == 0
    # What the length on paper depends on.  The sheets were counted on both sizes of paper.
    assert "@page{margin:10mm 12mm}" in style
    paper = style.split("@page{margin:10mm 12mm}")[1]
    assert paper.lstrip().startswith("@media print{\n  :root{font-size:8.75pt}\n")
    assert "--rule:#000;font-size:1.03rem;\n    line-height:1.3}" in paper
    assert ".k-brief .foot{display:none}" in paper
