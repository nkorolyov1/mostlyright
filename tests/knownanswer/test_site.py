"""The pages around the main page: the past questions, and how to use, check and cite the guide."""

from __future__ import annotations

import re
from datetime import date, timedelta
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
import yaml
from inspect_ai import eval as run_eval
from inspect_ai.model import get_model

from knownanswer import icon, knownanswer
from knownanswer.cli import main
from knownanswer.daily import (
    SUBJECT_TEMPLATES,
    Daily,
    DailyQuestion,
    PracticeQuestion,
    Reply,
    choose_question,
    schedule,
)
from knownanswer.edition import load_edition
from knownanswer.naming import TITLE
from knownanswer.page import (
    CHECK_SCRIPT,
    PAGES,
    PLAN_NOTE,
    REPORT_FIELD,
    Site,
    citation,
    menu,
    practice_item,
    question_address,
)
from knownanswer.report import collect, read_parts, utc_day
from knownanswer.rules import METHOD_VERSION
from knownanswer.simulate import PROFILES, responder
from knownanswer.site import (
    BUILT_ON,
    INSPECT_LINK,
    LICENCE_LINK,
    changes,
    neighbours,
    render_site,
)
from knownanswer.tasks import closing_instructions

ROOT = Path(__file__).resolve().parents[2]
ADDRESS = "https://example.org/guide/"
FORM = "https://github.com/example/guide/issues/new?template=mistake.yml"


def test_the_changes_are_dated_and_name_the_method_in_use() -> None:
    found = changes()
    assert found
    days = [change.day for change in found]
    assert days == sorted(days, reverse=True)
    for change in found:
        date.fromisoformat(change.day)
        assert change.part in {"method", "pages"}
        assert bool(change.version) == (change.part == "method")
        assert change.text and "  " not in change.text
    newest = next(change for change in found if change.part == "method")
    assert newest.version == METHOD_VERSION


def test_the_citation_file_gives_the_title_of_the_guide() -> None:
    text = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    title = re.search(r'^title: "(.*)"$', text, re.MULTILINE)
    assert title is not None and title.group(1) == TITLE


def test_every_day_keeps_its_question() -> None:
    wrong = {f"pilot/algebra/determinant/{number:03d}": "2026-12-21" for number in range(5)}
    wrong["pilot/algebra/eigenvalues/000"] = "2026-12-24"
    found = schedule(wrong, "2027-01-10")
    assert [day for day, _, _ in found][:2] == ["2026-12-21", "2026-12-22"]
    for day, key, turns in found:
        assert choose_question(wrong, day) == (key, turns)
    # A later day adds days and changes none of those before it.
    assert schedule(wrong, "2027-01-20")[: len(found)] == found
    assert schedule({}, "2026-12-21") == []


def test_a_question_keeps_an_address_made_of_its_identifier() -> None:
    key = "pilot/algebra/determinant/017"
    assert question_address(key) == f"questions/{key}/"
    for bad in ("", "../pilot", "pilot/../x", "pilot//x", "pilot/.x", "pilot/a b", "pilot/a?b"):
        assert question_address(bad) is None, bad


def test_the_menu_marks_the_page_and_its_part() -> None:
    page = menu("method/", "../")
    assert page.count("<li>") == len(PAGES)
    assert '<a href="../method/" aria-current="page">Method</a>' in page
    assert '<a href="../">Results</a>' in page
    within = menu("questions/", "../../", within=True)
    assert '<a href="../../questions/" aria-current="true">Questions</a>' in within
    assert '<a href="./" aria-current="page">Results</a>' in menu("", "")


