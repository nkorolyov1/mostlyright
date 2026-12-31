"""A model asked at more than one effort: runs side by side, each with a row of its own."""

from __future__ import annotations

import json
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from xml.etree import ElementTree

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import GenerateConfig, get_model

from mostlyright import mostlyright, page
from mostlyright.daily import Reply, build_daily, events, first_wrong
from mostlyright.edition import load_edition
from mostlyright.page import STOPPED_NOTE, event_words, render_feed, render_page, subject_state
from mostlyright.report import (
    REPORT_FORMAT,
    Answer,
    Condition,
    Part,
    PictureResult,
    Report,
    SuggestionResult,
    awaited,
    collect,
    continued,
    effort_label,
    effort_of,
    effort_rank,
    efforts_shown,
    finished_runs,
    history,
    join_runs,
    read_parts,
    row_key,
    shown_name,
    stopped,
    to_come,
    to_json,
    to_markdown,
    utc_day,
)
from mostlyright.rules import DEFAULT_RULES, smallest_count_with_tail_below
from mostlyright.simulate import PROFILES, Behaviour, Profile, responder
from mostlyright.site import Site, render_site

CONDITION = Condition("pilot", "0" * 64, "0.1", "1", "0.2", True)
ATOM = "{http://www.w3.org/2005/Atom}"
HIGH = {"reasoning_effort": "high"}
OTHER = "an earlier run of the model with other settings"


def _part(
    model: str,
    created: str,
    settings: dict[str, Any],
    *,
    wrong: int,
    right: int,
    first: int = 0,
    subject: str = "algebra",
) -> Part:
    """Return a log of one model with answers to questions of a subject, numbered from `first`."""
    name = "-".join(f"{key}-{value}" for key, value in sorted(settings.items())) or "plain"
    part = Part(
        model=model,
        log_file=f"{created}-{model.replace('/', '-')}-{name}-{subject}-{first}.eval",
        created=created,
        status="success",
        condition=CONDITION,
        edition_subjects={"algebra": 120, "integral_calc": 120},
        settings=dict(settings),
        versions={},
        completed=created.replace("T10:", "T11:"),
    )
    outcomes = ["incorrect"] * wrong + ["correct"] * right
    part.scored = {
        f"pilot/{subject}/template/{first + number:03d}": Answer(
            subject, "template", 1, outcome, "", ()
        )
        for number, outcome in enumerate(outcomes)
    }
    part.began = datetime.fromisoformat(created).timestamp()
    return part


def test_the_effort_of_a_run_is_read_from_its_settings() -> None:
    assert not effort_of({})
    assert not effort_of({"max_tokens": 6000})
    assert effort_of({"effort": "Max", "max_tokens": 64000}) == "max"
    assert effort_of(HIGH) == "high"
    assert effort_of({"effort": "", "reasoning_effort": "low"}) == "low"
    assert not effort_of({"effort": 3})
    assert row_key("google/a", "") == "google/a"
    assert row_key("google/a", "max") == "google/a@max"
    mixed = ["", "low", "max", "odd", "high", "medium", "xhigh", "none", "minimal"]
    assert sorted(mixed, key=effort_rank) == [
        "max",
        "xhigh",
        "high",
        "medium",
        "low",
        "minimal",
        "none",
        "odd",
        "",
    ]


def test_a_model_asked_at_two_efforts_has_two_runs() -> None:
    parts = [
        _part("google/a", "2026-12-21T10:00:00+00:00", {}, wrong=3, right=57),
        _part("google/a", "2026-12-22T10:00:00+00:00", HIGH, wrong=0, right=120),
        _part("groq/b", "2026-12-21T10:00:00+00:00", {"max_tokens": 6000}, wrong=1, right=9),
    ]
    runs, skipped = join_runs(parts, CONDITION)
    assert skipped == []
    # The runs of a model stand together, the highest effort first.
    assert [(run.model, run.effort, run.row) for run in runs] == [
        ("google/a", "high", "google/a@high"),
        ("google/a", "", "google/a"),
        ("groq/b", "", "groq/b"),
    ]
    assert [len(run.answers) for run in runs] == [120, 60, 10]
    # A later log with the settings of a run is a part of that run, whichever came last.
    more = _part("google/a", "2026-12-23T10:00:00+00:00", {}, wrong=0, right=60, first=60)
    runs, skipped = join_runs([*parts, more], CONDITION)
    assert skipped == []
    assert [(run.row, len(run.answers)) for run in runs] == [
        ("google/a@high", 120),
        ("google/a", 120),
        ("groq/b", 10),
    ]


