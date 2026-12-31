"""Editions: fixed, reproducible sets of questions.

An edition is a pure function of its name, its salt and the number of
questions per template.  It is stored as a JSON-lines file with a SHA-256
digest, so that every run of an edition asks exactly the same questions and
anyone can confirm that a file was not changed.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

import sympy

from .questions import (
    GENERATOR_VERSION,
    GEOMETRY_GENERATOR_VERSION,
    STATISTICS_GENERATOR_VERSION,
    SUBJECTS,
    TEMPLATE_SETS,
    UNITS_GENERATOR_VERSION,
    Question,
    make_question,
)

EDITION_FORMAT = 1
DEFAULT_PER_TEMPLATE = 50

#: The generator version of an edition made from a question file: its
#: questions and answers were written by a person (see `question_file`).
QUESTION_FILE_GENERATOR = "question-file-2"


#: The generator version of a batch of questions that readers sent in, which is made from a
#: question file too (see `readers`), and the names of such batches.
READERS_GENERATOR = "question-file-readers-2"
READERS_NAME = re.compile(r"readers-[0-9]{4}")
#: The generator version of a course that was sent in: the exercises of one course as one
#: question file (see `courses`), and the names of such editions.
COURSE_GENERATOR = "question-file-course-2"
COURSE_NAME = re.compile(r"course-[0-9]{4}")
#: The first version of each of these three.  It wrote some answers in LaTeX in another way and
#: took in some texts that are refused now.  An edition that it made does not change: it is still
#: read, and checked as it was made (see `question_file`).
FIRST_READER = {
    QUESTION_FILE_GENERATOR: "question-file-1",
    READERS_GENERATOR: "question-file-readers-1",
    COURSE_GENERATOR: "question-file-course-1",
}


def is_readers_batch(generator_version: str) -> bool:
    """Tell by its generator version whether an edition is a batch of readers' questions."""
    return generator_version in (READERS_GENERATOR, FIRST_READER[READERS_GENERATOR])


def is_course(generator_version: str) -> bool:
    """Tell by its generator version whether an edition is a course that was sent in."""
    return generator_version in (COURSE_GENERATOR, FIRST_READER[COURSE_GENERATOR])


def made_from_question_file(generator_version: str) -> bool:
    """Tell by its generator version whether an edition was made from a question file."""
    return generator_version.startswith("question-file-")


def made_by_first_reader(generator_version: str) -> bool:
    """Tell whether an edition was made by the first version of the question file reader."""
    return generator_version in FIRST_READER.values()


@dataclass(frozen=True, slots=True)
class Edition:
    """A named set of questions and the digest of its content."""

    name: str
    salt: str
    per_template: int
    generator_version: str
    questions: tuple[Question, ...]
    sha256: str

    def by_subject(self) -> dict[str, list[Question]]:
        """Return the questions grouped by subject, in the fixed subject order."""
        groups: dict[str, list[Question]] = {subject: [] for subject in SUBJECTS}
        for question in self.questions:
            groups[question.subject].append(question)
        return {subject: found for subject, found in groups.items() if found}


def _line(record: dict[str, Any]) -> str:
    return json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(questions: tuple[Question, ...] | list[Question]) -> str:
    """Return the SHA-256 digest of the questions in their canonical form."""
    content = "\n".join(_line(question.to_record()) for question in questions)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def template_order(generator: str = GENERATOR_VERSION) -> list[tuple[str, str]]:
    """Return the templates of a set: subjects in their fixed order, then template names."""
    subjects = list(SUBJECTS)
    return sorted(TEMPLATE_SETS[generator], key=lambda key: (subjects.index(key[0]), key[1]))


