"""The pages around the main page: the past questions, and how to use, check and cite the guide."""

from __future__ import annotations

import json
import re
import tomllib
from datetime import date, timedelta
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
import yaml
from inspect_ai import eval as run_eval
from inspect_ai.model import get_model

from mostlyright import fonts, icon, mostlyright
from mostlyright import site as site_module
from mostlyright.cli import main
from mostlyright.daily import (
    GEOMETRY_SUBJECT_TEMPLATES,
    STATISTICS_SUBJECT_TEMPLATES,
    SUBJECT_TEMPLATES,
    UNIT_SUBJECT_TEMPLATES,
    Daily,
    DailyQuestion,
    PracticeQuestion,
    Reply,
    choose_question,
    schedule,
)
from mostlyright.edition import load_edition
from mostlyright.naming import DESCRIPTION, HOME, NAME, TITLE
from mostlyright.page import (
    CHECK_SCRIPT,
    COPY_SCRIPT,
    MAIN,
    PAGES,
    PLAN_NOTE,
    REPORT_FIELD,
    SKIP,
    SKIPPED_SHOWN,
    Site,
    addressed,
    citation,
    document,
    feed_tag,
    framed,
    mail_link,
    menu,
    practice_item,
    question_address,
    runs_section,
    sitemap,
)
from mostlyright.report import collect, read_parts, utc_day
from mostlyright.rules import METHOD_VERSION
from mostlyright.simulate import PROFILES, responder
from mostlyright.site import (
    BUILT_ON,
    BY_COUNTRY,
    BY_PAGE,
    INSPECT_LINK,
    LICENCE_LINK,
    PRIVACY,
    SURVEYS,
    US_COURSES,
    VISITS,
    WHY,
    Step,
    changes,
    kept,
    neighbours,
    plan,
    render_site,
    visits_note,
)
from mostlyright.tasks import closing_instructions
from mostlyright.visits import Day, data_file

ROOT = Path(__file__).resolve().parents[2]
ADDRESS = "https://example.org/guide/"
FORM = "https://github.com/example/guide/issues/new?template=mistake.yml"
CONTACT = "guide@example.org"
DOI = "10.5281/zenodo.1234567"
#: The last sentence of what the preview of a link to the main page says.
CHECKED = "Every answer is checked by computation, and every reply is published."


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


def test_a_correction_that_keeps_the_version_does_not_move_its_day() -> None:
    """The page says since when a version holds, also after a note that keeps it."""
    of_the_method = [change for change in changes() if change.part == "method"]
    assert [(change.day, change.version) for change in of_the_method] == [
        ("2026-12-31", "0.2"),
        ("2026-12-21", "0.2"),
    ]
    assert "The version of the method stays 0.2" in of_the_method[0].text
    assert site_module._since("0.2", "method") == ", since 21 December 2026"
    assert not site_module._since("0.1", "method")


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


def test_the_typefaces_come_with_their_licences() -> None:
    files = fonts.files()
    names = [name for name, *_ in fonts.FACES]
    assert set(files) == {f"fonts/{name}" for name in (*names, *fonts.LICENCES)}
    for name in names:
        assert files[f"fonts/{name}"][:4] == b"wOF2", name
    for family, name in fonts.LICENCE_OF.items():
        text = files[f"fonts/{name}"].decode("utf-8")
        assert text.startswith(f"Copyright 2020 The {family} Project Authors (https://"), name
        assert "SIL OPEN FONT LICENSE Version 1.1 - 26 February 2007" in text, name
        assert f'<a href="../fonts/{name}">{family}</a>' in fonts.credit("../")
    # A page names its typefaces by the way to the folder of the guide, never by a site.
    rules = fonts.faces("../")
    assert rules.count("@font-face{") == len(names)
    assert re.findall(r"url\(([^)]*)\)", rules) == [f"../fonts/{name}" for name in names]
    assert "//" not in rules
    # The style of the pages asks for the two families that the files hold.
    page = document("Title", "<p>Text</p>")
    for _, family, *_ in fonts.FACES:
        assert f'"{family}"' in page and f'font-family:"{family}"' in rules
    # The licence texts travel with the program and are named where its licences are.
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for name in fonts.LICENCES:
        assert f"src/mostlyright/fonts/{name}" in project["license-files"], name
        assert f"(src/mostlyright/fonts/{name})" in readme, name
    assert "OFL-1.1" in project["license"]
    # The example settings of the web server let a page load them, and only from its own site.
    policy = (ROOT / "deploy" / "Caddyfile.example").read_text(encoding="utf-8")
    assert "default-src 'none';" in policy and "font-src 'self';" in policy