def test_a_citation_in_words_and_in_bibtex() -> None:
    found = citation(
        author="A. Person",
        day="2026-12-22",
        edition="pilot",
        method="0.2",
        address=ADDRESS,
        question="pilot/integral_calc/definite_integral/017",
    )
    assert found.words == (
        "A. Person (2026). Question pilot/integral_calc/definite_integral/017. "
        f"In {TITLE}. Edition pilot, method 0.2, version of 22 December 2026."
    )
    assert found.address == f"{ADDRESS}questions/pilot/integral_calc/definite_integral/017/"
    assert found.bibtex.startswith("@misc{mostlyright-pilot-integral_calc-definite_integral-017,")
    assert "  title = {Question pilot/integral\\_calc/definite\\_integral/017}," in found.bibtex
    assert "{AI} models" in found.bibtex
    assert f"  url = {{{found.address}}}" in found.bibtex
    assert found.bibtex.count("{") == found.bibtex.count("}")
    plain = citation(
        author="{A}\\ Person_", day="2027-01-02", edition="pilot", method="0.2", address=None
    )
    assert not plain.address and "url =" not in plain.bibtex
    assert "  author = {A Person\\_}," in plain.bibtex
    assert "  year = {2027}," in plain.bibtex
    anonymous = citation(author=None, day="2026-12-22", edition="pilot", method="0.2", address=None)
    assert anonymous.words.startswith(f"{TITLE} (2026).")
    assert "author" not in anonymous.bibtex


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = dict(attrs)
        if found.get("id"):
            self.ids.add(str(found["id"]))
        if tag == "a" and found.get("href"):
            self.links.append(str(found["href"]))


def _links(page: Path) -> _Links:
    found = _Links()
    found.feed(page.read_text(encoding="utf-8"))
    return found


