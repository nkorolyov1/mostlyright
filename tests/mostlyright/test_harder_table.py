"""The harder questions beside those of the guide: asked after them, and never added to them."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import get_model

from mostlyright import mostlyright
from mostlyright.cli import main
from mostlyright.daily import build_daily, events, harder_question
from mostlyright.edition import (
    build_edition,
    load_edition,
    load_harder_edition,
    write_edition,
)
from mostlyright.page import event_words, render_feed, render_page
from mostlyright.question_file import parse_question_file
from mostlyright.questions import HARDER_GENERATOR_VERSION, subjects_of
from mostlyright.registry import RegistryError, parse_registry
from mostlyright.report import (
    Answer,
    Condition,
    Part,
    Report,
    collect,
    history,
    join_runs,
    read_parts,
    to_json,
    to_markdown,
    utc_day,
)
from mostlyright.runner import (
    FINISHED,
    HARDER_QUESTIONS,
    IN_PROGRESS,
    NOT_STARTED,
    STOPPED,
    SUGGESTION_TEST,
    Progress,
    run_once,
)
from mostlyright.simulate import PROFILES, planned_counts, responder

STEADY, WEAK = "mockllm/simulated-steady", "mockllm/simulated-weak-integrals"
IN_DEMO, IN_SMALL, IN_LARGE = 120, 30, 120


@pytest.fixture(scope="module")
def editions(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Two editions for the harder table: a small one, and one of 120 questions in one subject."""
    folder = tmp_path_factory.mktemp("editions")
    small = build_edition("harder-small", per_template=1, generator=HARDER_GENERATOR_VERSION)
    questions = "".join(
        f'[[question]]\nprompt = "Compute the integral of $2x$ from $0$ to ${number}$."\n'
        f'kind = "number"\nanswer = "{number * number}"\n'
        for number in range(1, IN_LARGE + 1)
    )
    large = parse_question_file(f'name = "harder-large"\nsubject = "integral_calc"\n{questions}')
    paths = {}
    for name, edition in (("small", small), ("large", large)):
        paths[name] = folder / f"{edition.name}.jsonl"
        write_edition(edition, paths[name])
    return paths


def _ask(profile: str, edition: str | Path, logs: Path, *, decline_option: bool = True) -> None:
    """Put every question of an edition to a simulated model."""
    found = PROFILES[profile]
    answers = responder(found, load_edition(str(edition)), decline_option=decline_option)
    model = get_model(found.model, custom_outputs=answers, memoize=False)
    log = run_eval(
        mostlyright(edition=str(edition), decline_option=decline_option),
        model=model,
        log_dir=str(logs),
        display="none",
    )[0]
    assert log.status == "success"


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory, editions: dict[str, Path]) -> Path:
    """Two simulated models on the demo edition; both on the harder sets, small and large."""
    folder = tmp_path_factory.mktemp("logs")
    for profile in ("steady", "weak-integrals"):
        for edition in ("demo", editions["small"], editions["large"]):
            _ask(profile, edition, folder)
    return folder


def _collect(logs: Path, harder: Path | None = None) -> Report:
    digest = load_edition(str(harder)).sha256 if harder is not None else None
    return collect(logs, edition="demo", harder=digest)


# The settings and the sessions.


def test_the_settings_name_an_edition_of_harder_questions() -> None:
    assert parse_registry('edition = "demo"').harder_edition is None
    found = parse_registry('edition = "demo"\nharder_edition = "harder-2027"')
    assert (found.edition, found.harder_edition) == ("demo", "harder-2027")
    for bad in ("true", "7", '""'):
        with pytest.raises(RegistryError, match="harder_edition"):
            parse_registry(f"harder_edition = {bad}")
    with pytest.raises(RegistryError, match="must name another edition than edition, 'demo'"):
        parse_registry('edition = "demo"\nharder_edition = "demo"')


