"""The questions of probability and statistics: a set of their own, asked after geometry."""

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
from mostlyright.answers.check import AnswerSpec, check_answer
from mostlyright.cli import main
from mostlyright.daily import (
    GEOMETRY_SUBJECT_TEMPLATES,
    STATISTICS_SUBJECT_TEMPLATES,
    SUBJECT_TEMPLATES,
    TOPICS,
    UNIT_SUBJECT_TEMPLATES,
    build_daily,
    events,
)
from mostlyright.edition import (
    build_edition,
    load_edition,
    load_geometry_edition,
    load_harder_edition,
    load_second_edition,
    load_statistics_edition,
    load_units_edition,
    write_edition,
)
from mostlyright.page import OTHERS, Site, event_words, render_feed, render_page
from mostlyright.questions import (
    GEOMETRY_GENERATOR_VERSION,
    GEOMETRY_TEMPLATES,
    HARDER_GENERATOR_VERSION,
    LEVELS,
    STATISTICS_GENERATOR_VERSION,
    STATISTICS_TEMPLATES,
    UNITS_GENERATOR_VERSION,
)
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
    to_json,
    to_markdown,
    utc_day,
)
from mostlyright.runner import (
    FINISHED,
    GEOMETRY_QUESTIONS,
    HARDER_QUESTIONS,
    NOT_STARTED,
    SECOND_EDITION,
    STATISTICS_QUESTIONS,
    SUGGESTION_TEST,
    UNIT_QUESTIONS,
    Progress,
    run_once,
)
from mostlyright.simulate import PROFILES, planned_counts, responder
from mostlyright.site import render_site
from mostlyright.tasks import form_hint

from .test_harder_table import apart_from

ROOT = Path(__file__).resolve().parents[2]
METHOD = ROOT / "docs" / "METHOD.md"
IN_DEMO, IN_HARDER, IN_UNITS = 120, 30, 20
#: One question of each type.
IN_GEOMETRY, IN_STATISTICS = len(GEOMETRY_TEMPLATES), len(STATISTICS_TEMPLATES)
SUBJECTS = ("probability", "statistics")
NAMES = {"probability": "Probability", "statistics": "Statistics"}
IN_WORDS = {6: "six", 12: "twelve"}


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Small editions: this set, the two others with subjects of their own, a second, a harder."""
    folder = tmp_path_factory.mktemp("editions")
    found = {
        "statistics": build_edition(
            "statistics-small", per_template=1, salt="tests", generator=STATISTICS_GENERATOR_VERSION
        ),
        "geometry": build_edition(
            "geometry-small", per_template=1, salt="tests", generator=GEOMETRY_GENERATOR_VERSION
        ),
        "units": build_edition("units-small", per_template=1, generator=UNITS_GENERATOR_VERSION),
        "second": build_edition("demo-second", per_template=5, salt="another draw"),
        "harder": build_edition("harder-small", per_template=1, generator=HARDER_GENERATOR_VERSION),
    }
    paths = {}
    for name, edition in found.items():
        paths[name] = folder / f"{edition.name}.jsonl"
        write_edition(edition, paths[name])
    return paths


def _ask(profile: str, edition: str | Path, logs: Path) -> None:
    """Put every question of an edition to a simulated model."""
    found = PROFILES[profile]
    answers = responder(found, load_edition(str(edition)))
    model = get_model(found.model, custom_outputs=answers, memoize=False)
    log = run_eval(
        mostlyright(edition=str(edition)), model=model, log_dir=str(logs), display="none"
    )[0]
    assert log.status == "success"


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory, files: dict[str, Path]) -> Path:
    """Two simulated models on the demo edition and on each of the five other editions."""
    folder = tmp_path_factory.mktemp("logs")
    for profile in ("steady", "weak-integrals"):
        for edition in ("demo", *files.values()):
            _ask(profile, edition, folder)
    return folder


def _collect(logs: Path, files: dict[str, Path], *names: str) -> Report:
    digests = {name: load_edition(str(files[name])).sha256 for name in names}
    return collect(logs, edition="demo", **digests)


# The edition.


def test_the_set_has_twelve_types_of_question_in_each_subject() -> None:
    assert tuple(STATISTICS_SUBJECT_TEMPLATES) == SUBJECTS
    assert all(len(found) == 12 for found in STATISTICS_SUBJECT_TEMPLATES.values())
    listed = [(key, name) for key, found in STATISTICS_SUBJECT_TEMPLATES.items() for name in found]
    assert sorted(listed) == sorted(STATISTICS_TEMPLATES)
    assert len(set(listed)) == IN_STATISTICS == 24
    # No subject of the set is a subject of the guide or of another set.
    others = {*SUBJECT_TEMPLATES, *UNIT_SUBJECT_TEMPLATES, *GEOMETRY_SUBJECT_TEMPLATES}
    assert not set(SUBJECTS) & others


def test_only_an_edition_of_the_set_is_taken_for_it(files: dict[str, Path]) -> None:
    edition = load_statistics_edition(str(files["statistics"]))
    assert (edition.name, edition.generator_version) == (
        "statistics-small",
        STATISTICS_GENERATOR_VERSION,
    )
    counted = Counter(question.subject for question in edition.questions)
    assert counted == dict.fromkeys(SUBJECTS, 12)
    for other in ("demo", *(str(files[name]) for name in files if name != "statistics")):
        with pytest.raises(ValueError, match="no questions of the probability and statistics set"):
            load_statistics_edition(other)
    for load in (load_harder_edition, load_units_edition, load_geometry_edition):
        with pytest.raises(ValueError, match="statistics-small"):
            load(str(files["statistics"]))
    with pytest.raises(ValueError, match="statistics-small"):
        load_second_edition(str(files["statistics"]), load_edition("demo"))


# The settings and the sessions.


def test_the_settings_name_the_questions_of_the_set() -> None:
    assert parse_registry('edition = "demo"').statistics_edition is None
    found = parse_registry('edition = "demo"\nstatistics_edition = "statistics-small"')
    assert (found.edition, found.statistics_edition) == ("demo", "statistics-small")
    for bad in ("true", "7", '""'):
        with pytest.raises(RegistryError, match="statistics_edition"):
            parse_registry(f"statistics_edition = {bad}")
    for others in (
        'edition = "demo"',
        'edition = "pilot"\nharder_edition = "demo"',
        'edition = "pilot"\nunits_edition = "demo"',
        'edition = "pilot"\ngeometry_edition = "demo"',
        'edition = "pilot"\nsecond_edition = "demo"',
    ):
        with pytest.raises(RegistryError, match="statistics_edition must name another edition"):
            parse_registry(f'{others}\nstatistics_edition = "demo"')


SETTINGS = """
edition = "demo"
harder_edition = "{harder}"
units_edition = "{units}"
geometry_edition = "{geometry}"
statistics_edition = "{statistics}"
second_edition = "{second}"
suggestion_test = true

