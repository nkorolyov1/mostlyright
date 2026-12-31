"""The layouts of the pages around the main page, in every state of the report."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from html import escape
from html.parser import HTMLParser
from itertools import pairwise
from pathlib import Path

import pytest

from mostlyright import site as site_module
from mostlyright.cli import main
from mostlyright.daily import Daily, DailyQuestion, Reply, build_daily
from mostlyright.edition import (
    build_edition,
    load_edition,
    write_edition,
)
from mostlyright.inner_style import INNER_STYLE
from mostlyright.naming import HOME
from mostlyright.page import (
    CHECK_SCRIPT,
    COPY_SCRIPT,
    Site,
    answer_marks,
    banner,
    document,
    method_rules,
    method_section,
    question_address,
    question_sheet,
    render_page,
    render_waiting_page,
    topic,
)
from mostlyright.questions import (
    GEOMETRY_GENERATOR_VERSION,
    HARDER_GENERATOR_VERSION,
    STATISTICS_GENERATOR_VERSION,
    UNITS_GENERATOR_VERSION,
)
from mostlyright.report import (
    GRAPH_TASK_NAME,
    PICTURE_TASK_NAME,
    GraphReport,
    PictureReport,
    Report,
    SuggestionReport,
    collect,
    read_parts,
    rules_record,
    utc_day,
)
from mostlyright.site import Change, kept, render_site

#: The guide at its own address: only there the page About has the steps of the plan.
SITE = Site(
    HOME,
    "https://example.org/new?template=mistake",
    "guide@example.org",
    "10.5281/zenodo.1234567",
)
#: The names over the rules in Method in brief, in their order.
GROUPS = (
    "The check",
    "Warnings and leading groups",
    "Runs and efforts",
    "Models marked Subscription",
    "Harder questions",
    "Physics and chemistry",
    "Geometry",
    "Probability and statistics",
    "Second edition",
    "Wrong-suggestion test",
    "Picture test",
    "Graph test",
    "Intervals",
)
VOID = {"br", "hr", "input", "meta", "link", "wbr"}


@dataclass
class _Node:
    """An element of a page, with what is in it."""

    tag: str
    attrs: dict[str, str]
    children: list[_Node] = field(default_factory=list)
    words: list[str] = field(default_factory=list)

    @property
    def classes(self) -> list[str]:
        return self.attrs.get("class", "").split()

    @property
    def text(self) -> str:
        return " ".join("".join(self.words).split())

    def walk(self) -> Iterator[_Node]:
        for child in self.children:
            yield child
            yield from child.walk()

    def all(self, tag: str, css: str = "") -> list[_Node]:
        return [n for n in self.walk() if n.tag == tag and (not css or css in n.classes)]


class _Tree(HTMLParser):
    def __init__(self, page: str) -> None:
        super().__init__()
        self.root = _Node("", {})
        self.open = [self.root]
        self.feed(page)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = _Node(tag, {name: value or "" for name, value in attrs})
        self.open[-1].children.append(node)
        if tag not in VOID:
            self.open.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.open[-1].children.append(_Node(tag, {name: value or "" for name, value in attrs}))

    def handle_endtag(self, tag: str) -> None:
        # Every element that a page opens is closed, in its order.
        assert self.open[-1].tag == tag, (self.open[-1].tag, tag, self.getpos())
        self.open.pop()

    def handle_data(self, data: str) -> None:
        for node in self.open:
            node.words.append(data)


def _tree(page: str) -> _Node:
    tree = _Tree(page)
    assert tree.open == [tree.root]
    return tree.root


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Small editions: harder questions, a second edition, and each set with its own subjects."""
    folder = tmp_path_factory.mktemp("editions")
    found = {
        "harder": build_edition("harder-small", per_template=1, generator=HARDER_GENERATOR_VERSION),
        "second": build_edition("demo-second", per_template=1, salt="another draw"),
        "units": build_edition("units-small", per_template=1, generator=UNITS_GENERATOR_VERSION),
        "geometry": build_edition(
            "geometry-small", per_template=1, salt="tests", generator=GEOMETRY_GENERATOR_VERSION
        ),
        "statistics": build_edition(
            "statistics-small",
            per_template=1,
            salt="tests",
            generator=STATISTICS_GENERATOR_VERSION,
        ),
    }
    paths = {name: folder / f"{name}.jsonl" for name in found}
    for name, edition in found.items():
        write_edition(edition, paths[name])
    return paths


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory, files: dict[str, Path]) -> Path:
    """One simulated model that has answered every set of questions and taken every test."""
    folder = tmp_path_factory.mktemp("logs")
    arguments = ["simulate", "--out", str(folder), "--edition", "demo", "--profiles", "careless"]
    for name, path in files.items():
        arguments += [f"--{name}", str(path)]
    assert main([*arguments, "--suggestion-test", "--picture-test", "--graph-test"]) == 0
    return folder / "logs"


