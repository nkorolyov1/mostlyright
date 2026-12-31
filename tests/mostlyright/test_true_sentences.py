"""Sentences that a report works out: each must be true in every state of the data.

A table says when it does not tell its models apart, a set of questions says how many of the
models of the guide have answered it, each set has the time of its own latest answers, and a
reply that was cut off is shown with the room that the guide gave it.  The states are made of
logs of invented models, so that each of them can be reached.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from mostlyright.daily import Daily, Reply, build_daily
from mostlyright.page import Site, answer_marks, latest_answers, render_page, runs_parts
from mostlyright.questions import GEOMETRY_GENERATOR_VERSION
from mostlyright.registry import RegistryError, parse_registry
from mostlyright.report import (
    Condition,
    GraphReport,
    Part,
    PictureReport,
    ReadersReport,
    ReadersRun,
    Report,
    collect,
    suggestion_rules_record,
    to_json,
    to_markdown,
)
from mostlyright.rules import DEFAULT_RULES, decide_warning
from mostlyright.site import render_site
from mostlyright.stats import mcnemar_exact

from .test_unfinished_runs import GUIDE, HARDER, HIGH, _part, _rows, _section, _tables, _text

GEOMETRY = Condition("geometry-2027", "3" * 64, GEOMETRY_GENERATOR_VERSION, "1", "0.2", True)
PLANE, SOLID = "plane_geometry", "solid_geometry"
BOTH = ("algebra", "integral_calc")
#: The first two models are asked with a subscription, the third one is not.
LABELS: dict[str, dict[str, Any]] = {
    "google/a": {"name": "Model A", "cost": "plan", "asks": {}},
    "groq/b": {"name": "Model B", "cost": "plan", "asks": {}},
    "lab/c": {"name": "Model C", "cost": "free", "asks": {}},
}
ALGEBRA = "subjects/algebra/index.html"
LIMIT = "as far as an exact paired test on the same questions can tell"
#: The sentences of the note under the table of a subject, here one of 200 questions.
EITHER = (
    "the guide’s test does not show either of them to be worse than the other on these questions."
)
ANY = "the guide’s test does not show any of them to be worse than the best one on these questions."
COUNTED = " In this test a declined or an unreadable answer counts as not right."
SURE = (
    " Without a wrong answer on 200 questions, the 95% interval of the share of wrong answers is "
    "0.0–1.9%."
)
BETTER = "; the table does not show which of these models is better."
REACH = f" Exercises like these were within reach of the models in the leading group{BETTER}"
LAST = " This describes these models on these questions, not every use of a model."


def _report(
    tmp_path: Path, *parts: Part, labels: dict[str, dict[str, Any]] | None = None
) -> Report:
    return collect(
        tmp_path,
        parts=(list(parts), []),
        labels=LABELS if labels is None else labels,
        harder=HARDER.edition,
        geometry=GEOMETRY.edition,
    )


def _site(report: Report, daily: Daily | None = None) -> dict[str, str]:
    """Return the pages of the site of a report, the main page among them."""
    main = render_page(report, daily=daily, site=Site())
    return {"index.html": main, **render_site(report, daily, site=Site())}


def _whole(model: str, **options: Any) -> list[Part]:
    """Return the logs of a model that is right on every question of the two subjects."""
    right = options.get("each", 200)
    return [_part(model, subject, right=right, **options) for subject in BOTH]


def _geometry(model: str, subject: str, right: int = 200, **options: Any) -> Part:
    """Return a log of the geometry questions, which have two subjects of their own."""
    part = _part(model, subject, right=right, condition=GEOMETRY, **options)
    part.edition_subjects = {PLANE: 200, SOLID: 200}
    return part


# What a table does not show.


def _notes(html: str) -> list[str]:
    """Return the notes that stand right under a table of results."""
    return [
        _text(note)
        for note in re.findall(r'</table></div><p class="found-note">(.*?)</p>', html, re.DOTALL)
    ]


def _note(tmp_path: Path, *parts: Part, page: str = ALGEBRA) -> str:
    """Return the note under the one table of the page of a subject."""
    [note] = _notes(_site(_report(tmp_path, *parts, labels={}))[page])
    return note


THREE = "to be worse than the best of them on these questions."


@pytest.mark.parametrize(
    ("answers", "words"),
    [
        # Every finished run is in the leading group, with a wrong answer or without one.
        (
            [{"right": 200}, {"right": 200}],
            f"Both models with an answer to every question are in the leading group: {EITHER}"
            f"{SURE}{REACH}{LAST}",
        ),
        (
            [{"right": 200}, {"right": 198, "declined": 2}, {"right": 195, "unread": 5}],
            "All three models with an answer to every question are in the leading group: "
            f"{ANY}{COUNTED}{SURE}{REACH}{LAST}",
        ),
        # A run that goes on is not counted, right or wrong.
        (
            [{"right": 200}, {"right": 200}, {"right": 150}, {"right": 120, "wrong": 30}],
            f"Both models with an answer to every question are in the leading group: {EITHER}"
            f"{SURE}{REACH}{LAST}",
        ),
        # A model with one wrong answer is not told apart from those without one.
        (
            [{"right": 200}, {"right": 200}, {"right": 200}, {"right": 199, "wrong": 1}],
            f"All four models with an answer to every question are in the leading group: {ANY}"
            f"{SURE}{REACH}{LAST}",
        ),
        (
            [{"right": 200}, {"right": 200}, {"right": 199, "wrong": 1}],
            f"All three models with an answer to every question are in the leading group: {ANY}"
            f"{SURE}{REACH}{LAST}",
        ),
        # Nor is one with six unreadable answers, where several are compared.
        (
            [{"right": 200}, {"right": 200}, {"right": 200}, {"right": 194, "unread": 6}],
            f"All four models with an answer to every question are in the leading group: {ANY}"
            f"{COUNTED}{SURE}{REACH}{LAST}",
        ),
        (
            [{"right": 200}] * 6 + [{"right": 194, "unread": 6}, {"right": 199, "wrong": 1}],
            f"All eight models with an answer to every question are in the leading group: {ANY}"
            f"{COUNTED}{SURE}{REACH}{LAST}",
        ),
        # What is outside the group has its name and its count, up to three models.
        (
            [{"right": 200}] * 10 + [{"right": 170, "wrong": 30}],
            "Of the 11 models with an answer to every question, 10 are in the leading group: the "
            f"guide’s test does not show any of these 10 {THREE} Outside it is lab/10, which gave "
            f"30 wrong answers.{SURE}{REACH}{LAST}",
        ),
        (
            [{"right": 200}, {"right": 150, "wrong": 50}],
            "Of the two models with an answer to every question, only lab/00 is in the leading "
            f"group. Outside it is lab/01, which gave 50 wrong answers.{SURE}{LAST}",
        ),
        (
            [{"right": 200}, {"right": 189, "declined": 11}],
            "Of the two models with an answer to every question, only lab/00 is in the leading "
            "group. In the test of the leading group a declined or an unreadable answer counts as "
            f"not right. Outside it is lab/01, which declined 11 questions.{SURE}{LAST}",
        ),
        (
            [{"right": 200}, *[{"right": 150, "wrong": 50}] * 4],
            "Of the five models with an answer to every question, only lab/00 is in the leading "
            f"group. Four models are outside it.{SURE}{LAST}",
        ),
        # The exercises were within reach when each model of the group was right on 95% of them.
        (
            [{"right": 194, "declined": 6}, {"right": 190, "unread": 10}],
            f"Both models with an answer to every question are in the leading group: {EITHER}"
            f"{COUNTED}{SURE}{REACH}{LAST}",
        ),
        (
            [{"right": 190, "wrong": 10}, {"right": 190, "wrong": 10}],
            f"Both models with an answer to every question are in the leading group: {EITHER}"
            f"{REACH}{LAST}",
        ),
        (
            [{"right": 189, "wrong": 11}, {"right": 190, "wrong": 10}],
            f"Both models with an answer to every question are in the leading group: {EITHER}"
            f"{LAST}",
        ),
        (
            [{"right": 0, "wrong": 200}, {"right": 0, "wrong": 200}],
            f"Both models with an answer to every question are in the leading group: {EITHER}"
            f"{LAST}",
        ),
        # Too many unreadable answers: such a model has no place in the group or outside it.
        (
            [{"right": 200}, {"right": 200}, {"right": 189, "unread": 11}],
            "Of the three models with an answer to every question, two are in the leading group: "
            f"{EITHER} lab/02 (11 of 200) gave too many unreadable answers to be compared."
            f"{SURE}{REACH}{LAST}",
        ),
        (
            [{"right": 199, "wrong": 1}, {"right": 188, "wrong": 1, "unread": 11}],
            "lab/01 (11 of 200) gave too many unreadable answers to be compared, so no leading "
            f"group is marked.{LAST}",
        ),
        (
            [{"right": 180, "unread": 20}] * 2,
            "lab/00 (20 of 200) and lab/01 (20 of 200) gave too many unreadable answers to be "
            f"compared, so no leading group is marked.{SURE}{LAST}",
        ),
        (
            [{"right": 200}, *[{"right": 180, "unread": 20}] * 4],
            "Four of the five models with an answer to every question gave too many unreadable "
            f"answers to be compared, so no leading group is marked.{SURE}{LAST}",
        ),
        (
            [{"right": 180, "unread": 20}] * 4,
            "All four models with an answer to every question gave too many unreadable answers to "
            f"be compared, so no leading group is marked.{SURE}{LAST}",
        ),
        # A model alone is no group.
        ([{"right": 200}], f"{SURE[1:]}{LAST.replace('these models', 'this model')}"),
    ],
)
def test_a_table_says_when_it_does_not_tell_its_runs_apart(
    tmp_path: Path, answers: list[dict[str, int]], words: str
) -> None:
    parts = [_part(f"lab/{number:02d}", **counts) for number, counts in enumerate(answers)]
    assert _note(tmp_path, *parts) == words


def test_a_table_without_a_finished_run_has_no_note(tmp_path: Path) -> None:
    parts = [_part("lab/00", right=199), _part("lab/01", right=199)]
    assert _notes(_site(_report(tmp_path, *parts, labels={}))[ALGEBRA]) == []


SMALL = "models that have answered every question got"
NEAR = f" Exercises like these were within reach of these models{BETTER}"


@pytest.mark.parametrize(
    ("each", "answers", "words"),
    [
        # One answer in twenty may be not right; the leading group needs 100 questions.
        (
            99,
            {"right": 95, "wrong": 4},
            f"The four {SMALL} at least 95 of 99 right each: so small a difference does not tell "
            f"them apart.{NEAR}",
        ),
        (99, {"right": 94, "wrong": 5}, ""),
        (
            40,
            {"right": 38, "declined": 2},
            f"The four {SMALL} at least 38 of 40 right each: so small a difference does not tell "
            f"them apart.{NEAR}",
        ),
        (40, {"right": 37, "declined": 3}, ""),
        (
            39,
            {"right": 38, "unread": 1},
            f"The four {SMALL} at least 38 of 39 right each: so small a difference does not tell "
            f"them apart.{NEAR}",
        ),
        (39, {"right": 37, "declined": 2}, ""),
        (19, {"right": 18, "unread": 1}, ""),
        (
            19,
            {"right": 19},
            f"All four {SMALL} each one right, so this table does not tell them apart.{NEAR}",
        ),
    ],
)
def test_a_small_table_counts_fewer_answers_without_a_result(
    tmp_path: Path, each: int, answers: dict[str, int], words: str
) -> None:
    models = [_part(f"lab/{number}", right=each, each=each) for number in range(3)]
    note = _note(tmp_path, *models, _part("lab/9", each=each, **answers))
    assert note == f"{words}{LAST}".strip()


@pytest.mark.parametrize(("missed", "told"), [(5, True), (6, False)])
def test_a_table_of_small_subjects_never_counts_more_answers_than_the_test_needs(
    tmp_path: Path, missed: int, told: bool
) -> None:
    # Two subjects of 60 questions: one in twenty would be six answers of the 120.
    first = [_part("google/a", subject, right=60, each=60) for subject in BOTH]
    second = [
        _part("groq/b", right=60 - missed, wrong=missed, each=60),
        _part("groq/b", "integral_calc", right=60, each=60),
    ]
    main = render_page(_report(tmp_path, *first, *second, labels={}))
    words = (
        f"The two {SMALL} at least 115 of 120 right each: so small a difference does not tell "
        f"them apart.{NEAR}"
    )
    assert _notes(main) == ([words] if told else [])


def test_each_table_counts_its_own_finished_runs(tmp_path: Path) -> None:
    report = _report(
        tmp_path,
        *_whole("google/a"),
        *_whole("groq/b"),
        _part("lab/c", right=200),
        _part("lab/c", "integral_calc", right=10),
        *_whole("google/a", condition=HARDER),
        _part("groq/b", right=199, wrong=1, condition=HARDER),
        _geometry("google/a", PLANE),
        _geometry("groq/b", PLANE),
    )
    main = render_page(report)
    # The table of every subject at the top explains the group; the tables below it do not.
    assert _notes(main[: main.index('id="harder"')]) == [
        "All models that have answered every question of a subject are in its leading group. The "
        "guide’s test does not show any model of the group to be worse than the best one in the "
        "subject. Exercises like these were within reach of the models in a leading group"
        f"{BETTER}"
    ]
    # In each of the two sets the second subject has no group: one model or none has finished it.
    some = (
        "Where a subject has a leading group, all models that have answered every question of it "
        "are in the group."
    )
    assert _notes(_section(main, "harder")) == [some] == _notes(_section(main, "geometry"))
    pages = _site(report)
    both = "Both models with an answer to every question are in the leading group"
    two = f"{both}: {EITHER}{SURE}{REACH}{LAST}"
    assert _notes(pages[ALGEBRA]) == [
        two.replace("Both models", "All three models").replace(EITHER, ANY),
        # The harder questions of the subject, further down the page.
        f"{both}.",
    ]
    assert _notes(pages["subjects/integral_calc/index.html"]) == [two]
    assert _notes(pages["subjects/plane_geometry/index.html"]) == [two]
    assert _notes(pages["subjects/solid_geometry/index.html"]) == []


def test_a_page_says_once_how_a_declined_answer_counts(tmp_path: Path) -> None:
    clean = [*_whole("google/a"), *_whole("groq/b")]
    harder = [
        _part("google/a", right=200, condition=HARDER),
        _part("groq/b", right=198, declined=2, condition=HARDER),
    ]
    declined = [*_whole("google/a"), _part("groq/b", right=199, unread=1)]
    after_the_group = "In the test of the leading group a declined or an unreadable answer counts"
    for parts, words, places in (
        # Without such an answer in the first table, the second one says it.
        ([*clean, *harder], after_the_group, [False, True]),
        (
            [*declined, *harder],
            "In this test a declined or an unreadable answer counts",
            [True, False],
        ),
        (clean, "a declined or an unreadable answer", [False]),
    ):
        pages = _site(_report(tmp_path, *parts))
        for path in ("index.html", ALGEBRA):
            assert [words in note for note in _notes(pages[path])] == places, path
            assert sum("a declined or an" in note for note in _notes(pages[path])) == any(places)


def test_two_runs_of_one_model_are_not_two_models(tmp_path: Path) -> None:
    labels = {"google/a": {"name": "Model A", "asks": dict(HIGH)}}
    alone = [*_whole("google/a"), *_whole("google/a", settings=HIGH)]
    last = LAST.replace("models", "runs")
    pages = _site(_report(tmp_path, *alone, labels=labels))
    assert _notes(pages["index.html"]) == []
    assert _notes(pages[ALGEBRA]) == [f"{SURE[1:]}{last}"]
    pages = _site(_report(tmp_path, *alone, *_whole("groq/b"), labels=labels))
    assert _notes(pages["index.html"]) == [
        "All runs that have answered every question of a subject are in its leading group. The "
        "guide’s test does not show any run of the group to be worse than the best one in the "
        "subject. Exercises like these were within reach of the models in a leading group"
        f"{BETTER}"
    ]
    assert _notes(pages[ALGEBRA]) == [
        f"All three runs with an answer to every question are in the leading group: {ANY}{SURE}"
        f"{REACH}{last}"
    ]


def test_a_table_names_what_is_outside_a_leading_group_or_could_not_be_compared(
    tmp_path: Path,
) -> None:
    best = [*_whole("google/a"), *_whole("groq/b")]
    low = _part("lab/c", right=150, wrong=50)
    unread = _part("lab/c", "integral_calc", right=180, unread=20)
    group = " The guide’s test does not show any model of the group to be worse than the best one "
    group += "in the subject."
    reach = REACH.replace("the leading group", "a leading group")
    apart = "Model C gave 50 wrong answers in Algebra."
    for more, words in (
        (
            [low],
            "All models that have answered every question of a subject are in its leading group, "
            f"except one: {apart}{group}{reach}",
        ),
        (
            [low, unread],
            "Model C in Integral calculus (20 of 200) gave too many unreadable answers to be "
            "compared. All other models that have answered every question of a subject are in its "
            f"leading group, except one: {apart}{group}{reach}",
        ),
        # Beyond three results the sentence counts them.
        (
            [low, *(_part(f"lab/{number}", right=150, wrong=50) for number in range(3))],
            "Of the eight results that the guide’s test compares, four are in the leading group "
            f"of their subject.{group}{reach}",
        ),
    ):
        assert _notes(render_page(_report(tmp_path, *best, *more))) == [words]
    # With one model left to compare in each subject there is no group.
    alone = [*_whole("google/a"), unread, _part("lab/c", right=200)]
    main = render_page(_report(tmp_path, alone[0], alone[1], unread))
    assert _notes(main) == [
        "Model C in Integral calculus (20 of 200) gave too many unreadable answers to be "
        "compared, so no leading group is marked."
    ]


def test_five_answers_never_tell_two_runs_apart_in_the_leading_group(tmp_path: Path) -> None:
    # The note under a small table rests on this: with another level of the test, its number
    # must change as well.
    assert mcnemar_exact(5, 0) > DEFAULT_RULES.family_alpha >= mcnemar_exact(6, 0)
    for unread, leads in ((5, True), (6, False)):
        parts = [_part("google/a", right=200), _part("groq/b", right=200 - unread, unread=unread)]
        report = _report(tmp_path, *parts)
        [found] = [model for model in report.models if model.model == "groq/b"]
        leading = found.subjects["algebra"].leading
        assert leading is not None and leading.leading is leads
        [note] = _notes(_site(report)[ALGEBRA])
        assert note.startswith("Both models") is leads
        assert ("only Model A is in the leading group" in note) is not leads


def test_a_page_says_once_what_the_notes_under_its_tables_rest_on(tmp_path: Path) -> None:
    second = Condition("second-2027", "5" * 64, "0.1", "1", "0.2", True)
    everywhere = [
        log
        for model in ("google/a", "groq/b")
        for condition in (GUIDE, HARDER, second)
        for log in _whole(model, condition=condition)
    ]
    # The first declined answer stands in the second table of the page.
    everywhere.append(_part("lab/c", right=198, declined=2, condition=HARDER))
    report = collect(
        tmp_path,
        parts=(everywhere, []),
        labels=LABELS,
        harder=HARDER.edition,
        second=second.edition,
    )
    pages = _site(report)
    both = "Both models with an answer to every question are in the leading group"
    assert _notes(pages[ALGEBRA]) == [
        f"{both}: {EITHER}{SURE}{REACH}{LAST}",
        "All three models with an answer to every question are in the leading group. In the test "
        "of the leading group a declined or an unreadable answer counts as not right.",
        f"{both}.",
    ]
    for path in ("index.html", ALGEBRA):
        words = _text(pages[path])
        for once in ("does not show e", "does not show any", "within reach of", "counts as not"):
            assert words.count(once) <= 1, (path, once)


def test_the_advice_on_the_leading_group_has_the_limit_of_the_key(tmp_path: Path) -> None:
    pages = _site(_report(tmp_path, *_whole("google/a"), *_whole("lab/c")))
    told = f"A model in the leading group was right as often as the best model %s, {LIMIT}."
    assert told % "in that subject" in _text(pages["index.html"])
    assert told % "there" in _text(pages["use/index.html"])
    for page in pages.values():
        assert not re.search(r"right as often as the best model[^,]*\.", _text(page))


# Warnings: none in one table says nothing of the others, and no warning is no praise.


def _warnings(page: str) -> str:
    """Return the part on warnings of the main page, without its rule in words."""
    part = page.split("<h2>Warnings</h2>", 1)[1].split("<h2", 1)[0]
    assert part.startswith("<p>A warning states a measured fact: ")
    return _text(part.split("</p>", 1)[1]).replace(" .", ".")


def _fewest(questions: int, pairs: int) -> int:
    """Return the fewest wrong answers for which the rules give a warning."""
    return next(
        wrong for wrong in range(questions + 1) if decide_warning(wrong, questions, pairs).warned
    )


OFTEN = {"right": 150, "wrong": 50}
WHEN = {"created": "2026-12-21T10:00:00+00:00", "last_created": "2026-12-21T10:00:00+00:00"}
#: A warning of the picture test, as its report holds it.
MISREAD = {
    **{"model": "groq/b", "effort": "", "simulated": False, **WHEN},
    **{"wrong": 72, "questions": 120, "share": 0.6, "low": 0.51, "high": 0.68},
}
#: The two tests with pictures, one with a warning and one without.
SHOWN = PictureReport("1", suggestion_rules_record(), 120, [], [MISREAD], 1)
DRAWN = GraphReport("1", suggestion_rules_record(), 120, [], [], 1)


@pytest.mark.parametrize(
    ("logs", "more", "words"),
    [
        ([], {}, "No warning in the subjects above."),
        # The other tables of the page are named with what they have given.
        (
            [("google/a", {"right": 200})],
            {},
            "No warning in the subjects above. The other tables of this page have given none.",
        ),
        (
            [("lab/c", OFTEN)],
            {},
            "No warning in the subjects above. The harder questions have given one: Model C in "
            "Algebra.",
        ),
        (
            [("google/a", {"right": 200})],
            {"pictures": SHOWN},
            "No warning in the subjects above. The picture test has given one: Model B. The other "
            "tables of this page have given none.",
        ),
        (
            [],
            {"graphs": DRAWN},
            "No warning in the subjects above. The other tables of this page have given none.",
        ),
        (
            [("google/a", OFTEN), ("lab/c", OFTEN)],
            {"pictures": SHOWN, "graphs": DRAWN},
            "No warning in the subjects above. The harder questions have given two: Model A in "
            "Algebra and Model C in Algebra. The picture test has given one: Model B. The other "
            "tables of this page have given none.",
        ),
        # Beyond three they are counted.
        (
            [(f"lab/{number}", OFTEN) for number in range(4)],
            {},
            "No warning in the subjects above. The harder questions have given four.",
        ),
    ],
)
def test_no_warning_is_said_of_the_table_that_has_none(
    tmp_path: Path, logs: list[tuple[str, dict[str, int]]], more: dict[str, Any], words: str
) -> None:
    whole = [*_whole("google/a"), *_whole("groq/b")]
    harder = [_part(model, condition=HARDER, **counts) for model, counts in logs]
    report = replace(_report(tmp_path, *whole, *harder), **more)
    # Four pairs of model and subject are finished in the guide.
    needs = (
        "A model without a warning can be wrong too: with 200 questions in a subject, a warning "
        f"needs at least {_fewest(200, 4)} wrong answers (as of 21 December 2026)."
    )
    main = render_page(report, site=Site())
    assert _warnings(main) == f"{words} {needs}"
    # Each part that the words name is linked, and stands on the page.
    part = main.split("<h2>Warnings</h2>", 1)[1].split("<h2", 1)[0]
    named = re.findall(r'<a href="#([a-z]+)">The [^<]* (?:has|have) given</a>', part)
    assert len(named) == words.count(" given one") + words.count(" given two") + (
        words.count(" given four")
    )
    assert all(f'id="{name}"' in main for name in named)
    # The text report says the same of its tables.
    text = to_markdown(report).split("## Warnings\n", 1)[1].split("\n## ", 1)[0]
    assert "No warning in the subjects of this edition." in text
    assert f"a warning needs at least {_fewest(200, 4)} wrong answers." in text
    none = "The further sets of questions and tests below have given no warning."
    assert (none in text) == (not named and "other tables" in words)
    assert text.count(": see that part below.") == len(named)


def test_warnings_of_the_guide_and_of_another_set_stand_together(tmp_path: Path) -> None:
    logs = [*_whole("google/a"), _part("lab/c", **OFTEN)]
    needs = f"a warning needs at least {_fewest(200, 3)} wrong answers (as of 21 December 2026)."
    item = "Model C in Algebra: 50 of 200 answers were wrong (25.0%; 95% interval 19.5–31.4%). Run "
    item += "of 21 December 2026."
    for more, words in (
        ([], ""),
        (
            [_part("lab/c", condition=HARDER, **OFTEN)],
            "The harder questions have given one warning: Model C in Algebra. ",
        ),
        (
            [_part("lab/c", condition=HARDER, right=200)],
            "The other tables of this page have given none. ",
        ),
    ):
        page = render_page(_report(tmp_path, *logs, *more), site=Site())
        assert _warnings(page) == (
            f"{item} {words}A model without a warning can be wrong too: with 200 questions in a "
            f"subject, {needs}"
        )


@pytest.mark.parametrize(
    "logs",
    [
        # A run under way, with more than 100 answers; a finished run on 40 questions.
        [_part("google/a", right=150)],
        [_part("google/a", right=40, each=40)],
    ],
)
def test_nothing_is_said_of_a_number_before_a_result_was_tested(
    tmp_path: Path, logs: list[Part]
) -> None:
    report = _report(tmp_path, *logs)
    why = "no run has answered all questions of a subject that has at least 100 of them."
    main = render_page(report, site=Site())
    assert _warnings(main) == f"No warning can be given for this edition: {why}"
    text = to_markdown(report).split("## Warnings\n", 1)[1].split("\n## ", 1)[0]
    assert f"No warning can be given for these questions: {why}" in text
    for words in (*(_text(page) for page in _site(report).values()), text):
        assert "can be wrong too" not in words and "No warning in" not in words


# A set of questions that fewer models have answered than the guide has.


def _asked(tmp_path: Path, *parts: Part, **labels: dict[str, Any]) -> Report:
    """Return a report in which three models have finished the guide, and these logs exist."""
    named = {
        model: {**label, **labels.get(label["name"][-1], {})} for model, label in LABELS.items()
    }
    guide = [part for model in LABELS for part in _whole(model)]
    return _report(tmp_path, *guide, *parts, labels=named)


def _said(page: str) -> str:
    [found] = re.findall(r'<p class="so-far">(.*?)</p>', page, re.DOTALL)
    return _text(found).replace(" .", ".")


def _states(page: str) -> dict[str, str]:
    """Return what the tiles of the subjects say, by the name of the subject."""
    return {
        _text(name): _text(state)
        for name, state in re.findall(
            r'<span class="pick-name">(.*?)</span>.*?<span class="pick-state">(.*?)</span>',
            page,
            re.DOTALL,
        )
    }


def _further(page: str) -> str:
    """Return what the tile of the geometry questions says about its answers."""
    [tile] = re.findall(r'<a href="#geometry">(<span class="more-name">.*?)</a>', page, re.DOTALL)
    [state] = re.findall(r'<span class="more-state">(.*?)</span>', tile, re.DOTALL)
    return _text(state)


FEWER = "of the guide’s three models"
#: What follows when the models of a set are those that the guide asks with a subscription.
SUBSCRIBED = "asked with a subscription: see Models in this guide."
NAMED = f" The two are Model A and Model B, which were {SUBSCRIBED}"


@pytest.mark.parametrize(
    ("models", "whole", "subject", "whose", "tile", "lead"),
    [
        (
            "ab",
            f"Two {FEWER} have answered these questions so far; all their 800 answers are in.",
            f"Two {FEWER} have answered these questions so far; all their 400 answers are in.",
            NAMED,
            "2 of 3 models finished",
            "How often two AI models answered the 200 questions",
        ),
        # These two are not all that are asked with a subscription, and not only such models.
        (
            "ac",
            f"Two {FEWER} have answered these questions so far; all their 800 answers are in.",
            f"Two {FEWER} have answered these questions so far; all their 400 answers are in.",
            "",
            "2 of 3 models finished",
            "How often two AI models answered the 200 questions",
        ),
        (
            "a",
            f"One {FEWER} has answered these questions so far; all its 400 answers are in.",
            f"One {FEWER} has answered these questions so far; all its 200 answers are in.",
            "",
            "1 of 3 models finished",
            "How often one AI model answered the 200 questions",
        ),
        (
            "abc",
            "All 1,200 answers of 3 models are in.",
            "All 600 answers are in.",
            "",
            "All 3 models finished",
            "How often each AI model answered the 200 questions",
        ),
    ],
)
def test_a_finished_set_says_how_many_models_of_the_guide_have_answered_it(
    tmp_path: Path, models: str, whole: str, subject: str, whose: str, tile: str, lead: str
) -> None:
    names = {"a": "google/a", "b": "groq/b", "c": "lab/c"}
    report = _asked(
        tmp_path,
        *(_geometry(names[model], where) for model in models for where in (PLANE, SOLID)),
    )
    main = render_page(report, site=Site())
    part = _section(main, "geometry")
    assert _said(part) == f"{whole}{whose}"
    assert ('<a href="#models">Models in this guide</a>.</p>' in part) == bool(whose)
    # The tile of the set above has the count alone.
    assert _further(main) == whole
    pages = _site(report)
    for name, path in (("Plane geometry", PLANE), ("Solid geometry", SOLID)):
        page = pages[f"subjects/{path}/index.html"]
        assert _said(page) == f"{subject}{whose}"
        assert ('<a href="../../#models">Models in this guide</a>.</p>' in page) == bool(whose)
        assert lead in _text(page)
        assert _states(main)[name] == tile
        # The lists of the other subjects say the same, on a page of either set.
        assert _states(pages[ALGEBRA])[name] == tile
    assert _states(pages["subjects/plane_geometry/index.html"])["Solid geometry"] == tile
    assert _states(main)["Algebra"] == "All 3 models finished"


def test_the_one_model_with_a_subscription_is_named_as_such(tmp_path: Path) -> None:
    parts = [_geometry("google/a", where) for where in (PLANE, SOLID)]
    report = _asked(tmp_path, *parts, B={"cost": "paid"})
    assert _said(_section(render_page(report), "geometry")) == (
        f"One {FEWER} has answered these questions so far; all its 400 answers are in. It is "
        f"Model A, which was {SUBSCRIBED}"
    )


@pytest.mark.parametrize(
    ("labels", "words"),
    [
        # The file of models can give the maker of a model.
        (
            {"A": {"maker": "Maker <1>"}, "B": {"maker": "Maker <1>"}},
            f"Both are models of one maker, Maker <1>, and were {SUBSCRIBED}",
        ),
        ({"A": {"maker": "Maker 1"}, "B": {"maker": "Maker 2"}}, NAMED[1:]),
        ({"A": {"maker": "Maker 1"}}, NAMED[1:]),
        (
            {"A": {"maker": "Maker 1"}, "B": {"cost": "free"}},
            f"It is a model of Maker 1, and it was {SUBSCRIBED}",
        ),
        # Nothing is said of a subscription that these models do not all have.
        ({"B": {"cost": "free"}, "C": {"cost": "plan"}}, ""),
    ],
)
def test_the_models_with_a_subscription_are_named_by_their_maker_when_it_is_one(
    tmp_path: Path, labels: dict[str, dict[str, Any]], words: str
) -> None:
    models = ["google/a", "groq/b"][: 1 if "It is" in words else 2]
    parts = [_geometry(model, where) for model in models for where in (PLANE, SOLID)]
    said = _said(_section(render_page(_asked(tmp_path, *parts, **labels)), "geometry"))
    assert said.split("answers are in.", 1)[1].strip() == words


def test_a_page_says_once_which_models_were_asked_with_a_subscription(tmp_path: Path) -> None:
    models = ("google/a", "groq/b")
    more = [part for model in models for part in _whole(model, condition=HARDER)]
    pages = _site(_asked(tmp_path, *more, *(_geometry(model, PLANE) for model in models)))
    main = pages["index.html"]
    assert _said(_section(main, "harder")).endswith(NAMED)
    assert SUBSCRIBED not in _said(_section(main, "geometry"))
    for path in ("index.html", ALGEBRA, f"subjects/{PLANE}/index.html"):
        assert _text(pages[path]).replace(" .", ".").count(NAMED) == 1, path


def test_a_set_under_way_says_from_how_many_models_of_the_guide_its_answers_are(
    tmp_path: Path,
) -> None:
    report = _asked(
        tmp_path,
        _geometry("google/a", PLANE),
        _geometry("google/a", SOLID, 50),
        _geometry("groq/b", PLANE),
        # A model that was asked and has given no answer is not one of them.
        _geometry("lab/c", PLANE, 0),
    )
    main = render_page(report, site=Site())
    whole = f"So far 450 of 800 answers are in, from two {FEWER}."
    assert _said(_section(main, "geometry")) == f"{whole}{NAMED}"
    assert _further(main) == whole
    states, pages = _states(main), _site(report)
    assert states["Plane geometry"] == "2 of 3 models finished"
    assert states["Solid geometry"] == "In progress: answers from 1 of 3 models"
    plane, solid = (pages[f"subjects/{name}/index.html"] for name in (PLANE, SOLID))
    assert _said(plane) == (
        f"Two {FEWER} have answered these questions so far; all their 400 answers are in.{NAMED}"
    )
    # One of the two alone has answers here, so nothing is said of a subscription.
    assert _said(solid) == f"So far 50 of 400 answers are in, from one {FEWER}."
    assert "How often two AI models answered" in _text(plane)
    assert "How often one AI model answered" in _text(solid)


def test_a_set_in_which_every_run_has_stopped_awaits_nothing(tmp_path: Path) -> None:
    off = {"asks": dict(HIGH), "enabled": False}
    parts = [_geometry("google/a", PLANE), _geometry("google/a", SOLID, 50)]
    report = _asked(tmp_path, *parts, A=off)
    main = render_page(report, site=Site())
    assert _said(_section(main, "geometry")) == (
        f"250 answers are in, from one {FEWER}, and no more are expected from it."
    )
    assert _states(main)["Solid geometry"] == "0 of 3 models finished"
    both = [*parts, _geometry("groq/b", PLANE), _geometry("groq/b", SOLID)]
    pages = _site(_asked(tmp_path, *both, A=off))
    assert _said(_section(pages["index.html"], "geometry")) == (
        f"650 answers are in, from two {FEWER}, and no more are expected from them.{NAMED}"
    )
    # In the first subject both have answered every question, so nothing is missing there.
    assert _said(pages["subjects/plane_geometry/index.html"]) == (
        f"Two {FEWER} have answered these questions so far; all their 400 answers are in.{NAMED}"
    )


def test_a_set_says_how_many_runs_the_answers_are_from(tmp_path: Path) -> None:
    # Two models and 1,200 answers of 400 questions: the third run is the missing fact.
    twice = [_geometry("google/a", where, settings=HIGH) for where in (PLANE, SOLID)]
    whole = [_geometry(name, where) for name in ("google/a", "lab/c") for where in (PLANE, SOLID)]
    runs = "three runs (one model at two efforts)"
    for parts, set_words, subject_words in (
        (
            [*whole, *twice],
            f"Two {FEWER} have answered these questions so far, in {runs}; all their 1,200 "
            "answers are in.",
            f"Two {FEWER} have answered these questions so far, in {runs}; all their 600 answers "
            "are in.",
        ),
        (
            [*whole[:3], *twice],
            f"So far 1,000 of 1,200 answers are in, from two {FEWER} in {runs}.",
            f"Two {FEWER} have answered these questions so far, in {runs}; all their 600 answers "
            "are in.",
        ),
        (
            [*whole[:2], *twice],
            f"One {FEWER} has answered these questions so far, in two runs at two efforts; all "
            "its 800 answers are in.",
            f"One {FEWER} has answered these questions so far, in two runs at two efforts; all "
            "its 400 answers are in.",
        ),
    ):
        report = _asked(tmp_path, *parts, A={"asks": dict(HIGH)})
        pages = _site(report)
        assert _said(_section(pages["index.html"], "geometry")) == set_words
        assert _further(pages["index.html"]) == set_words
        assert _said(pages[f"subjects/{PLANE}/index.html"]) == subject_words
        # The guide itself has one run of each model so far, and says nothing of runs.
        assert _said(pages[ALGEBRA]) == "So far 600 of 800 answers are in, from 3 of 3 models."


def test_the_guide_says_how_many_runs_its_answers_are_from(tmp_path: Path) -> None:
    labels = {**LABELS, "google/a": {**LABELS["google/a"], "asks": dict(HIGH)}}
    guide = [part for model in LABELS for part in _whole(model)]
    high = _whole("google/a", settings=HIGH)
    meant = "(a run is one model at one effort)"
    for parts, first, subject in (
        (
            [*guide, *high],
            f"All 1,600 answers are in, from four runs {meant}.",
            "All 800 answers are in, from four runs (one model at two efforts).",
        ),
        (
            [*guide[:5], *high],
            f"So far 1,400 of their 1,600 answers are in, from four runs {meant}.",
            "All 800 answers are in, from four runs (one model at two efforts).",
        ),
        # The run at the default effort has stopped without an answer in algebra.
        (
            [*guide[1:], *high],
            f"1,400 answers are in, from four runs {meant}, and no more are expected from the "
            "models asked so far.",
            "600 answers are in, and no more are expected from the models asked so far.",
        ),
    ):
        pages = _site(_report(tmp_path, *parts, labels=labels))
        main = _text(pages["index.html"]).replace(" .", ".")
        assert f" {first} " in main
        # The word is explained where it first stands: right under the headline.
        assert main.index(" runs") == main.index(first) + first.index(" runs")
        assert _said(pages[ALGEBRA]) == subject


def test_a_subject_that_not_every_model_of_a_set_has_reached_counts_the_others_too(
    tmp_path: Path,
) -> None:
    # Every model of the guide is in the set: the sentences of a full set are true again.
    models = ("google/a", "groq/b", "lab/c")
    report = _asked(
        tmp_path, *(_geometry(name, PLANE) for name in models), _geometry("google/a", SOLID, 50)
    )
    pages = _site(report)
    assert _said(_section(pages["index.html"], "geometry")) == (
        "So far 650 of 1,200 answers are in, from 3 models."
    )
    solid = pages["subjects/solid_geometry/index.html"]
    assert _said(solid) == "So far 50 of 600 answers are in, from 1 of 3 models."
    assert "How often each AI model answered" in _text(solid)


def test_the_harder_questions_of_a_subject_say_when_a_model_has_not_answered_them(
    tmp_path: Path,
) -> None:
    def part(*parts: Part) -> str:
        page = _site(_asked(tmp_path, *parts))[ALGEBRA]
        return page.split('id="harder"', 1)[1].split("</section>", 1)[0]

    assert _said(part(*_whole("google/a", condition=HARDER))) == (
        f"One {FEWER} has answered these questions so far; all its 200 answers are in."
    )
    two = part(*_whole("google/a", condition=HARDER), *_whole("groq/b", condition=HARDER))
    assert _said(two) == (
        f"Two {FEWER} have answered these questions so far; all their 400 answers are in.{NAMED}"
    )
    # No answer in this subject yet: the table of the part says so, and there is nothing to add.
    begun = part(_part("google/a", "integral_calc", right=9, condition=HARDER))
    every = part(*(log for model in LABELS for log in _whole(model, condition=HARDER)))
    assert 'class="so-far"' not in begun and 'class="so-far"' not in every


# The time of the latest answers of each set.


def _times(tmp_path: Path) -> tuple[Report, list[Part]]:
    """Return a report whose two sets got their latest answers at different times, and its logs."""
    parts = [*_whole("google/a"), *_whole("groq/b"), _geometry("google/a", PLANE)]
    ends = ["2026-12-20T23:59:00", "2026-12-29T19:25:27", "2026-12-28T10:00:00"]
    for part, end in zip(parts, [*ends, ends[-1], "2026-12-29T22:55:59"], strict=True):
        part.completed = f"{end}+00:00"
    return _report(tmp_path, *parts), parts


def test_each_set_has_the_time_of_its_own_latest_answers(tmp_path: Path) -> None:
    report, parts = _times(tmp_path)
    daily = build_daily(parts, report, today="2026-12-30")
    pages = _site(report, daily)
    told = {
        path: re.findall(r"Latest answers ([^.]*)\.", page)
        for path, page in pages.items()
        if "Latest answers" in page
    }
    # The main page has several tables, and the page of a subject says "in this set".
    assert told["index.html"] == ["in the first table: 29 December 2026 at 19:25 UTC"]
    assert told[ALGEBRA] == ["in this set: 29 December 2026 at 19:25 UTC"]
    for subject in (PLANE, SOLID):
        assert told[f"subjects/{subject}/index.html"] == [
            "in this set: 29 December 2026 at 22:55 UTC"
        ]
    assert daily.latest_by == {
        GUIDE.edition_sha256: "2026-12-29T19:25:27+00:00",
        GEOMETRY.edition_sha256: "2026-12-29T22:55:59+00:00",
    }
    # What speaks of no set by itself keeps the latest of them all.
    assert daily.latest == "2026-12-29T22:55:59+00:00"


def test_a_main_page_with_one_table_does_not_speak_of_a_first_one(tmp_path: Path) -> None:
    _, parts = _times(tmp_path)
    own = parts[:4]
    alone = collect(tmp_path, parts=(own, []), labels=LABELS)
    pages = _site(alone, build_daily(own, alone, today="2026-12-30"))
    assert "Latest answers 29 December 2026 at 19:25 UTC." in _text(pages["index.html"])
    assert "Latest answers in this set: 29 December 2026 at 19:25 UTC." in _text(pages[ALGEBRA])


def test_the_latest_moment_counts_and_not_the_latest_text(tmp_path: Path) -> None:
    report, parts = _times(tmp_path)
    # Half past midnight at five hours east of Greenwich is the evening before, in UTC.
    for end, minute in (("2026-12-30T00:20:00+05:00", 25), ("2026-12-30T00:30:00+05:00", 30)):
        parts[0].completed = end
        daily = build_daily(parts, report, today="2026-12-30")
        assert latest_answers(report, daily) == (
            f"Latest answers 29 December 2026 at 19:{minute} UTC."
        )


def test_a_set_without_a_time_says_nothing_of_it(tmp_path: Path) -> None:
    report, parts = _times(tmp_path)
    daily = replace(build_daily(parts, report, today="2026-12-30"), latest_by={})
    assert not latest_answers(report, daily)
    pages = _site(report, daily)
    for path in ("index.html", ALGEBRA, f"subjects/{PLANE}/index.html"):
        assert "Latest answers" not in pages[path]
    assert "Edition pilot, 200 questions per subject. Models could answer" in (
        _text(pages["index.html"])
    )
    assert "Edition pilot. Method version" in _text(pages[ALGEBRA])


# The answers of one model at two efforts.


@pytest.mark.parametrize(
    ("answers", "words"),
    [
        ([("a", "", "correct")], "One answer from an AI model. It is not wrong."),
        ([("a", "", "incorrect")], "One answer from an AI model. It is wrong."),
        (
            [("a", "", "correct"), ("a", "high", "incorrect")],
            "Two answers from one AI model, at two efforts. One is wrong.",
        ),
        (
            [("a", "", "incorrect"), ("a", "high", "incorrect"), ("a", "max", "incorrect")],
            "Three answers from one AI model, at three efforts. Three are wrong.",
        ),
        (
            [("a", "", "correct"), ("a", "high", "declined"), ("b", "", "correct")],
            "Three answers from AI models. None of them is wrong.",
        ),
    ],
)
def test_the_answers_of_one_model_are_not_said_to_be_of_several(
    answers: list[tuple[str, str, str]], words: str
) -> None:
    replies = [Reply(model, outcome, "2", "", effort=effort) for model, effort, outcome in answers]
    assert _text(answer_marks(replies)) == words


# Replies that were cut off, and the room that the guide gave them.

ROOM = "Room for a reply that the guide set, in tokens"
WHOSE = (
    "A reply that was cut off reached a limit on its length before a final answer. The room for "
    "a reply is a setting of the guide, and it can differ between runs; a model or its host can "
    "have a limit of its own."
)
WHY = "The host <refuses> a longer request."


def _cut(part: Part) -> Part:
    """Make the unreadable answers of a log ones that were cut off."""
    part.scored = {
        key: replace(answer, reason="truncated") if answer.outcome == "invalid" else answer
        for key, answer in part.scored.items()
    }
    return part


def _short(tmp_path: Path, **label: Any) -> Report:
    """Return a report with cut-off replies of a run with a limit and of a run without one."""
    settings = {"max_tokens": 6000}
    labels = {**LABELS, "groq/b": {**LABELS["groq/b"], "asks": settings, **label}}
    return _report(
        tmp_path,
        _part("google/a", right=200),
        _cut(_part("groq/b", right=189, unread=11, settings=settings)),
        _part("lab/c", right=200),
        _part("google/a", right=100, condition=HARDER),
        _cut(_part("lab/c", right=99, unread=1, condition=HARDER)),
        _part("google/a", right=200, condition=GEOMETRY),
        labels=labels,
    )


def test_the_table_of_reasons_gives_the_room_of_each_run(tmp_path: Path) -> None:
    main = render_page(_short(tmp_path))
    tables = re.findall(r'<table class="wide"><caption>Number of.*?</table>', main, re.DOTALL)
    lines = [
        [_text(cell) for cell in re.findall(r"<t[hd].*?</t[hd]>", row, re.DOTALL)]
        for table in tables
        for row in re.findall(r"<tr>.*?</tr>", table, re.DOTALL)
        if "Cut off" in row or "Room for a reply" in row or "Reason" in row
    ]
    assert lines == [
        ["Outcome", "Reason", "Model A", "Model C", "Model B"],
        ["Unreadable", "Cut off at a length limit", "0", "0", "11"],
        [ROOM, "none set", "none set", "6,000"],
        ["Outcome", "Reason", "Model A", "Model C"],
        ["Unreadable", "Cut off at a length limit", "0", "1"],
        [ROOM, "none set", "none set"],
        # The geometry questions have no reply that was cut off.
        ["Outcome", "Reason", "Model A"],
    ]
    assert _text(main).count(WHOSE) == 1


def test_the_page_of_the_data_lists_the_replies_that_were_cut_off(tmp_path: Path) -> None:
    page = _site(_short(tmp_path))["data/index.html"]
    _, after = page.split("Replies cut off, by set of questions:")
    [table] = _tables(after, "versions versions-wide")
    assert _rows(table) == {
        "Model B": [
            "The questions of the guide (the main set, edition pilot)",
            "11 of 200 replies",
            "6,000 tokens",
        ],
        "Model C": ["Harder questions", "1 of 100 replies", "none set"],
    }
    assert f"{WHOSE} Such a reply counts as unreadable, not as wrong." in _text(page)
    # Without a reason in the file of models, the page gives none.
    assert "Why the guide asks" not in page and "The table leaves out" not in page


PICTURES, GRAPHS = PictureReport("1", {}, 1, [], [], 0), GraphReport("1", {}, 1, [], [], 0)
ASKED = ReadersRun("lab/c", "", True, 1, 1)


@pytest.mark.parametrize(
    ("more", "words"),
    [
        ({"pictures": PICTURES}, "The table leaves out the picture test."),
        (
            {"readers": ReadersReport([], [], [ASKED]), "pictures": PICTURES, "graphs": GRAPHS},
            "The table leaves out the readers’ questions, the picture test and the graph test.",
        ),
        # Questions that nobody has answered hold no reply that the table could leave out.
        ({"readers": ReadersReport([], [], []), "courses": []}, None),
    ],
)
def test_the_list_of_cut_off_replies_says_what_it_leaves_out(
    tmp_path: Path, more: dict[str, Any], words: str | None
) -> None:
    _, lists = runs_parts(replace(_short(tmp_path), **more), None, labelled=True)
    found = re.findall(r"The table leaves out [^.]*\.", _text(lists))
    assert found == ([words] if words else [])


def test_nothing_is_said_of_a_room_when_no_reply_was_cut_off(tmp_path: Path) -> None:
    parts = [_part("google/a", right=200), _part("groq/b", right=189, unread=11)]
    pages = _site(_report(tmp_path, *parts))
    for path in ("index.html", "data/index.html"):
        words = _text(pages[path])
        for told in (ROOM, WHOSE, "Cut off at", "Replies cut off"):
            assert told not in words


def test_the_file_of_models_can_say_why_a_reply_has_its_room(tmp_path: Path) -> None:
    entry = f'''
        [[model]]
        id = "groq/b"
        name = "Model B"
        cost = "free"
        key = "GROQ_API_KEY"
        max_tokens_why = "{WHY}"
        [model.generate]
        max_tokens = 6000
    '''
    label = parse_registry(entry).labels["groq/b"]
    assert label["max_tokens_why"] == WHY
    report = _short(tmp_path, **label)
    assert f'"max_tokens_why": "{WHY}"' in to_json(report)
    page = _site(report)["data/index.html"]
    assert (
        "<p>Why the guide asks Model B with a room of 6,000 tokens for a reply: The host "
        "&lt;refuses&gt; a longer request.</p>"
    ) in page
    # The label has no such line without the reason, and the reason needs the setting.
    plain = parse_registry(entry.replace(f'max_tokens_why = "{WHY}"', "")).labels["groq/b"]
    assert "max_tokens_why" not in plain
    with pytest.raises(RegistryError, match="max_tokens_why says why generate"):
        parse_registry(entry.replace("max_tokens = 6000", ""))
    with pytest.raises(RegistryError, match="max_tokens_why must be a text"):
        parse_registry(entry.replace(WHY, " "))


@pytest.mark.parametrize(
    ("room", "asks", "told"),
    [
        (6000, {"max_tokens": 6000}, True),
        # The run is an earlier one, from before the file of models set the present room.
        (4000, {"max_tokens": 6000}, False),
        (None, {"max_tokens": 6000}, False),
        (6000, {}, False),
    ],
)
def test_the_reason_for_a_room_is_given_only_for_a_run_that_had_it(
    tmp_path: Path, room: int | None, asks: dict[str, int], told: bool
) -> None:
    settings = {} if room is None else {"max_tokens": room}
    labels = {**LABELS, "groq/b": {"name": "Model B", "asks": asks, "max_tokens_why": WHY}}
    log = _cut(_part("groq/b", right=189, unread=11, settings=settings))
    page = _site(_report(tmp_path, log, labels=labels))["data/index.html"]
    _, after = page.split("Replies cut off, by set of questions:")
    [table] = _tables(after, "versions versions-wide")
    set_room = "none set" if room is None else f"{room:,} tokens"
    assert list(_rows(table).values()) == [
        ["The questions of the guide", "11 of 200 replies", set_room]
    ]
    assert ("Why the guide asks Model B with a room of 6,000 tokens for a reply" in page) is told
    assert page.count("Why the guide asks") == told
