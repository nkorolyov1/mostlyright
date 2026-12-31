"""The page "Prepare your exercises": what it shows, and that what it says is true.

The page stands in the site beside the page "Courses".  Its script runs here with Node.js,
when it is installed, on the page itself, read into a tree of elements (prepare_run.py): a
visit types, clicks, saves and opens as a person does.  Every exercise and every address in
this module is invented.
"""

from __future__ import annotations

import re
from html import escape, unescape
from pathlib import Path

import pytest

from mostlyright import question_file
from mostlyright import site as site_module
from mostlyright.answers.parse import normalize, parse_expression, split_items
from mostlyright.courses import MAX_TITLE
from mostlyright.edition import packaged_editions
from mostlyright.mathml import shown_as_written, stray_dollar, text_with_math
from mostlyright.page import (
    CHECK_SCRIPT,
    PREPARE_SCRIPT,
    VERIFY_ADDRESS,
    VERIFY_SCRIPT,
    framed,
)
from mostlyright.question_file import (
    FILE_KINDS,
    MAX_PROMPT,
    MAX_VALUES,
    QuestionFileError,
    parse_question_file,
)
from mostlyright.questions import SUBJECTS, subjects_of
from mostlyright.site import (
    COURSE_FILE,
    COURSE_PRIVATE,
    PREPARE_ADDRESS,
    PREPARE_EXAMPLE,
    PREPARE_READY,
    PREPARE_TYPING,
    PRIVACY,
)

from .prepare_run import NODE, visit

needs_node = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")

#: The address of a form with a sign that an attribute has to escape.
FORM = "https://example.org/new?template=course.yml&labels=course"
CODE = "https://example.org/code"
QUIET = ("wait", 1000)
LOOK = ("look",)


@pytest.fixture(scope="module")
def page() -> str:
    """The page as it stands in the site."""
    return framed(site_module._written(site_module._prepare(FORM, CODE), ""), "../../")


# --------------------------------------------------------------------------
# What the page shows before anything is typed
# --------------------------------------------------------------------------


def test_the_page_says_what_it_is_for_and_where_the_file_goes(page: str) -> None:
    assert PREPARE_ADDRESS == "courses/prepare/"
    assert (
        '<nav class="trail" aria-label="Breadcrumb"><ol><li><a href="../../questions/">Questions'
        '</a></li><li><a href="../">Courses</a></li></ol></nav><h1>Prepare your exercises</h1>'
    ) in page
    assert re.findall(r"<h2[^>]*>(.*?)</h2>", page) == [
        "The question file",
        "Send it in",
        "If the exercises must stay private",
        "What “ready” means",
        "How to type it",
    ]
    assert "Nothing you type is sent anywhere." in page
    # The page itself sends nothing: a person does, at the form, and knows that it is public.
    assert page.count(f'<a href="{escape(FORM, quote=True)}">Open the form at GitHub</a>') == 1
    assert "What you send is public at once" in page
    assert f"<p>{COURSE_PRIVATE[0]}</p><p>{COURSE_PRIVATE[1]} <a href=" in page
    without = site_module._written(site_module._prepare(FORM, None), "")
    assert "README" not in without.replace(COURSE_PRIVATE[1], "")


def test_a_browser_has_nothing_to_send_and_every_box_has_its_words(page: str) -> None:
    form = page[page.index('<div class="prepare" data-prepare ') : page.index("data-prepare-off")]
    # No form element, and no name on a box but the one that joins the choices of the kind.
    assert "<form" not in page and " action=" not in page
    assert set(re.findall(r' name="([^"]*)"', form)) == {"prepare-kind"}
    boxes = re.findall(r'<(?:input|select|textarea)[^>]*? id="([^"]+)"', form)
    assert len(boxes) == len(set(boxes)) == 10
    for name in boxes:
        assert form.count(f'<label for="{name}">') == 1, name
    ids = re.findall(r' id="([^"]+)"', page)
    assert len(ids) == len(set(ids))
    described = re.findall(r' aria-(?:describedby|labelledby)="([^"]+)"', form)
    assert described and {name for names in described for name in names.split()} <= set(ids)
    # Each place that the script fills stands there once.
    parts = re.findall(r' data-part="([^"]+)"', form)
    assert len(parts) == len(set(parts))
    assert set(re.findall(r'\bpart\("([a-z-]+)"\)', PREPARE_SCRIPT)) <= set(parts)