@dataclass(frozen=True)
class _State:
    report: Report
    daily: Daily | None
    site: Site = SITE
    began: Mapping[str, datetime] = field(default_factory=dict)

    def pages(self) -> dict[str, str]:
        return render_site(
            self.report, self.daily, site=self.site, author="A. P", began=self.began, logs=True
        )


@pytest.fixture(scope="module")
def states(logs: Path, files: dict[str, Path]) -> dict[str, _State]:
    """The report in several states: every test, some of them, none, and before a wrong answer."""
    digests = {name: load_edition(str(path)).sha256 for name, path in files.items()}
    parts = read_parts(logs)[0]
    mine = [part for part in parts if part.condition.edition == "demo"]
    day = (date.fromisoformat(utc_day(mine[0].created)) + timedelta(days=1)).isoformat()
    every = collect(logs, edition="demo", **digests)
    pictures, graphs = (read_parts(logs, task)[0] for task in (PICTURE_TASK_NAME, GRAPH_TASK_NAME))
    daily = build_daily(
        parts,
        every,
        today=day,
        edition=load_edition("demo"),
        picture_parts=pictures,
        graph_parts=graphs,
        geometry_edition=load_edition(str(files["geometry"])),
        statistics_edition=load_edition(str(files["statistics"])),
    )
    assert daily.question is not None
    assert daily.practice and daily.pictures and daily.graphs
    plain = replace(
        every,
        harder=None,
        second=None,
        units=None,
        geometry=None,
        statistics=None,
        suggestion=None,
        pictures=None,
        graphs=None,
    )
    # A subject that no model has begun, and a warning in another.
    begun = replace(
        plain,
        models=[
            replace(
                model, subjects={k: v for k, v in model.subjects.items() if k != "sequences_series"}
            )
            for model in plain.models
        ],
        warnings=[
            {
                "model": plain.models[0].model,
                "subject": "algebra",
                "wrong": 30,
                "questions": 100,
                "share": 0.3,
                "low": 0.2,
                "high": 0.4,
                "simulated": True,
                "created": plain.latest_run,
                "last_created": plain.latest_run,
            }
        ],
    )
    unasked = replace(
        daily, question=None, shown=(), questions={}, practice=(), pictures=(), graphs=()
    )
    return {
        "every test": _State(
            every,
            daily,
            began=site_module.first_runs(every, parts, {"pictures": pictures, "graphs": graphs}),
        ),
        "no test": _State(plain, daily, Site()),
        "no question of the day": _State(every, None),
        "no wrong answer yet": _State(replace(every, harder=None), unasked, Site()),
        "a subject not begun": _State(begun, None),
        "skipped logs": _State(
            replace(plain, skipped=[{"log": "a.eval", "why": "it is empty"}]), None
        ),
    }


@pytest.fixture(scope="module")
def built(states: dict[str, _State]) -> dict[tuple[str, str], tuple[str, _Node]]:
    """Every page of every state, as text and as a tree."""
    return {
        (name, path): (page, _tree(page))
        for name, state in states.items()
        for path, page in state.pages().items()
    }


def _kind(path: str) -> str:
    """Return the kind of a page, which its folder gives."""
    parts = path.split("/")[:-1]
    if parts[0] == "subjects":
        return "practice" if "practice" in parts else "subject"
    if parts[:2] == ["questions", "all"]:
        return "lists" if len(parts) == 2 else "list"
    if parts[0] == "questions":
        return {1: "questions", 3: "questions-subject", 4: "questions-topic"}.get(
            len(parts), "question"
        )
    return parts[0]


LONG = {"subject", "method", "data", "lists", "list"}


def test_every_kind_of_page_is_written(built: dict[tuple[str, str], tuple[str, _Node]]) -> None:
    kinds = {_kind(path) for state, path in built if state == "every test"}
    assert kinds == LONG | {
        "about",
        "brief",
        "check",
        "cite",
        "graphs",
        "pictures",
        "practice",
        "question",
        "questions",
        "questions-subject",
        "questions-topic",
        "use",
    }
    # The answered questions of geometry, probability and statistics have practice pages, too.
    for subject in ("plane_geometry", "solid_geometry", "probability", "statistics"):
        assert ("every test", f"subjects/{subject}/practice/index.html") in built


