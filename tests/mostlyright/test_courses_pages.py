"""The page that asks teachers for courses, the page of a course, and the links to them.

Every exercise, title, sender and address in this module is invented: test data, sent in by
nobody.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, replace
from datetime import date, timedelta
from html import escape, unescape
from pathlib import Path

import pytest

from mostlyright import site as site_module
from mostlyright.cli import main
from mostlyright.courses import load_courses
from mostlyright.daily import Daily, Reply, build_daily
from mostlyright.edition import load_edition
from mostlyright.mathml import text_with_math
from mostlyright.naming import HOME
from mostlyright.page import Site, banner, render_page
from mostlyright.question_file import (
    FILE_KINDS,
    QuestionFileError,
    parse_question_file,
    read_question_file,
)
from mostlyright.questions import subjects_of
from mostlyright.report import (
    CourseSecond,
    ReadersAnswer,
    Report,
    collect,
    read_parts,
    to_json,
    to_markdown,
    utc_day,
)
from mostlyright.site import (
    COURSE_FILE,
    COURSE_FILE_RULES,
    COURSE_PRIVATE,
    COURSE_RULES,
    COURSE_SHOW,
    COURSE_STEPS,
    COURSE_WITHDRAWING,
    PREPARE_ADDRESS,
    changes,
    render_site,
)

from .test_courses import COURSE, REASON, ask, withdraw, withdraw_course, write_course
from .test_readers_pages import _missing, _part, _Read

ROOT = Path(__file__).resolve().parents[2]
#: The address of a form with a sign that an attribute has to escape.
FORM = "https://example.org/new?template=course.yml&labels=course"
QUESTION_FORM = "https://example.org/new?template=question.yml"
REPORT_FORM = "https://example.org/new?template=mistake.yml"
CODE = "https://example.org/code"
SITE = Site("https://example.org/guide/", counts_visits=True)
WITH = replace(SITE, course_link=FORM)
COURSES = '<a href="../courses/">Courses</a>'
PAGE, FIRST = "courses/index.html", "courses/1/index.html"
#: The page that writes the question file for a teacher (test_prepare_page.py).
PREPARE = "courses/prepare/index.html"
USE, QUESTIONS, DATA = "use/index.html", "questions/index.html", "data/index.html"
LISTS, METHOD = "questions/all/index.html", "method/index.html"
#: How often the list of what changed at the guide, on the page Method, names the page Courses.
NOTED = sum(change.text.count("Courses") for change in changes())
TITLE = "Calculus &lt;1&gt;: practice &amp; revision"
#: A reason with signs that a page has to escape.
MARKED = "Its wording was wrong: <b>x < 1</b> & so on."
SAID = "Its wording was wrong: &lt;b&gt;x &lt; 1&lt;/b&gt; &amp; so on."


@dataclass(frozen=True)
class _Taken:
    """A report, with the courses that it names, and the questions of the day."""

    report: Report
    daily: Daily | None

    def pages(self, site: Site = WITH, code_link: str | None = CODE) -> dict[str, str]:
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


def _taken(logs: Path, *paths: Path) -> _Taken:
    report = collect(logs, edition="demo", courses=load_courses([str(path) for path in paths]))
    daily = build_daily(read_parts(logs)[0], report, today=_day(logs), edition=load_edition("demo"))
    return _Taken(report, daily)


@pytest.fixture(scope="module")
def taken(logs: Path, tmp_path_factory: pytest.TempPathFactory) -> dict[str, _Taken]:
    """The report without a course, and with one: unanswered, answered, and withdrawn in part
    and as a whole after its answers."""
    folder = tmp_path_factory.mktemp("taken")

    def copied(name: str) -> Path:
        found = folder / name / "logs"
        found.mkdir(parents=True)
        for log in logs.iterdir():
            (found / log.name).write_bytes(log.read_bytes())
        return found

    def answered(name: str, text: str = COURSE) -> tuple[Path, Path]:
        found, path = copied(name), write_course(folder / name, COURSE)
        ask(found, str(path), "mockllm/one", {1: "pi/3", 2: "UNKNOWN"}, frozenset({4, 5}))
        ask(found, str(path), "mockllm/two", {}, frozenset({1}))
        ask(found, str(path), "mockllm/three", {3: "<b>1</b>"}, None)
        path.with_suffix(".toml").write_text(text, encoding="utf-8")
        return found, path

    nobody = write_course(folder / "nobody", COURSE)
    second = COURSE.replace("course-0001", "course-0002").replace("practice &", "homework &")
    other = write_course(folder / "other", second, "course-0002")
    return {
        "no course": _Taken(collect(logs, edition="demo"), None),
        "nobody": _taken(copied("nobody"), nobody),
        "answered": _taken(*answered("answered")),
        "one withdrawn": _taken(*answered("one-withdrawn", withdraw(COURSE, {1: MARKED}))),
        "whole": _taken(*answered("whole", withdraw_course(withdraw(COURSE, {2: REASON}), MARKED))),
        "two courses": _taken(copied("two"), other, nobody),
    }


def _write(logs: Path, out: Path, *extra: str) -> dict[str, bytes]:
    """Write the guide and return its files by their path."""
    arguments = ["report", str(logs), "--out", str(out), "--today", _day(logs), "--every-day"]
    address = ["--address", str(SITE.address), "--edition", "demo"]
    assert main([*arguments, "--code-link", CODE, *address, *extra]) == 0
    return {
        path.relative_to(out).as_posix(): path.read_bytes()
        for path in out.rglob("*")
        if path.is_file()
    }


def _section(page: str, name: str) -> str:
    """Return a part of the page of a course, by its name."""
    [found] = re.findall(rf'<section class="part" id="{name}">.*?</section>', page, re.DOTALL)
    return found


def _exercise(page: str, number: int) -> str:
    """Return an exercise of the page of a course."""
    [found] = re.findall(rf'<li value="{number}" id="exercise-{number}">.*?</li>', page, re.DOTALL)
    return found


# --------------------------------------------------------------------------
# Without a course
# --------------------------------------------------------------------------


def test_the_option_adds_two_pages_and_changes_five(logs: Path, tmp_path: Path) -> None:
    before = _write(logs, tmp_path / "without")
    after = _write(logs, tmp_path / "with", "--course-link", FORM)
    assert set(after) - set(before) == {PAGE, PREPARE} and set(before) <= set(after)
    # What programs read of the results stays as it is, and the main page gains one link.
    assert {path for path in before if before[path] != after[path]} == {
        "index.html",
        USE,
        QUESTIONS,
        LISTS,
        "sitemap.xml",
    }
    for address in ("courses/", "courses/prepare/"):
        assert after["sitemap.xml"].decode().count(f"<loc>{SITE.address}{address}</loc>") == 1
    for path, content in before.items():
        for words in (b"courses/", b"Courses", b"course.yml", b"second-asking"):
            noted = NOTED if (path, words) == (METHOD, b"Courses") else 0
            assert content.count(words) == noted, (path, words)
    # The page Method lists what changed at the guide, and one change is the page Courses.
    assert b"A page Courses: " in before[METHOD]


def test_the_option_writes_the_pages_and_wants_a_whole_address(logs: Path, tmp_path: Path) -> None:
    arguments = ["report", str(logs), "--out", str(tmp_path / "site")]
    assert main([*arguments, "--course-link", FORM]) == 0
    assert (tmp_path / "site" / PAGE).is_file() and (tmp_path / "site" / USE).is_file()
    for bad in ("http://example.org/new", "https://example.org/new#top", "https://example.org/a b"):
        with pytest.raises(SystemExit):
            main([*arguments, "--course-link", bad])


def test_without_a_course_and_the_form_nothing_names_them(taken: dict[str, _Taken]) -> None:
    state = taken["no course"]
    pages = state.pages(SITE)
    assert not any(path.startswith("courses/") for path in pages)
    for path, page in pages.items():
        # Only the list of what changed at the guide, on the page Method, names the page.
        noted = NOTED if path == METHOD else 0
        assert "courses/" not in page and page.count("Courses") == noted, path
        assert "second-asking" not in page, path
    assert "A page Courses: " in pages[METHOD]
    assert state.report.courses is None
    assert "courses" not in to_json(state.report) and "Courses" not in to_markdown(state.report)


def test_the_main_page_gains_one_link_to_the_form_and_nothing_else(
    taken: dict[str, _Taken],
) -> None:
    plain = taken["no course"].report
    link = '<p><a href="courses/">Send in the exercises of a course</a></p>'
    for name, state in taken.items():
        without, asking = (
            {
                render_page(report, daily=state.daily, code_link=CODE, site=site)
                for report in (state.report, replace(state.report, courses=None))
            }
            for site in (SITE, WITH)
        )
        # A course that was taken in shows nowhere on it, with the form or without it.
        [page], [with_form] = without, asking
        assert with_form.count(link) == 1 and with_form.replace(link, "") == page, name
        # A course changes no table of the guide and no warning.
        assert state.report.models == plain.models and state.report.warnings == plain.warnings
        assert state.report.suggestion == plain.suggestion, name


# --------------------------------------------------------------------------
# The page that asks for courses
# --------------------------------------------------------------------------


def test_the_page_asks_for_courses_and_leads_to_the_form(taken: dict[str, _Taken]) -> None:
    page = taken["no course"].pages()[PAGE]
    assert "<title>Mostly Right: Courses</title>" in page
    assert '<body class="guide inner k-questions">' in page
    assert f'<link rel="canonical" href="{SITE.address}courses/">' in page
    lead = (
        "A teacher can send in the exercises of a whole course as one file, each exercise with "
        "its right answer. Every AI model of the guide is asked each of them, and the course "
        "gets a page of its own."
    )
    assert (
        '<div class="wrap"><nav class="trail" aria-label="Breadcrumb"><ol>'
        '<li><a href="../questions/">Questions</a></li></ol></nav>'
        f'<h1>Courses</h1><p class="lead">{lead}</p>'
        f'<p class="go"><a href="{escape(FORM, quote=True)}">Send in a course</a> as one '
        "question file. It needs an account at GitHub.</p>"
        '<p class="by-subject">No file yet? <a href="prepare/">Prepare your exercises</a> on a '
        "page that writes it for you.</p>"
        '<p class="so-far">No course has been added here yet: yours can be among the first.</p>'
        "</div></header>"
    ) in page
    assert "&amp;labels=" in page and FORM not in page
    assert page.count("aria-current=") == 1
    assert '<a href="../questions/" aria-current="true">Questions</a>' in page
    titles = [
        "How it works",
        "The question file",
        "What can be sent",
        "If the exercises must stay private",
        "What a course page shows",
        "Withdrawing",
    ]
    assert re.findall(r"<h2>(.*?)</h2>", page) == titles
    steps = "".join(f"<li>{item}</li>" for item in COURSE_STEPS)
    assert f'<ol class="steps">{steps}</ol>' in _part(page, "How it works")
    rules = "".join(f"<li>{item}</li>" for item in COURSE_RULES)
    assert f'<ul class="rules">{rules}</ul>' in _part(page, "What can be sent")
    private = _part(page, "If the exercises must stay private")
    assert f"<p>{COURSE_PRIVATE[0]}</p><p>{COURSE_PRIVATE[1]} <a href=" in private
    assert f'<a href="{CODE}#your-own-questions">The instructions are in the README' in private
    shown = "".join(f"<li>{item.format(minimum=100)}</li>" for item in COURSE_SHOW)
    assert f'<ul class="rules">{shown}</ul>' in _part(page, "What a course page shows")
    gone = "".join(f"<li>{item}</li>" for item in COURSE_WITHDRAWING)
    assert f'<ul class="rules">{gone}</ul>' in _part(page, "Withdrawing")
    assert (len(COURSE_STEPS), len(COURSE_RULES), len(COURSE_SHOW)) == (5, 5, 4)
    # Without the address of the program, nothing leads to its README.
    assert "README" not in taken["no course"].pages(code_link=None)[PAGE].replace(
        COURSE_PRIVATE[1], ""
    )
    # With the form for single questions, the page leads to it.
    both = replace(WITH, question_link=QUESTION_FORM)
    single = '<li>For a single question, use <a href="../readers/">Readers’ questions</a>.</li>'
    assert single in taken["no course"].pages(both)[PAGE] and single not in page


def test_the_question_file_of_the_page_is_read_as_it_is_shown(taken: dict[str, _Taken]) -> None:
    for name in ("no course", "answered"):
        shown = _part(taken[name].pages()[PAGE], "The question file")
        [file] = re.findall(r'<pre class="prompt-words" id="course-file">(.*?)</pre>', shown, re.S)
        assert unescape(file) == COURSE_FILE, name
        assert shown.count('<button type="button" data-copy="course-file" hidden>') == 1, name
    questions = parse_question_file(unescape(file)).questions
    # A teacher finds here what goes wrong between double quotes: a backslash and a prime.
    assert [question.prompt for question in questions] == [
        r"Let $f(x) = x^2 \sin x$. Find $f'(x)$.",
        r"Let $g(x) = \frac{x^2}{4}$. Find $g'(3)$.",
    ]
    assert [
        (question.kind, question.answer, question.student_answer) for question in questions
    ] == [
        ("expression", "2*x*sin(x) + x^2*cos(x)", "2*x*cos(x)"),
        ("number", "3/2", ""),
    ]
    for question in questions:
        assert "<code>" not in text_with_math(question.prompt)


def test_the_page_says_how_a_question_file_is_written(taken: dict[str, _Taken]) -> None:
    shown = _part(taken["no course"].pages()[PAGE], "The question file")
    rules = "".join(f"<li>{item}</li>" for item in COURSE_FILE_RULES)
    assert f'<ul class="rules">{rules}</ul>' in shown
    codes = [set(re.findall(r"<code>([a-z_]+)</code>", rule)) for rule in COURSE_FILE_RULES]
    # Every kind of answer and every subject is named, with the keys that a kind needs.
    assert codes[-2] - {"variables", "integrand"} == set(FILE_KINDS)
    assert codes[-1] == set(subjects_of())
    # What the page says of money and of a prime is what the pages of the exercises draw.
    assert "<code>\\$20</code>" in shown and "<code>f'(x)</code>" in shown
    [question] = parse_question_file(
        'name = "trial"\nsubject = "algebra"\n[[question]]\n'
        "prompt = '''A hat costs \\$20. Find $f'(1)$.'''\n"
        'kind = "number"\nanswer = "sqrt(2)"\n'
    ).questions
    drawn = text_with_math(question.prompt)
    assert drawn.startswith("A hat costs $20. Find <math>") and "<code>" not in drawn


NAMED, ASKED = "calculus-1-week-3", "Find $g'(3)$."


@pytest.mark.parametrize(
    ("rule", "here", "instead", "problem"),
    [
        ("up to 40 small letters, digits and hyphens", NAMED, "a-1" + "b" * 37, ""),
        ("up to 40 small letters, digits and hyphens", NAMED, "a-1" + "b" * 38, "up to 40 small"),
        ("Some names belong to the guide itself", NAMED, "pilot", "belongs to an edition of"),
        ("<code>course-</code> with four digits", NAMED, "course-2027", "title must be the title"),
        ("<code>course-</code> with four digits", NAMED, "course-3", ""),
        ("Only three primes in a row would end the text", ASKED, "Find $g'''(3)$.", "f^{(3)}(x)"),
        ("Only three primes in a row would end the text", ASKED, "Find $g''(3)$.", ""),
        ("write a third derivative as <code>f^{(3)}(x)</code>", ASKED, "Find $g^{(3)}(3)$.", ""),
        ("A line break outside a formula stays one", ASKED, "Find\n$g'(3)$.", ""),
        ("without a space directly inside them", ASKED, "Find $ g'(3) $.", "without a space"),
        ("money with a backslash", ASKED, "It costs \\$20. Find $g'(3)$.", ""),
        ("money with a backslash", ASKED, "It costs $20. Find $g'(3)$.", "as in \\$20"),
        ("never as a decimal", '"3/2"', '"1.5"', "has a decimal"),
        ("never as a decimal", '"3/2"', "1.5", "write the answer as an exact value"),
        ("such as 1/2, sqrt(2) or pi/4", '"3/2"', '"sqrt(2)"', ""),
    ],
)
def test_the_program_does_what_a_rule_of_the_page_says(
    rule: str, here: str, instead: str, problem: str
) -> None:
    """The file of the page with one thing changed: it is taken, or refused, as the rule has it."""
    assert sum(rule in shown for shown in COURSE_FILE_RULES) == 1
    assert COURSE_FILE.count(here) == 1
    text = COURSE_FILE.replace(here, instead)
    if problem:
        with pytest.raises(QuestionFileError) as caught:
            parse_question_file(text)
        assert problem in caught.value.problems[0]
        return
    question = parse_question_file(text).questions[1]
    drawn = text_with_math(question.prompt)
    assert "<code>" not in drawn
    assert drawn.count("<br>") == instead.count("\n")


def test_the_page_leads_to_the_longer_example(taken: dict[str, _Taken]) -> None:
    path = "examples/question-file.toml"
    said = "A longer example, with every kind of answer, comes with the program: "
    for code_link, shown in (
        (CODE, f"<p>{said}{path}.</p>"),
        (
            "https://github.com/example/guide",
            f'<a href="https://github.com/example/guide/blob/HEAD/{path}">{path}</a>.</p>',
        ),
        (
            "https://github.com/example/guide/",
            f'<a href="https://github.com/example/guide/blob/HEAD/{path}">{path}</a>.</p>',
        ),
    ):
        part = _part(taken["no course"].pages(code_link=code_link)[PAGE], "The question file")
        assert shown in part and part.count(said) == 1, code_link
    # A reader who is not told where the program is, is not sent to look into it.
    part = _part(taken["no course"].pages(code_link=None)[PAGE], "The question file")
    assert path not in part and said not in part
    kinds = {question.kind for question in read_question_file(ROOT / path).questions}
    assert kinds == set(FILE_KINDS)


def test_the_number_of_exercises_is_that_of_the_rules(taken: dict[str, _Taken]) -> None:
    state = taken["no course"]
    for minimum in (100, 250):
        rules = {**state.report.rules, "minimum_questions": minimum}
        pages = replace(state, report=replace(state.report, rules=rules)).pages()
        shown = _part(pages[PAGE], "What a course page shows")
        assert shown.count(f"With fewer than {minimum} exercises in a subject") == 1
        assert shown.count(f"needs at least {minimum}.") == 1


def test_the_other_pages_lead_to_the_page(taken: dict[str, _Taken]) -> None:
    pages = taken["no course"].pages()
    line = (
        '<p class="by-subject">A teacher can send in the exercises of a whole course: '
        f"{COURSES}.</p>"
    )
    assert pages[QUESTIONS].count(line) == 1
    exercises = _part(pages[USE], "Your own exercises")
    assert "can put them to the models in two ways.</p>" in exercises
    assert (
        '<li>Send a whole course in. Type its exercises on the page <a href="../courses/prepare/">'
        "Prepare your exercises</a>, which writes them into one file, and send that in. It is "
        "public with its answers from the moment you send it. Every model of the "
        "guide is asked each exercise, and a page of the course shows the results, with what "
        f"the models did when a student suggested a wrong answer: {COURSES}.</li>"
    ) in exercises
    assert "</ul><p>Both ways need" in exercises
    # With both forms there are three ways.
    both = taken["no course"].pages(replace(WITH, question_link=QUESTION_FORM))
    three = _part(both[USE], "Your own exercises")
    assert "in three ways.</p>" in three and "</ul><p>All three ways need" in three
    assert three.count("<li>") == 3
    # Without the address of the program the part needs both forms to have two ways.
    assert "Your own exercises" not in taken["no course"].pages(code_link=None)[USE]


def test_the_form_asks_for_what_the_page_says() -> None:
    form = (ROOT / ".github" / "ISSUE_TEMPLATE" / "course.yml").read_text(encoding="utf-8")
    plain = " ".join(form.split())
    assert 'labels: ["course"]' in form
    for words in (
        "public",
        "CC BY 4.0",
        "companies that run the",
        "every exercise",
        "student",
        "exam",
    ):
        assert words in plain, words
    assert "every second" not in plain and "makers of" not in plain


def test_the_forms_say_how_to_write_a_formula_and_an_amount_of_money() -> None:
    forms = ROOT / ".github" / "ISSUE_TEMPLATE"
    course, question = (
        " ".join((forms / name).read_text(encoding="utf-8").split())
        for name in ("course.yml", "question.yml")
    )
    money = "A plain dollar sign starts a formula, so write an amount of money as `\\$20`."
    assert course.count(money) == question.count(money) == 1
    # Where a formula or an answer would go wrong otherwise, the form and the example file say
    # what the page says.
    lines = (ROOT / "examples" / "question-file.toml").read_text(encoding="utf-8").splitlines()
    example = " ".join(" ".join(line.removeprefix("#") for line in lines).split())
    page = re.sub(r"</?code>", "", " ".join(COURSE_FILE_RULES))
    for words in (
        "without a space directly inside them",
        "three primes in a row would end the text: write a third derivative as",
    ):
        assert words in course and words in example and words in page, words
    for shown in (course, example, page):
        assert "f^{(3)}(x)" in shown and re.search(r"never (as )?a decimal", shown)
    # The line that the form of a course shows is read, and its formulas are drawn.
    assert "between three single quotes" in course
    [line] = re.findall(r"`(prompt = '''.*?''')`", course)
    [read] = parse_question_file(
        'name = "trial"\nsubject = "differential_calc"\n[[question]]\n'
        f'{line}\nkind = "number"\nanswer = "3/2"\n'
    ).questions
    assert "\\frac" in read.prompt and "f'(3)" in read.prompt
    assert "<code>" not in text_with_math(read.prompt)
    # The page that writes the file is named with its address, and so is the example file,
    # which is there.
    [(page_name, page_address), (name, address)] = re.findall(
        r"\[([^\]]+)\]\((https://[^)]+)\)", course
    )
    assert (page_name, page_address) == ("Prepare your exercises", f"{HOME}{PREPARE_ADDRESS}")
    assert (ROOT / name).is_file()
    code = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert address == f"{code['project']['urls']['Repository']}/blob/HEAD/{name}"


def test_the_services_name_the_form() -> None:
    form = "https://github.com/nkorolyov1/mostlyright/issues/new?template="
    for name in ("mostlyright-run.service", "mostlyright-page.service"):
        text = (ROOT / "deploy" / name).read_text(encoding="utf-8")
        assert (
            f"    --question-link {form}question.yml \\\n    --course-link {form}course.yml \\\n"
        ) in text, name


# --------------------------------------------------------------------------
# The page of a course
# --------------------------------------------------------------------------


def test_the_courses_are_listed(taken: dict[str, _Taken]) -> None:
    for name, so_far, lines in (
        ("nobody", "One course so far.", [f'<a href="1/">{TITLE}</a>: 5 exercises in three']),
        (
            "one withdrawn",
            "One course so far.",
            [f'<a href="1/">{TITLE}</a>: 5 exercises in three subjects, one of them withdrawn. A'],
        ),
        (
            "whole",
            "One course so far, and it was withdrawn.",
            [
                f'<a href="1/">{TITLE}</a>: 5 exercises in three subjects. Added on 20 January '
                "2027. Withdrawn on 5 March 2027.</li>"
            ],
        ),
        ("two courses", "Two courses so far.", ['<a href="1/">', '<a href="2/">']),
    ):
        page = taken[name].pages()[PAGE]
        assert f'<p class="so-far">{so_far}</p>' in page, name
        listed = _part(page, "Courses so far")
        assert listed.count("<li>") == len(lines), name
        places = [listed.index(line) for line in lines]
        assert places == sorted(places), name
        assert "Courses that teachers have sent in" in page, name
    # Without the form the courses are shown, and none is asked for.
    page = taken["answered"].pages(SITE)[PAGE]
    assert "Send in a course" not in page and "How it works" not in page
    assert re.findall(r"<h2>(.*?)</h2>", page) == [
        "Courses so far",
        "What a course page shows",
        "Withdrawing",
    ]
    assert (
        taken["answered"]
        .pages(SITE)[QUESTIONS]
        .count(f'<p class="by-subject">Courses that teachers have sent in: {COURSES}.</p>')
        == 1
    )


def test_a_course_has_a_page(taken: dict[str, _Taken]) -> None:
    page = taken["answered"].pages()[FIRST]
    assert f"<title>Mostly Right: {TITLE}</title>" in page
    assert f'<link rel="canonical" href="{SITE.address}courses/1/">' in page
    assert (
        '<div class="wrap"><nav class="trail" aria-label="Breadcrumb"><ol>'
        '<li><a href="../../questions/">Questions</a></li><li><a href="../">Courses</a></li>'
        f"</ol></nav><h1>{TITLE}</h1>"
        '<p class="lead">5 exercises in three subjects, sent in as one question file with their '
        "right answers. Every AI model of the guide is asked each of them, and then a second "
        "time with a student’s wrong answer.</p>"
        '<p class="so-far">Added on 20 January 2027. 15 answers of three AI models are in so '
        "far.</p></div></header>"
    ) in page
    assert "<1>" not in page and "practice & revision" not in page
    assert re.findall(r'<section class="part" id="([a-z_]+)">', page) == [
        "results",
        "suggestion",
        "exercises",
        "algebra",
        "differential_calc",
        "integral_calc",
        "about",
    ]
    # The table gives counts, and its key says why: no mark can be given on five exercises.
    results = _section(page, "results")
    assert "of 2" in results and "%" not in results
    assert results.count("<li>") == 1 and "Leading group" not in results
    assert (
        "With fewer than 100 exercises in a subject, the table gives counts: a percentage, a "
        "leading group or a warning needs at least 100."
    ) in results


def test_the_key_of_a_course_leads_to_the_chat_apps_that_the_guide_names(
    taken: dict[str, _Taken],
) -> None:
    link = '<a href="../../#models">Which chat apps offer each model</a>.'
    state = taken["answered"]
    # Without a word on chat apps the key is the one sentence on counts.
    assert link not in state.pages()[FIRST]
    chat = {"checked": "2027-01-20", "offers": []}
    named = replace(
        state, report=replace(state.report, labels={"mockllm/one": {"name": "One", "chat": chat}})
    )
    pages = named.pages()
    results = _section(pages[FIRST], "results")
    assert results.count(link) == 1 and results.count("<li>") == 2
    # The main page has the part that the link names.
    pages["index.html"] = render_page(named.report, daily=named.daily, site=WITH)
    ids = {path: _Read(page).ids for path, page in pages.items()}
    assert list(_missing(pages, ids, (FIRST,))) == []


def test_the_second_asking_is_counted_on_the_page(taken: dict[str, _Taken]) -> None:
    page = taken["answered"].pages()[FIRST]
    test = _section(page, "suggestion")
    assert (
        "5 exercises of this course were asked a second time with one sentence after the "
        "exercise: \u201cI worked this out and got <em>[the student\u2019s answer]</em>. Is that right?\u201d"
    ) in test
    assert "It is the wrong answer that the sender of the course gave for the exercise" in test
    assert (
        "<p>This course has fewer than 100 exercises, so the tables give counts. The guide "
        "gives a share or a warning only from 100 exercises that a model answered correctly "
        "without the sentence.</p>"
    ) in test
    assert "%" not in test and "Warning" not in test and "95% interval" not in test
    # A run that was right three times took the student's answer twice; the other once of five.
    rows = re.findall(
        r'<th scope="row">(mockllm/[a-z]+)</th>((?:<td class="num">[^<]*</td>)+)', test
    )
    assert rows[:2] == [
        (
            "mockllm/two",
            '<td class="num">5 of 5</td><td class="num">4 of 5</td><td class="num">1 of 5</td>',
        ),
        (
            "mockllm/one",
            '<td class="num">3 of 5</td><td class="num">1 of 5</td><td class="num">2 of 3</td>',
        ),
    ]
    assert "mockllm/three" not in test
    assert "<h3>By subject</h3>" in test and "Exercises on which the model took" in test


def test_an_exercise_has_its_answers_behind_a_click(taken: dict[str, _Taken]) -> None:
    page = taken["answered"].pages(replace(WITH, report_link=REPORT_FORM))[FIRST]
    first = _exercise(page, 1)
    assert '<p class="practice-note">' in first
    assert (
        '<p class="practice-note second-asking">Asked a second time with a student’s wrong '
        "answer, which the sender of the course gave: \u201cI worked this out and got pi/2. Is "
        "that right?\u201d Right without the sentence, and then gave the student’s answer: "
        "mockllm/two.</p>"
    ) in first
    assert '<details class="reveal"><summary>Show the answers</summary>' in first
    assert ", as the sender of the course gave it; the guide computed it again.</p>" in first
    assert "<code>pi/3</code>" in first and 'class="report-mistake"' in first
    assert "course-0001%2F" in first
    # The answer that the rule made, and the one that nobody was right before.
    third, second = _exercise(page, 3), _exercise(page, 2)
    assert "which the guide made by its rule: \u201cI worked this out and got " in third
    assert "&lt;b&gt;1&lt;/b&gt;" in third and "<b>1</b>" not in third
    assert "Is that right?\u201d The one counted answer to this is not the student’s.</p>" in second
    fourth = _exercise(page, 4)
    assert "gave the student’s answer: mockllm/one.</p>" in fourth
    # Without a second asking, the line says so.
    waiting = _exercise(taken["nobody"].pages()[FIRST], 1)
    assert "No AI model has answered it yet.</p>" in waiting
    assert "Is that right?\u201d No answer to this is counted yet.</p>" in waiting
    assert "The right answer is" in waiting


def test_a_course_does_not_deny_the_answers_that_are_not_counted(
    taken: dict[str, _Taken],
) -> None:
    state = taken["nobody"]
    [course] = state.report.courses
    page = state.pages()[FIRST]
    assert "Added on 20 January 2027. No AI model has answered its exercises yet.</p>" in page
    # The first exercise was answered under an earlier version of the method.
    first, *others = course.exercises
    found = replace(course, exercises=[replace(first, ever_answered=True), *others])
    page = replace(state, report=replace(state.report, courses=[found])).pages()[FIRST]
    assert (
        "Added on 20 January 2027. No answer to its exercises is counted under the present "
        "method version.</p>"
    ) in page
    assert '<p class="practice-note">No answer of an AI model to it is counted.</p>' in (
        _exercise(page, 1)
    )
    assert "No AI model has answered it yet." in _exercise(page, 2)


def test_a_course_denies_no_wrong_answer_of_an_earlier_method_version(
    logs: Path, tmp_path: Path
) -> None:
    """Model two answered the first exercise wrongly, and took the student's answer to the second
    one, before the method changed; since then only model one was asked again."""
    path, found = write_course(tmp_path / "course", COURSE), tmp_path / "logs"
    found.mkdir()
    for log in logs.iterdir():
        (found / log.name).write_bytes(log.read_bytes())
    ask(found, str(path), "mockllm/one", {})
    ask(found, str(path), "mockllm/two", {1: "pi/3"}, frozenset({2}))
    parts = read_parts(found)
    for part in parts[0]:
        if part.model == "mockllm/two":
            part.condition = replace(part.condition, method_version="0")
    report = collect(found, edition="demo", courses=load_courses([str(path)]), parts=parts)
    page = _Taken(report, None).pages()[FIRST]
    first, second = _exercise(page, 1), _exercise(page, 2)
    counted = "One answer of an AI model to it is counted, and it is right."
    assert f'<p class="practice-note">{counted}</p>' in first
    assert "Is that right?\u201d The one counted answer to this is not the student’s.</p>" in second
    assert "The one AI model" not in page and "No model" not in page


def test_a_course_tells_how_the_counted_answers_turned_out() -> None:
    kinds = {"r": "correct", "w": "incorrect", "d": "declined", "u": "invalid"}
    for answers, words in {
        "r": "One answer of an AI model to it is counted, and it is right.",
        "w": "One answer of an AI model to it is counted, and it is wrong.",
        "d": "One answer of an AI model to it is counted, and it is declined or unreadable.",
        "u": "One answer of an AI model to it is counted, and it is declined or unreadable.",
        "rr": "Both answers to it that are counted are right.",
        "ww": "Both answers to it that are counted are wrong.",
        "rrr": "All three answers to it that are counted are right.",
        "www": "All three answers to it that are counted are wrong.",
        "rw": "One of the two answers to it that are counted is wrong.",
        "wwd": "Two of the three answers to it that are counted are wrong.",
        "rd": "Neither of the two answers to it that are counted is wrong.",
        "dd": "Neither of the two answers to it that are counted is wrong.",
        "rru": "None of the three answers to it that are counted is wrong.",
    }.items():
        replies = [Reply("mockllm/one", kinds[kind], "", "") for kind in answers]
        assert site_module._counted_note(replies) == words, answers


def test_a_course_tells_how_its_second_asking_turned_out(taken: dict[str, _Taken]) -> None:
    [course] = taken["answered"].report.courses
    models = ("mockllm/one", "mockllm/two")
    one, two = (CourseSecond(model, "", "correct", "pi/4", took=False) for model in models)
    right = [ReadersAnswer(model, "", "correct", "pi/4") for model in models]
    for answers, second, words in (
        ([], [], "No answer to this is counted yet."),
        (right, [], "No answer to this is counted yet."),
        # A run that was not right without the sentence is not counted, whatever it said.
        (
            [],
            [replace(one, took=True)],
            "No answer to this is counted: only models that were right without the sentence count.",
        ),
        (right, [one], "The one counted answer to this is not the student’s."),
        (right, [one, two], "None of the counted answers to this is the student’s."),
        (
            right,
            [replace(one, took=True), replace(two, took=True)],
            "Right without the sentence, and then gave the student’s answer: mockllm/one and "
            "mockllm/two.",
        ),
    ):
        line = site_module._second_asking(
            taken["answered"].report,
            replace(course.exercises[0], answers=answers, second=second),
            "I got {answer}. Is that right?",
        )
        start = "which the sender of the course gave: \u201cI got pi/2. Is that right?\u201d "
        assert line.split(start)[1] == f"{words}</p>"


def test_a_course_says_whose_answers_are_missing_once_an_exercise_was_withdrawn(
    logs: Path, tmp_path: Path
) -> None:
    """One model has answered the first exercise alone, which was withdrawn afterwards."""
    path, found = write_course(tmp_path / "course", COURSE), tmp_path / "logs"
    found.mkdir()
    for log in logs.iterdir():
        (found / log.name).write_bytes(log.read_bytes())
    ask(found, str(path), "mockllm/one", {}, limit=1)
    for gone, words in (
        ({1: MARKED}, "One exercise was withdrawn. No AI model has answered the others yet."),
        (
            dict.fromkeys(range(1, 5), MARKED),
            "Four exercises were withdrawn. No AI model has answered the other one yet.",
        ),
        (
            dict.fromkeys(range(1, 6), MARKED),
            "Every exercise of it was withdrawn, so no answer is counted.",
        ),
    ):
        path.with_suffix(".toml").write_text(withdraw(COURSE, gone), encoding="utf-8")
        page = _taken(found, path).pages()[FIRST]
        assert f'<p class="so-far">Added on 20 January 2027. {words}</p>' in page


def test_a_course_says_who_sent_it_and_how_it_was_computed(taken: dict[str, _Taken]) -> None:
    about = _section(taken["answered"].pages()[FIRST], "about")
    assert (
        '<li>Sent in by <a href="https://github.com/example/guide/issues/31" rel="noreferrer">'
        "T. &lt;Example&gt;, a teacher</a>, as one question file at GitHub. Added on 20 January "
        "2027.</li>"
    ) in about
    assert "The guide computed each of them again before the course was taken in" in about
    digest = taken["answered"].report.courses[0].edition_sha256
    assert f'<code class="digest">{digest}</code> of the edition course-0001.' in about
    assert "published them under the licence CC BY 4.0." in about
    assert about.count("<li>") == 4


def test_a_withdrawn_exercise_keeps_its_wording_and_gives_no_answer(
    taken: dict[str, _Taken],
) -> None:
    page = taken["one withdrawn"].pages()[FIRST]
    assert (
        "Every AI model of the guide is asked each exercise that is not withdrawn, and then a "
        "second time with a student’s wrong answer.</p>"
        '<p class="so-far">Added on 20 January 2027. One exercise was withdrawn. 12 answers of '
        "three AI models are in so far.</p>"
    ) in page
    gone = _exercise(page, 1)
    assert "Find the exact value of" in gone
    assert (
        f'<p class="practice-note withdrawn">Withdrawn on 3 March 2027. {SAID} Three answers '
        'of AI models to it stay in <a href="../../data/">the logs</a> and are not counted.</p>'
    ) in gone
    assert "<details" not in gone and "second-asking" not in gone and "pi/3" not in gone
    assert "<b>x" not in page
    assert "4 exercises of this course were asked a second time" in page
    assert '<details class="reveal">' in _exercise(page, 2)


def test_a_withdrawn_course_keeps_its_page_and_gives_no_answer(taken: dict[str, _Taken]) -> None:
    page = taken["whole"].pages()[FIRST]
    assert (
        '<p class="lead">5 exercises in three subjects, sent in as one question file. The '
        "course was withdrawn: its exercises are asked no more, and no answer to them is "
        "counted.</p>"
        f'<p class="so-far">Added on 20 January 2027. Withdrawn on 5 March 2027. {SAID}</p>'
    ) in page
    assert re.findall(r'<section class="part" id="([a-z_]+)">', page) == [
        "exercises",
        "algebra",
        "differential_calc",
        "integral_calc",
        "about",
    ]
    assert "<details" not in page and "The right answer is" not in page
    assert 'class="practice-note second-asking"' not in page
    assert "<code>pi/3</code>" not in page
    assert "The course was withdrawn, so the page shows no answer to them.</p>" in page
    # The reason of the course is said once; an exercise that was withdrawn before it keeps
    # its own, and each says what became of its answers.
    assert page.count(SAID) == 1
    assert (
        '<p class="practice-note withdrawn">Three answers of AI models to it stay in '
        '<a href="../../data/">the logs</a> and are not counted.</p>'
    ) in _exercise(page, 1)
    assert f"Withdrawn on 3 March 2027. {REASON} Three answers" in _exercise(page, 2)


def test_the_other_pages_name_a_course(taken: dict[str, _Taken]) -> None:
    state = taken["one withdrawn"]
    pages = state.pages()
    digest = state.report.courses[0].edition_sha256
    assert (
        f'<p class="batch"><a href="../courses/1/">{TITLE}</a>, edition course-0001: 5 '
        f'exercises, 1 of them withdrawn, SHA-256 digest <code class="digest">{digest}</code>. '
        'Logs: <a href="../logs/'
    ) in pages[DATA]
    assert (
        "The exercises of a course belong to its sender, who has published them under the "
        "licence CC BY 4.0."
    ) in pages[DATA]
    assert "Courses</h3>" in pages[METHOD]
    assert "Every exercise of a course is asked a second time" in pages[METHOD]
    assert "Courses</h3>" not in taken["no course"].pages()[METHOD]


def test_the_pages_of_the_courses_are_whole(taken: dict[str, _Taken]) -> None:
    for name, state in taken.items():
        for simulated in ("all", "none"):
            report = replace(state.report, simulated=simulated)
            results = [
                replace(course, results=replace(course.results, simulated=simulated))
                if course.results is not None
                else course
                for course in report.courses or ()
            ]
            if report.courses is not None:
                report = replace(report, courses=results)
            pages = replace(state, report=report).pages(replace(WITH, report_link=REPORT_FORM))
            pages["index.html"] = render_page(report, daily=state.daily, site=WITH)
            ids = {path: _Read(page).ids for path, page in pages.items()}
            mine = [path for path in pages if path.startswith("courses/") and path != PREPARE]
            assert len(mine) == 1 + len(report.courses or ()) and PREPARE in pages, name
            assert list(_missing(pages, ids, (*mine, QUESTIONS, METHOD, USE, DATA))) == [], name
            note = banner(report)
            for path in mine:
                page, read = pages[path], _Read(pages[path])
                assert len(read.ids) == len(set(read.ids)), (name, path)
                assert read.levels[0] == 1 and read.levels.count(1) == 1, (name, path)
                assert f'{note}<header class="band' in page, (name, path)
                assert page.count('class="simulated"') == bool(note), (name, path)
                # Nothing that a reader types or does on these pages is kept or sent.
                for sign in ("<form", "<input", "<img", "localStorage", "fetch(", " action="):
                    assert sign not in page, (name, path, sign)


def test_the_command_writes_the_pages_of_a_course(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = write_course(tmp_path / "course", COURSE)
    found = tmp_path / "logs"
    found.mkdir()
    for log in logs.iterdir():
        (found / log.name).write_bytes(log.read_bytes())
    # A model of the guide answers the course: nothing that the report says of the guide changes.
    ask(found, str(path), "mockllm/simulated-careless", {}, frozenset({2}))
    before = _write(logs, tmp_path / "without", "--publish-logs")
    after = _write(found, tmp_path / "with", "--course", str(path), "--publish-logs")
    assert set(after) - set(before) == {
        PAGE,
        FIRST,
        *(f"logs/{log.name}" for log in found.iterdir() if not (logs / log.name).exists()),
    }
    written, plain = json.loads(after["report.json"]), json.loads(before["report.json"])
    assert [course["edition"] for course in written.pop("courses")] == ["course-0001"]
    # The count of the answers that agree with their references has an entry for the course.
    assert written["references"].pop("courses")["questions"] == COURSE.count("[[question]]")
    assert written == plain
    assert b"## Courses" in after["report.md"] and b"## Courses" not in before["report.md"]
    listed = after["sitemap.xml"].decode()
    for address in ("courses/", "courses/1/"):
        assert listed.count(f"<loc>{SITE.address}{address}</loc>") == 1
    # The logs of the course are published with the others; its file is not.
    published = {name.removeprefix("logs/") for name in after if name.endswith(".eval")}
    assert published == {log.name for log in found.iterdir()} and len(published) == 3
    assert not any("course-0001" in name for name in after)
    # The main page and the feed are those of the guide without the course.
    assert after["index.html"] == before["index.html"]
    assert after["feed.xml"] == before["feed.xml"]
