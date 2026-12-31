"""The second edition of the questions of the guide: asked last, and never added to the first."""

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
from mostlyright.daily import build_daily, events
from mostlyright.edition import (
    build_edition,
    load_edition,
    load_second_edition,
    repeated,
    write_edition,
)
from mostlyright.page import OTHERS, event_words, render_feed, render_page
from mostlyright.questions import HARDER_GENERATOR_VERSION, subjects_of
from mostlyright.registry import RegistryError, parse_registry
from mostlyright.report import (
    EDITIONS,
    Answer,
    Condition,
    Part,
    Report,
    collect,
    editions,
    history,
    read_parts,
    repeats_sentence,
    to_json,
    to_markdown,
    utc_day,
)
from mostlyright.runner import (
    FINISHED,
    HARDER_QUESTIONS,
    NOT_STARTED,
    SECOND_EDITION,
    SUGGESTION_TEST,
    Progress,
    run_once,
)
from mostlyright.simulate import PROFILES, planned_counts, responder

from .test_harder_table import apart_from

IN_DEMO, IN_HARDER = 120, 30


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """A second edition of the demo edition, and a small edition of harder questions."""
    folder = tmp_path_factory.mktemp("editions")
    found = {
        "second": build_edition("demo-second", per_template=5, salt="another draw"),
        "harder": build_edition("harder-small", per_template=1, generator=HARDER_GENERATOR_VERSION),
    }
    paths = {}
    for name, edition in found.items():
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
def logs(tmp_path_factory: pytest.TempPathFactory, files: dict[str, Path]) -> Path:
    """Two simulated models on the demo edition, its second edition and the harder questions."""
    folder = tmp_path_factory.mktemp("logs")
    for profile in ("steady", "weak-integrals"):
        for edition in ("demo", files["second"], files["harder"]):
            _ask(profile, edition, folder)
    return folder


def _collect(logs: Path, files: dict[str, Path], *names: str) -> Report:
    digests = {name: load_edition(str(files[name])).sha256 for name in names}
    return collect(logs, edition="demo", **digests)


# The settings and the sessions.


def test_the_settings_name_a_second_edition() -> None:
    assert parse_registry('edition = "demo"').second_edition is None
    found = parse_registry('edition = "demo"\nsecond_edition = "second-2027"')
    assert (found.edition, found.second_edition) == ("demo", "second-2027")
    for bad in ("true", "7", '""'):
        with pytest.raises(RegistryError, match="second_edition"):
            parse_registry(f"second_edition = {bad}")
    for others in ('edition = "demo"', 'edition = "pilot"\nharder_edition = "demo"'):
        with pytest.raises(RegistryError, match="second_edition must name another edition"):
            parse_registry(f'{others}\nsecond_edition = "demo"')


SETTINGS = """
edition = "demo"
harder_edition = "{harder}"
second_edition = "{second}"
suggestion_test = true

[[model]]
id = "mockllm/open"
name = "Open"
cost = "free"
connections = 4
"""


def test_the_packaged_second_edition_can_be_named_in_the_settings(tmp_path: Path) -> None:
    text = SETTINGS.format(harder="harder-2026-12", second="second-2026-12")
    registry = parse_registry(text.replace('edition = "demo"', 'edition = "pilot"', 1))
    assert registry.second_edition == "second-2026-12"
    status = run_once(registry, tmp_path / "logs", tmp_path / "state", dry_run=True)[0]
    assert (status.state, status.answered, status.total) == (NOT_STARTED, 0, 1200)
    assert list(status.tests) == [HARDER_QUESTIONS, SUGGESTION_TEST, SECOND_EDITION]
    assert status.tests[SECOND_EDITION] == Progress(NOT_STARTED, 0, 1200, 0)
    # It is a second edition of the edition of the guide, and of no other.
    wrong = parse_registry(text)
    with pytest.raises(ValueError, match=r"holds the questions of|is no second edition"):
        run_once(
            replace(wrong, second_edition="demo"), tmp_path / "l", tmp_path / "s", dry_run=True
        )