def test_the_body_of_a_page_names_its_layout(
    built: dict[tuple[str, str], tuple[str, _Node]],
) -> None:
    for (state, path), (page, tree) in built.items():
        kind = _kind(path)
        bar = " has-bar" if kind in LONG else ""
        assert page.count(f'<body class="guide inner k-{kind}{bar}">') == 1, (state, path)
        assert len(tree.all("nav", "onpage")) == (kind in LONG), (state, path)
        ids = [node.attrs["id"] for node in tree.walk() if node.attrs.get("id")]
        assert [name for name, count in Counter(ids).items() if count > 1] == [], (state, path)
        for node in tree.walk():
            for name in ("aria-labelledby", "aria-describedby", "for"):
                assert node.attrs.get(name, ids[0]) in ids, (state, path, node.attrs)
        desk = kind in {"practice", "pictures", "graphs", "question"}
        [content] = tree.all("main")
        assert content.classes == (["desk"] if desk else []), (state, path)
        # What a page is about stands once, in the band or beside the question.
        assert len(tree.all("h1")) == 1 and len(content.all("h1")) == desk, (state, path)


def test_the_style_of_the_layouts_is_on_the_inner_pages_only(
    states: dict[str, _State], built: dict[tuple[str, str], tuple[str, _Node]]
) -> None:
    for key, (page, _) in built.items():
        # A page whose questions can be copied has the style of their buttons too, and the
        # page In brief has one of its own.
        own = (" data-question=" in page) or key[1] == "brief/index.html"
        more = page.count("<noscript>") + own
        assert page.count(INNER_STYLE) == page.count("<style>") - more == 1, key
        assert f"{INNER_STYLE}</style></head>" in page, key
    for state in states.values():
        shown = render_page(state.report, daily=state.daily, site=state.site)
        assert INNER_STYLE not in shown and '<body class="guide">' in shown
        assert '<section class="part' not in shown and "data-copy=" not in shown
    waiting = render_waiting_page("demo", rules_record())
    for page in (waiting, document("T", "")):
        assert INNER_STYLE not in page and '<body class="guide">' in page


def test_the_bar_lists_the_parts_of_the_page_in_their_order(
    built: dict[tuple[str, str], tuple[str, _Node]],
) -> None:
    for (state, path), (_, tree) in built.items():
        if _kind(path) not in LONG:
            continue
        parts = []
        if _kind(path) == "data":  # its files are a part that stands in the band
            [files] = tree.all("h2", "files-title")
            parts.append((files.attrs["id"], files.text))
        for part in tree.all("section", "part"):
            [heading] = part.all("h2")
            name = part.attrs.get("id") or heading.attrs.get("id")
            assert name, (state, path, heading.text)
            if name == "syllabus":  # a shorter name in the bar, which so keeps to one line
                assert heading.text == "A text for your syllabus", (state, path)
                parts.append((name, "Syllabus text"))
                continue
            # On the page of a subject the bar leaves the subject out of the name of a part.
            shown = {"harder": "Harder questions", "second": "Second edition"}.get(name)
            if shown is not None:
                [title] = tree.all("h1")
                assert heading.text == f"{shown} in {title.text}", (state, path)
            if name == "fixed":  # the bar of the page Method has a shorter name for it
                assert heading.text == "What was fixed before what", (state, path)
                shown = "What came first"
            parts.append((name, shown or heading.text))
        [bar] = tree.all("nav", "onpage")
        listed = [(link.attrs["href"].removeprefix("#"), link.text) for link in bar.all("a")]
        assert listed == parts and parts, (state, path)
        ids = [node.attrs.get("id") for node in tree.walk()]
        assert all(ids.count(name) == 1 for name, _ in listed), (state, path)
        # What was fixed before what needs the starts of the first runs, which one state has.
        if _kind(path) == "method":
            assert ("fixed" in ids) == (state == "every test"), state


def test_the_parts_of_a_subject_follow_what_its_report_holds(
    built: dict[tuple[str, str], tuple[str, _Node]],
) -> None:
    warnings, counts = ("#warnings", "Warnings"), ("#counts", "Counts and intervals")
    harder, second = ("#harder", "Harder questions"), ("#second", "Second edition")
    past, others = ("#past", "Past questions of the day"), ("#others", "Other subjects")
    syllabus = ("#syllabus", "Syllabus text")

    def parts(state: str, subject: str) -> list[tuple[str, str]]:
        _, tree = built[state, f"subjects/{subject}/index.html"]
        [bar] = tree.all("nav", "onpage")
        return [(link.attrs["href"], link.text) for link in bar.all("a")]

    assert parts("every test", "algebra") == [counts, harder, second, past, others, syllabus]
    assert parts("no wrong answer yet", "algebra") == [counts, second, past, others, syllabus]
    assert parts("no test", "algebra") == [counts, past, others, syllabus]
    # The question of the day is never one of physics or chemistry, so no part waits for it.
    assert parts("every test", "physics") == [counts, others, syllabus]
    assert parts("every test", "chemistry") == [counts, others, syllabus]
    assert parts("no question of the day", "chemistry") == [counts, others, syllabus]
    # Nor is it one of geometry, or of probability and statistics.
    for subject in ("plane_geometry", "solid_geometry", "probability", "statistics"):
        assert parts("every test", subject) == [counts, others, syllabus]
        assert parts("no question of the day", subject) == [counts, others, syllabus]
    apart = {
        *("physics", "chemistry"),
        *("plane_geometry", "solid_geometry"),
        *("probability", "statistics"),
    }
    seen = set()
    for (state, path), (page, _) in built.items():
        folder = path.removeprefix("subjects/").removesuffix("/index.html")
        if path.startswith("subjects/") and folder.replace("-", "_") in apart:
            seen.add(folder.replace("-", "_"))
            assert "Past questions of the day" not in page, (state, path)
            assert "No question of this subject has been shown yet" not in page, (state, path)
    assert seen == apart
    assert parts("a subject not begun", "algebra") == [warnings, counts, others, syllabus]
    # A page without a result yet offers no text that sends students to it.
    assert parts("a subject not begun", "sequences_series") == [others]