[[model]]
id = "mockllm/open"
name = "Open"
cost = "free"
connections = 4
"""


def test_a_session_asks_the_set_after_geometry_and_before_the_second_edition(
    files: dict[str, Path], tmp_path: Path
) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    text = SETTINGS.format(**{name: str(path) for name, path in files.items()})
    registry = parse_registry(text)
    planned = run_once(registry, logs, state, dry_run=True)[0]
    order = [
        HARDER_QUESTIONS,
        SUGGESTION_TEST,
        UNIT_QUESTIONS,
        GEOMETRY_QUESTIONS,
        STATISTICS_QUESTIONS,
        SECOND_EDITION,
    ]
    assert list(planned.tests) == order and STATISTICS_QUESTIONS == "probability and statistics"
    assert planned.tests[STATISTICS_QUESTIONS] == Progress(NOT_STARTED, 0, IN_STATISTICS, 0)
    sessions = [run_once(registry, logs, state)[0] for _ in range(7)]
    asked = [[name for name, test in status.tests.items() if test.asked] for status in sessions]
    assert asked == [[], *([name] for name in order)]
    finished = Progress(FINISHED, IN_STATISTICS, IN_STATISTICS, IN_STATISTICS)
    assert sessions[5].tests[STATISTICS_QUESTIONS] == finished
    assert sessions[5].tests[SECOND_EDITION] == Progress(NOT_STARTED, 0, IN_DEMO, 0)
    planned = run_once(registry, logs, state, dry_run=True)[0]
    assert (planned.note, planned.asked) == ("", 0)
    names = Counter(part.condition.edition for part in read_parts(logs)[0])
    assert names == dict.fromkeys(["demo", *(path.stem for path in files.values())], 1)
    # Without the setting, the set is not asked and not planned.
    line = f'statistics_edition = "{files["statistics"]}"\n'
    assert line in text
    status = run_once(parse_registry(text.replace(line, "")), logs, state, dry_run=True)[0]
    assert list(status.tests) == [name for name in order if name != STATISTICS_QUESTIONS]
    # An edition of another kind is refused before anything is asked.
    wrong = replace(registry, statistics_edition="demo")
    with pytest.raises(ValueError, match="no questions of the probability and statistics set"):
        run_once(wrong, tmp_path / "l", tmp_path / "s", dry_run=True)


# The report.


def test_the_sets_are_never_added_up(logs: Path, files: dict[str, Path]) -> None:
    alone = _collect(logs, files)
    both = _collect(logs, files, "statistics")
    every = _collect(logs, files, *files)
    assert alone.statistics is None
    # Every other table is the same with and without this set.
    assert replace(apart_from(both, "statistics"), skipped=[]) == replace(alone, skipped=[])
    without = _collect(logs, files, "harder", "units", "geometry", "second")
    assert replace(apart_from(every, "statistics"), skipped=[]) == replace(without, skipped=[])
    names = ["harder", "units", "geometry", "statistics", "second"]
    assert [name for name, _ in editions(every)] == names == list(EDITIONS)
    statistics = every.statistics
    assert statistics is not None and statistics == both.statistics
    stored = load_edition(str(files["statistics"]))
    assert statistics.condition.edition_sha256 == stored.sha256
    assert [subject["key"] for subject in statistics.subjects] == list(SUBJECTS)
    assert [subject["questions"] for subject in statistics.subjects] == [12, 12]
    for profile in ("steady", "weak-integrals"):
        planned = planned_counts(PROFILES[profile], stored)
        [model] = [found for found in statistics.models if found.model == PROFILES[profile].model]
        counted = {key: found.incorrect.count for key, found in model.subjects.items()}
        assert counted == {key: row["incorrect"] for key, row in planned.items()}
        assert model.overall.scored == IN_STATISTICS and model.overall.complete
    assert (statistics.warnings, statistics.tested_pairs, statistics.rules) == ([], 0, every.rules)
    # Without its name, a log of the set is one that was not used.
    theirs = {
        part.log_file for part in read_parts(logs)[0] if part.condition.edition == stored.name
    }
    assert len(theirs) == 2 and theirs <= {item["log"] for item in alone.skipped}
    assert not theirs & {item["log"] for item in both.skipped}


def test_the_json_and_the_text_hold_the_table_of_the_set(
    logs: Path, files: dict[str, Path]
) -> None:
    alone, both = _collect(logs, files), _collect(logs, files, "statistics")
    assert "statistics" not in json.loads(to_json(alone))
    assert "robability" not in to_markdown(alone)
    data = json.loads(to_json(both))["statistics"]
    assert data["condition"]["edition"] == "statistics-small"
    assert data["condition"]["generator_version"] == STATISTICS_GENERATOR_VERSION
    assert not {*EDITIONS, "suggestion", "pictures"} & data.keys()
    text = to_markdown(both)
    assert text.index("## Probability and statistics") > text.index("### Sequences and series")
    assert (
        f"{IN_STATISTICS} questions of probability and statistics. The answer to each is one exact "
        "number or a pair of exact numbers, and it is checked in the same way as the answers "
        "above."
    ) in text
    every = to_markdown(_collect(logs, files, *files))
    places = [every.index(f"## {OTHERS[name].title}") for name in EDITIONS]
    assert places == sorted(places)


def test_an_answer_of_the_set_is_one_number_or_a_pair() -> None:
    """What the pages, the report and the method say of every answer."""
    edition = build_edition(
        "statistics-words", per_template=30, salt="words", generator=STATISTICS_GENERATOR_VERSION
    )
    assert {question.kind for question in edition.questions} == {"number", "tuple"}
    for question in edition.questions:
        assert len(question.names) == (2 if question.kind == "tuple" else 0), question.id
        # A rational number, a root, a power of e or a logarithm; no percentage, no decimal.
        # The number e itself is written as E, as in the editions of the first set.
        words = set(re.findall(r"[A-Za-z]+", question.answer))
        assert words <= {"sqrt", "exp", "log", "E"}, (question.id, question.answer)
        assert not re.search(r"[%.]", question.answer), (question.id, question.answer)
        # A share is asked for as a number between 0 and 1, and nothing in percent.
        asked = question.prompt.rsplit(". ", 1)[-1]
        assert "percent" not in asked, question.id
        if re.search(r"\bWhat share\b", asked):
            assert "as a number between 0 and 1" in asked, question.id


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

    @property
    def twice(self) -> list[str]:
        """Return the identifiers that stand more than once."""
        return [name for name, count in Counter(self.ids).items() if count > 1]


def _section(page: str) -> str:
    """Return the section of the set, up to the next section."""
    start = '<section class="statistics" id="statistics"'
    return page.split(start, 1)[1].split("</section>", 1)[0]


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()


def _shown(page: str) -> str:
    """Return a page without its styles and scripts: what a reader sees, with its tags."""
    return re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.DOTALL)


def test_the_page_has_a_table_of_the_set(logs: Path, files: dict[str, Path]) -> None:
    page = render_page(_collect(logs, files, "statistics"))
    section = _section(page)
    assert (
        f"{IN_STATISTICS} other questions, of probability and statistics, where an answer is one "
        "exact number or a pair of exact numbers."
    ) in section
    assert "in the same subjects" not in section
    assert "never added to those of another table." in section and "within 1%" not in section
    assert f"All {2 * IN_STATISTICS} answers of 2 models are in." in section
    assert "With only 12 questions in a subject, the table gives counts" in section
    heads = [_text(cell) for cell in re.findall(r'<th scope="col"[^>]*>(.*?)</th>', section)]
    assert heads[1:3] == list(NAMES.values())
    assert (
        'There is also a <a href="#statistics">table of probability and statistics questions</a>.'
    ) in page
    assert '<a href="#statistics"><span class="more-name">Probability and statistics</span>' in page
    assert "<h2>Probability and statistics by subject</h2>" in page
    assert "<p>Runs of the probability and statistics questions:</p>" in page
    assert "Number of replies to the probability and statistics questions by outcome" in page
    assert (
        f"{IN_STATISTICS} questions of probability and statistics have a table of their own."
    ) in page
    assert f"and {2 * IN_STATISTICS} answers to probability and statistics questions." in _text(
        page
    )
    body = _shown(page)
    for word in ("arder questions", "econd edition", "hysics", "eometry"):
        assert word not in body, word


def test_the_method_on_the_page_says_how_the_set_is_asked_and_what_it_leaves_out(
    logs: Path, files: dict[str, Path]
) -> None:
    page = render_page(_collect(logs, files, "statistics"))
    method = page.split("<li>The probability and statistics questions are a set of their own", 1)[1]
    method = _text(method.split("</li>", 1)[0])
    assert method.startswith(", with 12 questions per subject. Each asks for one exact number or")
    for words in (
        "the question states it, and no table of a distribution is needed.",
        "every reference answer is computed in two ways",
        "In a statistics course such results are usually rounded. Here an exact value is asked "
        "for, as in the questions of the guide.",
        "A decimal is right when it is exactly the value, such as 0.05 for 1/20.",
        "The right value given as a rounded decimal is counted as unreadable, not as wrong, and "
        "so is an answer with a percent sign.",
        "A question that asks for a share therefore asks for a number between 0 and 1.",
        "no decision on fewer than 100 questions in a subject",
        "Their results are never added to those of the other questions.",
    ):
        assert words in method, words
    assert (
        "<li>The probability and statistics questions are exercises with exact answers. A "
        "question that needs the formula of an interval or of a test statistic gives it, so it "
        "tests calculation and reading, not the choice of a method. No question asks what a "
        "result means, or for an analysis of data with software.</li>"
    ) in page


@pytest.mark.parametrize(
    ("kind", "reference", "answer", "expected"),
    [
        # A decimal that is exactly the value is right, alone and in a pair.
        ("number", "1/20", "0.05", ("correct", "equal")),
        ("number", "1/20", "0.050", ("correct", "equal")),
        ("tuple", "(16083/200, 16337/200)", "(80.415, 81.685)", ("correct", "equal")),
        # A rounded one is not counted as right and not as wrong.
        ("number", "5/42", "0.119", ("invalid", "not_exact")),
        ("number", "5/42", "0.12", ("invalid", "not_exact")),
        ("number", "1 - exp(-3)", "0.9502", ("invalid", "not_exact")),
        ("tuple", "(80, 20/7)", "(80, 2.86)", ("invalid", "not_exact")),
        ("tuple", "(16083/200, 16337/200)", "(80.42, 81.69)", ("invalid", "not_exact")),
        # An answer with a percent sign cannot be read.
        ("number", "1/20", "5%", ("invalid", "unreadable")),
        ("number", "1/20", "5\\%", ("invalid", "unreadable")),
        ("number", "5/42", "11.9%", ("invalid", "unreadable")),
        ("tuple", "(80, 1/20)", "(80, 5%)", ("invalid", "unreadable")),
        # A decimal that is another number is wrong.
        ("number", "5/42", "0.13", ("incorrect", "different")),
    ],
)
def test_what_the_pages_say_of_decimals_and_percent_signs_is_what_the_checker_does(
    kind: str, reference: str, answer: str, expected: tuple[str, str]
) -> None:
    verdict = check_answer(f"ANSWER: {answer}", AnswerSpec(kind=kind, reference=reference))
    assert (verdict.outcome.value, verdict.reason) == expected


def test_the_subjects_of_the_set_have_tiles_after_all_others(
    logs: Path, files: dict[str, Path]
) -> None:
    report = _collect(logs, files, "units", "geometry", "statistics")
    page = render_page(report)
    tiles = page.split('id="subjects"', 1)[1].split("</ul>", 1)[0]
    links = re.findall(r'<li><a href="([^"]+)">', tiles)
    assert links[-6:] == [
        *("#units-physics", "#units-chemistry"),
        *(f"#geometry-{key}" for key in GEOMETRY_SUBJECT_TEMPLATES),
        *(f"#statistics-{key}" for key in SUBJECTS),
    ]
    assert len(links) == len(report.subjects) + 6
    names = [_text(name) for name in re.findall(r'<span class="pick-name">(.*?)</span>', tiles)]
    assert names[-2:] == list(NAMES.values())
    first = tiles.split('<a href="#statistics-probability">', 1)[1].split("</li>", 1)[0]
    assert "Bayes\u2019 rule, binomial probabilities" in first
    assert "All 2 models finished" in first
    found = _Page(page)
    # The subject statistics and the set have a name in common, and no identifier.
    assert {"statistics", *(f"statistics-{key}" for key in SUBJECTS)} <= set(found.ids)
    assert found.twice == []
    # Every link inside the page has its place.
    assert all(link[1:] in found.ids for link in found.links if link.startswith("#") and link[1:])
    plain = render_page(replace(_collect(logs, files), skipped=[]))
    assert "robability" not in _shown(plain) and 'id="statistics' not in plain


def test_a_guide_of_the_subjects_themselves_keeps_every_identifier_apart(
    logs: Path, files: dict[str, Path]
) -> None:
    """An edition of the set as the guide's own, alone and beside another one of the set."""
    alone = collect(logs, edition="statistics-small")
    for report in (alone, replace(alone, statistics=alone)):
        page = render_page(report)
        found = _Page(page)
        assert found.twice == []
        assert all(
            link[1:] in found.ids for link in found.links if link.startswith("#") and link[1:]
        )
        assert '<h3 id="subject-statistics">Statistics</h3>' in page
        assert '<h3 id="probability">Probability</h3>' in page
        for path, text in render_site(report, None, site=Site()).items():
            assert _Page(text).twice == [], path
    # No other subject shares its key with a table.
    guide = {*SUBJECT_TEMPLATES, *UNIT_SUBJECT_TEMPLATES, *GEOMETRY_SUBJECT_TEMPLATES}
    assert not guide & set(OTHERS)