def test_a_page_of_the_site_gets_its_typefaces_and_a_foot() -> None:
    plain = document("Title", "<p>Text</p>")
    assert "@font-face" not in plain and "<footer" not in plain
    page = framed(plain, "../", code_link="https://example.org/code")
    assert page.count("<style>") == plain.count("<style>") == 1
    assert f"<style>{fonts.faces('../')}" in page
    assert (
        '<nav class="foot-menu" aria-label="More about the guide"><ul>'
        '<li><a href="../brief/">In brief</a></li><li><a href="../method/">Method</a></li>'
        '<li><a href="../data/">Data and logs</a></li>'
        '<li><a href="../cite/">Cite</a></li><li><a href="../about/">About</a></li>'
        '<li><a href="https://example.org/code">Code</a></li></ul></nav>'
    ) in page
    assert "no maker of a model has paid for it or approved it" in page
    assert "The replies shown on these pages were generated by AI models." in page
    assert page.index("<p>Text</p>") < page.index('<footer class="foot">') < page.index("<script>")
    assert page.endswith("</body></html>\n") and len(page) > len(plain)
    main_page = framed(plain, "")
    assert '<li><a href="method/">Method</a></li>' in main_page and "Code</a>" not in main_page
    assert "url(fonts/besley.woff2)" in main_page
    # A text that is no page of the guide is returned as it is.
    assert framed("<p>alone</p>", "") == "<p>alone</p>"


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
        mostlyright(edition="pilot", subjects="integral_calc"),
        model=model,
        log_dir=str(folder),
        display="none",
    )[0]
    assert log.status == "success"
    return folder


def _own_address(page: Path, out: Path) -> str:
    """Return the public address of a page that was written under out."""
    folder = page.parent.relative_to(out).as_posix()
    return ADDRESS if folder == "." else f"{ADDRESS}{folder}/"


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
        # Besides its icons, a page has two link elements: one names its own address, and by
        # the other a feed reader finds the feed; a browser does not fetch either.
        own = f'<link rel="canonical" href="{_own_address(page, out)}">'
        assert text.count(own) == 1, page
        # Its typefaces are files of the guide itself, named by the way from the page to them.
        up = "../" * (len(page.relative_to(out).parts) - 1)
        faces = fonts.faces(up)
        assert text.count(f"<style>{faces}") == 1, page
        assert text.count("@font-face") == len(fonts.FACES), page
        for name, *_ in fonts.FACES:
            assert (page.parent / up / fonts.FOLDER / name).resolve().is_file(), (page, name)
        rest = text.replace(icon.icon_links(), "").replace(own, "").replace(faces, "")
        assert rest.count(feed_tag(up)) == 1, page
        rest = rest.replace(feed_tag(up), "")
        for absent in ("<link", " src=", 'src="', "url(", "http://"):
            assert absent not in rest, (page, absent)
        # Every page ends with the same foot, before the scripts.
        assert text.count('<footer class="foot">') == 1, page
        assert text.index('<footer class="foot">') < text.index("<script>"), page
        assert '<nav class="menu" aria-label="Pages of the guide">' in text, page
        # The first thing in a page is the link past the menu to its main part.
        kind = "" if page.parent == out else " inner k-"
        assert re.search(f'<body class="guide{kind}[^"]*">{re.escape(SKIP)}', text), page
        assert (text.count(MAIN) + text.count('<main id="content" class="desk">')) == 1, page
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
    # Outside the guide the pages link to its licence, to the program it is built on and to
    # the surveys whose figures the page About gives.
    outside_links = {ADDRESS, LICENCE_LINK, INSPECT_LINK, *(found.link for found in SURVEYS)}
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
        said = '<p class="by-subject">The questions of the day so far, by subject: '
        assert f'{said}<a href="{edition}/{subject}/">' in archive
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
    # The typefaces lie in a folder of the guide, each with its licence text, and the page
    # About names them.
    for name, content in fonts.files().items():
        assert (out / name).read_bytes() == content, name
    about = (out / "about" / "index.html").read_text(encoding="utf-8")
    assert (
        '<h2>Typefaces</h2></div><div class="part-body">' + fonts.credit("../") + "</div>"
    ) in about
    method = (out / "method" / "index.html").read_text(encoding="utf-8")
    assert f"{METHOD_VERSION}, since " in method
    assert "What changed" in method
    data = (out / "data" / "index.html").read_text(encoding="utf-8")
    assert '<h2 id="runs">Runs</h2>' in data and 'href="../logs/' in data


