"""What a first-time reader finds: a bottom line, the usual course, the chat apps, a syllabus text.

Each sentence is worked out from the report, so each is tested in every state of the data.  The
states are made of logs of invented models, so that each of them can be reached.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import fields, is_dataclass, replace
from html import escape, unescape
from pathlib import Path
from typing import Any

import pytest

from mostlyright.edition import QUESTION_FILE_GENERATOR
from mostlyright.page import (
    EFFORT_NOTE,
    INCOMPLETE_NOTE,
    STOPPED_NOTE,
    US_COURSE_NAMES,
    Site,
    course_legend,
    more_tests,
    render_page,
    render_waiting_page,
    subject_state,
    subject_tiles,
)
from mostlyright.report import (
    Condition,
    CourseReport,
    GraphReport,
    GraphResult,
    Part,
    PictureReport,
    PictureResult,
    ReadersReport,
    ReadersRun,
    Report,
    Share,
    SuggestionReport,
    SuggestionResult,
    collect,
    rules_record,
    suggestion_rules_record,
)
from mostlyright.site import US_COURSES, render_site

from .test_readers_pages import _missing, _Read
from .test_true_sentences import (
    ALGEBRA,
    LAST,
    PLANE,
    SURE,
    _fewest,
    _geometry,
    _notes,
    _report,
    _site,
    _whole,
)
from .test_unfinished_runs import HARDER, HIGH, INTEGRAL, _part, _text

NOTHING_YET = (
    "In this table no model has an answer to all 200 questions yet, so none can have a warning."
)
NO_WARNING = "No model has a warning here."
WARNED = "a warning here: more than 10% of its answers were wrong."
#: What a run is, where the word first stands on a page.
RUN = "(a run is one model at one effort)"
TOO_FEW = "The guide gives no warning on fewer than 100 questions."


# The bottom line of the page of a subject.


def _bottom_line(page: str) -> str:
    """Return the paragraph right under the lead of the page of a subject."""
    [found] = re.findall(r'<p class="lead">.*?</p><p class="bottom-line">(.*?)</p>', page)
    return _text(found)


def _runs(answers: list[dict[str, Any]], **options: Any) -> list[Part]:
    """Return a log for each of some models, with these answers to the questions of algebra."""
    return [
        _part(f"lab/{number:02d}", **{**options, **counts}) for number, counts in enumerate(answers)
    ]


def _boxes(page: str) -> tuple[int, int, int, int]:
    """Return what the first table of a page shows: how many runs have a share, how many are
    marked as leading and with a warning, and how many are said to be beyond comparison."""
    table = page[page.index('<table class="card') : page.index("</table>")]
    return (
        table.count('<span class="score">'),
        table.count("mark-lead"),
        table.count("mark-warn"),
        table.count("too many unreadable replies to be compared"),
    )


ONE = {"right": 200}
OFTEN = {"right": 150, "wrong": 50}
STATES: list[tuple[list[dict[str, Any]], str, tuple[int, int, int, int]]] = [
    # No finished run.
    (
        [{"right": 150}, {"right": 120, "wrong": 30}],
        NOTHING_YET,
        (0, 0, 0, 0),
    ),
    # One finished run: a model alone in a subject is no group.
    (
        [ONE, {"right": 199}],
        f"lab/00 has answered all 200 questions and got every one right. {NO_WARNING}",
        (1, 0, 0, 0),
    ),
    (
        [{"right": 195, "wrong": 5}],
        f"lab/00 has answered all 200 questions and gave 5 wrong answers. {NO_WARNING}",
        (1, 0, 0, 0),
    ),
    # What is no right answer is named for what it is.
    (
        [{"right": 196, "wrong": 1, "declined": 2, "unread": 1}],
        "lab/00 has answered all 200 questions and gave 1 wrong answer and 1 unreadable answer and "
        f"declined 2 questions. {NO_WARNING}",
        (1, 0, 0, 0),
    ),
    (
        [OFTEN],
        f"lab/00 has answered all 200 questions and gave 50 wrong answers. It has {WARNED}",
        (1, 0, 1, 0),
    ),
    # Every finished run is in the leading group: the words count the runs without a wrong
    # answer and name the others.
    (
        [ONE, {"right": 199, "wrong": 1}],
        "Of the two models that have answered all 200 questions, one got every one right. lab/01 "
        f"gave 1 wrong answer. {NO_WARNING}",
        (2, 2, 0, 0),
    ),
    (
        [ONE, ONE, {"right": 199, "wrong": 1}, {"right": 20}],
        "Of the three models that have answered all 200 questions, two got every one right. lab/02 "
        f"gave 1 wrong answer. {NO_WARNING}",
        (3, 3, 0, 0),
    ),
    (
        [ONE, ONE],
        f"Both models that have answered all 200 questions got every one right. {NO_WARNING}",
        (2, 2, 0, 0),
    ),
    (
        [ONE] * 11,
        f"All 11 models that have answered all 200 questions got every one right. {NO_WARNING}",
        (11, 11, 0, 0),
    ),
    # Not every one is, and no run is without a wrong answer.
    (
        [{"right": 198, "wrong": 2}, {"right": 185, "wrong": 15}, {"right": 184, "wrong": 16}],
        "None of the three models that have answered all 200 questions got every one right. lab/02 "
        "gave 16 wrong answers; lab/01 gave 15 wrong answers; lab/00 gave 2 wrong answers. "
        f"{NO_WARNING}",
        (3, 1, 0, 0),
    ),
    # Beyond three, the runs that did not get every question right are not named.
    (
        [ONE, *[{"right": 199, "wrong": 1}] * 4],
        "Of the five models that have answered all 200 questions, one got every one right. "
        f"{NO_WARNING}",
        (5, 5, 0, 0),
    ),
    # Warnings: up to three runs by name, then how many.
    (
        [ONE, {"right": 199, "wrong": 1}, OFTEN],
        "Of the three models that have answered all 200 questions, one got every one right. lab/02 "
        f"gave 50 wrong answers; lab/01 gave 1 wrong answer. lab/02 has {WARNED}",
        (3, 2, 1, 0),
    ),
    (
        [ONE, ONE, ONE, OFTEN],
        "Of the four models that have answered all 200 questions, three got every one right. "
        f"lab/03 gave 50 wrong answers. lab/03 has {WARNED}",
        (4, 3, 1, 0),
    ),
    (
        [ONE, *[OFTEN] * 3],
        "Of the four models that have answered all 200 questions, one got every one right. lab/01 "
        "gave 50 wrong answers; lab/02 gave 50 wrong answers; lab/03 gave 50 wrong answers. "
        f"lab/01, lab/02 and lab/03 have {WARNED.replace('its', 'their')}",
        (4, 1, 3, 0),
    ),
    (
        [ONE, *[OFTEN] * 4],
        "Of the five models that have answered all 200 questions, one got every one right. Four of "
        f"the five models have {WARNED.replace('its', 'their')}",
        (5, 1, 4, 0),
    ),
    # A leading group says which runs did best, not that they did well: the warnings stand here.
    (
        [OFTEN] * 4,
        "None of the four models that have answered all 200 questions got every one right. All "
        f"four models have {WARNED.replace('its', 'their')}",
        (4, 4, 4, 0),
    ),
    # A run with too many unreadable replies has no place in the leading group or outside it.
    (
        [ONE, ONE, {"right": 189, "unread": 11}],
        "Of the three models that have answered all 200 questions, two got every one right. lab/02 "
        f"gave 11 unreadable answers. {NO_WARNING}",
        (3, 2, 0, 1),
    ),
    (
        [*[{"right": 180, "wrong": 20}] * 3, {"right": 189, "unread": 11}],
        "None of the four models that have answered all 200 questions got every one right. "
        f"{NO_WARNING}",
        (4, 3, 0, 1),
    ),
    (
        [ONE, {"right": 160, "wrong": 40}, *[{"right": 180, "unread": 20}] * 2],
        "Of the four models that have answered all 200 questions, one got every one right. lab/01 "
        "gave 40 wrong answers; lab/02 gave 20 unreadable answers; lab/03 gave 20 unreadable "
        f"answers. lab/01 has {WARNED}",
        (4, 1, 1, 2),
    ),
    # With one model left to compare there is no group, as in the table.
    (
        [{"right": 199, "wrong": 1}, {"right": 188, "wrong": 1, "unread": 11}],
        "Neither of the two models that have answered all 200 questions got every one right. "
        "lab/01 gave 1 wrong answer and 11 unreadable answers; lab/00 gave 1 wrong answer. "
        f"{NO_WARNING}",
        (2, 0, 0, 1),
    ),
]


@pytest.mark.parametrize(("answers", "words", "boxes"), STATES)
def test_the_page_of_a_subject_begins_with_what_the_guide_decides_in_it(
    tmp_path: Path,
    answers: list[dict[str, Any]],
    words: str,
    boxes: tuple[int, int, int, int],
) -> None:
    page = _site(_report(tmp_path, *_runs(answers), labels={}))[ALGEBRA]
    said = _bottom_line(page)
    assert said == words
    # The warnings are those that the table beside the sentences marks.
    assert _boxes(page) == boxes
    assert ("has a warning here: " in said or "have a warning here: " in said) == bool(boxes[2])
    # No term stands here that a student has to look up, but for the warning, which is linked.
    assert not re.search(r"leading|interval|finished|\brun\b", said)
    line = page[page.index('<p class="bottom-line">') :]
    linked = '<a href="#card-legend">warning</a>' in line[: line.index("</p>")]
    assert linked == bool(boxes[0]) and 'id="card-legend"' in page


def test_the_rest_of_what_is_known_of_a_subject_stands_under_its_table(tmp_path: Path) -> None:
    page = _site(_report(tmp_path, *_runs([ONE, ONE]), labels={}))[ALGEBRA]
    order = [
        page.index(found)
        for found in (
            '<p class="lead">',
            '<p class="bottom-line">',
            "The questions of this subject cover ",
            '<table class="card',
            '<p class="found-note">',
        )
    ]
    assert order == sorted(order)
    before = _text(page[: order[3]])
    assert "leading group:" not in before and "95% interval" not in before


@pytest.mark.parametrize(
    ("each", "answers", "words"),
    [
        (
            100,
            [{"right": 100}, {"right": 99, "wrong": 1}],
            "Of the two models that have answered all 100 questions, one got every one right. "
            f"lab/01 gave 1 wrong answer. {NO_WARNING}",
        ),
        (
            99,
            [{"right": 99}, {"right": 98, "wrong": 1}],
            "Of the two models that have answered all 99 questions, one got every one right. "
            f"lab/01 gave 1 wrong answer. {TOO_FEW}",
        ),
        (
            40,
            [{"right": 10, "wrong": 2}],
            f"In this table no model has an answer to all 40 questions yet. {TOO_FEW}",
        ),
        (
            2,
            [{"right": 2}, {"right": 1, "wrong": 1}],
            "Of the two models that have answered both questions, one got both right. lab/01 gave "
            f"1 wrong answer. {TOO_FEW}",
        ),
        (1, [{"right": 1}], f"lab/00 has answered the one question and got it right. {TOO_FEW}"),
        (
            1,
            [{"right": 0, "wrong": 1}] * 2,
            "Neither of the two models that have answered the one question got it right. lab/00 "
            f"gave 1 wrong answer; lab/01 gave 1 wrong answer. {TOO_FEW}",
        ),
    ],
)
def test_the_number_of_questions_is_that_of_the_subject(
    tmp_path: Path, each: int, answers: list[dict[str, Any]], words: str
) -> None:
    page = _site(_report(tmp_path, *_runs(answers, each=each), labels={}))[ALGEBRA]
    assert _bottom_line(page) == words
    # The interval stands in the note under the table, and only when the guide decides.
    counts = _text(page[page.index('id="counts"') :])
    if each < 100:
        assert _boxes(page)[1:] == (0, 0, 0)
        assert "95% interval of the share" not in page
        last = (
            f"on {'this question' if each == 1 else 'these questions'}, not every use of a model."
        )
        assert all(note.endswith(last) for note in _notes(page))
        assert len(_notes(page)) == ("no model has an answer" not in words)
    else:
        assert "on 100 questions, the 95% interval of the share of wrong answers is 0.0–3.7%." in (
            _text(page)
        )
        assert "0.0–3.7%" in counts


def test_a_subject_without_an_answer_has_a_summary_that_claims_nothing(tmp_path: Path) -> None:
    pages = _site(_report(tmp_path, _part("google/a", right=200)))
    page = pages["subjects/integral_calc/index.html"]
    assert "No model has answered a question of this subject yet." in page
    assert _bottom_line(page) == NOTHING_YET and not _notes(page)


def test_the_name_of_a_model_with_a_warning_is_shown_as_it_is(tmp_path: Path) -> None:
    labels = {"google/a": {"name": "A <1> & more"}}
    report = _report(tmp_path, _part("google/a", right=150, wrong=50), labels=labels)
    page, name = _site(report)[ALGEBRA], escape("A <1> & more")
    assert (
        f'<p class="bottom-line">{name} has answered all 200 questions and gave 50 wrong answers. '
        'It has a <a href="#card-legend">warning</a> here: '
    ) in page
    assert "<1>" not in page
    # So is one outside the leading group, in the note, and one with a warning further down.
    more = [_part("groq/b", right=200), _part("google/a", right=150, wrong=50, condition=HARDER)]
    report = _report(tmp_path, _part("google/a", right=150, wrong=50), *more, labels=labels)
    page = _site(report)[ALGEBRA]
    assert f"Outside it is {name}, which gave 50 wrong answers." in page
    assert f"On the harder questions, further down this page, {name} has a warning." in page
    assert "<1>" not in page


def test_an_interval_is_told_only_when_the_runs_share_it(tmp_path: Path) -> None:
    report = _report(tmp_path, *_runs([ONE, ONE, {"right": 195, "wrong": 5}]), labels={})

    def note() -> str:
        return _notes(_site(report)[ALGEBRA])[0]

    assert SURE in note()
    # A run with a wrong answer has another interval, and does not count here.
    report.models[2].subjects["algebra"].incorrect = Share(5, 150, 0.033, 0.014, 0.076)
    assert SURE in note()
    report.models[1].subjects["algebra"].incorrect = Share(0, 150, 0.0, 0.0, 0.025)
    assert "interval" not in note() and note().endswith(LAST)


def test_a_run_that_has_stopped_counts_where_it_has_every_answer(tmp_path: Path) -> None:
    labels = {
        "google/a": {"name": "Model A", "asks": dict(HIGH)},
        "groq/b": {"name": "Model B", "asks": {}, "enabled": False},
    }
    stopped = [_part("google/a", right=150, wrong=50), _part("google/a", "integral_calc", right=50)]
    pages = _site(
        _report(tmp_path, *stopped, _part("google/a", right=9, settings=HIGH), labels=labels)
    )
    assert _bottom_line(pages[ALGEBRA]) == (
        "Model A at its default effort has answered all 200 questions and gave 50 wrong answers. "
        f"It has {WARNED}"
    )
    assert _notes(pages[ALGEBRA]) == [
        "This describes this model at one effort on these questions, not every use of a model."
    ]
    # Its row says that the run has stopped only where it lacks an answer.
    assert "Default effort, run stopped" not in pages[ALGEBRA]
    assert "Default effort, run stopped" in pages[INTEGRAL]
    # The other subject still waits for the run that goes on.
    assert _bottom_line(pages[INTEGRAL]) == NOTHING_YET
    # Once no run goes on, nothing is said to be still to come.
    labels["google/a"]["enabled"] = False
    page = _site(_report(tmp_path, *stopped, labels=labels))[INTEGRAL]
    assert _bottom_line(page) == NOTHING_YET.replace(" yet,", ",")


def test_a_new_method_version_leaves_no_untrue_word_on_the_older_runs(tmp_path: Path) -> None:
    # The further sets keep the logs of the older version in the folder, and do not use them.
    whole = [_geometry("google/a", PLANE), _geometry("groq/b", PLANE)]
    older = [
        replace(
            part,
            log_file=f"older-{part.log_file}",
            condition=replace(part.condition, method_version="0.1"),
        )
        for part in whole
    ]
    guide = [*_whole("google/a"), *_whole("groq/b")]
    begun = _geometry("google/a", PLANE, right=30)
    report = _report(tmp_path, *guide, *older, begun)
    assert [one["why"] for one in report.skipped] == ["another edition or condition"] * 2
    # Two models have answered every question, so the page speaks of its table alone.
    said = _bottom_line(_site(report)[f"subjects/{PLANE}/index.html"])
    assert said == NOTHING_YET and said.startswith("In this table no model ")


def test_the_words_speak_of_runs_where_a_model_has_more_than_one(tmp_path: Path) -> None:
    labels = {"google/a": {"name": "Model A", "asks": dict(HIGH)}}
    both = [_part("google/a", right=200), _part("google/a", right=200, settings=HIGH)]
    page = _site(_report(tmp_path, *both, labels=labels))[ALGEBRA]
    assert _bottom_line(page) == (
        f"Both runs that have answered all 200 questions got every one right {RUN}. {NO_WARNING}"
    )
    # Two runs of one model are no group.
    assert _boxes(page) == (2, 0, 0, 0)
    low = _part("google/a", right=150, wrong=50, settings=HIGH)
    page = _site(_report(tmp_path, both[0], low, _part("groq/b", right=200), labels=labels))[
        ALGEBRA
    ]
    assert _bottom_line(page) == (
        f"Of the three runs that have answered all 200 questions, two got every one right {RUN}. "
        f"Model A at High effort gave 50 wrong answers. Model A at High effort has {WARNED}"
    )
    # A run that has begun counts too: what is true of a model at one effort may not be so at
    # the other.
    begun = _part("google/a", right=20, settings=HIGH)
    page = _site(_report(tmp_path, both[0], begun, labels=labels))[ALGEBRA]
    assert _bottom_line(page) == (
        "Model A at its default effort has answered all 200 questions and got every one right. "
        f"{NO_WARNING}"
    )


def test_a_page_says_what_a_run_is_before_it_speaks_of_runs(tmp_path: Path) -> None:
    labels = {"google/a": {"name": "Model A", "asks": dict(HIGH)}}
    low = {"right": 199, "wrong": 1}
    whole = [*_whole("google/a"), *_whole("groq/b")]
    for parts in (
        [*whole, *_whole("google/a", settings=HIGH)],
        [*whole, _part("google/a", right=20, settings=HIGH)],
        # Only the harder questions, further down the page, have a second run.
        [
            *whole,
            _part("google/a", condition=HARDER, **low),
            _part("groq/b", condition=HARDER, **low),
            _part("google/a", right=200, settings=HIGH, condition=HARDER),
        ],
    ):
        pages = _site(_report(tmp_path, *parts, labels=labels))
        for path in ("index.html", ALGEBRA):
            page = pages[path]
            # The lines on the answers so far, the summary of a subject and the notes under tables.
            told = [
                _text(one)
                for one in re.findall(
                    r'(?:<p class="(?:so-far|bottom-line)">|</table></div><p class="found-note">)'
                    r"(.*?)</p>",
                    page,
                    re.DOTALL,
                )
            ]
            speak = [one for one in told if re.search(r"\bruns\b", one)]
            assert speak, path
            assert RUN in speak[0] or "runs (one model at two efforts)" in speak[0], (path, speak)
            assert _text(page).count(RUN) <= 1, (path, speak)


def test_a_warning_on_the_other_questions_of_the_page_is_told_as_one_on_them(
    tmp_path: Path,
) -> None:
    guide = [*_whole("google/a"), *_whole("groq/b"), *_whole("lab/c")]
    harder = "On the harder questions, further down this page, {} a warning."
    for warned, told in (
        ([], ""),
        (["lab/c"], harder.format("Model C has")),
        (["groq/b", "lab/c"], harder.format("Model B and Model C have")),
        # Beyond three runs the sentence counts the models.
        ([f"lab/{number}" for number in range(4)], harder.format("four models have")),
    ):
        more = [_part(model, condition=HARDER, **OFTEN) for model in warned]
        more.append(_part("google/a", "integral_calc", condition=HARDER, **OFTEN))
        pages = _site(_report(tmp_path, *guide, *more))
        said = _bottom_line(pages[ALGEBRA])
        assert said.startswith("All three models that have answered all 200 questions got every ")
        assert f"{NO_WARNING} {told}".strip() == said[said.index(NO_WARNING) :]
        # The warning in the other subject is on the page of that subject.
        integral = _bottom_line(pages["subjects/integral_calc/index.html"])
        assert integral.endswith(f"{NO_WARNING} {harder.format('Model A has')}")
    # It is told as well while no model has finished the questions of the guide's own.
    parts = [_part("lab/c", right=30), _part("lab/c", condition=HARDER, **OFTEN)]
    assert _bottom_line(_site(_report(tmp_path, *parts))[ALGEBRA]) == (
        f"{NOTHING_YET} {harder.format('Model C has')}"
    )


def test_a_set_that_fewer_models_have_answered_counts_its_own_runs(tmp_path: Path) -> None:
    guide = [*_whole("google/a"), *_whole("groq/b"), *_whole("lab/c")]
    geometry = [_geometry("google/a", PLANE), _geometry("groq/b", PLANE)]
    pages = _site(_report(tmp_path, *guide, *geometry))
    page = pages[f"subjects/{PLANE}/index.html"]
    assert "How often two AI models answered the 200 questions of this subject right" in (
        _text(page)
    )
    assert _bottom_line(page) == (
        f"Both models that have answered all 200 questions got every one right. {NO_WARNING}"
    )
    assert _bottom_line(pages["subjects/solid_geometry/index.html"]) == NOTHING_YET


def _from_a_file(tmp_path: Path) -> Report:
    """Return the report on an edition that a teacher made from a file of questions."""
    course = Condition("my-course", "7" * 64, QUESTION_FILE_GENERATOR, "1", "0.2", True)
    parts = _runs([ONE, {"right": 199, "wrong": 1}, {"right": 150, "wrong": 50}], condition=course)
    return collect(tmp_path, parts=(parts, []))


def test_an_edition_made_from_a_question_file_has_the_same_bottom_line(tmp_path: Path) -> None:
    assert _bottom_line(_site(_from_a_file(tmp_path))[ALGEBRA]) == next(
        words for answers, words, boxes in STATES if boxes == (3, 2, 1, 0)
    )


def test_every_page_of_a_subject_has_one_bottom_line_and_no_other_page_has_it(
    tmp_path: Path,
) -> None:
    pages = _site(_report(tmp_path, *_whole("google/a"), _geometry("google/a", PLANE)))
    for path, page in pages.items():
        assert page.count('class="bottom-line"') == path.startswith("subjects/"), path
        if path.startswith("subjects/"):
            said = _bottom_line(page)
            # It reports and does not advise; it stands above the table, also on a phone.
            assert not re.search(r"\b(use this|avoid|recommend|best model|should)\b", said), said
            assert page.index('class="bottom-line"') < page.index('class="board"')
            # How far the answers are stands under the table, where it moves nothing down.
            order = ('<table class="card card-one"', "</table>", 'class="so-far"', 'class="meta"')
            places = [page.index(words) for words in order]
            assert places == sorted(places) and page.count('class="so-far"') == 1, path


# The subject cards of the main page.


def _cards(page: str, css: str = "pick-list tiles") -> dict[str, str]:
    """Return the words of each card of a list of subjects, by its address.

    The words are as they stand in the page, with the marks that only a screen reader hears.
    """
    lists = re.findall(rf'<ul class="{css}">(.*?)</ul>', page, re.DOTALL)
    found = re.findall(r'<li><a href="([^"]*)">(.*?)</a></li>', "".join(lists), re.DOTALL)
    return {address: re.sub(r"<[^>]+>", "", card) for address, card in found}


def test_the_course_on_a_card_stands_in_the_sentence_of_the_subject() -> None:
    assert set(US_COURSE_NAMES) == set(US_COURSES)
    for key, courses in US_COURSE_NAMES.items():
        sentence = US_COURSES[key]
        assert "usually belong to" in sentence
        # The courses that the sentence names first: up to its first comma or semicolon that
        # does not stand inside the name of the card, or to its full stop.
        rest = sentence.split("usually belong to ", 1)[1]
        assert rest.startswith(courses), (key, rest)
        assert rest[len(courses)] in ".,;", (key, rest)


def test_each_card_names_the_usual_course_and_a_question_file_has_none(tmp_path: Path) -> None:
    report = _report(tmp_path, *_whole("google/a"), *_whole("groq/b"))
    every = [
        {"key": key, "name": key.replace("_", " "), "questions": 200} for key in US_COURSE_NAMES
    ]
    full = replace(report, subjects=every)
    cards = _cards(subject_tiles(full, lambda key: key))
    assert list(cards) == list(US_COURSE_NAMES)
    for key, card in cards.items():
        # What the questions cover comes before the course, and how far the models are after it.
        state = subject_state(full, key)
        assert card.endswith(f". In the US usually: {US_COURSE_NAMES[key]}. {state}"), card
    file = replace(
        report,
        subjects=every,
        condition=replace(report.condition, generator_version=QUESTION_FILE_GENERATOR),
    )
    cards = _cards(subject_tiles(file, lambda key: key))
    assert len(cards) == len(US_COURSE_NAMES)
    assert not any("US" in card or "usually" in card for card in cards.values())
    for page in _site(_from_a_file(tmp_path)).values():
        assert "In the US usually" not in page and "In US colleges" not in page


def test_the_cards_of_the_further_sets_name_their_courses(tmp_path: Path) -> None:
    pages = _site(_report(tmp_path, *_whole("google/a"), _geometry("google/a", PLANE)))
    cards = _cards(pages["index.html"])
    assert {
        address: re.findall(r"In the US usually: ([^.]*)\. ", card)
        for address, card in cards.items()
    } == {
        "subjects/algebra/": ["Linear Algebra"],
        "subjects/integral_calc/": ["Calculus I and Calculus II"],
        "subjects/plane_geometry/": ["high-school Geometry"],
        "subjects/solid_geometry/": ["high-school Geometry"],
    }


@pytest.mark.parametrize(
    ("answers", "state"),
    [
        ([{"right": 200}, {"right": 150}], "In progress: answers from 2 of 2 models"),
        ([{"right": 150}, {"right": 0}], "In progress: answers from 1 of 2 models"),
        ([{"right": 200}, {"right": 200}], "All 2 models finished"),
        ([{"right": 0}, {"right": 0}], "Not asked yet"),
        ([{"right": 150}], "In progress"),
        ([{"right": 200}], "Every question answered"),
    ],
)
def test_the_state_of_a_subject_does_not_sound_finished_while_it_is_not(
    tmp_path: Path, answers: list[dict[str, int]], state: str
) -> None:
    began = [_part(f"lab/{number:02d}", "integral_calc", right=1) for number in range(len(answers))]
    report = _report(tmp_path, *_runs(answers), *began, labels={})
    pages = _site(report)
    assert subject_state(report, "algebra") == state
    assert _cards(pages["index.html"])["subjects/algebra/"].endswith(f". {state}")
    # The lists of the other subjects say the same.
    others = _cards(pages["subjects/integral_calc/index.html"], "mini")
    assert others == {"../../subjects/algebra/": f"Algebra: {state}"}


@pytest.mark.parametrize(
    ("second", "third", "state"),
    [
        ({"right": 200}, None, "All 2 models have a finished run"),
        ({"right": 200}, {"right": 200}, "All 3 models have a finished run"),
        # The model of these runs is switched off: what is missing never comes.
        ({"right": 200}, {"right": 150, "off": True}, "2 of 3 models have a finished run"),
        ({"right": 150, "off": True}, None, "1 of 2 models has a finished run"),
        # Somebody is still being asked.
        ({"right": 150}, None, "In progress: answers from 2 of 2 models"),
    ],
)
def test_a_tile_does_not_say_that_a_model_has_finished_while_a_run_of_it_has_not(
    tmp_path: Path, second: dict[str, Any], third: dict[str, Any] | None, state: str
) -> None:
    # The first model has every answer at high effort, and has stopped at its default effort.
    labels = {"lab/0": {"name": "Model 0", "asks": dict(HIGH)}}
    parts = [_part("lab/0", right=150), _part("lab/0", right=200, settings=HIGH)]
    for name, counts in (("lab/1", second), ("lab/2", third)):
        if counts is not None:
            off = {"asks": dict(HIGH), "enabled": False} if counts.get("off") else {}
            labels[name] = {"name": name, **off}
            parts.append(_part(name, right=counts["right"]))
    report = _report(tmp_path, *parts, labels=labels)
    meant = (
        "A model has a finished run in a subject when it has answered every question there at one "
        "effort."
    )
    assert subject_state(report, "algebra") == state
    main = _site(report)["index.html"]
    assert _cards(main)["subjects/algebra/"].endswith(f". {state}")
    assert _text(main).count(meant) == ("a finished run" in state)


# What the marks of a table say, and the words after a name.

TICK = (
    "This mark stands for the leading group of a subject, not for a right answer: see what the "
    "marks say."
)
COMMAND = (
    "(command line) after a name: the guide asked the model through the command-line program of "
    "its maker. A chat app with the same model may answer differently."
)


def _parts(page: str) -> dict[str, str]:
    """Return the words before each table of several subjects on the main page, by its part."""
    found, start = {}, page.index('<h2 class="card-head"')
    for place in re.finditer(r'<div class="card-scroll"><table class="card"', page):
        before = page[start : place.start()]
        [title] = re.findall(r'<h2 class="card-head" id="([^"]*)"', before)
        found[title], start = _text(before).replace(" .", "."), place.end()
    return found


def test_a_line_above_each_table_with_a_tick_says_what_the_tick_is_not(tmp_path: Path) -> None:
    whole = [*_whole("google/a"), *_whole("groq/b")]
    more = [*(_part(model, right=200, condition=HARDER) for model in ("google/a", "groq/b"))]
    pages = _site(_report(tmp_path, *whole, *more, _geometry("google/a", PLANE)))
    page, parts = pages["index.html"], _parts(pages["index.html"])
    # The table of geometry has one model, so no group is marked in it.
    ticks = {title: words.endswith(TICK) for title, words in parts.items()}
    assert ticks == {"results": True, "harder-title": True, "geometry-title": False}
    assert _text(page).replace(" .", ".").count(TICK) == 2
    assert '<a href="#card-legend">what the marks say</a>' in page and 'id="card-legend"' in page
    # On the page of a subject the words of the mark stand in its box on every screen.
    assert "This mark stands for" not in pages[ALGEBRA]
    # Without a group there is no tick: one model alone, and subjects with few questions.
    for parts in (_whole("google/a"), _runs([{"right": 40}] * 2, each=40)):
        assert "This mark stands for" not in _site(_report(tmp_path, *parts))["index.html"]


def test_the_key_says_how_many_unreadable_replies_a_leading_group_allows(tmp_path: Path) -> None:
    answers = [ONE, ONE, {"right": 189, "unread": 11}]
    [key] = _keys(_site(_report(tmp_path, *_runs(answers), labels={}))[ALGEBRA])
    assert (
        "It is marked once at least two models have answered every question of the subject, each "
        "with at most 5% of its replies unreadable."
    ) in _text(key)


def test_the_key_explains_a_stopped_run_of_any_table_of_its_page(tmp_path: Path) -> None:
    labels = {"google/a": {"name": "Model A", "asks": dict(HIGH)}, "groq/b": {"name": "Model B"}}
    guide = [*_whole("google/a", settings=HIGH), *_whole("groq/b")]
    # Only the harder questions have a run that has stopped, in one of the two subjects.
    halted = [
        _part("google/a", right=150, condition=HARDER),
        _part("google/a", "integral_calc", right=200, condition=HARDER),
        _part("google/a", right=9, settings=HIGH, condition=HARDER),
    ]
    pages = _site(_report(tmp_path, *guide, *halted, labels=labels))
    for path, told in (("index.html", True), (ALGEBRA, True), (INTEGRAL, False)):
        assert ("run stopped" in pages[path]) is told, path
        [key] = _keys(pages[path])
        assert (f"{STOPPED_NOTE} {INCOMPLETE_NOTE}" in key) is told, path
    [key] = _keys(_site(_report(tmp_path, *guide, labels=labels))["index.html"])
    assert "Run stopped" not in key


@pytest.mark.parametrize(
    ("label", "told"),
    [
        ({"name": "Model A (command line)", "cost": "plan"}, True),
        ({"name": "Model A", "cost": "plan"}, False),
        ({"name": "Model A", "cost": "free"}, False),
    ],
)
def test_the_key_explains_the_words_command_line_where_a_name_has_them(
    tmp_path: Path, label: dict[str, str], told: bool
) -> None:
    labels = {"google/a": label, "groq/b": {"name": "Model B", "cost": "free"}}
    parts = [*_whole("google/a"), *_whole("groq/b"), _geometry("groq/b", PLANE)]
    pages = _site(_report(tmp_path, *parts, labels=labels))
    for path in ("index.html", ALGEBRA, INTEGRAL):
        [key] = _keys(pages[path])
        assert _text(pages[path]).count(COMMAND) == _text(key).count(COMMAND) == told, path
    # The set of geometry has no answer of that model, so its page does not name it.
    assert COMMAND not in _text(pages[f"subjects/{PLANE}/index.html"])
    # The model may stand only in the table of a further set.
    parts = [*_whole("groq/b"), _part("google/a", right=200, condition=HARDER)]
    pages = _site(_report(tmp_path, *parts, labels=labels))
    for path in ("index.html", ALGEBRA):
        assert label["name"] in pages[path]
        assert _text(pages[path]).count(COMMAND) == told, path


def test_the_key_of_a_course_explains_the_words_after_a_name(tmp_path: Path) -> None:
    course = _runs([{"right": 2}, {"right": 3}], each=3)
    plain = {"lab/00": {"name": "Model A"}, "lab/01": {"name": "Model B"}}
    named = {**plain, "lab/01": {"name": "Model B (command line)", "cost": "plan"}}
    # The first model is asked with other settings now, so its run gets no more answers.
    halted = {**plain, "lab/00": {"name": "Model A", "asks": dict(HIGH)}}
    for labels, told, not_told in (
        (plain, "", (COMMAND, STOPPED_NOTE)),
        (named, COMMAND, (STOPPED_NOTE,)),
        (halted, STOPPED_NOTE, (COMMAND,)),
    ):
        key = _text(course_legend(_report(tmp_path, *course, labels=labels)))
        assert key.startswith("With fewer than 100 exercises in a subject, the table gives counts:")
        assert told in key and not any(words in key for words in not_told)


@pytest.mark.parametrize(
    ("questions", "words"),
    [
        (1, "With only 1 question in a subject, the table gives counts: "),
        (40, "With only 40 questions in a subject, the table gives counts: "),
        (None, "With fewer than 100 questions in a subject, the table gives counts: "),
    ],
)
def test_the_key_of_a_small_table_says_why_it_gives_counts(
    tmp_path: Path, questions: int | None, words: str
) -> None:
    parts = _runs([{"right": questions or 40}], each=questions or 40)
    if questions is None:
        parts[0].edition_subjects = {"algebra": 40, "integral_calc": 30}
    for path in ("index.html", ALGEBRA):
        [key] = _keys(_site(_report(tmp_path, *parts))[path])
        assert f"{words}a percentage, a leading group or a warning needs at least 100." in key


@pytest.mark.parametrize(
    ("guide", "asked", "words"),
    [
        ("abc", "a", "One of the guide’s three models has been asked so far."),
        ("abc", "ab", "Two of the guide’s three models have been asked so far."),
        ("abc", "abc", "All three models of the guide have been asked."),
        ("ab", "ab", "Both models of the guide have been asked."),
        ("a", "a", "The one model of the guide has been asked."),
        # A model that has answered this test alone is one of the guide too.
        ("a", "ab", "Both models of the guide have been asked."),
    ],
)
def test_the_tile_of_a_further_test_counts_the_models_of_the_guide(
    tmp_path: Path, guide: str, asked: str, words: str
) -> None:
    names = {"a": "google/a", "b": "groq/b", "c": "lab/c"}
    when = {"created": "2026-12-21T10:00:00+00:00", "last_created": "2026-12-21T10:00:00+00:00"}
    empty = {"picture": None, "words": None, "only_with_picture": None, "settings": {}, **when}
    empty |= {"simulated": False, "log_files": [], "tokens": {}, "unscored": 0}
    rules = suggestion_rules_record()
    report = replace(
        _report(tmp_path, *(log for name in guide for log in _whole(names[name]))),
        pictures=PictureReport(
            "1", rules, 9, [PictureResult(names[name], **empty, levels={}) for name in asked], [], 0
        ),
        graphs=GraphReport(
            "1", rules, 9, [GraphResult(names[name], **empty, kinds={}) for name in asked], [], 0
        ),
    )
    page = render_page(report, site=Site())
    states = re.findall(r'<span class="more-state">(.*?)</span>', page, re.DOTALL)
    assert [_text(state) for state in states] == [f"{words} No warning can be given yet."] * 2


@pytest.mark.parametrize(
    ("warnings", "tested", "words"),
    [
        (0, 0, "No warning can be given yet."),
        (0, 3, "No warning from this test."),
        (1, 3, "One warning from this test."),
        (12, 14, "12 warnings from this test."),
    ],
)
def test_the_tile_of_a_further_test_says_how_many_warnings_it_has_given(
    tmp_path: Path, warnings: int, tested: int, words: str
) -> None:
    given = [{"model": "google/a", "effort": ""}] * warnings
    pictures = PictureReport("1", suggestion_rules_record(), 9, [], given, tested)
    tiles = more_tests(replace(_report(tmp_path, *_whole("google/a")), pictures=pictures))
    [state] = re.findall(r'<span class="more-state">(.*?)</span>', tiles, re.DOTALL)
    assert _text(state).endswith(f". {words}")


# The models of the guide, and their chat apps.

USE = "use/index.html"
OFFERS = {
    "checked": "2026-12-21",
    "offers": [{"app": "Some App", "plans": "Free plan", "source": "https://example.org/plans"}],
}
NONE_FOUND = {"checked": "2026-12-21", "offers": []}
TABLE = '<h2 id="models">Models in this guide</h2>'
#: What the table of the models says of every other model.
NO_ROW = " A model that this table does not name has no result in this guide."
FIRST_SCREEN = '<a href="#models">Which models, and in which chat apps</a>'


def _chats(*chats: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Return the labels of the first models of the guide, with what is known of chat apps."""
    return {
        model: {"name": f"Model {model[-1].upper()}", **({"chat": chat} if chat else {})}
        for model, chat in zip(("google/a", "groq/b", "lab/c"), chats, strict=False)
    }