def test_only_the_effort_and_the_room_for_a_reply_may_differ() -> None:
    medium = {"effort": "medium", "max_tokens": 16000, "model_args": {"program": "1"}}
    highest = {"effort": "max", "max_tokens": 64000, "model_args": {"program": "1"}}
    older = {"effort": "low", "max_tokens": 16000, "model_args": {"program": "0"}}
    parts = [
        _part("lab/c", "2026-12-20T10:00:00+00:00", older, wrong=0, right=120),
        _part("lab/c", "2026-12-21T10:00:00+00:00", medium, wrong=2, right=118),
        _part("lab/c", "2026-12-22T10:00:00+00:00", highest, wrong=0, right=120),
    ]
    runs, skipped = join_runs(parts, CONDITION)
    assert [(run.row, run.settings["max_tokens"]) for run in runs] == [
        ("lab/c@max", 64000),
        ("lab/c@medium", 16000),
    ]
    assert skipped == [{"log": parts[0].log_file, "why": OTHER}]
    # Of two runs at one effort, the newer one is shown.
    short = {**highest, "max_tokens": 16000}
    earlier = _part("lab/c", "2026-12-19T10:00:00+00:00", short, wrong=5, right=115)
    runs, skipped = join_runs([earlier, *parts], CONDITION)
    assert [(run.row, run.settings["max_tokens"]) for run in runs] == [
        ("lab/c@max", 64000),
        ("lab/c@medium", 16000),
    ]
    assert sorted(item["log"] for item in skipped) == sorted([
        earlier.log_file,
        parts[0].log_file,
    ])
    # The newest run decides what the others are compared with.
    newest = _part("lab/c", "2026-12-23T10:00:00+00:00", older, wrong=0, right=120, first=200)
    runs, skipped = join_runs([*parts, newest], CONDITION)
    assert [run.row for run in runs] == ["lab/c@low"]
    assert {item["why"] for item in skipped} == {OTHER}
    assert len(skipped) == 2


def _collected(
    tmp_path: Path, parts: list[Part], labels: dict[str, dict[str, Any]] | None = None
) -> Report:
    return collect(tmp_path, parts=(parts, []), labels=labels)


def _three_runs(needed: int) -> list[Part]:
    return [
        _part("google/a", "2026-12-21T10:00:00+00:00", {}, wrong=needed, right=120 - needed),
        _part("google/a", "2026-12-22T10:00:00+00:00", HIGH, wrong=0, right=120),
        _part("groq/b", "2026-12-21T10:00:00+00:00", {}, wrong=1, right=119),
    ]


def test_the_rules_treat_each_run_as_a_model(tmp_path: Path) -> None:
    alpha, threshold = DEFAULT_RULES.family_alpha, DEFAULT_RULES.warning_threshold
    needed = smallest_count_with_tail_below(120, threshold, alpha / 3)
    report = _collected(tmp_path, _three_runs(needed))
    assert report.format == REPORT_FORMAT == 2
    assert [(model.model, model.effort, model.row) for model in report.models] == [
        ("google/a", "high", "google/a@high"),
        ("google/a", "", "google/a"),
        ("groq/b", "", "groq/b"),
    ]
    assert report.efforts == {"google/a": ["high", ""], "groq/b": [""]}
    assert efforts_shown(report)
    # Three runs in one subject: three pairs are tested, and the level is divided by three.
    assert report.tested_pairs == 3
    assert [(item["model"], item["effort"], item["subject"]) for item in report.warnings] == [
        ("google/a", "", "algebra")
    ]
    assert report.leading_groups["algebra"] == ["google/a@high", "groq/b"]
    # One wrong answer fewer, and the run at the default effort has no warning.
    fewer = _collected(tmp_path, _three_runs(needed - 1))
    assert fewer.warnings == []
    # Two models have finished the subject, not three: the leading group needs two.
    assert finished_runs(report, "algebra") == 2
    alone = _collected(tmp_path, _three_runs(needed)[:2])
    assert finished_runs(alone, "algebra") == 1
    assert 'class="mark mark-lead"' in render_page(report)
    assert 'class="mark mark-lead"' not in render_page(alone)
    # The two forms that programs read name each run.
    record = json.loads(to_json(report))
    assert [(model["row"], model["effort"]) for model in record["models"]] == [
        ("google/a@high", "high"),
        ("google/a", ""),
        ("groq/b", ""),
    ]
    assert record["efforts"] == report.efforts
    text = to_markdown(report)
    assert "google/a, high effort" in text and "google/a, default effort" in text