def test_the_page_names_every_table_beside_the_first(logs: Path, files: dict[str, Path]) -> None:
    page = render_page(_collect(logs, files, *files))
    assert (
        ' There are also tables of <a href="#harder">harder questions</a>, of '
        '<a href="#units">physics and chemistry questions</a>, of '
        '<a href="#geometry">geometry questions</a>, of '
        '<a href="#statistics">probability and statistics questions</a> and of '
        '<a href="#second">the second edition</a>.'
    ) in page
    tiles = page.split('<ul class="more-list">', 1)[1].split("</ul>", 1)[0]
    assert re.findall(r'href="(#\w+)"', tiles) == [f"#{name}" for name in EDITIONS]
    assert '<h2 id="more-title">Five more tests</h2>' in page
    places = [page.index(f'id="{name}"') for name in EDITIONS]
    assert places == sorted(places)
    runs = [page.index(f"Runs of {OTHERS[name].named}:") for name in EDITIONS]
    assert runs == sorted(runs)
    assert (
        f"{2 * IN_HARDER} answers to harder questions, {2 * IN_UNITS} answers to physics and "
        f"chemistry questions, {2 * IN_GEOMETRY} answers to geometry questions, "
        f"{2 * IN_STATISTICS} answers to probability and statistics questions and "
        f"{2 * IN_DEMO} answers to questions of the second edition."
    ) in _text(page)


