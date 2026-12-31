"""The pages on which a reader can browse all the questions, and the files of the editions."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, timedelta
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit

import pytest

from mostlyright import edition as edition_module
from mostlyright import fonts
from mostlyright.cli import main, write_report
from mostlyright.daily import TOPICS, Daily, PracticeQuestion, Reply, build_daily
from mostlyright.edition import (
    Edition,
    build_edition,
    load_edition,
    packaged_editions,
    packaged_file,
    read_edition,
    write_edition,
)
from mostlyright.inner_style import COPY_STYLE
from mostlyright.mathml import text_with_math
from mostlyright.page import (
    ANSWERS_SCRIPT,
    CHECK_SCRIPT,
    COPY_SCRIPT,
    Site,
    banner,
    edition_address,
    list_address,
    practice_address,
    practice_anchor,
    render_page,
    upper_first,
)
from mostlyright.question_file import read_question_file
from mostlyright.questions import (
    GEOMETRY_GENERATOR_VERSION,
    HARDER_GENERATOR_VERSION,
    STATISTICS_GENERATOR_VERSION,
    UNITS_GENERATOR_VERSION,
)
from mostlyright.report import (
    GRAPH_TASK_NAME,
    PICTURE_TASK_NAME,
    TASK_NAME,
    Part,
    ReadersReport,
    Report,
    collect,
    editions,
    read_parts,
    utc_day,
)
from mostlyright.site import render_site

from .copy_page import clicks

NODE = shutil.which("node")
ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "question-file.toml"
EDITIONS = ROOT / "src" / "mostlyright" / "editions"
FORM = "https://example.org/new?template=question"
SITE = Site("https://example.org/guide/")
LISTS = "questions/all/index.html"
KINDS = {"r": "correct", "w": "incorrect", "d": "declined"}
#: What each set is called on the overview, and its anchor there.
PARTS = {
    "": ("guide", "The questions of the guide"),
    "harder": ("harder", "Harder questions"),
    "units": ("units", "Physics and chemistry"),
    "geometry": ("geometry", "Geometry"),
    "statistics": ("statistics", "Probability and statistics"),
    "second": ("second", "Second edition"),
}


@pytest.fixture(scope="module")
def given() -> dict[str, Edition]:
    """A small edition for each part of the report."""
    return {
        "": load_edition("demo"),
        "harder": build_edition("harder-small", per_template=2, generator=HARDER_GENERATOR_VERSION),
        "units": build_edition("units-small", per_template=1, generator=UNITS_GENERATOR_VERSION),
        "geometry": build_edition(
            "geometry-small", per_template=1, salt="tests", generator=GEOMETRY_GENERATOR_VERSION
        ),
        "statistics": build_edition(
            "statistics-small", per_template=1, salt="tests", generator=STATISTICS_GENERATOR_VERSION
        ),
        "second": build_edition("demo-second", per_template=2, salt="another draw"),
    }


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory, given: dict[str, Edition]) -> Path:
    """One simulated model that has answered every question of every set."""
    folder = tmp_path_factory.mktemp("logs")
    arguments = ["simulate", "--out", str(folder), "--edition", "demo", "--profiles", "careless"]
    for name, edition in given.items():
        if name:
            path = folder / f"{name}.jsonl"
            write_edition(edition, path)
            arguments += [f"--{name}", str(path)]
    assert main([*arguments, "--picture-test", "--graph-test"]) == 0
    return folder / "logs"


def _day(logs: Path) -> str:
    """Return the day after the first run."""
    first = utc_day(read_parts(logs)[0][0].created)
    return (date.fromisoformat(first) + timedelta(days=1)).isoformat()


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory, logs: Path, given: dict[str, Edition]) -> Path:
    """The site of these logs, as the program writes it."""
    out = tmp_path_factory.mktemp("written")
    others = {name: edition for name, edition in given.items() if name}
    done = write_report(
        logs, out, "demo", None, today=_day(logs), site=replace(SITE, question_link=FORM), **others
    )
    assert done == 0
    return out


@dataclass(frozen=True)
class _State:
    report: Report
    daily: Daily | None

    def pages(self, site: Site = SITE, **options: object) -> dict[str, str]:
        return render_site(self.report, self.daily, site=site, **options)


@pytest.fixture(scope="module")
def state(logs: Path, given: dict[str, Edition]) -> _State:
    """The report of these logs with everything at hand."""
    parts = read_parts(logs)[0]
    digests = {name: edition.sha256 for name, edition in given.items() if name}
    report = collect(logs, edition="demo", **digests)
    daily = build_daily(
        parts,
        report,
        today=_day(logs),
        edition=given[""],
        picture_parts=read_parts(logs, PICTURE_TASK_NAME)[0],
        graph_parts=read_parts(logs, GRAPH_TASK_NAME)[0],
        **{f"{name}_edition": edition for name, edition in given.items() if name},
    )
    return _State(report, daily)


def _answered(state: _State, part: str, *answers: str) -> _State:
    """Return a state in which a set has only these questions of algebra, answered like this.

    Each text is one question, with a letter of `KINDS` for each reply to it.
    """
    assert state.daily is not None
    questions = [item for item in state.daily.all_questions[part] if item.subject == "algebra"]
    found = tuple(
        replace(
            question,
            replies=tuple(Reply(f"a/{n}", KINDS[kind], "2", "") for n, kind in enumerate(kinds)),
        )
        for question, kinds in zip(questions, answers, strict=False)
    )
    assert len(found) == len(answers)
    daily = replace(state.daily, all_questions={**state.daily.all_questions, part: found})
    report = getattr(state.report, part) if part else state.report
    subjects = [
        {**subject, "questions": len(found)}
        for subject in report.subjects
        if subject["key"] == "algebra"
    ]
    report = replace(report, subjects=subjects)
    if part:
        return _State(replace(state.report, **{part: report}), daily)
    practice = tuple(question for question in found if question.replies)
    # The questions of the day so far can be of subjects that this state has not.
    daily = replace(daily, practice=practice, question=None, shown=(), questions={})
    return _State(report, daily)


def _one(pattern: str, page: str) -> str:
    [found] = re.findall(pattern, page, re.DOTALL)
    return str(found)


def _so_far(page: str) -> str:
    return unescape(_one(r'<p class="so-far">(.*?)</p>', page))


def _items(page: str) -> dict[str, str]:
    """Return the questions of a list page by their ids, in their order."""
    return dict(
        re.findall(
            r'<li id="([^"]+)"[^>]*>(<div class="exercise">.*?)(?=<li id="|</ol>)', page, re.S
        )
    )


class _Page(HTMLParser):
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


def _crawl(out: Path) -> dict[str, _Page]:
    """Follow every link inside a written site: each leads to a file and an id that exist."""
    pages = {
        path.resolve(): _Page(path.read_text(encoding="utf-8")) for path in out.rglob("*.html")
    }
    reached = {out.resolve() / "index.html"}
    for path, page in pages.items():
        assert [name for name, count in Counter(page.ids).items() if count > 1] == [], path
        for link in page.links:
            parts = urlsplit(link)
            if parts.scheme:
                continue
            target = path if not parts.path else (path.parent / unquote(parts.path)).resolve()
            target = target / "index.html" if target.is_dir() else target
            assert target.is_file() and target.is_relative_to(out.resolve()), (path, link)
            if target != path:
                reached.add(target)
            if parts.fragment:
                assert unquote(parts.fragment) in pages[target].ids, (path, link)
    # No page is written that no other page leads to.
    assert set(pages) <= reached
    return {path.relative_to(out.resolve()).as_posix(): page for path, page in pages.items()}


def _write(state: _State, out: Path, **options: object) -> None:
    """Write the pages around the main page, with a main page that leads to the subjects."""
    pages = state.pages(**options)
    ids = "".join(f'<i id="{name}"></i>' for name in ("today", "pictures", "graphs", "harder"))
    links = "".join(
        f'<a href="{path}">x</a>'
        for path in pages
        if path.startswith(("subjects/", "pictures/", "graphs/")) and "/practice/" not in path
    )
    pages["index.html"] = f"{ids}{links}"
    for name in ("report.json", "report.md", "feed.xml", *fonts.files()):
        pages[name] = ""
    for path, text in pages.items():
        (out / path).parent.mkdir(parents=True, exist_ok=True)
        (out / path).write_text(text, encoding="utf-8")


# The data.


def test_every_question_of_each_edition_at_hand_comes_with_its_answers(
    state: _State, given: dict[str, Edition], logs: Path
) -> None:
    daily = state.daily
    assert daily is not None
    assert list(daily.all_questions) == [
        "",
        "harder",
        "units",
        "geometry",
        "statistics",
        "second",
    ]
    for name, edition in given.items():
        found = daily.all_questions[name]
        assert [(item.id, item.level, item.prompt) for item in found] == [
            (item.id, item.level, item.prompt) for item in edition.questions
        ]
        assert all(len(item.replies) == 1 for item in found)
    # The questions to practise are those of the guide and of the sets with subjects of their own.
    assert daily.practice == tuple(
        item
        for name in ("", "units", "geometry", "statistics")
        for item in daily.all_questions[name]
    )
    # An edition that is not the one of the report is not used; nor is one that is not given.
    other = build_edition("demo-second", per_template=2, salt="a third draw")
    wrong = build_daily(
        read_parts(logs)[0],
        state.report,
        today=_day(logs),
        edition=given["second"],
        second_edition=other,
        harder_edition=given["harder"],
    )
    assert list(wrong.all_questions) == ["harder"]
    assert wrong.practice == ()


def test_a_question_that_no_model_has_answered_is_there_without_a_reply(
    logs: Path, given: dict[str, Edition]
) -> None:
    parts = read_parts(logs)[0]
    mine = [part for part in parts if part.condition.edition == "demo"]
    asked = [replace(part, scored={}) for part in mine]
    for part, whole in zip(asked, mine, strict=True):
        part.scored = {key: found for key, found in whole.scored.items() if "/algebra/" in key}
    report = collect(logs, edition="demo", parts=(asked, []))
    daily = build_daily(asked, report, today=_day(logs), edition=given[""])
    found = daily.all_questions[""]
    assert len(found) == 120
    assert {item.subject for item in found if item.replies} == {"algebra"}
    assert daily.practice == tuple(item for item in found if item.replies)
    assert len(daily.practice) == 20
    # A subject that nobody has begun has its list, and no practice page to lead to.
    pages = render_site(report, daily, site=SITE)
    page = pages["questions/all/demo/integral_calc/index.html"]
    assert _so_far(page) == "No AI model has answered any of them yet."
    assert "Practise" not in page
    assert "subjects/integral_calc/practice/index.html" not in pages
    overview = pages[LISTS]
    assert overview.count('<td class="quiet" data-label="Practice">\u2013</td>') == 5
    assert overview.count('data-label="Practice"><a href="../../subjects/algebra/practice/">') == 1


# The whole site.


def test_every_link_of_the_site_leads_to_something_that_is_written(site: Path) -> None:
    pages = _crawl(site)
    lists = [path for path in pages if path.startswith("questions/all/")]
    # The overview, and one page for each subject of each set.
    assert len(lists) == 1 + 6 + 6 + 2 + 2 + 2 + 6
    # Every one of them is in the list for search engines, and no file of an edition is.
    listed = (site / "sitemap.xml").read_text(encoding="utf-8")
    for path in lists:
        assert f"<loc>{SITE.address}{path.removesuffix('index.html')}</loc>" in listed
    assert "jsonl" not in listed


def test_the_links_hold_in_every_state(state: _State, tmp_path: Path) -> None:
    daily, report = state.daily, state.report
    assert daily is not None
    every = daily.all_questions
    states = {
        "all": state,
        "readers": state,
        "no daily": _State(report, None),
        "nothing at hand": _State(report, replace(daily, all_questions={}, practice=())),
        "guide only": _State(
            replace(report, harder=None, second=None, units=None, geometry=None, statistics=None),
            replace(daily, all_questions={"": every[""]}),
        ),
        "others only": _State(
            report,
            replace(daily, practice=(), all_questions={k: v for k, v in every.items() if k}),
        ),
        "one question": _answered(state, "", ""),
        "harder in part": _answered(state, "harder", "r", "", "w"),
        "second unasked": _answered(state, "second", "", ""),
    }
    for name, found in states.items():
        address = replace(SITE, question_link=FORM) if name == "readers" else SITE
        _write(found, tmp_path / name, site=address)
        _crawl(tmp_path / name)


# The overview.


def test_the_overview_counts_the_questions_of_every_set(
    site: Path, given: dict[str, Edition]
) -> None:
    page = (site / LISTS).read_text(encoding="utf-8")
    assert "<h1>All the questions</h1>" in page
    assert (
        '<ol><li><a href="../../">Results</a></li><li><a href="../../questions/">Questions</a>'
        "</li></ol>"
    ) in page
    assert (
        '<p class="lead">Every question that the models of this guide are asked, by set, subject '
        "and type. Open a subject to read its questions, each with its right answer.</p>"
    ) in page
    sections = re.findall(
        r'<section class="part" id="([^"]+)"><div class="part-head"><h2>([^<]+)</h2>(.*?)</section>',
        page,
        re.DOTALL,
    )
    assert [(name, title) for name, title, _ in sections] == [
        *PARTS.values(),
        ("more", "More questions"),
    ]
    assert re.findall(r'<li><a href="#([^"]+)">([^<]+)</a></li>', page) == [
        *PARTS.values(),
        ("more", "More questions"),
    ]
    for (part, edition), (_, _, body) in zip(given.items(), sections, strict=False):
        subjects = edition.by_subject()
        total = len(edition.questions)
        which = "Edition" if part else "The main set, edition"
        assert (
            f"<p>{which} {edition.name}: {total} questions in {len(subjects)} subjects.</p>"
        ) in body
        rows = re.findall(r"<tr><th scope=\"row\">(.*?)</tr>", body)
        assert len(rows) == len(subjects)
        counts = [int(_one(r'data-label="Questions">(\d+)</td>', row)) for row in rows]
        assert counts == [len(found) for found in subjects.values()] and sum(counts) == total
        for row, (key, found) in zip(rows, subjects.items(), strict=True):
            types = Counter(question.template for question in found)
            address = f"../../questions/all/{edition.name}/{key}/"
            assert row.startswith(f'<a href="{address}">')
            assert re.findall(r'<li><a href="([^"]+)">([^<]+)</a></li>', row) == [
                (f"{address}#{template}", f"{upper_first(TOPICS[template])} ({count})")
                for template, count in types.items()
            ]
            assert f'<a href="../../{practice_address(key, part)}">Practise<span' in row
    assert sections[-1][2] == (
        '</div><div class="part-body">'
        '<p>There are also <a href="../../pictures/">120 pictures</a> and '
        '<a href="../../graphs/">120 graphs</a> to practise with.</p>'
        '<p>On the page <a href="../../readers/">Readers’ questions</a> you can send in a '
        "question of your own.</p></div>"
    )


def test_the_overview_names_only_what_the_site_has(state: _State) -> None:
    daily, report = state.daily, state.report
    assert daily is not None

    def more(pictures: int, graphs: int, link: str | None = None) -> str:
        shown = replace(daily, pictures=daily.pictures[:pictures], graphs=daily.graphs[:graphs])
        page = render_site(report, shown, site=replace(SITE, question_link=link))[LISTS]
        found = re.search(r'<section class="part" id="more">.*?</section>', page)
        assert (found is not None) == ('<a href="#more">' in page)
        return re.sub(r"<[^>]+>", "", found.group(0)) if found else ""

    assert not more(0, 0)
    assert more(1, 0) == "More questionsThere is also 1 picture to practise with."
    assert more(0, 2) == "More questionsThere are also 2 graphs to practise with."
    assert more(0, 0, FORM) == (
        "More questionsOn the page Readers’ questions you can send in a question of your own."
    )
    # With questions of readers, the page lists them, whether or not it asks for more.
    sent = replace(report, readers=ReadersReport(batches=[], questions=[], runs=[]))
    for link in (None, FORM):
        page = render_site(sent, daily, site=replace(SITE, question_link=link))[LISTS]
        assert (
            '<p>The page <a href="../../readers/">Readers’ questions</a> lists the questions that '
            "readers have sent in.</p></div></section>"
        ) in page
    # A set whose edition is not at hand has no part, and the words do not say "every".
    some = {part: found for part, found in daily.all_questions.items() if part != "harder"}
    pages = render_site(report, replace(daily, all_questions=some), site=SITE)
    assert 'id="harder"' not in pages[LISTS]
    assert "Questions that the models of this guide are asked, by set, subject and" in pages[LISTS]
    assert "Every question that" not in pages[LISTS]
    assert (
        '<p class="so-far">Questions of the guide, by set, subject and type: '
        '<a href="all/">All the questions</a>.</p>'
    ) in pages["questions/index.html"]
    assert (
        '<li><a href="../questions/all/">All the questions</a> lists questions by set, subject '
        "and type, each with its right answer. A button at each question copies it for a "
        "worksheet, with a line that names its source.</li>"
    ) in pages["use/index.html"]
    # The main page says the same under its list of subjects.
    main_page = render_page(report, daily=replace(daily, all_questions=some), site=SITE)
    assert (
        '</ul><p class="pick-all"><a href="questions/all/">All the questions</a> lists questions '
        "by set, subject and type, each with its right answer.</p></nav>"
    ) in main_page


def test_one_question_in_one_subject_is_counted_as_one(state: _State) -> None:
    one = _answered(state, "", "")
    page = one.pages()[LISTS]
    assert "<p>The main set, edition demo: 1 question in 1 subject.</p>" in page
    assert "Determinants (1)</a>" in page
    # A guide with one set of questions has no main one.
    assert one.daily is not None
    asked = {"": one.daily.all_questions[""]}
    alone = replace(one, daily=replace(one.daily, all_questions=asked)).pages()[LISTS]
    assert "<p>Edition demo: 1 question in 1 subject.</p>" in alone


# The list pages.


@pytest.mark.parametrize(
    ("part", "title", "lead"),
    [
        ("", "All questions in Algebra", "The 20 questions of this subject, as"),
        (
            "harder",
            "All harder questions in Algebra",
            "The 10 harder questions of this subject, as",
        ),
        (
            "second",
            "All questions in Algebra, second edition",
            "The 8 questions of this subject in the second edition, as",
        ),
    ],
)
def test_a_list_page_shows_every_question_of_its_subject_by_type(
    state: _State, given: dict[str, Edition], part: str, title: str, lead: str
) -> None:
    edition = given[part]
    page = state.pages()[f"questions/all/{edition.name}/algebra/index.html"]
    root = "../../../../"
    assert f"<h1>{title}</h1>" in page and f"<title>Mostly Right: {title}</title>" in page
    assert (
        f'<ol><li><a href="{root}">Results</a></li><li><a href="{root}questions/">Questions</a>'
        f'</li><li><a href="{root}questions/all/">All the questions</a></li></ol>'
    ) in page
    assert (
        f'<p class="lead">{lead} the models are asked them, by type. The right answer to each is '
        "behind a click.</p>"
    ) in page
    assert f'<p class="meta">Edition {edition.name}. Latest answers ' in page
    assert f'<a href="{root}method/">Method version ' in page
    practice = f"{root}{practice_address('algebra', part)}"
    assert (
        f'<a class="button button-main" href="{practice}">Practise them one at a time</a>'
    ) in page
    # The types in the order of the edition, on the bar and as parts with ordered lists.
    asked = edition.by_subject()["algebra"]
    types = Counter(question.template for question in asked)
    named = [(name, f"{upper_first(TOPICS[name])} ({count})") for name, count in types.items()]
    assert re.findall(r'<li><a href="#([^"]+)">([^<]+)</a></li>', page) == named
    assert (
        re.findall(r'<section class="part" id="([^"]+)"><div class="part-head"><h2>([^<]+)', page)
        == named
    )
    assert page.count('<ol class="listed">') == len(types)
    items = _items(page)
    assert list(items) == [practice_anchor(question.id) for question in asked]
    for question, item in zip(asked, items.values(), strict=True):
        assert item.startswith(
            f'<div class="exercise"><p>{text_with_math(question.prompt)}</p></div>'
            f'<p class="practice-note">Level {question.level}. The one AI model that has '
        )
        assert item.count("<details") == 1 and "<table" not in item
        assert (
            '<details class="reveal" data-answer><summary>The right answer</summary>'
            '<div class="reveal-body"><p class="right">The right answer is '
        ) in item
        assert "computed in two independent ways that agree.</p></div></details>" in item
        assert f'<a href="{practice}#{practice_anchor(question.id)}">Practise it</a>' in item


def test_the_sets_with_subjects_of_their_own_have_list_pages(state: _State) -> None:
    pages = state.pages()
    for folder, name, count in (
        ("units-small/physics", "Physics", 10),
        ("geometry-small/solid_geometry", "Solid geometry", 6),
        ("statistics-small/probability", "Probability", 12),
        ("statistics-small/statistics", "Statistics", 12),
    ):
        page = pages[f"questions/all/{folder}/index.html"]
        assert f"<h1>All questions in {name}</h1>" in page
        assert f"The {count} questions of this subject, as the models" in page
        # One question of each type and so one level in all: it is not named.
        assert len(_items(page)) == count and ">Level " not in page


STATES = [
    (("", "", ""), "No AI model has answered any of them yet."),
    (("",), "No AI model has answered it yet."),
    (
        ("r", "", ""),
        "1 of them has been answered by at least one AI model so far; it was not answered wrongly.",
    ),
    (
        ("rw", "", ""),
        "1 of them has been answered by at least one AI model so far, wrongly by at least one.",
    ),
    (
        ("r", "d", ""),
        "2 of them have been answered by at least one AI model so far; none of them was answered "
        "wrongly.",
    ),
    (
        ("r", "w", ""),
        "2 of them have been answered by at least one AI model so far, 1 of them wrongly by at "
        "least one.",
    ),
    (
        ("ww", "rw", "r", ""),
        "3 of them have been answered by at least one AI model so far, 2 of them wrongly by at "
        "least one.",
    ),
    (
        ("r", "rd"),
        "Each of them has been answered by at least one AI model; none of them was answered "
        "wrongly.",
    ),
    (
        ("r", "rw"),
        "Each of them has been answered by at least one AI model, 1 of them wrongly by at least "
        "one.",
    ),
    (
        ("w", "rw"),
        "Each of them has been answered by at least one AI model, 2 of them wrongly by at least "
        "one.",
    ),
    (("r",), "It has been answered by at least one AI model; it was not answered wrongly."),
    (("w",), "It has been answered by at least one AI model, wrongly by at least one."),
]


@pytest.mark.parametrize(("answers", "words"), STATES)
def test_a_list_page_says_how_many_questions_are_answered(
    state: _State, answers: tuple[str, ...], words: str
) -> None:
    for part, edition in (("", "demo"), ("harder", "harder-small"), ("second", "demo-second")):
        page = _answered(state, part, *answers).pages()[
            f"questions/all/{edition}/algebra/index.html"
        ]
        assert _so_far(page) == words
        items = list(_items(page).values())
        assert len(items) == len(answers)
        for item, kinds in zip(items, answers, strict=True):
            assert ("No AI model has answered it yet.</p>" in item) == (not kinds)
            assert ("Practise it</a>" in item) == bool(kinds)
        # The way to the practice page says how many of the questions are there.
        ready, count = sum(map(bool, answers)), len(answers)
        found = re.findall(r'<a class="button button-main" href="[^"]+">([^<]+)</a>', page)
        if not ready:
            assert found == []
        elif ready == count:
            assert found == ["Practise it" if count == 1 else "Practise them one at a time"]
        elif ready == 1:
            assert found == ["Practise the question answered so far"]
        else:
            assert found == [f"Practise the {ready} questions answered so far, one at a time"]


def test_a_list_of_one_question_speaks_of_one(state: _State) -> None:
    for part, edition, words in (
        ("", "demo", "question of this subject"),
        ("harder", "harder-small", "harder question of this subject"),
        ("second", "demo-second", "question of this subject in the second edition"),
    ):
        pages = _answered(state, part, "r").pages()
        page = pages[f"questions/all/{edition}/algebra/index.html"]
        assert (
            f'<p class="lead">The one {words}, as the models are asked it. The right answer to it '
            "is behind a click.</p>"
        ) in page
        link = f'<a href="../../questions/all/{edition}/algebra/">The one {words}</a>'
        assert link in pages["subjects/algebra/index.html"]


def test_a_level_is_named_only_when_the_subject_has_several(state: _State) -> None:
    daily = state.daily
    assert daily is not None

    def shown_page(*given_levels: int) -> str:
        found = _answered(state, "", *["r"] * len(given_levels))
        assert found.daily is not None
        questions = tuple(
            replace(question, level=level)
            for question, level in zip(found.daily.all_questions[""], given_levels, strict=True)
        )
        shown = replace(found.daily, all_questions={"": questions})
        return render_site(replace(found.report, harder=None), shown, site=SITE)[
            "questions/all/demo/algebra/index.html"
        ]

    def levels(*given_levels: int) -> list[str]:
        page = shown_page(*given_levels)
        return re.findall(r'<p class="practice-note">(?:Level (\d+)\. )?The', page)

    def note(*given_levels: int) -> list[str]:
        return re.findall(r"The levels, .*? on students\.", shown_page(*given_levels))

    assert levels(1, 3) == ["1", "3"]
    assert levels(2, 2) == ["", ""]
    assert levels(0, 1) == ["", "1"]
    assert levels(0, 0) == ["", ""]
    # What the levels are is said once, where they tell questions apart.
    assert note(3, 1, 2) == [
        "The levels, from 1 to 3, are the author\u2019s ordering by difficulty. They have not been "
        "tested on students."
    ]
    assert note(2, 2) == note(0, 1) == note(0, 0) == []


def test_a_question_of_the_day_leads_to_its_own_page(state: _State) -> None:
    daily, pages = state.daily, state.pages()
    assert daily is not None and daily.questions
    linked = {
        key
        for path, page in pages.items()
        if path.startswith("questions/all/")
        for key in re.findall(r'<a href="../../../../questions/([^"]+)/">Its own page</a>', page)
    }
    assert linked == set(daily.questions)
    for key in linked:
        assert f"questions/{key}/index.html" in pages


def test_the_text_of_a_question_is_escaped(state: _State) -> None:
    found = _answered(state, "", "r")
    assert found.daily is not None
    [question] = found.daily.all_questions[""]
    odd = replace(question, prompt='Is <b>1</b> & "2"?', answer="<i>", answer_latex="")
    shown = replace(found.daily, all_questions={"": (odd,)}, practice=(odd,))
    page = render_site(found.report, shown, site=SITE)["questions/all/demo/algebra/index.html"]
    assert "<b>1</b>" not in page and "&lt;b&gt;1&lt;/b&gt; &amp;" in page
    assert "The right answer is <code>&lt;i&gt;</code>, computed" in page


#: A page with the button and two answers, as far as the script looks at it.
_BUTTON = """
const button = { hidden: true, textContent: "Show all the answers", on: {},
  addEventListener(type, heard) { this.on[type] = heard; } };