def test_the_packaged_harder_edition_can_be_named_in_the_settings(tmp_path: Path) -> None:
    registry = parse_registry(SETTINGS.format(harder="harder-2026-12"))
    assert registry.harder_edition == "harder-2026-12"
    assert len(load_harder_edition(registry.harder_edition).questions) == 600
    # Before the first session, a model has the questions of the guide to answer first.
    status = run_once(registry, tmp_path / "logs", tmp_path / "state", dry_run=True)[0]
    assert (status.state, status.answered) == (NOT_STARTED, 0)
    assert status.tests[HARDER_QUESTIONS] == Progress(NOT_STARTED, 0, 600, 0)


def test_an_edition_of_the_first_set_is_refused(editions: dict[str, Path]) -> None:
    with pytest.raises(ValueError, match="edition 'demo' holds no harder questions"):
        load_harder_edition("demo")
    for path in editions.values():
        assert load_harder_edition(str(path)) == load_edition(str(path))


SETTINGS = """
edition = "demo"
harder_edition = "{harder}"
suggestion_test = true

[[model]]
id = "mockllm/open"
name = "Open"
cost = "free"
connections = 4
"""


def test_a_session_asks_the_harder_questions_after_those_of_the_guide(
    editions: dict[str, Path], tmp_path: Path
) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    registry = parse_registry(SETTINGS.format(harder=editions["small"]))
    first = run_once(registry, logs, state)[0]
    assert (first.state, first.answered, first.asked) == (FINISHED, IN_DEMO, IN_DEMO)
    assert list(first.tests) == [HARDER_QUESTIONS, SUGGESTION_TEST]
    assert first.tests[HARDER_QUESTIONS] == Progress(NOT_STARTED, 0, IN_SMALL, 0)

    planned = run_once(registry, logs, state, dry_run=True)[0]
    assert planned.note == (
        f"harder questions: would ask up to {IN_SMALL} of {IN_SMALL} open questions"
    )
    second = run_once(registry, logs, state)[0]
    assert (second.asked, second.note) == (0, "")
    assert second.tests[HARDER_QUESTIONS] == Progress(FINISHED, IN_SMALL, IN_SMALL, IN_SMALL)
    assert second.tests[SUGGESTION_TEST].state == NOT_STARTED
    third = run_once(registry, logs, state)[0]
    assert third.tests[HARDER_QUESTIONS] == Progress(FINISHED, IN_SMALL, IN_SMALL, 0)
    assert third.tests[SUGGESTION_TEST].state == FINISHED

    # Each log records the edition that it asked.
    small = load_edition(str(editions["small"]))
    asked = [(part.condition.edition, len(part.scored)) for part in read_parts(logs)[0]]
    assert sorted(asked) == [("demo", IN_DEMO), (small.name, IN_SMALL)]
    # Another edition of harder questions begins again; the guide keeps its answers.
    other = parse_registry(SETTINGS.format(harder=editions["large"]))
    status = run_once(other, logs, state, dry_run=True)[0]
    assert (status.state, status.answered) == (FINISHED, IN_DEMO)
    assert status.tests[HARDER_QUESTIONS] == Progress(NOT_STARTED, 0, IN_LARGE, 0)


PAID = """
edition = "demo"
harder_edition = "{harder}"

[[model]]
id = "mockllm/paid"
cost = "paid"
price = {{ input = 40, output = 150 }}
budget_usd = {budget}
"""


def test_the_harder_questions_count_against_the_spending_limit(
    editions: dict[str, Path], tmp_path: Path
) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"

    def spent() -> float:
        return sum(
            (part.tokens["input_tokens"] * 40 + part.tokens["output_tokens"] * 150) / 1_000_000
            for part in read_parts(logs)[0]
        )

    plenty = parse_registry(PAID.format(harder=editions["large"], budget=5))
    assert run_once(plenty, logs, state)[0].state == FINISHED
    budget = round(spent() + 0.1, 4)
    tight = parse_registry(PAID.format(harder=editions["large"], budget=budget))
    status = run_once(tight, logs, state)[0]
    found = status.tests[HARDER_QUESTIONS]
    assert found.state == STOPPED
    assert status.note.startswith("harder questions: ") and "spending limit" in status.note
    assert 0 < found.answered < IN_LARGE
    assert spent() <= budget