def test_an_edition_of_the_set_alone_is_not_called_university_mathematics(
    logs: Path, files: dict[str, Path]
) -> None:
    stored = load_edition(str(files["statistics"]))
    body = _text(_shown(render_page(collect(logs, edition=stored.name))))
    assert "university mathematics" not in body and "course question" in body
    assert all(name in body for name in NAMES.values())


def test_the_pages_say_how_far_the_models_have_got(logs: Path, files: dict[str, Path]) -> None:
    """No model has begun a subject, one has, one of two has finished, and all have."""
    report = _collect(logs, files, "statistics")
    statistics = report.statistics
    assert statistics is not None
    first, second = statistics.models
    only = {"probability": second.subjects["probability"]}

    def pages(models: list[object]) -> tuple[str, dict[str, str]]:
        found = replace(report, statistics=replace(statistics, models=models))
        site = render_site(found, None, site=Site())
        texts = {key: _text(site[f"subjects/{key}/index.html"]) for key in SUBJECTS}
        return _text(_section(render_page(found))), texts

    states = {
        "none": [replace(first, subjects={}, overall=replace(first.overall, scored=0))],
        "one subject": [
            replace(second, subjects=only, overall=replace(second.overall, scored=12)),
        ],
        "one of two": [
            first,
            replace(second, subjects=only, overall=replace(second.overall, scored=12)),
        ],
        "all": [first, second],
    }
    main_page = {name: pages(models) for name, models in states.items()}
    assert "So far 0 of 24 answers are in, from 1 model." in main_page["none"][0]
    assert (
        "So far 12 of 24 answers are in, from one of the guide\u2019s two models."
    ) in main_page["one subject"][0]
    assert "So far 36 of 48 answers are in, from 2 models." in main_page["one of two"][0]
    assert "All 48 answers of 2 models are in." in main_page["all"][0]
    nothing = "No model has answered a question of this subject yet."
    for key in SUBJECTS:
        assert nothing in main_page["none"][1][key]
        assert "All 24 answers are in." in main_page["all"][1][key]
    assert nothing in main_page["one subject"][1]["statistics"]
    assert (
        "One of the guide\u2019s two models has answered these questions so far; all its 12 answers "
        "are in."
    ) in main_page["one subject"][1]["probability"]
    waiting = "So far 12 of 24 answers are in, from 1 of 2 models."
    assert waiting in main_page["one of two"][1]["statistics"]
    # What an answer is does not depend on how many there are.
    for _, texts in main_page.values():
        assert all("asks for one exact number or a pair" in text for text in texts.values())