def test_the_choices_are_those_of_the_program(page: str) -> None:
    options = re.findall(r'<option value="([^"]*)">([^<]*)</option>', page)
    assert options[0] == ("", "Choose the subject")
    assert options[1:] == [(key, escape(SUBJECTS[key])) for key in subjects_of()]
    kinds = re.findall(r'<input type="radio" name="prepare-kind" value="([a-z]+)">', page)
    assert sorted(kinds) == sorted(FILE_KINDS)
    assert f'maxlength="{MAX_TITLE}"' in page
    [taken] = re.findall(r' data-taken="([^"]*)"', page)
    assert taken.split() == packaged_editions()
    [example] = re.findall(r' data-example="([^"]*)"', page)
    assert unescape(example) == f"# {PREPARE_EXAMPLE}\n{COURSE_FILE}"
    assert len(parse_question_file(unescape(example)).questions) == 2


def test_without_scripts_the_page_says_how_to_go_on(page: str) -> None:
    # The boxes stay hidden until the script runs, and the way by hand is open.
    assert re.search(r'<div class="prepare" data-prepare [^>]* hidden>', page)
    [words] = re.findall(r'<div class="prepare-off" data-prepare-off>(.*?)</div>', page, re.DOTALL)
    assert "works with scripts" in words and '<a href="../#course-file">' in words


def test_the_scripts_stand_in_their_order_and_reach_nothing_outside(page: str) -> None:
    # The reader of formulas hands its parts to the calculator, and that goes to the page.
    places = [page.index(script) for script in (VERIFY_SCRIPT, PREPARE_SCRIPT, CHECK_SCRIPT)]
    assert places == sorted(places)
    assert all(page.count(script) == 1 for script in (VERIFY_SCRIPT, PREPARE_SCRIPT, CHECK_SCRIPT))
    # One script each: a browser that cannot read this one still runs the others.
    assert all(page[:place].endswith("<script>") for place in places)
    assert 'if (typeof MOSTLYRIGHT_PREPARE === "function")' in CHECK_SCRIPT
    assert "<script src" not in page and "</script" not in PREPARE_SCRIPT
    # It asks for nothing, keeps nothing, and runs nothing that is typed.
    for sign in (
        r"\b(?:fetch|XMLHttpRequest|sendBeacon|WebSocket|EventSource|importScripts)\b",
        r"\b(?:localStorage|sessionStorage|indexedDB|cookie|caches)\b",
        r"\binnerHTML\b|\bouterHTML\b|insertAdjacentHTML|document\.write",
        r"\beval\(|new Function\(|\blocation\b",
        r"https?://(?!www\.w3\.org/1998/Math/MathML)",
    ):
        assert not re.search(sign, PREPARE_SCRIPT), sign


def test_other_pages_do_not_carry_the_script() -> None:
    plain = site_module._Page("How", "use/", "../", "use", "<h1>How</h1>", "")
    for other in (plain, site_module._check()):
        assert "MOSTLYRIGHT_PREPARE = " not in framed(site_module._written(other, ""), "../")
    assert VERIFY_ADDRESS != PREPARE_ADDRESS


def test_the_page_on_privacy_covers_what_is_typed_and_opened() -> None:
    assert any(
        "What you type or open on a page is read by your own browser only" in line
        for line in ([PRIVACY] if isinstance(PRIVACY, str) else PRIVACY)
    )


# --------------------------------------------------------------------------
# What the page says of typing is what the program does
# --------------------------------------------------------------------------


