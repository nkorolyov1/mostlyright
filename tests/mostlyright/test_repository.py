"""The documents and the settings of the repository say what the program does."""

from __future__ import annotations

import re
import tomllib
from collections import Counter
from collections.abc import Mapping
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
import yaml
from inspect_evals_lint import evaluation_names, lint_package, load_config

from mostlyright import runner
from mostlyright.cli import main
from mostlyright.edition import load_edition, made_from_question_file, packaged_editions
from mostlyright.page import names_list
from mostlyright.questions import (
    GENERATOR_VERSION,
    GEOMETRY_GENERATOR_VERSION,
    HARDER_GENERATOR_VERSION,
    HARDER_TEMPLATES,
    STATISTICS_GENERATOR_VERSION,
    TEMPLATE_SETS,
    TEMPLATES,
    UNITS_GENERATOR_VERSION,
)
from mostlyright.registry import parse_registry
from mostlyright.runner import (
    GEOMETRY_QUESTIONS,
    GRAPH_TEST,
    HARDER_QUESTIONS,
    PICTURE_TEST,
    SECOND_EDITION,
    STATISTICS_QUESTIONS,
    SUGGESTION_TEST,
    UNIT_QUESTIONS,
    Questions,
)

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "mostlyright"
WORKFLOW = ROOT / ".github" / "workflows" / "tests.yml"
TEMPLATE = ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md"
#: The documents that a visitor of the repository reads.
DOCUMENTS = [
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "SECURITY.md",
    ROOT / "CHANGELOG.md",
    ROOT / "deploy" / "README.md",
    PACKAGE / "README.md",
    PACKAGE / "editions" / "README.md",
    ROOT / "src" / "u_math" / "README.md",
    TEMPLATE,
    *sorted((ROOT / "docs").glob("*.md")),
]
#: The sets that the guide asks, by their generator versions, as the documents name them.
NAMES = {
    GENERATOR_VERSION: "the first set",
    HARDER_GENERATOR_VERSION: "the harder one",
    UNITS_GENERATOR_VERSION: "the physics and chemistry set",
    GEOMETRY_GENERATOR_VERSION: "the geometry set",
    STATISTICS_GENERATOR_VERSION: "the probability and statistics set",
}
#: Numbers, such as those of the question types that a subject has, as the documents write them.
WORDS = {4: "four", 5: "five", 6: "six", 10: "ten", 12: "twelve"}
#: The questions of the guide have no name of their own in a run.
GUIDE = ""


def _text(path: Path) -> str:
    """Return the text of a document in one line, as its reader sees the sentences."""
    return " ".join(path.read_text(encoding="utf-8").split())


def _without_code(path: Path) -> str:
    """Return a document without its blocks of code, where a # begins no heading."""
    return re.sub(r"^```.*?^```", "", path.read_text(encoding="utf-8"), flags=re.M | re.S)


def _anchors(path: Path) -> set[str]:
    """Return the addresses that the site of the repository gives the headings of a document."""
    counted: Counter[str] = Counter()
    found = set()
    for heading in re.findall(r"^#+ (.+?)\s*$", _without_code(path), re.M):
        name = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        found.add(f"{name}-{counted[name]}" if counted[name] else name)
        counted[name] += 1
    return found


def _repository() -> str:
    """Return the public address of the repository, which the citation file names."""
    citation = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    return str(citation["repository-code"])


def _leads_nowhere(path: Path) -> list[str]:
    """Return the links of a document that lead to no file or no heading of the repository."""
    own = f"{_repository()}/blob/main/"
    missing = []
    for link in re.findall(r"\]\(([^)\s]+)\)", re.sub(r"`[^`]*`", "", _without_code(path))):
        if link.startswith(own):
            base, address = ROOT, link.removeprefix(own)
        elif re.match(r"[a-z]+:", link):
            continue  # another site: a test asks no network
        else:
            base, address = path.parent, link
        name, _, heading = address.partition("#")
        target = (base / name).resolve() if name else path
        # A line of a program, as in `runner.py#L10`, is no heading.
        read = heading and target.suffix == ".md"
        if not target.exists() or (read and heading not in _anchors(target)):
            missing.append(link)
    return missing