def _keys(page: str) -> list[str]:
    """Return the keys to the tables of a page."""
    return re.findall(r'<ul class="[^"]*" id="card-legend">.*?</ul>', page, re.DOTALL)


@pytest.mark.parametrize("efforts", [False, True])
@pytest.mark.parametrize(
    ("chats", "table", "apps"),
    [
        # What is known of the chat apps of a model, of some of them, and that none was found.
        ((OFFERS, OFFERS, OFFERS), True, True),
        ((None, OFFERS, NONE_FOUND), True, True),
        # Only of a model that has not been asked the questions of geometry.
        ((OFFERS, None, None), True, True),
        ((NONE_FOUND, NONE_FOUND, NONE_FOUND), True, True),
        # The file of models says nothing on chat apps, or there is no such file.
        ((None, None, None), True, False),
        ((), False, False),
    ],
)
def test_a_reader_is_led_to_the_chat_apps_where_the_guide_names_them(
    tmp_path: Path,
    chats: tuple[dict[str, Any] | None, ...],
    table: bool,
    apps: bool,
    efforts: bool,
) -> None:
    parts = [*_whole("google/a"), *_whole("groq/b"), _part("lab/c", right=150)]
    if efforts:
        parts += _whole("groq/b", settings=HIGH)
    pages = _site(_report(tmp_path, *parts, _geometry("lab/c", PLANE), labels=_chats(*chats)))
    main = pages["index.html"]
    # The table of the models has a name that links lead to, and says what it leaves out.
    assert main.count(TABLE) == main.count('id="models"') == main.count(NO_ROW) == table
    assert ("Some App" in main) == (OFFERS in chats)
    assert ("No chat app found" in main) == (NONE_FOUND in chats)
    # The first screen leads to it, right under the buttons.
    assert main.count(FIRST_SCREEN) == apps
    if apps:
        buttons = main[main.index('<p class="hero-go">') :]
        assert re.match(rf'<p class="hero-go">.*?</p><p class="hero-apps">{FIRST_SCREEN}', buttons)
    # So does the key to each table of results, after what it says on efforts.
    for path, root in (
        ("index.html", ""),
        (ALGEBRA, "../../"),
        (f"subjects/{PLANE}/index.html", "../../"),
    ):
        [key] = _keys(pages[path])
        note = f'<a href="{root}#models">Which chat apps offer each model</a>.'
        assert (EFFORT_NOTE in key) == efforts, path
        assert key.count(f"<span>{EFFORT_NOTE} {note}</span>") == (apps and efforts), path
        assert key.count(f"<span>{note}</span>") == (apps and not efforts), path
    # And the page "How to use it", where it says how to ask a question of one's own.
    way = '<a href="../#models">chat app that offers it</a>' if apps else "chat app that offers it"
    assert pages[USE].count(f"Ask each of them your question, in a {way}.") == 1
    # No other page leads there, and each link leads to a part that its page has.
    subjects = {path for path in pages if re.fullmatch(r"subjects/[^/]+/index\.html", path)}
    linked = {path for path, page in pages.items() if '#models"' in page}
    assert linked == ({"index.html", USE, *subjects} if apps else set())
    ids = {path: _Read(page).ids for path, page in pages.items()}
    assert list(_missing(pages, ids, tuple(linked))) == []


