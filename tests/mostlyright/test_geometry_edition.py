"""The questions of geometry: a set of their own, asked after those of physics and chemistry."""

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
    load_units_edition,
    write_edition,
)
from mostlyright.page import event_words, render_feed, render_page
from mostlyright.questions import (
    GEOMETRY_GENERATOR_VERSION,
    GEOMETRY_TEMPLATES,
    HARDER_GENERATOR_VERSION,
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
    SUGGESTION_TEST,
    UNIT_QUESTIONS,
    Progress,
    run_once,
)
from mostlyright.simulate import PROFILES, planned_counts, responder
from mostlyright.tasks import form_hint

from .test_harder_table import apart_from

METHOD = Path(__file__).resolve().parents[2] / "docs" / "METHOD.md"
IN_DEMO, IN_HARDER = 120, 30
#: One question of each type: ten of physics and ten of chemistry, six of each geometry.
IN_UNITS, IN_GEOMETRY = 20, len(GEOMETRY_TEMPLATES)
SUBJECTS = ("plane_geometry", "solid_geometry")
NAMES = {"plane_geometry": "Plane geometry", "solid_geometry": "Solid geometry"}


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Small editions: geometry, physics and chemistry, a second edition, harder questions."""
    folder = tmp_path_factory.mktemp("editions")
    found = {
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
    """Two simulated models on the demo edition and on each of the four other editions."""
    folder = tmp_path_factory.mktemp("logs")
    for profile in ("steady", "weak-integrals"):
        for edition in ("demo", *(files[name] for name in ("geometry", "units", "second"))):
            _ask(profile, edition, folder)
        _ask(profile, files["harder"], folder)
    return folder


def _collect(logs: Path, files: dict[str, Path], *names: str) -> Report:
    digests = {name: load_edition(str(files[name])).sha256 for name in names}
    return collect(logs, edition="demo", **digests)


# The edition.


def test_the_set_has_six_types_of_question_in_each_subject() -> None:
    assert tuple(GEOMETRY_SUBJECT_TEMPLATES) == SUBJECTS
    assert all(len(found) == 6 for found in GEOMETRY_SUBJECT_TEMPLATES.values())
    listed = [(key, name) for key, found in GEOMETRY_SUBJECT_TEMPLATES.items() for name in found]
    assert sorted(listed) == sorted(GEOMETRY_TEMPLATES) and len(set(listed)) == IN_GEOMETRY == 12
    # No subject of the set is a subject of the guide or of physics and chemistry.
    assert not set(SUBJECTS) & {*SUBJECT_TEMPLATES, *UNIT_SUBJECT_TEMPLATES}


def test_only_an_edition_of_geometry_is_taken_for_the_set(files: dict[str, Path]) -> None:
    edition = load_geometry_edition(str(files["geometry"]))
    assert (edition.name, edition.generator_version) == (
        "geometry-small",
        GEOMETRY_GENERATOR_VERSION,
    )
    assert Counter(question.subject for question in edition.questions) == dict.fromkeys(SUBJECTS, 6)
    for other in ("demo", str(files["harder"]), str(files["second"]), str(files["units"])):
        with pytest.raises(ValueError, match="holds no questions of the geometry set"):
            load_geometry_edition(other)
    for load in (load_harder_edition, load_units_edition):
        with pytest.raises(ValueError, match="geometry-small"):
            load(str(files["geometry"]))
    with pytest.raises(ValueError, match="geometry-small"):
        load_second_edition(str(files["geometry"]), load_edition("demo"))


# The settings and the sessions.


def test_the_settings_name_the_geometry_questions() -> None:
    assert parse_registry('edition = "demo"').geometry_edition is None
    found = parse_registry('edition = "demo"\ngeometry_edition = "geometry-2027"')
    assert (found.edition, found.geometry_edition) == ("demo", "geometry-2027")
    for bad in ("true", "7", '""'):
        with pytest.raises(RegistryError, match="geometry_edition"):
            parse_registry(f"geometry_edition = {bad}")
    for others in (
        'edition = "demo"',
        'edition = "pilot"\nharder_edition = "demo"',
        'edition = "pilot"\nunits_edition = "demo"',
        'edition = "pilot"\nsecond_edition = "demo"',
    ):
        with pytest.raises(RegistryError, match="geometry_edition must name another edition"):
            parse_registry(f'{others}\ngeometry_edition = "demo"')


SETTINGS = """
edition = "demo"
harder_edition = "{harder}"
units_edition = "{units}"
geometry_edition = "{geometry}"
second_edition = "{second}"
suggestion_test = true