def test_every_example_of_typing_is_read_by_the_program(page: str) -> None:
    kinds = {kind: hint for kind, _, hint in site_module._PREPARE_KINDS}
    assert set(kinds) == set(FILE_KINDS)
    for kind, hint in kinds.items():
        for typed in re.findall(r"<code>(.*?)</code>", hint):
            for value in split_items(unescape(typed)) if kind in ("tuple", "set") else [typed]:
                letters = () if kind in ("number", "tuple", "set") else ("x",)
                assert parse_expression(value, variables=letters, strict=True), typed
    # The first two rules hold answers: all of them exact, but for the decimal one.
    answers = re.findall(r"<code>(.*?)</code>", PREPARE_TYPING[0])
    assert len(answers) == 9
    for typed in answers:
        assert parse_expression(normalize(unescape(typed)), variables=("x",), strict=True), typed
    assert "takes no decimals" in PREPARE_SCRIPT and "<code>0.33</code>" in PREPARE_TYPING[1]
    # The third holds texts: a formula that is drawn, one that the page offers to put between
    # dollar signs (test_prepare_js.py tries it), and a price.
    assert "<code>x^2 = 9</code>, the page offers" in PREPARE_TYPING[2]
    for typed in re.findall(r"<code>(.*?)</code>", PREPARE_TYPING[2]):
        text = unescape(typed)
        assert (stray_dollar(text), shown_as_written(text)) == ("", []), typed
        assert ("<math>" in text_with_math(text)) == text.startswith("$")


def test_the_figures_of_the_page_are_those_of_the_program(page: str) -> None:
    assert question_file._MAX_VARIABLES == 3 and "with up to three letters" in page
    assert f"The text is longer than {MAX_PROMPT:,} characters." in PREPARE_SCRIPT
    assert MAX_VALUES == 20
    # Of an antiderivative the page computes the derivative; of no other answer it says that
    # it is right.
    assert "It does not mean that your answer is right." in PREPARE_READY[1]


# --------------------------------------------------------------------------
# A visit
# --------------------------------------------------------------------------


PROMPT = "What is the exact value of $\\sin(\\pi/3)$?"


@needs_node
def test_a_visit_from_the_first_word_to_the_file(page: str) -> None:
    start, typing, told, ready, done = visit(
        page,
        LOOK,
        ("type", "title", "Trigonometry, week 2"),
        ("subject", "precalculus_review"),
        ("kind", "number"),
        ("type", "prompt", PROMPT),
        ("type", "answer", "0.866"),
        ("wait", 300),
        LOOK,
        QUIET,
        LOOK,
        ("press", "Use sqrt(3)/2"),
        QUIET,
        ("forbid", True),
        ("type", "student", "1/2"),
        QUIET,
        LOOK,
        ("press", "Save the file"),
        QUIET,
        ("press", "Copy the file"),
        QUIET,
        LOOK,
    )
    # With scripts the boxes are there, and the words for a browser without them are gone.
    assert (start["hidden"], start["off"], start["asks"]) == (False, [True], False)
    assert (start["file"], start["count"], start["open"]) == (None, None, 1)
    # Nothing is said against an answer while it is being typed.
    assert "answer" not in typing["said"] and typing["invalid"] == []
    [words] = told["said"]["answer"]
    assert words.startswith("The guide compares exact values and takes no decimals.")
    assert told["invalid"] == ["answer"]
    assert (told["count"], told["list"][0][2]) == (
        "Your exercise is not ready yet.",
        "Not finished",
    )
    # The button writes the answer into its box, and the person goes on there.
    assert (ready["typed"]["answer"], ready["said"], ready["invalid"]) == ("sqrt(3)/2", {}, [])
    assert ready["read"].endswith("This is about 0.86603.")
    assert ready["outcome"].startswith("Ready")
    assert "This page cannot tell whether your answer is right." in ready["outcome"]
    assert ready["count"] == "Your exercise is ready." and ready["asks"]
    # The program takes the file as it is saved, copied and shown.
    [name, saved] = done["saved"]
    assert name == "trigonometry-week-2.toml"
    assert saved == done["copied"] == done["file"] == ready["file"]
    [question] = parse_question_file(saved).questions
    assert (question.prompt, question.answer) == (PROMPT, "sqrt(3)/2")
    assert (question.forbid, question.student_answer) == (("sin",), "1/2")
    # What is saved is not lost with the page.
    assert not done["asks"]