def test_the_names_say_the_effort_where_a_model_has_two_runs(tmp_path: Path) -> None:
    labels = {
        "google/a": {"name": "Model A", "default_effort": "minimal"},
        "groq/b": {"name": "Model B"},
    }
    report = _collected(tmp_path, _three_runs(0), labels)
    assert shown_name(report, "google/a") == "Model A"
    assert shown_name(report, "google/a", "high") == "Model A at High effort"
    # A run that names no effort was made at the default; the label knows its level.
    assert shown_name(report, "google/a", "") == "Model A at its default effort (Minimal)"
    assert shown_name(report, "google/a", "minimal") == "Model A at its default effort (Minimal)"
    assert shown_name(report, "google/a", "max") == "Model A at Max effort"
    # A model with one run is named without its effort in a sentence.
    assert shown_name(report, "groq/b", "") == "Model B"
    assert effort_label(report, "google/a", "minimal") == "Default effort (Minimal)"
    assert effort_label(report, "google/a", "") == "Default effort (Minimal)"
    assert effort_label(report, "google/a", "max") == "Max effort"
    assert effort_label(report, "google/a", "xhigh") == "Extra-high effort"
    assert effort_label(report, "groq/b", "high") == "High effort"
    # Without a level in the label, the default effort has no name.
    assert effort_label(report, "groq/b", "") == "Default effort"
    found = render_page(report)
    for text in (
        '<span class="who">Model A</span><span class="effort">High effort</span>',
        '<span class="who">Model A</span><span class="effort">Default effort (Minimal)</span>',
        '<span class="who">Model B</span><span class="effort">Default effort</span>',
        '<tr class="again">',
        "Under each name is the effort at which the model was asked",
        "A model can be asked at more than one effort.",
        "One run per model and effort",
        "Every question is put to a model once in each of its runs.",
        "Models were run once at each effort shown",
    ):
        assert text in found, text
    assert found.count('<tr class="again">') >= 1
    # Without a named effort in any run, the pages are as they were: no line under a name.
    plain = _collected(tmp_path, [_three_runs(0)[0], _three_runs(0)[2]], labels)
    assert not efforts_shown(plain)
    found = render_page(plain)
    for text in (
        'class="effort"',
        "Under each name is the effort",
        "One run per model and",
        "in each of its runs",
    ):
        assert text not in found, text
    assert "One run per model." in found
    assert "Every question is put to a model once." in found


def test_three_efforts_give_three_rows(tmp_path: Path) -> None:
    parts = [
        _part("lab/c", "2026-12-20T10:00:00+00:00", {}, wrong=4, right=116),
        _part("lab/c", "2026-12-21T10:00:00+00:00", HIGH, wrong=2, right=118),
        _part("lab/c", "2026-12-22T10:00:00+00:00", {"effort": "max"}, wrong=0, right=120),
    ]
    report = _collected(tmp_path, parts)
    assert [model.row for model in report.models] == ["lab/c@max", "lab/c@high", "lab/c"]
    assert report.tested_pairs == 3
    found = render_page(report)
    assert found.count('<tr class="again">') >= 2
    # The words of the pages do not say that a model has two efforts at most.
    for text in ("two efforts", "two rows", "than either"):
        assert text not in found, text