def test_an_edition_with_one_subject_lists_no_other_subjects(states: dict[str, _State]) -> None:
    plain = states["no test"].report
    path = "subjects/algebra/index.html"

    def shown(report: Report) -> tuple[list[str], list[str]]:
        tree = _tree(render_site(report, None, site=Site())[path])
        [body] = tree.all("body")
        bars = tree.all("nav", "onpage")
        assert ("has-bar" in body.classes) == bool(bars)
        links = [link.attrs["href"] for bar in bars for link in bar.all("a")]
        return links, [part.all("h2")[0].text for part in tree.all("section", "part")]

    subjects = [subject for subject in plain.subjects if subject["key"] == "algebra"]
    alone = replace(plain, subjects=subjects)
    assert shown(alone) == (
        ["#counts", "#syllabus"],
        ["Counts and intervals", "A text for your syllabus"],
    )
    # Before its first answer such a page has no part, and so no bar.
    unasked = replace(alone, models=[replace(model, subjects={}) for model in alone.models])
    assert shown(unasked) == ([], [])
    # The subjects of physics and chemistry are other subjects, too.
    more = replace(alone, units=states["every test"].report.units)
    assert shown(more)[0] == ["#counts", "#others", "#syllabus"]
    # So are those of geometry.
    more = replace(alone, geometry=states["every test"].report.geometry)
    assert shown(more)[0] == ["#counts", "#others", "#syllabus"]
    # And those of probability and statistics.
    more = replace(alone, statistics=states["every test"].report.statistics)
    assert shown(more)[0] == ["#counts", "#others", "#syllabus"]


def test_the_other_subjects_follow_the_sets_of_the_report(states: dict[str, _State]) -> None:
    every = states["every test"].report
    guide = [subject["key"] for subject in every.subjects]
    units, geometry = ["physics", "chemistry"], ["plane_geometry", "solid_geometry"]
    statistics = ["probability", "statistics"]

    def pages(report: Report) -> dict[str, _Node]:
        """Return the pages of the subjects, by the key of the subject."""
        found = render_site(report, None, site=Site())
        return {path.split("/")[1]: _tree(page) for path, page in found.items() if "subj" in path}

    def others(tree: _Node) -> list[str]:
        [part] = [part for part in tree.all("section") if part.attrs.get("id") == "others"]
        return [link.attrs["href"].split("/")[-2] for link in part.all("a")]

    for without, sets in (
        ({}, [units, geometry, statistics]),
        ({"units": None}, [geometry, statistics]),
        ({"geometry": None}, [units, statistics]),
        ({"statistics": None}, [units, geometry]),
        ({"units": None, "geometry": None}, [statistics]),
        ({"units": None, "geometry": None, "statistics": None}, []),
    ):
        shown = pages(replace(every, **without))
        assert set(shown) == {*guide, *(key for keys in sets for key in keys)}
        for key in guide:
            listed = [other for other in guide if other != key]
            assert others(shown[key]) == [*listed, *(k for keys in sets for k in keys)], key
        # On a page of another set its own subjects come first, then the guide's, then the rest.
        for keys in sets:
            rest = [k for other in sets if other is not keys for k in other]
            for key in keys:
                assert others(shown[key]) == [*(k for k in keys if k != key), *guide, *rest], key

    # A subject of the set that no model has begun has no counts, and the bar names none.
    assert every.geometry is not None
    begun = replace(
        every.geometry,
        models=[
            replace(model, subjects={"plane_geometry": model.subjects["plane_geometry"]})
            for model in every.geometry.models
        ],
    )
    shown = pages(replace(every, geometry=begun))
    bars = {
        key: [link.text for link in shown[key].all("nav", "onpage")[0].all("a")] for key in geometry
    }
    assert bars == {
        "plane_geometry": ["Counts and intervals", "Other subjects", "Syllabus text"],
        "solid_geometry": ["Other subjects"],
    }
    [so_far] = shown["solid_geometry"].all("p", "so-far")
    assert so_far.text == "No model has answered a question of this subject yet."