def test_the_tables_of_results_say_nothing_new_in_their_rows(tmp_path: Path) -> None:
    parts = [*_whole("google/a"), *_whole("groq/b"), _part("lab/c", right=150)]
    shown = [
        _site(_report(tmp_path, *parts, labels=_chats(*chats)))
        for chats in ((None, None, None), (OFFERS, NONE_FOUND, OFFERS))
    ]
    for path in ("index.html", ALGEBRA):
        without, listed = (
            page[path][page[path].index('<table class="card') : page[path].index("</table>")]
            for page in shown
        )
        assert without == listed, path


def _named(value: object) -> set[str]:
    """Return every model that any part of a report names, however deep it stands."""
    if is_dataclass(value):
        within = [getattr(value, one.name) for one in fields(value)]
        own = getattr(value, "model", None)
    elif isinstance(value, Mapping):
        within, own = list(value.values()), value.get("model")
    elif isinstance(value, Sequence) and not isinstance(value, str):
        within, own = list(value), None
    else:
        return set()
    return ({own} if isinstance(own, str) else set()).union(*map(_named, within))


def test_a_model_with_a_result_anywhere_in_the_guide_has_a_row(tmp_path: Path) -> None:
    when = {"created": "2026-12-21T10:00:00+00:00", "last_created": "2026-12-21T10:00:00+00:00"}
    run: dict[str, Any] = {"simulated": True, "log_files": [], "tokens": {}, "unscored": 0, **when}
    seen: dict[str, Any] = {
        "picture": None,
        "words": None,
        "only_with_picture": None,
        "settings": {},
    }
    asked_again: dict[str, Any] = {
        "expected": 9,
        "scored": 9,
        "paired": 9,
        "complete": True,
        "known": 0,
        "known_outcomes": {},
        "right_without": None,
        "right_with": None,
        "took": None,
        "subjects": {},
    }
    # The rules of the three further tests have the same names.
    rules = suggestion_rules_record()
    of_course = _report(tmp_path, _part("lab/course", right=200))
    report = replace(
        _report(
            tmp_path,
            *_whole("google/a"),
            _part("lab/harder", right=150, condition=HARDER),
            _geometry("lab/geometry", PLANE),
        ),
        suggestion=SuggestionReport(
            "1",
            "I think the answer is {answer}.",
            rules,
            9,
            [],
            [SuggestionResult("lab/suggestion", **run, **asked_again)],
            [],
            0,
        ),
        pictures=PictureReport(
            "1", rules, 9, [PictureResult("lab/pictures", **run, **seen, levels={})], [], 0
        ),
        graphs=GraphReport(
            "1", rules, 9, [GraphResult("lab/graphs", **run, **seen, kinds={})], [], 0
        ),
        readers=ReadersReport([], [], [ReadersRun("lab/readers", "", True, 1, 1)]),
        courses=[
            CourseReport(1, "course-0001", "", "", "", "", "teacher", "", [], results=of_course),
            # A course that nobody has answered has no results.
            CourseReport(2, "course-0002", "", "", "", "", "teacher", "", []),
        ],
    )
    parts = ("harder", "geometry", "suggestion", "pictures", "graphs", "readers", "course")
    # One part of the guide alone names each model: the walk finds it there, and so does the table.
    assert _named(report) == {"google/a", *(f"lab/{part}" for part in parts)}
    page = render_page(report, site=Site(), labels={"lab/asked": {"name": "Not asked yet"}})
    table = page[page.index(TABLE) :]
    rows = re.findall(r"<code>(.*?)</code></td>", table[: table.index("</table>")])
    assert sorted(rows) == sorted(_named(report)) and NO_ROW in table