def _named_boxes(page: str) -> list[str]:
    """Return the fields of the answer boxes that are groups named by the label of their field."""
    boxes = re.findall(
        r'<div class="try" data-check="[^"]*" role="group" aria-labelledby="([^"]+)" hidden>'
        r'<label for="([^"]+)" id="([^"]+)">Check your answer</label>'
        r'<div class="try-row"><input id="([^"]+)" ',
        page,
    )
    for name, field, label, box in boxes:
        assert name == label == f"{field}-label" and box == field
        assert page.count(f' id="{label}"') == page.count(f' id="{field}"') == 1
    return [field for _, field, _, _ in boxes]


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
    assert len(ids) == len(set(ids)) == len(integral) == page.count('<div class="try"')
    assert set(ids) == {"-".join(item.id.split("/")[-2:]) for item in integral}
    # Each box is a group, and its name is that of its own field.
    assert _named_boxes(page) == [f"try-{name}" for name in ids]
    wrong = page.count(" data-wrong hidden>")
    assert 0 < wrong < len(integral)
    assert f"Only the {wrong} questions that a model answered wrongly</label>" in page
    assert (
        f"All {len(integral)} questions of this subject are here, {wrong} of them answered wrongly"
    ) in page
    # The questions come one at a time with a script; without one, all of them are shown.
    assert '<div class="practice pile" data-practice>' in page and CHECK_SCRIPT in page
    assert '<button type="button" class="practice-next">Next question</button>' in page
    assert "<noscript><style>.guide .practice-item[hidden]{display:block!important}" in page
    assert '<li><a href="../../../subjects/integral_calc/">' in page
    method = (out / "method" / "index.html").read_text(encoding="utf-8")
    assert "data-check" not in method and CHECK_SCRIPT not in method
    # The subject page, the question of the day and its page lead to the practice questions.
    subject = (out / "subjects" / "integral_calc" / "index.html").read_text(encoding="utf-8")
    assert f'<a href="practice/">Practise with the {len(integral)} questions answered so far' in (
        subject
    )
    main_page = (out / "index.html").read_text(encoding="utf-8")
    assert '<a href="subjects/integral_calc/practice/">Practise with more questions in ' in (
        main_page
    )
    assert '<a href="use/#own">See how the results can help with it</a>' in main_page
    # The main page has the question of the day twice, each time with a box: on the sheet
    # at its top, and further down with the answers of the models.
    assert main_page.count('<div class="try"') == 2 and CHECK_SCRIPT in main_page
    assert _named_boxes(main_page) == ["try-first", "try-today"]
    for question in out.glob("questions/*/*/*/*/index.html"):
        text = question.read_text(encoding="utf-8")
        assert _named_boxes(text) == ["try-question"]
        assert 'subjects/integral_calc/practice/">Practise with more questions in ' in text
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
    # It stands in the band, under what the page is about.
    assert f'<p class="built">{BUILT_ON}</p></div></header>' in method
    assert method.index(BUILT_ON) < method.index(MAIN) < method.index("<h2>Method in brief</h2>")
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


