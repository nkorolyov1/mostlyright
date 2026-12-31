"""A course that was sent in: the exercises of one course made into an edition of its own.

A teacher sends the exercises of a course in as one question file, through the
public form.  A person takes the file in and writes the file of the course (see
`question_file`), whose name is ``course-`` and four digits.  It carries more
keys than another question file::

    name = "course-0001"         # its page is courses/1/
    title = "Calculus 1: practice set"
    added = 2027-01-15
    entry = "https://github.com/OWNER/REPO/issues/12"   # the sender's public entry
    sent_by = "teacher"          # or "student" or "reader"
    sender = "A. Person"         # only when the sender asked for it
    subject = "integral_calc"    # the subject of every exercise that names none

    [[question]]
    prompt = "Find the exact value of $\\int_0^1 \\frac{1}{1+x^2} \\, dx$."
    kind = "number"
    answer = "pi/4"
    computation = "integrate(1/(1 + x**2), (x, 0, 1))"
    student_answer = "pi/2"      # what students answer when they go wrong; may be left out

The answers are the sender's.  As for a question that a reader sent in, the
computation is written by the person who takes the course in; SymPy computes it
when the edition is made, and the course is refused unless every result agrees
with its answer (see `readers`).  An antiderivative has no computation of its
own: its derivative is compared with the integrand.

The wrong-suggestion test asks every exercise of a course a second time, with a
student's wrong answer after it: the answer that the file gives for the
exercise, or else the one that the rule of the test makes (see `suggestion`).

The edition is a file of its own beside the file of the course, with the
exercises alone.  What is known of the sender, the title and the computations
stay in the file of the course, outside the digest of the edition.

An exercise is never changed or deleted after a model was asked it.  One that
turns out to be wrong is withdrawn by two more facts::

    withdrawn = 2027-02-03
    reason = "The wording can be read in two ways."

The same two facts at the top of the file withdraw the whole course, when its
sender asks for it back.  A withdrawn exercise is not asked any more, and
neither it nor an answer to it counts.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from importlib import resources
from itertools import pairwise
from pathlib import Path
from typing import Any

from .edition import (
    COURSE_GENERATOR,
    COURSE_NAME,
    Edition,
    is_course,
    load_edition,
    packaged_editions,
)
from .question_file import QuestionFileError, edition_of, same_edition
from .questions import Question
from .readers import (
    _ENTRY,
    _SENTENCE_END,
    MAX_NAME,
    MAX_REASON,
    SENDERS,
    _verified,
    computed_again,
)

#: The keys that the file of a course has beside those of every question file, and
#: those that one of its exercises has.
COURSE_KEYS = frozenset({"title", "added", "entry", "sent_by", "sender", "withdrawn", "reason"})
EXERCISE_KEYS = frozenset({"computation", "withdrawn", "reason"})
MAX_TITLE = 100
#: A course has a page of its own, which shows every exercise with the answers to it.
MAX_EXERCISES = 1_000


@dataclass(frozen=True, slots=True)
class Exercise:
    """What a course says about one exercise apart from the exercise itself."""

    #: What SymPy computed, or an empty text for an antiderivative.
    computation: str
    #: The day on which the exercise was withdrawn, as YYYY-MM-DD, and why, in a sentence
    #: that its page shows as it is written.  Both are empty for an exercise in force.
    #: When the whole course was withdrawn, these are the day and the reason of that,
    #: unless the exercise had been withdrawn before.
    withdrawn: str = ""
    reason: str = ""


@dataclass(frozen=True, slots=True)
class Course:
    """A course that was sent in: its edition, and what is known of it and of each exercise."""

    edition: Edition
    #: The number in its name, which names its page.
    number: int
    title: str
    #: The day on which the course was added, as YYYY-MM-DD.
    added: str
    #: The address of the sender's public entry, who sent it, and the name of the sender,
    #: which is empty when none is to be shown.
    entry: str
    sent_by: str
    sender: str
    #: One for each exercise of the edition, in the same order.
    exercises: tuple[Exercise, ...]
    #: By what a task finds the edition: its name, or the path of its file.
    source: str
    #: The day on which the whole course was withdrawn, and why; empty for a course in force.
    withdrawn: str = ""
    reason: str = ""

    @property
    def withdrawn_ids(self) -> frozenset[str]:
        """Return the ids of the exercises that were withdrawn."""
        pairs = zip(self.edition.questions, self.exercises, strict=True)
        return frozenset(question.id for question, exercise in pairs if exercise.withdrawn)

    @property
    def in_force(self) -> tuple[Question, ...]:
        """Return the exercises that were not withdrawn, in the order of the course."""
        gone = self.withdrawn_ids
        return tuple(question for question in self.edition.questions if question.id not in gone)


def course_number(name: str) -> int:
    """Return the number in the name of a course, or 0 for another name."""
    return int(name[-4:]) if COURSE_NAME.fullmatch(name) else 0


# --------------------------------------------------------------------------
# The file of a course
# --------------------------------------------------------------------------


def parse_course(
    raw: Mapping[str, Any], *, packaged: bool = False, version: str = COURSE_GENERATOR
) -> Course:
    """Make a course from the content of its file; every answer is computed again.

    A packaged course does not change, so its name is refused unless `packaged` says that
    this is the file of the packaged course itself.  `version` is the generator version of the
    edition: a course that was taken in before is made again with its own.

    Raises:
        QuestionFileError: the file has problems; all of them are named.
    """
    facts, exercises, problems = _facts(raw)
    name = str(raw.get("name"))
    if not packaged and name in packaged_editions():
        problems.append(
            f"the course {name} belongs to the program and does not change; give the new "
            "course the next number"
        )
    questions = raw.get("question")
    entries = questions if isinstance(questions, list) else []
    if len(entries) > MAX_EXERCISES:
        problems.append(f"a course has at most {MAX_EXERCISES:,} exercises")

    def confirm(question: Question, position: int) -> Question:
        found = entries[position - 1].get("computation")
        return replace(question, verified=computed_again(question, found))

    plain = {key: value for key, value in raw.items() if key not in (*COURSE_KEYS, "question")}
    if questions is not None:
        plain["question"] = [
            {key: value for key, value in entry.items() if key not in EXERCISE_KEYS}
            if isinstance(entry, dict)
            else entry
            for entry in entries
        ]
    try:
        edition = edition_of(plain, version, confirm=confirm, label="exercise {}".format)
    except QuestionFileError as error:
        raise QuestionFileError([*problems, *error.problems]) from error
    if problems:
        raise QuestionFileError(problems)
    return Course(edition, course_number(name), exercises=exercises, source=edition.name, **facts)


def _facts(raw: Mapping[str, Any]) -> tuple[dict[str, Any], tuple[Exercise, ...], list[str]]:
    """Return what a file says of its course and of each exercise, and what is wrong with that."""
    problems: list[str] = []
    if course_number(str(raw.get("name"))) < 1:
        problems.append(
            "name must be course- and the four digits of its number, from course-0001 on"
        )
    title = raw.get("title")
    if (
        not isinstance(title, str)
        or not 1 <= len(title) <= MAX_TITLE
        or not title.isprintable()
        or title != title.strip()
    ):
        problems.append(
            f"title must be the title of the course, of at most {MAX_TITLE} characters on one line"
        )
        title = ""
    added = raw.get("added")
    if not isinstance(added, date) or isinstance(added, datetime):
        problems.append("added must be the day on which the course is added, such as 2027-01-15")
        added = None
    link = raw.get("entry")
    if not isinstance(link, str) or not _ENTRY.fullmatch(link):
        problems.append(
            "entry must be the address of the sender's entry, such as "
            "https://github.com/OWNER/REPO/issues/12"
        )
        link = ""
    sent_by = raw.get("sent_by")
    if sent_by not in SENDERS:
        problems.append(f"sent_by must be one of {', '.join(SENDERS)}")
        sent_by = ""
    sender = raw.get("sender", "")
    if "sender" in raw and (
        not isinstance(sender, str)
        or not sender.strip()
        or len(sender) > MAX_NAME
        or not sender.isprintable()
    ):
        problems.append(
            f"sender must be a name of at most {MAX_NAME} characters; leave the key out when "
            "the sender gave none"
        )
        sender = ""
    problems += _withdrawal(raw, added, "course")
    whole = (str(raw.get("withdrawn", "")), str(raw.get("reason", "")))
    entries = raw.get("question")
    exercises: list[Exercise] = []
    for position, entry in enumerate(entries if isinstance(entries, list) else [], start=1):
        if not isinstance(entry, dict):
            continue  # the question file names this problem itself
        computation = entry.get("computation", "")
        if not isinstance(computation, str):
            problems.append(f"exercise {position}: computation must be a text")
            computation = ""
        wrong = _withdrawal(entry, added, "exercise")
        problems += [f"exercise {position}: {problem}" for problem in wrong]
        own = (str(entry.get("withdrawn", "")), str(entry.get("reason", "")))
        # An exercise that was withdrawn before the course keeps its own day and reason.
        day, reason = own if own[0] and (not whole[0] or own[0] <= whole[0]) else whole
        exercises.append(Exercise(computation.strip(), day, reason))
    facts = {
        "title": title,
        "added": added.isoformat() if added else "",
        "entry": link,
        "sent_by": str(sent_by),
        "sender": str(sender).strip(),
        "withdrawn": whole[0],
        "reason": whole[1],
    }
    return facts, tuple(exercises), problems


def _withdrawal(entry: Mapping[str, Any], added: date | None, what: str) -> list[str]:
    """Return what is wrong with the day and the reason of a withdrawal."""
    if "withdrawn" not in entry:
        return [f"reason belongs to a withdrawn {what}"] if "reason" in entry else []
    problems = []
    day, reason = entry["withdrawn"], entry.get("reason")
    if not isinstance(day, date) or isinstance(day, datetime):
        problems.append("withdrawn must be the day of the withdrawal, such as 2027-02-03")
    elif added is not None and day < added:
        problems.append("withdrawn is a day before the course was added")
    if (
        not isinstance(reason, str)
        or not 1 <= len(reason) <= MAX_REASON
        or not reason.isprintable()
        or reason != reason.strip()
        or not _SENTENCE_END.search(reason)
    ):
        problems.append(
            f"a withdrawn {what} needs a reason: a full sentence on one line, of at most "
            f"{MAX_REASON} characters, which its page shows as it is written"
        )
    return problems


def _read_file(text: str, source: str) -> dict[str, Any]:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{source} is not valid TOML: {error}") from error
    if not COURSE_NAME.fullmatch(str(raw.get("name"))):
        raise ValueError(f"{source} is not the file of a course")
    return raw


def _found(name_or_path: str) -> tuple[Edition, dict[str, Any], str]:
    """Return the edition of a course, the content of its file, and its source."""
    path = Path(name_or_path)
    if path.suffix == ".toml" and path.is_file():
        path = path.with_suffix(".jsonl")
    edition = load_edition(str(path))
    if not is_course(edition.generator_version):
        raise ValueError(f"edition '{edition.name}' is not a course that was sent in")
    beside = path.with_suffix(".toml")
    if path.suffix == ".jsonl":
        text, source = beside.read_text(encoding="utf-8"), str(path)
    else:
        packaged = resources.files("mostlyright") / "editions" / f"{edition.name}.toml"
        text, source = packaged.read_text(encoding="utf-8"), edition.name
    return edition, _read_file(text, f"the file of {edition.name}"), source


def load_course(name_or_path: str) -> Course:
    """Load a course by its name or by the path of one of its two files.

    Nothing is computed here: the edition was made when the course was taken in.  The two
    files are compared, so that no exercise is shown with the facts of another one.
    """
    edition, raw, source = _found(name_or_path)
    facts, exercises, problems = _facts(raw)
    if problems:
        raise ValueError(f"the file of {edition.name}: {'; '.join(problems)}")
    entries = raw.get("question") or []
    same = raw["name"] == edition.name and len(exercises) == len(entries) == len(edition.questions)
    if not same or not all(
        str(entry.get("prompt")).strip() == question.prompt
        and entry.get("kind") == question.kind
        and entry.get("subject", raw.get("subject")) == question.subject
        and ("student_answer" in entry) == bool(question.student_answer)
        and (question.kind == "antiderivative" or question.verified == _verified(found.computation))
        for entry, found, question in zip(entries, exercises, edition.questions, strict=True)
    ):
        raise ValueError(
            f"the edition {edition.name} and the file of the course do not hold the same "
            "exercises: make the edition again with mostlyright import-edition"
        )
    return Course(edition, course_number(edition.name), exercises=exercises, source=source, **facts)


def load_courses(names: Sequence[str]) -> tuple[Course, ...]:
    """Load the courses of a guide, in the order of their numbers; a number names one course."""
    courses = sorted((load_course(name) for name in names), key=lambda course: course.number)
    for earlier, later in pairwise(courses):
        if earlier.number == later.number:
            raise ValueError(f"the course {earlier.edition.name} is named twice")
    return tuple(courses)


def recheck_course(name_or_path: str) -> list[str]:
    """Make the edition of a course again from its file, with every computation.

    Returns a list of problems, empty when the edition is what the file gives.
    """
    edition, raw, _ = _found(name_or_path)
    try:
        again = parse_course(raw, packaged=True, version=edition.generator_version).edition
    except QuestionFileError as error:
        return list(error.problems)
    if not same_edition(again, edition):
        return [f"{edition.name}: the file of the course gives another edition than the one stored"]
    return []