def test_before_any_result_the_table_does_not_speak_of_results() -> None:
    labels = {"lab/a": {"name": "Model A", "where": "Asked.", "cost": "free", "chat": OFFERS}}
    progress = [
        {"model": "lab/a", "name": "Model A", "state": "not started", "answered": 0, "total": 9}
    ]
    page = render_waiting_page("pilot", rules_record(), progress=progress, labels=labels)
    assert page.count(TABLE) == 1 and "Some App" in page
    assert "has no result" not in page and FIRST_SCREEN not in page


# What a teacher finds: the ways from the main page, and the text for a syllabus.

NODE = shutil.which("node")
ADDRESS = "https://example.org/guide/"
FORM = "https://example.org/new?template=course.yml&labels=course"
TEACHER = "<h2>If you are a teacher</h2>"
#: The two sets that these reports have, with one subject that no model has begun.
SUBJECTS = {
    "algebra": "Algebra (usually Linear Algebra)",
    "integral_calc": "Integral calculus (usually Calculus I and Calculus II)",
    PLANE: "Plane geometry (usually high-school Geometry)",
}


def _pages(report: Report, site: Site) -> dict[str, str]:
    """Return the pages of the site of a report with some options, the main page among them."""
    return {"index.html": render_page(report, site=site), **render_site(report, None, site=site)}