def test_a_cell_that_carries_a_heading_carries_that_of_its_column(
    built: dict[tuple[str, str], tuple[str, _Node]],
) -> None:
    lists = Counter[str]()
    for (state, path), (page, tree) in built.items():
        carried = 0
        for table in tree.all("table"):
            headings = [cell.text for cell in table.all("thead")[0].all("th")]
            for row in table.all("tbody")[0].all("tr"):
                cells = [cell for cell in row.children if cell.tag in {"th", "td"}]
                assert len(cells) == len(headings), (state, path)
                for cell, heading in zip(cells, headings, strict=True):
                    if "data-label" in cell.attrs:
                        assert cell.attrs["data-label"] == heading, (state, path)
                        carried += 1
        assert page.count(" data-label=") == carried, (state, path)
        # In a table that becomes a list on a phone every cell but the first carries it.
        for box in tree.all("div", "stacks"):
            [table] = box.all("table")
            for row in table.all("tbody")[0].all("tr"):
                assert "data-label" not in row.children[0].attrs
                assert all("data-label" in cell.attrs for cell in row.children[1:]), (state, path)
            lists[path] += 1
    listed = {
        "brief/index.html",
        "data/index.html",
        "method/index.html",
        "questions/all/index.html",
    }
    # The page About has such a table as long as a step that it named is done.
    assert set(lists) == (listed | {"about/index.html"} if kept() else listed)


def test_the_tables_of_runs_name_their_columns(
    built: dict[tuple[str, str], tuple[str, _Node]],
) -> None:
    _, tree = built["every test", "data/index.html"]
    tables = tree.all("table", "runs")
    # The guide, five other editions, and three tests, of which one has no settings.
    assert [("no-settings" in table.classes) for table in tables] == [False] * 6 + [
        True,
        False,
        False,
    ]
    for table in tables:
        headings = [cell.text for cell in table.all("th") if cell.attrs["scope"] == "col"]
        assert ("Settings" in headings) != ("no-settings" in table.classes)
        for cell in table.all("td"):
            if cell.attrs["data-label"] == "Replies scored":
                assert int(cell.text) > 0
    names = [words.text for words in tree.all("p", "runs-name")]
    assert len(names) == 8 and all(name.startswith("Runs of the ") for name in names)
    _, skipped = built["skipped logs", "data/index.html"]
    [words] = skipped.all("p", "runs-name")
    assert words.text == "Logs in the folder that were not used:"


def test_the_buttons_copy_what_is_on_the_page(
    built: dict[tuple[str, str], tuple[str, _Node]],
) -> None:
    for (state, path), (page, tree) in built.items():
        ids = {node.attrs["id"]: node for node in tree.walk() if node.attrs.get("id")}
        buttons = [node for node in tree.all("button") if node.attrs.get("data-copy")]
        kinds = {"cite", "use"} | ({"subject"} if 'id="counts"' in page else set())
        assert bool(buttons) == (_kind(path) in kinds), (state, path)
        for button in buttons:
            assert ids[button.attrs["data-copy"]].text, (state, path)
            assert "hidden" in button.attrs
        # The buttons that copy a question have the same script.
        assert page.count(f"<script>{COPY_SCRIPT}</script>") == (
            bool(buttons) or " data-question=" in page
        ), (state, path)
        # The page "Check an answer" reads formulas with the script of the answer boxes.
        assert page.count(f"<script>{CHECK_SCRIPT}</script>") == (
            'class="try"' in page or _kind(path) == "check"
        ), (state, path)
        if _kind(path) == "cite":
            words, entries = tree.all("p", "cite-words"), tree.all("pre")
            # The program has an entry and no citation in words, where it is archived.
            programs = [node for node in entries if node.text.startswith("@software{")]
            assert len(programs) == ('<h2 id="program">' in page), (state, path)
            assert entries[len(entries) - len(programs) :] == programs, (state, path)
            entries = entries[: len(entries) - len(programs)]
            # The guide, and the question of the day when there is one.
            assert len(words) == len(entries) == 1 + ("One question" in page), (state, path)
            targets = [button.attrs["data-copy"] for button in buttons]
            both = [node.attrs["id"] for pair in zip(words, entries, strict=True) for node in pair]
            assert targets == [*both, *(node.attrs["id"] for node in programs)], (state, path)
            assert all(node.text.startswith("@misc{") for node in entries)
    assert "One question" in built["every test", "cite/index.html"][0]
    assert "One question" not in built["no question of the day", "cite/index.html"][0]
    archived = {state for (state, _), (page, _) in built.items() if "@software{" in page}
    assert archived and archived < {state for state, _ in built}