#: What the page of a subject says of the answers, for each set with subjects of its own.
ANSWERS = {
    "units": (UNIT_SUBJECT_TEMPLATES, "The answer to each question is a number with its unit."),
    "geometry": (
        GEOMETRY_SUBJECT_TEMPLATES,
        "Each question describes a figure in words, numbers and coordinates, without a picture, "
        "and asks for one exact number.",
    ),
    "statistics": (
        STATISTICS_SUBJECT_TEMPLATES,
        "Each question asks for one exact number or a pair of exact numbers, and states the "
        "conventions that its answer depends on. An answer is right when it equals the computed "
        "one. A decimal is right when it is exactly the value, such as 0.05 for 1/20. The right "
        "value given as a rounded decimal is counted as unreadable, not as wrong, and so is an "
        "answer with a percent sign.",
    ),
}


def test_the_page_of_a_subject_says_what_is_true_of_the_answers_of_its_set(
    logs: Path, files: dict[str, Path]
) -> None:
    report = _collect(logs, files, *files)
    assert set(ANSWERS) == {name for name, other in OTHERS.items() if other.own_subjects}
    site = render_site(report, None, site=Site())
    for part, (subjects, _) in ANSWERS.items():
        for key in subjects:
            text = _text(site[f"subjects/{key}/index.html"])
            said = [name for name, (_, words) in ANSWERS.items() if words in text]
            assert said == [part], key
    for key in SUBJECT_TEMPLATES:
        text = _text(site[f"subjects/{key}/index.html"])
        assert not [name for name, (_, words) in ANSWERS.items() if words in text], key