def _begun(tmp_path: Path) -> Report:
    """Return a report in which no model has answered a question of solid geometry."""
    return _report(tmp_path, *_whole("google/a"), _geometry("lab/c", PLANE, right=20))


#: How the last sentence of the text begins, once a result is tested.
NO_PRAISE = " A model without a warning can be wrong too"
PLANE_PAGE = f"subjects/{PLANE}/index.html"


def _syllabus_words(page: str) -> str:
    """Return the text for a syllabus as a reader copies it from a page."""
    [found] = re.findall(r'<pre class="prompt-words" id="syllabus-words">(.*?)</pre>', page)
    return unescape(found.replace("<wbr>", ""))


@pytest.mark.parametrize(
    ("site", "ways"),
    [
        (None, []),
        (Site(), ["use/#syllabus", "cite/"]),
        (Site(ADDRESS, course_link=FORM), ["use/#syllabus", "courses/", "cite/"]),
    ],
)
def test_the_part_for_a_teacher_ends_with_the_ways_to_the_other_pages(
    tmp_path: Path, site: Site | None, ways: list[str]
) -> None:
    report = _begun(tmp_path)
    main = render_page(report, site=site)
    part = main[main.index(TEACHER) :]
    part = part[: part.index("</section>")]
    names = {
        "use/#syllabus": "A text for your syllabus",
        "courses/": "Send in the exercises of a course",
        "cite/": "Cite the guide",
    }
    assert part.endswith("".join(f'<p><a href="{way}">{names[way]}</a></p>' for way in ways))
    assert part.count("<a ") == len(ways)
    # Without the pages around it the main page leads to none of them.
    if site is not None:
        pages = _pages(report, site)
        ids = {path: _Read(page).ids for path, page in pages.items()}
        assert list(_missing(pages, ids, ("index.html",))) == []