def test_every_page_says_that_its_results_are_simulated(states: dict[str, _State]) -> None:
    for name, state in states.items():
        for simulated in ("all", "some"):
            report = replace(state.report, simulated=simulated)
            note = banner(report)
            assert note.count("Simulated data.") == 1
            for path, page in replace(state, report=report).pages().items():
                assert page.count(note) == 1, (name, path)
                # It stands where the main page has it: before the band.
                assert f'{note}<header class="band' in page, (name, path)
            shown = render_page(report, daily=state.daily, site=state.site)
            assert f'{note}<header class="band' in shown
        # With real models no page says so.
        real = replace(state.report, simulated="none")
        assert not banner(real)
        for path, page in replace(state, report=real).pages().items():
            assert 'class="simulated"' not in page, (name, path)
            assert "Skip to the content</a><header" in page, (name, path)


@pytest.mark.parametrize(
    ("outcomes", "heard", "told"),
    [
        (["correct"], "1 right, 0 wrong", "One answer from an AI model. It is not wrong."),
        (["incorrect"], "0 right, 1 wrong", "One answer from an AI model. It is wrong."),
        (
            ["declined"],
            "0 right, 0 wrong, 1 declined or unreadable",
            "One answer from an AI model. It is not wrong.",
        ),
        (
            ["correct", "correct"],
            "2 right, 0 wrong",
            "Two answers from AI models. None of them is wrong.",
        ),
        (
            ["correct", "incorrect", "correct"],
            "2 right, 1 wrong",
            "Three answers from AI models. One is wrong.",
        ),
        (
            ["incorrect", "declined", "invalid", "incorrect", "correct"],
            "1 right, 2 wrong, 2 declined or unreadable",
            "Five answers from AI models. Two are wrong.",
        ),
        (
            ["declined", "invalid"],
            "0 right, 0 wrong, 2 declined or unreadable",
            "Two answers from AI models. None of them is wrong.",
        ),
        (
            ["incorrect"] * 9 + ["correct"],
            "1 right, 9 wrong",
            "10 answers from AI models. Nine are wrong.",
        ),
        ([], "", ""),
    ],
)
def test_the_page_of_a_question_has_the_marks_of_the_main_page(
    states: dict[str, _State], outcomes: list[str], heard: str, told: str
) -> None:
    state = states["every test"]
    assert state.daily is not None and state.daily.question is not None
    replies = tuple(Reply(f"x/{n}", outcome, "2", "") for n, outcome in enumerate(outcomes))
    question = replace(state.daily.question, replies=replies)
    daily = replace(
        state.daily, question=question, questions={**state.daily.questions, question.id: question}
    )
    page = replace(state, daily=daily).pages()[f"{question_address(question.id)}index.html"]
    marks = answer_marks(replies)
    drawn = {"correct": "correct", "incorrect": "incorrect"}
    if outcomes:
        assert marks == (
            f'<div class="sheet-marks"><span class="marks" role="img" aria-label="{heard}">'
            + "".join(f'<i class="m-{drawn.get(outcome, "none")}"></i>' for outcome in outcomes)
            + f"</span><p>{told}</p></div>"
        )
        assert marks in question_sheet(state.report, daily)
        # They stand between the question and the call to solve it.
        assert f'</p></div>{marks}<p class="today-try">' in page
    else:
        assert not marks
    assert page.count('class="sheet-marks"') == bool(outcomes)
    # The verdicts of the table below are those that the marks count.
    tables = _tree(page).all("table", "replies")
    assert len(tables) == bool(outcomes)
    assert [
        row.children[2].classes for table in tables for row in table.all("tbody")[0].all("tr")
    ] == [[f"o-{outcome}"] for outcome in outcomes]
    # The sheet is headed by the name of the question, as the lists have it, and its identifier.
    name = escape(topic(state.report, question))
    assert (
        f'<p class="sheet-head"><span class="sheet-topic">{name}</span>'
        f'<span class="qid">{question.id}</span></p><div class="exercise">'
    ) in page


def test_the_question_of_the_day_on_the_main_page_has_its_marks_once(
    states: dict[str, _State],
) -> None:
    state = states["every test"]
    page = render_page(state.report, daily=state.daily, site=SITE)
    assert page.count('class="sheet-marks"') == 1


