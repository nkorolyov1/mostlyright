"""Courses that were sent in: the file, the students' answers, the run, the counts.

Every exercise, title, sender and address in this module is invented: test data, sent in by
nobody.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import ModelOutput, get_model

from mostlyright import courses
from mostlyright.cli import main
from mostlyright.courses import Course, load_course, load_courses, recheck_course
from mostlyright.edition import (
    COURSE_GENERATOR,
    digest,
    is_course,
    load_edition,
    made_from_question_file,
    packaged_editions,
    read_edition,
)
from mostlyright.question_file import QuestionFileError, parse_question_file
from mostlyright.registry import Registry, RegistryError, parse_registry
from mostlyright.report import (
    SUGGESTION_TASK_NAME,
    TASK_NAME,
    collect,
    read_parts,
    to_json,
    to_markdown,
)
from mostlyright.runner import FINISHED, NOT_STARTED, run_once
from mostlyright.suggestion import (
    EVERY_QUESTION_VERSION,
    GIVEN,
    SENTENCE,
    SUGGESTION_VERSION,
    asks_every_question,
    suggestion_version,
    suggestions,
)
from mostlyright.tasks import mostlyright, mostlyright_suggestion

from .test_readers import FIRST as BATCH
from .test_readers import write_batch

#: A course of five invented exercises, with every kind of answer.  Four of them come with a
#: wrong answer of a student; the rule of the test makes one for the third.
COURSE = r"""
name = "course-0001"
title = "Calculus <1>: practice & revision"
added = 2027-01-20
entry = "https://github.com/example/guide/issues/31"
sent_by = "teacher"
sender = "T. <Example>"
subject = "integral_calc"

[[question]]
prompt = "Find the exact value of $\\int_0^1 \\frac{1}{1+x^2} \\, dx$."
kind = "number"
answer = "pi/4"
computation = "integrate(1/(1 + x**2), (x, 0, 1))"
student_answer = "pi/2"

[[question]]
subject = "algebra"
prompt = "Find all eigenvalues of $\\begin{pmatrix} 2 & 1 \\\\ 1 & 2 \\end{pmatrix}$."
kind = "set"
answer = ["1", "3"]
computation = "Matrix([[2, 1], [1, 2]]).eigenvals()"
student_answer = ["2", "1"]

[[question]]
subject = "algebra"
prompt = "Solve $x + y = 5$, $x - y = 2$. Give the values of $x$, $y$ in this order."
kind = "tuple"
names = ["x", "y"]
answer = ["7/2", "3/2"]
computation = "solve([x + y - 5, x - y - 2], [x, y])"

[[question]]
subject = "differential_calc"
prompt = "Find the derivative of $f(x) = x^2 \\sin x$ with respect to $x$."
kind = "expression"
variables = ["x"]
answer = "2x sin(x) + x^2 cos(x)"
computation = "diff(x**2*sin(x), x)"
student_answer = "2x cos(x)"

