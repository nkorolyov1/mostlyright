"""The page that asks readers for questions, the links to it, and the form that it leads to."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from html import escape
from html.parser import HTMLParser
from itertools import pairwise
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from mostlyright.cli import main
from mostlyright.daily import Daily, build_daily
from mostlyright.edition import load_edition
from mostlyright.page import Site, banner, render_page
from mostlyright.report import Report, collect, read_parts, utc_day
from mostlyright.site import (
    READERS_RULES,
    READERS_SHOW,
    READERS_STEPS,
    render_site,
)

ROOT = Path(__file__).resolve().parents[2]
#: The address of a form with a sign that an attribute has to escape.
FORM = "https://example.org/new?template=question.yml&labels=reader-question"
CODE = "https://example.org/code"
SITE = Site("https://example.org/guide/", counts_visits=True)
WITH = replace(SITE, question_link=FORM)
READERS = '<a href="../readers/">Readers’ questions</a>'
PARAGRAPH = (
    '<p class="by-subject">You can send in a question of your own with its right answer: '
    f"{READERS}.</p>"
)
PAGE, USE, QUESTIONS = "readers/index.html", "use/index.html", "questions/index.html"
METHOD = "method/index.html"
#: The list of changes on the page Method is the guide's own history, the same in every build:
#: its note on the new page names it, also where the page itself is not written.
NOTE = "A new page, Readers’ questions, says"
VOID = {"br", "hr", "input", "meta", "link", "wbr"}


@dataclass
class _Read(HTMLParser):
    """The ids, the levels of the headings and the links of a page whose elements all close."""

    page: str
    ids: list[str] = field(default_factory=list)
    levels: list[int] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    open: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        super().__init__()
        self.feed(self.page)
        self.close()
        assert self.open == []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = dict(attrs)
        if given.get("id"):
            self.ids.append(str(given["id"]))
        if re.fullmatch(r"h[1-6]", tag):
            self.levels.append(int(tag[1]))
        if tag == "a":
            self.links.append(str(given["href"]))
        if tag not in VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """An element that closes itself opens nothing."""

    def handle_endtag(self, tag: str) -> None:
        assert self.open.pop() == tag, self.getpos()


@dataclass(frozen=True)
class _State:
    report: Report
    daily: Daily | None

    def pages(self, site: Site, code_link: str | None = CODE) -> dict[str, str]:
        return render_site(self.report, self.daily, site=site, code_link=code_link, logs=True)


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("logs")
    arguments = ["simulate", "--out", str(folder), "--edition", "demo", "--profiles", "careless"]
    assert main(arguments) == 0
    return folder / "logs"


def _day(logs: Path) -> str:
    first = date.fromisoformat(utc_day(read_parts(logs)[0][0].created))
    return (first + timedelta(days=1)).isoformat()


@pytest.fixture(scope="module")
def states(logs: Path) -> dict[str, _State]:
    """The report with questions of the day, before the first one, and without them."""
    report = collect(logs, edition="demo")
    daily = build_daily(read_parts(logs)[0], report, today=_day(logs), edition=load_edition("demo"))
    assert daily.question is not None
    unasked = replace(daily, question=None, shown=(), questions={}, practice=())
    return {
        "questions of the day": _State(report, daily),
        "no wrong answer yet": _State(report, unasked),
        "no question of the day": _State(report, None),
        "one subject": _State(replace(report, subjects=report.subjects[:1]), None),
    }


def _write(logs: Path, out: Path, *extra: str) -> dict[str, bytes]:
    """Write the guide and return its files by their path."""
    arguments = ["report", str(logs), "--out", str(out), "--today", _day(logs), "--every-day"]
    address = ["--address", str(SITE.address)]
    assert main([*arguments, "--code-link", CODE, *address, *extra]) == 0
    return {
        path.relative_to(out).as_posix(): path.read_bytes()
        for path in out.rglob("*")
        if path.is_file()
    }


def _part(page: str, title: str) -> str:
    """Return the part of a page under a heading."""
    found = re.findall(r'<section class="part">.*?</section>', page, re.DOTALL)
    [part] = [part for part in found if re.search(rf"<h2[^>]*>{title}</h2>", part)]
    return part


def test_the_option_adds_a_page_and_changes_two(logs: Path, tmp_path: Path) -> None:
    before = _write(logs, tmp_path / "without")
    after = _write(logs, tmp_path / "with", "--question-link", FORM)
    assert set(after) - set(before) == {PAGE} and set(before) <= set(after)
    # The main page and what programs read of the results stay as they are.
    assert {path for path in before if before[path] != after[path]} == {
        USE,
        QUESTIONS,
        "sitemap.xml",
    }
    listed = after["sitemap.xml"].decode()
    assert listed.count(f"<loc>{SITE.address}readers/</loc>") == 1
    for path, content in before.items():
        told = content.replace(NOTE.encode(), b"") if path == METHOD else content
        for words in (b"readers/", "Readers’ questions".encode(), b"question.yml"):
            assert words not in told, (path, words)


def test_the_option_writes_the_pages_and_wants_a_whole_address(logs: Path, tmp_path: Path) -> None:
    arguments = ["report", str(logs), "--out", str(tmp_path / "site")]
    assert main([*arguments, "--question-link", FORM]) == 0
    assert (tmp_path / "site" / PAGE).is_file() and (tmp_path / "site" / USE).is_file()
    for bad in ("http://example.org/new", "https://example.org/new#top", "https://example.org/a b"):
        with pytest.raises(SystemExit):
            main([*arguments, "--question-link", bad])


def test_without_the_option_nothing_names_the_page(states: dict[str, _State]) -> None:
    for name, state in states.items():
        pages = state.pages(SITE)
        assert PAGE not in pages, name
        for path, page in pages.items():
            told = page.replace(NOTE, "") if path == METHOD else page
            assert "readers/" not in told and "Readers’ questions" not in told, (name, path)
        assert "The guide cannot check a question of your own: it measures" in pages[USE], name
        assert "Your own exercises" not in pages[USE], name
        # The two pages that change differ by what the option adds, and no other page does.
        after = state.pages(WITH)
        assert {path for path in pages if pages[path] != after[path]} == {USE, QUESTIONS}, name


def test_the_page_asks_for_questions_and_leads_to_the_form(states: dict[str, _State]) -> None:
    for name, state in states.items():
        page = state.pages(WITH)[PAGE]
        assert "<title>Mostly Right: Readers’ questions</title>" in page, name
        assert '<body class="guide inner k-questions">' in page, name
        assert f'<link rel="canonical" href="{SITE.address}readers/">' in page, name
        lead = (
            "Teachers and students can send in a course question with its right answer. If it can "
            "be checked by computation, every AI model of the guide is asked it, and a page shows "
            "what each of them answered."
        )
        assert f'<meta name="description" content="{lead}">' in page, name
        # The band: the way back, the title, the lead, the link to the form, the state.
        assert (
            '<div class="wrap"><nav class="trail" aria-label="Breadcrumb"><ol>'
            '<li><a href="../questions/">Questions</a></li></ol></nav>'
            f'<h1>Readers’ questions</h1><p class="lead">{lead}</p>'
            f'<p class="go"><a href="{escape(FORM, quote=True)}">Send in a question</a> with its '
            "right answer. It takes a few minutes and needs an account at GitHub.</p>"
            '<p class="so-far">No question has been added here yet: yours can be among the first.</p>'
            "</div></header>"
        ) in page, name
        assert "&amp;labels=" in page and FORM not in page, name
        # The page belongs to the part Questions of the menu, and to no other.
        assert page.count("aria-current=") == 1, name
        assert '<a href="../questions/" aria-current="true">Questions</a>' in page, name
        parts = {
            "How it works": ("ol", "steps", READERS_STEPS),
            "What can be sent": ("ul", "rules", READERS_RULES),
            "What these questions show": (
                "ul",
                "rules",
                [text.replace("{minimum}", "100") for text in READERS_SHOW],
            ),
        }
        assert re.findall(r"<h2>(.*?)</h2>", page) == list(parts), name
        for title, (tag, css, items) in parts.items():
            shown = "".join(f"<li>{item}</li>" for item in items)
            assert len(items) == 4
            assert f'<{tag} class="{css}">{shown}</{tag}>' in _part(page, title), (name, title)


def test_the_list_of_questions_leads_to_the_page(states: dict[str, _State]) -> None:
    for name, state in states.items():
        page = state.pages(WITH)[QUESTIONS]
        assert page.count(PARAGRAPH) == 1, name
        assert f"{PARAGRAPH}</div></header>" in page, name
        by_subject = re.search(r'<p class="by-subject">By subject: .*?</p>', page)
        # It follows the links to the subjects, or the lead while there is none.
        assert (by_subject is not None) == (name == "questions of the day"), name
        before = by_subject.group() if by_subject else "can go on a worksheet.</p>"
        assert f"{before}{PARAGRAPH}" in page, name


@pytest.mark.parametrize("code_link", [CODE, None])
def test_how_to_use_it_says_how_to_send_a_question(
    states: dict[str, _State], code_link: str | None
) -> None:
    for name, state in states.items():
        page = state.pages(WITH, code_link)[USE]
        own = _part(page, "Your own question")
        assert (
            "<p>The guide cannot check a question of your own on the spot: it measures the models "
            "on questions whose right answers are known. What it measured can still help you.</p>"
        ) in own, name
        assert (
            "</ol><p>If you know the right answer to your question, you can send it in. If it can "
            "be checked by computation, every model of the guide is asked it, and a page shows "
            f"what each of them answered: {READERS}.</p></div>"
        ) in own, name
        if code_link is None:
            # The second way needs the address of the program: without it the part is absent.
            assert "Your own exercises" not in page and f"{own}</main>" in page, name
            assert "README" not in page, name
            continue
        # The new part is the last of the page, after the one on a single question.
        exercises = _part(page, "Your own exercises")
        assert f"{own}{exercises}</main>" in page, name
        assert (
            "<li>Send single questions in. Each one is public with its answer from the moment you "
            "send it. If it can be checked by computation, every model of the guide is asked it, "
            f"and its page shows each answer: {READERS}.</li>"
        ) in exercises, name
        assert (
            f'the models you choose. <a href="{CODE}#your-own-questions">The instructions are in '
            "the README of the program.</a></li></ul><p>Both ways need"
        ) in exercises, name
        assert exercises.count("<li>") == exercises.count("<a ") == 2, name


def test_the_number_of_questions_is_that_of_the_rules(states: dict[str, _State]) -> None:
    state = states["no question of the day"]
    for minimum in (100, 250):
        rules = {**state.report.rules, "minimum_questions": minimum}
        pages = replace(state, report=replace(state.report, rules=rules)).pages(WITH)
        words = f"needs at least {minimum} questions in a subject."
        assert _part(pages[PAGE], "What these questions show").count(words) == 1
        assert _part(pages[USE], "Your own exercises").count(words) == 1


def test_a_question_goes_to_the_companies_that_run_the_models(states: dict[str, _State]) -> None:
    # A model can be reached through a company that did not make it.
    form = (ROOT / ".github" / "ISSUE_TEMPLATE" / "question.yml").read_text(encoding="utf-8")
    page = states["questions of the day"].pages(WITH)[PAGE]
    for text in (form, page):
        plain = " ".join(text.split())
        assert "makers of" not in plain
        assert "companies that run the" in plain


def test_the_link_to_the_readme_leads_to_its_section() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert text.count("\n## Your own questions\n") == 1


def test_the_main_page_stays_as_it_is(states: dict[str, _State]) -> None:
    for name, state in states.items():
        shown = [
            render_page(state.report, daily=state.daily, code_link=CODE, site=site)
            for site in (SITE, WITH)
        ]
        assert shown[0] == shown[1], name


def test_the_page_says_that_results_are_simulated(states: dict[str, _State]) -> None:
    for name, state in states.items():
        for simulated in ("all", "some", "none"):
            report = replace(state.report, simulated=simulated)
            page = replace(state, report=report).pages(WITH)[PAGE]
            note = banner(report)
            assert bool(note) == (simulated != "none")
            assert page.count('class="simulated"') == bool(note), (name, simulated)
            assert f'{note}<header class="band' in page, (name, simulated)


def _missing(pages: dict[str, str], ids: dict[str, list[str]]) -> Iterator[tuple[str, str]]:
    """Yield the links between the pages that lead to no page or to no part of it."""
    for path in (PAGE, USE, QUESTIONS):
        for link in _Read(pages[path]).links:
            parts = urlsplit(link)
            if parts.scheme:
                continue
            folder = Path("/", path).parent
            target = Path(folder, parts.path).resolve() if parts.path else Path("/", path)
            found = target.relative_to("/")
            if not target.suffix:
                found /= "index.html"
            # The logs and the feed are written beside the pages, not by them.
            if found.suffix == ".html" and found.parts[0] != "logs":
                known = ids.get(found.as_posix())
                if known is None or (parts.fragment and parts.fragment not in known):
                    yield path, link


def test_the_pages_are_whole_and_their_links_lead_somewhere(states: dict[str, _State]) -> None:
    for name, state in states.items():
        pages = state.pages(WITH)
        pages["index.html"] = render_page(state.report, daily=state.daily, site=WITH)
        ids = {path: _Read(page).ids for path, page in pages.items()}
        for path in (PAGE, USE, QUESTIONS):
            read = _Read(pages[path])
            assert [found for found, count in Counter(read.ids).items() if count > 1] == [], path
            assert read.levels[0] == 1 and read.levels.count(1) == 1, (name, path)
            assert all(after <= before + 1 for before, after in pairwise(read.levels)), path
            assert READERS in pages[path] or path == PAGE, (name, path)
        assert list(_missing(pages, ids)) == [], name


def test_the_form_asks_for_what_the_page_says() -> None:
    text = (ROOT / ".github" / "ISSUE_TEMPLATE" / "question.yml").read_text(encoding="utf-8")
    # It is the form itself, not the draft that it was made from.
    assert "DRAFT" not in text.upper()
    assert re.findall(r"^name: (.*)$", text, re.MULTILINE) == ["Send in a question"]
    assert re.findall(r"^labels: (.*)$", text, re.MULTILINE) == ['["reader-question"]']
    # Every field has an id of its own, and every element but the greeting is a field.
    fields = re.split(r"^  - type: ", text, flags=re.MULTILINE)[1:]
    ids = [re.findall(r"^    id: (.*)$", item, re.MULTILINE) for item in fields]
    assert ids[0] == [] and fields[0].startswith("markdown")
    names = [name for found in ids[1:] for name in found]
    assert names == [
        "subject",
        "question",
        "kind",
        "answer",
        "working",
        "role",
        "credit",
        "terms",
    ]
    by_name = dict(zip(names, fields[1:], strict=True))
    needed = {
        name
        for name, item in by_name.items()
        if re.search(r"^    validations:\n      required: true$", item, re.MULTILINE)
    }
    assert needed == {"subject", "question", "kind", "answer"}
    # The three confirmations are each required.
    terms = by_name["terms"]
    assert terms.startswith("checkboxes\n")
    options = re.split(r"^        - label: ", terms, flags=re.MULTILINE)[1:]
    assert len(options) == 3
    for option in options:
        assert re.search(r"^          required: true$", option, re.MULTILINE), option
    # The page names the subjects that the form offers.
    subjects = re.findall(r"^        - (.*)$", by_name["subject"], re.MULTILINE)
    assert len(subjects) == 6
    assert f"A question of {', '.join(subjects[:-1])} or {subjects[-1]}, as" in READERS_RULES[0]


def test_the_services_name_the_form() -> None:
    form = "https://github.com/nkorolyov1/mostlyright/issues/new?template="
    for name in ("mostlyright-run.service", "mostlyright-page.service"):
        text = (ROOT / "deploy" / name).read_text(encoding="utf-8")
        assert (
            f"    --report-link {form}mistake.yml \\\n    --question-link {form}question.yml \\\n"
        ) in text, name
