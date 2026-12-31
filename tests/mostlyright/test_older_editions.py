"""Editions that the first version of the question file reader made: they stay what they are.

The folder ``older_editions`` holds an edition, a batch of readers' questions and a course,
each beside its question file.  They were made with the program as it was before the second
version of the reader (commit 204cc72), and they are not made again: the second version writes
some answers in LaTeX in another way, and it refuses some texts that the first one took.

Every question, sender and address in them is invented: test data, sent in by nobody.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from mostlyright import mostlyright
from mostlyright.cli import main
from mostlyright.courses import load_course, recheck_course
from mostlyright.edition import (
    COURSE_GENERATOR,
    QUESTION_FILE_GENERATOR,
    READERS_GENERATOR,
    digest,
    is_course,
    is_readers_batch,
    load_edition,
    made_by_first_reader,
    made_from_question_file,
    write_edition,
)
from mostlyright.page import Site
from mostlyright.questions import Question
from mostlyright.readers import load_batch, recheck_batch
from mostlyright.report import collect
from mostlyright.site import render_site
from mostlyright.suggestion import asks_every_question
from mostlyright.tasks import render_prompt

from .test_courses import withdraw, withdraw_course

FOLDER = Path(__file__).resolve().parent / "older_editions"


@dataclass(frozen=True)
class _Older:
    """An older edition: its version and digest, and those that its file gets today."""

    version: str
    sha256: str
    version_today: str
    sha256_today: str


OLDER = {
    "invented-exercises": _Older(
        "question-file-1",
        "24405cd408611739afd6f99065b25953bef965dea175ba0168174aa32136c486",
        "question-file-2",
        "6d9ade357d2ac970406230077b8d740a970ed81d9145ae539aeebd66dcc79905",
    ),
    "readers-9001": _Older(
        "question-file-readers-1",
        "20af98a45799423f72699f2007019dfe61858e3c2176070596bc34f900c44662",
        "question-file-readers-2",
        "ee1b281daa6bed83a36fb36b688771ab073cdd1f85f3b294ae9e5459618b074a",
    ),
    "course-9001": _Older(
        "question-file-course-1",
        "090d71462c7ed8d243ec83039e5358ffb39a59b3a813e2acefa50dde11056959",
        "question-file-course-2",
        "4aaf21a13f68efd6f69a95bad2d33c1eba902f356491163283c5b45991553e74",
    ),
}
#: What the first reader took and the reader of today refuses, and how it is written today.
SPELLING = (
    ("costs $", r"costs \\$"),
    (r"$\frac{1}{2} + \frac{1}{3}$", r"$\\frac{1}{2} + \\frac{1}{3}$"),
    (r"$ f(x) = x^2 \\sin x $", r"$f(x) = x^2 \\sin x$"),
)
#: What the check of a batch and of a course says when the edition is not the one of its file.
ANOTHER = {
    "readers-9001": "readers-9001: its question file gives another edition than the one stored",
    "course-9001": (
        "course-9001: the file of the course gives another edition than the one stored"
    ),
}


def _copied(
    name: str,
    folder: Path,
    change: Callable[[tuple[Question, ...]], Sequence[Question]] = lambda questions: questions,
) -> Path:
    """Copy an older edition and its question file; return the path of the edition.

    With `change`, the edition holds other questions, and the digest that belongs to them.
    """
    path = folder / f"{name}.jsonl"
    shutil.copy(FOLDER / path.name, path)
    shutil.copy(FOLDER / f"{name}.toml", folder)
    edition = load_edition(str(path))
    questions = tuple(change(edition.questions))
    if questions != edition.questions:
        write_edition(replace(edition, questions=questions, sha256=digest(questions)), path)
    return path


def _taken_in_today(name: str, folder: Path) -> Path:
    """Take the file of an older edition in again, in the spelling of today."""
    text = (FOLDER / f"{name}.toml").read_text(encoding="utf-8")
    for older, today in SPELLING:
        text = text.replace(older, today)
    source, path = folder / f"{name}.toml", folder / f"{name}.jsonl"
    source.write_text(text, encoding="utf-8")
    assert main(["import-edition", str(source), "--out", str(path)]) == 0
    return path


# --------------------------------------------------------------------------
# An older edition is what it was
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", OLDER)
def test_an_older_edition_is_recognised(name: str) -> None:
    older = OLDER[name]
    edition = load_edition(str(FOLDER / f"{name}.jsonl"))
    assert (edition.name, edition.generator_version, edition.sha256) == (
        name,
        older.version,
        older.sha256,
    )
    assert made_by_first_reader(older.version) and not made_by_first_reader(older.version_today)
    for version in (older.version, older.version_today):
        assert made_from_question_file(version)
        assert is_readers_batch(version) == name.startswith("readers-")
        assert is_course(version) == name.startswith("course-")


def test_the_versions_of_today_are_the_second_ones() -> None:
    assert [older.version_today for older in OLDER.values()] == [
        QUESTION_FILE_GENERATOR,
        READERS_GENERATOR,
        COURSE_GENERATOR,
    ]


def test_a_batch_and_a_course_of_the_first_reader_are_loaded_with_their_files() -> None:
    batch = load_batch(str(FOLDER / "readers-9001.jsonl"))
    assert [sent.number for sent in batch.sent] == [9001, 9002, 9003]
    # The form feed that TOML made of \f is in the edition, and it stays there.
    assert batch.edition.questions[2].prompt.startswith("Compute $\x0crac{1}{2}")
    course = load_course(str(FOLDER / "course-9001.jsonl"))
    assert course.title == "Invented exercises" and len(course.in_force) == 4
    # As for every course, each exercise is asked a second time with a student's answer.
    assert asks_every_question(course.edition)


@pytest.mark.parametrize("name", OLDER)
def test_the_questions_of_an_older_edition_are_asked_as_before(name: str) -> None:
    path = str(FOLDER / f"{name}.jsonl")
    assert [sample.input for sample in mostlyright(edition=path).dataset] == [
        render_prompt(question) for question in load_edition(path).questions
    ]


# --------------------------------------------------------------------------
# The check of an older edition
# --------------------------------------------------------------------------


def _left_out(version: str) -> str:
    return (
        "The answers in LaTeX were left out of the comparison: an earlier version of the program "
        f"wrote them ({version}). The answer checker marks each of them correct. "
    )


#: What `verify-edition` says of each, with a place for what is said of an older edition.
CHECKED = {
    "readers-9001": (
        "A batch of readers' questions: made again from its question file, identical. {}"
        "Every answer was computed again and agrees with the sender's."
    ),
    "course-9001": (
        "A course that was sent in: made again from the file of the course, identical. {}"
        "Every answer was computed again and agrees with the sender's."
    ),
    # Here the answers are read and checked again, and nothing is compared in LaTeX.
    "invented-exercises": (
        "Made from a question file: every answer was read and checked again. The answers come "
        "from the file; only an antiderivative is checked against its integrand, the others "
        "were not computed a second time."
    ),
}


@pytest.mark.parametrize("name", OLDER)
def test_an_older_edition_still_passes_its_check(
    name: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    older = _copied(name, tmp_path)
    assert main(["verify-edition", str(older)]) == 0
    said = CHECKED[name].format(_left_out(OLDER[name].version))
    assert capsys.readouterr().out.splitlines()[-1] == said
    # Of an edition of today, its answers in LaTeX are compared as well.
    today = _taken_in_today(name, tmp_path)
    capsys.readouterr()
    assert main(["verify-edition", str(today)]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == CHECKED[name].format("")


def test_what_is_withdrawn_later_leaves_an_older_edition_as_it_is(tmp_path: Path) -> None:
    for name, text in (
        ("readers-9001", withdraw(_file("readers-9001"), {2: "Its amounts are not marked."})),
        ("course-9001", withdraw(_file("course-9001"), {1: "It can be read in two ways."})),
        ("course-9001", withdraw_course(_file("course-9001"))),
    ):
        path = _copied(name, tmp_path)
        path.with_suffix(".toml").write_text(text, encoding="utf-8")
        assert main(["verify-edition", str(path)]) == 0
        assert load_edition(str(path)).sha256 == OLDER[name].sha256


def _file(name: str) -> str:
    return (FOLDER / f"{name}.toml").read_text(encoding="utf-8")


def _first(change: Callable[[Question], Question]) -> Callable[..., Sequence[Question]]:
    """Return a change of an edition that changes its first question alone."""
    return lambda questions: (change(questions[0]), *questions[1:])


@pytest.mark.parametrize("name", ANOTHER)
@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_first(lambda q: replace(q, prompt=f"{q.prompt} Explain.")), id="text"),
        pytest.param(
            _first(
                lambda q: replace(q, answer=f"{q.answer} + 1", answer_latex=f"{q.answer_latex} + 1")
            ),
            id="answer",
        ),
        pytest.param(
            _first(lambda q: replace(q, answer_latex=f"{q.answer_latex} + 1")),
            id="another value in LaTeX",
        ),
        pytest.param(_first(lambda q: replace(q, answer_latex="")), id="no answer in LaTeX"),
        pytest.param(_first(lambda q: replace(q, verified="computed twice")), id="check"),
        pytest.param(lambda questions: questions[:-1], id="one question fewer"),
    ],
)
def test_a_change_of_an_older_edition_is_found(
    name: str,
    change: Callable[..., Sequence[Question]],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Only the way in which an answer is written in LaTeX is left out of the comparison."""
    path = _copied(name, tmp_path, change)
    assert main(["verify-edition", str(path)]) == 1
    assert capsys.readouterr().err == f"{ANOTHER[name]}\n"