def _method_states(report: Report) -> dict[str, dict[str, object]]:
    """Return what the method is told in several states of the guide."""
    parts = {
        "harder": report.harder,
        "second": report.second,
        "units": report.units,
        "geometry": report.geometry,
        "statistics": report.statistics,
        "suggestion": report.suggestion,
        "pictures": report.pictures,
        "graphs": report.graphs,
    }
    assert None not in parts.values()
    states: dict[str, dict[str, object]] = {
        "nothing": {},
        "everything": {**parts, "plan": True, "efforts": True},
        "plan": {"plan": True},
        "efforts": {"efforts": True},
    }
    states |= {name: {name: part} for name, part in parts.items()}
    states |= {
        f"no {name}": {key: part for key, part in parts.items() if key != name} for name in parts
    }
    states["harder and units"] = {"harder": report.harder, "units": report.units}
    return states


def test_the_rule_gives_the_number_of_tested_pairs_only_when_some_are_tested() -> None:
    def level(pairs: int | None) -> str:
        flat = method_section(rules_record(), pairs, question_file=False)
        [found] = re.findall(r"The test level is [^<]*</li>", flat)
        return found

    # An edition too small for any decision tests no pair: the rule then names no number.
    assert level(0) == level(None)
    assert "(0)" not in level(0) and level(0).endswith("that are tested in the same set.</li>")
    assert level(3).endswith("tested in the same set (3 for the questions of the guide).</li>")


def test_each_rule_of_the_method_stands_once_and_in_its_order(states: dict[str, _State]) -> None:
    everything = states["every test"].report
    assert isinstance(everything.suggestion, SuggestionReport)
    assert isinstance(everything.pictures, PictureReport)
    assert isinstance(everything.graphs, GraphReport)
    seen = set()
    for name, told in _method_states(everything).items():
        for question_file in (False, True):
            found = method_rules(rules_record(), 3, question_file=question_file, **told)  # type: ignore[arg-type]
            shown = site_module._in_groups(found.groups)
            flat = method_section(rules_record(), 3, question_file=question_file, **told)
            rules = re.findall(r"<li>.*?</li>", flat.partition("<h2>What this guide")[0])
            assert re.findall(r"<li>.*?</li>", shown) == rules, name
            assert len(set(rules)) == len(rules), name
            tree = _tree(shown)
            headings = [node.text for node in tree.children if node.tag == "h3"]
            seen |= set(headings)
            # The names keep their order, none comes twice, and each has rules under it.
            assert headings == [group for group in GROUPS if group in headings], name
            kinds = [node.tag for node in tree.children]
            start = ["ul"] if question_file else []
            assert kinds == [*start, *["h3", "ul"] * len(headings)], name
            assert all(node.all("li") for node in tree.children if node.tag == "ul"), name
            assert ("Harder questions" in headings) == ("harder" in told), name
            for part, group, start_of in (
                ("units", "Physics and chemistry", "The physics and chemistry questions are"),
                ("geometry", "Geometry", "The geometry questions are"),
                (
                    "statistics",
                    "Probability and statistics",
                    "The probability and statistics questions are",
                ),
            ):
                assert (group in headings) == (part in told), name
                if part in told:
                    [rules_of] = [
                        after for before, after in pairwise(tree.children) if before.text == group
                    ]
                    [rule] = rules_of.all("li")
                    assert rule.text.startswith(start_of), name
            assert ("Models marked Subscription" in headings) == ("plan" in told), name
    assert seen == set(GROUPS)


def test_the_rules_stand_under_the_name_of_their_group(
    built: dict[tuple[str, str], tuple[str, _Node]],
) -> None:
    _, tree = built["every test", "method/index.html"]
    [brief] = [part for part in tree.all("section", "part") if part.attrs.get("id") == "brief"]
    [body] = brief.all("div", "part-body")
    first = {
        heading.text: [rule.text for rule in rules.all("li")]
        for heading, rules in zip(body.children[::2], body.children[1::2], strict=True)
    }
    starts = {
        "The check": ("The questions are generated", "A model\u2019s final answer is read"),
        "Warnings and leading groups": (
            "A warning is given when",
            "The leading group of a subject is",
            "No decision is made on fewer",
        ),
        "Runs and efforts": ("Every question is put to a model once",),
        "Harder questions": ("The harder questions are",),
        "Physics and chemistry": ("The physics and chemistry questions are",),
        "Geometry": ("The geometry questions are",),
        "Probability and statistics": ("The probability and statistics questions are",),
        "Second edition": ("The second edition holds",),
        "Wrong-suggestion test": ("The wrong-suggestion test", "A model took", "A warning of this"),
        "Picture test": ("The picture test", "The program draws", "A warning of this test"),
        "Graph test": ("The graph test", "The program makes", "A warning of this test"),
        "Intervals": ("The intervals are 95% Wilson intervals.",),
    }
    assert list(first) == list(starts)
    for group, words in starts.items():
        assert len(first[group]) == len(words), group
        assert all(map(str.startswith, first[group], words)), group
    # Without the set, no rule and no group of the page is about it.
    _, tree = built["no test", "method/index.html"]
    [brief] = [part for part in tree.all("section", "part") if part.attrs.get("id") == "brief"]
    assert "Geometry" not in [heading.text for heading in brief.all("h3")]
    assert "eometry" not in brief.text
    assert "Probability and statistics" not in [heading.text for heading in brief.all("h3")]
    assert "robability and statistics" not in brief.text


