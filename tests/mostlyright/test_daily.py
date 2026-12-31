"""The question of the day and what is new: chosen and found from the logs and the date alone."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import get_model

from mostlyright import daily, mostlyright
from mostlyright.cli import main
from mostlyright.daily import (
    GEOMETRY_SUBJECT_TEMPLATES,
    HARDER_SUBJECT_TEMPLATES,
    MEMORY,
    STATISTICS_SUBJECT_TEMPLATES,
    SUBJECT_TEMPLATES,
    TOPICS,
    UNIT_SUBJECT_TEMPLATES,
    Note,
    build_daily,
    choose_question,
    events,
    first_wrong,
)
from mostlyright.edition import load_edition
from mostlyright.icon import icon_links
from mostlyright.page import event_words, question_sheet, render_feed, render_page
from mostlyright.questions import (
    GEOMETRY_TEMPLATES,
    HARDER_TEMPLATES,
    STATISTICS_TEMPLATES,
    TEMPLATES,
    UNIT_TEMPLATES,
)
from mostlyright.report import (
    Answer,
    Condition,
    Part,
    collect,
    history,
    join_runs,
    read_parts,
    utc_day,
)
from mostlyright.rules import DEFAULT_RULES, smallest_count_with_tail_below
from mostlyright.simulate import PROFILES, responder

CONDITION = Condition("pilot", "0" * 64, "0.1", "1", "0.2", True)
ATOM = "{http://www.w3.org/2005/Atom}"


def _days(first: str, count: int) -> list[str]:
    start = date.fromisoformat(first)
    return [(start + timedelta(days=step)).isoformat() for step in range(count)]


def test_every_template_has_a_topic_and_belongs_to_its_subject() -> None:
    """The page of a subject names the topics of its templates, as the generator holds them."""
    order = list(TOPICS)
    for templates, listed in (
        (TEMPLATES, SUBJECT_TEMPLATES),
        (HARDER_TEMPLATES, HARDER_SUBJECT_TEMPLATES),
        (UNIT_TEMPLATES, UNIT_SUBJECT_TEMPLATES),
        (GEOMETRY_TEMPLATES, GEOMETRY_SUBJECT_TEMPLATES),
        (STATISTICS_TEMPLATES, STATISTICS_SUBJECT_TEMPLATES),
    ):
        by_subject: dict[str, set[str]] = {}
        for subject, name in templates:
            by_subject.setdefault(subject, set()).add(name)
        assert {subject: set(names) for subject, names in listed.items()} == by_subject
        for names in listed.values():
            assert list(names) == sorted(names, key=order.index)
    others = [*HARDER_TEMPLATES, *UNIT_TEMPLATES, *GEOMETRY_TEMPLATES, *STATISTICS_TEMPLATES]
    assert set(TOPICS) == {name for _, name in [*TEMPLATES, *others]}
    # A topic is named once: two types of question never share their words.
    assert len(set(TOPICS.values())) == len(TOPICS)


def test_the_questions_take_turns_without_a_repeat() -> None:
    wrong = {f"q{number}": "2026-12-21" for number in range(9)}
    shown = [choose_question(wrong, day)[0] for day in _days("2026-12-22", 9)]
    assert sorted(shown) == sorted(wrong)
    assert choose_question(wrong, "2026-12-22") == (shown[0], 9)
    assert choose_question(wrong, "2026-12-31")[0] in wrong


def test_on_the_first_day_the_questions_of_that_day_take_turns() -> None:
    wrong = {"q1": "2026-12-21", "q2": "2026-12-21"}
    assert choose_question(wrong, "2026-12-21")[1] == 2
    assert choose_question(wrong, "2026-12-20") == (None, 0)
    assert choose_question({}, "2026-12-21") == (None, 0)


def test_a_later_wrong_answer_changes_no_earlier_day() -> None:
    wrong = {f"q{number}": "2026-12-21" for number in range(5)}
    later = {**wrong, "new": "2026-12-25"}
    for day in _days("2026-12-21", 5):
        assert choose_question(later, day) == choose_question(wrong, day)
    assert "new" in {choose_question(later, day)[0] for day in _days("2026-12-26", 6)}


def test_no_question_comes_back_within_the_memory() -> None:
    wrong = {f"q{number:03d}": "2026-12-01" for number in range(MEMORY + 20)}
    shown = [choose_question(wrong, day)[0] for day in _days("2026-12-02", 3 * MEMORY)]
    for start in range(len(shown) - MEMORY):
        window = shown[start : start + MEMORY + 1]
        assert len(set(window)) == len(window)


def _part(
    model: str, created: str, wrong: int, right: int, first: int = 0, subject: str = "algebra"
) -> Part:
    """Return a log of one model with answers to questions of a subject, numbered from `first`."""
    part = Part(
        model=model,
        log_file=f"{model.replace('/', '-')}-{created}.eval",
        created=created,
        status="success",
        condition=CONDITION,
        edition_subjects={"algebra": 120, "integral_calc": 120},
        settings={},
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


def test_the_changes_of_the_results_day_by_day() -> None:
    parts = [
        _part("google/a", "2026-12-21T10:00:00+00:00", wrong=3, right=57),
        _part("groq/b", "2026-12-21T10:00:00+00:00", wrong=0, right=10),
        _part("google/a", "2026-12-22T10:00:00+00:00", wrong=30, right=30, first=60),
    ]
    found = events(history(parts, CONDITION), ["algebra"])
    # The history works on copies: the parts given are not changed.
    assert all(part.counted == 0 for part in parts)
    assert [(event.day, event.kind) for event in found] == [
        ("2026-12-22", "answers"),
        ("2026-12-22", "warning"),
        ("2026-12-22", "finished"),
        ("2026-12-21", "answers"),
    ]
    second, first = found[0].answered, found[3].answered
    assert [(item.model, item.answers, item.wrong, item.first) for item in second] == [
        ("google/a", 60, 30, False)
    ]
    assert [(item.model, item.answers, item.first) for item in first] == [
        ("google/a", 60, True),
        ("groq/b", 10, True),
    ]
    [(subject, result)] = found[2].finished
    assert (subject, result.correct.count, result.scored) == ("algebra", 87, 120)
    assert found[0].when == "2026-12-22T11:00:00+00:00"


def test_the_subjects_a_model_finishes_on_one_day_make_one_change() -> None:
    parts = [
        _part("google/a", "2026-12-21T10:00:00+00:00", wrong=6, right=114),
        _part("google/a", "2026-12-21T10:00:00+00:00", wrong=0, right=120, subject="integral_calc"),
    ]
    found = events(history(parts, CONDITION), ["algebra", "integral_calc"])
    assert [event.kind for event in found] == ["answers", "finished"]
    finished = found[1]
    assert [subject for subject, _ in finished.finished] == ["algebra", "integral_calc"]
    report = SimpleNamespace(
        subjects=[
            {"key": "algebra", "name": "Algebra"},
            {"key": "integral_calc", "name": "Integral calculus"},
        ],
        labels={"google/a": {"name": "Model A"}},
        efforts={"google/a": [""]},
        harder=None,
        units=None,
        geometry=None,
        statistics=None,
        second=None,
        rules={"minimum_questions": 100},
    )
    assert event_words(finished, report) == (
        "Model A finished 2 subjects",
        "Model A has answered all 240 questions of 2 subjects. "
        "Right: 95.0% in Algebra and 100% in Integral calculus.",
    )
    [answers] = found[0].answered
    assert answers.subjects == (("algebra", 120), ("integral_calc", 120))


def test_a_warning_is_withdrawn_when_more_pairs_make_the_test_stricter() -> None:
    alpha, threshold = DEFAULT_RULES.family_alpha, DEFAULT_RULES.warning_threshold
    one = smallest_count_with_tail_below(120, threshold, alpha)
    two = smallest_count_with_tail_below(120, threshold, alpha / 2)
    assert one < two
    parts = [
        _part("google/a", "2026-12-21T10:00:00+00:00", wrong=one, right=120 - one),
        _part("groq/c", "2026-12-22T10:00:00+00:00", wrong=0, right=120),
    ]
    found = events(history(parts, CONDITION), ["algebra"])
    kinds = [(event.day, event.kind, event.model) for event in found]
    assert ("2026-12-21", "warning", "google/a") in kinds
    withdrawn = next(event for event in found if event.kind == "withdrawn")
    assert (withdrawn.day, withdrawn.model, withdrawn.pairs) == ("2026-12-22", "google/a", 2)


def test_simulated_answers_count_only_when_every_model_is_simulated() -> None:
    parts = [
        _part("google/a", "2026-12-21T10:00:00+00:00", wrong=0, right=10),
        _part("mockllm/simulated-weak", "2026-12-21T10:00:00+00:00", wrong=5, right=5),
    ]
    runs, _ = join_runs(parts, CONDITION)
    mixed = daily._allowed(SimpleNamespace(simulated="some"))
    alone = daily._allowed(SimpleNamespace(simulated="all"))
    assert first_wrong(runs, mixed) == {}
    assert len(first_wrong(runs, alone)) == 5


@pytest.fixture(scope="module")
def weak_logs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One simulated model on the integral questions of the pilot edition, some answered wrongly."""
    folder = tmp_path_factory.mktemp("daily")
    profile = PROFILES["weak-integrals"]
    model = get_model(
        profile.model, custom_outputs=responder(profile, load_edition("pilot")), memoize=False
    )
    log = run_eval(
        mostlyright(edition="pilot", subjects="integral_calc"),
        model=model,
        log_dir=str(folder),
        display="none",
    )[0]
    assert log.status == "success"
    return folder