@pytest.fixture(scope="module")
def site_logs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One simulated model on the integral questions of the pilot edition, some answered wrongly."""
    folder = tmp_path_factory.mktemp("site")
    profile = PROFILES["weak-integrals"]
    model = get_model(
        profile.model, custom_outputs=responder(profile, load_edition("pilot")), memoize=False
    )
    log = run_eval(
        knownanswer(edition="pilot", subjects="integral_calc"),
        model=model,
        log_dir=str(folder),
        display="none",
    )[0]
    assert log.status == "success"
    return folder


def _write_site(logs: Path, out: Path, *extra: str) -> str:
    """Write the guide with its pages on the day after the run; return that day."""
    first = utc_day(read_parts(logs)[0][0].created)
    day = (date.fromisoformat(first) + timedelta(days=1)).isoformat()
    arguments = ["report", str(logs), "--out", str(out), "--today", day, "--every-day"]
    assert main([*arguments, "--publish-logs", "--author", "A. Person", *extra]) == 0
    return day


def test_the_pages_link_to_each_other_and_to_nothing_missing(
    site_logs: Path, tmp_path: Path
) -> None:
    out = tmp_path / "site"
    day = _write_site(site_logs, out, "--address", ADDRESS)
    questions = sorted(out.glob("questions/*/*/*/*/index.html"))
    # Two days so far: the day of the run and the day after, each with its own question.
    assert len(questions) == 2
    for folder in ("questions", "use", "method", "data", "cite", "about"):
        assert (out / folder / "index.html").is_file(), folder
    outside = set()
    for page in sorted(out.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        assert icon.icon_links() in text and icon.logo() in text, page
        for absent in ("<link", " src=", 'src="', "url(", "http://"):
            assert absent not in text.replace(icon.icon_links(), ""), (page, absent)
        assert '<nav class="menu" aria-label="Pages of the guide">' in text, page
        for link in _links(page).links:
            parts = urlsplit(link)
            if parts.scheme:
                outside.add(link)
                continue
            target = page if not parts.path else (page.parent / unquote(parts.path)).resolve()
            if parts.path.endswith("/") or target.is_dir():
                target /= "index.html"
            assert target.is_relative_to(out.resolve()) and target.is_file(), (page, link)
            if parts.fragment and target.suffix == ".html":
                assert parts.fragment in _links(target).ids, (page, link)
    keys = [str(path.parent.relative_to(out / "questions")) for path in questions]
    # Outside the guide the pages link to its licence and to the program it is built on.
    outside_links = {ADDRESS, LICENCE_LINK, INSPECT_LINK}
    assert outside == outside_links | {f"{ADDRESS}questions/{key}/" for key in keys}
    main_page = (out / "index.html").read_text(encoding="utf-8")
    assert f"A. Person ({day[:4]}). {TITLE}." in main_page
    assert '<a href="cite/">Other forms of citation, with BibTeX</a>' in main_page
    archive = (out / "questions" / "index.html").read_text(encoding="utf-8")
    before = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    assert archive.index(f'datetime="{day}"') < archive.index(f'datetime="{before}"')
    root = "../../../../../"
    around = {}
    for key in keys:
        page = (out / "questions" / key / "index.html").read_text(encoding="utf-8")
        edition, subject, template, _ = key.split("/")
        assert (
            '<nav class="trail" aria-label="Breadcrumb"><ol>'
            f'<li><a href="{root}questions/">Questions</a></li>'
            f'<li><a href="{root}questions/{edition}/{subject}/">'
        ) in page
        assert f'<li><a href="{root}questions/{edition}/{subject}/{template}/">' in page
        assert '<h1 class="day-title">Question of ' in page
        assert f"<dt>Question</dt><dd>{key.replace('/', '/<wbr>')}</dd>" in page
        assert f'<a href="{root}subjects/{subject}/">How each model did in this subject</a>' in page
        assert '<details class="reveal"><summary>Show the answers</summary>' in page
        assert f"{ADDRESS}questions/{key}/" in page
        assert f'<a href="{root}questions/" aria-current="true">' in page
        around[key] = re.findall(r'<a href="([^"]+)" rel="(prev|next)">', page)
    first, second = sorted(keys, key=lambda key: archive.index(f"{key}</span>"), reverse=True)
    assert around[first] == [(f"{root}questions/{second}/", "next")]
    assert around[second] == [(f"{root}questions/{first}/", "prev")]
    for key in keys:
        edition, subject, template, _ = key.split("/")
        listed = (out / "questions" / edition / subject / "index.html").read_text(encoding="utf-8")
        assert f'<a href="../../../questions/{key}/">' in listed
        assert f'<a href="../../../subjects/{subject}/">How each model did in ' in listed
        topic = out / "questions" / edition / subject / template / "index.html"
        assert f'<a href="../../../../questions/{key}/">' in topic.read_text(encoding="utf-8")
        assert f'<p class="by-subject">By subject: <a href="{edition}/{subject}/">' in archive
    # Every subject has its own page, which the list at the top of the main page leads to.
    for subject in SUBJECT_TEMPLATES:
        assert (out / "subjects" / subject / "index.html").is_file(), subject
        assert f'<li><a href="subjects/{subject}/"><span class="pick-name">' in main_page
    integral = (out / "subjects" / "integral_calc" / "index.html").read_text(encoding="utf-8")
    assert '<a href="../../" aria-current="true">Results</a>' in integral
    assert "<h2>Past questions of the day</h2>" in integral
    assert integral.count("<li><time datetime=") == len(keys)
    for key in keys:
        assert f'<a href="../../questions/{key}/">' in integral
    algebra = (out / "subjects" / "algebra" / "index.html").read_text(encoding="utf-8")
    assert "No question of this subject has been shown yet." in algebra
    assert (out / "favicon.ico").read_bytes() == icon.files()["favicon.ico"]
    assert (out / "apple-touch-icon.png").read_bytes() == icon.png(180, tile=False)
    method = (out / "method" / "index.html").read_text(encoding="utf-8")
    assert f"{METHOD_VERSION}, since " in method
    assert "What changed" in method
    data = (out / "data" / "index.html").read_text(encoding="utf-8")
    assert '<h2 id="runs">Runs</h2>' in data and 'href="../logs/' in data


def test_each_answered_subject_has_its_practice_questions(site_logs: Path, tmp_path: Path) -> None:
    out = tmp_path / "site"
    _write_site(site_logs, out, "--address", ADDRESS)
    integral = [item for item in load_edition("pilot").questions if item.subject == "integral_calc"]
    page = (out / "subjects" / "integral_calc" / "practice" / "index.html").read_text(
        encoding="utf-8"
    )
    # No model has answered a question of the other subjects: they have nothing to practise.
    assert sorted(path.parent.parent.name for path in out.glob("subjects/*/practice/*.html")) == [
        "integral_calc"
    ]
    ids = re.findall(r'<article class="practice-item" id="([^"]+)"', page)
    assert len(ids) == len(set(ids)) == len(integral) == page.count('<form class="try"')
    assert set(ids) == {"-".join(item.id.split("/")[-2:]) for item in integral}
    wrong = page.count(" data-wrong hidden>")
    assert 0 < wrong < len(integral)
    assert f"Only the {wrong} questions that a model answered wrongly</label>" in page
    assert f"{len(integral)} questions so far, {wrong} of them answered wrongly" in page
    # The questions come one at a time with a script; without one, all of them are shown.
    assert '<div class="practice" data-practice>' in page and CHECK_SCRIPT in page
    assert '<button type="button" class="practice-next">Next question</button>' in page
    assert "<noscript><style>.guide .practice-item[hidden]{display:block!important}" in page
    assert '<li><a href="../../../subjects/integral_calc/">' in page
    method = (out / "method" / "index.html").read_text(encoding="utf-8")
    assert "data-check" not in method and CHECK_SCRIPT not in method
    # The subject page, the question of the day and its page lead to the practice questions.
    subject = (out / "subjects" / "integral_calc" / "index.html").read_text(encoding="utf-8")
    assert f'<a href="practice/">Practice with the {len(integral)} questions answered so far' in (
        subject
    )
    main_page = (out / "index.html").read_text(encoding="utf-8")
    assert '<a href="subjects/integral_calc/practice/">Practice with more questions in ' in (
        main_page
    )
    assert '<a href="use/#own">See how the results can help with it</a>' in main_page
    assert main_page.count('<form class="try"') == 1 and CHECK_SCRIPT in main_page
    for question in out.glob("questions/*/*/*/*/index.html"):
        text = question.read_text(encoding="utf-8")
        assert '<label for="try-question">Check your answer</label>' in text
        assert 'subjects/integral_calc/practice/">Practice with more questions in ' in text
    # The page on how to use the guide shows what to ask about a question of one's own.
    use = (out / "use" / "index.html").read_text(encoding="utf-8")
    assert '<h2 id="own">Your own question</h2>' in use
    words = escape(closing_instructions(decline_option=True))
    assert f'<pre class="prompt-words" id="own-words">{words}</pre>' in use
    assert '<button type="button" data-copy="own-words" hidden>' in use
    assert '<a href="../subjects/integral_calc/practice/">' in use


def test_the_note_on_a_practice_question_counts_the_models(site_logs: Path) -> None:
    kinds = {"r": "correct", "w": "incorrect", "d": "declined"}
    report = collect(site_logs)
    for outcomes, note in {
        "r": "The one AI model that has answered it so far was right.",
        "w": "The one AI model that has answered it so far gave a wrong answer.",
        "d": "The one AI model that has answered it so far gave no answer that could be checked.",
        "rr": "Both AI models that answered it were right.",
        "ww": "Both AI models that answered it gave a wrong answer.",
        "rw": "One of the two AI models that answered it gave a wrong answer.",
        "rd": "Neither of the two AI models that answered it gave a wrong answer.",
        "rrr": "All three AI models that answered it were right.",
        "www": "All three AI models that answered it gave a wrong answer.",
        "wrwdr": "Two of the five AI models that answered it gave a wrong answer.",
        "rrrd": "None of the four AI models that answered it gave a wrong answer.",
        "r" * 12: "All 12 AI models that answered it were right.",
    }.items():
        question = PracticeQuestion(
            id="pilot/integral_calc/definite_integral/000",
            subject="integral_calc",
            template="definite_integral",
            prompt="Evaluate it.",
            answer="2",
            answer_latex="",
            replies=tuple(Reply(f"a/{n}", kinds[kind], "2", "") for n, kind in enumerate(outcomes)),
        )
        item = practice_item(report, question, from_file=False)
        assert f'<p class="practice-note">{note}</p>' in item


def _reports(page: Path) -> list[dict[str, list[str]]]:
    """Return what each link of a page to the form for a mistake fills in."""
    text = page.read_text(encoding="utf-8")
    links = re.findall(r'<p class="report-mistake">[^<]*<a href="([^"]+)">', text)
    return [parse_qs(urlsplit(unescape(link)).query) for link in links]


def test_each_question_leads_to_the_form_for_a_mistake(site_logs: Path, tmp_path: Path) -> None:
    out = tmp_path / "site"
    _write_site(site_logs, out, "--address", ADDRESS, "--report-link", FORM)
    # The page of a question leads to the form with the question named in it.
    pages = list(out.glob("questions/*/*/*/*/index.html"))
    assert pages
    for page in pages:
        key = page.parent.relative_to(out / "questions").as_posix()
        assert _reports(page) == [
            {
                "template": ["mistake.yml"],
                REPORT_FIELD: [key],
                "title": [f"Mistake in question {key}"],
            }
        ]
    # So does every question of a practice page, and the question of the day.
    practice = out / "subjects" / "integral_calc" / "practice" / "index.html"
    found = _reports(practice)
    assert len(found) == practice.read_text(encoding="utf-8").count(
        '<article class="practice-item"'
    )
    assert len({item[REPORT_FIELD][0] for item in found}) == len(found)
    assert len(_reports(out / "index.html")) == 1
    # The method page says what becomes of a report, and leads to the form itself.
    method = (out / "method" / "index.html").read_text(encoding="utf-8")
    assert '<h2 id="mistakes">Mistakes</h2>' in method
    assert f'<a href="{escape(FORM, quote=True)}">the same form</a>' in method
    # Without the option no page leads to a form: a private repository shows it to nobody.
    plain = tmp_path / "plain"
    _write_site(site_logs, plain, "--address", ADDRESS)
    for page in plain.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert 'class="report-mistake"' not in text and 'id="mistakes"' not in text
    for bad in ("http://github.com/example/guide/issues/new", f"{FORM}#top", "https://x/ y"):
        with pytest.raises(SystemExit):
            _write_site(site_logs, tmp_path / "bad", "--report-link", bad)


def test_the_form_for_a_mistake_has_the_field_that_the_links_fill_in() -> None:
    form = yaml.safe_load(
        (ROOT / ".github" / "ISSUE_TEMPLATE" / "mistake.yml").read_text(encoding="utf-8")
    )
    assert form["name"] and form["description"] and form["body"]
    fields = {item["id"]: item for item in form["body"] if "id" in item}
    # Every field has an identifier of its own, in the signs that GitHub allows.
    assert len(fields) == sum(1 for item in form["body"] if item["type"] != "markdown")
    assert all(re.fullmatch(r"[A-Za-z0-9_-]+", key) for key in fields)
    # A link fills only a field of text. The question may stay empty, so that the same
    # form takes a mistake found elsewhere in the guide.
    assert fields[REPORT_FIELD]["type"] == "input"
    assert not fields[REPORT_FIELD].get("validations", {}).get("required", False)


def test_the_pages_are_the_same_when_written_again(site_logs: Path, tmp_path: Path) -> None:
    _write_site(site_logs, tmp_path / "first", "--pages")
    _write_site(site_logs, tmp_path / "second", "--pages")
    first = sorted(path.relative_to(tmp_path / "first") for path in (tmp_path / "first").rglob("*"))
    assert first == sorted(
        path.relative_to(tmp_path / "second") for path in (tmp_path / "second").rglob("*")
    )
    for path in first:
        if path.suffix == ".html":
            one = (tmp_path / "first" / path).read_text(encoding="utf-8")
            assert one == (tmp_path / "second" / path).read_text(encoding="utf-8"), path
            # Without an address, a citation names no address and the pages none at all.
            assert "https://example.org" not in one


def test_the_pages_are_written_only_when_asked_for(site_logs: Path, tmp_path: Path) -> None:
    _write_site(site_logs, tmp_path / "plain")
    assert not (tmp_path / "plain" / "questions").exists()
    assert not (tmp_path / "plain" / "favicon.ico").exists()
    page = (tmp_path / "plain" / "index.html").read_text(encoding="utf-8")
    assert 'class="menu"' not in page and "Cite as" not in page
    # The page has its icon and its sign all the same: it holds them itself.
    assert icon.icon_links() in page and icon.logo() in page
    with pytest.raises(SystemExit):
        _write_site(site_logs, tmp_path / "bad", "--address", "example.org/guide/")
    with pytest.raises(SystemExit):
        _write_site(site_logs, tmp_path / "bad", "--address", 'https://example.org/"x"/')


def test_the_method_names_the_program_that_asks_the_questions(site_logs: Path) -> None:
    pages = render_site(collect(site_logs), None, site=Site(ADDRESS))
    method = pages["method/index.html"]
    assert f"<main><p>{BUILT_ON}</p><h2>Method in brief</h2>" in method
    assert f'<a href="{INSPECT_LINK}" rel="noreferrer">Inspect</a>' in BUILT_ON
    # The sentence credits the program and claims no tie with its makers.
    assert BUILT_ON.endswith("Neither organisation has any part in this guide.")
    assert [name for name, text in pages.items() if INSPECT_LINK in text] == ["method/index.html"]


def test_the_method_says_how_a_model_is_asked_with_a_subscription(site_logs: Path) -> None:
    model = read_parts(site_logs)[0][0].model
    for cost, said in (("plan", True), ("free", False)):
        labels = {model: {"name": "One", "where": "Asked.", "cost": cost}}
        pages = render_site(collect(site_logs, labels=labels), None, site=Site(ADDRESS))
        assert (escape(PLAN_NOTE) in pages["method/index.html"]) is said


def _question(key: str, day: str) -> DailyQuestion:
    return DailyQuestion(
        day=day,
        id=key,
        subject="algebra",
        template="determinant",
        prompt="",
        answer="",
        answer_latex="",
        replies=(),
        turns=3,
        from_file=False,
    )


def test_a_question_leads_to_the_questions_of_the_days_around_it() -> None:
    one, two, three = (f"pilot/algebra/determinant/{number:03d}" for number in range(3))
    shown = (
        ("2026-12-24", two),
        ("2026-12-23", one),
        ("2026-12-22", two),
        ("2026-12-21", three),
    )
    # Each question carries the last day on which it was shown.
    last = {key: day for day, key in reversed(shown)}
    daily = Daily(
        today="2026-12-24",
        latest="2026-12-24",
        question=None,
        events=(),
        shown=shown,
        questions={key: _question(key, day) for key, day in last.items()},
    )
    assert neighbours(daily, daily.questions[two]) == (("2026-12-23", one), None)
    assert neighbours(daily, daily.questions[one]) == (("2026-12-22", two), ("2026-12-24", two))
    assert neighbours(daily, daily.questions[three]) == (None, ("2026-12-22", two))
    # A question that is the only one to take turns has no other around it.
    alone = Daily(
        today="2026-12-22",
        latest="2026-12-22",
        question=None,
        events=(),
        shown=(("2026-12-22", one), ("2026-12-21", one)),
        questions={one: _question(one, "2026-12-22")},
    )
    assert neighbours(alone, alone.questions[one]) == (None, None)