def test_the_changes_ahead_are_listed_for_the_page_about(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The list may be empty: a step that is done is taken out, and gets a note with its date.
    for step in plan():
        assert step.when and step.text and "  " not in step.text
        # A step tells readers what will be measured; it promises no result.
        assert step.text.endswith(".")
    # A step is read with its lines joined, in the order of the file.
    listed = tmp_path / "plan.toml"
    listed.write_text(
        '[[step]]\nwhen = "March  2027"\ntext = """Questions of a\nnew kind."""\n'
        '[[step]]\nwhen = "Later"\ntext = "More of them."\n',
        encoding="utf-8",
    )
    monkeypatch.setattr("mostlyright.site.resources.files", lambda _: tmp_path)
    assert plan() == [
        Step(when="March 2027", text="Questions of a new kind."),
        Step(when="Later", text="More of them."),
    ]
    listed.write_text("# No step at present.\n", encoding="utf-8")
    assert plan() == []


def test_every_page_says_what_it_is_about_and_where_it_lives(
    site_logs: Path, tmp_path: Path
) -> None:
    out = tmp_path / "site"
    _write_site(site_logs, out, "--address", ADDRESS)
    pages = sorted(out.rglob("*.html"))
    described = set()
    for page in pages:
        text = page.read_text(encoding="utf-8")
        head = text[: text.index("<style>")]
        found = re.findall(r'<meta name="description" content="([^"]*)">', head)
        assert len(found) == 1 and len(found[0]) >= 50, page
        assert "<" not in found[0] and "  " not in found[0], page
        described.add(found[0])
        # The preview of a link to the main page says in its last sentence how it is checked.
        preview = f"{found[0]} {CHECKED}" if page == out / "index.html" else found[0]
        own = escape(_own_address(page, out), quote=True)
        for tag in (
            f'<link rel="canonical" href="{own}">',
            f'<meta property="og:url" content="{own}">',
            f'<meta property="og:image" content="{ADDRESS}apple-touch-icon.png">',
            f'<meta property="og:site_name" content="{NAME}">',
            f'<meta property="og:description" content="{preview}">',
            '<meta property="og:type" content="website">',
            '<meta name="twitter:card" content="summary">',
        ):
            assert head.count(tag) == 1, (page, tag)
        title = re.search(r"<title>(.*?)</title>", head)
        assert title is not None
        assert head.count(f'<meta property="og:title" content="{title.group(1)}">') == 1, page
    assert (out / "apple-touch-icon.png").is_file()
    # The pages of the menu each have a description of their own, and so has a question.
    assert len(described) >= len(PAGES)
    question = next(iter(sorted(out.glob("questions/*/*/*/*/index.html"))))
    assert ('<meta name="description" content="Integral calculus, ') in question.read_text(
        encoding="utf-8"
    )
    assert "a course question that at least one AI model answered wrongly." in (
        question.read_text(encoding="utf-8")
    )
    main_page = (out / "index.html").read_text(encoding="utf-8")
    assert "<title>Mostly Right: Which AI model gets course questions right?</title>" in main_page
    # It names the subjects that have an answer: here the one that the model was asked.
    assert (
        '<meta name="description" content="How often AI models answer course questions right, '
        'wrong or not at all, in integral calculus.">'
    ) in main_page
    # The list for search engines holds every page once, and nothing else.
    listed = re.findall(r"<loc>(.*?)</loc>", (out / "sitemap.xml").read_text(encoding="utf-8"))
    assert sorted(listed) == sorted(unescape(_own_address(page, out)) for page in pages)
    # A file robots.txt counts only at the top of a site, and this address is a folder.
    assert not (out / "robots.txt").exists()
    top = tmp_path / "top"
    _write_site(site_logs, top, "--address", "https://example.org/")
    assert (top / "robots.txt").read_text(encoding="utf-8") == (
        "User-agent: *\nAllow: /\n\nSitemap: https://example.org/sitemap.xml\n"
    )
    # Without an address there is nothing to list, and no page names an address.
    plain = tmp_path / "plain"
    _write_site(site_logs, plain, "--pages")
    assert not (plain / "sitemap.xml").exists() and not (plain / "robots.txt").exists()
    about = (plain / "about" / "index.html").read_text(encoding="utf-8")
    assert "canonical" not in about and "og:url" not in about and "ld+json" not in about
    assert f'<meta name="description" content="{escape(DESCRIPTION, quote=True)}">' not in about
    assert '<meta name="description" content="Mostly Right measures how often' in about


def test_the_address_of_a_page_goes_into_its_head_only() -> None:
    page = document("T &amp; t", "<main><title>no</title></main>", description='a "b" <c>')
    assert '<meta name="description" content="a &quot;b&quot; &lt;c&gt;">' in page
    assert '<meta property="og:title" content="T &amp; t">' in page
    assert addressed(page, None, "x/index.html") == page
    found = addressed(page, "https://example.org/a&b/", "x/index.html")
    assert found.count('<link rel="canonical" href="https://example.org/a&amp;b/x/">') == 1
    assert found.index("canonical") < found.index("<title>T &amp; t</title>")
    assert (
        found.replace(found[found.index('<link rel="canonical"') : found.index("<title>")], "")
        == page
    )
    assert document("T", "").count(escape(DESCRIPTION, quote=True)) == 2
    listed = sitemap(
        "https://example.org/", ["index.html", "a/index.html", "a/index.html", "b&c/index.html"]
    )
    assert listed.count("<url>") == 3
    assert (
        "<loc>https://example.org/</loc>" in listed
        and "<loc>https://example.org/a/</loc>" in listed
    )
    assert "<loc>https://example.org/b&amp;c/</loc>" in listed


def test_search_engines_are_told_what_the_guide_and_its_data_are(
    site_logs: Path, tmp_path: Path
) -> None:
    out = tmp_path / "site"
    day = _write_site(site_logs, out, "--address", ADDRESS, "--doi", DOI)
    found = {}
    for page in sorted(out.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', text)
        for block in blocks:
            assert "<" not in block
            found[page.relative_to(out).as_posix()] = json.loads(block)
        assert len(blocks) <= 1
    assert sorted(found) == ["data/index.html", "index.html"]
    site = found["index.html"]
    assert site["@type"] == "WebSite" and site["name"] == NAME and site["url"] == ADDRESS
    assert site["alternateName"] == TITLE and site["author"] == {
        "@type": "Person",
        "name": "A. Person",
    }
    data = found["data/index.html"]
    assert data["@context"] == "https://schema.org" and data["@type"] == "Dataset"
    assert data["url"] == f"{ADDRESS}data/" and data["license"] == LICENCE_LINK
    assert data["isAccessibleForFree"] is True and data["dateModified"] == day
    assert data["version"] == f"edition pilot, method {METHOD_VERSION}"
    assert 50 <= len(data["description"]) <= 5000 and "integral calculus" in data["description"]
    assert data["creator"] == {"@type": "Person", "name": "A. Person"}
    assert data["citation"] == f"https://doi.org/{DOI}"
    for file in data["distribution"]:
        assert file["contentUrl"].startswith(ADDRESS)
        assert (out / file["contentUrl"].removeprefix(ADDRESS)).is_file()


def test_readers_can_write_to_the_guide_when_it_gives_an_address(
    site_logs: Path, tmp_path: Path
) -> None:
    # What a message is about stands in its subject line, where the page knows it.
    links = {
        "about/index.html": mail_link(CONTACT),
        "cite/index.html": mail_link(CONTACT, f"How I use {NAME}"),
        "index.html": mail_link(CONTACT),
        "method/index.html": mail_link(CONTACT, f"Mistake in {NAME}"),
        "use/index.html": mail_link(CONTACT, f"{NAME} in a course"),
    }
    out = tmp_path / "site"
    _write_site(site_logs, out, "--address", ADDRESS, "--contact", CONTACT)
    texts = {
        page.relative_to(out).as_posix(): page.read_text(encoding="utf-8")
        for page in out.rglob("*.html")
    }
    assert {path for path, text in texts.items() if "mailto:" in text} == set(links)
    for path, link in links.items():
        assert texts[path].count("mailto:") == texts[path].count(link) == 1, path
    link = links["method/index.html"]
    method = (out / "method" / "index.html").read_text(encoding="utf-8")
    assert f"write to {link} and say which question it is." in method
    assert '<h2 id="mistakes">Mistakes</h2>' in method and "GitHub" not in method
    cite = (out / "cite" / "index.html").read_text(encoding="utf-8")
    assert '<h2 id="users">If you use the guide</h2>' in cite
    use = (out / "use" / "index.html").read_text(encoding="utf-8")
    assert (
        f"If you use the guide in a course, a line to {links['use/index.html']} is welcome" in use
    )
    # With the form as well, the page names both ways.
    both = render_site(collect(site_logs), None, site=Site(ADDRESS, FORM, CONTACT))
    assert (
        f"reports are public. A report can also be sent to {link}. Each report"
        in (both["method/index.html"])
    )
    # Without an address to write to, no page asks for mail.
    none = render_site(collect(site_logs), None, site=Site(ADDRESS))
    assert not [name for name, text in none.items() if "mailto:" in text or "welcome" in text]
    assert 'id="mistakes"' not in none["method/index.html"]
    assert 'id="users"' not in none["cite/index.html"]
    for bad in ("guide", "guide@example", "a b@example.org", "<x>@example.org", "@example.org"):
        with pytest.raises(SystemExit):
            _write_site(site_logs, tmp_path / "bad", "--contact", bad)


def test_the_page_cite_names_the_doi_of_the_program(site_logs: Path, tmp_path: Path) -> None:
    link = f"https://doi.org/{DOI}"
    report = collect(site_logs)
    pages = render_site(report, None, site=Site(ADDRESS, doi=DOI))
    cite = pages["cite/index.html"]
    assert f'under the DOI <a href="{link}" rel="noreferrer">{DOI}</a>.' in cite
    assert "There is no paper yet." in cite and "no DOI" not in cite
    assert [name for name, text in pages.items() if link in text] == [
        "data/index.html",
        "cite/index.html",
        "brief/index.html",
    ]
    plain = render_site(report, None, site=Site(ADDRESS))["cite/index.html"]
    assert "There is no paper and no DOI yet." in plain and 'id="program"' not in plain
    # The option takes a DOI with or without the address of its resolver.
    for given in (DOI, f"https://doi.org/{DOI}", f"doi:{DOI}"):
        out = tmp_path / f"site{len(given)}"
        _write_site(site_logs, out, "--doi", given)
        assert f'href="{link}"' in (out / "cite" / "index.html").read_text(encoding="utf-8")
    for bad in ("zenodo.1234567", "10.5281", "10.5281/", "https://example.org/10.5281/x y"):
        with pytest.raises(SystemExit):
            _write_site(site_logs, tmp_path / "bad", "--doi", bad)


def test_the_page_about_says_why_what_comes_next_and_what_the_pages_keep(
    site_logs: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "site"
    _write_site(site_logs, out, "--address", ADDRESS, "--contact", CONTACT)
    about = (out / "about" / "index.html").read_text(encoding="utf-8")
    assert (
        f'{MAIN}<section class="part"><div class="part-head"><h2>Why it exists</h2></div>'
        '<div class="part-body"><p>In a survey in '
    ) in about
    # The reason stands between the figures of the surveys and their sources (see test_about).
    assert f"</p><p>{escape(WHY)}</p><p>Sources, read on " in about
    who = '</div></section><section class="part"><div class="part-head"><h2>Who makes it</h2></div>'
    assert about.index(escape(WHY)) < about.index(who)
    assert "<p>Mostly Right is made by A. Person.</p>" in about
    # The steps of the plan are those of one guide: the one here is another, and lists none.
    assert 'id="next"' not in about and 'id="kept"' not in about
    pages = render_site(collect(site_logs), None, site=Site(HOME), author="A. Person")
    about = pages["about/index.html"]
    # What comes next is listed where there is a step, and left out where there is none.
    steps = plan()
    assert ('<h2 id="next">What comes next</h2>' in about) == bool(steps)
    assert ('<ul class="next-steps">' in about) == bool(steps)
    for step in steps:
        assert f"<li><strong>{escape(step.when)}.</strong> {escape(step.text)}</li>" in about
    assert about.count('<a href="../method/#changes">What changed</a>') == bool(steps or kept())
    privacy = '<h2 id="privacy">Privacy</h2></div><div class="part-body">'
    assert f"{privacy}<p>{escape(PRIVACY)}</p></div></section>" in about
    order = [about.index(f"<h2{mark}") for mark in (">Why", ">Who", ">How it works")]
    assert order == sorted(order)
    ahead = [Step(when="March 2027", text="Questions of a <new> kind."), Step("Later", "More.")]
    monkeypatch.setattr("mostlyright.site.plan", lambda: ahead)
    monkeypatch.setattr("mostlyright.site.kept", list)
    pages = render_site(collect(site_logs), None, site=Site(HOME), author="A. Person")
    listed = pages["about/index.html"]
    assert (
        '<h2 id="next">What comes next</h2></div><div class="part-body"><ul class="next-steps">'
        "<li><strong>March 2027.</strong> Questions of a "
        "&lt;new&gt; kind.</li><li><strong>Later.</strong> More.</li></ul><p>What was done is "
        'listed, with its date, under <a href="../method/#changes">What changed</a>.</p>'
    ) in listed
    order = [listed.index(f"<h2{mark}") for mark in (">Why", ">Who", ' id="next"', ">How it")]
    assert order == sorted(order)
    # What the page says about privacy holds for every page: nothing is stored in the
    # browser, nothing is loaded from elsewhere and nothing is sent.
    for page in out.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        for absent in (
            "localStorage",
            "sessionStorage",
            "indexedDB",
            "document.cookie",
            "fetch(",
            "XMLHttpRequest",
            "sendBeacon",
            "WebSocket",
            "EventSource",
            "<iframe",
            "<img",
            "@import",
            " action=",
        ):
            assert absent not in text, (page, absent)
        # The only form is that of the page "Check an answer": a box for an answer is none.
        # No field of the form has a name, so a browser has nothing to send even if it were
        # submitted.
        forms = re.findall(r"<form.*?</form>", text, flags=re.DOTALL)
        assert len(forms) == text.count("<form"), page
        for form in forms:
            assert form.startswith('<form class="verify-form">')
            assert " name=" not in form, (page, form[:200])
        # The only fields with a name choose the kind of exercise on that page; they
        # stand outside its form, so they belong to no form at all.
        outside = text
        for form in forms:
            outside = outside.replace(form, "")
        for field in re.findall(r"<input[^>]*>", outside):
            assert " name=" not in field or field.startswith('<input type="radio" name="kind" '), (
                page,
                field,
            )
            assert " form=" not in field, (page, field)


def test_the_page_about_shows_the_words_of_its_author_as_they_are(
    site_logs: Path, tmp_path: Path
) -> None:
    def written(name: str, *extra: str) -> dict[str, str]:
        out = tmp_path / name
        _write_site(site_logs, out, "--address", ADDRESS, *extra)
        return {
            page.relative_to(out).as_posix(): page.read_text(encoding="utf-8")
            for page in out.rglob("*.html")
        }

    plain = written("plain")
    noted = written("noted", "--author-note", " Teaches <algebra> & likes\n  proofs. ")
    # A paragraph of its own under the name, with every sign of the text shown as it was given.
    made = "<p>Mostly Right is made by A. Person.</p>"
    words = "<p>Teaches &lt;algebra&gt; &amp; likes proofs.</p>"
    who = '<h2>Who makes it</h2></div><div class="part-body">'
    about = noted["about/index.html"]
    assert f"{who}{made}{words}" in about and about.count(words) == 1
    assert f"{made}{words}" in noted["brief/index.html"]
    # Without the option the pages are the ones without the words, and no other page has them.
    assert plain == {path: text.replace(words, "") for path, text in noted.items()}
    changed = [path for path in noted if noted[path] != plain[path]]
    assert sorted(changed) == ["about/index.html", "brief/index.html"]
    # The words need no name beside them, and the option alone asks for the pages.
    alone = render_site(collect(site_logs), None, site=Site(author_note="Words."))
    assert f"{who}<p>Words.</p></div>" in alone["about/index.html"]
    out = tmp_path / "alone"
    assert main(["report", str(site_logs), "--out", str(out), "--author-note", "Words."]) == 0
    assert "<p>Words.</p>" in (out / "about" / "index.html").read_text(encoding="utf-8")
    for bad in ("", " \n "):
        with pytest.raises(SystemExit):
            _write_site(site_logs, tmp_path / "bad", "--author-note", bad)
    assert not (tmp_path / "bad").exists()


def test_the_page_about_says_what_the_web_server_notes_only_when_visits_are_counted(
    site_logs: Path, tmp_path: Path
) -> None:
    # Without the option the pages say nothing of a count: nothing is noted.
    plain = tmp_path / "plain"
    _write_site(site_logs, plain, "--address", ADDRESS)
    assert "the web server notes" not in (plain / "about" / "index.html").read_text(
        encoding="utf-8"
    )

    counted = tmp_path / "counted"
    _write_site(site_logs, counted, "--address", ADDRESS, "--counts-visits")
    about = (counted / "about" / "index.html").read_text(encoding="utf-8")
    assert (
        '<h2 id="privacy">Privacy</h2></div><div class="part-body">'
        f"<p>{escape(PRIVACY)}</p>{visits_note()}</div></section>"
    ) in about
    # The paragraph names what a note holds, how long it is kept and what stays.
    for said in (
        "for one day",
        "the time, the page or file that was asked for and whether it was found, the site that "
        "linked to it, the name that the browser or other program gives itself, and",
        "the network of the address, which is the address without its last part",
        "are counted by page or file, by linking site and by the kind or name of the program "
        "that asked (such as a browser, a search engine’s robot, a feed reader or a script), "
        "and deleted.",
        "Only the counts are kept, and with them the number of subscribers that a feed reader "
        "states in its name.",
    ):
        assert said in unescape(visits_note())
    # Without a table of countries the page speaks of no country.
    assert "countr" not in visits_note()
    # Only the page About differs between the two sites.
    differing = sorted(
        page.relative_to(counted).as_posix()
        for page in counted.rglob("*")
        if page.is_file() and page.read_bytes() != (plain / page.relative_to(counted)).read_bytes()
    )
    assert differing == ["about/index.html"]


def test_counting_visits_alone_asks_for_the_pages(site_logs: Path, tmp_path: Path) -> None:
    out = tmp_path / "site"
    _write_site(site_logs, out, "--counts-visits")
    assert VISITS.format(how=BY_PAGE) in unescape(
        (out / "about" / "index.html").read_text(encoding="utf-8")
    )


TABLE = "IP Geolocation by DB-IP=https://db-ip.com"


def test_the_page_about_names_the_source_of_the_table_of_countries(
    site_logs: Path, tmp_path: Path
) -> None:
    counted = tmp_path / "counted"
    _write_site(site_logs, counted, "--address", ADDRESS, "--counts-visits")
    named = tmp_path / "named"
    _write_site(site_logs, named, "--address", ADDRESS, "--counts-visits", "--country-table", TABLE)
    about = (named / "about" / "index.html").read_text(encoding="utf-8")
    assert (
        '<h2 id="privacy">Privacy</h2></div><div class="part-body">'
        f"<p>{escape(PRIVACY)}</p>"
        f"<p>{escape(VISITS.format(how=BY_COUNTRY))} The country of a network is looked up on "
        'the server itself, in a table (<a href="https://db-ip.com">IP Geolocation by DB-IP</a>); '
        "its maker has no part in the guide and learns nothing of a visit.</p></div></section>"
    ) in about
    assert (
        "are counted by page or file, by country, by linking site and by the kind or name of the "
        "program that asked (such as a browser, a search engine’s robot, a feed reader or a "
        "script), and deleted."
    ) in unescape(about)
    # Only the page About differs from the site whose count has no table.
    differing = sorted(
        page.relative_to(named).as_posix()
        for page in named.rglob("*")
        if page.is_file() and page.read_bytes() != (counted / page.relative_to(named)).read_bytes()
    )
    assert differing == ["about/index.html"]

    # Where no visit is counted, no table is used: the option alone says nothing.
    alone = tmp_path / "alone"
    _write_site(site_logs, alone, "--address", ADDRESS, "--country-table", TABLE)
    plain = tmp_path / "plain"
    _write_site(site_logs, plain, "--address", ADDRESS)
    assert (alone / "about" / "index.html").read_bytes() == (
        plain / "about" / "index.html"
    ).read_bytes()


def test_the_page_about_names_everything_by_which_visits_are_counted() -> None:
    # A list that the counts of a day gain needs its words in the paragraph, and here.
    record = Day().record("2026-12-25", None)
    groups = [record, *(value for value in record.values() if isinstance(value, dict))]
    lists = {key for group in groups for key, value in group.items() if isinstance(value, dict)}
    words = {
        "by page": {"pages"},
        "or file": {"files"},
        "by country": {"countries", "networks_by_country"},
        "by linking site": {"linked_from"},
        "by the kind or name of the program that asked": {
            *("browsers", "robots", "programs", "feed_readers"),
            *("kinds", "networks_by_kind"),
        },
        "the number of subscribers that a feed reader states in its name": {"subscribers"},
    }
    assert lists == set().union(*words.values())
    for said in words:
        assert said in VISITS.format(how=BY_COUNTRY)
        assert (said in VISITS.format(how=BY_PAGE)) == (said != "by country")


@pytest.mark.parametrize("how", [BY_PAGE, BY_COUNTRY])
def test_what_visits_are_counted_by_stands_among_what_is_noted(how: str) -> None:
    noted, counted = VISITS.format(how=how).split("After midnight (UTC) ")
    itself = "the name that the browser or other program gives itself"
    for by, in_a_note in (
        ("by page or file", "the page or file that was asked for"),
        ("by linking site", "the site that linked to it"),
        ("by the kind or name of the program that asked (such as a browser, ", itself),
        ("a feed reader states in its name", itself),
    ):
        assert by in counted, by
        assert in_a_note in noted, in_a_note
    # The country is that of the network.
    assert ("by country" in counted) == (how == BY_COUNTRY)
    assert "the network of the address" in noted


def test_the_paragraph_on_visits_has_the_curly_apostrophe_of_the_pages() -> None:
    for note in (visits_note(), visits_note(("DB-IP", "https://db-ip.com"))):
        assert "a search engine’s robot" in note
        assert "'" not in unescape(note)


def test_the_count_of_visits_knows_every_data_file_of_the_guide(
    site_logs: Path, tmp_path: Path
) -> None:
    out = tmp_path / "site"
    _write_site(site_logs, out, "--address", ADDRESS, "--counts-visits")
    files = {path.relative_to(out).as_posix() for path in out.rglob("*") if path.is_file()}
    # What a browser fetches with a page, and what is written for search engines, is no data.
    others = {
        name
        for name in files
        if name.endswith(".html")
        or name.startswith("fonts/")
        or name in {"favicon.ico", "apple-touch-icon.png", "robots.txt", "sitemap.xml"}
    }
    data = files - others
    assert {"report.json", "report.md", "feed.xml", "editions/pilot.jsonl"} <= data
    assert any(name.startswith("logs/") for name in data)
    # A new data file needs its name in `visits.py`: until then the programs that fetch it are
    # counted among the robots.
    assert {name for name in files if data_file(f"/{name}")} == data


def test_the_source_of_a_table_is_escaped_on_the_page() -> None:
    note = visits_note(("A & B <i>", "https://example.org/?a=1&b=2"))
    assert '(<a href="https://example.org/?a=1&amp;b=2">A &amp; B &lt;i&gt;</a>)' in note


@pytest.mark.parametrize(
    "value",
    [
        "DB-IP",
        "=https://db-ip.com",
        "DB-IP=",
        "DB-IP=http://db-ip.com",
        "DB-IP=db-ip.com",
        'DB-IP=https://db-ip.com/"onclick',
        "DB-IP=https://db-ip.com/ x",
    ],
)
def test_a_source_of_a_table_needs_a_name_and_an_https_address(
    value: str, site_logs: Path, tmp_path: Path
) -> None:
    arguments = ["report", str(site_logs), "--out", str(tmp_path / "site"), "--counts-visits"]
    with pytest.raises(SystemExit) as stopped:
        main([*arguments, "--country-table", value])
    assert stopped.value.code == 2
    assert not (tmp_path / "site").exists()


def test_a_subject_page_names_the_us_courses_of_its_topics(site_logs: Path) -> None:
    report = collect(site_logs)
    others = {
        *UNIT_SUBJECT_TEMPLATES,
        *GEOMETRY_SUBJECT_TEMPLATES,
        *STATISTICS_SUBJECT_TEMPLATES,
    }
    assert set(US_COURSES) == set(SUBJECT_TEMPLATES) | others
    for key, sentence in US_COURSES.items():
        # The topics of geometry belong to a course at school first.
        school = "In the US these topics usually belong to high-school Geometry, and colleges "
        college = "In US colleges these topics usually belong to "
        assert sentence.startswith(school if key in GEOMETRY_SUBJECT_TEMPLATES else college)
    pages = render_site(report, None, site=Site(ADDRESS))
    page = pages["subjects/integral_calc/index.html"]
    assert (
        "improper integrals. In US colleges these topics usually belong to Calculus I and "
        "Calculus II.</p>"
    ) in page
    # The description of the page for search engines is its lead, with the name of the subject.
    assert (
        '<meta name="description" content="How often each AI model answered the 200 questions '
        "in Integral calculus right, wrong or not at all."
    ) in page


def test_the_page_on_use_has_a_text_for_a_syllabus(site_logs: Path) -> None:
    report = collect(site_logs)
    use = render_site(report, None, site=Site(ADDRESS))["use/index.html"]
    assert '<h2 id="syllabus">A text for your syllabus</h2>' in use
    words = re.search(r'<pre class="prompt-words" id="syllabus-words">(.*?)</pre>', use)
    assert words is not None
    assert f"Mostly Right ({ADDRESS}) measures, subject by subject," in words.group(1)
    assert '<button type="button" data-copy="syllabus-words" hidden>Copy the text</button>' in use
    assert use.index('id="syllabus"') < use.index('id="own"')
    # The button copies with the script that the page then carries.
    assert COPY_SCRIPT in use and CHECK_SCRIPT not in use
    plain = render_site(report, None, site=Site())["use/index.html"]
    assert "Mostly Right measures, subject by subject," in plain and "example.org" not in plain


def test_a_teacher_is_told_that_the_pages_do_not_open_in_the_frame_of_a_course_site(
    site_logs: Path,
) -> None:
    report = collect(site_logs)
    use = render_site(report, None, site=Site(ADDRESS))["use/index.html"]
    # The sentence is true as long as the web server sends the policy that forbids it.
    server = (ROOT / "deploy" / "Caddyfile.example").read_text(encoding="utf-8")
    [policy] = re.findall(r'^ *Content-Security-Policy "([^"]*)"$', server, re.MULTILINE)
    forbidden = "frame-ancestors 'none'" in [rule.strip() for rule in policy.split(";")]
    advice = (
        "<li>In a course site (a learning management system), set the link to open in a new tab. "
        "The pages of the guide do not open inside the frame of another site, so a link that "
        "opens inside the course site shows an error or an empty box instead of the page.</li>"
    )
    assert (advice in use) == forbidden and ("a new tab" in use) == forbidden
    # It follows the sentence that invites the link.
    assert f"You can put the link on a worksheet or a course page.</li>{advice}<li>" in use
    # A page without a public address has no link that a teacher could give to a class.
    plain = render_site(report, None, site=Site())["use/index.html"]
    assert "a new tab" not in plain and "or a course page.</li><li>" in plain


def test_many_unused_logs_are_listed_behind_a_click(site_logs: Path) -> None:
    report = collect(site_logs)
    assert report.skipped == []
    assert "not used" not in runs_section(report, None)

    def with_skipped(count: int) -> str:
        logs = [
            {"log": f"log-{number}.eval", "why": "it holds no scored answer"}
            for number in range(count)
        ]
        report.skipped[:] = logs
        try:
            return runs_section(report, None)
        finally:
            report.skipped.clear()

    few = with_skipped(SKIPPED_SHOWN)
    assert "<p>Logs in the folder that were not used:</p><ul><li><code>log-0.eval</code>" in few
    assert "<details>" not in few.split("not used", 1)[1]
    many = with_skipped(SKIPPED_SHOWN + 1)
    assert (
        f"<details><summary>{SKIPPED_SHOWN + 1} logs in the folder were not used</summary>"
        "<ul><li><code>log-0.eval</code>: it holds no scored answer.</li>"
    ) in many
    assert many.count("<li><code>log-") == SKIPPED_SHOWN + 1