# The report.


def apart_from(report: Report, *parts: str) -> Report:
    """Return a report without some of its further parts, to compare what is left of it.

    A part has its results, and its count of the answers that agree with their references.
    """
    kept = {name: found for name, found in (report.references or {}).items() if name not in parts}
    return replace(report, references=kept, **dict.fromkeys(parts))


def test_the_two_sets_are_never_added_up(logs: Path, editions: dict[str, Path]) -> None:
    alone, both = _collect(logs), _collect(logs, editions["small"])
    assert alone.harder is None
    # The first table is the same with and without the harder questions.
    assert replace(apart_from(both, "harder"), skipped=[]) == replace(alone, skipped=[])
    harder = both.harder
    assert harder is not None
    small = load_edition(str(editions["small"]))
    assert (harder.condition.edition, harder.condition.edition_sha256) == (small.name, small.sha256)
    assert sum(subject["questions"] for subject in harder.subjects) == IN_SMALL
    for profile in ("steady", "weak-integrals"):
        planned = planned_counts(PROFILES[profile], small)
        [model] = [found for found in harder.models if found.model == PROFILES[profile].model]
        counted = {key: found.incorrect.count for key, found in model.subjects.items()}
        assert counted == {key: row["incorrect"] for key, row in planned.items()}
        assert model.overall.scored == IN_SMALL and model.overall.complete
    # Too few questions for any decision, by the same rules as the first table.
    assert (harder.warnings, harder.tested_pairs) == ([], 0)
    assert harder.rules == both.rules
    # Without a name, a log of the harder set is one that was not used, and so is another set.
    names = {part.condition.edition: [] for part in read_parts(logs)[0]}
    for part in read_parts(logs)[0]:
        names[part.condition.edition].append(part.log_file)
    unused = {(item["log"], item["why"]) for item in both.skipped}
    assert unused == {(log, "another edition or condition") for log in names["harder-large"]}
    assert {item["log"] for item in alone.skipped} == {
        *names["harder-large"],
        *names["harder-small"],
    }


def test_the_same_rules_hold_for_a_large_set(logs: Path, editions: dict[str, Path]) -> None:
    harder = _collect(logs, editions["large"]).harder
    assert harder is not None
    assert [(item["model"], item["subject"]) for item in harder.warnings] == [
        (WEAK, "integral_calc")
    ]
    assert harder.leading_groups == {"integral_calc": [STEADY]}
    assert harder.tested_pairs == 2


def test_a_log_asked_in_another_way_is_not_used(tmp_path: Path, editions: dict[str, Path]) -> None:
    _ask("steady", "demo", tmp_path)
    _ask("steady", editions["small"], tmp_path, decline_option=False)
    report = _collect(tmp_path, editions["small"])
    assert report.harder is None
    [skipped] = report.skipped
    assert skipped["why"] == "another edition or condition"


def test_the_json_and_the_text_hold_the_second_table(logs: Path, editions: dict[str, Path]) -> None:
    alone, both = _collect(logs), _collect(logs, editions["large"])
    assert "harder" not in json.loads(to_json(alone))
    assert "arder" not in re.sub(r"harder-(small|large)", "", to_markdown(alone))
    data = json.loads(to_json(both))
    assert data["harder"]["condition"]["edition"] == "harder-large"
    assert not {"harder", "suggestion", "pictures"} & data["harder"].keys()
    text = to_markdown(both)
    assert text.index("## Harder questions") > text.index("### Sequences and series")
    assert "Integral calculus, harder questions: " in text
    assert "no figure adds them to the results above" in text