def test_the_question_of_the_day_comes_with_every_reply_to_it(weak_logs: Path) -> None:
    parts = read_parts(weak_logs)
    report = collect(weak_logs, parts=parts)
    today = utc_day(parts[0][0].created)
    edition = load_edition("pilot")
    found = build_daily(parts[0], report, today=today, edition=edition)
    question = found.question
    assert question is not None and question.day == today
    assert question.turns == sum(
        1
        for answer in join_runs(parts[0], report.condition)[0][0].answers.values()
        if answer.outcome == "incorrect"
    )
    original = next(item for item in edition.questions if item.id == question.id)
    assert (question.prompt, question.answer_latex) == (original.prompt, original.answer_latex)
    [reply] = question.replies
    assert reply.outcome == "incorrect"
    assert reply.given and reply.given in reply.text
    assert reply.note is None
    assert found.latest >= parts[0][0].created
    # 30% of its integral answers are wrong: the answers, the warning, the subject finished.
    assert [event.kind for event in found.events] == ["answers", "warning", "finished"]
    # Written again on the same day, the page shows the same question.
    again = build_daily(read_parts(weak_logs)[0], report, today=today, edition=edition)
    assert again.question == question
    # Every question that a model answered can be practised, in the order of the edition,
    # with the final answer of the model but not its reply, which stays in the logs.
    answers = join_runs(parts[0], report.condition)[0][0].answers
    assert [item.id for item in found.practice] == [
        item.id for item in edition.questions if item.id in answers
    ]
    assert sum(item.wrong for item in found.practice) == question.turns
    for item in found.practice:
        [given] = item.replies
        assert item.check and not given.text
        assert (given.outcome, given.given) == (answers[item.id].outcome, answers[item.id].given)
    assert question.check == next(item.check for item in found.practice if item.id == question.id)
    # Without the edition of the run, nothing can be practised.
    assert build_daily(parts[0], report, today=today).practice == ()