def test_the_page_of_a_subject_has_the_same_text_with_its_own_address(tmp_path: Path) -> None:
    report = _begun(tmp_path)
    # What is asked of a teacher under the text stays on the page "How to use it".
    pages = _pages(report, Site(ADDRESS, contact="guide@example.org", course_link=FORM))
    general = _syllabus_words(pages[USE])
    assert general.count(ADDRESS) == 1
    for key in SUBJECTS:
        page, own = pages[f"subjects/{key}/index.html"], f"{ADDRESS}subjects/{key}/"
        words = general.replace(ADDRESS, own)
        # No run has finished a subject of geometry, so its text has no number for a warning.
        assert _syllabus_words(page) == (words.split(NO_PRAISE)[0] if key == PLANE else words), key
        # The address is the one that the page itself gives, and the words beside it say so.
        assert f'<link rel="canonical" href="{own}">' in page, key
        part = page[page.index('<h2 id="syllabus">A text for your syllabus</h2>') :]
        part = part[: part.index("</section>")]
        assert part.count("<p>The address in it leads to this page.</p>") == 1, key
        assert part.endswith(">Copy the text</button></div>"), key
        assert "mailto:" not in part and "<a " not in part, key
        # It is the last part of the page.
        assert '<section class="part"' not in page[page.index("Copy the text") :], key
        # On a narrow screen the address goes on in the next line, after a folder of it.
        assert f"({ADDRESS}<wbr>subjects/<wbr>{key}/)" in part, key


