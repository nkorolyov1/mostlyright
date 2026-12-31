"""Adding a question type: the example of the document works, and a closed set stays closed."""

from __future__ import annotations

import re
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import ModuleType

import pytest

from mostlyright.answers.check import KINDS
from mostlyright.cli import main
from mostlyright.edition import (
    DEFAULT_PER_TEMPLATE,
    Edition,
    build_edition,
    digest,
    write_edition,
)
from mostlyright.prng import Rng
from mostlyright.questions import (
    GENERATOR_VERSION,
    GEOMETRY_GENERATOR_VERSION,
    HARDER_GENERATOR_VERSION,
    STATISTICS_GENERATOR_VERSION,
    SUBJECTS,
    TEMPLATE_SETS,
    TEMPLATES,
    UNITS_GENERATOR_VERSION,
    Question,
    base,
)

ROOT = Path(__file__).resolve().parents[2]
DOCUMENT = ROOT / "docs" / "ADDING-A-QUESTION-TYPE.md"
#: The file of the example, and its type as the program names it.
EXAMPLE = "src/mostlyright/questions/remainders.py"
ADDED = ("precalculus_review", "polynomial_remainder")
#: The sets that the guide asks.
SETS = {
    GENERATOR_VERSION,
    HARDER_GENERATOR_VERSION,
    UNITS_GENERATOR_VERSION,
    GEOMETRY_GENERATOR_VERSION,
    STATISTICS_GENERATOR_VERSION,
}


def _blocks(language: str) -> list[str]:
    """Return the blocks of the document in one language."""
    text = DOCUMENT.read_text(encoding="utf-8")
    return re.findall(rf"^```{language}\n(.*?)^```", text, re.M | re.S)


def _files() -> dict[str, str]:
    """Return the Python files of the document: each block names its file in its first line."""
    found = {}
    for block in _blocks("python"):
        name, code = block.split("\n", 1)
        found[name.removeprefix("# ")] = code
    return found


def _run(path: str, *, package: str = "") -> ModuleType:
    """Run a file of the document and return it as a module."""
    module = ModuleType(f"{package}.{Path(path).stem}" if package else Path(path).stem)
    module.__package__ = package
    exec(compile(_files()[path], path, "exec"), module.__dict__)
    return module


@contextmanager
def _the_sets_of_the_guide() -> Generator[None]:
    """Give the sets of the guide alone, and afterwards every set that the program had.

    Whoever tries the example of the document has its type in the program already, in the set of
    the example or in one of another name.  The tests of this file run the example once more:
    they must not meet that type, and must leave it in its place for the tests of its author.
    """
    sets = dict(TEMPLATE_SETS)
    types = {version: dict(found) for version, found in sets.items()}
    for version in sets.keys() - SETS:
        del TEMPLATE_SETS[version]
    try:
        yield
    finally:
        TEMPLATE_SETS.clear()
        TEMPLATE_SETS.update(sets)
    # No type was put into a set that was there, or taken out of it.
    assert types == TEMPLATE_SETS


@pytest.fixture(autouse=True)
def the_sets_stay_as_they_are() -> Iterator[None]:
    """Take away whatever a test adds to the sets of question types, and nothing else."""
    with _the_sets_of_the_guide():
        yield


@pytest.mark.parametrize("version", ["remainders-0.1", "a-set-of-another-name-0.1"])
def test_whoever_has_tried_the_example_keeps_its_type(version: str) -> None:
    """The document says to try the example, and then to run all the tests, these included."""
    module = _run(EXAMPLE, package="mostlyright.questions")
    own = TEMPLATE_SETS.pop(module.REMAINDERS_GENERATOR_VERSION)
    TEMPLATE_SETS[version] = own
    with _the_sets_of_the_guide():
        assert set(TEMPLATE_SETS) == SETS
        again = _run(EXAMPLE, package="mostlyright.questions")
        assert TEMPLATE_SETS[again.REMAINDERS_GENERATOR_VERSION] == {
            ADDED: again.polynomial_remainder
        }
    assert set(TEMPLATE_SETS) == {*SETS, version}
    assert TEMPLATE_SETS[version] is own
    assert own == {ADDED: module.polynomial_remainder}