def test_every_page_of_the_site_leads_to_the_set(
    logs: Path, files: dict[str, Path], tmp_path: Path
) -> None:
    out = tmp_path / "site"
    first = utc_day(read_parts(logs)[0][0].created)
    day = (date.fromisoformat(first) + timedelta(days=1)).isoformat()
    stored = load_edition(str(files["statistics"]))
    arguments = ["report", str(logs), "--edition", "demo"]
    for name, path in files.items():
        arguments += [f"--{name}", str(path)]
    arguments += ["--publish-logs"]
    address = "https://example.org/guide/"
    assert main([*arguments, "--out", str(out), "--today", day, "--address", address]) == 0
    pages = {path: _Page(path.read_text(encoding="utf-8")) for path in out.rglob("*.html")}
    for path, page in pages.items():
        assert page.twice == [], path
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

    def others(folder: str) -> set[str]:
        """Return the subjects that a page lists as the other ones."""
        listed = text(folder).split("<h2>Other subjects</h2>", 1)[1]
        return set(re.findall(r'href="../../subjects/(\w+)/"', listed.split("<footer", 1)[0]))

    every = {
        *SUBJECT_TEMPLATES,
        *UNIT_SUBJECT_TEMPLATES,
        *GEOMETRY_SUBJECT_TEMPLATES,
        *SUBJECTS,
    }
    tiles = text("").split('id="subjects"', 1)[1].split("</ul>", 1)[0]
    for subject, name in NAMES.items():
        assert f'<a href="subjects/{subject}/">' in _section(text(""))
        assert f'<li><a href="subjects/{subject}/">' in tiles
        page = text(f"subjects/{subject}")
        assert f"<h1>{name}</h1>" in page
        assert "answered the 12 questions of this subject right, wrong or not at all" in page
        assert "Edition statistics-small." in page and "All 24 answers are in." in page
        assert "In US colleges these topics usually belong to Introduct" in page
        assert "Past questions of the day" not in page
        practice = text(f"subjects/{subject}/practice")
        assert f"<h1>Practice questions in {name}</h1>" in practice
        assert practice.count('<article class="practice-item"') == 12
        assert "Give one exact number" in practice
        assert f'<a href="../subjects/{subject}/practice/">{name}</a>' in text("use")
        # Every question of the subject can be read, and its page leads there.
        listed = f"questions/all/statistics-small/{subject}"
        assert (
            f'<p class="listed-link"><a href="../../{listed}/">All 12 questions of this '
            "subject</a></p>"
        ) in page
        assert f"<h1>All questions in {name}</h1>" in text(listed)
        assert text(listed).count('<div class="exercise">') == 12
    for subject in every:
        assert others(f"subjects/{subject}") == every - {subject}, subject
    assert "The questions of this subject cover Bayes\u2019 rule, binomial probabilities" in text(
        "subjects/probability"
    )
    for folder in ("data", "cite", "method"):
        assert stored.sha256 in text(folder), folder
    assert (
        "<p>The probability and statistics questions are edition statistics-small: 24 questions "
        "in 2 subjects, with the SHA-256 digest"
    ) in text("data")
    # The page with all the questions has the set, and the file of its edition comes too.
    assert (
        '<section class="part" id="statistics"><div class="part-head">'
        "<h2>Probability and statistics</h2>"
    ) in text("questions/all")
    assert "<p>Edition statistics-small: 24 questions in 2 subjects.</p>" in text("questions/all")
    written = out / "editions" / "statistics-small.jsonl"
    assert load_edition(str(written)).sha256 == stored.sha256
    assert '<a href="../editions/statistics-small.jsonl">Its file</a>' in text("data")
    assert '<th scope="row">Probability and statistics</th>' in text("method")
    assert f"generator {STATISTICS_GENERATOR_VERSION}" in text("method")
    assert "<li>The probability and statistics questions are a set of their own" in text("method")
    assert ('<p class="runs-name">Runs of the probability and statistics questions:</p>') in text(
        "data"
    )
    record = text("data").split('<script type="application/ld+json">', 1)[1].split("</script>")[0]
    assert json.loads(record)["keywords"][-3:] == ["probability", "statistics", "wrong answers"]
    # Without the set, no page of the site but Method names it.
    plain = tmp_path / "plain"
    assert main([*arguments[:4], "--out", str(plain), "--today", day, "--address", address]) == 0
    assert not (plain / "subjects" / "probability").exists()
    # The page Method tells of the program, whatever it is asked to show.
    for path in plain.rglob("*.html"):
        if path.parent.name != "method":
            shown = _shown(path.read_text(encoding="utf-8"))
            assert "robability and statistics" not in shown, path


# The news.


def test_the_news_and_the_feed_name_the_set(logs: Path, files: dict[str, Path]) -> None:
    report = _collect(logs, files, *files)
    parts = read_parts(logs)[0]
    today = (date.fromisoformat(utc_day(parts[0].created)) + timedelta(days=1)).isoformat()
    geometry, statistics = (load_edition(str(files[name])) for name in ("geometry", "statistics"))
    guide = load_edition("demo")
    daily = build_daily(parts, report, today=today, edition=guide)
    # Without the edition of the set, only the questions of the guide can be practised.
    assert all(found.id.startswith("demo/") for found in daily.practice)
    site = render_site(report, daily, site=Site())
    assert "subjects/algebra/practice/index.html" in site
    for subject in SUBJECTS:
        assert f"subjects/{subject}/practice/index.html" not in site
        assert "practice/" not in site[f"subjects/{subject}/index.html"]
    daily = build_daily(
        parts,
        report,
        today=today,
        edition=guide,
        geometry_edition=geometry,
        statistics_edition=statistics,
    )
    theirs = [found for found in daily.practice if found.id.startswith("statistics-small/")]
    assert [found.id for found in theirs] == [question.id for question in statistics.questions]
    assert all(len(found.replies) == 2 and found.check for found in theirs)
    assert sum(found.id.startswith("geometry-small/") for found in daily.practice) == IN_GEOMETRY
    # The questions of the day are those of the guide.
    assert all(key.startswith("demo/") for key in daily.questions)
    kinds = Counter((event.kind, event.part) for event in daily.events)
    assert kinds["answers", ""] == kinds["answers", "statistics"] == 1
    feed = render_feed(report, daily)
    keys = [event.key for event in daily.events]
    assert len(keys) == len(set(keys)) and any(key.startswith("statistics/") for key in keys)
    assert (
        f"The first answers to probability and statistics questions: {2 * IN_STATISTICS} from 2 "
        "models"
    ) in feed
    assert "finished Probability and Statistics</title>" in feed