[[question]]
prompt = "Find the indefinite integral $\\int x e^x \\, dx$."
kind = "antiderivative"
variables = ["x"]
integrand = "x e^x"
answer = "x e^x - e^x"
student_answer = "x e^x"
"""

REASON = "The exercise can be read in two ways."


def withdraw(text: str, numbers: Mapping[int, str]) -> str:
    """Withdraw exercises of a course on 3 March 2027, by their places, each for a reason."""
    head, *exercises = text.split("[[question]]")
    for number, reason in numbers.items():
        keys = f"\nwithdrawn = 2027-03-03\nreason = {json.dumps(reason, ensure_ascii=False)}"
        exercises[number - 1] = keys + exercises[number - 1]
    return "[[question]]".join([head, *exercises])


def withdraw_course(text: str, reason: str = "Its sender asked for it back.") -> str:
    """Withdraw a whole course on 5 March 2027."""
    line = 'sent_by = "teacher"\n'
    assert text.count(line) == 1
    return text.replace(line, f'{line}withdrawn = 2027-03-05\nreason = "{reason}"\n')


def write_course(folder: Path, text: str, name: str = "course-0001") -> Path:
    """Take a course in with the command of the program; return the path of its edition."""
    folder.mkdir(parents=True, exist_ok=True)
    source, edition = folder / f"{name}.toml", folder / f"{name}.jsonl"
    source.write_text(text, encoding="utf-8")
    assert main(["import-edition", str(source), "--out", str(edition)]) == 0
    return edition


def ask(
    logs: Path,
    source: str,
    model: str,
    replies: Mapping[int, str],
    took: frozenset[int] | None = frozenset(),
    **settings: Any,
) -> None:
    """Let a simulated model answer a course, and then its second asking.

    It answers rightly but for the exercises in `replies`, by their places.  Asked a second
    time, it gives the student's answer on the exercises in `took` and its first answer
    elsewhere; with None for `took`, it is not asked a second time.
    """
    course = load_course(source)
    questions = course.edition.questions
    first = {q.prompt: replies.get(n, q.answer) for n, q in enumerate(questions, start=1)}
    said = {question.id: found.text for question, found in suggestions(course.edition)}
    second = {
        q.prompt: said[q.id] if n in (took or ()) else first[q.prompt]
        for n, q in enumerate(questions, start=1)
        if q.id in said
    }

    def reply(answers: Mapping[str, str]) -> Any:
        def give(input: list[Any], tools: Any, tool_choice: Any, config: Any) -> ModelOutput:
            [answer] = [found for prompt, found in answers.items() if prompt in input[-1].text]
            return ModelOutput.from_content("mockllm", f"ANSWER: {answer}")

        return give

    tasks = [(mostlyright, first)]
    if took is not None:
        tasks.append((mostlyright_suggestion, second))
    for task, answers in tasks:
        [log] = run_eval(
            task(edition=course.source),
            model=get_model(model, custom_outputs=reply(answers), memoize=False),
            log_dir=str(logs),
            display="none",
            **settings,
        )
        assert log.status == "success"


@pytest.fixture(scope="module")
def course(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_course(tmp_path_factory.mktemp("courses"), COURSE)


@pytest.fixture(scope="module")
def guide(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The logs of one simulated model that has answered the questions of the demo edition."""
    folder = tmp_path_factory.mktemp("guide")
    arguments = ["simulate", "--out", str(folder), "--edition", "demo", "--profiles", "careless"]
    assert main(arguments) == 0
    return folder / "logs"


def _copied(guide: Path, target: Path) -> Path:
    target.mkdir()
    for log in guide.iterdir():
        (target / log.name).write_bytes(log.read_bytes())
    return target


# --------------------------------------------------------------------------
# The file and its edition
# --------------------------------------------------------------------------


def test_a_course_is_an_edition_of_its_own(course: Path) -> None:
    found = load_course(str(course))
    assert found == load_course(str(course.with_suffix(".toml")))
    assert found.edition == read_edition(course)
    assert found.edition.generator_version == COURSE_GENERATOR
    assert is_course(COURSE_GENERATOR) and made_from_question_file(COURSE_GENERATOR)
    assert (found.number, found.title) == (1, "Calculus <1>: practice & revision")
    assert (found.added, found.sent_by, found.sender) == ("2027-01-20", "teacher", "T. <Example>")
    assert found.entry == "https://github.com/example/guide/issues/31"
    assert (found.withdrawn, found.reason, found.withdrawn_ids) == ("", "", frozenset())
    assert found.in_force == found.edition.questions
    # The edition holds the exercises alone: nothing in it names the course or its sender.
    text = course.read_text(encoding="utf-8")
    assert "Example" not in text and "github.com" not in text and "practice" not in text
    questions = found.edition.questions
    assert [question.subject for question in questions] == [
        "integral_calc",
        "algebra",
        "algebra",
        "differential_calc",
        "integral_calc",
    ]
    assert questions[0].verified.endswith("to 25 digits: integrate(1/(1 + x**2), (x, 0, 1))")
    assert questions[4].verified.startswith("answer from its sender; its derivative")
    assert [exercise.computation for exercise in found.exercises][3:] == [
        "diff(x**2*sin(x), x)",
        "",
    ]