def test_the_example_of_the_document_works_as_it_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The files are copied and the commands typed, in the order of the document."""
    monkeypatch.chdir(tmp_path)
    assert list(_files()) == [
        EXAMPLE,
        "draw.py",
        "tests/mostlyright/test_remainders.py",
    ]
    module = _run(EXAMPLE, package="mostlyright.questions")
    assert list(TEMPLATE_SETS[module.REMAINDERS_GENERATOR_VERSION]) == [ADDED]
    [commands] = [block for block in _blocks("bash") if "draw.py" in block]
    said = []
    for line in commands.splitlines():
        program, *words = line.removeprefix("uv run ").split()
        if program == "python":
            _run(words[0])
        else:
            assert program == "mostlyright"
            # The small edition stands in for the large one, which takes half a minute.
            assert main(["demo" if word == "pilot" else word for word in words]) == 0, line
        said.append(capsys.readouterr().out)
    drawn, verified, simulated, unchanged = said
    assert drawn.count("Find the remainder when $") == 30
    assert "Edition my-trial: 30 questions" in verified and "identical" in verified
    assert "Report on 4 models" in simulated and (tmp_path / "out/report/index.html").is_file()
    assert "Edition demo: 120 questions" in unchanged and "identical" in unchanged
    tests = _run("tests/mostlyright/test_remainders.py")
    tests.test_sixty_questions_are_different_and_solved_again_from_their_text()


def _add_to_the_first_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """Put the type of the example into the first set, which has published editions."""
    module = _run(EXAMPLE, package="mostlyright.questions")
    del TEMPLATE_SETS[module.REMAINDERS_GENERATOR_VERSION]
    more = {**TEMPLATES, ADDED: module.polynomial_remainder}
    monkeypatch.setitem(TEMPLATE_SETS, GENERATOR_VERSION, more)


def _change_a_type(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let a type of the first set draw one number more than it did."""
    key = ("algebra", "determinant")
    now = TEMPLATE_SETS[GENERATOR_VERSION]

    def changed(rng: Rng, level: int) -> object:
        rng.below(2)
        return TEMPLATES[key](rng, level)

    monkeypatch.setitem(TEMPLATE_SETS, GENERATOR_VERSION, {**now, key: changed})


ADDED_TO_A_CLOSED_SET = (
    "The program has a question type that this edition does not have: "
    "precalculus_review/polynomial_remainder. A set of types is closed once an edition of it is "
    "published: see docs/ADDING-A-QUESTION-TYPE.md."
)
CHANGED_OR_ANOTHER_VERSION = (
    "Generated again from its name and salt: 5 questions differ. The file was changed, or made "
    "with another version of the generator or of SymPy."
)


def test_verify_edition_names_a_type_that_was_added_to_the_set_of_an_edition(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The questions of the edition are the same as before: no version is to blame."""
    _add_to_the_first_set(monkeypatch)
    assert main(["verify-edition", "demo"]) == 1
    assert capsys.readouterr().err.splitlines() == [ADDED_TO_A_CLOSED_SET]
    # The document shows the same words.
    [shown] = _blocks("text")
    assert " ".join(shown.split()) == ADDED_TO_A_CLOSED_SET


def test_verify_edition_counts_the_questions_that_a_changed_type_makes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The small edition has five questions of each type."""
    _change_a_type(monkeypatch)
    assert main(["verify-edition", "demo"]) == 1
    assert capsys.readouterr().err.splitlines() == [CHANGED_OR_ANOTHER_VERSION]


def test_verify_edition_says_both_when_a_type_is_added_and_another_one_changed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _add_to_the_first_set(monkeypatch)
    _change_a_type(monkeypatch)
    assert main(["verify-edition", "demo"]) == 1
    assert capsys.readouterr().err.splitlines() == [
        ADDED_TO_A_CLOSED_SET,
        CHANGED_OR_ANOTHER_VERSION,
    ]


def test_verify_edition_names_every_type_that_was_added(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _add_to_the_first_set(monkeypatch)
    now = TEMPLATE_SETS[GENERATOR_VERSION]
    monkeypatch.setitem(
        TEMPLATE_SETS, GENERATOR_VERSION, {**now, ("algebra", "remainder_again"): now[ADDED]}
    )
    assert main(["verify-edition", "demo"]) == 1
    assert (
        "question types that this edition does not have: precalculus_review/polynomial_remainder, "
        "algebra/remainder_again. A set"
    ) in capsys.readouterr().err


@pytest.fixture(scope="module")
def small() -> Edition:
    """Two questions of each type of geometry: an edition that is made in a moment."""
    return build_edition("small", per_template=2, generator=GEOMETRY_GENERATOR_VERSION)


def _found_wrong(edition: Edition, path: Path, capsys: pytest.CaptureFixture[str]) -> list[str]:
    """Write an edition into a file and return what `verify-edition` finds wrong with it."""
    write_edition(replace(edition, sha256=digest(edition.questions)), path)
    assert main(["verify-edition", str(path)]) == 1
    shown = capsys.readouterr()
    assert shown.out.splitlines() == [
        f"Edition small: {len(edition.questions)} questions, digest matches the file."
    ]
    return shown.err.splitlines()


SAME_BUT_FOR_THE_ORDER = (
    "Generated again from its name and salt: the questions are the same, but their order is not."
)


def test_verify_edition_says_when_only_the_order_of_the_questions_differs(
    small: Edition,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An edition has its subjects in the order of the program's list of subjects."""
    monkeypatch.setattr("mostlyright.edition.SUBJECTS", dict(reversed(SUBJECTS.items())))
    assert _found_wrong(small, tmp_path / "small.jsonl", capsys) == [SAME_BUT_FOR_THE_ORDER]


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (lambda questions: questions[::-1], SAME_BUT_FOR_THE_ORDER),
        (
            lambda questions: questions[::2],
            "Generated again from its name and salt: the file lacks 12 of the 24 questions. The "
            "questions that it holds are the same.",
        ),
        (
            lambda questions: (*questions, questions[0]),
            "Generated again from its name and salt: the questions are the same, but the file "
            "holds some more than once.",
        ),
        (
            lambda questions: (replace(questions[0], answer="5"), *questions[1:]),
            "Generated again from its name and salt: 1 question differs. The file was changed, or "
            "made with another version of the generator or of SymPy.",
        ),
    ],
    ids=["order", "part", "twice", "one"],
)
def test_verify_edition_says_in_what_way_the_questions_of_a_file_differ(
    small: Edition,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[tuple[Question, ...]], tuple[Question, ...]],
    said: str,
) -> None:
    changed = replace(small, questions=change(small.questions))
    assert _found_wrong(changed, tmp_path / "small.jsonl", capsys) == [said]


