"""The page of a subject: the answers that were not right, by type of question and by run.

The counts by type are in the report; the page shows only the types that have such an answer.
"""

from __future__ import annotations

import re
from dataclasses import replace
from html import unescape
from pathlib import Path

import pytest

from mostlyright import site as site_module
from mostlyright.page import Site
from mostlyright.report import Part, Report
from mostlyright.site import render_site

from .test_found import HIGH, _report, _run

INTRO = (
    "The answers that were not right, by type of question. The last number is how many questions "
    "of that type the run has answered."
)


def _typed(parts: list[Part], template: str, first: int) -> list[Part]:
    """Return the logs of a run whose first algebra questions are of another type."""
    for part in parts:
        part.scored = {
            key: replace(answer, template=template if number < first else "linear_system")
            for number, (key, answer) in enumerate(part.scored.items())
        }
    return parts


@pytest.fixture
def report(tmp_path: Path) -> Report:
    """Three runs: one with wrong answers of two types, one that goes on, one without any."""
    roots = "root_symmetric_function"
    return _report(
        tmp_path,
        _typed(_run("google/a", algebra=7), roots, 5),
        _typed(_run("google/a", HIGH, day=22), roots, 5),
        _typed(_run("groq/b", algebra=1, declined=1, unreadable=2, answered=30), roots, 10),
    )


def _listed(report: Report, key: str = "algebra") -> str:
    return site_module._not_right_by_type(report, key)


def _items(html: str) -> list[str]:
    found = re.findall(r"<(?:p|li)[^>]*>(.*?)</(?:p|li)>", html)
    return [unescape(re.sub(r"<[^>]+>", "", item)) for item in found]


def test_only_the_types_with_such_an_answer_are_listed_with_their_runs(report: Report) -> None:
    assert _items(_listed(report)) == [
        INTRO,
        # In the order of the types of the subject, not in that of the counts, of the letters or
        # of the answers: the first answers of each run are to the second of these types.
        "Systems of linear equations: Model A at its default effort (Minimal), 2 wrong of 115.",
        "Roots of polynomials: Model A at its default effort (Minimal), 5 wrong of 5; Model B, "
        "1 wrong, 1 declined and 2 unreadable of 10.",
    ]


def test_a_simulated_run_among_real_ones_is_marked(report: Report) -> None:
    runs = [replace(run, simulated=run.model == "google/a") for run in report.models]
    [_, equations, roots] = _items(_listed(replace(report, simulated="some", models=runs)))
    marked = "Model A at its default effort (Minimal) (simulated)"
    assert equations == f"Systems of linear equations: {marked}, 2 wrong of 115."
    assert roots == (
        f"Roots of polynomials: {marked}, 5 wrong of 5; Model B, 1 wrong, 1 declined and "
        "2 unreadable of 10."
    )


def test_nothing_is_said_when_every_answer_was_right(tmp_path: Path, report: Report) -> None:
    clean = _report(tmp_path, _typed(_run("groq/b"), "determinant", 5))
    assert not _listed(clean)
    # A subject that no model has begun.
    assert not _listed(report, "sequences_series")


def test_questions_without_a_known_type_are_left_out(tmp_path: Path) -> None:
    """The questions of a question file have no type that a reader could name."""
    report = _report(tmp_path, _run("groq/b", algebra=3))
    assert report.models[0].subjects["algebra"].incorrect.count == 3
    assert not _listed(report)


def test_the_list_stands_with_the_counts_of_its_subject(report: Report) -> None:
    page = render_site(report, None, site=Site())["subjects/algebra/index.html"]
    counts = page.split('id="counts"')[1].split('<section class="part')[0]
    assert counts.count('<p class="by-type">') == page.count('<p class="by-type">') == 1


def test_the_names_of_models_are_escaped(tmp_path: Path) -> None:
    parts = _typed(_run("groq/b", algebra=1), "determinant", 5)
    named = _report(tmp_path, parts, labels={"groq/b": {"name": "<b>B</b>"}})
    found = _listed(named)
    assert "&lt;b&gt;B&lt;/b&gt;, 1 wrong of 5" in found and "<b>" not in found