def test_a_run_that_is_no_longer_continued_is_marked_as_stopped(tmp_path: Path) -> None:
    parts = [
        _part("google/a", "2026-12-21T10:00:00+00:00", {}, wrong=3, right=117),
        _part("google/a", "2026-12-22T10:00:00+00:00", HIGH, wrong=0, right=40),
        _part("groq/b", "2026-12-21T10:00:00+00:00", {}, wrong=1, right=119),
    ]
    # Without the settings of the file of models, every run counts as one that goes on.
    report = _collected(tmp_path, parts)
    assert all(continued(report, model) for model in report.models)
    assert awaited(report) == 3 * 240
    assert "run stopped" not in render_page(report) and STOPPED_NOTE not in render_page(report)
    # The file of models asks the first model at High: its run at the default effort has
    # answered one of two subjects and gets no more answers.
    labels = {"google/a": {"name": "Model A", "asks": dict(HIGH)}, "groq/b": {"asks": {}}}
    report = _collected(tmp_path, parts, labels)
    by_row = {model.row: model for model in report.models}
    assert [row for row, model in by_row.items() if not continued(report, model)] == ["google/a"]
    assert [row for row, model in by_row.items() if stopped(report, model)] == ["google/a"]
    assert awaited(report) == 240 + 120 + 240
    assert awaited(report, "algebra") == 3 * 120
    assert awaited(report, "integral_calc") == 120 + 0 + 120
    page = render_page(report)
    for text in (
        '<span class="effort">Default effort, run stopped</span>',
        '<span class="effort">High effort</span>',
        STOPPED_NOTE,
        '<span class="cell-state">Not asked</span>',
        '<span class="cell-state">Not asked yet</span>',
        '<span class="cell-state">Measuring</span>',
        f"So far {120 + 40 + 120:,} of their {240 + 120 + 240:,} answers are in, from three runs "
        "(a run is one model at one effort).",
    ):
        assert text in page, text
    # A stopped run has no bar that fills up, and its count is not one "so far".
    row = page[page.index("Default effort, run stopped") :]
    row = row[: row.index("</tr>")]
    assert "so far" not in row and 'class="bar"' not in row
    assert "120 of 240 answered" in row
    assert "Model A (`google/a`), default effort, run stopped" in to_markdown(report)
    assert "high effort, run stopped" not in to_markdown(report)
    # A model whose only run has stopped is asked again from the start: the stopped run
    # keeps its answers, and those of the run to come are awaited as well.
    only = _collected(tmp_path, [parts[0], parts[2]], labels)
    assert {model.row: stopped(only, model) for model in only.models} == {
        "google/a": True,
        "groq/b": False,
    }
    assert to_come(only, "google/a") and not to_come(only, "groq/b")
    assert awaited(only) == 120 + 240 + 240
    assert "So far 240 of their 600 answers are in." in render_page(only)
    # A finished run with other settings than the file's is complete, not stopped.
    whole = [
        parts[0],
        _part(
            "google/a", "2026-12-21T12:00:00+00:00", {}, wrong=0, right=120, subject="integral_calc"
        ),
        *parts[1:],
    ]
    report = _collected(tmp_path, whole, labels)
    assert not any(stopped(report, model) for model in report.models)
    assert "run stopped" not in render_page(report)
    assert awaited(report) == 3 * 240


def _both_subjects(
    model: str, created: str, settings: dict[str, Any], right: int = 120
) -> list[Part]:
    """Return the logs of a run with `right` answers in each of the two subjects."""
    return [
        _part(model, created, settings, wrong=0, right=right, subject=subject)
        for subject in ("algebra", "integral_calc")
    ]


def test_a_run_that_is_still_to_come_is_awaited(tmp_path: Path) -> None:
    done = [
        *_both_subjects("google/a", "2026-12-21T10:00:00+00:00", {}),
        *_both_subjects("groq/b", "2026-12-21T10:00:00+00:00", {}),
    ]
    asks = {"google/a": {"name": "Model A", "asks": dict(HIGH), "enabled": True}}
    # The first model has every answer at its default effort, and the file of models now
    # asks it at High: that run has no answer yet, and the page does not say that all are in.
    report = _collected(tmp_path, done, asks)
    assert not any(stopped(report, model) for model in report.models)
    assert to_come(report, "google/a") and not to_come(report, "groq/b")
    assert awaited(report) == 240 + 240 + 240
    assert awaited(report, "algebra") == 3 * 120
    found = render_page(report, every_day=True)
    assert "So far 480 of their 720 answers are in. New answers come every day." in found
    assert "answers are in." in found and "All 480 answers are in." not in found
    assert subject_state(report, "algebra") == "In progress: answers from 2 of 2 models"
    # Its first answer at High changes neither total.
    first = _part("google/a", "2026-12-22T10:00:00+00:00", HIGH, wrong=0, right=1)
    begun = _collected(tmp_path, [*done, first], asks)
    assert not to_come(begun, "google/a")
    assert awaited(begun) == 3 * 240
    assert (
        "So far 481 of their 720 answers are in, from three runs (a run is one model at one effort)."
    ) in render_page(begun)
    # A model that is switched off in the file of models gets no run from it.
    off = {"google/a": {**asks["google/a"], "enabled": False}}
    report = _collected(tmp_path, done, off)
    assert not to_come(report, "google/a")
    assert awaited(report) == 480
    assert "All 480 answers are in." in render_page(report)
    assert subject_state(report, "algebra") == "All 2 models finished"
    # Switched off with a run that stopped before its end: no more is expected, and the
    # page does not call the answers all.
    short = [done[0], *done[2:]]
    report = _collected(tmp_path, short, off)
    assert [model.row for model in report.models if stopped(report, model)] == ["google/a"]
    assert awaited(report) == 120 + 240
    found = render_page(report, every_day=True)
    # Another model can still be asked, so the page speaks of these alone.
    assert "360 answers are in, and no more are expected from the models asked so far." in found
    assert "All 360 answers" not in found and "answers are in." not in found
    assert "New answers come every day." not in found
    assert subject_state(report, "algebra") == "All 2 models finished"
    assert subject_state(report, "integral_calc") == "1 of 2 models finished"
    alone = _collected(tmp_path, [done[0]], off)
    assert subject_state(alone, "algebra") == "Every question answered"
    # Its run gets no more answers: the subject is not asked, as its box says.
    assert subject_state(alone, "integral_calc") == "Not asked"
    half = _collected(
        tmp_path, [_part("google/a", "2026-12-21T10:00:00+00:00", {}, wrong=0, right=60)], off
    )
    assert subject_state(half, "algebra") == "Run stopped"
    assert "60 answers are in, and no more are expected from the models asked so far." in (
        render_page(half)
    )