def test_a_session_asks_the_second_edition_last(files: dict[str, Path], tmp_path: Path) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    registry = parse_registry(SETTINGS.format(harder=files["harder"], second=files["second"]))
    asked = []
    for _ in range(4):
        status = run_once(registry, logs, state)[0]
        asked.append([name for name, test in status.tests.items() if test.asked])
    # The questions of the guide, the harder ones, the wrong-suggestion test, and then these.
    assert asked == [[], [HARDER_QUESTIONS], [SUGGESTION_TEST], [SECOND_EDITION]]
    assert status.tests[SECOND_EDITION] == Progress(FINISHED, IN_DEMO, IN_DEMO, IN_DEMO)
    planned = run_once(registry, logs, state, dry_run=True)[0]
    assert (planned.note, planned.asked) == ("", 0)
    # Each log records the edition that it asked, and the guide keeps its answers.
    names = Counter(part.condition.edition for part in read_parts(logs)[0])
    assert names == {"demo": 1, "harder-small": 1, "demo-second": 1}
    without = parse_registry(
        SETTINGS.format(harder=files["harder"], second="x").replace('second_edition = "x"\n', "")
    )
    status = run_once(without, logs, state, dry_run=True)[0]
    assert (status.state, list(status.tests)) == (FINISHED, [HARDER_QUESTIONS, SUGGESTION_TEST])


# The report.


def test_the_editions_are_never_added_up(logs: Path, files: dict[str, Path]) -> None:
    alone = _collect(logs, files)
    both = _collect(logs, files, "second")
    every = _collect(logs, files, "harder", "second")
    assert (alone.second, alone.harder, both.harder) == (None, None, None)
    # The first table is the same with and without the other editions.
    assert replace(apart_from(both, "second"), skipped=[]) == replace(alone, skipped=[])
    others = ("second", "harder")
    assert replace(apart_from(every, *others), skipped=[]) == replace(alone, skipped=[])
    assert [name for name, _ in editions(every)] == ["harder", "second"]
    assert [name for name in EDITIONS if not OTHERS[name].own_subjects] == ["harder", "second"]
    second = every.second
    assert second is not None and second == both.second
    stored = load_edition(str(files["second"]))
    assert (second.condition.edition, second.condition.edition_sha256) == (
        stored.name,
        stored.sha256,
    )
    assert second.condition.generator_version == alone.condition.generator_version
    assert sum(subject["questions"] for subject in second.subjects) == IN_DEMO
    for profile in ("steady", "weak-integrals"):
        planned = planned_counts(PROFILES[profile], stored)
        [model] = [found for found in second.models if found.model == PROFILES[profile].model]
        counted = {key: found.incorrect.count for key, found in model.subjects.items()}
        assert counted == {key: row["incorrect"] for key, row in planned.items()}
        assert model.overall.scored == IN_DEMO and model.overall.complete
    assert (second.warnings, second.tested_pairs, second.rules) == ([], 0, every.rules)
    # Without its name, a log of the second edition is one that was not used.
    theirs = {
        part.log_file for part in read_parts(logs)[0] if part.condition.edition == stored.name
    }
    assert theirs and theirs <= {item["log"] for item in alone.skipped}
    assert not theirs & {item["log"] for item in both.skipped}


def test_a_log_asked_in_another_way_is_not_used(tmp_path: Path, files: dict[str, Path]) -> None:
    _ask("steady", "demo", tmp_path)
    _ask("steady", files["second"], tmp_path, decline_option=False)
    report = _collect(tmp_path, files, "second")
    assert report.second is None
    [skipped] = report.skipped
    assert skipped["why"] == "another edition or condition"


def test_the_json_and_the_text_hold_the_table_of_the_second_edition(
    logs: Path, files: dict[str, Path]
) -> None:
    alone, both = _collect(logs, files), _collect(logs, files, "second")
    assert not {"second", "repeats"} & json.loads(to_json(alone)).keys()
    assert "econd edition" not in to_markdown(alone)
    data = json.loads(to_json(both))
    assert data["second"]["condition"]["edition"] == "demo-second"
    assert not {"harder", "second", "suggestion", "pictures", "repeats"} & data["second"].keys()
    text = to_markdown(both)
    assert text.index("## Second edition") > text.index("### Sequences and series")
    assert "of the same types as above, drawn again with new numbers. The same rules hold" in text
    # With the number of questions that both editions ask, the report says it.
    assert both.second is not None
    both.second.repeats = 3
    assert json.loads(to_json(both))["second"]["repeats"] == 3
    assert "new numbers. 3 of them are also questions of the first edition:" in to_markdown(both)