def test_verify_edition_names_a_set_that_the_program_does_not_have(
    small: Edition, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """So it is with a trial edition whose type is not in the program of the reader."""
    unknown = replace(small, generator_version="remainders-0.1")
    assert _found_wrong(unknown, tmp_path / "small.jsonl", capsys) == [
        "Its questions cannot be made again: they are of the set of question types "
        "remainders-0.1, which this version of the program does not have. It has these sets: "
        f"{', '.join(TEMPLATE_SETS)}."
    ]


def test_the_document_gives_the_kinds_of_answer_the_random_numbers_and_the_tries() -> None:
    text = DOCUMENT.read_text(encoding="utf-8")
    assert sorted(re.findall(r"^\| `(\w+)` \|", text, re.M)) == sorted(KINDS)
    [listed] = re.findall(r"\*\*`rng`\*\* gives .*?\): (.*?)\. Take no", text, re.S)
    names = re.findall(r"`(\w+)`", listed)
    assert len(names) == 6 and all(callable(getattr(Rng, name)) for name in names)
    assert f"After {base._MAX_ATTEMPTS} tries the program stops" in " ".join(text.split())


def test_the_document_says_who_writes_the_note_and_the_entry_of_a_new_set() -> None:
    """CONTRIBUTING.md asks for a note with a new generator version, which every new set has."""
    rules = " ".join((ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8").split())
    assert (
        "a change to how questions are made a new generator version (`docs/METHOD.md`, section 7). "
        "Each gets a note in `src/mostlyright/changes.toml`"
    ) in rules
    text = " ".join(DOCUMENT.read_text(encoding="utf-8").split())
    assert (
        "You need not write the note in `src/mostlyright/changes.toml` that "
        "[CONTRIBUTING.md](../CONTRIBUTING.md) asks for with a new generator version: the note on "
        "a new set is written when the guide begins to ask it."
    ) in text
    assert (
        "A new edition that comes with the program also needs an entry in "
        "`src/mostlyright/commits.toml`: a test names the edition when the entry is missing. "
        "None of this is needed to send in a type."
    ) in text


def test_build_edition_explains_the_file_and_the_number_of_questions(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["build-edition", "--help"])
    assert stopped.value.code == 0
    shown = " ".join(capsys.readouterr().out.split())
    assert "--out OUT the file to write, with one question on a line" in shown
    assert f"how many questions of each type (by default {DEFAULT_PER_TEMPLATE})" in shown