def test_simulated_harder_answers_put_the_mark_on_the_whole_page(
    logs: Path, editions: dict[str, Path]
) -> None:
    parts, unread = read_parts(logs)
    small = load_edition(str(editions["small"]))
    # The same logs as if the answers of the first table came from real models.
    for part in parts:
        if part.condition.edition == "demo":
            part.model = part.model.replace("mockllm/simulated-", "maker/")
    report = collect(logs, edition="demo", harder=small.sha256, parts=(parts, unread))
    assert report.harder is not None
    page = render_page(report)
    assert "Simulated data. Some results on this page" in page
    # The note says that each of them is marked: also in the table that holds no other.
    assert (report.harder.simulated, report.simulated) == ("some", "some")
    table = page[page.index('<section class="harder"') :]
    assert table[: table.index("</section>")].count('<span class="tag">simulated</span>') >= 2
    assert '<span class="tag">simulated</span>' not in page[: page.index('<section class="harder"')]


# The page.


class _Page(HTMLParser):
    """The links and the identifiers of a page."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.links: list[str] = []
        self.ids: list[str] = []
        self.feed(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = dict(attrs)
        if found.get("id"):
            self.ids.append(str(found["id"]))
        if tag == "a" and found.get("href"):
            self.links.append(str(found["href"]))
        for name in ("aria-describedby", "aria-labelledby", "for"):
            if found.get(name):
                self.links.append(f"#{found[name]}")


def _section(page: str) -> str:
    """Return the section of the harder questions, up to the next section."""
    # On the page of a subject the section is a part of the page like the others.
    start = re.search(r'<section class="(?:part )?harder" id="harder"', page)
    assert start is not None
    return page[start.end() :].split("</section>", 1)[0]


def test_a_small_set_shows_counts_and_a_large_one_shares(
    logs: Path, editions: dict[str, Path]
) -> None:
    small = _section(render_page(_collect(logs, editions["small"])))
    assert f"{IN_SMALL} other questions in the same subjects, of the size of an exam" in small
    assert "With only 5 questions in a subject, the table gives counts" in small
    assert f"All {2 * IN_SMALL} answers of 2 models are in." in small
    assert small.count('<td class="counted') == 2 * (len(subjects_of()) + 1)
    assert re.search(r'<span class="score">\d+ of 30<span class="vh"> right</span>', small)
    # Not one percentage, and no mark.
    assert "%" not in small and "mark-" not in small and "<h3>Warnings</h3>" not in small

    large = _section(render_page(_collect(logs, editions["large"])))
    assert f"{IN_LARGE} other questions, from a file of harder questions written by" in large
    assert "the table gives counts" not in large and 'class="counted' not in large
    assert "% wrong" in large and "mark-lead" in large and "mark-warn" in large
    assert "<h3>Warnings</h3>" in large


def test_a_set_that_is_not_finished_says_how_far_it_is(
    logs: Path, editions: dict[str, Path]
) -> None:
    report = _collect(logs, editions["small"])
    assert report.harder is not None
    model = report.harder.models[0]
    [key, *_] = model.subjects
    half = replace(model.subjects[key], scored=3, complete=False)
    model.subjects[key] = half
    page = _section(render_page(report))
    assert f'Measuring</span><span class="cell-note">3 of {half.expected} answered' in page


def test_a_page_without_harder_questions_does_not_mention_them(logs: Path) -> None:
    report = _collect(logs)
    page = render_page(replace(report, skipped=[]))
    body = page.split("</style>", 1)[1]
    assert "arder" not in body
    # The demo edition has few questions in a subject: its table gives counts as well.
    assert "With only 20 questions in a subject, the table gives counts" in body
    assert '<td class="counted' in body


def test_every_page_of_the_site_leads_to_the_second_table(
    logs: Path, editions: dict[str, Path], tmp_path: Path
) -> None:
    out = tmp_path / "site"
    first = utc_day(read_parts(logs)[0][0].created)
    day = (date.fromisoformat(first) + timedelta(days=1)).isoformat()
    small = load_edition(str(editions["small"]))
    arguments = ["report", str(logs), "--edition", "demo", "--harder", str(editions["small"])]
    address = "https://example.org/guide/"
    assert main([*arguments, "--out", str(out), "--today", day, "--address", address]) == 0
    pages = {path: _Page(path.read_text(encoding="utf-8")) for path in out.rglob("*.html")}
    assert len(pages) > 12
    for path, page in pages.items():
        assert [name for name, count in Counter(page.ids).items() if count > 1] == [], path
        for link in page.links:
            parts = urlsplit(link)
            if parts.scheme:
                continue
            target = path if not parts.path else (path.parent / unquote(parts.path)).resolve()
            target = target / "index.html" if target.is_dir() else target
            assert target.is_file(), (path, link)
            if parts.fragment and target in pages:
                assert parts.fragment in pages[target].ids, (path, link)

    def text(folder: str) -> str:
        return (out / folder / "index.html").read_text(encoding="utf-8")

    for subject in subjects_of(HARDER_GENERATOR_VERSION):
        assert f'<a href="subjects/{subject}/#harder">' in _section(text(""))
        assert "table of harder questions</a> in this subject." in text(f"subjects/{subject}")
    algebra = _section(text("subjects/algebra"))
    assert "5 other questions, of the size of an exam question" in algebra
    assert "They cover eigenvalues with square roots, least squares," in algebra
    assert "on the same scale as for the harder questions of the other subjects" in algebra
    for folder in ("data", "cite", "method"):
        assert small.sha256 in text(folder), folder
    assert "The harder questions are a set of their own, with 5 questions per" in text("method")
    assert "were chosen from the topics of the subjects. Some are longer forms" in text("method")
    assert '<a href="../#harder">harder questions</a> too' in text("use")
    assert "Runs of the harder questions:" in text("data")


# The question of the day and the news.


def _edition_runs(logs: Path, report: Report) -> list:
    return join_runs(read_parts(logs)[0], report.condition)[0]


def test_each_day_has_a_harder_question(logs: Path, editions: dict[str, Path]) -> None:
    small = load_edition(str(editions["small"]))
    harder = _collect(logs, editions["small"]).harder
    assert harder is not None
    runs = _edition_runs(logs, harder)
    wrong = {
        key for run in runs for key, answer in run.answers.items() if answer.outcome == "incorrect"
    }
    assert wrong
    today = (date.fromisoformat(utc_day(runs[0].created)) + timedelta(days=1)).isoformat()
    found = harder_question(harder, runs, today, small)
    assert found is not None and found.id in wrong and found.turns == len(wrong)
    assert len(found.replies) == 2 and found.check and not found.from_file

    # While no model has answered one wrongly, any answered question can be shown.
    right = []
    for run in runs:
        answers = {key: replace(answer, outcome="correct") for key, answer in run.answers.items()}
        right.append(replace(run, answers=answers))
    found = harder_question(harder, right, today, small)
    assert found is not None and found.turns == 0
    assert found == harder_question(harder, right, today, small)
    assert harder_question(harder, [], today, small) is None


def test_the_page_shows_the_harder_question_after_the_question_of_the_day(
    logs: Path, editions: dict[str, Path]
) -> None:
    small = load_edition(str(editions["small"]))
    report = _collect(logs, editions["small"])
    parts = read_parts(logs)[0]
    today = (date.fromisoformat(utc_day(parts[0].created)) + timedelta(days=1)).isoformat()
    daily = build_daily(
        parts, report, today=today, edition=load_edition("demo"), harder_edition=small
    )
    assert daily.harder is not None and daily.harder.id.startswith("harder-small/")
    # It has no page of its own, and the questions of the day are those of the guide.
    assert all(key.startswith("demo/") for key in daily.questions)
    assert all(found.id.startswith("demo/") for found in daily.practice)
    page = render_page(report, daily=daily, feed_link="feed.xml")
    assert (
        page.index('id="today"') < page.index('id="harder-today"') < page.index('id="news-title"')
    )
    assert '<a href="#harder-today">Harder question of the day: ' in _section(page)
    shown = page.split('id="harder-today"', 1)[1].split("</section>", 1)[0]
    assert "At least one AI model answered it wrongly." in shown
    assert 'id="try-harder"' in shown and "computed in two independent ways" in shown
    none = replace(daily, harder=replace(daily.harder, turns=0))
    shown = render_page(report, daily=none).split('id="harder-today"', 1)[1]
    assert "No AI model has answered it wrongly so far." in shown.split("</section>", 1)[0]

    # Every change has an identifier of its own in the feed, also on the same day.
    kinds = Counter((event.kind, event.part) for event in daily.events)
    assert kinds["answers", "harder"] == kinds["answers", ""] == 1
    feed = render_feed(report, daily)
    ids = re.findall(r"<id>([^<]+)</id>", feed)
    assert len(ids) == len(set(ids)) == len(daily.events) + 1
    assert "The first answers to harder questions: 60 from 2 models" in feed


HARDER = Condition("harder-2027", "1" * 64, HARDER_GENERATOR_VERSION, "1", "0.2", True)


def _part(model: str, day: str, outcomes: list[str], subject: str, expected: int) -> Part:
    part = Part(
        model=model,
        log_file=f"{model.replace('/', '-')}-{day}-{subject}.eval",
        created=f"{day}T10:00:00+00:00",
        status="success",
        condition=HARDER,
        edition_subjects={"algebra": expected, "integral_calc": expected},
        settings={},
        versions={},
        completed=f"{day}T11:00:00+00:00",
    )
    part.scored = {
        f"harder-2027/{subject}/template/{number:03d}": Answer(
            subject, "template", 1, outcome, "", ()
        )
        for number, outcome in enumerate(outcomes)
    }
    return part


def _names(minimum: int = 100) -> SimpleNamespace:
    subjects = [
        {"key": "algebra", "name": "Algebra"},
        {"key": "integral_calc", "name": "Integral calculus"},
    ]
    return SimpleNamespace(
        subjects=subjects,
        labels={"google/a": {"name": "Model A"}},
        efforts={"google/a": [""]},
        harder=SimpleNamespace(subjects=subjects),
        units=None,
        geometry=None,
        statistics=None,
        second=None,
        rules={"minimum_questions": minimum},
    )


def test_the_news_tell_the_two_sets_apart() -> None:
    few = [_part("google/a", "2027-01-10", ["correct"] * 8 + ["incorrect"] * 2, "algebra", 10)]
    found = events(history(few, HARDER), ["algebra", "integral_calc"], part="harder")
    assert [(event.kind, event.part) for event in found] == [
        ("answers", "harder"),
        ("finished", "harder"),
    ]
    assert all(event.key.startswith("harder/2027-01-10/") for event in found)
    assert event_words(found[0], _names())[1] == (
        "The first answers to harder questions: 10 from 1 model; 2 of them were wrong."
    )
    assert event_words(found[1], _names()) == (
        "Model A finished the harder questions of Algebra: 8 of 10 right",
        "Model A has answered all 10 harder questions of Algebra: 8 right.",
    )
    # A model that answers the set alone on a later day gives its own first answers, not the
    # first answers to the set.
    joined = [
        *few,
        _part("groq/b", "2027-01-12", ["correct"] * 9 + ["incorrect"], "algebra", 10),
    ]
    later = events(history(joined, HARDER), ["algebra", "integral_calc"], part="harder")
    answers = [event for event in later if event.kind == "answers"]
    assert [(event.day, event.opening) for event in answers] == [
        ("2027-01-12", False),
        ("2027-01-10", True),
    ]
    assert event_words(answers[0], _names()) == (
        "12 January 2027: 10 new answers to harder questions, 1 wrong",
        "10 new answers to harder questions from 1 model; 1 of them was wrong. "
        "First answers to harder questions from groq/b.",
    )
    assert event_words(answers[1], _names())[1] == (
        "The first answers to harder questions: 10 from 1 model; 2 of them were wrong."
    )
    many = [
        _part("google/a", "2027-01-10", ["correct"] * 60 + ["incorrect"] * 60, "algebra", 120),
        _part("google/a", "2027-01-10", ["correct"] * 120, "integral_calc", 120),
    ]
    words = {
        event.kind: event_words(event, _names())
        for event in events(history(many, HARDER), ["algebra", "integral_calc"], part="harder")
    }
    assert words["finished"] == (
        "Model A finished the harder questions of 2 subjects",
        "Model A has answered all 240 harder questions of 2 subjects. "
        "Right: 50.0% in Algebra and 100% in Integral calculus.",
    )
    assert words["warning"][0] == "Warning: Model A in the harder questions of Algebra"
    plain = events(history(many, HARDER), ["algebra", "integral_calc"])
    assert not any("arder" in " ".join(event_words(event, _names())) for event in plain)


# The commands.


def test_the_commands_take_an_edition_of_harder_questions(
    editions: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out, small = tmp_path / "simulated", str(editions["small"])
    arguments = ["simulate", "--out", str(out), "--edition", "demo", "--profiles", "steady"]
    assert main([*arguments, "--harder", small]) == 0
    assert "harder questions success, planned wrong answers" in capsys.readouterr().out
    page = (out / "report" / "index.html").read_text(encoding="utf-8")
    assert '<h2 class="card-head" id="harder-title">Harder questions</h2>' in page

    report = ["report", str(out / "logs"), "--out", str(tmp_path / "report"), "--edition", "demo"]
    assert main([*report, "--harder", "demo"]) == 2
    assert "holds no harder questions" in capsys.readouterr().err
    assert main([*report, "--harder", str(tmp_path / "missing.jsonl")]) == 2
    assert main([*report, "--harder", small]) == 0
    assert ", 0 warnings of the harder questions" in capsys.readouterr().out


def test_a_session_writes_the_page_with_both_tables(
    editions: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = tmp_path / "models.toml"
    settings.write_text(
        SETTINGS.format(harder=editions["small"]).replace("suggestion_test = true\n", ""),
        encoding="utf-8",
    )
    site = tmp_path / "site"
    arguments = ["run", "--models", str(settings), "--logs", str(tmp_path / "logs")]
    arguments += ["--state", str(tmp_path / "state"), "--site", str(site), "--publish-logs"]
    assert main(arguments) == 0
    assert "arder" not in (site / "index.html").read_text(encoding="utf-8").split("</style>")[1]
    assert main(arguments) == 0
    assert f"harder questions finished, {IN_SMALL} of {IN_SMALL}" in capsys.readouterr().out
    page = (site / "index.html").read_text(encoding="utf-8")
    assert "Harder questions</h2>" in page
    # The logs of both sets are published and linked.
    published = {path.name for path in (site / "logs").glob("*.eval")}
    assert published == {part.log_file for part in read_parts(tmp_path / "logs")[0]}
    assert all(f'href="logs/{name}"' in page for name in published)


def test_an_unfinished_run_gets_no_harder_question(
    editions: dict[str, Path], tmp_path: Path
) -> None:
    text = SETTINGS.format(harder=editions["small"]).replace(
        'cost = "free"\n', 'cost = "free"\nlimit = "small"\n'
    )
    text = text.replace(
        "[[model]]", "[limits.small]\nper_day = 50\nper_minute = 60000\n\n[[model]]"
    )
    status = run_once(parse_registry(text), tmp_path / "logs", tmp_path / "state")[0]
    assert status.state == IN_PROGRESS
    assert status.tests[HARDER_QUESTIONS] == Progress(NOT_STARTED, 0, IN_SMALL, 0)
    [part] = read_parts(tmp_path / "logs")[0]
    assert part.condition.edition == "demo"