def test_the_table_of_runs_in_progress_names_the_effort(tmp_path: Path) -> None:
    labels = {"google/a": {"name": "Model A", "asks": dict(HIGH)}}
    report = _collected(tmp_path, _three_runs(0), labels)
    waiting = [
        {
            "model": "google/a",
            "name": "Model A",
            "state": "in progress",
            "answered": 120,
            "total": 240,
        },
        {
            "model": "lab/new",
            "name": "New model",
            "state": "not started",
            "answered": 0,
            "total": 240,
        },
    ]
    table = page._progress(waiting, report)
    assert '<span class="who">Model A</span><span class="effort">High effort</span>' in table
    # A model without a label, and a page without a report, have the name alone.
    assert '<th scope="row">New model</th>' in table
    # A model that has no answer yet is named with its effort from the labels of the file.
    file = {"lab/new": {"name": "New model", "asks": {"effort": "max"}}}
    table = page._progress(waiting, report, file)
    assert '<span class="who">New model</span><span class="effort">Max effort</span>' in table
    assert '<span class="who">Model A</span><span class="effort">High effort</span>' in table
    assert '<th scope="row">Model A</th>' in page._progress(waiting)
    plain = _collected(tmp_path, [_three_runs(0)[0], _three_runs(0)[2]], labels)
    assert '<th scope="row">Model A</th>' in page._progress(waiting, plain)


def test_a_practice_question_of_one_model_at_two_efforts() -> None:
    def note(*outcomes: str) -> str:
        replies = [
            Reply("google/a", outcome, "", "", effort=effort)
            for outcome, effort in zip(outcomes, ("high", "", "low"), strict=False)
        ]
        return page._practice_note(SimpleNamespace(replies=replies))

    one = "The one AI model that has answered it so far"
    assert note("correct") == f"{one} was right."
    assert note("correct", "correct") == f"{one} was right."
    assert note("incorrect", "incorrect") == f"{one} gave a wrong answer."
    assert note("correct", "incorrect") == (
        f"{one} was right at one effort and gave a wrong answer at another."
    )
    assert note("declined", "correct") == (
        f"{one} was right at one effort; at another it gave no answer that could be checked."
    )
    assert note("declined", "invalid", "incorrect") == f"{one} gave a wrong answer."
    assert note("declined", "invalid") == f"{one} gave no answer that could be checked."