# --------------------------------------------------------------------------
# Links and headings
# --------------------------------------------------------------------------


@pytest.mark.parametrize("path", DOCUMENTS, ids=lambda path: str(path.relative_to(ROOT)))
def test_every_link_in_the_repository_leads_to_a_file_and_a_heading(path: Path) -> None:
    assert _leads_nowhere(path) == []


def test_a_link_that_leads_nowhere_is_found(tmp_path: Path) -> None:
    (tmp_path / "other.md").write_text("# One\n\n## Two, *three*: `four`\n\n## One\n", "utf-8")
    page = tmp_path / "page.md"
    page.write_text(
        "# Page\n\n[a](other.md) [b](other.md#two-three-four) [c](other.md#one-1) [d](#page)\n"
        f"[e](https://example.org/x#y) [f]({_repository()}/blob/main/README.md#limits)\n"
        "`[in code](none.md)`\n\n```text\n[in a block](none.md)\n# Hidden\n```\n",
        "utf-8",
    )
    assert _leads_nowhere(page) == []
    wrong = [
        "none.md",
        "other.md#four",
        "#hidden",
        f"{_repository()}/blob/main/none.md",
        f"{_repository()}/blob/main/README.md#none",
    ]
    page.write_text(page.read_text("utf-8") + "".join(f"\n[x]({link})\n" for link in wrong))
    assert _leads_nowhere(page) == wrong


def test_the_pages_link_to_headings_that_the_readme_has() -> None:
    """The pages of the site lead into the readme: each heading they name must be there."""
    named = {
        heading
        for path in PACKAGE.glob("*.py")
        for heading in re.findall(r"code_link[^\"'#\n]*#([\w-]+)", path.read_text(encoding="utf-8"))
    }
    assert "your-own-questions" in named
    assert named <= _anchors(ROOT / "README.md")


# --------------------------------------------------------------------------
# What the documents say of the questions
# --------------------------------------------------------------------------


def _types_per_subject() -> dict[str, str]:
    """Return how many question types a subject has in each set of the guide, in words."""
    found = {}
    for version, name in NAMES.items():
        [each] = set(Counter(subject for subject, _ in TEMPLATE_SETS[version]).values())
        found[name] = WORDS[each]
    return found


def test_the_limits_give_the_number_of_question_types_of_each_set() -> None:
    listed = [f"{count} in {name}" for name, count in _types_per_subject().items()]
    assert (
        f"It has few question types per subject: {names_list(listed)}. It does not measure proofs"
    ) in _text(ROOT / "README.md")
    assert (
        f"**Few question types per subject:** {', '.join(listed)}. A subject here is a small set "
        "of question types, not a course."
    ) in _text(ROOT / "docs" / "METHOD.md")


def test_every_set_with_a_packaged_edition_is_named_in_the_limits() -> None:
    versions = {load_edition(name).generator_version for name in packaged_editions()}
    # The questions of a reader or of a course come from a file: they are of no set of types.
    assert {found for found in versions if not made_from_question_file(found)} == set(NAMES)


def test_the_readme_says_which_editions_have_every_answer_computed_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Those of the guide: the answers of an imported edition come from its question file."""
    assert (
        "`mostlyright verify-edition` computes every answer of an edition of the guide again"
    ) in _text(ROOT / "README.md")
    assert main(["verify-edition", "demo"]) == 0
    assert "Every answer was recomputed." in capsys.readouterr().out
    imported = str(tmp_path / "imported.jsonl")
    source = str(ROOT / "examples" / "question-file.toml")
    assert main(["import-edition", source, "--out", imported]) == 0
    assert main(["verify-edition", imported]) == 0
    assert "the others were not computed a second time" in capsys.readouterr().out


@pytest.fixture(scope="module")
def order() -> list[Questions]:
    """The questions of a run with every set and every test, in the order in which it asks them."""
    registry = parse_registry(
        """
edition = "pilot"
harder_edition = "harder-2026-12"
units_edition = "units-2026-12"
geometry_edition = "geometry-2026-12"
statistics_edition = "statistics-2026-12"
second_edition = "second-2026-12"
suggestion_test = true
picture_test = true
graph_test = true