def test_the_number_of_questions_asked_twice_is_said_in_words() -> None:
    assert not repeats_sentence(None)
    assert repeats_sentence(0) == "None of them is a question of the first edition."
    assert repeats_sentence(1).startswith("One of them is also a question of the first edition:")
    assert repeats_sentence(1234).startswith("1,234 of them are also questions of the first")
    for count in (1, 74):
        assert repeats_sentence(count).endswith("can give the same one twice.")


def test_two_editions_are_compared_by_the_text_of_their_questions(
    files: dict[str, Path],
) -> None:
    demo, second = load_edition("demo"), load_edition(str(files["second"]))
    same = {question.prompt for question in demo.questions} & {
        question.prompt for question in second.questions
    }
    assert repeated(demo, second) == len(same) < IN_DEMO / 4
    assert repeated(demo, demo) == IN_DEMO
    assert load_second_edition(str(files["second"]), demo) == second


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
    """Return the section of the second edition, up to the next section."""
    # On the page of a subject the section is a part of the page like the others.
    start = re.search(r'<section class="(?:part )?second" id="second"', page)
    assert start is not None
    return page[start.end() :].split("</section>", 1)[0]


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()


def test_the_page_has_a_table_of_the_second_edition(logs: Path, files: dict[str, Path]) -> None:
    report = _collect(logs, files, "second")
    assert report.second is not None
    page = render_page(report)
    section = _section(page)
    assert (
        f"{IN_DEMO} other questions in the same subjects, of the same types as the first ones, "
        "drawn again with new numbers. They are checked in the same way, and their results are "
        "never added to those of another table."
    ) in section
    assert "A second edition with new numbers shows whether the results depend on" in section
    assert f"All {2 * IN_DEMO} answers of 2 models are in." in section
    # A subject has too few questions for a share; all of them together have enough.
    assert section.count('<td class="counted') == 2 * len(subjects_of())
    assert "With only 20 questions in a subject, the table gives counts" in section
    # The tile, the line under the headline and the details lead to it or name it.
    assert 'There is also a <a href="#second">table of the second edition</a>.' in page
    assert '<a href="#second"><span class="more-name">Second edition</span>' in page
    assert "<h2>Second edition by subject</h2>" in page
    assert "<p>Runs of the second edition:</p>" in page
    assert "Number of replies to the questions of the second edition by outcome" in page
    assert "<li>The second edition holds the types of question of the first, with 20" in page
    assert "<li>Both editions come from the same public templates." in page
    assert "120 more are a second edition of the same types, with a table of its own." in page
    assert f"and {2 * IN_DEMO} answers to questions of the second edition." in _text(page)
    assert "arder" not in page.split("</style>", 1)[1]
    # With the number of questions that both editions ask, the section and the method say it.
    report.second.repeats = 7
    for part in (_section(render_page(report)), render_page(report).split("<li>The second")[1]):
        assert "new numbers. 7 of them are also questions of the first edition: a type" in part


def test_the_page_names_every_table_beside_the_first(logs: Path, files: dict[str, Path]) -> None:
    page = render_page(_collect(logs, files, "harder", "second"))
    assert (
        ' There are also tables of <a href="#harder">harder questions</a> and of '
        '<a href="#second">the second edition</a>.'
    ) in page
    tiles = page.split('<ul class="more-list">', 1)[1].split("</ul>", 1)[0]
    assert re.findall(r'href="(#\w+)"', tiles) == ["#harder", "#second"]
    assert '<h2 id="more-title">Two more tests</h2>' in page
    assert page.index('id="harder"') < page.index('id="second"')
    assert page.index("Harder questions by subject") < page.index("Second edition by subject")
    assert page.index("Runs of the harder questions:") < page.index("Runs of the second edition:")
    assert (
        f"{2 * IN_HARDER} answers to harder questions and {2 * IN_DEMO} answers to questions of "
        "the second edition."
    ) in _text(page)
    ids = _Page(page).ids
    assert [name for name, count in Counter(ids).items() if count > 1] == []
    assert {f"second-{key}" for key in subjects_of()} <= set(ids)


def test_a_page_without_a_second_edition_does_not_mention_one(
    logs: Path, files: dict[str, Path]
) -> None:
    for names in ((), ("harder",)):
        page = render_page(replace(_collect(logs, files, *names), skipped=[]))
        body = page.split("</style>", 1)[1]
        assert "econd edition" not in body and 'id="second' not in body, names


