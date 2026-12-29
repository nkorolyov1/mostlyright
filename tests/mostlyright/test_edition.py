"""Editions: fixed question sets with a digest."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from mostlyright.answers.check import browser_check, check_answer
from mostlyright.answers.quantity import read_reference, rounded_quantity, shown_quantity
from mostlyright.edition import (
    build_edition,
    load_edition,
    load_geometry_edition,
    load_harder_edition,
    load_second_edition,
    load_statistics_edition,
    load_units_edition,
    packaged_editions,
    read_edition,
    repeated,
    write_edition,
)
from mostlyright.questions import (
    GEOMETRY_GENERATOR_VERSION,
    GEOMETRY_TEMPLATES,
    HARDER_GENERATOR_VERSION,
    STATISTICS_GENERATOR_VERSION,
    STATISTICS_TEMPLATES,
    UNIT_TEMPLATES,
    UNITS_GENERATOR_VERSION,
    subjects_of,
)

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


#: The first edition of the physics and chemistry set, and the digest of its questions.
UNITS, UNITS_DIGEST = (
    "units-2026-12",
    "a4e16d7d0a8ecbf31517264ed95280997ee4a97eb086f9ffb5a2701dbcf3ccef",
)


#: The first edition of the geometry set, and the digest of its questions.
GEOMETRY, GEOMETRY_DIGEST = (
    "geometry-2026-12",
    "bd487017e418f8ae4bb892a92ccb2e49b8316b70e3e6f9707de105303f940193",
)


#: The first edition of the probability and statistics set, and the digest of its questions.
STATISTICS, STATISTICS_DIGEST = (
    "statistics-2026-12",
    "62b3bb9c128da2a4cd0c4321b541bf53f21f8a35c33d40558e12bc5ef73f7bb0",
)


def test_packaged_editions() -> None:
    assert packaged_editions() == ["demo", GEOMETRY, HARDER, "pilot", SECOND, STATISTICS, UNITS]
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


def test_the_published_units_edition_has_two_hundred_questions_in_each_subject() -> None:
    units = load_units_edition(UNITS)
    assert (units.name, units.sha256) == (UNITS, UNITS_DIGEST)
    assert (units.generator_version, units.per_template) == (UNITS_GENERATOR_VERSION, 20)
    # The salt is the output value of a pulse of a public randomness beacon: 512 bits.
    assert len(units.salt) == 128 and int(units.salt, 16) > 0
    subjects = subjects_of(UNITS_GENERATOR_VERSION)
    assert subjects == ["physics", "chemistry"]
    assert Counter(q.subject for q in units.questions) == dict.fromkeys(subjects, 200)
    assert set(Counter((q.subject, q.template) for q in units.questions).values()) == {20}
    assert len(UNIT_TEMPLATES) == 20
    assert {q.kind for q in units.questions} == {"quantity"}
    assert len({q.id for q in units.questions}) == 400
    assert len({q.prompt for q in units.questions}) == 400
    # The edition can be made again from its name and its salt, question for question.
    rebuilt = build_edition(
        UNITS, per_template=units.per_template, salt=units.salt, generator=UNITS_GENERATOR_VERSION
    )
    assert rebuilt.sha256 == units.sha256 and rebuilt.questions == units.questions
    # It is an edition of its own set: neither the harder table nor the first takes it.
    with pytest.raises(ValueError, match="harder"):
        load_harder_edition(UNITS)
    with pytest.raises(ValueError, match="whose answer has a unit"):
        load_units_edition("pilot")


def test_the_published_geometry_edition_has_thirty_questions_of_each_type() -> None:
    geometry = load_geometry_edition(GEOMETRY)
    assert (geometry.name, geometry.sha256) == (GEOMETRY, GEOMETRY_DIGEST)
    version = GEOMETRY_GENERATOR_VERSION
    assert (geometry.generator_version, geometry.per_template) == (version, 30)
    # The salt is the output value of a pulse of a public randomness beacon: 512 bits.
    assert len(geometry.salt) == 128 and int(geometry.salt, 16) > 0
    subjects = subjects_of(version)
    assert subjects == ["plane_geometry", "solid_geometry"]
    assert Counter(q.subject for q in geometry.questions) == dict.fromkeys(subjects, 180)
    assert set(Counter((q.subject, q.template) for q in geometry.questions).values()) == {30}
    assert len(GEOMETRY_TEMPLATES) == 12
    # Each type is asked at its three levels, ten questions at each.
    levels = Counter((q.subject, q.template, q.level) for q in geometry.questions)
    assert len(levels) == 36 and set(levels.values()) == {10}
    assert {q.kind for q in geometry.questions} == {"number"}
    assert len({q.id for q in geometry.questions}) == 360
    assert len({q.prompt for q in geometry.questions}) == 360
    # The edition can be made again from its name and its salt, question for question.
    rebuilt = build_edition(
        GEOMETRY, per_template=geometry.per_template, salt=geometry.salt, generator=version
    )
    assert rebuilt.sha256 == geometry.sha256 and rebuilt.questions == geometry.questions
    # It is an edition of its own set: no other table takes it, and it takes no other.
    with pytest.raises(ValueError, match="harder"):
        load_harder_edition(GEOMETRY)
    with pytest.raises(ValueError, match="whose answer has a unit"):
        load_units_edition(GEOMETRY)
    for other in ("pilot", HARDER, SECOND, UNITS):
        with pytest.raises(ValueError, match="no questions of the geometry set"):
            load_geometry_edition(other)


def test_the_published_statistics_edition_has_fifteen_questions_of_each_type() -> None:
    statistics = load_statistics_edition(STATISTICS)
    assert (statistics.name, statistics.sha256) == (STATISTICS, STATISTICS_DIGEST)
    version = STATISTICS_GENERATOR_VERSION
    assert (statistics.generator_version, statistics.per_template) == (version, 15)
    # The salt is the output value of a pulse of a public randomness beacon: 512 bits.
    assert len(statistics.salt) == 128 and int(statistics.salt, 16) > 0
    subjects = subjects_of(version)
    assert subjects == ["probability", "statistics"]
    assert Counter(q.subject for q in statistics.questions) == dict.fromkeys(subjects, 180)
    assert set(Counter((q.subject, q.template) for q in statistics.questions).values()) == {15}
    assert len(STATISTICS_TEMPLATES) == 24
    # Each type is asked at its three levels, five questions at each.
    levels = Counter((q.subject, q.template, q.level) for q in statistics.questions)
    assert len(levels) == 72 and set(levels.values()) == {5}
    assert {q.kind for q in statistics.questions} == {"number", "tuple"}
    assert len({q.id for q in statistics.questions}) == 360
    assert len({q.prompt for q in statistics.questions}) == 360
    # The edition can be made again from its name and its salt, question for question.
    rebuilt = build_edition(
        STATISTICS, per_template=statistics.per_template, salt=statistics.salt, generator=version
    )
    assert rebuilt.sha256 == statistics.sha256 and rebuilt.questions == statistics.questions
    # It is an edition of its own set: no other table takes it, and it takes no other.
    with pytest.raises(ValueError, match="harder"):
        load_harder_edition(STATISTICS)
    with pytest.raises(ValueError, match="whose answer has a unit"):
        load_units_edition(STATISTICS)
    with pytest.raises(ValueError, match="no questions of the geometry set"):
        load_geometry_edition(STATISTICS)
    for other in ("pilot", HARDER, SECOND, UNITS, GEOMETRY):
        with pytest.raises(ValueError, match="no questions of the probability and statistics"):
            load_statistics_edition(other)


def test_every_answer_of_the_units_edition_is_right_as_asked_for_and_as_shown() -> None:
    for question in load_units_edition(UNITS).questions:
        spec = question.spec()
        assert browser_check(spec), question.id
        reference = read_reference(question.answer)
        # With three significant figures, as the question asks for it, and as a page shows it.
        asked = rounded_quantity(reference.value, reference.unit)
        for text in (asked, shown_quantity(question.answer)):
            verdict = check_answer(f"ANSWER: {text}", spec)
            assert verdict.outcome.value == "correct", (question.id, text, verdict)
        # Without its unit the same number is not an answer.
        bare = check_answer(f"ANSWER: {asked.split(' ', 1)[0]}", spec)
        assert (bare.outcome.value, bare.reason) == ("invalid", "no_unit"), question.id