[[model]]
id = "mockllm/open"
name = "Open"
cost = "free"
connections = 4
"""


def test_a_session_asks_geometry_after_physics_and_before_the_second_edition(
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
        SECOND_EDITION,
    ]
    assert list(planned.tests) == order and GEOMETRY_QUESTIONS == "geometry"
    assert planned.tests[GEOMETRY_QUESTIONS] == Progress(NOT_STARTED, 0, IN_GEOMETRY, 0)
    sessions = [run_once(registry, logs, state)[0] for _ in range(6)]
    asked = [[name for name, test in status.tests.items() if test.asked] for status in sessions]
    assert asked == [[], *([name] for name in order)]
    finished = Progress(FINISHED, IN_GEOMETRY, IN_GEOMETRY, IN_GEOMETRY)
    assert sessions[4].tests[GEOMETRY_QUESTIONS] == finished
    assert sessions[4].tests[SECOND_EDITION] == Progress(NOT_STARTED, 0, IN_DEMO, 0)
    planned = run_once(registry, logs, state, dry_run=True)[0]
    assert (planned.note, planned.asked) == ("", 0)
    names = Counter(part.condition.edition for part in read_parts(logs)[0])
    assert names == dict.fromkeys(
        ["demo", "harder-small", "units-small", "geometry-small", "demo-second"], 1
    )
    # Without the setting, the set is not asked and not planned.
    without = parse_registry(text.replace(f'geometry_edition = "{files["geometry"]}"\n', ""))
    status = run_once(without, logs, state, dry_run=True)[0]
    assert list(status.tests) == [name for name in order if name != GEOMETRY_QUESTIONS]
    # An edition of another kind is refused before anything is asked.
    wrong = replace(registry, geometry_edition="demo")
    with pytest.raises(ValueError, match="holds no questions of the geometry set"):
        run_once(wrong, tmp_path / "l", tmp_path / "s", dry_run=True)


# The report.


def test_the_sets_are_never_added_up(logs: Path, files: dict[str, Path]) -> None:
    alone = _collect(logs, files)
    both = _collect(logs, files, "geometry")
    every = _collect(logs, files, "harder", "units", "geometry", "second")
    assert alone.geometry is None
    # Every other table is the same with and without this set.
    assert replace(apart_from(both, "geometry"), skipped=[]) == replace(alone, skipped=[])
    without = _collect(logs, files, "harder", "units", "second")
    assert replace(apart_from(every, "geometry"), skipped=[]) == replace(without, skipped=[])
    names = ["harder", "units", "geometry", "second"]
    assert [name for name, _ in editions(every)] == names
    geometry = every.geometry
    assert geometry is not None and geometry == both.geometry
    stored = load_edition(str(files["geometry"]))
    assert geometry.condition.edition_sha256 == stored.sha256
    assert [subject["key"] for subject in geometry.subjects] == list(SUBJECTS)
    assert [subject["questions"] for subject in geometry.subjects] == [6, 6]
    for profile in ("steady", "weak-integrals"):
        planned = planned_counts(PROFILES[profile], stored)
        [model] = [found for found in geometry.models if found.model == PROFILES[profile].model]
        counted = {key: found.incorrect.count for key, found in model.subjects.items()}
        assert counted == {key: row["incorrect"] for key, row in planned.items()}
        assert model.overall.scored == IN_GEOMETRY and model.overall.complete
    assert (geometry.warnings, geometry.tested_pairs, geometry.rules) == ([], 0, every.rules)
    # Without its name, a log of the set is one that was not used.
    theirs = {
        part.log_file for part in read_parts(logs)[0] if part.condition.edition == stored.name
    }
    assert len(theirs) == 2 and theirs <= {item["log"] for item in alone.skipped}
    assert not theirs & {item["log"] for item in both.skipped}


def test_the_json_and_the_text_hold_the_table_of_geometry(
    logs: Path, files: dict[str, Path]
) -> None:
    alone, both = _collect(logs, files), _collect(logs, files, "geometry")
    assert "geometry" not in json.loads(to_json(alone))
    assert "eometry" not in to_markdown(alone)
    data = json.loads(to_json(both))["geometry"]
    assert data["condition"]["edition"] == "geometry-small"
    assert data["condition"]["generator_version"] == GEOMETRY_GENERATOR_VERSION
    assert not {*EDITIONS, "suggestion", "pictures"} & data.keys()
    text = to_markdown(both)
    assert text.index("## Geometry") > text.index("### Sequences and series")
    assert (
        f"{IN_GEOMETRY} questions of plane and solid geometry. The answer to each is one exact "
        "number, and it is checked in the same way as the answers above."
    ) in text
    every = to_markdown(_collect(logs, files, "harder", "units", "geometry", "second"))
    heads = ["Harder questions", "Physics and chemistry", "Geometry", "Second edition"]
    places = [every.index(f"## {head}") for head in heads]
    assert places == sorted(places)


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
    """Return the section of geometry, up to the next section."""
    return page.split('<section class="geometry" id="geometry"', 1)[1].split("</section>", 1)[0]


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()


def _shown(page: str) -> str:
    """Return a page without its styles and scripts: what a reader sees, with its tags."""
    return re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.DOTALL)


def test_the_page_has_a_table_of_geometry(logs: Path, files: dict[str, Path]) -> None:
    page = render_page(_collect(logs, files, "geometry"))
    section = _section(page)
    assert (
        f"{IN_GEOMETRY} other questions, of plane and solid geometry, where the figure is given "
        "in words and an answer is one exact number."
    ) in section
    assert "in the same subjects" not in section
    assert "never added to those of another table." in section and "within 1%" not in section
    assert f"All {2 * IN_GEOMETRY} answers of 2 models are in." in section
    assert "With only 6 questions in a subject, the table gives counts" in section
    heads = [_text(cell) for cell in re.findall(r'<th scope="col"[^>]*>(.*?)</th>', section)]
    assert heads[1:3] == list(NAMES.values())
    assert ('There is also a <a href="#geometry">table of geometry questions</a>.') in page
    assert '<a href="#geometry"><span class="more-name">Geometry</span>' in page
    assert "<h2>Geometry by subject</h2>" in page
    assert "<p>Runs of the geometry questions:</p>" in page
    assert "Number of replies to the geometry questions by outcome" in page
    assert (
        f"{IN_GEOMETRY} questions of plane and solid geometry have a table of their own."
    ) in page
    assert f"and {2 * IN_GEOMETRY} answers to geometry questions." in _text(page)
    body = _shown(page)
    assert "arder questions" not in body and "econd edition" not in body and "hysics" not in body
    # The method says how the set is made and checked, and what it does not test.
    method = page.split("<li>The geometry questions are a set of their own", 1)[1]
    method = _text(method.split("</li>", 1)[0])
    assert method.startswith(", with 6 questions per subject. Each describes a figure")
    for words in (
        "without a picture, and asks for one exact number.",
        "every reference answer is computed in two ways",
        "no decision on fewer than 100 questions in a subject",
        "Their results are never added to those of the other questions.",
    ):
        assert words in method, words
    assert (
        "<li>The geometry questions are exercises with one exact answer. They do not test "
        "proofs, constructions or reading a drawing.</li>"
    ) in page


def test_the_subjects_of_geometry_have_tiles_after_all_others(
    logs: Path, files: dict[str, Path]
) -> None:
    report = _collect(logs, files, "units", "geometry")
    page = render_page(report)
    tiles = page.split('id="subjects"', 1)[1].split("</ul>", 1)[0]
    links = re.findall(r'<li><a href="([^"]+)">', tiles)
    assert links[-4:] == ["#units-physics", "#units-chemistry"] + [
        f"#geometry-{key}" for key in SUBJECTS
    ]
    assert len(links) == len(report.subjects) + 4
    names = [_text(name) for name in re.findall(r'<span class="pick-name">(.*?)</span>', tiles)]
    assert names[-2:] == list(NAMES.values())
    plane = tiles.split('<a href="#geometry-plane_geometry">', 1)[1].split("</li>", 1)[0]
    assert "Circles with their chords and tangents, figures in coordinates" in plane
    assert "All 2 models finished" in plane
    ids = _Page(page).ids
    assert {f"geometry-{key}" for key in SUBJECTS} <= set(ids)
    assert [name for name, count in Counter(ids).items() if count > 1] == []
    # Every link inside the page has its place.
    assert all(link[1:] in ids for link in _Page(page).links if link.startswith("#") and link[1:])
    plain = render_page(replace(_collect(logs, files), skipped=[]))
    assert "eometry" not in _shown(plain) and 'id="geometry' not in plain


def test_the_page_names_every_table_beside_the_first(logs: Path, files: dict[str, Path]) -> None:
    page = render_page(_collect(logs, files, "harder", "units", "geometry", "second"))
    assert (
        ' There are also tables of <a href="#harder">harder questions</a>, of '
        '<a href="#units">physics and chemistry questions</a>, of '
        '<a href="#geometry">geometry questions</a> and of '
        '<a href="#second">the second edition</a>.'
    ) in page
    tiles = page.split('<ul class="more-list">', 1)[1].split("</ul>", 1)[0]
    names = ("harder", "units", "geometry", "second")
    parts = [f"#{name}" for name in names]
    assert re.findall(r'href="(#\w+)"', tiles) == parts
    assert '<h2 id="more-title">Four more tests</h2>' in page
    places = [page.index(f'id="{name}"') for name in names]
    assert places == sorted(places)
    runs = [
        page.index(f"Runs of {name}:")
        for name in (
            "the harder questions",
            "the physics and chemistry questions",
            "the geometry questions",
            "the second edition",
        )
    ]
    assert runs == sorted(runs)
    assert (
        f"{2 * IN_HARDER} answers to harder questions, {2 * IN_UNITS} answers to physics and "
        f"chemistry questions, {2 * IN_GEOMETRY} answers to geometry questions and "
        f"{2 * IN_DEMO} answers to questions of the second edition."
    ) in _text(page)


def test_an_edition_of_geometry_alone_is_not_called_university_mathematics(
    logs: Path, files: dict[str, Path]
) -> None:
    stored = load_edition(str(files["geometry"]))
    body = _text(_shown(render_page(collect(logs, edition=stored.name))))
    assert "university mathematics" not in body and "course question" in body
    assert all(name in body for name in NAMES.values())


def test_every_page_of_the_site_leads_to_geometry(
    logs: Path, files: dict[str, Path], tmp_path: Path
) -> None:
    out = tmp_path / "site"
    first = utc_day(read_parts(logs)[0][0].created)
    day = (date.fromisoformat(first) + timedelta(days=1)).isoformat()
    stored = load_edition(str(files["geometry"]))
    arguments = ["report", str(logs), "--edition", "demo"]
    for name in ("geometry", "units", "harder", "second"):
        arguments += [f"--{name}", str(files[name])]
    arguments += ["--publish-logs"]
    address = "https://example.org/guide/"
    assert main([*arguments, "--out", str(out), "--today", day, "--address", address]) == 0
    pages = {path: _Page(path.read_text(encoding="utf-8")) for path in out.rglob("*.html")}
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

    def others(folder: str) -> list[str]:
        """Return the subjects that a page lists as the other ones, in its order."""
        listed = text(folder).split("<h2>Other subjects</h2>", 1)[1]
        return re.findall(r'href="../../subjects/(\w+)/"', listed.split("<footer", 1)[0])

    guide = list(SUBJECT_TEMPLATES)
    tiles = text("").split('id="subjects"', 1)[1].split("</ul>", 1)[0]
    for subject, name in NAMES.items():
        assert f'<a href="subjects/{subject}/">' in _section(text(""))
        assert f'<li><a href="subjects/{subject}/">' in tiles
        page = text(f"subjects/{subject}")
        assert f"<h1>{name}</h1>" in page
        assert "answered the 6 questions of this subject right, wrong or not at all" in page
        assert "asks for one exact number" in page and "within 1%" not in page
        assert "Edition geometry-small." in page and "All 12 answers are in." in page
        assert "In the US these topics usually belong to high-school Geometry" in page
        # It lists the subjects of the guide, of physics and chemistry, and the other of its own.
        other = [key for key in SUBJECTS if key != subject]
        assert sorted(others(f"subjects/{subject}")) == sorted([
            *guide,
            "physics",
            "chemistry",
            *other,
        ])
        practice = text(f"subjects/{subject}/practice")
        assert f"<h1>Practice questions in {name}</h1>" in practice
        assert practice.count('<article class="practice-item"') == 6
        assert "Give one exact number" in practice
    assert set(others("subjects/algebra")) == {*guide, "physics", "chemistry", *SUBJECTS} - {
        "algebra"
    }
    assert set(others("subjects/physics")) == {*guide, "chemistry", *SUBJECTS}
    # The words on an answer with a unit stay on the pages of physics and chemistry.
    assert "a number with its unit" in text("subjects/physics")
    assert "The questions of this subject cover circles with their chords and tangents" in text(
        "subjects/plane_geometry"
    )
    for subject, name in NAMES.items():
        assert f'<a href="../subjects/{subject}/practice/">{name}</a>' in text("use")
    for folder in ("data", "cite", "method"):
        assert stored.sha256 in text(folder), folder
    assert (
        "<p>The geometry questions are edition geometry-small: 12 questions in 2 subjects, with "
        "the SHA-256 digest"
    ) in text("data")
    assert '<th scope="row">Geometry</th>' in text("method")
    assert f"generator {GEOMETRY_GENERATOR_VERSION}" in text("method")
    assert "<li>The geometry questions are a set of their own" in text("method")
    assert '<p class="runs-name">Runs of the geometry questions:</p>' in text("data")
    record = text("data").split('<script type="application/ld+json">', 1)[1].split("</script>")[0]
    assert json.loads(record)["keywords"][-3:] == [
        "plane geometry",
        "solid geometry",
        "wrong answers",
    ]
    # Without the set, no page of the site but Method and About names it.
    plain = tmp_path / "plain"
    assert main([*arguments[:4], "--out", str(plain), "--today", day, "--address", address]) == 0
    assert not (plain / "subjects" / "plane_geometry").exists()
    for path in plain.rglob("*.html"):
        if path.parent.name not in ("method", "about"):
            assert "eometry" not in _shown(path.read_text(encoding="utf-8")), path


# The news.


def test_the_news_and_the_feed_name_geometry(logs: Path, files: dict[str, Path]) -> None:
    report = _collect(logs, files, "harder", "units", "geometry", "second")
    parts = read_parts(logs)[0]
    today = (date.fromisoformat(utc_day(parts[0].created)) + timedelta(days=1)).isoformat()
    units, geometry = (load_edition(str(files[name])) for name in ("units", "geometry"))
    guide = load_edition("demo")
    daily = build_daily(parts, report, today=today, edition=guide)
    # Without the edition of the set, only the questions of the guide can be practised.
    assert all(found.id.startswith("demo/") for found in daily.practice)
    daily = build_daily(
        parts, report, today=today, edition=guide, units_edition=units, geometry_edition=geometry
    )
    theirs = [found for found in daily.practice if found.id.startswith("geometry-small/")]
    assert [found.id for found in theirs] == [question.id for question in geometry.questions]
    assert all(len(found.replies) == 2 and found.check for found in theirs)
    assert sum(found.id.startswith("units-small/") for found in daily.practice) == IN_UNITS
    # The questions of the day are those of the guide.
    assert all(key.startswith("demo/") for key in daily.questions)
    kinds = Counter((event.kind, event.part) for event in daily.events)
    assert kinds["answers", ""] == kinds["answers", "geometry"] == 1
    feed = render_feed(report, daily)
    keys = [event.key for event in daily.events]
    assert len(keys) == len(set(keys)) and any(key.startswith("geometry/") for key in keys)
    assert f"The first answers to geometry questions: {2 * IN_GEOMETRY} from 2 models" in feed
    assert "finished Plane geometry and Solid geometry</title>" in feed


CONDITION = Condition("geometry-2027", "3" * 64, GEOMETRY_GENERATOR_VERSION, "1", "0.2", True)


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
        f"geometry-2027/{subject}/template/{number:03d}": Answer(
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
        geometry=SimpleNamespace(subjects=subjects),
        statistics=None,
        second=None,
        rules={"minimum_questions": 100},
    )
    many = [
        _part("google/a", ["correct"] * 60 + ["incorrect"] * 60, "plane_geometry", 120),
        _part("google/a", ["correct"] * 120, "solid_geometry", 120),
    ]
    words = {
        event.kind: event_words(event, names)
        for event in events(history(many, CONDITION), list(SUBJECTS), part="geometry")
    }
    assert words["finished"] == (
        "Model A finished Plane geometry and Solid geometry",
        "Model A has answered all 240 questions of Plane geometry and Solid geometry. "
        "Right: 50.0% in Plane geometry and 100% in Solid geometry.",
    )
    assert words["answers"][0] == (
        "10 January 2027: 240 new answers to geometry questions, 60 wrong"
    )
    assert words["warning"][0] == "Warning: Model A in Plane geometry"


# The commands.


def test_the_commands_take_the_geometry_questions(
    files: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out, geometry = tmp_path / "simulated", str(files["geometry"])
    arguments = ["simulate", "--out", str(out), "--edition", "demo", "--profiles", "steady"]
    assert main([*arguments, "--geometry", geometry]) == 0
    said = capsys.readouterr().out
    assert "geometry success, planned wrong answers" in said
    assert ", 0 warnings of the geometry questions" in said
    page = (out / "report" / "index.html").read_text(encoding="utf-8")
    assert '<h2 class="card-head" id="geometry-title">Geometry</h2>' in page

    report = ["report", str(out / "logs"), "--out", str(tmp_path / "report"), "--edition", "demo"]
    assert main([*report, "--geometry", str(tmp_path / "missing.jsonl")]) == 2
    assert "The geometry questions cannot be read" in capsys.readouterr().err
    assert main([*report, "--geometry", "demo"]) == 2
    assert "holds no questions of the geometry set" in capsys.readouterr().err
    assert main([*report, "--geometry", geometry]) == 0
    assert ", 0 warnings of the geometry questions" in capsys.readouterr().out
    assert main(report) == 0
    assert "geometry" not in capsys.readouterr().out


def test_an_edition_of_the_set_is_built_by_a_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "geometry-x.jsonl"
    build = ["build-edition", "geometry-x", "--per-template", "1", "--out", str(target)]
    for others in (["--units"], ["--harder"], ["--units", "--harder"]):
        assert main([*build, "--geometry", *others]) == 2
        said = capsys.readouterr().err
        assert (
            "An edition is drawn from one set: --harder, --units, --geometry or --statistics."
            in said
        )
    assert not target.exists()
    assert main([*build, "--geometry", "--salt", "a public value"]) == 0
    capsys.readouterr()
    built = load_geometry_edition(str(target))
    assert (built.name, len(built.questions)) == ("geometry-x", IN_GEOMETRY)
    assert built == build_edition(
        "geometry-x", per_template=1, salt="a public value", generator=GEOMETRY_GENERATOR_VERSION
    )
    assert main(["verify-edition", str(target)]) == 0


def test_a_session_writes_the_page_with_the_table_of_geometry(
    files: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = tmp_path / "models.toml"
    text = SETTINGS.format(**{name: str(path) for name, path in files.items()})
    for line in ("harder_edition", "units_edition", "second_edition", "suggestion_test"):
        text = re.sub(rf"(?m)^{line} = .*\n", "", text)
    settings.write_text(text, encoding="utf-8")
    site = tmp_path / "site"
    arguments = ["run", "--models", str(settings), "--logs", str(tmp_path / "logs")]
    arguments += ["--state", str(tmp_path / "state"), "--site", str(site), "--publish-logs"]
    arguments += ["--address", "https://example.org/guide/"]
    assert main(arguments) == 0
    assert "eometry" not in _shown((site / "index.html").read_text(encoding="utf-8"))
    assert main(arguments) == 0
    assert f"geometry finished, {IN_GEOMETRY} of {IN_GEOMETRY}" in capsys.readouterr().out
    assert "Geometry</h2>" in (site / "index.html").read_text(encoding="utf-8")
    for subject in SUBJECTS:
        assert (site / "subjects" / subject / "practice" / "index.html").is_file()


# The method document.


def test_the_method_describes_the_geometry_questions() -> None:
    """The names, the numbers and the examples of section 15 of the method, from the program."""
    whole = METHOD.read_text(encoding="utf-8")
    section = " ".join(whole[whole.index("## 15. The geometry questions") :].split())
    assert section.startswith(
        f"## 15. The geometry questions Generator version {GEOMETRY_GENERATOR_VERSION}."
    )
    # The sentence of the prompt is quoted as it is asked.
    assert form_hint("number") in section.replace("> ", "")
    assert "Six question types of plane geometry and six of solid geometry" in section
    assert [len(names) for names in GEOMETRY_SUBJECT_TEMPLATES.values()] == [6, 6]
    # The table of section 2 names the types in the words of the pages.
    table = whole.split("### The geometry set", 1)[1].split("###", 1)[0]
    for key, names in GEOMETRY_SUBJECT_TEMPLATES.items():
        [row] = [line for line in table.splitlines() if line.startswith(f"| {NAMES[key]} |")]
        assert all(TOPICS[name] in row for name in names), key
    chosen = (
        "The types were chosen from the topics of geometry courses and from kinds of exercise "
        "that are known to be hard, not from mistakes of models; no model was asked a question "
        "of the set through the guide before its first edition."
    )
    assert chosen in " ".join(table.split())
    # The examples of the section, put to the checker.
    spec = AnswerSpec(kind="number", reference="6*sqrt(2)")
    for answer, expected in (
        ("6*sqrt(2)", ("correct", "equal")),
        ("sqrt(72)", ("correct", "equal")),
        ("12/sqrt(2)", ("correct", "equal")),
        ("6\\sqrt{2}", ("correct", "equal")),
        ("8.49", ("invalid", "not_exact")),
        ("8.6", ("incorrect", "different")),
        ("6*sqrt(2) cm", ("invalid", "unreadable")),
    ):
        assert f"`{answer}`" in section, answer
        verdict = check_answer(f"ANSWER: {answer}", spec)
        assert (verdict.outcome.value, verdict.reason) == expected, answer
    for word in ("units", "square units"):
        assert f"`{word}`" in section
        assert check_answer(f"ANSWER: 6*sqrt(2) {word}", spec).reason == "equal"
    # The sine and the cosine of an angle are asked for, and no angle.
    generated = build_edition("geometry-words", per_template=9, generator="geometry-0.1")
    for question in generated.questions:
        asked = question.prompt.rsplit(". ", 1)[-1]
        assert not re.search(r"\bangle ", asked) or "sine of the" in asked, question.id