def test_a_stopped_run_of_a_further_test_is_marked(tmp_path: Path) -> None:
    labels = {"google/a": {"name": "Model A", "asks": dict(HIGH)}, "groq/b": {"name": "Model B"}}
    report = _collected(tmp_path, _three_runs(0), labels)
    runs = {
        "settings": {},
        "simulated": False,
        "log_files": [],
        "created": "2026-12-21T10:00:00+00:00",
        "last_created": "2026-12-21T10:00:00+00:00",
        "tokens": {},
        "unscored": 0,
    }
    pictures = PictureResult(
        model="google/a", picture=None, words=None, levels={}, only_with_picture=None, **runs
    )
    assert stopped(report, pictures) and not continued(report, pictures)
    assert "Default effort, run stopped" in page._name(pictures, report)
    assert page._stopped_note(report, [pictures]) == f"<p>{STOPPED_NOTE}</p>"
    suggestion = SuggestionResult(
        model="google/a",
        expected=60,
        scored=10,
        paired=10,
        complete=False,
        right_without=None,
        right_with=None,
        known=0,
        known_outcomes={},
        took=None,
        subjects={},
        **runs,
    )
    assert stopped(report, suggestion)
    assert "Default effort, run stopped" in page._suggestion_row(suggestion, report)
    # A run with the settings of the file of models goes on, and so does every run of a
    # model whose label does not give them.
    going = PictureResult(
        model="google/a",
        picture=None,
        words=None,
        levels={},
        only_with_picture=None,
        effort="high",
        **{**runs, "settings": dict(HIGH)},
    )
    other = PictureResult(
        model="groq/b", picture=None, words=None, levels={}, only_with_picture=None, **runs
    )
    assert not stopped(report, going) and not stopped(report, other)
    assert "run stopped" not in page._name(going, report)
    assert not page._stopped_note(report, [going, other])


def test_the_news_name_the_run_and_keep_the_keys_of_the_first(tmp_path: Path) -> None:
    parts = [
        _part("google/a", "2026-12-21T10:00:00+00:00", {}, wrong=6, right=54),
        _part("google/a", "2026-12-22T10:00:00+00:00", {}, wrong=0, right=60, first=60),
        _part("google/a", "2026-12-22T10:30:00+00:00", HIGH, wrong=2, right=118),
    ]
    found = events(history(parts, CONDITION), ["algebra"])
    assert [(event.day, event.kind, event.effort, event.original) for event in found] == [
        ("2026-12-22", "answers", "", True),
        ("2026-12-22", "finished", "", True),
        ("2026-12-22", "finished", "high", False),
        ("2026-12-21", "answers", "", True),
    ]
    # The first run of a model keeps the key that it had while it was the only one.
    assert [event.key for event in found] == [
        "2026-12-22/answers//",
        "2026-12-22/finished/google/a/",
        "2026-12-22/finished/google/a@high/",
        "2026-12-21/answers//",
    ]
    second = found[0].answered
    assert [
        (item.model, item.effort, item.answers, item.first, item.original) for item in second
    ] == [
        ("google/a", "", 60, False, True),
        ("google/a", "high", 120, True, False),
    ]
    # The first answers of a second run are not the first answers of the guide.
    report = _collected(tmp_path, parts)
    assert event_words(found[3], report)[1] == (
        "The first answers: 60 from 1 model; 6 of them were wrong."
    )
    assert event_words(found[0], report)[1] == (
        "180 new answers from 1 model; 2 of them were wrong. "
        "First answers from google/a at High effort."
    )
    # A later day on which only a model new to the guide answers: its answers are its first
    # ones, not the first answers to these questions.
    later = [*parts, _part("groq/b", "2026-12-23T10:00:00+00:00", {}, wrong=1, right=9)]
    newest = events(history(later, CONDITION), ["algebra"])[0]
    assert (newest.day, newest.kind) == ("2026-12-23", "answers")
    assert [event.opening for event in found if event.kind == "answers"] == [False, True]
    assert not newest.opening
    assert event_words(newest, _collected(tmp_path, later))[1] == (
        "10 new answers from 1 model; 1 of them was wrong. First answers from groq/b."
    )
    # A question answered wrongly in both runs is one question, from its first day on.
    runs, _ = join_runs(parts, CONDITION)
    assert [sum(a.outcome == "incorrect" for a in run.answers.values()) for run in runs] == [2, 6]
    wrong = first_wrong(runs, lambda model: True)
    assert len(wrong) == 6 and set(wrong.values()) == {"2026-12-21"}


#: The model of the profile weak-integrals as it answers at a higher effort: seldom wrong.
MILD = Profile("weak-integrals", Behaviour(wrong=Fraction(4, 100), declined=Fraction(1, 100)))
WEAK, STEADY = MILD.model, PROFILES["steady"].model


def _ask(profile: Profile, folder: Path, **settings: Any) -> None:
    model = get_model(
        profile.model,
        custom_outputs=responder(profile, load_edition("pilot")),
        memoize=False,
        config=GenerateConfig(**settings),
    )
    [log] = run_eval(
        mostlyright(edition="pilot", subjects="integral_calc"),
        model=model,
        log_dir=str(folder),
        display="none",
    )
    assert log.status == "success"


