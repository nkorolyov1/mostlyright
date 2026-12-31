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

from mostlyright import site as site_module
from mostlyright.cli import main
from mostlyright.daily import Daily, build_daily
from mostlyright.edition import load_edition
from mostlyright.page import Site, banner, render_page, verify_line
from mostlyright.readers import load_batches
from mostlyright.report import ReadersAnswer, Report, collect, read_parts, utc_day
from mostlyright.site import (
    READERS_RULES,
    READERS_SHOW,
    READERS_STEPS,
    READERS_WITHDRAWING,
    render_site,
)

from .test_readers import ENTRY, FIRST, REASON, SECOND, ask, withdraw, write_batch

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
LISTS = "questions/all/index.html"
METHOD = "method/index.html"
#: The list of changes on the page Method is the guide's own history, the same in every build:
#: its notes on the new page name it, also where the page itself is not written.
NOTE = "A new page, Readers’ questions, says"
WITHDRAWAL_NOTE = "The page Readers’ questions now says how a question is withdrawn."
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


def test_the_option_adds_a_page_and_changes_three(logs: Path, tmp_path: Path) -> None:
    before = _write(logs, tmp_path / "without")
    after = _write(logs, tmp_path / "with", "--question-link", FORM)
    assert set(after) - set(before) == {PAGE} and set(before) <= set(after)
    # The main page and what programs read of the results stay as they are.
    assert {path for path in before if before[path] != after[path]} == {
        USE,
        QUESTIONS,
        LISTS,
        "sitemap.xml",
    }
    listed = after["sitemap.xml"].decode()
    assert listed.count(f"<loc>{SITE.address}readers/</loc>") == 1
    for path, content in before.items():
        told = content
        for note in (NOTE, WITHDRAWAL_NOTE) if path == METHOD else ():
            told = told.replace(note.encode(), b"")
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
            told = page
            for note in (NOTE, WITHDRAWAL_NOTE) if path == METHOD else ():
                told = told.replace(note, "")
            assert "readers/" not in told and "Readers’ questions" not in told, (name, path)
        own = "The guide does not ask the models a question of your own: it measures them"
        assert own in pages[USE] and "cannot check a question" not in pages[USE], name
        assert "Your own exercises" not in pages[USE], name
        # The pages that change differ by what the option adds, and no other page does.  The one
        # with all the questions is there only with the edition.
        after = state.pages(WITH)
        changed = {USE, QUESTIONS} | ({LISTS} & set(pages))
        assert (LISTS in pages) == (state.daily is not None), name
        assert {path for path in pages if pages[path] != after[path]} == changed, name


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
            "Withdrawing a question": ("ul", "rules", READERS_WITHDRAWING),
            "What these questions show": (
                "ul",
                "rules",
                [text.replace("{minimum}", "100") for text in READERS_SHOW],
            ),
        }
        assert re.findall(r"<h2>(.*?)</h2>", page) == list(parts), name
        for title, (tag, css, items) in parts.items():
            shown = "".join(f"<li>{item}</li>" for item in items)
            assert len(items) == (3 if title == "Withdrawing a question" else 4)
            assert f'<{tag} class="{css}">{shown}</{tag}>' in _part(page, title), (name, title)


def test_the_list_of_questions_leads_to_the_page(states: dict[str, _State]) -> None:
    for name, state in states.items():
        page = state.pages(WITH)[QUESTIONS]
        assert page.count(PARAGRAPH) == 1, name
        assert f"{PARAGRAPH}</div></header>" in page, name
        by_subject = re.search(r'<p class="by-subject">By subject: .*?</p>', page)
        # It follows the links to the subjects; while there is none, the way to all the questions,
        # or the lead without the edition.
        assert (by_subject is not None) == (name == "questions of the day"), name
        every = 'type: <a href="all/">All the questions</a>.</p>'
        lead = every if state.daily is not None else "can go on a worksheet.</p>"
        before = by_subject.group() if by_subject else lead
        assert f"{before}{PARAGRAPH}" in page, name


