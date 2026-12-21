"""Editions: fixed question sets with a digest."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from knownanswer.edition import (
    build_edition,
    load_edition,
    packaged_editions,
    read_edition,
    write_edition,
)
from knownanswer.questions import SUBJECTS


def test_packaged_editions() -> None:
    assert packaged_editions() == ["demo", "pilot"]
    demo, pilot = load_edition("demo"), load_edition("pilot")
    assert Counter(q.subject for q in demo.questions) == dict.fromkeys(SUBJECTS, 20)
    assert Counter(q.subject for q in pilot.questions) == dict.fromkeys(SUBJECTS, 200)
    assert len({q.id for q in pilot.questions}) == 1200
    assert len({q.prompt for q in pilot.questions}) == 1200


def test_the_demo_edition_can_be_generated_again() -> None:
    stored = load_edition("demo")
    rebuilt = build_edition("demo", per_template=stored.per_template, salt=stored.salt)
    assert rebuilt.sha256 == stored.sha256
    assert rebuilt.questions == stored.questions


def test_a_changed_file_is_refused(tmp_path: Path) -> None:
    edition = build_edition("small", per_template=1)
    path = tmp_path / "small.jsonl"
    write_edition(edition, path)
    assert read_edition(path) == edition
    assert load_edition(str(path)) == edition
    text = path.read_text(encoding="utf-8")
    first_question = text.splitlines()[1]
    changed = first_question.replace('"level":1', '"level":2')
    assert changed != first_question
    path.write_text(text.replace(first_question, changed), encoding="utf-8")
    with pytest.raises(ValueError, match="does not match its digest"):
        read_edition(path)


def test_a_salt_gives_other_questions() -> None:
    plain = build_edition("small", per_template=1)
    salted = build_edition("small", per_template=1, salt="public beacon value")
    assert plain.sha256 != salted.sha256


def test_an_unknown_edition_is_named_in_the_error() -> None:
    with pytest.raises(FileNotFoundError, match="no-such-edition"):
        load_edition("no-such-edition")


def test_an_edition_needs_at_least_one_question_per_template() -> None:
    with pytest.raises(ValueError):
        build_edition("empty", per_template=0)