@pytest.fixture(scope="module")
def folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One simulated model asked the integral questions at two efforts, and a second model.

    At its default effort the first is wrong in three of ten questions; at High, asked
    afterwards, seldom.
    """
    folder = tmp_path_factory.mktemp("efforts")
    assert PROFILES["weak-integrals"].model == WEAK
    _ask(PROFILES["weak-integrals"], folder)
    _ask(MILD, folder, reasoning_effort="high")
    _ask(PROFILES["steady"], folder)
    return folder


def test_the_logs_of_two_efforts_give_two_rows(folder: Path) -> None:
    report = collect(folder)
    assert [(model.model, model.effort) for model in report.models] == [
        (STEADY, ""),
        (WEAK, "high"),
        (WEAK, ""),
    ]
    assert [model.settings for model in report.models] == [{}, dict(HIGH), {}]
    assert report.skipped == []
    by_row = {model.row: model.subjects["integral_calc"] for model in report.models}
    assert all(result.complete and result.scored == 200 for result in by_row.values())
    assert by_row[WEAK].incorrect.count > 4 * by_row[row_key(WEAK, "high")].incorrect.count
    # The warning is the one of the run at the default effort, and says so.
    assert [(item["model"], item["effort"]) for item in report.warnings] == [(WEAK, "")]
    page = render_page(report)
    assert f"<strong>{WEAK} at its default effort</strong> in Integral calculus: " in page
    assert page.count('<tr class="again">') >= 2
    assert f'<span class="who">{WEAK}</span><span class="effort">High effort</span>' in page


def test_the_question_of_the_day_has_the_replies_of_both_runs(folder: Path) -> None:
    parts = read_parts(folder)
    report = collect(folder, parts=parts)
    today = utc_day(max(part.created for part in parts[0]))
    edition = load_edition("pilot")
    found = build_daily(parts[0], report, today=today, edition=edition)
    runs, _ = join_runs(parts[0], report.condition)
    wrong = {
        key for run in runs for key, answer in run.answers.items() if answer.outcome == "incorrect"
    }
    question = found.question
    assert question is not None and question.id in wrong
    # The questions that take turns are those that any run answered wrongly.
    assert question.turns == len(wrong)
    at_default = {key for key, answer in runs[2].answers.items() if answer.outcome == "incorrect"}
    assert runs[2].row == WEAK and at_default < wrong
    assert [(reply.model, reply.effort) for reply in question.replies] == [
        (STEADY, ""),
        (WEAK, "high"),
        (WEAK, ""),
    ]
    for item in found.practice:
        assert [(reply.model, reply.effort) for reply in item.replies] == [
            (STEADY, ""),
            (WEAK, "high"),
            (WEAK, ""),
        ]
    assert len(found.practice) == 200
    page = render_page(report, daily=found, feed_link="feed.xml", every_day=True)
    for text in (
        f'<span class="who">{WEAK}</span><span class="effort">High effort</span>',
        f'<span class="who">{WEAK}</span><span class="effort">Default effort</span>',
        f"Read how {WEAK} at ",
        "So far 600 of their 3,600 answers are in, from three runs (a run is one model at one "
        "effort). New answers come every day.",
        "<dd>2 models, 600 answers checked.</dd>",
    ):
        assert text in page, text
    # The news name the run, and every entry of the feed has an identifier of its own.
    words = " ".join(" ".join(event_words(event, report)) for event in found.events)
    assert f"{WEAK} at High effort" in words and f"{WEAK} at its default effort" in words
    assert f"{STEADY} at" not in words
    feed = ElementTree.fromstring(render_feed(report, found, author="A. Person"))
    ids = [entry.find(f"{ATOM}id").text for entry in feed.findall(f"{ATOM}entry")]
    assert len(ids) == len(set(ids)) == len(found.events)
    # The other pages count two models, with three runs.
    pages = render_site(report, found, site=Site("https://example.org/guide/"))
    subject = next(text for text in pages.values() if "<h1>Integral calculus</h1>" in text)
    assert "All 600 answers are in, from three runs (one model at two efforts)." in subject
    assert '<span class="effort">High effort</span>' in subject
    method = pages["method/index.html"]
    assert "A model can be asked at more than one effort." in method