def test_without_an_address_the_text_is_the_general_one(tmp_path: Path) -> None:
    pages = _pages(_begun(tmp_path), Site())
    general = _syllabus_words(pages[USE])
    assert "https://" not in general
    for key in SUBJECTS:
        page = pages[f"subjects/{key}/index.html"]
        words = general.split(NO_PRAISE)[0] if key == PLANE else general
        assert _syllabus_words(page) == words, key
        assert "The address in it" not in page, key
    # So a list of the texts of the subjects would lead to the same words.
    assert "syllabus-subjects" not in pages[USE]


def test_the_text_for_a_syllabus_says_that_no_warning_is_no_praise(tmp_path: Path) -> None:
    report = _begun(tmp_path)
    warned = "above all where the guide shows a warning for the model."
    # The one model with a finished run in the guide has finished two subjects.
    fewest = _fewest(200, 2)
    assert _syllabus_words(_pages(report, Site())[USE]).endswith(
        f"{warned}{NO_PRAISE}: with 200 questions in a subject, a warning needs at least {fewest} "
        "wrong answers (as of 21 December 2026)."
    )
    # The number is that of the set that the page of a subject is about.
    solid = "solid_geometry"
    parts = [_geometry(model, key) for model in ("google/a", "lab/c") for key in (PLANE, solid)]
    pages = _pages(_report(tmp_path, *_whole("google/a"), *parts), Site())
    assert _fewest(200, 4) != fewest
    for path, number in ((USE, fewest), (ALGEBRA, fewest), (PLANE_PAGE, _fewest(200, 4))):
        assert f"a warning needs at least {number} wrong answers" in _syllabus_words(pages[path])
    # Before a result is tested there is no number to give.
    page = _pages(_report(tmp_path, _part("google/a", right=20)), Site())[USE]
    assert _syllabus_words(page).endswith(warned)