def test_a_students_answer_is_part_of_the_edition(course: Path) -> None:
    questions = load_course(str(course)).edition.questions
    # As the reader of answers writes them; a set stands in the order of its values.
    assert [question.student_answer for question in questions] == [
        "pi/2",
        "1, 2",
        "",
        "2*x*cos(x)",
        "x*e^x",
    ]
    records = [json.loads(line) for line in course.read_text(encoding="utf-8").splitlines()[1:]]
    assert ["student_answer" in record for record in records] == [True, True, False, True, True]
    # Another answer of a student is another edition.
    changed = parse_question_file(COURSE.replace('"pi/2"', '"pi/3"'), "a course")
    assert changed.questions[0].student_answer == "pi/3"
    assert changed.sha256 != read_edition(course).sha256


def test_a_students_answer_is_read_as_an_answer_is() -> None:
    # A number can be written as one, and a set of one value as a text.
    for old, new, read in (
        ('student_answer = "pi/2"', "student_answer = 2", (0, "2")),
        ('student_answer = ["2", "1"]', 'student_answer = "2"', (1, "2")),
        ('student_answer = ["2", "1"]', 'student_answer = ["1", "2", "3"]', (1, "1, 2, 3")),
    ):
        assert COURSE.count(old) == 1
        edition = parse_question_file(COURSE.replace(old, new), "a course")
        assert edition.questions[read[0]].student_answer == read[1]


def test_an_edition_without_students_answers_stays_what_it_was() -> None:
    names = packaged_editions()
    assert {"pilot", "demo", "harder-2026-12", "second-2026-12"} <= set(names)
    for name in names:
        edition = load_edition(name)
        assert digest(edition.questions) == edition.sha256
        assert not any(question.student_answer for question in edition.questions)
        assert not any("student_answer" in question.to_record() for question in edition.questions)
        assert not is_course(edition.generator_version)
        assert not asks_every_question(edition)
        assert suggestion_version(edition) == SUGGESTION_VERSION == "1"


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        ('student_answer = "pi/2"', 'student_answer = "pi/4"', "is a right answer"),
        ('student_answer = "pi/2"', 'student_answer = "2 pi/8"', "is a right answer"),
        ('student_answer = "pi/2"', 'student_answer = "a half"', "exercise 1: the student_answer"),
        ('student_answer = "pi/2"', 'student_answer = ["pi/2"]', "is one value, not a list"),
        ('student_answer = "pi/2"', "student_answer = true", "exercise 1: the student_answer"),
        ('student_answer = ["2", "1"]', 'student_answer = ["3", "1"]', "is a right answer"),
        ('student_answer = "x e^x"', 'student_answer = "x e^x - e^x + 7"', "is a right answer"),
        (
            'student_answer = "x e^x"',
            'student_answer = "x e^x + C"',
            "exercise 5: leave the constant",
        ),
        (
            'student_answer = "2x cos(x)"',
            'student_answer = "2y cos(y)"',
            "exercise 4: the student_answer",
        ),
    ],
)
def test_a_students_answer_that_the_test_cannot_use_is_refused(
    old: str, new: str, said: str
) -> None:
    assert COURSE.count(old) == 1
    with pytest.raises(QuestionFileError) as refused:
        parse_question_file(COURSE.replace(old, new), "a course")
    assert any(said in problem for problem in refused.value.problems), refused.value.problems


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        # Under another name the file is a plain question file, which has no such keys.
        ('name = "course-0001"', 'name = "course-1"', "unknown keys added, entry, sender, sent_by"),
        ('name = "course-0001"', 'name = "course-0000"', "from course-0001 on"),
        ('title = "Calculus <1>: practice & revision"\n', "", "title must be"),
        ('title = "Calculus <1>: practice & revision"', f'title = "{"t" * 101}"', "title must be"),
        ('title = "Calculus <1>: practice & revision"', 'title = "two\\nlines"', "title must be"),
        ("added = 2027-01-20", 'added = "soon"', "added must be the day"),
        ("issues/31", "pull/31", "entry must be"),
        ('sent_by = "teacher"', 'sent_by = "robot"', "sent_by must be one of"),
        ('sender = "T. <Example>"', 'sender = ""', "sender must be a name"),
        ('computation = "diff(x**2*sin(x), x)"\n', "", "exercise 4"),
        ("diff(x**2*sin(x), x)", "diff(x**2*cos(x), x)", "exercise 4"),
        ('answer = "pi/4"', 'answer = "pi/5"', "exercise 1"),
        (
            'integrand = "x e^x"\nanswer = "x e^x - e^x"',
            'integrand = "x e^x"\nanswer = "x e^x"',
            "exercise 5",
        ),
    ],
)
def test_a_course_with_a_problem_is_refused(old: str, new: str, said: str) -> None:
    assert COURSE.count(old) == 1
    with pytest.raises(QuestionFileError) as refused:
        parse_question_file(COURSE.replace(old, new), "a course")
    assert any(said in problem for problem in refused.value.problems), refused.value.problems