def test_a_note_is_shown_only_with_the_reply_it_explains(
    weak_logs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parts = read_parts(weak_logs)
    report = collect(weak_logs, parts=parts)
    today = utc_day(parts[0][0].created)
    question = build_daily(parts[0], report, today=today).question
    reply = question.replies[0]
    digest = hashlib.sha256(reply.text.encode("utf-8")).hexdigest()
    note = Note("The slip is in the last step.", "2026-12-21")
    for start, shown in ((digest[:16], note), ("0" * 16, None), (digest[:8], None)):
        notes = {(question.id, reply.model): [(start, note)]}
        monkeypatch.setattr(daily, "_notes", lambda condition, notes=notes: notes)
        assert build_daily(parts[0], report, today=today).question.replies[0].note == shown


def test_the_page_and_the_feed_show_the_daily_parts(weak_logs: Path) -> None:
    parts = read_parts(weak_logs)
    report = collect(weak_logs, parts=parts)
    found = build_daily(
        parts[0], report, today=utc_day(parts[0][0].created), edition=load_edition("pilot")
    )
    page = render_page(report, daily=found, feed_link="feed.xml", every_day=True)
    for text in (
        '<section class="today" id="today"',
        '<div class="sheet"><div class="sheet-page">',
        '<span class="sheet-tag">Question of the day</span>',
        '<span class="marks" role="img" aria-label="0 right, 1 wrong">'
        '<i class="m-incorrect"></i></span>',
        "<p>One answer from an AI model. It is wrong.</p>",
        '<label for="try-first" id="try-first-label">Check your answer</label>',
        '<p class="sheet-more"><a href="#today">Show the answer</a></p>',
        '<details class="reveal"><summary>Show the answers</summary>',
        "Solve it yourself first.",
        '<div class="try" data-check="',
        '<label for="try-today" id="try-today-label">Check your answer</label>',
        "<math",
        "Read how mockllm/simulated-weak-integrals worked it out and find the mistake",
        "What\u2019s new</h2>",
        '<a href="feed.xml">feed.xml</a>',
        "New answers come every day.",
        "Latest answers ",
    ):
        assert text in page, text
    assert "Latest run" not in page
    for absent in ("http://", "https://", "<link", " src=", 'src="', "url("):
        assert absent not in page.replace(icon_links(), ""), absent
    without = render_page(report)
    assert 'id="today"' not in without and "Latest run" in without
    assert 'class="sheet"' not in without
    feed = ElementTree.fromstring(render_feed(report, found, author="A. Person"))
    entries = feed.findall(f"{ATOM}entry")
    assert len(entries) == len(found.events) == 3
    assert feed.find(f"{ATOM}author/{ATOM}name").text == "A. Person"
    ids = {entry.find(f"{ATOM}id").text for entry in entries}
    assert len(ids) == len(entries) and all(item.startswith("urn:uuid:") for item in ids)
    for entry in entries[1:]:
        terms = [item.get("term") for item in entry.findall(f"{ATOM}category")]
        assert terms == ["integral_calc"]
    again = ElementTree.fromstring(render_feed(report, found, author="A. Person"))
    assert {entry.find(f"{ATOM}id").text for entry in again.findall(f"{ATOM}entry")} == ids


def test_the_sheet_counts_the_answers_and_shows_none_of_them(weak_logs: Path) -> None:
    parts = read_parts(weak_logs)
    report = collect(weak_logs, parts=parts)
    found = build_daily(
        parts[0], report, today=utc_day(parts[0][0].created), edition=load_edition("pilot")
    )
    question = found.question
    assert question is not None
    reply = question.replies[0]

    def sheet(*outcomes: str) -> str:
        replies = tuple(
            replace(reply, model=f"x/{place}", outcome=outcome)
            for place, outcome in enumerate(outcomes)
        )
        return question_sheet(report, replace(found, question=replace(question, replies=replies)))

    one = sheet("incorrect")
    assert "<p>One answer from an AI model. It is wrong.</p>" in one
    assert "<p>One answer from an AI model. It is not wrong.</p>" in sheet("declined")
    nine = sheet(*["correct"] * 6, "incorrect", "correct", "correct")
    assert 'role="img" aria-label="8 right, 1 wrong">' in nine
    # The marks stand in the order of the answers below, one for each.
    assert nine.count("<i class=") == 9
    assert '<i class="m-correct"></i>' * 6 + '<i class="m-incorrect"></i>' in nine
    assert "<p>Nine answers from AI models. One is wrong.</p>" in nine
    assert '<p class="sheet-more"><a href="#today">Show the nine answers</a></p>' in nine
    mixed = sheet("correct", "incorrect", "incorrect", "declined", "invalid")
    assert 'aria-label="1 right, 2 wrong, 2 declined or unreadable">' in mixed
    assert mixed.count('<i class="m-none"></i>') == 2
    assert "<p>Five answers from AI models. Two are wrong.</p>" in mixed
    assert "<p>Three answers from AI models. None of them is wrong.</p>" in sheet(
        "correct", "correct", "declined"
    )
    many = sheet(*["correct"] * 12)
    assert "<p>12 answers from AI models. None of them is wrong.</p>" in many
    assert '<a href="#today">Show the 12 answers</a>' in many
    # The sheet shows no reply: those stay behind a click further down the page.
    for text in (one, nine, mixed, many):
        assert reply.text not in text and "<details" not in text and "<table" not in text
        assert text.count('<div class="try"') == 1
    # Before the first answer there is nothing to count, and without a question no sheet.
    empty = sheet()
    assert 'class="sheet-marks"' not in empty and '<a href="#today">Show more</a>' in empty
    assert not question_sheet(report, None)
    assert not question_sheet(report, replace(found, question=None))


def test_the_report_command_writes_the_feed_beside_the_page(
    weak_logs: Path, tmp_path: Path
) -> None:
    day = utc_day(read_parts(weak_logs)[0][0].created)
    for out in ("first", "second"):
        arguments = ["report", str(weak_logs), "--out", str(tmp_path / out), "--today", day]
        assert main([*arguments, "--every-day"]) == 0
    first, second = tmp_path / "first", tmp_path / "second"
    assert (first / "feed.xml").is_file()
    assert (first / "index.html").read_text() == (second / "index.html").read_text()
    assert "New answers come every day." in (first / "index.html").read_text()
    assert not list(first.glob(".*.partial"))
    with pytest.raises(SystemExit):
        main(["report", str(weak_logs), "--out", str(tmp_path / "bad"), "--today", "21.12.2026"])
