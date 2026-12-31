"""The e-mail address of the guide: where the pages give it, and that they are unchanged without it.

The address, the forms, the readers' questions, the course and the results in this module are
invented: test data only.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from datetime import date, timedelta
from html import escape, unescape
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from mostlyright.cli import main
from mostlyright.courses import load_courses
from mostlyright.daily import Daily, GraphQuestion, PictureQuestion, Reply, build_daily
from mostlyright.edition import load_edition
from mostlyright.graphs import graph_exercises
from mostlyright.page import (
    Site,
    foot,
    mail_link,
    question_address,
    render_page,
    report_address,
    report_note,
)
from mostlyright.pictures import exercises
from mostlyright.readers import load_batches
from mostlyright.report import Report, collect, read_parts, utc_day
from mostlyright.site import render_site

from .test_courses import COURSE, withdraw_course, write_course
from .test_courses import withdraw as withdraw_exercises
from .test_readers import FIRST, withdraw, write_batch
from .test_readers_pages import _missing, _Read

ADDRESS = "https://example.org/guide/"
CONTACT = "guide@example.org"
CODE = "https://example.org/code"
#: The address of the form for a mistake, with a sign that an attribute has to escape.
MISTAKE = "https://example.org/new?template=mistake.yml&labels=mistake"
#: The site with every form, as the guide has them; and the same with the address.
FORMS = Site(
    ADDRESS,
    MISTAKE,
    question_link="https://example.org/new?template=question.yml",
    course_link="https://example.org/new?template=course.yml",
    users_link="https://example.org/new?template=use.yml",
)
WITH = replace(FORMS, contact=CONTACT)
ABOUT, METHOD = "about/index.html", "method/index.html"
READERS, COURSES = "readers/index.html", "courses/index.html"
PRACTICE = "subjects/algebra/practice/index.html"

#: A link that opens a message to the address, with what it writes into the subject line.
_MAIL = rf'<a href="mailto:{re.escape(CONTACT)}(\?[^"]*)?">{re.escape(CONTACT)}</a>'

#: What the pages say of the address when they have every form, and nothing else of them.
_ADDED = (
    r'<li><a href="(?:\.\./)*about/#contact">Contact</a></li>',
    r'(?<=aria-label="More about the guide"><ul) style="column-gap:1\.5rem"(?=>)',
    rf'<p id="contact">Questions, corrections and a word on how you use the guide are welcome at '
    rf"{_MAIL}\.</p>",
    rf" Questions, corrections and a word on how you use the guide are welcome at {_MAIL}\.",
    rf" No account\? Write to {_MAIL} and give the identifier of the question: [a-z0-9/_-]+\.",
    r'<p class="report-mistake">To report a mistake without a GitHub account, write to '
    rf"{_MAIL} and copy the question and the line with its right answer into your message\.</p>",
    rf'<p class="built">Without a GitHub account, write to {_MAIL} first\.</p>',
    r" or, if you have none, to the address at the top of this page(?=\.</li>)",
    rf" A report can also be sent to {_MAIL}\.",
    rf" Without an account, a line to {_MAIL} is welcome too: say which course it is, and where, "
    r"if you may\.",
    rf" Without an account, a line to {_MAIL} is welcome too: say which course, paper or product "
    r"it is, if you may\.",
)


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
def guide(logs: Path, tmp_path_factory: pytest.TempPathFactory) -> tuple[Report, Daily]:
    """A guide with every kind of page: a question withdrawn, and courses withdrawn or not."""
    folder = tmp_path_factory.mktemp("sent")
    whole = COURSE.replace("course-0001", "course-0002")
    each = withdraw_exercises(
        COURSE.replace("course-0001", "course-0003"), dict.fromkeys(range(1, 6), "It was wrong.")
    )
    courses = [
        write_course(folder, COURSE),
        write_course(folder, withdraw_course(whole), "course-0002"),
        write_course(folder, each, "course-0003"),
    ]
    batch = write_batch(folder, withdraw(FIRST, {2: "It was wrong."}))
    report = collect(
        logs,
        edition="demo",
        readers=load_batches([str(batch)]),
        courses=load_courses([str(path) for path in courses]),
    )
    # The other sets stand in a report under the names of their parts.  One of them has the
    # questions of a subject again, as questions of physics, which the guide itself has not.
    [subject] = [found for found in report.subjects if found["key"] == "algebra"]
    physics = {**subject, "key": "physics", "name": "Physics"}
    report = replace(
        report,
        harder=replace(report, condition=replace(report.condition, edition="demo-harder")),
        units=replace(
            report,
            condition=replace(report.condition, edition="demo-units"),
            subjects=[physics],
        ),
    )
    daily = build_daily(read_parts(logs)[0], report, today=_day(logs), edition=load_edition("demo"))
    again = [
        replace(found, subject="physics") for found in daily.practice if found.subject == "algebra"
    ]
    pilot = load_edition("pilot")
    given = (Reply("m", "incorrect", "1", ""),)
    daily = replace(
        daily,
        practice=(*daily.practice, *again),
        all_questions={**daily.all_questions, "harder": daily.practice},
        pictures=tuple(PictureQuestion(found, given, ()) for found in exercises(pilot)[:2]),
        graphs=tuple(GraphQuestion(found, given, ()) for found in graph_exercises(pilot)[:2]),
    )
    return report, daily


def _pages(guide: tuple[Report, Daily], site: Site) -> dict[str, str]:
    """Return every page of the guide, the main page too."""
    report, daily = guide
    given = {"site": site, "author": "A. Person", "code_link": CODE}
    pages = render_site(report, daily, logs=True, edition_files=("",), **given)
    return {"index.html": render_page(report, daily=daily, **given), **pages}


@pytest.fixture(scope="module")
def pages(guide: tuple[Report, Daily]) -> dict[str, str]:
    return _pages(guide, WITH)


def _subjects(page: str) -> list[str]:
    """Return the subject line that each link to the address writes, empty without one."""
    found = []
    for query in re.findall(_MAIL, page):
        given = parse_qs(unescape(query).removeprefix("?"), strict_parsing=bool(query))
        assert set(given) <= {"subject"}
        found.append("".join(given.get("subject", [])))
    # No other link opens a message.
    assert page.count("mailto:") == len(found)
    return found


# --------------------------------------------------------------------------
# The link
# --------------------------------------------------------------------------


def test_a_subject_is_written_into_the_link_in_signs_that_every_mail_program_reads() -> None:
    assert mail_link(CONTACT) == f'<a href="mailto:{CONTACT}">{CONTACT}</a>'
    subject = "Mistake in question pilot/algebra/determinant/017 & 100% of <it>?"
    link = mail_link(CONTACT, subject)
    [address] = re.findall(r'^<a href="([^"]+)">guide@example\.org</a>$', link)
    query = urlsplit(unescape(address)).query
    # A space is %20: a mail program shows a plus sign as it is.
    assert re.fullmatch(r"subject=(?:[A-Za-z0-9._~-]|%[0-9A-F]{2})+", query)
    assert unquote(query) == f"subject={subject}" and "%20in%20question%20pilot%2F" in query


# --------------------------------------------------------------------------
# Without the address
# --------------------------------------------------------------------------


def test_without_the_address_every_page_is_the_one_without_its_words(
    guide: tuple[Report, Daily], pages: dict[str, str]
) -> None:
    before = _pages(guide, FORMS)
    assert set(before) == set(pages)
    used: Counter[str] = Counter()
    for path, page in pages.items():
        left = page
        for words in _ADDED:
            left, count = re.subn(words, "", left)
            used[words] += bool(count)
        assert left == before[path], path
        assert "mailto:" not in left and "#contact" not in left and 'id="contact"' not in left
    # Every one of the words stands on some page, and the link to the address on all of them.
    assert all(used[words] for words in _ADDED), used
    assert used[_ADDED[0]] == len(pages)


def test_the_words_without_the_address_are_the_ones_of_the_guide_so_far(
    guide: tuple[Report, Daily],
) -> None:
    pages = _pages(guide, FORMS)
    key = guide[1].question.id  # type: ignore[union-attr]
    address = escape(report_address(MISTAKE, key), quote=True)
    assert (
        '<p class="report-mistake">Is the right answer, a verdict or the question itself wrong? '
        f'<a href="{address}">Report the mistake on GitHub</a>. You need a GitHub account, and '
        "reports are public.</p></div></details>"
    ) in pages[f"{question_address(key)}index.html"]
    assert (
        '<li><a href="../about/">About</a></li><li><a href="https://example.org/code">Code</a></li>'
        "</ul></nav>"
    ) in pages[ABOUT]
    for path, words in (
        (READERS, "It takes a few minutes and needs an account at GitHub.</p>"),
        (COURSES, "question file. It needs an account at GitHub.</p>"),
    ):
        assert re.search(
            rf'{re.escape(words)}<p class="so-far">[^<]*</p></div></header>', pages[path]
        )
    # The buttons are the last thing in the box of a practice page.
    assert 'class="practice-next">Next question</button></p></div><noscript>' in pages[PRACTICE]


# --------------------------------------------------------------------------
# With the address
# --------------------------------------------------------------------------


def test_every_page_that_asks_for_an_account_gives_the_address_once(pages: dict[str, str]) -> None:
    asking = {
        path for path, text in pages.items() if re.search(r"GitHub account|account at GitHub", text)
    }
    given = {path for path, text in pages.items() if len(_subjects(text)) == 1}
    # On no page more than once: an address on each of many lines would only draw spam.
    assert all(len(_subjects(text)) <= 1 for text in pages.values())
    # About is the page where a reader looks for it.
    assert given == asking | {ABOUT}
    kinds = {re.sub(r"\d+", "N", path) for path in asking}
    assert {"index.html", METHOD, READERS, COURSES, PRACTICE, "use/index.html"} <= kinds
    assert {"cite/index.html", "readers/N/index.html", "courses/N/index.html"} <= kinds
    assert {"pictures/index.html", "graphs/index.html"} <= kinds
    assert {
        "subjects/algebra/practice/harder/index.html",
        "subjects/physics/practice/index.html",
    } <= kinds


def test_the_foot_of_every_page_leads_to_the_sentence_with_the_address(
    pages: dict[str, str],
) -> None:
    ids = {path: _Read(page).ids for path, page in pages.items()}
    for path, page in pages.items():
        root = "../" * path.count("/")
        assert (
            f'<li><a href="{root}about/">About</a></li>'
            f'<li><a href="{root}about/#contact">Contact</a></li>'
            f'<li><a href="{CODE}">Code</a></li></ul></nav></div></footer>'
        ) in page, path
    assert ids[ABOUT].count("contact") == 1
    assert list(_missing(pages, ids, ("index.html", ABOUT, PRACTICE))) == []
    # A reader without a mail program reads the address there.
    [sentence] = re.findall(r'<p id="contact">(.*?)</p>', pages[ABOUT])
    assert re.sub(r"<[^>]+>", "", sentence) == (
        f"Questions, corrections and a word on how you use the guide are welcome at {CONTACT}."
    )
    # Without the code of the guide the link is the last one.
    assert foot("", contact=CONTACT).endswith(
        '<li><a href="about/#contact">Contact</a></li></ul></nav></div></footer>'
    )
    assert "Contact" not in foot("") and "Contact" not in foot("", code_link=CODE)
    # Six links, and only six, have less room between them: so they stay beside the text.
    closer = '<ul style="column-gap:1.5rem">'
    assert all(page.count(closer) == 1 for page in pages.values())
    assert closer not in foot("", contact=CONTACT) + foot("", code_link=CODE)


def test_the_page_of_one_question_gives_its_identifier_with_the_address(
    guide: tuple[Report, Daily], pages: dict[str, str]
) -> None:
    report, daily = guide
    assert report.readers is not None
    single = {f"{question_address(key)}index.html": key for key in daily.questions}
    single |= {
        f"readers/{sent.number}/index.html": sent.question.id
        for sent in report.readers.questions
        if not sent.withdrawn
    }
    assert len(single) == len(daily.questions) + 4
    for path, key in single.items():
        assert _subjects(pages[path]) == [f"Mistake in question {key}"], path
        assert (
            "You need a GitHub account, and reports are public. No account? Write to <a "
        ) in pages[path], path
        # In words too: who copies the address into a message has no subject line from the link.
        assert (
            f"</a> and give the identifier of the question: {escape(key)}.</p></div></details>"
        ) in pages[path], path
    # The page of a withdrawn question takes no report, so it asks for none.
    [gone] = [sent.number for sent in report.readers.questions if sent.withdrawn]
    page = pages[f"readers/{gone}/index.html"]
    assert _subjects(page) == [] and 'class="report-mistake"' not in page


def test_a_page_with_many_questions_says_it_once_under_them(pages: dict[str, str]) -> None:
    note = report_note(MISTAKE, CONTACT)
    assert note == (
        '<p class="report-mistake">To report a mistake without a GitHub account, write to '
        f"{mail_link(CONTACT, 'Mistake in a question of Mostly Right')} and copy the question and "
        "the line with its right answer into your message.</p>"
    )
    line = "Report the mistake on GitHub</a>."
    many = {path: page for path, page in pages.items() if note in page}
    assert many
    for path, page in many.items():
        assert page.count(note) == 1 and page.index(note) > page.rindex(line), path
        # The lines of the questions are the same as without the address.
        assert "No account?" not in page, path
    boxes = [path for path in many if not path.startswith("courses/")]
    assert {"pictures/index.html", "graphs/index.html", PRACTICE} <= set(boxes)
    for path in boxes:
        # In the box of the questions, under the buttons that step through them.
        assert f"Next question</button></p>{note}</div><noscript>" in many[path], path
    # The page of a course has it under its last list; a course whose exercises were all
    # withdrawn, as a whole or one by one, has no line to report a mistake, and so not this.
    assert [path for path in many if path.startswith("courses/")] == ["courses/1/index.html"]
    assert f"</ol>{note}</div></section>" in many["courses/1/index.html"]
    for path in ("courses/2/index.html", "courses/3/index.html"):
        assert line not in pages[path] and _subjects(pages[path]) == [], path


def test_what_a_reader_is_told_to_copy_says_which_question_of_the_page_it_is(
    guide: tuple[Report, Daily],
) -> None:
    # A page with many questions shows no identifier.  Here it has all pictures and all graphs.
    report, daily = guide
    pilot, given = load_edition("pilot"), (Reply("m", "incorrect", "1", ""),)
    daily = replace(
        daily,
        pictures=tuple(PictureQuestion(found, given, ()) for found in exercises(pilot)),
        graphs=tuple(GraphQuestion(found, given, ()) for found in graph_exercises(pilot)),
    )
    found = {
        path: re.findall(r"<article .*?</article>", page, flags=re.DOTALL)
        for path, page in _pages((report, daily), WITH).items()
        if f"</button></p>{report_note(MISTAKE, CONTACT)}" in page
    }
    copied = {
        path: [
            (
                # The text of the question alone, without its heading and its picture.
                *(
                    re.sub(r"<svg.*?</svg>|<[^>]+>", "", block)
                    for block in re.findall(r'(?s)<div class="exercise">(.*?)</p></div>', article)
                ),
                *re.findall(r'<p class="right">(The right answer is .*?)</p>', article),
            )
            for article in articles
        ]
        for path, articles in found.items()
    }
    assert len(copied["pictures/index.html"]) == len(copied["graphs/index.html"]) == 120
    assert PRACTICE in copied
    for path, shown in copied.items():
        assert all(len(pair) == 2 for pair in shown) and len(set(shown)) == len(shown), path
    # The question alone would not do: many pictures share its words.
    for path in ("pictures/index.html", "graphs/index.html"):
        assert len({words for words, _ in copied[path]}) < len(copied[path]), path


def test_the_pages_that_ask_for_a_question_and_a_course_name_the_other_way(
    guide: tuple[Report, Daily], pages: dict[str, str]
) -> None:
    for path, subject in (
        (READERS, "A question for Mostly Right"),
        (COURSES, "A course for Mostly Right"),
    ):
        line = (
            '<p class="built">Without a GitHub account, write to '
            f"{mail_link(CONTACT, subject)} first.</p>"
        )
        # Outside of the yellow box, which is one link as a whole and would cover the address.
        [box] = re.findall(r'<p class="go">.*?</p>', pages[path])
        assert "mailto:" not in box and pages[path].index(line) > pages[path].index(box), path
        assert re.search(
            rf'<p class="so-far">[^<]*</p>{re.escape(line)}</div></header>', pages[path]
        )
    # Without a form the two pages ask for nothing, and name no way to send it.
    only = _pages(guide, Site(ADDRESS, MISTAKE, CONTACT))
    for path in (READERS, COURSES):
        assert _subjects(only[path]) == [] and "account" not in only[path], path


def test_a_sender_without_an_account_learns_where_to_ask_for_a_withdrawal(
    guide: tuple[Report, Daily], pages: dict[str, str]
) -> None:
    ask = "To ask for a withdrawal or to have your name taken off, write in your entry at GitHub"
    without = _pages(guide, FORMS)
    # The form can be closed again when questions are here: then no address is on these pages.
    closed = _pages(guide, Site(ADDRESS, MISTAKE, CONTACT))
    top = " or, if you have none, to the address at the top of this page"
    about = (
        ' or, if you have none, to the address on the page <a href="../about/#contact">About</a>'
    )
    for path in (READERS, COURSES):
        for state, words in ((without, ""), (pages, top), (closed, about)):
            rules = re.findall(r"<li>([^\n]*?)</li>", state[path])
            [rule] = [item for item in rules if ask in item]
            assert rule.endswith(f"{ask}{words}."), path
        # The address is where the rule says that it is: above it, and in the head of the page.
        head = pages[path].split("</header>")[0]
        assert len(_subjects(head)) == 1 and ask not in head, path
        assert not _subjects(closed[path]), path
    assert _subjects(closed[ABOUT]) == [""] and 'id="contact"' in closed[ABOUT]


def _states() -> Iterator[tuple[str, Site, list[str], int]]:
    """Yield the four states of the form for a mistake and the address: what Method and a
    question then say, as subjects, and how many pages have a line on reporting a mistake."""
    method, question = "Mistake in Mostly Right", "Mistake in question "
    yield "neither", Site(ADDRESS), [], 0
    yield "form only", Site(ADDRESS, MISTAKE), [], 1
    yield "address only", Site(ADDRESS, contact=CONTACT), [method], 0
    yield "both", Site(ADDRESS, MISTAKE, CONTACT), [method, question], 1


@pytest.mark.parametrize("state", list(_states()), ids=lambda state: state[0])
def test_a_mistake_can_be_reported_in_the_ways_that_there_are(
    guide: tuple[Report, Daily], state: tuple[str, Site, list[str], int]
) -> None:
    _, site, subjects, lines = state
    found = _pages(guide, site)
    key = guide[1].question.id  # type: ignore[union-attr]
    question = found[f"{question_address(key)}index.html"]
    assert _subjects(found[METHOD]) == subjects[:1]
    assert _subjects(question) == [f"{subject}{key}" for subject in subjects[1:]]
    assert question.count('class="report-mistake"') == lines
    # Without the form no line speaks of an account, so none names a way without it.
    assert bool(lines) == ("GitHub account" in question)
    assert report_note(site.report_link, site.contact) == (
        report_note(MISTAKE, CONTACT) if lines and site.contact else ""
    )
    if site.contact and not site.report_link:
        words = f"write to {mail_link(CONTACT, subjects[0])} and say which question it is."
        assert words in found[METHOD]


def test_the_option_writes_the_address_and_no_other_page(logs: Path, tmp_path: Path) -> None:
    def written(name: str, *extra: str) -> dict[str, bytes]:
        out = tmp_path / name
        arguments = ["report", str(logs), "--out", str(out), "--today", _day(logs)]
        assert main([*arguments, "--address", ADDRESS, "--report-link", MISTAKE, *extra]) == 0
        return {
            path.relative_to(out).as_posix(): path.read_bytes()
            for path in out.rglob("*")
            if path.is_file()
        }

    before, after = written("without"), written("with", "--contact", CONTACT)
    assert set(before) == set(after)
    # Every page has the link in its foot; what is no page of the guide stays as it is.
    changed = {path for path in before if before[path] != after[path]}
    assert changed == {path for path in before if path.endswith(".html")}
