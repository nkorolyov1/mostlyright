"""Editions: fixed question sets with a digest."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from mostlyright.edition import (
    build_edition,
    load_edition,
    load_harder_edition,
    load_second_edition,
    packaged_editions,
    read_edition,
    repeated,
    write_edition,
)
from mostlyright.questions import HARDER_GENERATOR_VERSION, subjects_of

#: The first published edition of the harder set, and the digest of its questions.
HARDER, HARDER_DIGEST = (
    "harder-2026-12",
    "85dc2baf4656a0f8991a1bd790eb884bef29890878a0750d0390547477af5fa2",
)


#: The second edition of the questions of the guide, and the digest of its questions.
SECOND, SECOND_DIGEST = (
    "second-2026-12",
    "28aac629462ccadef07c7bc62cc4c9d74e3af3311195d400cb445f37be3c75ce",
)


def test_packaged_editions() -> None:
    assert packaged_editions() == ["demo", HARDER, "pilot", SECOND]
    demo, pilot = load_edition("demo"), load_edition("pilot")
    assert Counter(q.subject for q in demo.questions) == dict.fromkeys(subjects_of(), 20)
    assert Counter(q.subject for q in pilot.questions) == dict.fromkeys(subjects_of(), 200)
    assert len({q.id for q in pilot.questions}) == 1200
    assert len({q.prompt for q in pilot.questions}) == 1200


def test_the_demo_edition_can_be_generated_again() -> None:
    stored = load_edition("demo")
    rebuilt = build_edition("demo", per_template=stored.per_template, salt=stored.salt)
    assert rebuilt.sha256 == stored.sha256
    assert rebuilt.questions == stored.questions


def test_the_published_harder_edition_has_a_hundred_questions_in_each_subject() -> None:
    harder = load_harder_edition(HARDER)
    assert (harder.name, harder.sha256) == (HARDER, HARDER_DIGEST)
    assert (harder.generator_version, harder.per_template) == (HARDER_GENERATOR_VERSION, 20)
    # The salt is the output value of a pulse of a public randomness beacon: 512 bits.
    assert len(harder.salt) == 128 and int(harder.salt, 16) > 0
    subjects = subjects_of(HARDER_GENERATOR_VERSION)
    assert Counter(q.subject for q in harder.questions) == dict.fromkeys(subjects, 100)
    assert set(Counter((q.subject, q.template) for q in harder.questions).values()) == {20}
    assert len({q.id for q in harder.questions}) == 600
    prompts = {q.prompt for q in harder.questions}
    assert len(prompts) == 600
    assert not prompts & {q.prompt for q in load_edition("pilot").questions}


@pytest.mark.slow
def test_the_published_harder_edition_can_be_generated_again() -> None:
    stored = load_edition(HARDER)
    rebuilt = build_edition(
        HARDER,
        per_template=stored.per_template,
        salt=stored.salt,
        generator=stored.generator_version,
    )
    assert rebuilt.sha256 == stored.sha256
    assert rebuilt.questions == stored.questions


def test_the_published_second_edition_draws_the_first_one_again() -> None:
    pilot = load_edition("pilot")
    second = load_second_edition(SECOND, pilot)
    assert (second.name, second.sha256) == (SECOND, SECOND_DIGEST)
    assert (second.generator_version, second.per_template) == (
        pilot.generator_version,
        pilot.per_template,
    )
    # The salt is the output value of a pulse of a public randomness beacon: 512 bits.
    assert len(second.salt) == 128 and int(second.salt, 16) > 0
    types = Counter((q.subject, q.template, q.level, q.kind) for q in second.questions)
    assert types == Counter((q.subject, q.template, q.level, q.kind) for q in pilot.questions)
    assert Counter(q.subject for q in second.questions) == dict.fromkeys(subjects_of(), 200)
    assert len({q.id for q in second.questions}) == 1200
    assert len({q.prompt for q in second.questions}) == 1200
    # A type with few different questions gives some of them in both editions.
    assert repeated(pilot, second) == 74
    assert repeated(pilot, second) == len(
        {q.prompt for q in pilot.questions} & {q.prompt for q in second.questions}
    )
    assert repeated(pilot, pilot) == 1200


@pytest.mark.slow
def test_the_published_second_edition_can_be_generated_again() -> None:
    stored = load_edition(SECOND)
    rebuilt = build_edition(SECOND, per_template=stored.per_template, salt=stored.salt)
    assert rebuilt.sha256 == stored.sha256
    assert rebuilt.questions == stored.questions


def test_a_second_edition_holds_the_types_of_the_first_and_other_questions(
    tmp_path: Path,
) -> None:
    demo = load_edition("demo")
    with pytest.raises(ValueError, match="holds the questions of 'demo' itself"):
        load_second_edition("demo", demo)
    with pytest.raises(ValueError, match=r"of the set harder-0\.2, not 0\.1"):
        load_second_edition(HARDER, demo)
    again = build_edition("again", per_template=1, salt="another draw")
    path = tmp_path / "again.jsonl"
    write_edition(again, path)
    assert load_second_edition(str(path), demo) == again
    # A question file has no types to draw again.
    with pytest.raises(ValueError, match="made from a question file"):
        load_second_edition(str(path), replace(demo, generator_version="question-file-1"))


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