def test_an_answer_in_latex_is_compared_in_an_edition_of_today(tmp_path: Path) -> None:
    r"""\frac{\left(-1\right) \sqrt{3}}{2} is minus the root of three over two, as before."""
    [first, *_] = load_edition(str(FOLDER / "readers-9001.jsonl")).questions
    today = _taken_in_today("readers-9001", tmp_path)
    edition = load_edition(str(today))
    assert first.answer == edition.questions[0].answer == "-sqrt(3)/2"
    assert first.answer_latex != edition.questions[0].answer_latex == r"- \frac{\sqrt{3}}{2}"
    assert recheck_batch(str(today)) == []
    older_form = replace(edition.questions[0], answer_latex=first.answer_latex)
    questions = (older_form, *edition.questions[1:])
    write_edition(replace(edition, questions=questions, sha256=digest(questions)), today)
    assert recheck_batch(str(today)) == [ANOTHER["readers-9001"]]


def test_the_answers_of_an_older_course_are_computed_again(tmp_path: Path) -> None:
    path = _copied("course-9001", tmp_path)
    text = _file("course-9001")
    changed = text.replace("diff(x**3, x).subs(x, 2)", "diff(x**3, x).subs(x, 3)")
    assert changed != text
    path.with_suffix(".toml").write_text(changed, encoding="utf-8")
    [problem] = recheck_course(str(path))
    assert problem.startswith("exercise 3: ")