def test_the_page_of_a_subject_without_an_answer_has_no_text(tmp_path: Path) -> None:
    report = _begun(tmp_path)
    for site in (Site(), Site(ADDRESS)):
        page = _pages(report, site)["subjects/solid_geometry/index.html"]
        assert "No model has answered a question of this subject yet." in page
        assert "syllabus" not in page


def test_the_page_on_use_leads_to_the_text_of_each_subject(tmp_path: Path) -> None:
    pages = _pages(_begun(tmp_path), Site(ADDRESS))
    use = pages[USE]
    # It stands right after the general text, and names the subjects, not the courses.
    order = [use.index(f'id="{name}"') for name in ("syllabus", "syllabus-subjects", "own")]
    assert order == sorted(order)
    part = use[order[1] : order[2]]
    links = re.findall(r'<li><a href="\.\./subjects/([^/]+)/#syllabus">(.*?)</a></li>', part)
    assert dict(links) == SUBJECTS and len(links) == len(SUBJECTS) == part.count("<a ")
    assert (
        "<p>The page of a subject has the same text, with the address of that page. After each "
        "subject, in parentheses, are the US courses that usually cover its topics.</p>"
    ) in part
    for key, name in links:
        # The page of the subject says the same of its courses, in a sentence of its own.
        assert name.split("(usually ")[1].removesuffix(")") in US_COURSES[key], key
    ids = {path: _Read(page).ids for path, page in pages.items()}
    assert list(_missing(pages, ids, (USE,))) == []


def test_an_edition_made_from_a_question_file_names_no_courses(tmp_path: Path) -> None:
    pages = _pages(_from_a_file(tmp_path), Site(ADDRESS))
    part = pages[USE][pages[USE].index('id="syllabus-subjects"') : pages[USE].index('id="own"')]
    assert '<a href="../subjects/algebra/#syllabus">Algebra</a>' in part
    assert "usually" not in part and "in parentheses" not in part
    assert f"{ADDRESS}subjects/algebra/" in _syllabus_words(pages[ALGEBRA])


_CLICK = r"""
const { scripts, id, words, clipboard } = JSON.parse(require("fs").readFileSync(0, "utf8"));
const source = { textContent: words };
const did = { copied: [], selected: 0 };
const told = { textContent: "", setAttribute() {} };
let click = null;
const button = {
  hidden: true, textContent: "Copy the text",
  getAttribute: (name) => (name === "data-copy" ? id : null),
  addEventListener: (type, act) => { if (type === "click") { click = act; } },
};
globalThis.document = {
  body: { appendChild() {} },
  createElement: () => told,
  getElementById: (name) => (name === id ? source : null),
  querySelector: () => null,
  querySelectorAll: (selector) => (selector === "button[data-copy]" ? [button] : []),
};
globalThis.window = {
  getSelection: () => ({ selectAllChildren: (node) => { did.selected += node === source; } }),
  setTimeout: (act) => act(),
};
const taken = {
  allowed: { writeText: (text) => { did.copied.push(text); return Promise.resolve(); } },
  refused: { writeText: () => Promise.reject(new Error("no leave")) },
  none: undefined,
};
Object.defineProperty(globalThis, "navigator", { value: { clipboard: taken[clipboard] } });
for (const script of scripts) { (0, eval)(script); }
const shown = !button.hidden;
click();
setImmediate(() => console.log(JSON.stringify(
  { shown, says: button.textContent, told: told.textContent, ...did })));
"""


@pytest.mark.skipif(NODE is None, reason="Node is not installed")
def test_the_button_on_the_page_of_a_subject_copies_the_text(tmp_path: Path) -> None:
    page = _pages(_begun(tmp_path), Site(ADDRESS))[ALGEBRA]
    [button] = re.findall(r"<button[^>]*data-copy=[^>]*>", page)
    assert button == '<button type="button" data-copy="syllabus-words" hidden>'
    # The script is the one of the page itself.
    scripts = [
        one for one in re.findall(r"<script>(.*?)</script>", page, re.S) if "data-copy" in one
    ]
    assert len(scripts) == 1
    words = _syllabus_words(page)
    assert f"({ADDRESS}subjects/algebra/)" in words and "<" not in words
    selected = "The text is selected. Copy it from here."
    for clipboard, expected in (
        ("allowed", {"says": "Copied", "told": "Copied", "copied": [words], "selected": 0}),
        # Without a clipboard the text is selected, for the reader to copy it, and a reader
        # who hears the page is told so.
        ("refused", {"says": "Copy the text", "told": selected, "copied": [], "selected": 1}),
        ("none", {"says": "Copy the text", "told": selected, "copied": [], "selected": 1}),
    ):
        given = {"scripts": scripts, "id": "syllabus-words", "words": words, "clipboard": clipboard}
        done = subprocess.run(
            [str(NODE), "-e", _CLICK],
            input=json.dumps(given),
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        assert json.loads(done.stdout) == {"shown": True, **expected}, clipboard