def test_every_page_of_the_site_leads_to_the_table_of_the_second_edition(
    logs: Path, files: dict[str, Path], tmp_path: Path
) -> None:
    out = tmp_path / "site"
    first = utc_day(read_parts(logs)[0][0].created)
    day = (date.fromisoformat(first) + timedelta(days=1)).isoformat()
    stored = load_edition(str(files["second"]))
    arguments = ["report", str(logs), "--edition", "demo", "--second", str(files["second"])]
    arguments += ["--harder", str(files["harder"]), "--publish-logs"]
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

    # The command compares the two editions, and the pages say what it found.
    same = repeated(load_edition("demo"), stored)
    assert repeats_sentence(same) in _section(text(""))
    assert json.loads((out / "report.json").read_text())["second"]["repeats"] == same
    for subject in subjects_of():
        assert f'<a href="subjects/{subject}/#second">' in _section(text(""))
        assert (
            'tables of <a href="#harder">harder questions</a> and of <a href="#second">the '
            "second edition</a> in this subject."
        ) in text(f"subjects/{subject}")
    algebra = _section(text("subjects/algebra"))
    assert 'id="second-title">Second edition in Algebra</h2>' in algebra
    assert "20 other questions, of the same types as the first ones, drawn again" in algebra
    assert "as for the questions of the second edition of the other subjects" in algebra
    for folder in ("data", "cite", "method"):
        assert stored.sha256 in text(folder), folder
    assert "<p>The second edition is edition demo-second: 120 questions in 6" in text("data")
    assert '<th scope="row">Second edition</th>' in text("method")
    assert "any question or answer of this edition changes" in text("method")
    assert "<li>The second edition holds the types of question of the first" in text("method")
    assert '<p class="runs-name">Runs of the second edition:</p>' in text("data")
    # The logs of every edition are published and linked.
    published = {path.name for path in (out / "logs").glob("*.eval")}
    assert published == {part.log_file for part in read_parts(logs)[0]}
    assert all(f'href="../logs/{name}"' in text("data") for name in published)


# The news.


def test_the_news_and_the_feed_tell_the_editions_apart(logs: Path, files: dict[str, Path]) -> None:
    report = _collect(logs, files, "harder", "second")
    parts = read_parts(logs)[0]
    today = (date.fromisoformat(utc_day(parts[0].created)) + timedelta(days=1)).isoformat()
    daily = build_daily(parts, report, today=today, edition=load_edition("demo"))
    # The questions of the day, and those to practise, are those of the guide.
    assert all(key.startswith("demo/") for key in daily.questions)
    assert all(found.id.startswith("demo/") for found in daily.practice)
    kinds = Counter((event.kind, event.part) for event in daily.events)
    assert kinds["answers", ""] == kinds["answers", "harder"] == kinds["answers", "second"] == 1
    feed = render_feed(report, daily)
    ids = re.findall(r"<id>([^<]+)</id>", feed)
    assert len(ids) == len(set(ids)) == len(daily.events) + 1
    keys = [event.key for event in daily.events]
    assert len(keys) == len(set(keys))
    assert sum(key.startswith("second/") for key in keys) == kinds.total() // 3
    assert sum(key.startswith("harder/") for key in keys) == kinds.total() // 3
    assert f"The first answers to questions of the second edition: {2 * IN_DEMO} from" in feed
    assert "finished 6 subjects in the second edition</title>" in feed
    # The page lists the newest changes only; the feed holds every one of them.
    page = render_page(report, daily=daily, feed_link="feed.xml")
    listed = page.split('id="news-title"', 1)[1].split("</section>", 1)[0]
    assert listed.count("<li>") == 6 < len(daily.events)


SECOND = Condition("second-2027", "2" * 64, "0.1", "1", "0.2", True)