@needs_node
def test_a_saved_file_is_opened_again_and_changed(page: str) -> None:
    file = f'# Week 2\nname = "week-2"\nsubject = "algebra"\n\n{COURSE_FILE.split("[[question]]", 1)[1]}'
    file = file.replace("\n\n", "\n\n[[question]]", 1)
    opened, changed, removed, back = visit(
        page,
        ("open", "week-2.toml", file),
        QUIET,
        LOOK,
        ("exercise", 2),
        ("type", "answer", "2"),
        QUIET,
        LOOK,
        ("press", "Remove this exercise"),
        QUIET,
        LOOK,
        ("press", "Put it back"),
        QUIET,
        LOOK,
    )
    assert opened["note"] == "week-2.toml is open, with 2 exercises."
    assert (opened["title"], opened["name"]) == ("Week 2", "week-2.toml")
    assert opened["count"] == "Both exercises are ready." and not opened["asks"]
    assert (changed["open"], changed["asks"]) == (2, True)
    assert parse_question_file(changed["file"]).questions[1].answer == "2"
    assert len(removed["list"]) == 1 and "Exercise 2 is removed." in removed["note"]
    assert len(parse_question_file(removed["file"]).questions) == 1
    assert back["file"] == changed["file"] and len(back["list"]) == 2


@needs_node
def test_the_same_exercise_twice_is_named_and_the_file_says_so(page: str) -> None:
    rows = [("subject", "algebra"), ("kind", "number"), ("type", "prompt", "Compute $1 + 1$.")]
    [seen] = visit(
        page,
        *rows,
        ("type", "answer", "2"),
        ("press", "Add an exercise"),
        *rows[2:],
        ("type", "answer", "2"),
        QUIET,
        LOOK,
    )
    assert [row[2] for row in seen["list"]] == ["Ready", "Not finished"]
    assert seen["said"]["prompt"] == ["Exercise 1 has the same text."]
    assert seen["count"] == "1 of 2 exercises is ready."
    # The program refuses the second one, and the file says why.
    with pytest.raises(QuestionFileError) as caught:
        parse_question_file(seen["file"])
    assert len(caught.value.problems) == 1 and caught.value.problems[0].startswith("question 2")
    assert "# Not ready: It has the same text as exercise 1." in seen["file"]


@needs_node
def test_the_example_shows_two_finished_exercises(page: str) -> None:
    seen, gone = visit(
        page,
        ("press", "Look at an example"),
        QUIET,
        LOOK,
        ("press", "Remove them"),
        QUIET,
        LOOK,
    )
    assert [row[2] for row in seen["list"]] == ["Ready", "Ready"]
    assert seen["title"] == PREPARE_EXAMPLE and "are an example" in seen["note"]
    # Nobody has typed it, so it is not guarded.
    assert not seen["asks"]
    assert (gone["file"], gone["title"], gone["typed"]["prompt"]) == (None, "", "")


@needs_node
def test_what_is_typed_and_opened_is_shown_as_text(page: str) -> None:
    hostile = "<img src=x onerror=alert(1)> & </script> $x < 1$"
    file = (
        f"name = 'mine'\nsubject = 'algebra'\n\"<b>odd</b>\" = 1\n[[question]]\n"
        f"prompt = '''{hostile}'''\nkind = 'number'\nanswer = '<i>2</i>'\n"
    )
    [seen] = visit(page, ("open", "<u>a</u>.toml", file), QUIET, LOOK)
    assert "<img src=x onerror=alert(1)> & </script>" in seen["shown"]
    assert seen["note"].startswith("<u>a</u>.toml is open, with 1 exercise.")
    assert "<b>odd</b>" in seen["note"]
    assert seen["typed"]["answer"] == "<i>2</i>" and hostile in seen["file"]


@needs_node
@pytest.mark.parametrize(
    ("name", "content", "words"),
    [
        ("a.toml", 'name = "x"\n[[question]]\nprompt = "one\n', "a.toml was not opened. Line 3: "),
        ("b.txt", "", "b.txt holds no exercise."),
        ("c.txt", "Dear guide,\n", "c.txt was not opened. Line 1: "),
    ],
)
def test_a_file_that_is_not_read_leaves_what_was_typed(
    page: str, name: str, content: str, words: str
) -> None:
    [seen] = visit(page, ("type", "prompt", "Mine"), QUIET, ("open", name, content), QUIET, LOOK)
    assert seen["note"].startswith(words)
    assert (seen["typed"]["prompt"], len(seen["list"])) == ("Mine", 1)


def test_the_page_is_named_where_a_teacher_looks_for_it() -> None:
    root = Path(__file__).resolve().parents[2]
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert readme.count(f"https://mostlyright.org/{PREPARE_ADDRESS}") == 1
    assert "tests/mostlyright/test_prepare_js.py" in readme
    assert "src/mostlyright/prepare.js" in readme
