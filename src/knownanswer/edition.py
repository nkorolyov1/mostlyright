"""Editions: fixed, reproducible sets of questions.

An edition is a pure function of its name, its salt and the number of
questions per template.  It is stored as a JSON-lines file with a SHA-256
digest, so that every run of an edition asks exactly the same questions and
anyone can confirm that a file was not changed.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

import sympy

from .questions import GENERATOR_VERSION, SUBJECTS, TEMPLATE_SETS, Question, make_question

EDITION_FORMAT = 1
DEFAULT_PER_TEMPLATE = 50

#: The generator version of an edition made from a question file: its
#: questions and answers were written by a person (see `question_file`).
QUESTION_FILE_GENERATOR = "question-file-1"


def made_from_question_file(generator_version: str) -> bool:
    """Tell by its generator version whether an edition was made from a question file."""
    return generator_version.startswith("question-file-")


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
    folder = resources.files("knownanswer") / "editions"
    return sorted(
        entry.name.removesuffix(".jsonl")
        for entry in folder.iterdir()
        if entry.name.endswith(".jsonl")
    )


def load_edition(name_or_path: str) -> Edition:
    """Load an edition by the name of a packaged edition or by a file path."""
    path = Path(name_or_path)
    if path.suffix == ".jsonl" and path.is_file():
        return read_edition(path)
    packaged = resources.files("knownanswer") / "editions" / f"{name_or_path}.jsonl"
    if packaged.is_file():
        return parse_edition(packaged.read_text(encoding="utf-8"), f"edition {name_or_path}")
    available = ", ".join(packaged_editions()) or "none"
    raise FileNotFoundError(
        f"There is no edition '{name_or_path}'. Packaged editions: {available}. "
        "Build one with: knownanswer build-edition NAME --out FILE.jsonl"
    )


def load_harder_edition(name_or_path: str) -> Edition:
    """Load an edition for the table of harder questions.

    It is one of the harder question types or comes from a question file.  An edition of
    the first set is refused: the page says how the harder questions were made, and that
    would be untrue of it.
    """
    edition = load_edition(name_or_path)
    if edition.generator_version == GENERATOR_VERSION:
        raise ValueError(
            f"edition '{edition.name}' holds no harder questions. "
            "Build one that does with: knownanswer build-edition NAME --harder --out FILE.jsonl"
        )
    return edition