def _part(model: str, day: str, outcomes: list[str], subject: str, expected: int) -> Part:
    part = Part(
        model=model,
        log_file=f"{model.replace('/', '-')}-{day}-{subject}.eval",
        created=f"{day}T10:00:00+00:00",
        status="success",
        condition=SECOND,
        edition_subjects={"algebra": expected, "integral_calc": expected},
        settings={},
        versions={},
        completed=f"{day}T11:00:00+00:00",
    )
    part.scored = {
        f"second-2027/{subject}/template/{number:03d}": Answer(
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
        harder=None,
        units=None,
        geometry=None,
        statistics=None,
        second=SimpleNamespace(subjects=subjects),
        rules={"minimum_questions": minimum},
    )


def test_the_news_name_the_second_edition() -> None:
    few = [_part("google/a", "2027-01-10", ["correct"] * 8 + ["incorrect"] * 2, "algebra", 10)]
    found = events(history(few, SECOND), ["algebra", "integral_calc"], part="second")
    assert [(event.kind, event.part) for event in found] == [
        ("answers", "second"),
        ("finished", "second"),
    ]
    assert all(event.key.startswith("second/2027-01-10/") for event in found)
    assert event_words(found[0], _names()) == (
        "10 January 2027: 10 new answers to questions of the second edition, 2 wrong",
        "The first answers to questions of the second edition: 10 from 1 model; 2 of them "
        "were wrong.",
    )
    assert event_words(found[1], _names()) == (
        "Model A finished Algebra in the second edition: 8 of 10 right",
        "Model A has answered all 10 questions of Algebra in the second edition: 8 right.",
    )
    many = [
        _part("google/a", "2027-01-10", ["correct"] * 60 + ["incorrect"] * 60, "algebra", 120),
        _part("google/a", "2027-01-10", ["correct"] * 120, "integral_calc", 120),
    ]
    words = {
        event.kind: event_words(event, _names())
        for event in events(history(many, SECOND), ["algebra", "integral_calc"], part="second")
    }
    assert words["finished"] == (
        "Model A finished 2 subjects in the second edition",
        "Model A has answered all 240 questions of 2 subjects in the second edition. "
        "Right: 50.0% in Algebra and 100% in Integral calculus.",
    )
    assert words["warning"][0] == "Warning: Model A in Algebra in the second edition"
    assert words["warning"][1].startswith("Warning: Model A in Algebra in the second edition. 60")
    plain = events(history(many, SECOND), ["algebra", "integral_calc"])
    assert not any("edition" in " ".join(event_words(event, _names())) for event in plain)


# The commands.


def test_the_commands_take_a_second_edition(
    files: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out, second = tmp_path / "simulated", str(files["second"])
    arguments = ["simulate", "--out", str(out), "--edition", "demo", "--profiles", "steady"]
    assert main([*arguments, "--second", second]) == 0
    said = capsys.readouterr().out
    assert "second edition success, planned wrong answers" in said
    assert ", 0 warnings of the second edition" in said
    page = (out / "report" / "index.html").read_text(encoding="utf-8")
    assert '<h2 class="card-head" id="second-title">Second edition</h2>' in page
    assert repeats_sentence(repeated(load_edition("demo"), load_edition(second))) in page

    report = ["report", str(out / "logs"), "--out", str(tmp_path / "report"), "--edition", "demo"]
    assert main([*report, "--second", str(tmp_path / "missing.jsonl")]) == 2
    assert "The second edition cannot be read" in capsys.readouterr().err
    assert main([*report, "--second", second]) == 0
    assert ", 0 warnings of the second edition" in capsys.readouterr().out
    assert main(report) == 0
    assert "second edition" not in capsys.readouterr().out


def test_a_session_writes_the_page_with_every_table(
    files: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = tmp_path / "models.toml"
    text = SETTINGS.format(harder=files["harder"], second=files["second"])
    settings.write_text(text.replace("suggestion_test = true\n", ""), encoding="utf-8")
    site = tmp_path / "site"
    arguments = ["run", "--models", str(settings), "--logs", str(tmp_path / "logs")]
    arguments += ["--state", str(tmp_path / "state"), "--site", str(site), "--publish-logs"]
    for _ in range(2):
        assert main(arguments) == 0
    body = (site / "index.html").read_text(encoding="utf-8").split("</style>")[1]
    assert "Harder questions</h2>" in body and "econd edition" not in body
    assert main(arguments) == 0
    assert f"second edition finished, {IN_DEMO} of {IN_DEMO}" in capsys.readouterr().out
    page = (site / "index.html").read_text(encoding="utf-8")
    assert "Second edition</h2>" in page
    same = repeated(load_edition("demo"), load_edition(str(files["second"])))
    assert repeats_sentence(same) in _section(page)
    # The logs of the three editions are published and linked.
    published = {path.name for path in (site / "logs").glob("*.eval")}
    assert published == {part.log_file for part in read_parts(tmp_path / "logs")[0]}
    assert len(published) == 3 and all(f'href="logs/{name}"' in page for name in published)