@pytest.mark.parametrize("code_link", [CODE, None])
def test_how_to_use_it_says_how_to_send_a_question(
    states: dict[str, _State], code_link: str | None
) -> None:
    for name, state in states.items():
        page = state.pages(WITH, code_link)[USE]
        own = _part(page, "Your own question")
        assert (
            "<p>The guide does not ask the models a question of your own on the spot: it "
            "measures them on questions whose right answers are known. What it measured can "
            "still help you.</p>"
        ) in own, name
        # An answer that the reader has can be tested on the spot, on a page of its own.
        assert (
            f"</ol><p>{verify_line('../check/')}</p>"
            "<p>If you know the right answer to your question, you can send it in. If it can "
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


def _missing(
    pages: dict[str, str], ids: dict[str, list[str]], paths: tuple[str, ...]
) -> Iterator[tuple[str, str]]:
    """Yield the links between the pages that lead to no page or to no part of it."""
    for path in paths:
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
        assert list(_missing(pages, ids, (PAGE, USE, QUESTIONS))) == [], name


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


# --------------------------------------------------------------------------
# With questions that were sent in: invented ones, test data of `test_readers`
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Sent(_State):
    paths: tuple[Path, ...] = ()
    logs: Path = Path()


def _state(logs: Path, paths: tuple[Path, ...]) -> _Sent:
    report = collect(logs, edition="demo", readers=load_batches([str(path) for path in paths]))
    daily = build_daily(read_parts(logs)[0], report, today=_day(logs), edition=load_edition("demo"))
    return _Sent(report, daily, paths, logs)


@pytest.fixture(scope="module")
def sent(logs: Path, tmp_path_factory: pytest.TempPathFactory) -> dict[str, _Sent]:
    """The report with one batch and with two, unanswered, and answered by one run and by three."""
    folder = tmp_path_factory.mktemp("sent")
    first, second = write_batch(folder, FIRST), write_batch(folder, SECOND)

    def some(name: str, *asked: tuple[Path, str, dict[int, str]]) -> Path:
        found = folder / name
        found.mkdir()
        for log in logs.iterdir():
            (found / log.name).write_bytes(log.read_bytes())
        for path, model, replies in asked:
            ask(found, str(path), model, replies)
        return found

    wrong = {1: "pi/3", 2: "UNKNOWN", 4: "2x"}
    return {
        "nobody": _state(some("nobody"), (first,)),
        "one run": _state(some("one-run", (first, "mockllm/one", {})), (first,)),
        "three runs": _state(
            some(
                "three-runs",
                (first, "mockllm/one", {1: "<b>1</b>"}),
                (first, "mockllm/two", {}),
                (first, "mockllm/three", wrong),
            ),
            (first,),
        ),
        "two batches": _state(
            some(
                "two-batches",
                (first, "mockllm/one", {1: "pi/3"}),
                (second, "mockllm/one", {6: "1"}),
                (second, "mockllm/two", {}),
            ),
            (first, second),
        ),
    }


def _numbers(state: _Sent) -> list[int]:
    return list(range(1, 6 if len(state.paths) == 1 else 8))


def test_the_questions_have_a_list_and_a_page_each(sent: dict[str, _Sent]) -> None:
    so_far = {
        "nobody": "Five questions so far. No model has answered them yet.",
        "one run": "Five questions so far. None of the answers that are counted is wrong.",
        "three runs": "Five questions so far. Two of them have a counted answer that is wrong.",
        "two batches": "Seven questions so far. Two of them have a counted answer that is wrong.",
    }
    for name, state in sent.items():
        pages = state.pages(WITH)
        numbers = _numbers(state)
        assert sorted(path for path in pages if path.startswith("readers/")) == sorted([
            PAGE,
            *(f"readers/{number}/index.html" for number in numbers),
        ]), name
        page = pages[PAGE]
        assert f'<p class="so-far">{so_far[name]}</p>' in page, name
        assert '<p class="lead">Questions that teachers and students have sent in, each' in page
        assert "No question has been added here yet" not in page, name
        rows = re.findall(r"<li>(<span class=\"no\">.*?)</li>", page)
        assert [
            re.findall(r'<span class="day">(\d+)</span></span><a href="(\d+)/">', row)[0]
            for row in rows
        ] == [(str(number), str(number)) for number in numbers], name
        assert ">Integral calculus</a>" in rows[0] and "<math>" in rows[0], name
        assert all(('class="marks"' in row) == (name != "nobody") for row in rows), name
        titles = re.findall(r"<h2>(.*?)</h2>", page)
        counted = ["Right and wrong answers so far"] * (name != "nobody")
        asks = ["How it works", "What can be sent"]
        rest = ["Withdrawing a question", "What these questions show"]
        assert titles == ["The questions", *counted, *asks, *rest], name


def test_the_style_of_the_list_is_on_its_page_alone(sent: dict[str, _Sent]) -> None:
    state = sent["two batches"]
    assert [path for path, page in state.pages(WITH).items() if ".diary .no{" in page] == [PAGE]
    before = replace(state, report=replace(state.report, readers=None)).pages(WITH)
    assert not any(".diary .no{" in page for page in before.values())


def test_the_count_is_said_in_every_state(sent: dict[str, _Sent]) -> None:
    [first, *_] = sent["nobody"].report.readers.questions  # type: ignore[union-attr]
    nobody, right, wrong, declined = (
        replace(first, answers=[ReadersAnswer("m", "", outcome, "") for outcome in outcomes])
        for outcomes in ((), ("correct",), ("incorrect", "correct"), ("declined",))
    )
    # Answered under an earlier version of the method, whose logs are not used any more.
    earlier = replace(nobody, ever_answered=True)
    not_counted = "is counted under the present method version."
    for questions, words in (
        ([nobody], "One question so far. No model has answered it yet."),
        ([earlier], f"One question so far. No answer to it {not_counted}"),
        ([earlier, nobody], f"Two questions so far. No answer to them {not_counted}"),
        # The earlier answer may have been wrong: only what is counted is known not to be.
        ([earlier, right], "Two questions so far. The one answer that is counted is not wrong."),
        (
            [earlier, right, right],
            "Three questions so far. None of the answers that are counted is wrong.",
        ),
        (
            [earlier, wrong],
            "Two questions so far. One of them has a counted answer that is wrong.",
        ),
        ([nobody] * 12, "12 questions so far. No model has answered them yet."),
        ([right], "One question so far. The one answer that is counted is not wrong."),
        ([right, right], "Two questions so far. None of the answers that are counted is wrong."),
        ([declined, nobody], "Two questions so far. The one answer that is counted is not wrong."),
        ([wrong], "One question so far. It has a counted answer that is wrong."),
        ([wrong, right], "Two questions so far. One of them has a counted answer that is wrong."),
        (
            [wrong] * 11 + [nobody],
            "12 questions so far. 11 of them have a counted answer that is wrong.",
        ),
    ):
        assert site_module._readers_so_far(questions) == words


@pytest.mark.parametrize(
    ("again", "words"),
    [
        ({}, "None of the answers that are counted is wrong."),
        ({7: "1"}, "One of them has a counted answer that is wrong."),
        ({6: "1", 7: "1"}, "Two of them have a counted answer that is wrong."),
    ],
)
def test_the_list_denies_no_wrong_answer_of_an_earlier_method_version(
    logs: Path, tmp_path: Path, again: dict[int, str], words: str
) -> None:
    """The questions stay when the method changes, and the models are asked them again one by
    one: model two has answered question 6 wrongly, and only under the earlier version."""
    path, found = write_batch(tmp_path, SECOND), tmp_path / "logs"
    found.mkdir()
    for log in logs.iterdir():
        (found / log.name).write_bytes(log.read_bytes())
    ask(found, str(path), "mockllm/one", again)
    ask(found, str(path), "mockllm/two", {6: "1"})
    parts = read_parts(found)
    for part in parts[0]:
        if part.model == "mockllm/two":
            part.condition = replace(part.condition, method_version="0")
    report = collect(found, edition="demo", readers=load_batches([str(path)]), parts=parts)
    pages = _Sent(report, None).pages(WITH)
    assert f'<p class="so-far">Two questions so far. {words}</p>' in pages[PAGE]
    for name in (PAGE, "readers/6/index.html", "readers/7/index.html"):
        assert not re.search(r"[Nn]o (AI )?model has answered|by at least one", pages[name]), name


def test_the_table_counts_the_answers_of_every_run(sent: dict[str, _Sent]) -> None:
    part = _part(sent["three runs"].pages(WITH)[PAGE], "Right and wrong answers so far")
    assert "at least 100 questions in a subject.</p>" in part
    rows = [
        (name, *map(int, re.findall(r'class="num">(\d+)</td>', cells)))
        for name, cells in re.findall(r'<tr><th scope="row">(.*?)</th>(.*?)</tr>', part)
    ]
    assert rows == [
        ("mockllm/two", 5, 0, 0, 5),
        ("mockllm/one", 4, 0, 1, 5),
        ("mockllm/three", 2, 2, 1, 5),
    ]
    both = _part(sent["two batches"].pages(WITH)[PAGE], "Right and wrong answers so far")
    assert both.count('data-label="Questions" class="num">7<') == 1
    assert both.count('data-label="Questions" class="num">2<') == 1


def test_a_question_has_its_answers_behind_a_click(sent: dict[str, _Sent]) -> None:
    link = "https://example.org/new?template=mistake"
    site = replace(WITH, report_link=link)
    page = sent["three runs"].pages(site)["readers/1/index.html"]
    assert "<title>Mostly Right: Readers’ question 1</title>" in page
    assert '<body class="guide inner k-question">' in page
    assert f'<link rel="canonical" href="{SITE.address}readers/1/">' in page
    assert '<li><a href="../">Readers’ questions</a></li></ol></nav>' in page
    assert '<h1 class="day-title">Readers’ question 1</h1>' in page
    assert '<a href="../../questions/" aria-current="true">Questions</a>' in page
    assert "<p>Three answers from AI models. One is wrong.</p>" in page
    assert '<p class="today-try">Solve it yourself first.</p>' in page
    assert "The answers of models that answer this question later are added here; the" in page
    assert 'class="try" data-check="{&quot;kind&quot;:&quot;number&quot;' in page
    assert ", as its sender gave it; the guide computed it again.</p>" in page
    assert re.findall(r'<td class="o-(\w+)">', page) == ["correct", "invalid", "incorrect"]
    # What a model wrote is shown as text.
    assert "<b>1</b>" not in page
    assert '<p class="practice-link"><a class="button button-main" href="../../subjects/' in page
    assert "question=readers-0001%2Fintegral_calc%2Fquestion_file%2F001" in page
    declined = sent["three runs"].pages(site)["readers/2/index.html"]
    assert 'aria-label="2 right, 0 wrong, 1 declined or unreadable"' in declined
    assert '<p class="today-try">Solve it yourself first.</p>' in declined


def test_a_question_without_an_answer_shows_the_right_one(sent: dict[str, _Sent]) -> None:
    for number in (1, 2, 3, 4, 5):
        page = sent["nobody"].pages(WITH)[f"readers/{number}/index.html"]
        assert "Solve it yourself first. No AI model has answered it yet.</p>" in page
        assert "The right answer is " in page and 'class="replies"' not in page
        assert 'class="sheet-marks"' not in page and 'class="report-mistake"' not in page


def test_a_question_says_who_sent_it_and_how_it_was_computed(sent: dict[str, _Sent]) -> None:
    pages = sent["two batches"].pages(WITH)
    facts = {
        number: dict(
            re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", pages[f"readers/{number}/index.html"])
        )
        for number in range(1, 8)
    }
    senders = {
        1: ("11", "T. &lt;Example&gt;, a teacher"),
        2: ("12", "a student"),
        3: ("13", "a reader"),
        6: ("21", "a teacher"),
    }
    for number, (entry, words) in senders.items():
        assert facts[number]["Sent in by"] == (
            f'<a href="{ENTRY}{entry}" rel="noreferrer">{words}</a>'
        )
    agrees = "agrees with the sender’s answer to 25 digits"
    assert facts[1]["Computed again"] == (
        f"<code>integrate(1/(1 + x**2), (x, 0, 1))</code> {agrees}"
    )
    assert facts[5]["Computed again"] == (
        "the derivative of the answer agrees with the integrand to 25 digits"
    )
    assert (facts[1]["Added"], facts[6]["Added"]) == ("15 January 2027", "3 February 2027")
    assert all(found["Licence"] == "CC BY 4.0" for found in facts.values())


def test_the_other_pages_name_the_questions(sent: dict[str, _Sent]) -> None:
    state = sent["two batches"]
    pages = state.pages(WITH)
    assert pages[METHOD].count('<h3 class="rule-group">Readers’ questions</h3>') == 1
    assert (
        "uses the question only when the two agree to 25 digits. They are asked and checked"
    ) in pages[METHOD]
    data = pages["data/index.html"]
    assert (
        "Readers’ questions belong to their senders, who have published them under the licence "
        "CC BY 4.0."
    ) in data
    readers = state.report.readers
    assert readers is not None
    for batch in readers.batches:
        files = ", ".join(
            f'<a href="../logs/{name}"><code>{name}</code></a>' for name in batch["log_files"]
        )
        assert (
            f'<p class="batch">Readers’ questions, batch {batch["edition"]}: '
            f"{batch['questions']} questions, "
            f'SHA-256 digest <code class="digest">{batch["edition_sha256"]}</code>. '
            f"Logs: {files}.</p>"
        ) in data
    # The long names break on a phone.
    assert data.count(".batch code{overflow-wrap:anywhere}") == 1
    assert pages[QUESTIONS].count(PARAGRAPH) == 1
    assert "Logs:" not in sent["nobody"].pages(WITH)["data/index.html"]
    # Without a batch none of this is said, and the main page is the same with one.
    plain = replace(state.report, readers=None)
    before = replace(state, report=plain).pages(WITH)
    assert "Readers’ questions</h3>" not in before[METHOD]
    assert "Readers’ questions" not in before["data/index.html"]
    assert ".batch" not in before["data/index.html"]
    assert render_page(state.report, daily=state.daily, site=WITH) == render_page(
        plain, daily=state.daily, site=WITH
    )


def test_without_the_form_the_questions_are_shown_and_none_is_asked_for(
    sent: dict[str, _Sent],
) -> None:
    for name, state in sent.items():
        pages = state.pages(SITE)
        page = pages[PAGE]
        assert 'class="go"' not in page and "Send in a question" not in page, name
        titles = re.findall(r"<h2>(.*?)</h2>", page)
        assert titles[0] == "The questions" and titles[-1] == "What these questions show", name
        assert titles[-2] == "Withdrawing a question", name
        assert "How it works" not in titles and "What can be sent" not in titles, name
        assert (
            f'<p class="by-subject">Questions that readers have sent in: {READERS}.</p>'
        ) in pages[QUESTIONS], name
        assert "You can send in" not in pages[QUESTIONS], name
        assert "Your own exercises" not in pages[USE] and "readers/" not in pages[USE], name


def test_the_pages_of_the_questions_are_whole(sent: dict[str, _Sent]) -> None:
    for name, state in sent.items():
        for simulated in ("all", "none"):
            report = replace(state.report, simulated=simulated)
            pages = replace(state, report=report).pages(WITH)
            pages["index.html"] = render_page(report, daily=state.daily, site=WITH)
            ids = {path: _Read(page).ids for path, page in pages.items()}
            mine = [path for path in pages if path.startswith("readers/")]
            assert list(_missing(pages, ids, (*mine, QUESTIONS, METHOD))) == [], name
            note = banner(report)
            for path in mine:
                read = _Read(pages[path])
                assert len(read.ids) == len(set(read.ids)), (name, path)
                assert read.levels[0] == 1 and read.levels.count(1) == 1, (name, path)
                assert f'{note}<header class="band' in pages[path], (name, path)
                assert pages[path].count('class="simulated"') == bool(note), (name, path)


def test_the_command_writes_the_pages_and_the_logs(sent: dict[str, _Sent], tmp_path: Path) -> None:
    state = sent["two batches"]
    readers = [text for path in state.paths for text in ("--readers", str(path))]
    files = _write(
        state.logs, tmp_path / "site", "--publish-logs", "--question-link", FORM, *readers
    )
    listed = files["sitemap.xml"].decode()
    assert re.findall(r"readers/(\d*)", listed) == ["", *map(str, range(1, 8))]
    assert state.report.readers is not None
    for batch in state.report.readers.batches:
        assert batch["log_files"] and all(f"logs/{name}" in files for name in batch["log_files"])
    assert b"## Readers\xe2\x80\x99 questions" in files["report.md"]
    assert main(["report", str(state.logs), "--out", str(tmp_path / "x"), "--readers", "no"]) == 2


# --------------------------------------------------------------------------
# With questions that were withdrawn
# --------------------------------------------------------------------------

#: A reason with signs that a page has to escape.
MARKED = "Its sender asked for it back: <b>x < 1</b> & so on."
WITHDRAWN = "Withdrawn on 3 March 2027."


@pytest.fixture(scope="module")
def withdrawn(sent: dict[str, _Sent], tmp_path_factory: pytest.TempPathFactory) -> dict[str, _Sent]:
    """The states of `sent` with questions withdrawn after the models were asked."""
    folder = tmp_path_factory.mktemp("withdrawn")
    found = {}
    for name, of, numbers in (
        ("nobody", "nobody", {1: MARKED}),
        ("one run", "one run", {1: MARKED}),
        ("three runs", "three runs", {1: MARKED, 4: REASON}),
        ("two batches", "two batches", {1: MARKED, 6: REASON, 7: REASON}),
        ("all", "three runs", dict.fromkeys(range(1, 6), MARKED)),
    ):
        state, home = sent[of], folder / name.replace(" ", "-")
        home.mkdir()
        paths = []
        for path, text in zip(state.paths, (FIRST, SECOND), strict=False):
            mine = {key: why for key, why in numbers.items() if f"number = {key}\n" in text}
            (home / path.name).write_bytes(path.read_bytes())
            (home / path.name).with_suffix(".toml").write_text(
                withdraw(text, mine), encoding="utf-8"
            )
            paths.append(home / path.name)
        found[name] = _state(state.logs, tuple(paths))
    return found


def _row(page: str, number: int) -> str:
    [row] = [
        row
        for row in re.findall(r"<li>(<span class=\"no\">.*?)</li>", page)
        if f'<span class="day">{number}</span>' in row
    ]
    return row


def test_the_list_shows_a_withdrawn_question_as_withdrawn(withdrawn: dict[str, _Sent]) -> None:
    so_far = {
        "nobody": "Four questions so far. No model has answered them yet. One more was withdrawn.",
        "one run": "Four questions so far. None of the answers that are counted is wrong. One "
        "more was withdrawn.",
        "three runs": "Three questions so far. None of the answers that are counted is wrong. Two "
        "more were withdrawn.",
        "two batches": "Four questions so far. None of the answers that are counted is wrong. "
        "Three more were withdrawn.",
        "all": "Five questions so far, and all of them were withdrawn.",
    }
    for name, state in withdrawn.items():
        for site in (WITH, SITE):
            page = state.pages(site)[PAGE]
            assert f'<p class="so-far">{so_far[name]}</p>' in page, name
            assert (
                "each with its answer. Every AI model of the guide is asked each question that"
                in (page)
            )
            assert "asked each of them" not in page, name
            row = _row(page, 1)
            assert row.startswith(
                '<span class="no">Question <span class="day">1</span></span>'
                '<a href="1/">Integral calculus</a><span class="words">Find the exact value of <math>'
            )
            assert row.endswith(f'</span><span class="qid">{WITHDRAWN} {escape(MARKED)}</span>'), (
                name
            )
            assert 'class="marks"' not in row and MARKED not in page, name
            assert page.count(WITHDRAWN) == len([
                question
                for question in state.report.readers.questions  # type: ignore[union-attr]
                if question.withdrawn
            ]), name
            assert WITHDRAWN not in _row(page, 2) or name == "all"
            counted = "Right and wrong answers so far" in page
            assert counted == (name not in {"nobody", "all"}), name
    table = _part(withdrawn["two batches"].pages(WITH)[PAGE], "Right and wrong answers so far")
    # The run that answered the two questions of the second batch alone has no row any more.
    assert table.count("<tr><th") == 2 and 'data-label="Questions" class="num">4<' in table
    assert 'data-label="Wrong" class="num">0<' in table and "mockllm/two" not in table


def test_the_count_leaves_out_what_was_withdrawn(sent: dict[str, _Sent]) -> None:
    [first, *_] = sent["nobody"].report.readers.questions  # type: ignore[union-attr]
    right = replace(first, answers=[ReadersAnswer("m", "", "correct", "")])
    gone = replace(first, withdrawn="2027-03-03", reason=REASON)
    for questions, words in (
        ([gone], "One question so far, and it was withdrawn."),
        ([gone] * 2, "Two questions so far, and both of them were withdrawn."),
        ([gone] * 3, "Three questions so far, and all of them were withdrawn."),
        ([gone] * 12, "12 questions so far, and all of them were withdrawn."),
        (
            [gone, first],
            "One question so far. No model has answered it yet. One more was withdrawn.",
        ),
        (
            [right, *[gone] * 3],
            "One question so far. The one answer that is counted is not wrong. Three more were "
            "withdrawn.",
        ),
    ):
        assert site_module._readers_so_far(questions) == words


def test_the_page_of_a_withdrawn_question_says_when_and_why(
    withdrawn: dict[str, _Sent], sent: dict[str, _Sent]
) -> None:
    logs = '<a href="../../data/">the logs</a>'
    told = {
        "nobody": "No AI model had answered it.",
        "one run": f"One answer of an AI model to it stays in {logs} and is not counted.",
        "three runs": f"Three answers of AI models to it stay in {logs} and are not counted.",
    }
    for name, words in told.items():
        pages = withdrawn[name].pages(replace(WITH, report_link="https://example.org/mistake"))
        page = pages["readers/1/index.html"]
        assert "<title>Mostly Right: Readers’ question 1</title>" in page
        assert f'<link rel="canonical" href="{SITE.address}readers/1/">' in page
        assert '<li><a href="../">Readers’ questions</a></li></ol></nav>' in page
        assert '<h1 class="day-title">Readers’ question 1</h1>' in page
        assert (
            '<meta name="description" content="Integral calculus: a course question that a reader '
            'sent in. It was withdrawn on 3 March 2027.">'
        ) in page
        # The notice follows the wording, and the link to the practice questions follows it.
        wording = re.findall(r'<div class="exercise">.*?</div>', page)
        assert wording == re.findall(
            r'<div class="exercise">.*?</div>', sent[name].pages(WITH)["readers/1/index.html"]
        )
        assert (
            f'{wording[0]}<p class="today-try withdrawn">{WITHDRAWN} {escape(MARKED)} {words}</p>'
            '<p class="practice-link"><a class="button button-main" href="../../subjects/'
        ) in page, name
        facts = dict(re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", page))
        assert facts == {
            "Sent in by": f'<a href="{ENTRY}11" rel="noreferrer">T. &lt;Example&gt;, a teacher</a>',
            "Added": "15 January 2027",
            "Withdrawn": "3 March 2027",
            "Licence": "CC BY 4.0",
        }


def test_the_page_of_a_withdrawn_question_gives_no_answer(
    withdrawn: dict[str, _Sent], sent: dict[str, _Sent]
) -> None:
    # A question in force shows all of these, so the test looks for the right words.
    leaks = (
        "pi/4",
        "\\pi",
        "π",
        "pi/3",
        "integrate(",
        "data-check",
        "right answer",
        'class="reveal"',
        'class="sheet-marks"',
        "Solve it yourself",
        "are added here",
        "Computed again",
        'class="report-mistake"',
        "mockllm",
    )
    site = replace(WITH, report_link="https://example.org/mistake")
    before = sent["one run"].pages(site)["readers/1/index.html"]
    assert {words for words in leaks if words in before} == {*leaks} - {"pi/3", "\\pi"}
    question = sent["one run"].report.readers.questions[0].question  # type: ignore[union-attr]
    assert question.answer == "pi/4" and "\\pi" in question.answer_latex
    for name, state in withdrawn.items():
        pages = replace(state, report=replace(state.report, simulated="none")).pages(site)
        page = pages["readers/1/index.html"]
        for words in (*leaks, question.answer_latex, "<b>"):
            assert words not in page, (name, words)
    # A question in force beside it keeps its page as it was.
    path = "readers/2/index.html"
    assert withdrawn["one run"].pages(site)[path] == sent["one run"].pages(site)[path]


def test_an_answer_in_a_log_that_is_not_used_is_not_denied(withdrawn: dict[str, _Sent]) -> None:
    state = withdrawn["nobody"]
    readers = state.report.readers
    assert readers is not None
    first, *others = readers.questions
    found = replace(readers, questions=[replace(first, ever_answered=True), *others])
    page = replace(state, report=replace(state.report, readers=found)).pages(WITH)[
        "readers/1/index.html"
    ]
    assert f"{escape(MARKED)} No answer of an AI model to it is counted.</p>" in page
    assert "had answered it" not in page
    # The same for a question in force, and for the list of them.
    assert not others[0].withdrawn
    found = replace(readers, questions=[first, replace(others[0], ever_answered=True), *others[1:]])
    pages = replace(state, report=replace(state.report, readers=found)).pages(WITH)
    page = pages["readers/2/index.html"]
    assert "Solve it yourself first. No answer of an AI model to it is counted.</p>" in page
    assert (
        "Four questions so far. No answer to them is counted under the present method version. "
        "One more was withdrawn."
    ) in pages[PAGE]
    for path in (PAGE, "readers/2/index.html"):
        assert "has answered them yet" not in pages[path] and "has answered it" not in pages[path]
    assert "No AI model has answered it yet.</p>" in pages["readers/3/index.html"]


def test_a_name_is_taken_off_a_page_and_nothing_else_changes(
    sent: dict[str, _Sent], tmp_path: Path
) -> None:
    before = sent["one run"]
    path = tmp_path / before.paths[0].name
    path.write_bytes(before.paths[0].read_bytes())
    unnamed = FIRST.replace('name = "T. <Example>"\n', "")
    path.with_suffix(".toml").write_text(unnamed, encoding="utf-8")
    pages, after = before.pages(WITH), _state(before.logs, (path,)).pages(WITH)
    one = "readers/1/index.html"
    assert {key for key in pages if pages[key] != after[key]} == {one}
    assert after[one] == pages[one].replace("T. &lt;Example&gt;, a teacher", "a teacher")
    assert "Example&gt;" not in "".join(after.values())


def test_the_other_pages_count_the_withdrawn_questions(
    withdrawn: dict[str, _Sent], sent: dict[str, _Sent]
) -> None:
    for name, words in (
        ("nobody", ["5 questions, 1 of them withdrawn"]),
        ("three runs", ["5 questions, 2 of them withdrawn"]),
        ("two batches", ["5 questions, 1 of them withdrawn", "2 questions, 2 of them withdrawn"]),
        ("all", ["5 questions, 5 of them withdrawn"]),
    ):
        data = withdrawn[name].pages(WITH)["data/index.html"]
        found = re.findall(r'<p class="batch">.*?: (.*?), SHA-256 digest', data)
        assert found == words, name
        # The logs with the answers stay listed.
        logs = re.findall(r"Logs: .*?</p>", data)
        assert len(logs) == {"nobody": 0, "two batches": 2}.get(name, 1), name
    assert "withdrawn" not in sent["three runs"].pages(WITH)["data/index.html"]
    readers = withdrawn["nobody"].report.readers
    assert readers is not None
    single = replace(readers, batches=[{**readers.batches[0], "questions": 1}])
    report = replace(withdrawn["nobody"].report, readers=single)
    assert ": 1 question, withdrawn, SHA-256" in site_module._readers_batches(report, None)
    assert (
        "never added to those of the other questions. A question that is withdrawn keeps its page, "
        "which says when and why, and its answers are no longer counted.</li>"
    ) in withdrawn["nobody"].pages(WITH)[METHOD]


def test_the_pages_with_withdrawn_questions_are_whole(withdrawn: dict[str, _Sent]) -> None:
    for name, state in withdrawn.items():
        pages = state.pages(WITH)
        pages["index.html"] = render_page(state.report, daily=state.daily, site=WITH)
        assert sorted(path for path in pages if path.startswith("readers/")) == sorted([
            PAGE,
            *(f"readers/{number}/index.html" for number in _numbers(state)),
        ]), name
        ids = {path: _Read(page).ids for path, page in pages.items()}
        mine = [path for path in pages if path.startswith("readers/")]
        assert list(_missing(pages, ids, (*mine, "data/index.html"))) == [], name


def test_the_sitemap_keeps_a_withdrawn_question(
    withdrawn: dict[str, _Sent], tmp_path: Path
) -> None:
    state = withdrawn["two batches"]
    readers = [text for path in state.paths for text in ("--readers", str(path))]
    files = _write(state.logs, tmp_path / "site", "--publish-logs", *readers)
    listed = files["sitemap.xml"].decode()
    assert re.findall(r"readers/(\d*)", listed) == ["", *map(str, range(1, 8))]
    # Every log with an answer to a withdrawn question is still published.
    assert state.report.readers is not None
    for batch in state.report.readers.batches:
        assert batch["log_files"] and all(f"logs/{name}" in files for name in batch["log_files"])


def test_the_form_says_how_a_question_is_withdrawn() -> None:
    text = (ROOT / ".github" / "ISSUE_TEMPLATE" / "question.yml").read_text(encoding="utf-8")
    greeting = text[: text.index("  - type: dropdown")]
    assert greeting.count("\n        - ") == 5
    assert greeting.endswith(
        "        - A question is not changed or deleted after the AI models were asked it. If it "
        "turns out to be wrong, or if you ask for it back here, it is marked as withdrawn: its "
        "page stays and says when and why, and its answers are no longer counted. A name that you "
        "gave is taken off that page whenever you ask.\n"
    )