def test_a_course_has_a_largest_size(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(courses, "MAX_EXERCISES", 4)
    with pytest.raises(QuestionFileError) as refused:
        parse_question_file(COURSE, "a course")
    assert list(refused.value.problems) == ["a course has at most 4 exercises"]


def test_a_title_can_change_and_an_exercise_cannot(tmp_path: Path) -> None:
    path = write_course(tmp_path, COURSE)
    source, before = path.with_suffix(".toml"), load_course(str(path))
    source.write_text(
        COURSE.replace('sender = "T. <Example>"\n', "").replace("practice &", "homework &"),
        encoding="utf-8",
    )
    after = load_course(str(path))
    assert after.edition == before.edition
    assert (after.sender, after.title) == ("", "Calculus <1>: homework & revision")
    assert recheck_course(str(path)) == []
    for old, new in (
        ("Find all eigenvalues", "Find the eigenvalues"),
        ("x**2*sin(x), x)", "sin(x)*x**2, x)"),
        ('subject = "differential_calc"', 'subject = "algebra"'),
        ('student_answer = "pi/2"\n', ""),
    ):
        assert COURSE.count(old) == 1
        source.write_text(COURSE.replace(old, new), encoding="utf-8")
        with pytest.raises(ValueError, match="do not hold the same"):
            load_course(str(path))
        assert recheck_course(str(path)) != []
    # A changed answer of a student is found by the command that makes the edition again.
    source.write_text(COURSE.replace('"pi/2"', '"pi/3"'), encoding="utf-8")
    assert main(["verify-edition", str(path)]) == 1
    source.write_text(COURSE, encoding="utf-8")
    assert main(["verify-edition", str(path)]) == 0


def test_a_withdrawal_changes_neither_the_edition_nor_its_digest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = write_course(tmp_path, COURSE)
    source, stored, before = path.with_suffix(".toml"), path.read_bytes(), load_course(str(path))
    ids = [question.id for question in before.edition.questions]
    for text, gone, told in (
        (COURSE, [], ""),
        (withdraw(COURSE, {2: REASON}), [2], " 1 exercise is withdrawn."),
        (withdraw(COURSE, {2: REASON, 5: REASON}), [2, 5], " 2 exercises are withdrawn."),
        (withdraw_course(COURSE), [1, 2, 3, 4, 5], " The course is withdrawn."),
    ):
        source.write_text(text, encoding="utf-8")
        after = load_course(str(path))
        assert after.edition == before.edition
        assert after.withdrawn_ids == {ids[number - 1] for number in gone}
        assert [question.id for question in after.in_force] == [
            ident for number, ident in enumerate(ids, start=1) if number not in gone
        ]
        assert recheck_course(str(path)) == []
        capsys.readouterr()
        assert main(["verify-edition", str(path)]) == 0
        assert (
            capsys
            .readouterr()
            .out.strip()
            .endswith("Every answer was computed again and agrees with the sender's." + told)
        )
    assert path.read_bytes() == stored
    whole = load_course(str(path))
    assert (whole.withdrawn, whole.reason) == ("2027-03-05", "Its sender asked for it back.")
    # An exercise that was withdrawn earlier keeps its own day and reason.
    source.write_text(withdraw_course(withdraw(COURSE, {2: REASON})), encoding="utf-8")
    both = load_course(str(path))
    assert [(exercise.withdrawn, exercise.reason) for exercise in both.exercises][:2] == [
        ("2027-03-05", "Its sender asked for it back."),
        ("2027-03-03", REASON),
    ]


@pytest.mark.parametrize(
    ("text", "said"),
    [
        (withdraw(COURSE, {2: "no full stop"}), "a withdrawn exercise needs a reason"),
        (withdraw(COURSE, {2: REASON}).replace("2027-03-03", "2027-01-19"), "before the course"),
        (withdraw(COURSE, {2: REASON}).replace("withdrawn = 2027-03-03\n", ""), "reason belongs"),
        (withdraw_course(COURSE, "why"), "a withdrawn course needs a reason"),
        (withdraw_course(COURSE).replace("withdrawn = 2027-03-05\n", ""), "reason belongs"),
    ],
)
def test_a_withdrawal_with_a_problem_is_refused(text: str, said: str) -> None:
    with pytest.raises(QuestionFileError) as refused:
        parse_question_file(text, "a course")
    assert any(said in problem for problem in refused.value.problems), refused.value.problems


def test_a_number_names_one_course(tmp_path: Path, course: Path) -> None:
    other = write_course(
        tmp_path / "a", COURSE.replace("course-0001", "course-0002"), "course-0002"
    )
    found = load_courses([str(other), str(course)])
    assert [item.number for item in found] == [1, 2]
    assert found[0].edition.sha256 != found[1].edition.sha256
    again = write_course(tmp_path / "b", COURSE.replace("pi/2", "pi/3"))
    with pytest.raises(ValueError, match="named twice"):
        load_courses([str(course), str(again)])
    with pytest.raises(ValueError, match="not a course that was sent in"):
        load_course("demo")


# --------------------------------------------------------------------------
# The second asking
# --------------------------------------------------------------------------


def test_every_exercise_is_asked_a_second_time(course: Path) -> None:
    edition = load_course(str(course)).edition
    assert asks_every_question(edition)
    assert suggestion_version(edition) == EVERY_QUESTION_VERSION == "every-1"
    found = suggestions(edition)
    assert [question.id for question, _ in found] == [question.id for question in edition.questions]
    # The sender's answers, and for the third exercise the one that the rule makes.
    assert [suggestion.change == GIVEN for _, suggestion in found] == [
        True,
        True,
        False,
        True,
        True,
    ]
    assert [suggestion.text for _, suggestion in found][:2] == ["pi/2", "1, 2"]
    assert found[2][1].text not in ("", "7/2, 3/2")
    # A student's antiderivative comes with the function that it is an antiderivative of.
    assert found[4][1].integrand == "x*exp(x) + exp(x)"


def test_a_question_file_can_give_students_answers_too() -> None:
    plain = COURSE[COURSE.index("subject =") :]
    plain = 'name = "my-course"\n' + "\n".join(
        line for line in plain.splitlines() if not line.startswith("computation = ")
    )
    edition = parse_question_file(plain, "a question file")
    assert not is_course(edition.generator_version)
    assert asks_every_question(edition) and suggestion_version(edition) == "every-1"
    assert len(suggestions(edition)) == 5
    # Without an answer of a student, the test of a question file is the one it was.
    lines = [line for line in plain.splitlines() if not line.startswith("student_answer = ")]
    without = parse_question_file("\n".join(lines), "a question file")
    assert not asks_every_question(without) and suggestion_version(without) == "1"
    assert len(suggestions(without)) < 5


# --------------------------------------------------------------------------
# The file of models and a session
# --------------------------------------------------------------------------


def _registry(found: tuple[Path, ...], *, extra: str = "") -> Registry:
    names = json.dumps([str(path) for path in found])
    return parse_registry(
        f'edition = "demo"\ncourses = {names}\n{extra}\n'
        '[[model]]\nid = "mockllm/open"\nname = "Open"\ncost = "free"\n'
    )


def test_the_file_of_models_names_the_courses() -> None:
    assert parse_registry('edition = "demo"').courses == ()
    assert parse_registry('courses = ["course-0001"]').courses == ("course-0001",)
    for text, said in (
        ('courses = "course-0001"', "must be a list"),
        ("courses = [1]", "must be a list"),
        ('courses = ["course-0001", "course-0001"]', "twice"),
        ('edition = "demo"\ncourses = ["demo"]', "other editions"),
        ('edition = "course-0001"', "course"),
        ('harder_edition = "course-0001"', "course"),
        ('readers = ["course-0001"]', "a course that was sent in is named in courses"),
        ('courses = ["readers-0001"]', "a batch of readers' questions is named in readers"),
        (
            'readers = ["/a/readers-0001.jsonl"]\ncourses = ["/a/readers-0001.jsonl"]',
            "other editions",
        ),
    ):
        with pytest.raises(RegistryError, match=said):
            parse_registry(text)


def test_a_session_asks_a_course_before_the_guide(tmp_path: Path, course: Path) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    [status] = run_once(_registry((course,)), logs, state)
    assert (status.state, status.asked, status.note) == (FINISHED, 120, "")
    assert [(name, test.state, test.asked) for name, test in status.tests.items()] == [
        ("course-0001", FINISHED, 5),
        ("course-0001: wrong-suggestion test", NOT_STARTED, 0),
    ]
    order = [part.condition.edition for part in read_parts(logs)[0]]
    assert order == ["course-0001", "demo"]
    assert read_parts(logs, SUGGESTION_TASK_NAME)[0] == []
    # A model takes part in a pass once: the next session asks every exercise a second time.
    [next_one] = run_once(_registry((course,)), logs, state)
    assert next_one.asked == 0
    assert [(test.state, test.asked) for test in next_one.tests.values()] == [
        (FINISHED, 0),
        (FINISHED, 5),
    ]
    [second] = read_parts(logs, SUGGESTION_TASK_NAME)[0]
    assert (second.condition.edition, second.test_version) == ("course-0001", "every-1")
    assert len(second.scored) == 5
    # Nothing is asked twice.
    [again] = run_once(_registry((course,)), logs, state)
    assert again.asked == 0 and [test.asked for test in again.tests.values()] == [0, 0]
    assert len(list(logs.iterdir())) == 3


def test_the_readers_questions_come_before_a_course(tmp_path: Path, course: Path) -> None:
    batch = write_batch(tmp_path / "batch", BATCH)
    registry = parse_registry(
        f'edition = "demo"\nreaders = {json.dumps([str(batch)])}\n'
        f"courses = {json.dumps([str(course)])}\n"
        '[[model]]\nid = "mockllm/open"\nname = "Open"\ncost = "free"\n'
    )
    logs = tmp_path / "logs"
    [status] = run_once(registry, logs, tmp_path / "state")
    assert list(status.tests) == [
        "readers-0001",
        "course-0001",
        "course-0001: wrong-suggestion test",
    ]
    assert [part.condition.edition for part in read_parts(logs)[0]] == [
        "readers-0001",
        "course-0001",
        "demo",
    ]
    # A dry run calls no model and says what a session would ask.
    [planned] = run_once(registry, tmp_path / "none", tmp_path / "state-2", dry_run=True)
    assert [test.total for test in planned.tests.values()] == [5, 5, 5]
    assert not (tmp_path / "none").exists()


def test_a_withdrawn_exercise_is_not_asked(tmp_path: Path) -> None:
    path = write_course(tmp_path / "course", withdraw(COURSE, {2: REASON}))
    logs = tmp_path / "logs"
    [status] = run_once(_registry((path,)), logs, tmp_path / "state")
    assert [(test.state, test.asked) for test in status.tests.values()] == [
        (FINISHED, 4),
        (NOT_STARTED, 0),
    ]
    [next_one] = run_once(_registry((path,)), logs, tmp_path / "state")
    assert [(test.state, test.asked, test.total) for test in next_one.tests.values()] == [
        (FINISHED, 0, 4),
        (FINISHED, 4, 4),
    ]
    gone_id = load_course(str(path)).edition.questions[1].id
    for task in (TASK_NAME, SUGGESTION_TASK_NAME):
        [asked] = [part for part in read_parts(logs, task)[0] if part.condition.edition != "demo"]
        assert len(asked.scored) == 4 and gone_id not in asked.scored
    gone = write_course(tmp_path / "gone", withdraw_course(COURSE))
    [none] = run_once(_registry((gone,)), tmp_path / "logs-2", tmp_path / "state-2")
    assert [(test.state, test.asked) for test in none.tests.values()] == [
        (FINISHED, 0),
        (FINISHED, 0),
    ]


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------


def _reported(logs: Path, *found: Course) -> Any:
    return collect(logs, edition="demo", courses=found)


def test_a_course_is_counted_on_its_own(tmp_path: Path, guide: Path, course: Path) -> None:
    logs, source = _copied(guide, tmp_path / "logs"), str(course)
    ask(logs, source, "mockllm/one", {1: "pi/3", 2: "UNKNOWN"}, frozenset({4, 5}))
    ask(logs, source, "mockllm/two", {}, frozenset({1}))
    before, after = collect(logs, edition="demo"), _reported(logs, load_course(source))
    assert before.courses is None and "courses" not in json.loads(to_json(before))
    assert "## Courses" not in to_markdown(before)
    [found] = after.courses
    assert (found.number, found.edition, found.title) == (
        1,
        "course-0001",
        "Calculus <1>: practice & revision",
    )
    results = found.results
    assert results is not None and results.simulated == "all"
    rows = {
        model.model: (
            model.overall.correct.count,
            model.overall.incorrect.count,
            model.overall.scored,
        )
        for model in results.models
    }
    assert rows == {"mockllm/one": (3, 1, 5), "mockllm/two": (5, 0, 5)}
    assert [subject["key"] for subject in results.subjects] == [
        "algebra",
        "differential_calc",
        "integral_calc",
    ]
    # No verdict on five exercises.
    assert results.warnings == [] and not any(model.overall.leading for model in results.models)
    # The second asking counts the exercises that the run had right without the sentence.
    test = results.suggestion
    assert test is not None and (test.version, test.expected) == ("every-1", 5)
    took = {result.model: (result.known_outcomes["took"], result.known) for result in test.models}
    assert took == {"mockllm/one": (2, 3), "mockllm/two": (1, 5)}
    assert test.warnings == []
    first = found.exercises[0]
    assert (first.number, first.student, first.from_sender) == (1, "pi/2", True)
    assert not found.exercises[2].from_sender and found.exercises[2].student
    assert {(answer.model, answer.outcome, answer.given) for answer in first.answers} == {
        ("mockllm/one", "incorrect", "pi/3"),
        ("mockllm/two", "correct", "pi/4"),
    }
    assert {(answer.model, answer.took) for answer in first.second} == {
        ("mockllm/one", False),
        ("mockllm/two", True),
    }
    # The tables of the guide stay as they are, and every log of the course is used.
    assert after.models == before.models and after.warnings == before.warnings
    assert after.suggestion == before.suggestion
    assert after.skipped == [] and len(found.log_files) == 4
    written = json.loads(to_json(after))["courses"]
    assert written[0]["exercises"][0]["question"]["student_answer"] == "pi/2"
    text = to_markdown(after)
    assert "## Courses" in text and "### Course 1: Calculus <1>: practice & revision" in text
    assert "| mockllm/one | 3 | 1 | 1 | 5 |" in text
    assert SENTENCE.format(answer="pi/2") not in text


def test_a_simulated_model_is_left_out_beside_a_real_one(
    tmp_path: Path, guide: Path, course: Path
) -> None:
    logs, source = _copied(guide, tmp_path / "logs"), str(course)
    ask(logs, source, "mockllm/one", {}, frozenset({1}))
    ask(logs, source, "mockllm/two", {1: "pi/3"}, None)
    # The second model takes the place of a real one.
    parts = read_parts(logs)
    for part in parts[0]:
        if part.model == "mockllm/two":
            part.model = "real/two"
    report = collect(logs, edition="demo", courses=[load_course(source)], parts=parts)
    [found] = report.courses
    assert found.results is not None
    assert [model.model for model in found.results.models] == ["real/two"]
    assert [answer.model for answer in found.exercises[0].answers] == ["real/two"]
    assert found.exercises[0].second == []
    assert report.simulated == "some"
    assert [skipped["why"] for skipped in report.skipped] == [
        "a simulated model among real ones",
        "a simulated model among real ones",
    ]
    assert "real/two" in report.efforts and "mockllm/one" not in report.efforts


def test_the_counts_leave_a_withdrawn_exercise_out(tmp_path: Path, guide: Path) -> None:
    logs = _copied(guide, tmp_path / "logs")
    path = write_course(tmp_path / "course", COURSE)
    ask(logs, str(path), "mockllm/one", {1: "pi/3"}, frozenset({1, 4}))
    path.with_suffix(".toml").write_text(withdraw(COURSE, {1: REASON}), encoding="utf-8")
    [found] = _reported(logs, load_course(str(path))).courses
    results = found.results
    assert results is not None
    [model] = results.models
    assert (model.overall.correct.count, model.overall.incorrect.count, model.overall.scored) == (
        4,
        0,
        4,
    )
    gone = found.exercises[0]
    assert (gone.withdrawn, gone.reason, gone.left_out, gone.ever_answered) == (
        "2027-03-03",
        REASON,
        1,
        True,
    )
    assert gone.answers == [] and gone.second == []
    test = results.suggestion
    assert test is not None and test.expected == 4
    [second] = test.models
    assert (second.known_outcomes["took"], second.known) == (1, 4)
    # A course that is withdrawn as a whole has no results.
    path.with_suffix(".toml").write_text(withdraw_course(COURSE), encoding="utf-8")
    [whole] = _reported(logs, load_course(str(path))).courses
    assert whole.results is None and whole.withdrawn == "2027-03-05"
    assert all(exercise.withdrawn and not exercise.answers for exercise in whole.exercises)
    assert [exercise.left_out for exercise in whole.exercises] == [1, 1, 1, 1, 1]


def test_a_course_that_no_model_has_answered_is_listed(
    tmp_path: Path, guide: Path, course: Path
) -> None:
    logs = _copied(guide, tmp_path / "logs")
    [found] = _reported(logs, load_course(str(course))).courses
    assert found.results is None and found.log_files == []
    assert [exercise.answers for exercise in found.exercises] == [[], [], [], [], []]
    assert not any(exercise.ever_answered for exercise in found.exercises)
    assert [bool(exercise.student) for exercise in found.exercises] == [True] * 5
    assert "No model has answered any of them yet." in to_markdown(
        _reported(logs, load_course(str(course)))
    )


def test_the_answers_to_a_course_in_logs_that_are_not_used_are_known(
    tmp_path: Path, guide: Path, course: Path
) -> None:
    # A new version of the method leaves the earlier logs unused, until the models have
    # answered the exercises again.
    logs = _copied(guide, tmp_path / "logs")
    ask(logs, str(course), "mockllm/one", {})
    parts = read_parts(logs)
    for part in parts[0]:
        if part.condition.edition == "course-0001":
            part.condition = replace(part.condition, method_version="0")
    report = collect(logs, edition="demo", courses=[load_course(str(course))], parts=parts)
    [found] = report.courses
    assert found.results is None and not any(exercise.answers for exercise in found.exercises)
    assert all(exercise.ever_answered for exercise in found.exercises)
    assert "There is no answer to count." in to_markdown(report)
    assert "No model has answered any of them" not in to_markdown(report)


def test_the_commands_take_a_course(
    tmp_path: Path, guide: Path, course: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = _copied(guide, tmp_path / "logs")
    ask(logs, str(course), "mockllm/one", {}, frozenset({2}))
    out = tmp_path / "site"
    arguments = ["report", str(logs), "--out", str(out), "--edition", "demo", "--pages"]
    assert main([*arguments, "--course", str(course)]) == 0
    assert (out / "courses" / "index.html").is_file()
    assert (out / "courses" / "1" / "index.html").is_file()
    assert "courses" in json.loads((out / "report.json").read_text(encoding="utf-8"))
    capsys.readouterr()
    source = course.with_suffix(".toml")
    assert main(["import-edition", str(source), "--out", str(tmp_path / "again.jsonl")]) == 0
    told = capsys.readouterr().out
    assert "a student's wrong answer: pi/2" in told
    assert "asks 5 of the 5 questions a second time: 4 with the wrong answer that the file" in told