def build_edition(
    name: str,
    *,
    per_template: int = DEFAULT_PER_TEMPLATE,
    salt: str = "",
    generator: str = GENERATOR_VERSION,
) -> Edition:
    """Generate an edition from one set of question types.

    Every question passes its checks or this raises.
    """
    if per_template < 1:
        raise ValueError("per_template must be at least 1")
    if generator not in TEMPLATE_SETS:
        raise ValueError(f"unknown generator version {generator}; known: {list(TEMPLATE_SETS)}")
    questions: list[Question] = []
    for subject, template in template_order(generator):
        seen: set[str] = set()
        for index in range(per_template):
            question = make_question(
                subject,
                template,
                index,
                edition=name,
                salt=salt,
                avoid=seen,
                generator=generator,
            )
            seen.add(question.prompt)
            questions.append(question)
    return Edition(
        name=name,
        salt=salt,
        per_template=per_template,
        generator_version=generator,
        questions=tuple(questions),
        sha256=digest(questions),
    )


def write_edition(edition: Edition, path: Path) -> None:
    """Write an edition as JSON lines: one header line, then one line per question."""
    header = {
        "type": "edition",
        "format": EDITION_FORMAT,
        "name": edition.name,
        "salt": edition.salt,
        "per_template": edition.per_template,
        "generator_version": edition.generator_version,
        "sympy_version": sympy.__version__,
        "questions": len(edition.questions),
        "subjects": dict(Counter(question.subject for question in edition.questions)),
        "sha256": edition.sha256,
    }
    lines = [_line(header), *(_line(question.to_record()) for question in edition.questions)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_edition(text: str, source: str = "edition") -> Edition:
    """Read an edition from the text of its file and confirm its digest."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"{source} is empty")
    header = json.loads(lines[0])
    if header.get("type") != "edition" or header.get("format") != EDITION_FORMAT:
        raise ValueError(f"{source} is not an edition file of format {EDITION_FORMAT}")
    questions = tuple(Question.from_record(json.loads(line)) for line in lines[1:])
    found = digest(questions)
    if found != header["sha256"] or len(questions) != header["questions"]:
        raise ValueError(f"{source} does not match its digest: the file was changed")
    return Edition(
        name=header["name"],
        salt=header["salt"],
        per_template=header["per_template"],
        generator_version=header["generator_version"],
        questions=questions,
        sha256=found,
    )


def read_edition(path: Path) -> Edition:
    """Read an edition file."""
    return parse_edition(path.read_text(encoding="utf-8"), str(path))


def packaged_editions() -> list[str]:
    """Return the names of the editions shipped inside the package."""
    folder = resources.files("mostlyright") / "editions"
    return sorted(
        entry.name.removesuffix(".jsonl")
        for entry in folder.iterdir()
        if entry.name.endswith(".jsonl")
    )


def packaged_file(edition: Edition) -> bytes | None:
    """Return the packaged file of an edition as it stands, or None when it has none.

    An edition has one when a packaged edition has its name and its digest.  The file
    names the SymPy version that made it, which a file written again would not keep.
    """
    if edition.name not in packaged_editions():
        return None
    data = (resources.files("mostlyright") / "editions" / f"{edition.name}.jsonl").read_bytes()
    try:
        found = parse_edition(data.decode("utf-8"), f"edition {edition.name}")
    except ValueError:
        return None
    return data if found.sha256 == edition.sha256 else None


def load_edition(name_or_path: str) -> Edition:
    """Load an edition by the name of a packaged edition or by a file path."""
    path = Path(name_or_path)
    if path.suffix == ".jsonl" and path.is_file():
        return read_edition(path)
    packaged = resources.files("mostlyright") / "editions" / f"{name_or_path}.jsonl"
    if packaged.is_file():
        return parse_edition(packaged.read_text(encoding="utf-8"), f"edition {name_or_path}")
    available = ", ".join(packaged_editions()) or "none"
    raise FileNotFoundError(
        f"There is no edition '{name_or_path}'. Packaged editions: {available}. "
        "Build one with: mostlyright build-edition NAME --out FILE.jsonl"
    )


def load_second_edition(name_or_path: str, first: Edition) -> Edition:
    """Load an edition as the second edition of the questions of the guide.

    It holds the question types of the guide's own edition, drawn again.  An edition of
    other types is refused, and so is one that holds the guide's own questions: the page
    says that these are the same types of question with new numbers, and that would be
    untrue of it.
    """
    edition = load_edition(name_or_path)
    if made_from_question_file(first.generator_version):
        raise ValueError(
            f"edition '{first.name}' was made from a question file, so its questions "
            "cannot be drawn again: it has no second edition"
        )
    if edition.generator_version != first.generator_version:
        raise ValueError(
            f"edition '{edition.name}' is no second edition of '{first.name}': its questions "
            f"are of the set {edition.generator_version}, not {first.generator_version}"
        )
    if edition.sha256 == first.sha256:
        raise ValueError(f"edition '{edition.name}' holds the questions of '{first.name}' itself")
    return edition


def repeated(first: Edition, second: Edition) -> int:
    """Return how many questions of the second edition the first one asks as well.

    A type with few different questions can give the same one in two draws.  Two questions
    are the same when they are of the same type and read the same.
    """
    asked = {(question.subject, question.template, question.prompt) for question in first.questions}
    return sum(
        (question.subject, question.template, question.prompt) in asked
        for question in second.questions
    )


def load_units_edition(name_or_path: str) -> Edition:
    """Load an edition for the table of physics and chemistry.

    Its questions are of the types whose answer is a number with a unit.  An edition of
    another set is refused: the page says what these questions are and how an answer to
    them is checked, and that would be untrue of it.
    """
    edition = load_edition(name_or_path)
    if edition.generator_version != UNITS_GENERATOR_VERSION:
        raise ValueError(
            f"edition '{edition.name}' holds no questions whose answer has a unit. "
            "Build one that does with: mostlyright build-edition NAME --units --out FILE.jsonl"
        )
    return edition


def load_geometry_edition(name_or_path: str) -> Edition:
    """Load an edition for the table of geometry.

    Its questions are of the types of plane and solid geometry.  An edition of another set
    is refused: the page says what these questions are, and that would be untrue of it.
    """
    edition = load_edition(name_or_path)
    if edition.generator_version != GEOMETRY_GENERATOR_VERSION:
        raise ValueError(
            f"edition '{edition.name}' holds no questions of the geometry set. "
            "Build one that does with: mostlyright build-edition NAME --geometry --out FILE.jsonl"
        )
    return edition


def load_statistics_edition(name_or_path: str) -> Edition:
    """Load an edition for the table of probability and statistics.

    Its questions are of the types of probability and statistics.  An edition of another set
    is refused: the page says what these questions are, and that would be untrue of it.
    """
    edition = load_edition(name_or_path)
    if edition.generator_version != STATISTICS_GENERATOR_VERSION:
        raise ValueError(
            f"edition '{edition.name}' holds no questions of the probability and statistics set. "
            "Build one that does with: mostlyright build-edition NAME --statistics --out FILE.jsonl"
        )
    return edition


def load_harder_edition(name_or_path: str) -> Edition:
    """Load an edition for the table of harder questions.

    It is one of the harder question types or comes from a question file.  An edition of
    the first set, of the set with units, of the geometry set or of the set of probability
    and statistics is refused: the page says how the harder questions were made, and that
    would be untrue of it.
    """
    edition = load_edition(name_or_path)
    others = (
        GENERATOR_VERSION,
        UNITS_GENERATOR_VERSION,
        GEOMETRY_GENERATOR_VERSION,
        STATISTICS_GENERATOR_VERSION,
    )
    if edition.generator_version in others:
        raise ValueError(
            f"edition '{edition.name}' holds no harder questions. "
            "Build one that does with: mostlyright build-edition NAME --harder --out FILE.jsonl"
        )
    if is_readers_batch(edition.generator_version):
        raise ValueError(
            f"edition '{edition.name}' is a batch of readers' questions, which are counted on "
            "their own"
        )
    return edition