[[model]]
id = "mockllm/one"
cost = "free"
pictures = true
"""
    )
    return runner._question_sets(registry, load_edition(registry.edition))


def test_the_readme_says_when_the_tests_with_pictures_are_asked(order: list[Questions]) -> None:
    readme = _text(ROOT / "README.md")
    words = {
        GUIDE: "the questions of the guide",
        HARDER_QUESTIONS: "the harder questions",
        SUGGESTION_TEST: "the wrong-suggestion test",
        PICTURE_TEST: "the picture test",
    }
    for name, setting in ((PICTURE_TEST, "picture_test"), (GRAPH_TEST, "graph_test")):
        [place] = [place for place, found in enumerate(order) if found.name == name]
        before = names_list([words[found.name] for found in order[:place]])
        assert (
            f"The test is off unless the file of models says `{setting} = true`, and then asks "
            "only the models with `pictures = true`, once they have answered "
            f"{before}: {order[place].total} more requests for each."
        ) in readme, name


TESTS = (SUGGESTION_TEST, PICTURE_TEST, GRAPH_TEST)
#: What a model is asked after the wrong-suggestion test.
AFTER_THE_SUGGESTION_TEST = (
    PICTURE_TEST,
    GRAPH_TEST,
    UNIT_QUESTIONS,
    GEOMETRY_QUESTIONS,
    STATISTICS_QUESTIONS,
    SECOND_EDITION,
)


@pytest.mark.parametrize(
    ("name", "sentence", "before", "after"),
    [
        (
            HARDER_QUESTIONS,
            "A model then gets these questions once it has answered every question of the guide, "
            "inside the same request and spending limits and before the three tests below.",
            (GUIDE,),
            TESTS,
        ),
        (
            SUGGESTION_TEST,
            "A model then gets the questions of the test once it has answered every question of the "
            "guide and, if they are asked, the harder questions, inside the same request and "
            "spending limits:",
            (GUIDE, HARDER_QUESTIONS),
            AFTER_THE_SUGGESTION_TEST,
        ),
        (
            SUGGESTION_TEST,
            "The guide asks it of each real model that has answered the questions of the guide and "
            "the harder questions.",
            (GUIDE, HARDER_QUESTIONS),
            AFTER_THE_SUGGESTION_TEST,
        ),
        (
            UNIT_QUESTIONS,
            "A model then gets these questions after the harder questions and the three tests "
            "below, and before a second edition,",
            (HARDER_QUESTIONS, *TESTS),
            (SECOND_EDITION,),
        ),
        (
            GEOMETRY_QUESTIONS,
            "A model then gets these questions after those of physics and chemistry and before a "
            "second edition,",
            (UNIT_QUESTIONS,),
            (SECOND_EDITION,),
        ),
        (
            STATISTICS_QUESTIONS,
            "A model then gets these questions after those of geometry and before a second edition,",
            (GEOMETRY_QUESTIONS,),
            (SECOND_EDITION,),
        ),
        (
            SECOND_EDITION,
            "A model then gets these questions last, after the harder questions, the three tests "
            "below, the physics and chemistry questions, the geometry questions and the "
            "probability and statistics questions,",
            (HARDER_QUESTIONS, *TESTS, UNIT_QUESTIONS, GEOMETRY_QUESTIONS, STATISTICS_QUESTIONS),
            (),
        ),
    ],
    ids=["harder", "suggestion", "suggestion-status", "units", "geometry", "statistics", "second"],
)
def test_the_readme_gives_the_place_of_each_set_in_a_run(
    order: list[Questions],
    name: str,
    sentence: str,
    before: tuple[str, ...],
    after: tuple[str, ...],
) -> None:
    assert sentence in _text(ROOT / "README.md")
    place = {found.name: number for number, found in enumerate(order)}
    # The last of those that come before it stands directly before it: none is left out.
    assert max(place[other] for other in before) == place[name] - 1
    assert all(place[other] > place[name] for other in after)
    if not after:
        assert place[name] == len(order) - 1


# --------------------------------------------------------------------------
# The checks that every push runs
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def jobs() -> Mapping[str, Any]:
    return dict(yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"])


def _commands(job: Mapping[str, Any]) -> list[str]:
    return [step["run"] for step in job["steps"] if "run" in step]


def test_the_tests_of_every_push_have_the_history_of_the_repository(
    jobs: Mapping[str, Any],
) -> None:
    """Without it, the tests that compare the program with its history are skipped."""
    [checkout] = [
        step for step in jobs["tests"]["steps"] if "actions/checkout@" in step.get("uses", "")
    ]
    assert checkout.get("with", {}).get("fetch-depth") == 0


def test_every_push_runs_the_lint_of_inspect_evals_in_both_layouts(jobs: Mapping[str, Any]) -> None:
    commands = _commands(jobs["tests"])
    # The tool comes with the environment: it is a package of the extra `dev`.
    assert commands[0] == "uv sync --locked --extra dev"
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    extra = project["project"]["optional-dependencies"]["dev"]
    assert any(line.startswith("inspect-evals-lint") for line in extra)
    assert "uv run inspect-evals-lint --all" in commands
    assert "uv run inspect-evals-lint --preset single-eval --all" in commands


def test_no_place_compares_a_verdict_with_a_word_written_by_hand() -> None:
    """The rule of that lint which once found three places in the pages, for each package.

    Its other rules run with every push only: all of them take half a minute.
    """
    config = load_config(ROOT)
    packages = evaluation_names(ROOT, config)
    assert sorted(packages) == ["mostlyright", "u_math"]
    for package in packages:
        report = lint_package(ROOT, package, config, check="verdict_parse_anchored")
        assert [str(found) for found in report.diagnostics] == [], package


def test_every_push_runs_the_slow_tests_and_shows_what_they_counted(
    jobs: Mapping[str, Any],
) -> None:
    slow = jobs["slow-tests"]
    assert _commands(slow) == ["uv sync --locked --extra dev", "uv run pytest -m slow -rP"]
    # Like the tests of every run, they stop a push: nothing lets the job fail in silence.
    assert "continue-on-error" not in WORKFLOW.read_text(encoding="utf-8")
    assert "if" not in slow


def _slow_tests() -> dict[str, set[tuple[str, str]]]:
    """Return the names of the slow tests, each with the question types that it runs for."""
    found = {}
    for path in sorted((ROOT / "tests").rglob("test_*.py")):
        if "pytest.mark.slow" not in path.read_text(encoding="utf-8"):
            continue
        module = import_module(".".join(path.relative_to(ROOT).with_suffix("").parts))
        for name, function in vars(module).items():
            marks = {mark.name: mark for mark in getattr(function, "pytestmark", ())}
            if name.startswith("test_") and "slow" in marks:
                types = marks["parametrize"].args[1] if "parametrize" in marks else ()
                found[name] = set(types)
    return found


def test_the_readme_and_the_settings_say_what_the_slow_tests_are() -> None:
    slow = _slow_tests()
    drawn = {name: types for name, types in slow.items() if types}
    assert set().union(*drawn.values()) == {*TEMPLATES, *HARDER_TEMPLATES}
    assert all("sixty" in name for name in drawn)
    others = slow.keys() - drawn.keys()
    assert all("edition" in name for name in others)
    said = (
        "sixty questions of each type of the first and the harder set, and "
        f"{WORDS[len(others)]} tests of whole editions"
    )
    # In the readme the comment goes on in a second line.
    readme = re.sub(r"\n +# ", " ", (ROOT / "README.md").read_text(encoding="utf-8"))
    assert re.search(rf"^uv run pytest -m slow +# {said}$", readme, re.M)
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    marks = project["tool"]["pytest"]["ini_options"]["markers"]
    assert f"slow: {said} (run with -m slow)" in marks


def test_a_contributor_is_asked_for_checks_that_every_push_runs(jobs: Mapping[str, Any]) -> None:
    commands = [command for job in jobs.values() for command in _commands(job)]
    asked = {
        *re.findall(
            r"^(uv run [^#\n]*[^#\s])", (ROOT / "CONTRIBUTING.md").read_text("utf-8"), re.M
        ),
        *re.findall(r"`(uv run (?!mostlyright)[^`]+)`", TEMPLATE.read_text(encoding="utf-8")),
    }
    # The formatter writes on the contributor's computer and only checks here.
    assert "uv run ruff format src tests" in asked
    checked = {command.replace("format src", "format --check src") for command in asked}
    assert checked <= set(commands)