# --------------------------------------------------------------------------
# The same files today
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "problems"),
    [
        ("invented-exercises", ["question 2: in the prompt a dollar sign belongs to no formula"]),
        (
            "readers-9001",
            [
                "question 2 (number 9002): in the prompt a dollar sign belongs to no formula",
                "question 3 (number 9003): in the prompt a backslash between double quotes was "
                r"read as a control sign (\f in \frac)",
            ],
        ),
        (
            "course-9001",
            [
                "exercise 2: in the prompt a dollar sign belongs to no formula",
                "exercise 3: in the prompt a dollar sign belongs to no formula",
            ],
        ),
    ],
)
def test_the_file_of_an_older_edition_is_not_taken_in_again_as_it_is(
    name: str, problems: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "again.jsonl"
    assert main(["import-edition", str(FOLDER / f"{name}.toml"), "--out", str(out)]) == 1
    _, *found = capsys.readouterr().err.splitlines()
    assert len(found) == len(problems) and not out.exists()
    for line, problem in zip(found, problems, strict=True):
        assert line.startswith(f"  {problem}")


@pytest.mark.parametrize("name", OLDER)
def test_a_question_file_gives_the_same_edition_as_long_as_the_version_is_the_same(
    name: str, tmp_path: Path
) -> None:
    """The page Method promises a new version when the reading of a question file changes.

    When a change of the program changes one of these digests, give the reader its next version
    in `edition`, let the program recognise the one before, and store editions of it here.
    """
    edition = load_edition(str(_taken_in_today(name, tmp_path)))
    older = OLDER[name]
    assert (edition.generator_version, edition.sha256) == (
        older.version_today,
        older.sha256_today,
    )


def test_the_page_method_names_the_version_that_read_the_file(tmp_path: Path) -> None:
    for taken, version in ((_copied, "question-file-1"), (_taken_in_today, "question-file-2")):
        folder = tmp_path / version
        folder.mkdir()
        path = taken("invented-exercises", folder)
        arguments = ["simulate", "--out", str(folder), "--edition", str(path)]
        assert main([*arguments, "--profiles", "steady"]) == 0
        page = render_site(collect(folder / "logs"), None, site=Site())["method/index.html"]
        [row] = re.findall(r"<tr>(?:(?!</tr>).)*Question file reader.*?</tr>", page, re.DOTALL)
        assert re.findall(r"question-file-\d", row) == [version]
        assert "the reading or the check of a question file changes" in row
