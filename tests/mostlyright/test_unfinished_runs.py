"""A run without an answer to every question: its counts are shown, and no percentage.

Section 5 of the method says so ("Minimums").  In an edition of the guide the questions of one
type stand together and are asked in that order, so a share of the answers that are in would
speak of the types that came first.  The tests look at a run that goes on, a run that has
stopped and a finished one, in the table of the guide, in the table of a further set, on the
page of a subject and in the text report, and in the tables of the wrong-suggestion test, of the
picture test and of the graph test.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import datetime
from html import unescape
from pathlib import Path
from typing import Any

import pytest

from mostlyright.graphs import GRAPH_VERSION
from mostlyright.page import STOPPED_NOTE, Site, card_legend, render_page
from mostlyright.pictures import PICTURE, PICTURE_VERSION, WORDS
from mostlyright.questions import HARDER_GENERATOR_VERSION
from mostlyright.report import (
    GRAPH_TASK_NAME,
    PICTURE_TASK_NAME,
    SUGGESTION_TASK_NAME,
    Answer,
    Condition,
    Part,
    Report,
    collect,
    stopped,
    subject_order,
    to_json,
    to_markdown,
)
from mostlyright.site import render_site
from mostlyright.suggestion import SUGGESTION_VERSION

GUIDE = Condition("pilot", "0" * 64, "0.1", "1", "0.2", True)
HARDER = Condition("harder-2027", "1" * 64, HARDER_GENERATOR_VERSION, "1", "0.2", True)
HIGH = {"reasoning_effort": "high"}
#: The file of models asks the first model at High, so its run at the default effort is stopped.
LABELS = {
    "google/a": {"name": "Model A", "asks": dict(HIGH)},
    "groq/b": {"name": "Model B", "asks": {}},
    "lab/c": {"name": "Model C", "asks": {}},
}
ALGEBRA = "subjects/algebra/index.html"
INTEGRAL = "subjects/integral_calc/index.html"
MEASURING = (
    "Measuring: not every question has an answer yet, so the box gives counts and no percentage. "
    "Both marks are given only when a model has answered every question of a subject."
)
INCOMPLETE = (
    "Where it has answered only some of the questions, the box says Incomplete and gives counts "
    "and no percentage."
)
BEFORE_THE_TABLE = (
    '<p class="meta">For a run that has not answered all of these questions, the table gives '
    'counts and no percentage.</p><div class="scroll"><table'
)


def _part(
    model: str,
    subject: str = "algebra",
    *,
    right: int,
    wrong: int = 0,
    declined: int = 0,
    unread: int = 0,
    settings: dict[str, Any] | None = None,
    condition: Condition = GUIDE,
    each: int = 200,
) -> Part:
    """Return a log of one model with answers to the first questions of a subject.

    The subject has `each` questions, and so has the other one of the edition.
    """
    settings = dict(settings or {})
    day = 22 if settings else 21
    created = f"2026-12-{day}T{10 if subject == 'algebra' else 12}:00:00+00:00"
    name = f"{condition.edition}-{model.replace('/', '-')}-{'high' if settings else 'plain'}"
    part = Part(
        model=model,
        log_file=f"{created}-{name}-{subject}.eval",
        created=created,
        status="success",
        condition=condition,
        edition_subjects={"algebra": each, "integral_calc": each},
        settings=settings,
        versions={},
        completed=created.replace(":00:00", ":30:00"),
    )
    outcomes = ["invalid"] * unread + ["declined"] * declined
    outcomes += ["incorrect"] * wrong + ["correct"] * right
    part.scored = {
        f"{condition.edition}/{subject}/template/{number:03d}": Answer(
            subject, "template", 1, outcome, "", ()
        )
        for number, outcome in enumerate(outcomes)
    }
    part.began = datetime.fromisoformat(created).timestamp()
    return part


def _collected(
    tmp_path: Path, *parts: Part, labels: dict[str, dict[str, Any]] | None = None
) -> Report:
    return collect(
        tmp_path,
        parts=(list(parts), []),
        labels=LABELS if labels is None else labels,
        harder=HARDER.edition,
    )


@pytest.fixture
def report(tmp_path: Path) -> Report:
    """Three runs that differ in how far they are, in the guide and in the harder questions.

    Model A has finished at High effort and has stopped at its default effort; model B is
    under way; model C has finished.
    """
    return _collected(
        tmp_path,
        _part("google/a", right=135),
        _part("google/a", right=200, settings=HIGH),
        _part("google/a", "integral_calc", right=200, settings=HIGH),
        _part("groq/b", right=153, unread=11),
        _part("lab/c", right=190, wrong=10),
        _part("lab/c", "integral_calc", right=199, wrong=1),
        _part("google/a", right=118, wrong=2, condition=HARDER),
        _part("google/a", right=200, settings=HIGH, condition=HARDER),
        _part("google/a", "integral_calc", right=200, settings=HIGH, condition=HARDER),
        _part("groq/b", right=137, wrong=1, condition=HARDER),
        _part("lab/c", right=180, wrong=20, condition=HARDER),
        _part("lab/c", "integral_calc", right=200, condition=HARDER),
    )


def _text(html: str) -> str:
    """Return the words of a piece of a page, as a reader hears them."""
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def _tables(html: str, css: str) -> list[str]:
    """Return the tables of a class, in the order of the page."""
    return re.findall(rf'<table class="{css}".*?</table>', html, flags=re.DOTALL)


def _rows(table: str) -> dict[str, list[str]]:
    """Return the words of the boxes of each row, by the words at the head of the row."""
    found = {}
    for row in re.findall(r"<tr[^>]*>(<th scope=\"row\">.*?)</tr>", table, flags=re.DOTALL):
        head, *boxes = re.findall(r"<t[hd][^>]*>.*?</t[hd]>", row, flags=re.DOTALL)
        found[_text(head)] = [_text(box) for box in boxes]
    return found


def _box(table: str, head: str, label: str) -> str:
    """Return the markup of one box: of the row with these words at its head, in a column."""
    [row] = [
        row
        for row in re.findall(r"<tr.*?</tr>", table, flags=re.DOTALL)
        if (found := re.search(r'<th scope="row">.*?</th>', row, flags=re.DOTALL))
        and _text(found[0]) == head
    ]
    [box] = re.findall(rf'<td[^>]* data-label="{label}">.*?</td>', row, flags=re.DOTALL)
    return box


def _section(page: str, name: str) -> str:
    start = page.index(f'<section class="{name}" id="{name}"')
    return page[start : page.index("</section>", start)]


def _site(report: Report) -> dict[str, str]:
    return render_site(report, None, site=Site())


def _details(page: str, ident: str) -> str:
    """Return the plot and the table of a subject on the main page."""
    start = page.index(f'<h3 id="{ident}">')
    end = re.compile(r"<h[23]").search(page, start + 4)
    assert end is not None
    return page[start : end.start()]


def _plotted(html: str) -> list[str]:
    return [
        _text(name)
        for name in re.findall(r'<div class="plot-name"[^>]*>.*?</div>', html, flags=re.DOTALL)
    ]


# The table of the guide, and the tables of the further sets.


def test_a_run_under_way_has_counts_in_the_first_table(report: Report) -> None:
    rows = _rows(_tables(render_page(report), "card")[0])
    assert rows["Model B Default effort"] == [
        "Measuring 164 of 200 answered 153 right 0 wrong 11 declined or unreadable",
        "Not asked yet",
        # The column of all subjects is under way for as long as one subject is.
        "Measuring 164 of 400 answered 153 right 0 wrong 11 declined or unreadable",
    ]


def test_a_stopped_run_has_counts_in_the_first_table(report: Report) -> None:
    assert [model.row for model in report.models if stopped(report, model)] == ["google/a"]
    rows = _rows(_tables(render_page(report), "card")[0])
    assert rows["Model A Default effort, run stopped"] == [
        "Incomplete 135 of 200 answered 135 right 0 wrong",
        "Not asked",
        "Incomplete 135 of 400 answered 135 right 0 wrong",
    ]


def test_a_finished_run_keeps_its_share_and_its_marks(report: Report) -> None:
    rows = _rows(_tables(render_page(report), "card")[0])
    assert rows["Model A High effort"] == [
        "100% right 0% wrong Leading group",
        "100% right 0% wrong Leading group",
        "100% right 0% wrong",
    ]
    assert rows["Model C Default effort"] == [
        "95.0% right 5.0% wrong",
        "99.5% right 0.5% wrong Leading group",
        "97.2% right 2.8% wrong",
    ]


def test_a_stopped_run_that_finished_a_subject_keeps_its_share_there(tmp_path: Path) -> None:
    parts = [
        _part("google/a", right=191, wrong=9),
        _part("google/a", right=200, settings=HIGH),
        _part("google/a", "integral_calc", right=200, settings=HIGH),
    ]
    report = _collected(tmp_path, *parts)
    rows = _rows(_tables(render_page(report), "card")[0])
    assert rows["Model A Default effort, run stopped"] == [
        "95.5% right 4.5% wrong",
        "Not asked",
        "Incomplete 200 of 400 answered 191 right 9 wrong",
    ]
    # In this subject the run is finished, so nothing before its table speaks of counts.
    assert BEFORE_THE_TABLE not in _details(render_page(report), "algebra")


def test_a_further_set_counts_the_answers_of_an_unfinished_run(report: Report) -> None:
    rows = _rows(_tables(_section(render_page(report), "harder"), "card")[0])
    assert rows["Model B Default effort"] == [
        "Measuring 138 of 200 answered 137 right 1 wrong",
        "Not asked yet",
        "Measuring 138 of 400 answered 137 right 1 wrong",
    ]
    assert rows["Model A Default effort, run stopped"] == [
        "Incomplete 120 of 200 answered 118 right 2 wrong",
        "Not asked",
        "Incomplete 120 of 400 answered 118 right 2 wrong",
    ]
    assert rows["Model C Default effort"] == [
        "90.0% right 10.0% wrong",
        "100% right 0% wrong Leading group",
        "95.0% right 5.0% wrong",
    ]


def test_only_a_run_under_way_has_a_bar_that_fills_up(report: Report) -> None:
    table = _tables(render_page(report), "card")[0]
    assert _box(table, "Model B Default effort", "Algebra") == (
        '<td class="measuring" data-label="Algebra"><span class="cell-state">Measuring</span>'
        '<span class="cell-note">164 of 200 answered</span><span class="cell-note">153 right</span>'
        '<span class="cell-note">0 wrong</span>'
        '<span class="cell-note">11 declined or unreadable</span>'
        '<span class="bar"><i style="width:82.0%"></i></span></td>'
    )
    halted = _box(table, "Model A Default effort, run stopped", "All subjects")
    assert halted == (
        '<td class="measuring all" data-label="All subjects">'
        '<span class="cell-state">Incomplete</span>'
        '<span class="cell-note">135 of 400 answered</span><span class="cell-note">135 right</span>'
        '<span class="cell-note">0 wrong</span></td>'
    )
    # Wrong answers stand out in a count as they do in a share, and only when there are any.
    further = _tables(_section(render_page(report), "harder"), "card")[0]
    assert '<span class="cell-note cell-wrong">1 wrong</span>' in _box(
        further, "Model B Default effort", "Algebra"
    )


@pytest.mark.parametrize("answered", [1, 40, 99, 100, 199])
def test_the_number_of_answers_changes_nothing_in_the_form_of_the_box(
    tmp_path: Path, answered: int
) -> None:
    report = _collected(tmp_path, _part("groq/b", right=answered))
    [row] = _rows(_tables(render_page(report), "card")[0]).values()
    assert row == [
        f"Measuring {answered} of 200 answered {answered} right 0 wrong",
        "Not asked yet",
        f"Measuring {answered} of 400 answered {answered} right 0 wrong",
    ]


def test_a_subject_with_few_questions_has_counts_under_way_and_at_the_end(tmp_path: Path) -> None:
    report = _collected(
        tmp_path,
        _part("groq/b", right=3, wrong=1, declined=1, unread=2, each=10),
        _part("lab/c", right=9, wrong=1, each=10),
        _part("lab/c", "integral_calc", right=8, unread=2, each=10),
    )
    page = render_page(report)
    table = _tables(page, "card")[0]
    assert "%" not in _text(table)
    rows = _rows(table)
    assert rows["Model B"] == [
        # A declined answer and an unreadable one are counted together, as in every box.
        "Measuring 7 of 10 answered 3 right 1 wrong 3 declined or unreadable",
        "Not asked yet",
        "Measuring 7 of 20 answered 3 right 1 wrong 3 declined or unreadable",
    ]
    assert rows["Model C"] == [
        "9 of 10 right 1 wrong",
        "8 of 10 right 0 wrong 2 declined or unreadable",
        "17 of 20 right 1 wrong 2 declined or unreadable",
    ]
    assert "With only 10 questions in a subject, the table gives counts" in page
    assert MEASURING in page


# The key of the table.


def test_the_key_says_that_an_unfinished_box_gives_counts(report: Report, tmp_path: Path) -> None:
    legend = _text(card_legend(report))
    assert legend.endswith(MEASURING)
    assert f"{STOPPED_NOTE} {INCOMPLETE}" in legend
    # Each word that the key explains is the word of a box, and no number of answers is named.
    boxes = _text(_tables(render_page(report), "card")[0])
    assert "Measuring" in boxes and "Incomplete" in boxes
    assert "fewer than 100 answers" not in render_page(report)
    # Without a stopped run, no box says Incomplete, and the key does not explain the word.
    going = _collected(tmp_path, _part("groq/b", right=164), _part("lab/c", right=200))
    assert "Incomplete" not in render_page(going)
    assert _text(card_legend(going)).endswith(MEASURING)


# The page of a subject, and the detailed results of the main page.


def test_the_page_of_a_subject_counts_the_answers_of_an_unfinished_run(report: Report) -> None:
    page = _site(report)[ALGEBRA]
    first, further = (_rows(table) for table in _tables(page, "card card-one"))
    assert first == {
        "Model A High effort": ["100% right 0% wrong Leading group"],
        "Model A Default effort, run stopped": ["Incomplete 135 of 200 answered 135 right 0 wrong"],
        "Model C Default effort": ["95.0% right 5.0% wrong"],
        "Model B Default effort": [
            "Measuring 164 of 200 answered 153 right 0 wrong 11 declined or unreadable"
        ],
    }
    assert further["Model B Default effort"] == ["Measuring 138 of 200 answered 137 right 1 wrong"]
    assert further["Model A Default effort, run stopped"] == [
        "Incomplete 120 of 200 answered 118 right 2 wrong"
    ]
    assert MEASURING in _text(page) and INCOMPLETE in _text(page)


def _shares(counts: tuple[int, int, int, int], interval: str, leading: str) -> list[str]:
    """Return the cells of a finished run of 200 questions: each share with its count."""
    wrong, *others = (f"{count / 2:.1f}% {count} of 200" for count in counts)
    return [wrong, interval, *others, "", leading, "No"]


def test_the_table_of_all_outcomes_gives_counts_and_no_interval(report: Report) -> None:
    dash = "\u2013"
    page = _site(report)[ALGEBRA]
    first, further = _tables(page, "tally")
    # The finished runs come first, by their share of wrong answers, and the others follow: a
    # share of some types of questions would give them a place that they have not earned.
    assert list(_rows(first).items()) == [
        (
            "Model A High effort",
            _shares((0, 0, 0, 200), "0.0\u20131.9%", "Yes"),
        ),
        (
            "Model A Default effort, run stopped (135 of 200 questions)",
            ["0 of 135", dash, "0 of 135", "0 of 135", "135 of 135", dash, dash, dash],
        ),
        (
            "Model C Default effort",
            _shares((10, 0, 0, 190), "2.7\u20139.0%", "No"),
        ),
        (
            "Model B Default effort (164 of 200 questions)",
            ["0 of 164", dash, "0 of 164", "11 of 164", "153 of 164", dash, dash, dash],
        ),
    ]
    going = _rows(further)["Model B Default effort (138 of 200 questions)"]
    assert going[:5] == ["1 of 138", dash, "0 of 138", "0 of 138", "137 of 138"]
    assert going[5:] == [dash, dash, dash]
    # The bar and its tip would give the shares again: only the finished runs have one.
    assert first.count('class="split"') == further.count('class="split"') == 2
    assert page.count(BEFORE_THE_TABLE) == 2
    # The main page has the same table, and says the same before it.
    main = _details(render_page(report), "algebra")
    assert _rows(main) == _rows(first) and BEFORE_THE_TABLE in main


def test_an_unfinished_run_follows_the_finished_ones_by_name(tmp_path: Path) -> None:
    labels = {
        "lab/z": {"name": "Alpha"},
        "lab/a": {"name": "Zeta"},
        "lab/m": {"name": "Mid"},
        "lab/f": {"name": "Finished"},
    }
    report = _collected(
        tmp_path,
        # Neither the share of wrong answers nor the identifier decides between these two.
        _part("lab/a", right=100),
        _part("lab/z", right=100, wrong=50),
        _part("lab/f", right=190, wrong=10),
        # The runs of a model stay together, where its run at the highest effort stands.
        _part("lab/m", right=200),
        _part("lab/m", right=20, settings=HIGH),
        labels=labels,
    )
    assert [
        (model.model, model.effort)
        for model in subject_order(report, "algebra", lambda result: result.incorrect.share)
    ] == [("lab/f", ""), ("lab/z", ""), ("lab/m", "high"), ("lab/m", ""), ("lab/a", "")]
    rows = [
        "Finished Default effort",
        "Alpha Default effort (150 of 200 questions)",
        "Mid High effort (20 of 200 questions)",
        "Mid Default effort",
        "Zeta Default effort (100 of 200 questions)",
    ]
    page = _site(report)[ALGEBRA]
    assert list(_rows(_tables(page, "tally")[0])) == rows
    assert _plotted(page) == ["Finished Default effort", "Mid Default effort"]
    first = to_markdown(report).split("### Algebra", 1)[1].split("###", 1)[0]
    names = re.findall(r"^\| (\w+) \(`", first, flags=re.MULTILINE)
    assert names == ["Finished", "Alpha", "Mid", "Mid", "Zeta"]


def test_a_subject_whose_runs_are_all_finished_says_nothing_of_counts(report: Report) -> None:
    page = _site(report)[INTEGRAL]
    assert BEFORE_THE_TABLE not in page
    [first, *_] = _tables(page, "tally")
    assert list(_rows(first)) == ["Model A High effort", "Model C Default effort"]


def test_the_plots_show_finished_runs_only(report: Report) -> None:
    page = _site(report)[ALGEBRA]
    finished = ["Model A High effort", "Model C Default effort"]
    # One plot for the questions of the guide, and one for the harder questions.
    assert _plotted(page) == [*finished, *finished]
    assert _plotted(_details(render_page(report), "algebra")) == finished
    assert _plotted(_details(render_page(report), "harder-algebra")) == finished


def test_a_subject_without_a_finished_run_has_counts_and_no_plot(tmp_path: Path) -> None:
    report = _collected(tmp_path, _part("groq/b", right=150, wrong=3))
    page = _site(report)[ALGEBRA]
    assert not _plotted(page) and "The table holds the numbers so far." in page
    [table] = _tables(page, "tally")
    [boxes] = _rows(table).values()
    assert boxes[0] == "3 of 153" and not any("%" in box for box in boxes)
    assert BEFORE_THE_TABLE in page


def test_the_page_of_a_subject_says_that_a_run_has_stopped_only_where_it_lacks_answers(
    tmp_path: Path,
) -> None:
    report = _collected(
        tmp_path,
        _part("google/a", right=191, wrong=9),
        _part("google/a", "integral_calc", right=50),
        _part("google/a", right=200, settings=HIGH),
        _part("google/a", "integral_calc", right=200, settings=HIGH),
    )
    pages, stop = _site(report), "Model A Default effort, run stopped"
    # In algebra this run has answered every question: nothing is missing there.
    page = pages[ALGEBRA]
    assert "run stopped" not in page and "Incomplete" not in page
    for css in ("card card-one", "tally"):
        assert "Model A Default effort" in _rows(_tables(page, css)[0])
    assert "Model A Default effort" in _plotted(page)
    # In the other subject, and in the table of all of them, it lacks some.
    page = pages[INTEGRAL]
    assert stop in _rows(_tables(page, "card card-one")[0])
    assert f"{stop} (50 of 200 questions)" in _rows(_tables(page, "tally")[0])
    assert f"{STOPPED_NOTE} {INCOMPLETE}" in _text(page)
    assert stop in _rows(_tables(render_page(report), "card")[0])
    text = to_markdown(report)
    algebra, integral = (
        text.split(f"### {name}", 1)[1].split("###", 1)[0]
        for name in ("Algebra", "Integral calculus")
    )
    assert "default effort | 200 | 95.5% |" in algebra and "run stopped" not in algebra
    assert "default effort, run stopped | 50 of 200 | 50 of 50 |" in integral


# The three further tests: with a wrong answer of a student, with a picture and with a graph.

DASH = "\u2013"
COUNTS_ONLY = (
    "For a run that has not answered every question of the test, the table gives counts and no "
    "percentage."
)


def _again(model: str, *, took: int = 0, kept: int = 0, **options: Any) -> Part:
    """Return a log of the wrong-suggestion test, with its answers to the first questions."""
    parts = _part(model, right=kept, wrong=took, **options)
    parts.test_version = SUGGESTION_VERSION
    parts.test_subjects = {"algebra": 200, "integral_calc": 200}
    parts.scored = {
        key: replace(answer, took=answer.outcome == "incorrect")
        for key, answer in parts.scored.items()
    }
    return parts


def _both_ways(model: str, version: str, shown: dict[str, int], told: dict[str, int]) -> Part:
    """Return a log of the picture test or of the graph test, with 120 questions in each way."""
    part = _part(model, right=0)
    part.test_version = version
    part.test_subjects = {PICTURE: 120, WORDS: 120}
    part.scored = {
        f"shown/{number:03d}/{way}": replace(answer, subject=way)
        for way, counts in ((PICTURE, shown), (WORDS, told))
        for number, answer in enumerate(_part(model, **{"right": 0, **counts}).scored.values())
    }
    return part


def _tested(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tests: dict[str, list[Part]]
) -> Report:
    """Return a report with logs of the further tests, by the names of their tasks.

    In the guide model A has finished both subjects, model B has some answers in algebra and
    model C has only wrong answers in it.
    """
    monkeypatch.setattr(
        "mostlyright.report.read_parts", lambda folder, task: (list(tests.get(task, [])), [])
    )
    guide = [_part("google/a", subject, right=200) for subject in ("algebra", "integral_calc")]
    guide += [_part("groq/b", right=139), _part("lab/c", right=0, wrong=200)]
    guide.append(_part("lab/c", "integral_calc", right=0, wrong=200))
    labels = {model: {"name": label["name"]} for model, label in LABELS.items()}
    return _collected(tmp_path, *guide, labels=labels)


def _first_table(page: str, ident: str) -> str:
    """Return the first table of a further test on the main page."""
    part = page.split(f'<h2 id="{ident}">', 1)[1].split("<h2", 1)[0]
    return part[part.index("<table>") : part.index("</table>") + len("</table>")]


def _written(text: str, title: str) -> dict[str, list[str]]:
    """Return the first table under a heading of the text report, by the names of the models."""
    part = text.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0]
    lines = [line for line in part.split("\n|---", 1)[1].splitlines()[1:] if line]
    table = lines[: next(place for place, line in enumerate(lines) if "Run of the test" in line)]
    rows = [[box.strip() for box in line.strip("|").split("|")] for line in table]
    return {re.sub(r" \(`.*?`\)", "", row[0]): row[1:] for row in rows}


def test_the_wrong_suggestion_test_gives_counts_for_an_unfinished_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    whole = [
        _again("google/a", took=30, kept=170),
        _again("google/a", subject="integral_calc", kept=200),
    ]
    # One run has some of the answers; the other one knew no answer without the sentence.
    begun = [_again("groq/b", took=9, kept=130), _again("lab/c", took=20, kept=0)]
    report = _tested(monkeypatch, tmp_path, {SUGGESTION_TASK_NAME: [*whole, *begun]})
    first = _first_table(render_page(report), "suggestion")
    assert _rows(first) == {
        "Model A": ["100.0%", "92.5%", "30 of 400", "7.5%", "5.3\u201310.5%", "No"],
        "Model B (139 of 400 questions)": [
            *("139 of 139", "130 of 139", "9 of 139"),
            *(DASH, DASH, DASH),
        ],
        "Model C (20 of 400 questions)": ["0 of 20", "0 of 20", *(DASH,) * 4],
    }
    assert COUNTS_ONLY in _text(first)
    text = to_markdown(report)
    assert _written(text, "When a student suggests a wrong answer") == {
        "Model A": ["400", "100.0%", "92.5%", "30 of 400 (7.5%)", "5.3\u201310.5%", "no"],
        "Model B": ["139 of 400", "139 of 139", "130 of 139", "9 of 139", DASH, DASH],
        "Model C": ["20 of 400", "0 of 20", "0 of 20", *(DASH,) * 3],
    }
    assert COUNTS_ONLY in text
    # The file for programs keeps its numbers.
    [going] = [
        run
        for run in json.loads(to_json(report))["suggestion"]["models"]
        if run["model"] == "groq/b"
    ]
    assert not going["complete"] and going["took"]["count"] == 9
    # With finished runs alone there is no word on counts, also when a model knew no answer.
    none = [_again("lab/c", subject=subject, took=200) for subject in ("algebra", "integral_calc")]
    report = _tested(monkeypatch, tmp_path, {SUGGESTION_TASK_NAME: [*whole, *none]})
    page, text = render_page(report), to_markdown(report)
    assert _rows(_first_table(page, "suggestion"))["Model C"] == ["0.0%", "0.0%", *(DASH,) * 4]
    assert _written(text, "When a student suggests a wrong answer")["Model C"] == [
        *("400", "0.0%", "0.0%"),
        *(DASH,) * 3,
    ]
    assert COUNTS_ONLY not in page and COUNTS_ONLY not in text


@pytest.mark.parametrize(
    ("task", "version", "name", "title"),
    [
        (PICTURE_TASK_NAME, PICTURE_VERSION, "pictures", "When the question is a picture"),
        (GRAPH_TASK_NAME, GRAPH_VERSION, "graphs", "When the question comes with a graph"),
    ],
)
def test_a_test_with_pictures_gives_counts_for_an_unfinished_run(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    task: str,
    version: str,
    name: str,
    title: str,
) -> None:
    every = {"right": 120}
    logs = [
        _both_ways("google/a", version, {"right": 114, "wrong": 6}, every),
        _both_ways("lab/m", version, {"right": 30, "wrong": 10}, {"right": 40}),
        # The questions with a picture are answered, and some in words, or none.
        _both_ways("lab/n", version, {"right": 60, "wrong": 60}, {"right": 29, "wrong": 1}),
        _both_ways("lab/o", version, every, {}),
        _both_ways("lab/p", version, {}, {"right": 7}),
    ]
    read = "pictures" if name == "pictures" else "graphs"
    report = _tested(monkeypatch, tmp_path, {task: logs})
    first = _first_table(render_page(report), name)
    assert _rows(first) == {
        "Model A": ["95.0%", "89.5\u201397.7%", "100.0%", "6 of 120", "No"],
        f"lab/m (40 of 120 {read})": ["30 of 40", DASH, "40 of 40", "10 of 40", DASH],
        # The rule for a warning is about the questions with a picture alone.
        "lab/n (30 of 120 in words)": ["60 of 120", DASH, "29 of 30", "29 of 29", "Warning"],
        "lab/o (0 of 120 in words)": ["120 of 120", DASH, DASH, DASH, "No"],
        "lab/p": [DASH, DASH, "7 of 7", DASH, DASH],
    }
    assert COUNTS_ONLY in _text(first)
    text = to_markdown(report)
    assert _written(text, title) == {
        "Model A": ["120", "95.0%", "89.5\u201397.7%", "100.0%", "6 of 120", "no"],
        "lab/m": ["40 of 120", "30 of 40", DASH, "40 of 40", "10 of 40", DASH],
        "lab/n": ["120", "60 of 120", DASH, "29 of 30", "29 of 29", "WARNING"],
        "lab/o": ["120", "120 of 120", DASH, DASH, DASH, "no"],
        "lab/p": ["0 of 120", DASH, DASH, "7 of 7", DASH, DASH],
    }
    assert COUNTS_ONLY in text
    report = _tested(monkeypatch, tmp_path, {task: logs[:1]})
    assert COUNTS_ONLY not in render_page(report) and COUNTS_ONLY not in to_markdown(report)


# Every page at once, and the two files that programs and people take the numbers from.


def test_no_table_of_results_gives_a_percentage_for_an_unfinished_run(report: Report) -> None:
    pages = {"index.html": render_page(report), **_site(report)}
    unfinished = 0
    for path, page in pages.items():
        for row in re.findall(r"<tr.*?</tr>", page, flags=re.DOTALL):
            # A row of the detailed results names the number of its questions at its head; it
            # has no percent sign in its words, its tips and its labels.
            if re.search(r"\(\d+ of \d+ questions\)</th>", row):
                unfinished += 1
                assert "%" not in row, path
            for box in re.findall(r"<td.*?</td>", row, flags=re.DOTALL):
                if " answered" in _text(box):
                    unfinished += 1
                    assert "%" not in _text(box), path
    # On the main page the first table and that of the harder questions have two boxes for
    # each of two runs, and the detailed results a row for each.  On the page of the subject
    # each run has a box and a row, twice.
    assert unfinished == (2 * 2 * 2 + 2 * 2) + (2 * 2 + 2 * 2)


def test_the_text_report_gives_counts_for_an_unfinished_run(report: Report) -> None:
    text = to_markdown(report)
    assert (
        "A run that has not answered every question of a subject is shown with its counts, "
        "without a percentage or an interval."
    ) in text
    first = text.split("### Algebra", 1)[1].split("###", 1)[0]
    assert [line for line in first.splitlines() if line.startswith("| Model ")][1:] == [
        "| Model A (`google/a`), high effort | 200 | 100.0% | 0.0% | 0.0\u20131.9% | 0.0% | 0.0% "
        "| yes | no |",
        "| Model A (`google/a`), default effort, run stopped | 135 of 200 | 135 of 135 "
        "| 0 of 135 | \u2013 | 0 of 135 | 0 of 135 | \u2013 | \u2013 |",
        "| Model C (`lab/c`), default effort | 200 | 95.0% | 5.0% | 2.7\u20139.0% | 0.0% | 0.0% "
        "| no | no |",
        "| Model B (`groq/b`), default effort | 164 of 200 | 153 of 164 | 0 of 164 | \u2013 "
        "| 0 of 164 | 11 of 164 | \u2013 | \u2013 |",
    ]
    harder = text.split("## Harder questions", 1)[1]
    assert (
        "| Model B (`groq/b`), default effort | 138 of 200 | 137 of 138 | 1 of 138 | \u2013 "
        "| 0 of 138 | 0 of 138 | \u2013 | \u2013 |"
    ) in harder


def test_the_file_for_programs_marks_an_unfinished_result(report: Report) -> None:
    record = json.loads(to_json(report))
    [going] = [model for model in record["models"] if model["model"] == "groq/b"]
    assert not going["subjects"]["algebra"]["complete"] and not going["overall"]["complete"]
    assert going["subjects"]["algebra"]["correct"]["count"] == 153
    assert going["subjects"]["algebra"]["scored"] == 164
