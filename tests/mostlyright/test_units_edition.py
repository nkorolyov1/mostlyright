"""The questions of physics and chemistry: a set of their own, asked before a second edition."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import get_model

from mostlyright import mostlyright
from mostlyright.answers.check import AnswerSpec, check_answer
from mostlyright.answers.quantity import (
    CELSIUS_OFFSET,
    QUANTITY_FIGURES,
    QUANTITY_TOLERANCE,
    REFERENCE_DIGITS,
    units_table,
)
from mostlyright.cli import main
from mostlyright.daily import (
    SUBJECT_TEMPLATES,
    UNIT_SUBJECT_TEMPLATES,
    build_daily,
    events,
    shown_answer,
)
from mostlyright.edition import (
    build_edition,
    load_edition,
    load_harder_edition,
    load_second_edition,
    load_units_edition,
    write_edition,
)
from mostlyright.page import event_words, render_feed, render_page
from mostlyright.questions import (
    HARDER_GENERATOR_VERSION,
    UNIT_TEMPLATES,
    UNITS_GENERATOR_VERSION,
)
from mostlyright.questions.units import chemistry
from mostlyright.registry import RegistryError, parse_registry
from mostlyright.report import (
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
#: One question of each type: ten of physics and ten of chemistry.
IN_UNITS = len(UNIT_TEMPLATES)
SUBJECTS = ("physics", "chemistry")


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Small editions: physics and chemistry, a second edition, and harder questions."""
    folder = tmp_path_factory.mktemp("editions")
    found = {
        "units": build_edition("units-small", per_template=1, generator=UNITS_GENERATOR_VERSION),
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
    """Two simulated models on the demo edition and on each of the three other editions."""
    folder = tmp_path_factory.mktemp("logs")
    for profile in ("steady", "weak-integrals"):
        for edition in ("demo", files["units"], files["second"], files["harder"]):
            _ask(profile, edition, folder)
    return folder


def _collect(logs: Path, files: dict[str, Path], *names: str) -> Report:
    digests = {name: load_edition(str(files[name])).sha256 for name in names}
    return collect(logs, edition="demo", **digests)


# The edition.


def test_the_set_has_ten_types_of_question_in_each_subject() -> None:
    assert set(UNIT_SUBJECT_TEMPLATES) == set(SUBJECTS)
    assert all(len(found) == 10 for found in UNIT_SUBJECT_TEMPLATES.values())
    listed = [(key, name) for key, found in UNIT_SUBJECT_TEMPLATES.items() for name in found]
    assert sorted(listed) == sorted(UNIT_TEMPLATES) and len(set(listed)) == IN_UNITS == 20
    # No subject of the set is a subject of the guide, so their pages never mix.
    assert not set(SUBJECTS) & set(SUBJECT_TEMPLATES)


def test_every_answer_of_the_set_is_a_number_with_its_unit(files: dict[str, Path]) -> None:
    edition = load_edition(str(files["units"]))
    assert edition.generator_version == UNITS_GENERATOR_VERSION
    assert Counter(question.subject for question in edition.questions) == {
        "physics": IN_UNITS // 2,
        "chemistry": IN_UNITS // 2,
    }
    for question in edition.questions:
        assert question.kind == "quantity" and not question.answer_latex, question.id
        number, _, unit = question.answer.partition(" ")
        assert float(number) and unit and " " not in unit, question.id
        # A page shows it as the question asks for it: three significant figures.
        shown = shown_answer(question.kind, question.answer)
        assert re.fullmatch(r"-?[0-9.]+(?: × 10[⁻⁰-⁹¹²³]+)? \S+", shown), (question.id, shown)
        digits = Decimal(shown.split(" ")[0]).normalize().as_tuple().digits
        assert len(digits) <= 3, (question.id, shown)
    assert shown_answer("number", "1/3") == "1/3"


def test_only_an_edition_with_units_is_taken_for_the_set(files: dict[str, Path]) -> None:
    assert load_units_edition(str(files["units"])).name == "units-small"
    for other in ("demo", str(files["harder"]), str(files["second"])):
        with pytest.raises(ValueError, match="holds no questions whose answer has a unit"):
            load_units_edition(other)
    with pytest.raises(ValueError, match="units-small"):
        load_harder_edition(str(files["units"]))
    with pytest.raises(ValueError, match="units-small"):
        load_second_edition(str(files["units"]), load_edition("demo"))


# The settings and the sessions.


def test_the_settings_name_the_physics_and_chemistry_questions() -> None:
    assert parse_registry('edition = "demo"').units_edition is None
    found = parse_registry('edition = "demo"\nunits_edition = "units-2027"')
    assert (found.edition, found.units_edition) == ("demo", "units-2027")
    for bad in ("true", "7", '""'):
        with pytest.raises(RegistryError, match="units_edition"):
            parse_registry(f"units_edition = {bad}")
    for others in (
        'edition = "demo"',
        'edition = "pilot"\nharder_edition = "demo"',
        'edition = "pilot"\nsecond_edition = "demo"',
    ):
        with pytest.raises(RegistryError, match="units_edition must name another edition"):
            parse_registry(f'{others}\nunits_edition = "demo"')


SETTINGS = """
edition = "demo"
harder_edition = "{harder}"
units_edition = "{units}"
second_edition = "{second}"
suggestion_test = true

[[model]]
id = "mockllm/open"
name = "Open"
cost = "free"
connections = 4
"""


def test_a_session_asks_physics_and_chemistry_before_the_second_edition(
    files: dict[str, Path], tmp_path: Path
) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    text = SETTINGS.format(**{name: str(path) for name, path in files.items()})
    registry = parse_registry(text)
    planned = run_once(registry, logs, state, dry_run=True)[0]
    assert list(planned.tests) == [
        HARDER_QUESTIONS,
        SUGGESTION_TEST,
        UNIT_QUESTIONS,
        SECOND_EDITION,
    ]
    assert planned.tests[UNIT_QUESTIONS] == Progress(NOT_STARTED, 0, IN_UNITS, 0)
    sessions = [run_once(registry, logs, state)[0] for _ in range(5)]
    asked = [[name for name, test in status.tests.items() if test.asked] for status in sessions]
    # The questions of the guide, the harder ones, the wrong-suggestion test, these, and
    # only then a second edition.
    assert asked == [[], [HARDER_QUESTIONS], [SUGGESTION_TEST], [UNIT_QUESTIONS], [SECOND_EDITION]]
    assert sessions[3].tests[UNIT_QUESTIONS] == Progress(FINISHED, IN_UNITS, IN_UNITS, IN_UNITS)
    assert sessions[3].tests[SECOND_EDITION] == Progress(NOT_STARTED, 0, IN_DEMO, 0)
    assert sessions[4].tests[UNIT_QUESTIONS] == Progress(FINISHED, IN_UNITS, IN_UNITS, 0)
    planned = run_once(registry, logs, state, dry_run=True)[0]
    assert (planned.note, planned.asked) == ("", 0)
    names = Counter(part.condition.edition for part in read_parts(logs)[0])
    assert names == {"demo": 1, "harder-small": 1, "units-small": 1, "demo-second": 1}
    # Without the setting, the set is not asked and not planned.
    without = parse_registry(text.replace(f'units_edition = "{files["units"]}"\n', ""))
    status = run_once(without, logs, state, dry_run=True)[0]
    assert list(status.tests) == [HARDER_QUESTIONS, SUGGESTION_TEST, SECOND_EDITION]
    # An edition of another kind is refused before anything is asked.
    wrong = replace(registry, units_edition="demo")
    with pytest.raises(ValueError, match="holds no questions whose answer has a unit"):
        run_once(wrong, tmp_path / "l", tmp_path / "s", dry_run=True)


# The report.


def test_the_sets_are_never_added_up(logs: Path, files: dict[str, Path]) -> None:
    alone = _collect(logs, files)
    both = _collect(logs, files, "units")
    every = _collect(logs, files, "harder", "units", "second")
    assert (alone.units, alone.second, alone.harder) == (None, None, None)
    # The first table is the same with and without the other sets.
    assert replace(apart_from(both, "units"), skipped=[]) == replace(alone, skipped=[])
    others = ("units", "second", "harder")
    assert replace(apart_from(every, *others), skipped=[]) == replace(alone, skipped=[])
    assert [name for name, _ in editions(every)] == ["harder", "units", "second"]
    units = every.units
    assert units is not None and units == both.units
    stored = load_edition(str(files["units"]))
    assert (units.condition.edition, units.condition.edition_sha256) == (stored.name, stored.sha256)
    assert units.condition.generator_version == UNITS_GENERATOR_VERSION
    assert [subject["key"] for subject in units.subjects] == list(SUBJECTS)
    assert [subject["questions"] for subject in units.subjects] == [IN_UNITS // 2] * 2
    for profile in ("steady", "weak-integrals"):
        planned = planned_counts(PROFILES[profile], stored)
        [model] = [found for found in units.models if found.model == PROFILES[profile].model]
        counted = {key: found.incorrect.count for key, found in model.subjects.items()}
        assert counted == {key: row["incorrect"] for key, row in planned.items()}
        assert model.overall.scored == IN_UNITS and model.overall.complete
    assert (units.warnings, units.tested_pairs, units.rules) == ([], 0, every.rules)
    # Without its name, a log of the set is one that was not used.
    theirs = {
        part.log_file for part in read_parts(logs)[0] if part.condition.edition == stored.name
    }
    assert len(theirs) == 2 and theirs <= {item["log"] for item in alone.skipped}
    assert not theirs & {item["log"] for item in both.skipped}


def test_the_json_and_the_text_hold_the_table_of_physics_and_chemistry(
    logs: Path, files: dict[str, Path]
) -> None:
    alone, both = _collect(logs, files), _collect(logs, files, "units")
    assert "units" not in json.loads(to_json(alone))
    assert "hysics" not in to_markdown(alone)
    data = json.loads(to_json(both))
    assert data["units"]["condition"]["edition"] == "units-small"
    assert data["units"]["condition"]["generator_version"] == UNITS_GENERATOR_VERSION
    assert not {"harder", "units", "second", "suggestion", "pictures"} & data["units"].keys()
    text = to_markdown(both)
    assert text.index("## Physics and chemistry") > text.index("### Sequences and series")
    assert (
        f"{IN_UNITS} questions of first-year physics and chemistry. The answer to each is a "
        "number with its unit: it is right when the unit is of the right kind and the value is "
        "within 1% of the reference."
    ) in text
    every = to_markdown(_collect(logs, files, "harder", "units", "second"))
    assert (
        every.index("## Harder questions")
        < every.index("## Physics and chemistry")
        < every.index("## Second edition")
    )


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
    """Return the section of physics and chemistry, up to the next section."""
    return page.split('<section class="units" id="units"', 1)[1].split("</section>", 1)[0]


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()


def _shown(page: str) -> str:
    """Return a page without its styles and scripts: what a reader sees, with its tags."""
    return re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.DOTALL)


CHECKED = (
    "An answer is right when its unit is of the right kind and its value is within 1% of the "
    "computed one. A unit of another kind of quantity makes it wrong. A number without its unit "
    "is counted as unreadable, not as wrong."
)


def test_the_page_has_a_table_of_physics_and_chemistry(logs: Path, files: dict[str, Path]) -> None:
    report = _collect(logs, files, "units")
    assert report.units is not None
    page = render_page(report)
    section = _section(page)
    assert (
        f"{IN_UNITS} other questions, of first-year physics and chemistry, where an answer is a "
        f"number with its unit. {CHECKED} Their results are never added to those of another "
        "table."
    ) in section
    assert "in the same subjects" not in section and "checked in the same way" not in section
    assert f"All {2 * IN_UNITS} answers of 2 models are in." in section
    # A subject has too few questions for a share, and so have all of them together.
    assert section.count('<td class="counted') == 2 * (len(SUBJECTS) + 1)
    assert "With only 10 questions in a subject, the table gives counts" in section
    assert [_text(cell) for cell in re.findall(r'<th scope="col"[^>]*>(.*?)</th>', section)][
        1:3
    ] == ["Physics", "Chemistry"]
    # The tile, the line under the headline and the details lead to it or name it.
    assert (
        'There is also a <a href="#units">table of physics and chemistry questions</a>.'
    ) in page
    assert '<a href="#units"><span class="more-name">Physics and chemistry</span>' in page
    assert "<h2>Physics and chemistry by subject</h2>" in page
    assert "<p>Runs of the physics and chemistry questions:</p>" in page
    assert "Number of replies to the physics and chemistry questions by outcome" in page
    assert (
        f"{IN_UNITS} questions of physics and chemistry, where an answer has a unit, have a "
        "table of their own."
    ) in page
    assert f"and {2 * IN_UNITS} answers to physics and chemistry questions." in _text(page)
    body = _shown(page)
    assert "arder" not in body and "econd edition" not in body
    # The method says how such an answer is checked, and what the set does not test.
    method = page.split("<li>The physics and chemistry questions are a set of their own", 1)[1]
    method = _text(method.split("</li>", 1)[0])
    assert method.startswith(", with 10 questions per subject. The answer to each is a number")
    for words in (
        "its value, converted, is within 1% of the reference.",
        "A unit of another kind of quantity makes it wrong.",
        "A number without its unit is unreadable, and so is a number with fewer than three",
        "each states every constant that its answer needs.",
        "no decision on fewer than 100 questions in a subject",
        "Their results are never added to those of the other questions.",
    ):
        assert words in method, words
    assert (
        "<li>The physics and chemistry questions are exercises with given numbers and one "
        "numerical answer. They do not test derivations, explanations, estimates, laboratory "
        "work or reading a diagram. The limit of 1% is wider than rounding to three figures "
        "needs, so an answer with a small slip in a step can still count as right.</li>"
    ) in page


def test_the_subjects_of_the_set_have_tiles_after_those_of_the_guide(
    logs: Path, files: dict[str, Path]
) -> None:
    report = _collect(logs, files, "units")
    page = render_page(report)
    tiles = page.split('id="subjects"', 1)[1].split("</ul>", 1)[0]
    links = re.findall(r'<li><a href="([^"]+)">', tiles)
    assert links[-2:] == ["#units-physics", "#units-chemistry"]
    assert len(links) == len(report.subjects) + 2
    names = [_text(name) for name in re.findall(r'<span class="pick-name">(.*?)</span>', tiles)]
    assert names[-2:] == ["Physics", "Chemistry"]
    # Each tile says what its questions cover and how far the models have got.
    physics = tiles.split('<a href="#units-physics">', 1)[1].split("</li>", 1)[0]
    assert "Circular motion, conservation of energy" in physics
    assert "All 2 models finished" in physics
    assert "A subject has 10 to 20 questions." in _text(page)
    ids = _Page(page).ids
    assert {"units-physics", "units-chemistry"} <= set(ids)
    assert [name for name, count in Counter(ids).items() if count > 1] == []
    # Without the set there are only the subjects of the guide.
    plain = render_page(replace(_collect(logs, files), skipped=[]))
    assert "hysics" not in _shown(plain) and "hemistry" not in _shown(plain)
    assert 'id="units' not in plain


def test_the_page_names_every_table_beside_the_first(logs: Path, files: dict[str, Path]) -> None:
    page = render_page(_collect(logs, files, "harder", "units", "second"))
    assert (
        ' There are also tables of <a href="#harder">harder questions</a>, of '
        '<a href="#units">physics and chemistry questions</a> and of '
        '<a href="#second">the second edition</a>.'
    ) in page
    tiles = page.split('<ul class="more-list">', 1)[1].split("</ul>", 1)[0]
    assert re.findall(r'href="(#\w+)"', tiles) == ["#harder", "#units", "#second"]
    assert '<h2 id="more-title">Three more tests</h2>' in page
    assert page.index('id="harder"') < page.index('id="units"') < page.index('id="second"')
    assert (
        page.index("Harder questions by subject")
        < page.index("Physics and chemistry by subject")
        < page.index("Second edition by subject")
    )
    assert (
        page.index("Runs of the harder questions:")
        < page.index("Runs of the physics and chemistry questions:")
        < page.index("Runs of the second edition:")
    )
    assert (
        f"{2 * IN_HARDER} answers to harder questions, {2 * IN_UNITS} answers to physics and "
        f"chemistry questions and {2 * IN_DEMO} answers to questions of the second edition."
    ) in _text(page)
    ids = _Page(page).ids
    assert [name for name, count in Counter(ids).items() if count > 1] == []


def test_an_edition_with_units_alone_is_not_called_mathematics(
    logs: Path, files: dict[str, Path]
) -> None:
    stored = load_edition(str(files["units"]))
    page = render_page(collect(logs, edition=stored.name))
    body = _text(_shown(page))
    assert "mathematics" not in body
    assert "2 AI models answer the same course questions" in body or "course question" in body
    assert "Physics" in body and "Chemistry" in body


def test_every_page_of_the_site_leads_to_physics_and_chemistry(
    logs: Path, files: dict[str, Path], tmp_path: Path
) -> None:
    out = tmp_path / "site"
    first = utc_day(read_parts(logs)[0][0].created)
    day = (date.fromisoformat(first) + timedelta(days=1)).isoformat()
    stored = load_edition(str(files["units"]))
    arguments = ["report", str(logs), "--edition", "demo", "--units", str(files["units"])]
    arguments += ["--harder", str(files["harder"]), "--second", str(files["second"])]
    arguments += ["--publish-logs"]
    address = "https://example.org/guide/"
    assert main([*arguments, "--out", str(out), "--today", day, "--address", address]) == 0
    pages = {path: _Page(path.read_text(encoding="utf-8")) for path in out.rglob("*.html")}
    assert len(pages) > 16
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

    # The table and the tiles of the main page lead to a page for each of the two subjects.
    for subject, name in (("physics", "Physics"), ("chemistry", "Chemistry")):
        assert f'<a href="subjects/{subject}/">' in _section(text(""))
        tiles = text("").split('id="subjects"', 1)[1].split("</ul>", 1)[0]
        assert f'<li><a href="subjects/{subject}/">' in tiles
        page = text(f"subjects/{subject}")
        assert f"<h1>{name}</h1>" in page
        assert "answered the 10 questions of this subject right, wrong or not at all" in page
        assert f"<p>The answer to each question is a number with its unit. {CHECKED}</p>" in page
        assert "Edition units-small." in page
        assert "All 20 answers are in." in page
        # It lists the other subject of the set and the subjects of the guide, and they it.
        listed = page.split("<h2>Other subjects</h2>", 1)[1]
        other = "chemistry" if subject == "physics" else "physics"
        assert f'href="../../subjects/{other}/"' in listed
        assert 'href="../../subjects/algebra/"' in listed
        assert f'href="../../subjects/{subject}/"' not in listed
        algebra = text("subjects/algebra").split("<h2>Other subjects</h2>", 1)[1]
        assert f'href="../../subjects/{subject}/"' in algebra
        # Its answered questions can be practised, and each shows the answer as it is asked.
        assert '<a href="practice/">Practise with the 10 questions answered so far</a>' in page
        practice = text(f"subjects/{subject}/practice")
        assert f"<h1>Practice questions in {name}</h1>" in practice
        assert practice.count('<article class="practice-item"') == 10
        assert practice.count("&quot;kind&quot;:&quot;quantity&quot;") == 10
        shown = re.findall(r'<p class="right">The right answer is <code>([^<]+)</code>', practice)
        expected = sorted(
            shown_answer(question.kind, question.answer)
            for question in stored.questions
            if question.subject == subject
        )
        assert sorted(shown) == expected and len(shown) == 10
        assert "Give one number with its unit" in practice
    covered = "The questions of this subject cover"
    assert f"{covered} circular motion, conservation of energy" in text("subjects/physics")
    assert f"{covered} amounts of substance, electrolysis" in text("subjects/chemistry")
    # Each names the courses of US colleges that teach its topics.
    for subject, courses in (
        ("physics", "General Physics I"),
        ("chemistry", "General Chemistry I"),
    ):
        assert f"In US colleges these topics usually belong to {courses} and" in text(
            f"subjects/{subject}"
        )
    use = text("use")
    assert '<a href="../subjects/physics/practice/">Physics</a>' in use
    assert '<a href="../subjects/chemistry/practice/">Chemistry</a>' in use
    for folder in ("data", "cite", "method"):
        assert stored.sha256 in text(folder), folder
    assert (
        "<p>The physics and chemistry questions are edition units-small: 20 questions in 2 "
        "subjects, with the SHA-256 digest"
    ) in text("data")
    assert '<th scope="row">Physics and chemistry</th>' in text("method")
    assert f"generator {UNITS_GENERATOR_VERSION}" in text("method")
    assert "<li>The physics and chemistry questions are a set of their own" in text("method")
    assert '<p class="runs-name">Runs of the physics and chemistry questions:</p>' in text("data")
    # The record of the data names the two subjects with the others.
    record = text("data").split('<script type="application/ld+json">', 1)[1].split("</script>")[0]
    facts = json.loads(record)
    assert facts["keywords"][-3:] == ["physics", "chemistry", "wrong answers"]
    assert "sequences and series, physics and chemistry, the replies" in facts["description"]
    # The logs of every edition are published and linked.
    published = {path.name for path in (out / "logs").glob("*.eval")}
    assert published == {part.log_file for part in read_parts(logs)[0]}
    assert all(f'href="../logs/{name}"' in text("data") for name in published)
    # Without the set, no page of the site names it.
    plain = tmp_path / "plain"
    assert main([*arguments[:4], "--out", str(plain), "--today", day, "--address", address]) == 0
    assert not (plain / "subjects" / "physics").exists()
    # The pages Method and About tell of the program, whatever it is asked to show.
    for path in plain.rglob("*.html"):
        if path.parent.name not in ("method", "about"):
            assert "hysics" not in _shown(path.read_text(encoding="utf-8")), path


# The news.


def test_the_news_and_the_feed_name_physics_and_chemistry(
    logs: Path, files: dict[str, Path]
) -> None:
    report = _collect(logs, files, "harder", "units", "second")
    parts = read_parts(logs)[0]
    today = (date.fromisoformat(utc_day(parts[0].created)) + timedelta(days=1)).isoformat()
    stored = load_edition(str(files["units"]))
    daily = build_daily(parts, report, today=today, edition=load_edition("demo"))
    # Without the edition of the set, only the questions of the guide can be practised.
    assert all(found.id.startswith("demo/") for found in daily.practice)
    daily = build_daily(
        parts, report, today=today, edition=load_edition("demo"), units_edition=stored
    )
    theirs = [found for found in daily.practice if not found.id.startswith("demo/")]
    assert [found.id for found in theirs] == [question.id for question in stored.questions]
    assert all(len(found.replies) == 2 and found.check for found in theirs)
    # The questions of the day are those of the guide.
    assert all(key.startswith("demo/") for key in daily.questions)
    kinds = Counter((event.kind, event.part) for event in daily.events)
    assert kinds["answers", ""] == kinds["answers", "units"] == kinds["answers", "second"] == 1
    feed = render_feed(report, daily)
    ids = re.findall(r"<id>([^<]+)</id>", feed)
    assert len(ids) == len(set(ids)) == len(daily.events) + 1
    keys = [event.key for event in daily.events]
    assert len(keys) == len(set(keys))
    assert sum(key.startswith("units/") for key in keys) == kinds.total() // 4
    assert (
        f"The first answers to physics and chemistry questions: {2 * IN_UNITS} from 2 models"
    ) in feed
    assert "finished Physics and Chemistry</title>" in feed


UNITS = Condition("units-2027", "3" * 64, UNITS_GENERATOR_VERSION, "1", "0.2", True)


def _part(model: str, day: str, outcomes: list[str], subject: str, expected: int) -> Part:
    part = Part(
        model=model,
        log_file=f"{model.replace('/', '-')}-{day}-{subject}.eval",
        created=f"{day}T10:00:00+00:00",
        status="success",
        condition=UNITS,
        edition_subjects={"physics": expected, "chemistry": expected},
        settings={},
        versions={},
        completed=f"{day}T11:00:00+00:00",
    )
    part.scored = {
        f"units-2027/{subject}/template/{number:03d}": Answer(
            subject, "template", 1, outcome, "", ()
        )
        for number, outcome in enumerate(outcomes)
    }
    return part


def _names(minimum: int = 100) -> SimpleNamespace:
    subjects = [{"key": "physics", "name": "Physics"}, {"key": "chemistry", "name": "Chemistry"}]
    return SimpleNamespace(
        subjects=[{"key": "algebra", "name": "Algebra"}],
        labels={"google/a": {"name": "Model A"}},
        efforts={"google/a": [""]},
        harder=None,
        units=SimpleNamespace(subjects=subjects),
        geometry=None,
        statistics=None,
        second=None,
        rules={"minimum_questions": minimum},
    )


def test_the_news_name_the_subjects_of_the_set() -> None:
    few = [_part("google/a", "2027-01-10", ["correct"] * 8 + ["incorrect"] * 2, "physics", 10)]
    found = events(history(few, UNITS), ["physics", "chemistry"], part="units")
    assert [(event.kind, event.part) for event in found] == [
        ("answers", "units"),
        ("finished", "units"),
    ]
    assert all(event.key.startswith("units/2027-01-10/") for event in found)
    assert event_words(found[0], _names()) == (
        "10 January 2027: 10 new answers to physics and chemistry questions, 2 wrong",
        "The first answers to physics and chemistry questions: 10 from 1 model; 2 of them "
        "were wrong.",
    )
    # Physics is no subject of the guide, so its name says enough.
    assert event_words(found[1], _names()) == (
        "Model A finished Physics: 8 of 10 right",
        "Model A has answered all 10 questions of Physics: 8 right.",
    )
    many = [
        _part("google/a", "2027-01-10", ["correct"] * 60 + ["incorrect"] * 60, "physics", 120),
        _part("google/a", "2027-01-10", ["correct"] * 120, "chemistry", 120),
    ]
    words = {
        event.kind: event_words(event, _names())
        for event in events(history(many, UNITS), ["physics", "chemistry"], part="units")
    }
    # Where the news would count the subjects, they name these two.
    assert words["finished"] == (
        "Model A finished Physics and Chemistry",
        "Model A has answered all 240 questions of Physics and Chemistry. "
        "Right: 50.0% in Physics and 100% in Chemistry.",
    )
    assert words["warning"][0] == "Warning: Model A in Physics"
    assert words["warning"][1].startswith("Warning: Model A in Physics. 60 of 120 answers")


# The commands.


def test_the_commands_take_the_physics_and_chemistry_questions(
    files: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out, units = tmp_path / "simulated", str(files["units"])
    arguments = ["simulate", "--out", str(out), "--edition", "demo", "--profiles", "steady"]
    assert main([*arguments, "--units", units]) == 0
    said = capsys.readouterr().out
    assert "physics and chemistry success, planned wrong answers" in said
    assert ", 0 warnings of the physics and chemistry questions" in said
    page = (out / "report" / "index.html").read_text(encoding="utf-8")
    assert '<h2 class="card-head" id="units-title">Physics and chemistry</h2>' in page

    report = ["report", str(out / "logs"), "--out", str(tmp_path / "report"), "--edition", "demo"]
    assert main([*report, "--units", str(tmp_path / "missing.jsonl")]) == 2
    assert "The physics and chemistry questions cannot be read" in capsys.readouterr().err
    assert main([*report, "--units", "demo"]) == 2
    assert "holds no questions whose answer has a unit" in capsys.readouterr().err
    assert main([*report, "--units", units]) == 0
    assert ", 0 warnings of the physics and chemistry questions" in capsys.readouterr().out
    assert main(report) == 0
    assert "physics" not in capsys.readouterr().out


def test_an_edition_of_the_set_is_built_by_a_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "units-x.jsonl"
    build = ["build-edition", "units-x", "--per-template", "1", "--out", str(target)]
    assert main([*build, "--units", "--harder"]) == 2
    assert (
        "An edition is drawn from one set: --harder, --units, --geometry or --statistics."
        in capsys.readouterr().err
    )
    assert not target.exists()
    assert main([*build, "--units", "--salt", "a public value"]) == 0
    capsys.readouterr()
    built = load_units_edition(str(target))
    assert (built.name, len(built.questions)) == ("units-x", IN_UNITS)
    assert built == build_edition(
        "units-x", per_template=1, salt="a public value", generator=UNITS_GENERATOR_VERSION
    )
    assert main(["verify-edition", str(target)]) == 0


def test_a_session_writes_the_page_with_every_table(
    files: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = tmp_path / "models.toml"
    text = SETTINGS.format(**{name: str(path) for name, path in files.items()})
    settings.write_text(text.replace("suggestion_test = true\n", ""), encoding="utf-8")
    site = tmp_path / "site"
    arguments = ["run", "--models", str(settings), "--logs", str(tmp_path / "logs")]
    arguments += ["--state", str(tmp_path / "state"), "--site", str(site), "--publish-logs"]
    arguments += ["--address", "https://example.org/guide/"]
    for _ in range(2):
        assert main(arguments) == 0
    body = _shown((site / "index.html").read_text(encoding="utf-8"))
    assert "Harder questions</h2>" in body and "hysics" not in body
    assert not (site / "subjects" / "physics").exists()
    assert main(arguments) == 0
    said = capsys.readouterr().out
    assert f"physics and chemistry finished, {IN_UNITS} of {IN_UNITS}" in said
    page = (site / "index.html").read_text(encoding="utf-8")
    assert "Physics and chemistry</h2>" in page and "econd edition" not in _shown(page)
    # The two subjects have their pages, with their questions to practise.
    assert (site / "subjects" / "physics" / "practice" / "index.html").is_file()
    assert (site / "subjects" / "chemistry" / "practice" / "index.html").is_file()
    published = {path.name for path in (site / "logs").glob("*.eval")}
    assert published == {part.log_file for part in read_parts(tmp_path / "logs")[0]}
    assert len(published) == 3 and all(f'href="logs/{name}"' in page for name in published)


# The method document.


def _marked(answer: str, reference: str) -> tuple[str, str]:
    verdict = check_answer(f"ANSWER: {answer}", AnswerSpec(kind="quantity", reference=reference))
    return verdict.outcome.value, verdict.reason


def test_the_method_describes_the_check_of_an_answer_with_a_unit() -> None:
    """The numbers, the names and the examples of section 13 of the method, from the program."""
    whole = METHOD.read_text(encoding="utf-8").partition("\n## 14. ")[0]
    section = " ".join(whole[whole.index("## 13. The physics and chemistry questions") :].split())
    assert section.startswith(
        f"## 13. The physics and chemistry questions Generator version {UNITS_GENERATOR_VERSION}."
    )
    # The sentence of the prompt is quoted as it is asked.
    assert form_hint("quantity") in section.replace("> ", "")
    spelled = {3: "three", 12: "twelve"}
    table = units_table()
    for words in (
        f"kept with {spelled[REFERENCE_DIGITS]} significant digits; a page shows it with "
        f"{spelled[QUANTITY_FIGURES]}",
        f"a table of {len(table['units'])} units",
        f"at most {float(100 * QUANTITY_TOLERANCE):g}% of the reference",
        f"fewer than {spelled[QUANTITY_FIGURES]} significant figures",
        f"a level, {float(CELSIUS_OFFSET):g} above the same number of kelvins",
        "the prefixes from pico to giga",
    ):
        assert words in section, words
    prefixes = list(table["prefix_names"])
    assert (prefixes[0], prefixes[-1]) == ("pico", "giga")
    # The three constants that a question gives with more than three figures.
    assert "the gas constant as 8.314 J/(mol·K)" in section
    assert "the Faraday constant as 96485 C/mol, and 0 °C as 273.15 K" in section
    assert chemistry._GAS.endswith("R = 8.314 J/(mol·K), and 0 °C = 273.15 K.")
    assert chemistry._FARADAY_NOTE.endswith("is 96485 C/mol") and chemistry._FARADAY == 96485
    # Every unit of the table is named in the section: by its name, or as the section spells
    # the four that have none.
    unnamed = {
        "Wh": "watt-hour",
        "mmHg": "millimetre of mercury",
        "cc": "cubic centimetre as `cc`",
        "°C": "degree Celsius",
    }
    for symbol, unit in table["units"].items():
        name = unit["names"][0] if unit["names"] else unnamed[symbol]
        assert re.search(rf"[ (]{re.escape(name)}[,;). ]", section), (symbol, name)
    # The examples of the section, put to the checker.
    speed, accelerate = "12.5000000000 m/s", "9.81000000000 m/s^2"
    for unit in ("m/s^2", "m·s⁻²", "m s^-2", r"\mathrm{m\,s^{-2}}"):
        assert f"`{unit}`" in section, unit
        assert _marked(f"9.81 {unit}", accelerate) == ("correct", "equal"), unit
    for answer, reference, expected in (
        ("0.5 km", "500.000000000 m", ("correct", "equal")),
        ("4.20*10^-3 kg", "4.20000000000 g", ("correct", "equal")),
        ("4.20e-3 kg", "4.20000000000 g", ("correct", "equal")),
        ("4.20 × 10⁻³ kg", "4.20000000000 g", ("correct", "equal")),
        ("3,18 m", "3.18000000000 m", ("correct", "equal")),
        ("1,234 m", "1234.00000000 m", ("correct", "equal")),
        ("1,234 m", "1.23400000000 m", ("correct", "equal")),
        ("8.31 J/mol K", "8.31000000000 J/(mol*K)", ("correct", "equal")),
        ("12.5 ms^-1", speed, ("correct", "equal")),
        ("5.00 Kg", "5.00000000000 kg", ("correct", "equal")),
        ("25.3 C", "25.3000000000 degC", ("correct", "equal")),
        ("2.50 Nm", "2.50000000000 J", ("correct", "equal")),
        ("30.0 sec", "0.500000000000 min", ("correct", "equal")),
        ("2.00 hr", "120.000000000 min", ("correct", "equal")),
        ("45.0 kph", speed, ("correct", "equal")),
        ("12.7 m/s", speed, ("incorrect", "different")),
        ("-12.5 m/s", speed, ("incorrect", "different")),
        ("12.5 kg", speed, ("incorrect", "wrong_unit")),
        ("12.5", speed, ("invalid", "no_unit")),
        ("13 m/s", speed, ("invalid", "too_few_figures")),
        ("298 K", "25.3000000000 degC", ("invalid", "too_few_figures")),
        ("0.0001 mol/L", "0.0000369000000000 mol/L", ("incorrect", "different")),
        ("0.00004 mol/L", "0.0000369000000000 mol/L", ("invalid", "too_few_figures")),
        ("25/2 m/s", speed, ("invalid", "unreadable")),
        ("41.0 ft/s", speed, ("invalid", "unreadable")),
        ("27.6 lb", "12.5000000000 kg", ("invalid", "unreadable")),
    ):
        assert _marked(answer, reference) == expected, (answer, reference)
    # The table of outcomes of the section has these reasons and no other.
    rows = re.findall(r"\| (correct|incorrect|invalid) \| `([a-z_]+)` \|", section)
    assert rows == [
        ("correct", "equal"),
        ("incorrect", "different"),
        ("incorrect", "wrong_unit"),
        ("invalid", "no_unit"),
        ("invalid", "too_few_figures"),
        ("invalid", "unreadable"),
    ]