CONDITION = Condition("statistics-small", "3" * 64, STATISTICS_GENERATOR_VERSION, "1", "0.2", True)


def _part(model: str, outcomes: list[str], subject: str, expected: int) -> Part:
    part = Part(
        model=model,
        log_file=f"{model.replace('/', '-')}-{subject}.eval",
        created="2027-01-10T10:00:00+00:00",
        status="success",
        condition=CONDITION,
        edition_subjects=dict.fromkeys(SUBJECTS, expected),
        settings={},
        versions={},
        completed="2027-01-10T11:00:00+00:00",
    )
    part.scored = {
        f"statistics-small/{subject}/template/{number:03d}": Answer(
            subject, "template", 1, outcome, "", ()
        )
        for number, outcome in enumerate(outcomes)
    }
    return part


def test_the_news_name_the_subjects_of_the_set() -> None:
    subjects = [{"key": key, "name": name} for key, name in NAMES.items()]
    names = SimpleNamespace(
        subjects=[{"key": "algebra", "name": "Algebra"}],
        labels={"google/a": {"name": "Model A"}},
        efforts={"google/a": [""]},
        harder=None,
        units=None,
        geometry=None,
        statistics=SimpleNamespace(subjects=subjects),
        second=None,
        rules={"minimum_questions": 100},
    )
    many = [
        _part("google/a", ["correct"] * 60 + ["incorrect"] * 60, "probability", 120),
        _part("google/a", ["correct"] * 120, "statistics", 120),
    ]
    words = {
        event.kind: event_words(event, names)
        for event in events(history(many, CONDITION), list(SUBJECTS), part="statistics")
    }
    assert words["finished"] == (
        "Model A finished Probability and Statistics",
        "Model A has answered all 240 questions of Probability and Statistics. "
        "Right: 50.0% in Probability and 100% in Statistics.",
    )
    assert words["answers"][0] == (
        "10 January 2027: 240 new answers to probability and statistics questions, 60 wrong"
    )
    assert words["warning"][0] == "Warning: Model A in Probability"


# The commands.