const answers = [{ open: false }, { open: true }];
global.document = {
  querySelector: (s) => (s === "button[data-answers]" ? button : null),
  querySelectorAll: (s) => (s === "details[data-answer]" ? answers : []),
};
const seen = [];
function look() { seen.push([button.hidden, button.textContent, answers.map((a) => a.open)]); }
look();
eval(process.argv[1]);
look();
button.on.click();
look();
button.on.click();
look();
process.stdout.write(JSON.stringify(seen));
"""


@pytest.mark.skipif(NODE is None, reason="Node is not installed")
def test_the_button_opens_every_answer_and_closes_them_again() -> None:
    done = subprocess.run(
        [str(NODE), "-e", _BUTTON, ANSWERS_SCRIPT],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    assert json.loads(done.stdout) == [
        [True, "Show all the answers", [False, True]],
        [False, "Show all the answers", [False, True]],
        [False, "Hide all the answers", [True, True]],
        [False, "Show all the answers", [False, False]],
    ]


def test_a_list_page_works_without_its_script(state: _State) -> None:
    button = '<button type="button" data-answers hidden>Show all the answers</button>'
    for path, page in state.pages().items():
        listed = path.startswith("questions/all/") and path != LISTS
        # The script stands on the list pages alone; without it the button stays hidden.
        assert page.count(button) == page.count(ANSWERS_SCRIPT) == listed, path
        if listed:
            assert CHECK_SCRIPT not in page, path
            # Every question and every answer is in the page itself, and none is hidden.
            assert re.findall(r"<[^>]* hidden[ >]", page.split("<script>")[0]) == [
                '<button type="button" data-answers hidden>'
            ], path
            assert page.count("<details") == len(_items(page)) > 0, path


# A copy of a question.


def _holds(page: str) -> list[str]:
    """Return the identifiers of the questions of a page that can be copied."""
    return [unescape(key) for key in re.findall(r' data-question="([^"]+)"', page)]


@pytest.mark.skipif(NODE is None, reason="Node is not installed")
@pytest.mark.parametrize("address", [SITE.address, None])
def test_a_copy_of_a_question_names_the_page_that_keeps_it(
    state: _State, address: str | None
) -> None:
    daily = state.daily
    assert daily is not None
    every = {question.id: question for found in daily.all_questions.values() for question in found}
    pages = state.pages(replace(SITE, address=address))
    copied: Counter[str] = Counter()
    for path, page in pages.items():
        # Without an address every line is alike: the pages of one subject are enough.
        if not _holds(page) or (address is None and "/algebra/" not in path):
            continue
        found = clicks(page)
        assert [click.question for click in found] == _holds(page), path
        for click in found:
            key = click.question
            assert click.copied is not None
            text, line = click.copied.rsplit("\n\n", 1)
            assert text == every[key].prompt, (path, key)
            if address is None:
                assert line == f"Question {key}, Mostly Right, CC BY 4.0", path
                continue
            # The address leads to the page of the question alone, or else to its place on the
            # page with all questions, wherever the button is.
            [place] = re.findall(
                rf"Question {re.escape(key)}, Mostly Right, {re.escape(address)}(\S+), CC BY 4.0",
                line,
            )
            folder, _, anchor = place.partition("#")
            assert folder.startswith("questions/all/") != (key in daily.questions), path
            there = pages[f"{folder}index.html"]
            assert key in _holds(there) and bool(anchor) == (key not in daily.questions), path
            if anchor:
                assert f'<li id="{anchor}" data-question="{key}"' in there, path
            copied[key] += 1
    # Each is on the page with all questions and on a practice page, and some on their own.
    if address:
        assert set(copied) == set(every)
        assert all(count == 2 + (key in daily.questions) for key, count in copied.items())


@pytest.mark.skipif(NODE is None, reason="Node is not installed")
def test_a_copy_without_a_page_of_all_questions_names_the_practice_page(state: _State) -> None:
    daily = state.daily
    assert daily is not None
    pages = _State(state.report, replace(daily, all_questions={})).pages()
    assert not any(path.startswith("questions/all/") for path in pages)
    copied: Counter[str] = Counter()
    for path, page in pages.items():
        folder = path.removesuffix("index.html")
        if not (_holds(page) and folder.endswith("/practice/")):
            continue
        for click in clicks(page):
            assert click.copied is not None
            place = f"{folder}#{practice_anchor(click.question)}"
            if click.question in daily.questions:
                place = f"questions/{click.question}/"
            assert click.copied.rsplit("\n\n", 1)[1] == (
                f"Question {click.question}, Mostly Right, {SITE.address}{place}, CC BY 4.0"
            )
            assert place.endswith("/") or f'id="{practice_anchor(click.question)}" data-q' in page
            copied[click.question] += 1
    assert set(copied) == {question.id for question in daily.practice}
    assert set(daily.questions) & set(copied) and set(copied.values()) == {1}


def _place(path: str) -> str:
    """Return what kind of page shows questions that can be copied, or an empty text."""
    folders = path.split("/")[:-1]
    if folders[:2] == ["questions", "all"]:
        return "list" if len(folders) > 2 else ""
    if folders[:1] == ["questions"]:
        return "question" if len(folders) == 5 else ""
    return "practice" if "practice" in folders else ""


def test_the_questions_of_the_guide_can_be_copied_and_carry_their_licence(state: _State) -> None:
    licence = '<a href="https://creativecommons.org/licenses/by/4.0/" rel="license noreferrer">'
    conditions = " name the source, link to the licence and say whether {} changed anything."
    named = f"under the {licence}licence CC BY 4.0</a>: you may reuse {{}} if you"
    one = f"The question is {named.format('it')}{conditions.format('you')}"
    several = f"The questions are {named.format('them')}{conditions.format('you')}"
    states = {
        "all": state,
        "one": _answered(state, "", "r"),
        "none answered": _answered(state, "", "", ""),
    }
    seen: set[tuple[str, bool]] = set()
    for name, found in states.items():
        for path, page in found.pages().items():
            count = len(_holds(page))
            assert bool(count) == bool(_place(path)), (name, path)
            if count:
                assert count == page.count('<div class="exercise">'), (name, path)
                seen.add((_place(path), count == 1))
            assert page.count(one) == (count == 1), (name, path)
            assert page.count(several) == (count > 1), (name, path)
            # The script of the button is where a button is, and so is its style.
            assert page.count(COPY_SCRIPT) == (count > 0 or "data-copy=" in page), (name, path)
            assert page.count(COPY_STYLE) == (count > 0), (name, path)
            # A reader without scripts sees no button that does nothing.
            assert "Copy the question" not in page.split("<script>")[0], (name, path)
        # The page "Data and logs" names the same licence and the same conditions.
        [page] = [page for path, page in found.pages().items() if path == "data/index.html"]
        assert f"published under the {licence}Creative Commons" in page
        assert f" if they{conditions.format('they')}" in page
    assert seen == {
        ("question", True),
        *((kind, alone) for kind in ("list", "practice") for alone in (True, False)),
    }


def test_the_new_pages_say_that_results_are_simulated(state: _State) -> None:
    for simulated in ("all", "some", "none"):
        report = replace(state.report, simulated=simulated)
        note = banner(report)
        assert bool(note) == (simulated != "none")
        for path, page in _State(report, state.daily).pages().items():
            if path.startswith("questions/all/") or "/practice/" in path:
                assert page.count('class="simulated"') == bool(note), path
                assert note in page, path


def test_an_edition_from_a_question_file_has_no_types(
    tmp_path: Path, given: dict[str, Edition]
) -> None:
    mine = read_question_file(EXAMPLE)
    path = tmp_path / "mine.jsonl"
    write_edition(mine, path)
    harder = tmp_path / "harder.jsonl"
    write_edition(given["harder"], harder)
    arguments = ["simulate", "--out", str(tmp_path), "--edition", str(path), "--harder"]
    assert main([*arguments, str(harder), "--profiles", "careless"]) == 0
    logs, out = tmp_path / "logs", tmp_path / "out"
    options = {"today": _day(logs), "site": SITE, "questions": mine}
    assert write_report(logs, out, mine.name, None, **options) == 0
    _crawl(out)

    def text(folder: str) -> str:
        return (out / folder / "index.html").read_text(encoding="utf-8")

    page = text(f"questions/all/{mine.name}/differential_calc")
    count = len(mine.by_subject()["differential_calc"])
    assert count > 1
    assert (
        f'<p class="lead">The {count} questions of this subject, as the models are asked them. The '
        "right answer to each is behind a click.</p>"
    ) in page
    assert (
        f'<section class="part" id="question_file"><div class="part-head"><h2>Questions ({count})'
        in (page)
    )
    assert page.count(", as the question file gives it.</p>") == count == len(_items(page))
    assert "independent ways" not in page and "Level " not in page and "The levels" not in page
    # Nor does the guide say of the answers of another author what is left out of them.
    assert "constant of integration" not in text(f"questions/all/{mine.name}/integral_calc")
    overview = text("questions/all")
    assert "Every question that the models of this guide are asked, by set and subject. Open" in (
        overview
    )
    assert overview.count('<td class="quiet" data-label="Types">\u2013</td>') == len(
        mine.by_subject()
    )
    assert "of the guide, by set and subject: <a" in text("questions")
    assert "lists every question by set and subject, with its right answer." in text("use")
    assert (
        '<p class="pick-all"><a href="questions/all/">All the questions</a> lists every question '
        "by set and subject, with its right answer.</p></nav>"
    ) in (out / "index.html").read_text(encoding="utf-8")
    assert (out / "editions" / f"{mine.name}.jsonl").read_bytes() == path.read_bytes()
    # The harder questions can have subjects that the file has not: they have no page of
    # results, and the trail of their practice pages leads past it.
    more = tmp_path / "more"
    options["harder"] = given["harder"]
    assert write_report(logs, more, mine.name, None, **options) == 0
    _crawl(more)
    missing = given["harder"].by_subject().keys() - mine.by_subject().keys()
    for key in missing:
        assert not (more / "subjects" / key / "index.html").exists()
        assert (more / "subjects" / key / "practice" / "harder" / "index.html").is_file()


# The practice pages.


@pytest.mark.parametrize(
    ("part", "title", "lead"),
    [
        ("", "Practice questions in Algebra", "The questions of this subject"),
        ("harder", "Harder practice questions in Algebra", "The harder questions of this subject"),
        (
            "second",
            "Practice questions in Algebra, second edition",
            "The questions of this subject in the second edition",
        ),
    ],
)
def test_the_harder_questions_and_the_second_edition_can_be_practised(
    state: _State, given: dict[str, Edition], part: str, title: str, lead: str
) -> None:
    path = f"subjects/algebra/practice/{f'{part}/' if part else ''}index.html"
    page = state.pages()[path]
    root = "../" * path.count("/")
    assert f"<h1>{title}</h1>" in page and f"<title>Mostly Right: {title}</title>" in page
    assert (
        f'<ol><li><a href="{root}">Results</a></li>'
        f'<li><a href="{root}subjects/algebra/">Algebra</a></li></ol>'
    ) in page
    assert (
        f'<p class="lead">{lead} that the AI models have answered so far, with the right answer '
        "to each and the final answer of every model. Solve a question, check your answer in the "
        "box under it, then go on to the next.</p>"
    ) in page
    assert f'<p class="meta">Edition {given[part].name}. Latest answers ' in page
    ids = re.findall(r'<article class="practice-item" id="([^"]+)"', page)
    asked = given[part].by_subject()["algebra"]
    assert sorted(ids) == sorted(practice_anchor(question.id) for question in asked)


def _going(state: _State, part: str) -> _State:
    """Return the state in which the run of a set still lacks an answer in algebra."""
    report = getattr(state.report, part) if part else state.report
    [questions] = [int(subject["questions"]) for subject in report.subjects]
    [model] = report.models
    found = replace(model.subjects["algebra"], scored=questions - 1, complete=False)
    report = replace(report, models=[replace(model, subjects={"algebra": found})])
    return replace(state, report=replace(state.report, **{part: report}) if part else report)


@pytest.mark.parametrize(
    ("answers", "words"),
    [
        (("r", ""), "1 question so far; no model has answered it wrongly. {more}"),
        (("w", ""), "1 question so far, answered wrongly by at least one model. {more}"),
        (("r", "d", ""), "2 questions so far; no model has answered any of them wrongly. {more}"),
        (
            ("r", "w", ""),
            "2 questions so far, 1 of them answered wrongly by at least one model. {more}",
        ),
        # Every question is there, and a second model is still to answer the last one.
        (("r", "d"), "All 2 {these} are here; no model has answered any of them wrongly."),
        (("w",), "The one {this} is here, answered wrongly by at least one model."),
        (("", ""), ""),
    ],
)
def test_a_practice_page_gets_more_questions_while_a_run_goes_on(
    state: _State, answers: tuple[str, ...], words: str
) -> None:
    more = "More are added as the models answer."
    _check_practice(state, answers, words, more=more, going=True)


@pytest.mark.parametrize(
    ("answers", "words"),
    [
        # Nobody answers the others any more: the runs have stopped, or their models have gone.
        (("r", ""), "1 of the 2 {these} is here; no model has answered it wrongly. {none}"),
        (
            ("w", "", ""),
            "1 of the 3 {these} is here, answered wrongly by at least one model. {none}",
        ),
        (
            ("r", "d", ""),
            "2 of the 3 {these} are here; no model has answered any of them wrongly. {none}",
        ),
        (
            ("r", "w", ""),
            "2 of the 3 {these} are here, 1 of them answered wrongly by at least one model. {none}",
        ),
        (("r", "d"), "All 2 {these} are here; no model has answered any of them wrongly."),
        (
            ("r", "w", "rw"),
            "All 3 {these} are here, 2 of them answered wrongly by at least one model.",
        ),
        (("r",), "The one {this} is here; no model has answered it wrongly."),
        (("w",), "The one {this} is here, answered wrongly by at least one model."),
        ((), ""),
        (("", ""), ""),
    ],
)
def test_a_practice_page_says_whether_every_question_is_there(
    state: _State, answers: tuple[str, ...], words: str
) -> None:
    # Another model can still be asked them, so the page speaks of the models asked so far.
    none = "No more are expected from the models asked so far."
    _check_practice(state, answers, words, none=none)


def _check_practice(
    state: _State, answers: tuple[str, ...], words: str, *, going: bool = False, **ends: str
) -> None:
    """Check the sentence of the practice pages of algebra, one for each set with such a page."""
    for part, kind, where in (
        ("", "question", ""),
        ("harder", "harder question", ""),
        ("second", "question", " in the second edition"),
    ):
        found = _answered(state, part, *answers)
        pages = (_going(found, part) if going else found).pages()
        path = f"{practice_address('algebra', part)}index.html"
        # A page exists when a model has answered at least one of its questions.
        assert (path in pages) == bool(words)
        if words:
            assert _so_far(pages[path]) == words.format(
                these=f"{kind}s of this subject{where}",
                this=f"{kind} of this subject{where}",
                **ends,
            )


def test_every_page_has_the_time_of_the_latest_answers_of_its_own_set(
    logs: Path, given: dict[str, Edition]
) -> None:
    parts = read_parts(logs)[0]
    sets = {edition.sha256: (edition.name, 10 + n) for n, edition in enumerate(given.values())}
    for part in parts:
        hour = sets[part.condition.edition_sha256][1]
        part.completed = f"2026-12-29T{hour}:15:00+00:00"
    others = {name: edition for name, edition in given.items() if name}
    digests = {name: edition.sha256 for name, edition in others.items()}
    report = collect(logs, edition="demo", parts=(parts, []), **digests)
    daily = build_daily(
        parts,
        report,
        today="2026-12-30",
        edition=given[""],
        **{f"{name}_edition": edition for name, edition in others.items()},
    )
    pages = render_site(report, daily, site=SITE)
    told: dict[str, set[str]] = {}
    for path, page in pages.items():
        for edition, when in re.findall(r"Edition (\S+)\. Latest answers (.*?) UTC\.", page):
            end = f"29 December 2026 at {dict(sets.values())[edition]}:15"
            assert when == f"in this set: {end}", path
            told.setdefault(edition, set()).add(path.split("/", 1)[0])
    # The pages of the subjects and of their practice questions, and the lists of all questions.
    assert told == {edition.name: {"subjects", "questions"} for edition in given.values()}
    main_page = render_page(report, daily=daily, site=SITE)
    # The main page has tables of other sets under the first one.
    assert re.findall(r"Latest answers (.*?) UTC\.", main_page) == [
        "in the first table: 29 December 2026 at 10:15"
    ]


ALONE = "This page speaks only of the answers that are counted: the logs hold others{}."


@pytest.mark.parametrize(
    ("change", "told"),
    [
        # The answers of an earlier version of the method, and those of an earlier run of the
        # model with other settings, are in the logs, and no page counts them.
        ({"version": "0.1"}, True),
        ({"settings": {"temperature": 0.5}}, True),
        # A log without a scored answer hides nothing, and nor does one of another edition.
        ({"version": "0.1", "scored": {}}, False),
        ({"edition": "f" * 64}, False),
    ],
)
def test_a_page_says_when_the_logs_hold_answers_to_its_questions_that_are_not_counted(
    logs: Path, given: dict[str, Edition], change: dict[str, object], told: bool
) -> None:
    def earlier(part: Part) -> Part:
        """Return a log like this one, made before it."""
        condition = replace(
            part.condition,
            method_version=change.get("version", part.condition.method_version),
            edition_sha256=change.get("edition", part.condition.edition_sha256),
        )
        found = replace(part, log_file=f"old-{part.log_file}", condition=condition)
        found.began -= 1000
        found.settings = {**part.settings, **change.get("settings", {})}
        found.scored = change.get("scored", part.scored)
        return found

    tasks = [read_parts(logs, name)[0] for name in (TASK_NAME, PICTURE_TASK_NAME, GRAPH_TASK_NAME)]
    # The main task: only the harder questions have such a log.
    harder = given["harder"].sha256
    first = next(part for part in tasks[0] if part.condition.edition_sha256 == harder)
    main_logs = [earlier(first), *tasks[0]]
    pictures, graphs = ([earlier(parts[0]), *parts] for parts in tasks[1:])
    digests = {name: edition.sha256 for name, edition in given.items() if name}
    report = collect(logs, edition="demo", parts=(main_logs, []), **digests)
    daily = build_daily(
        main_logs,
        report,
        today=_day(logs),
        edition=given[""],
        picture_parts=pictures,
        graph_parts=graphs,
        **{f"{name}_edition": edition for name, edition in given.items() if name},
    )
    assert daily.left_out == ({harder, "pictures", "graphs"} if told else set())
    pages = {
        path: " ".join(unescape(re.sub(r"<[^>]+>", "", page)).split())
        for path, page in render_site(report, daily, site=SITE).items()
    }
    theirs = {path for path in pages if re.search(r"/practice/harder/|/harder-small/", path)}
    assert len(theirs) == 12
    # A page of a subject has the table of the harder questions under that of the guide.
    subjects = {f"subjects/{subject['key']}/index.html" for subject in report.harder.subjects}
    assert len(subjects) == 6
    assert len([path for path in pages if re.fullmatch(r"subjects/\w+/index\.html", path)]) == 12
    tests = {"pictures/index.html", "graphs/index.html"}
    for whose, those in (("set", theirs), ("test", tests), ("", subjects)):
        words = ALONE.format(f" to questions of this {whose}" if whose else "")
        found = {path for path, text in pages.items() if words in text}
        assert found == (those if told else set())


def test_a_subject_page_leads_to_its_lists_and_practice_pages(state: _State) -> None:
    page = state.pages()["subjects/algebra/index.html"]
    assert (
        '<p class="listed-link"><a href="../../questions/all/demo/algebra/">All 20 questions of '
        "this subject</a></p>"
    ) in page
    harder = page.split('id="harder"', 1)[1].split("</section>", 1)[0]
    assert (
        '<p><a href="../../subjects/algebra/practice/harder/">Practise with the 10 harder '
        'questions answered so far</a>.</p><p><a href="../../questions/all/harder-small/algebra/">'
        "All 10 harder questions of this subject</a>.</p>"
    ) in harder
    second = page.split('id="second"', 1)[1].split("</section>", 1)[0]
    assert (
        '<p><a href="../../subjects/algebra/practice/second/">Practise with the 8 questions '
        'answered so far</a>.</p><p><a href="../../questions/all/demo-second/algebra/">All 8 '
        "questions of this subject in the second edition</a>.</p>"
    ) in second
    physics = state.pages()["subjects/physics/index.html"]
    assert (
        '<a href="../../questions/all/units-small/physics/">All 10 questions of this subject</a>'
    ) in physics
    one = _answered(state, "harder", "r", "").pages()["subjects/algebra/index.html"]
    assert "Practise with the harder question answered so far</a>." in one


def test_a_page_with_answers_says_once_what_command_line_after_a_name_means(
    state: _State,
) -> None:
    [model] = {result.model for result in state.report.models}
    note = "(command line) after a name: the guide asked the model through"

    def pages(**label: str) -> dict[str, str]:
        labels = {model: label}
        others = {name: replace(other, labels=labels) for name, other in editions(state.report)}
        return _State(replace(state.report, labels=labels, **others), state.daily).pages()

    found = pages(name="Model A (command line)", cost="plan")
    kinds: Counter[str] = Counter()
    for path, page in found.items():
        kind = "practice" if "/practice/" in path else path.split("/")[0]
        if kind in {"subjects", "practice", "questions", "pictures", "graphs"}:
            named = "Model A (command line)" in page
            assert page.count(note) == named, path
            kinds[kind] += named
    # Two of the sets are practised apart from the first one, in the same six subjects.
    assert (kinds["subjects"], kinds["practice"]) == (12, 24)
    assert kinds["questions"] and kinds["pictures"] == kinds["graphs"] == 1
    # On the page of one question the line follows the answers, where the names are.
    [one, *_] = [page for page in found.values() if 'aria-label="The question"' in page]
    assert f'</div></details><p class="today-turns">{note}' in one
    # A name without these words needs no line.
    for cost in ("plan", "free"):
        assert not any(note in page for page in pages(name="Model A", cost=cost).values())


# The files, and the pages that lead to all this.


def test_the_files_of_the_editions_are_beside_the_page(
    site: Path, given: dict[str, Edition]
) -> None:
    files = sorted(path.name for path in (site / "editions").iterdir())
    assert files == sorted(f"{edition.name}.jsonl" for edition in given.values())
    for edition in given.values():
        assert read_edition(site / "editions" / f"{edition.name}.jsonl") == edition
    # A packaged edition keeps its own file.
    assert (site / "editions" / "demo.jsonl").read_bytes() == (EDITIONS / "demo.jsonl").read_bytes()
    page = (site / "data" / "index.html").read_text(encoding="utf-8")
    for part, edition in given.items():
        exactly = "" if part else ", identifies the questions and their answers exactly"
        assert (
            f"{edition.sha256}</code>{exactly}. "
            f'<a href="../editions/{edition.name}.jsonl">Its file</a> has one question on a line, '
            f'with its right answer; <a href="../questions/all/#{PARTS[part][0]}">browse the '
            "questions</a>.</p>"
        ) in page
    tiles = re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", page)
    assert [name for name, _ in tiles][1:4] == [
        '<a href="../report.md">report.md</a>',
        '<a href="#questions">The questions</a>',
        '<a href="../feed.xml">feed.xml</a>',
    ]
    assert tiles[2][1] == (
        "The questions of each edition with their right answers, one file for each."
    )
    # The page Cite names the editions, too, but has no word on their files.
    assert "Its file" not in (site / "cite" / "index.html").read_text(encoding="utf-8")


def test_the_file_of_a_packaged_edition_is_the_packaged_file(
    logs: Path, given: dict[str, Edition], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in packaged_editions():
        assert packaged_file(load_edition(name)) == (EDITIONS / f"{name}.jsonl").read_bytes()
    # Another edition of the same name, and an edition that is not packaged, have none.
    assert packaged_file(replace(load_edition("demo"), sha256="0" * 64)) is None
    assert packaged_file(given["harder"]) is None
    assert packaged_file(replace(load_edition("demo"), name="../demo")) is None
    # The first line of an edition file names the SymPy version that made it.  With another
    # version installed, the file of a packaged edition is still its own, and an edition
    # that the program writes itself names the version in use.
    monkeypatch.setattr(edition_module, "sympy", SimpleNamespace(__version__="0.0.0"))
    out = tmp_path / "site"
    options = {"today": _day(logs), "harder": given["harder"], "site": SITE}
    assert write_report(logs, out, "demo", None, **options) == 0
    assert (out / "editions" / "demo.jsonl").read_bytes() == (EDITIONS / "demo.jsonl").read_bytes()
    made = out / "editions" / "harder-small.jsonl"
    assert json.loads(made.read_text(encoding="utf-8").splitlines()[0])["sympy_version"] == "0.0.0"
    assert read_edition(made) == given["harder"]


def test_the_page_data_names_only_the_files_that_are_written(state: _State) -> None:
    def data(shown: _State, *files: str) -> str:
        return shown.pages(edition_files=files)["data/index.html"]

    none = data(state)
    assert "Its file" not in none and ">The questions</a></dt>" not in none
    some = data(state, "harder")
    assert some.count("Its file</a>") == 1 and "../editions/harder-small.jsonl" in some
    assert "<dd>Questions with their answers, one file for each edition.</dd>" in some
    # Without the pages of all the questions, the sentence on the file ends before them.
    alone = data(_State(state.report, None), *PARTS)
    assert alone.count("has one question on a line, with its right answer.</p>") == len(PARTS)
    assert "browse the questions" not in alone


def test_only_the_editions_of_the_report_get_a_file(
    logs: Path, given: dict[str, Edition], tmp_path: Path
) -> None:
    # Another edition than the logs name is not used, and without the site there are no files.
    options = {"today": _day(logs), "harder": given["harder"]}
    assert write_report(logs, tmp_path / "plain", "demo", None, **options) == 0
    assert not (tmp_path / "plain" / "editions").exists()
    out = tmp_path / "site"
    options |= {"site": SITE, "questions": given["second"]}
    assert write_report(logs, out, "demo", None, **options) == 0
    assert [path.name for path in (out / "editions").iterdir()] == ["harder-small.jsonl"]
    _crawl(out)
    assert not (out / "questions" / "all" / "demo").exists()
    assert (out / "questions" / "all" / "harder-small" / "algebra" / "index.html").is_file()


def test_the_other_pages_lead_to_all_the_questions(site: Path) -> None:
    archive = (site / "questions" / "index.html").read_text(encoding="utf-8")
    assert (
        "so a link to it can go on a worksheet.</p>"
        '<p class="so-far">Every question of the guide, by set, subject and type: '
        '<a href="all/">All the questions</a>.</p>'
    ) in archive
    use = (site / "use" / "index.html").read_text(encoding="utf-8")
    teacher = use.split("<h2>If you are a teacher</h2>", 1)[1].split("</section>", 1)[0]
    assert (
        '<li><a href="../questions/all/">All the questions</a> lists every question by set, '
        "subject and type, with its right answer. A button at each question copies it for a "
        "worksheet, with a line that names its source.</li>"
    ) in teacher
    main_page = (site / "index.html").read_text(encoding="utf-8")
    assert (
        '</ul><p class="pick-all"><a href="questions/all/">All the questions</a> lists every '
        "question by set, subject and type, with its right answer.</p></nav>"
    ) in main_page
    assert main_page.count('class="pick-all"') == 1


def test_the_main_page_leads_there_only_among_its_pages(state: _State) -> None:
    # One page alone has no pages around it, and so nothing to lead to.
    alone = render_page(state.report, daily=state.daily)
    assert 'class="pick-all"' not in alone and "questions/all/" not in alone
    # Among its pages it has the sentence exactly when the page with all the questions is written.
    daily = state.daily
    assert daily is not None
    harder_only = {part: found for part, found in daily.all_questions.items() if part == "harder"}
    for shown in (
        daily,
        None,
        replace(daily, all_questions={}),
        replace(daily, all_questions=harder_only),
    ):
        main_page = render_page(state.report, daily=shown, site=SITE)
        written = LISTS in _State(state.report, shown).pages()
        assert (
            main_page.count('class="pick-all"')
            == main_page.count('href="questions/all/"')
            == written
        )


def test_without_an_edition_at_hand_nothing_names_these_pages(state: _State) -> None:
    daily = state.daily
    assert daily is not None
    for shown in (None, replace(daily, all_questions={})):
        main_page = render_page(state.report, daily=shown, site=SITE)
        assert 'class="pick-all"' not in main_page and "questions/all/" not in main_page
        for path, page in _State(state.report, shown).pages().items():
            assert not path.startswith("questions/all/"), path
            assert "practice/harder" not in path and "practice/second" not in path, path
            # The list of changes on the page Method tells what the guide's own site gained
            # on a day, in words alone: it is no part of what this report shows.
            told = re.sub(r'<ul class="log">.*?</ul>', "", page, flags=re.DOTALL)
            assert told != page or path != "method/index.html", path
            for words in ("questions/all/", 'href="all/"', "All the questions", "editions/"):
                assert words not in told, (path, words)
            assert 'class="listed' not in page and "data-answer" not in page.split("<body")[1], path


def test_a_name_that_cannot_be_a_folder_gives_no_address(state: _State) -> None:
    assert list_address("demo", "algebra") == "questions/all/demo/algebra/"
    assert list_address("../x", "algebra") is None and list_address("demo", "a b") is None
    assert edition_address("demo") == "editions/demo.jsonl"
    assert edition_address("a/b") is None and edition_address("..") is None
    # Two editions of one name would share their pages: the first has them.
    daily, second = state.daily, state.report.second
    assert daily is not None and second is not None
    named = replace(second, condition=replace(second.condition, edition="demo"))
    pages = render_site(replace(state.report, second=named), daily, site=SITE)
    assert 'id="second"' not in pages[LISTS]
    assert "<h1>All questions in Algebra</h1>" in pages["questions/all/demo/algebra/index.html"]


def test_a_practice_question_has_no_level_unless_it_is_given_one() -> None:
    question = PracticeQuestion("a/b/c/0", "b", "c", "1 + 1?", "2", "", ())
    assert question.level == 0 and not question.wrong