def test_a_day_with_several_changes_is_marked_after_its_first(
    states: dict[str, _State], monkeypatch: pytest.MonkeyPatch
) -> None:
    days = ["2026-12-25", "2026-12-25", "2026-12-24", "2026-12-23", "2026-12-23", "2026-12-23"]
    listed = [Change(day, "pages", "", f"Note {n}.") for n, day in enumerate(days)]
    for found in (listed, site_module.changes()):
        monkeypatch.setattr(site_module, "changes", lambda found=found: found)
        tree = _tree(states["no test"].pages()["method/index.html"])
        [log] = tree.all("ul", "log")
        assert [item.all("time")[0].attrs["datetime"] for item in log.children] == [
            change.day for change in found
        ]
        assert ["same-day" in item.classes for item in log.children] == [
            n > 0 and change.day == found[n - 1].day for n, change in enumerate(found)
        ]


def test_a_list_of_past_questions_has_one_row_for_each_day(states: dict[str, _State]) -> None:
    state = states["every test"]
    assert state.daily is not None and state.daily.question is not None
    first = replace(state.daily.question, id="demo/algebra/determinant/000", subject="algebra")
    first = replace(first, template="determinant")
    second = replace(first, id="demo/algebra/determinant/001")
    questions: dict[str, DailyQuestion] = {
        first.id: replace(first, day="2027-01-01"),
        second.id: replace(second, day="2026-12-09"),
    }
    shown = (("2027-01-01", first.id), ("2026-12-31", first.id), ("2026-12-09", second.id))
    pages = replace(
        state, daily=replace(state.daily, question=None, shown=shown, questions=questions)
    ).pages()
    for path, root in (
        ("questions/index.html", "../"),
        ("questions/demo/algebra/index.html", "../../../"),
        ("questions/demo/algebra/determinant/index.html", "../../../../"),
    ):
        tree = _tree(pages[path])
        parts = tree.all("section", "part")
        assert [part.all("h2")[0].text for part in parts] == ["January 2027", "December 2026"]
        rows = [row for part in parts for row in part.all("ul", "diary")[0].children]
        assert [row.all("time")[0].attrs["datetime"] for row in rows] == [day for day, _ in shown]
        assert [row.all("time")[0].text for row in rows] == [
            "1 January 2027",
            "31 December 2026",
            "9 December 2026",
        ]
        assert [row.all("span", "day")[0].text for row in rows] == ["1", "31", "9"]
        assert [row.all("a")[0].attrs["href"] for row in rows] == [
            f"{root}questions/{key}/" for _, key in shown
        ]
        assert [row.all("span", "qid")[0].text for row in rows] == [key for _, key in shown]
    # On the page of the subject the months are headings within the part.
    _, months = pages["subjects/algebra/index.html"].split("<h2>Past questions of the day</h2>")
    assert re.findall(r"<h3>(.*?)</h3>", months) == ["January 2027", "December 2026"]


def test_a_subject_has_its_table_beside_its_title_and_one_main_action(
    built: dict[tuple[str, str], tuple[str, _Node]],
) -> None:
    for (state, path), (_, tree) in built.items():
        if _kind(path) != "subject":
            continue
        [band] = tree.all("header", "band")
        [board] = band.all("section", "board")
        assert len(board.all("table", "card-one")) == 1, (state, path)
        assert len(band.all("svg", "hero-art")) == 1, (state, path)
        practice = path.replace("index.html", "practice/index.html")
        assert len(band.all("p", "go")) == ((state, practice) in built), (state, path)
        # The key to the marks follows the band, once.
        [content] = tree.all("main")
        assert content.children[0].classes == ["legend", "notes"], (state, path)
        assert len(tree.all("ul", "legend")) == 1, (state, path)
        # The other subjects are listed, each once, and not the subject itself.
        [others] = [part for part in tree.all("section") if part.attrs.get("id") == "others"]
        listed = [link.attrs["href"] for link in others.all("a")]
        assert f"../../{path.removesuffix('index.html')}" not in listed, (state, path)
        count = sum(_kind(other) == "subject" for name, other in built if name == state)
        assert len(set(listed)) == len(listed) == count - 1, (state, path)