def test_the_commands_take_the_questions_of_the_set(
    files: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out, statistics = tmp_path / "simulated", str(files["statistics"])
    arguments = ["simulate", "--out", str(out), "--edition", "demo", "--profiles", "steady"]
    assert main([*arguments, "--statistics", statistics]) == 0
    said = capsys.readouterr().out
    assert "probability and statistics success, planned wrong answers" in said
    assert ", 0 warnings of the probability and statistics questions" in said
    page = (out / "report" / "index.html").read_text(encoding="utf-8")
    assert ('<h2 class="card-head" id="statistics-title">Probability and statistics</h2>') in page

    report = ["report", str(out / "logs"), "--out", str(tmp_path / "report"), "--edition", "demo"]
    assert main([*report, "--statistics", str(tmp_path / "missing.jsonl")]) == 2
    assert "The probability and statistics questions cannot be read" in capsys.readouterr().err
    assert main([*report, "--statistics", "demo"]) == 2
    assert "no questions of the probability and statistics set" in capsys.readouterr().err
    assert main([*report, "--statistics", statistics]) == 0
    assert ", 0 warnings of the probability and statistics questions" in capsys.readouterr().out
    assert main(report) == 0
    assert "statistics" not in capsys.readouterr().out


def test_an_edition_of_the_set_is_built_by_a_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "statistics-x.jsonl"
    build = ["build-edition", "statistics-x", "--per-template", "1", "--out", str(target)]
    for others in (["--units"], ["--harder"], ["--geometry"], ["--units", "--harder"]):
        assert main([*build, "--statistics", *others]) == 2
        said = capsys.readouterr().err
        assert (
            "An edition is drawn from one set: --harder, --units, --geometry or --statistics."
        ) in said
    assert not target.exists()
    assert main([*build, "--statistics", "--salt", "a public value"]) == 0
    capsys.readouterr()
    built = load_statistics_edition(str(target))
    assert (built.name, len(built.questions)) == ("statistics-x", IN_STATISTICS)
    assert built == build_edition(
        "statistics-x",
        per_template=1,
        salt="a public value",
        generator=STATISTICS_GENERATOR_VERSION,
    )
    assert main(["verify-edition", str(target)]) == 0


def test_a_session_writes_the_page_with_the_table_of_the_set(
    files: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = tmp_path / "models.toml"
    text = SETTINGS.format(**{name: str(path) for name, path in files.items()})
    others = ("harder_edition", "units_edition", "geometry_edition", "second_edition")
    for line in (*others, "suggestion_test"):
        text = re.sub(rf"(?m)^{line} = .*\n", "", text)
    settings.write_text(text, encoding="utf-8")
    site = tmp_path / "site"
    arguments = ["run", "--models", str(settings), "--logs", str(tmp_path / "logs")]
    arguments += ["--state", str(tmp_path / "state"), "--site", str(site), "--publish-logs"]
    arguments += ["--address", "https://example.org/guide/"]
    assert main(arguments) == 0
    first = _shown((site / "index.html").read_text(encoding="utf-8"))
    assert 'id="statistics"' not in first and "robability</" not in first
    assert main(arguments) == 0
    said = capsys.readouterr().out
    assert f"probability and statistics finished, {IN_STATISTICS} of {IN_STATISTICS}" in said
    assert "Probability and statistics</h2>" in (site / "index.html").read_text(encoding="utf-8")
    for subject in SUBJECTS:
        assert (site / "subjects" / subject / "practice" / "index.html").is_file()


# The documents.


def _flat(text: str) -> str:
    """Return a text in one line, without the marks of a quotation."""
    return " ".join(text.replace("\n> ", "\n").split())


def test_the_method_describes_the_probability_and_statistics_questions() -> None:
    """The names, the numbers and the examples of section 16 of the method, from the program."""
    whole = METHOD.read_text(encoding="utf-8")
    section = _flat(whole.split("\n## 16. ", 1)[1].split("\n---\n", 1)[0])
    assert section.startswith(
        "The probability and statistics questions Generator version "
        f"{STATISTICS_GENERATOR_VERSION}."
    )
    # Both sentences of the prompt are quoted as they are asked.
    for kind in ("number", "tuple"):
        assert form_hint(kind) in section
    # The table of section 2 names the types in the words of the pages.
    table = whole.split("### The probability and statistics set", 1)[1].split("###", 1)[0]
    for key, names in STATISTICS_SUBJECT_TEMPLATES.items():
        [row] = [line for line in table.splitlines() if line.startswith(f"| {NAMES[key]} |")]
        assert sorted(row.strip("| ").split(" | ")[1].split(", ")) == sorted(
            TOPICS[name].replace("\u2019", "'") for name in names
        )
    assert (
        "not from mistakes of models; no model was asked a question of the set through the guide "
        "before its first edition."
    ) in _flat(table)
    # The third computation is the one of the tests of the question types.
    assert (
        "the tests solve its questions a third time from the printed text alone, with a separate "
        "program for each subject that shares no code with the question types, and they hold at "
        "least two worked examples of each type"
    ) in _flat(table)
    # The examples of the section, put to the checker.
    share = AnswerSpec(kind="number", reference="5/42")
    pair = AnswerSpec(kind="tuple", reference="(80, 20/7)", names=("m", "s"))
    for answer, spec, expected in (
        ("5/42", share, ("correct", "equal")),
        ("10/84", share, ("correct", "equal")),
        ("\\frac{5}{42}", share, ("correct", "equal")),
        ("0.119", share, ("invalid", "not_exact")),
        ("0.13", share, ("incorrect", "different")),
        ("0.05", AnswerSpec(kind="number", reference="1/20"), ("correct", "equal")),
        ("5%", AnswerSpec(kind="number", reference="1/20"), ("invalid", "unreadable")),
        ("(80, 20/7)", pair, ("correct", "equal")),
        ("s = 20/7, m = 80", pair, ("correct", "equal")),
        ("(20/7, 80)", pair, ("incorrect", "different")),
        ("(80, 2.86)", pair, ("invalid", "not_exact")),
    ):
        assert f"`{answer}`" in section, answer
        verdict = check_answer(f"ANSWER: {answer}", spec)
        assert (verdict.outcome.value, verdict.reason) == expected, answer


def test_the_documents_and_the_page_agree_on_the_counts(logs: Path, files: dict[str, Path]) -> None:
    [each] = {len(names) for names in STATISTICS_SUBJECT_TEMPLATES.values()}
    word, per_type = IN_WORDS[each], 15
    method = _flat(METHOD.read_text(encoding="utf-8"))
    assert len(LEVELS) == 3
    for words in (
        f"A fifth set has {word} question types in each of two subjects, {IN_STATISTICS} in all.",
        f"{word.capitalize()} question types of probability and {word} of statistics (section 2), "
        "each at three levels",
        f"**{word.capitalize()} question types per subject.**",
        f"{word} in the probability and statistics set.",
        f"| Generator of the probability and statistics set | {STATISTICS_GENERATOR_VERSION} |",
    ):
        assert words in method, words
    readme = _flat((ROOT / "README.md").read_text(encoding="utf-8"))
    assert (
        f"A fifth set asks questions of probability and statistics, with {word} question types in "
        "each subject."
    ) in readme
    assert f"--statistics --per-template {per_type} " in readme
    assert (
        f"With {per_type} questions of each type, a subject has {per_type * each} of them."
    ) in readme
    deploy = _flat((ROOT / "deploy" / "README.md").read_text(encoding="utf-8"))
    assert f"{per_type * IN_STATISTICS} more questions with {per_type} of each type" in deploy
    # The page of a site takes its counts from the report.
    site = render_site(_collect(logs, files, "statistics"), None, site=Site())
    assert f"with {each} questions per subject" in site["method/index.html"]
    assert (
        f"answered the {each} questions of this subject" in site["subjects/statistics/index.html"]
    )
    # The line of the file of models is one that the program knows, and it is off.
    models = (ROOT / "deploy" / "models.toml").read_text(encoding="utf-8")
    [line] = [line for line in models.splitlines() if "statistics_edition" in line]
    assert line.startswith("# ")
    assert parse_registry(models).statistics_edition is None
    assert parse_registry(line[2:]).statistics_edition is not None
