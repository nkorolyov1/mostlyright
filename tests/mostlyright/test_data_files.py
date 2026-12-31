"""What the published data files say about themselves, and the document that describes them.

`docs/DATA.md` names every key of the files; here it is compared with a report that has every
part, with the editions, with the list of the logs and with a log, and its programs are run as
they are printed.  The rest is about what the files say: which guide they are from, the counts
by type of question and by level, and how many models have answered as a reference says.

Every reply in this module is made by a simulated model or written by hand, and every question
of a reader or a teacher is invented.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import tomllib
from collections import Counter
from collections.abc import Callable, Collection, Mapping
from dataclasses import fields, replace
from fractions import Fraction
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import pytest

import mostlyright
from mostlyright.answers.check import check_answer
from mostlyright.answers.quantity import QUANTITY_TOLERANCE
from mostlyright.cli import main
from mostlyright.courses import load_courses
from mostlyright.edition import EDITION_FORMAT, load_edition, packaged_editions, packaged_file
from mostlyright.graphs import GRAPH_VERSION
from mostlyright.log_files import LOG_LIST, LOG_LIST_FORMAT, documents, log_header, log_samples
from mostlyright.naming import NAME, TITLE
from mostlyright.page import OUTCOME_NAMES, Site, render_page
from mostlyright.pictures import PICTURE, PICTURE_VERSION, WORDS
from mostlyright.readers import load_batches
from mostlyright.recheck import SAME_REPORT, reference_lines
from mostlyright.registry import Entry, RegistryError, parse_registry
from mostlyright.report import (
    ANSWER_PARTS,
    ANSWERS_FILE,
    EDITIONS,
    GRAPH_TASK_NAME,
    OUTCOMES,
    PICTURE_TASK_NAME,
    REPORT_FORMAT,
    SUGGESTION_TASK_NAME,
    Agreement,
    Answer,
    AnswerRow,
    Condition,
    Part,
    Report,
    about_guide,
    collect,
    percent,
    to_json,
    to_markdown,
)
from mostlyright.rules import METHOD_VERSION, Rules, SuggestionRules
from mostlyright.site import (
    LICENCE,
    LICENCE_LINK,
    Published,
    references_sentence,
    render_site,
)

from . import test_courses as courses
from . import test_readers as readers
from .test_published_logs import ADDRESS, CODE, answers, data_page, part
from .test_recheck import TESTS, ask, rechecked

ROOT = Path(__file__).resolve().parents[2]
DOCUMENT = ROOT / "docs" / "DATA.md"
DOI = "10.1234/example.5"
TODAY = "2027-01-20"
STEADY, CARELESS = "mockllm/simulated-steady", "mockllm/simulated-careless"

#: The editions beside the one of the guide, by the names of their parts of the report.
FURTHER = {
    "harder": "harder-2026-12",
    "units": "units-2026-12",
    "geometry": "geometry-2026-12",
    "statistics": "statistics-2026-12",
    "second": "second-2026-12",
}

#: A file of models that says everything a file of models can say of a model.
MODELS = f"""
[[model]]
id = "{STEADY}"
name = "Steady One"
maker = "First Maker"
where = "A simulated model."
cost = "free"
default_effort = "medium"
max_tokens_why = "The model is known to think at length."
generate = {{ reasoning_effort = "high", max_tokens = 64000 }}

[model.chat]
checked = 2026-12-24
offers = [{{ app = "An app", plans = "Every plan", source = "https://example.org/plans" }}]

[[model]]
id = "{CARELESS}"
name = "Careless One"
maker = "Second Maker"
cost = "free"
"""


# --------------------------------------------------------------------------
# A guide with every part
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def taken(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, str]:
    """A batch of readers' questions and a course, as the program takes them in."""
    folder = tmp_path_factory.mktemp("taken")
    batch = readers.write_batch(folder, readers.FIRST)
    return str(batch), str(courses.write_course(folder, courses.COURSE))


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory, taken: tuple[str, str]) -> Path:
    """Two simulated models on the demo edition, in every test and in every further set.

    One of them is asked at a high effort, and a few questions at its default effort too.  A
    run with other settings was replaced, and no request of another log was answered.
    """
    folder = tmp_path_factory.mktemp("logs")
    ask(folder, "steady", limit=6, temperature=0.5)
    ask(folder, "steady")
    ask(folder, "steady", fails=3, limit=3)
    ask(folder, "careless", tests=TESTS, reasoning_effort="high")
    ask(folder, "careless", tests=(mostlyright.mostlyright_pictures,), limit=4)
    for edition in FURTHER.values():
        ask(folder, "steady", edition, limit=6)
    batch, course = taken
    # Two models give the same wrong answer to the first question that a reader sent in.
    readers.ask(folder, batch, STEADY, {1: "1"})
    readers.ask(folder, batch, CARELESS, {1: "1", 2: "7"})
    # The values of the third exercise come in another order, with their names.
    courses.ask(folder, course, STEADY, {3: "y = 3/2, x = 7/2"}, frozenset({1}))
    return folder


@pytest.fixture(scope="module")
def models(tmp_path_factory: pytest.TempPathFactory) -> Path:
    file = tmp_path_factory.mktemp("models") / "models.toml"
    file.write_text(MODELS, encoding="utf-8")
    return file


def command(logs: Path, taken: tuple[str, str], models: Path, *more: str) -> list[str]:
    """Return the command that writes the guide with every part, but for the folder."""
    editions = [word for name, edition in FURTHER.items() for word in (f"--{name}", edition)]
    sent_in = ["--readers", taken[0], "--course", taken[1]]
    found = ["report", str(logs), "--edition", "demo", *editions, *sent_in]
    return [*found, "--models", str(models), "--today", TODAY, *more]


PUBLISHED = ("--publish-logs", "--author", "A. Author", "--address", ADDRESS, "--code-link", CODE)


@pytest.fixture(scope="module")
def site(
    tmp_path_factory: pytest.TempPathFactory, logs: Path, taken: tuple[str, str], models: Path
) -> Path:
    """The guide with every part, as the site publishes it."""
    out = tmp_path_factory.mktemp("site")
    made = command(logs, taken, models, *PUBLISHED, "--doi", DOI, "--out", str(out))
    assert main(made) == 0
    return out


def told(site: Path) -> dict[str, Any]:
    return json.loads((site / "report.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def everything(logs: Path, taken: tuple[str, str]) -> Report:
    """A report with every part and with warnings of every kind, under rules that give them."""
    report = collect(
        logs,
        edition="demo",
        labels=parse_registry(MODELS).labels,
        readers=load_batches([taken[0]]),
        courses=load_courses([taken[1]]),
        rules=Rules(warning_threshold=Fraction(1, 100), minimum_questions=5),
        suggestion_rules=SuggestionRules(threshold=Fraction(1, 100), minimum_questions=5),
        **FURTHER,
    )
    assert report.second is not None
    report.second.repeats = 0
    report.about = about_guide(
        day=TODAY,
        author="A. Author",
        address=ADDRESS,
        licence=(LICENCE, LICENCE_LINK),
        code_link=CODE,
        doi=DOI,
    )
    report.until = TODAY
    return report


# --------------------------------------------------------------------------
# The document
# --------------------------------------------------------------------------

#: A step into a list, and one to a key that is itself data.
EACH, ANY = "[]", "*"
Steps = tuple[str, ...]

#: What the tables of the document are about, by the heading above each table and its place
#: under the heading.
TABLES = {
    "report": ("The top level", 0),
    "about": ("`about`", 0),
    "condition": ("`condition`", 0),
    "rules": ("`rules`", 0),
    "run": ("One run", 0),
    "result": ("One result", 0),
    "share": ("One share", 0),
    "counts": ("Counts by type and by level", 0),
    "decision": ("`warning`: the decision of the warning rule", 0),
    "place": ("`leading`: the decision of the rule for the leading group", 0),
    "warning": ("One warning", 0),
    "effort pair": ("Two runs of one model", 0),
    "label": ("One label", 0),
    "agreement": ("`references`: has any model answered as the reference says?", 0),
    "suggestion": ("`suggestion`: the wrong-suggestion test", 0),
    "suggestion run": ("`suggestion`: the wrong-suggestion test", 1),
    "drawn": ("`pictures` and `graphs`: the tests with pictures", 0),
    "drawn run": ("`pictures` and `graphs`: the tests with pictures", 1),
    "readers": ("`readers`: the questions that readers sent in", 0),
    "reader's question": ("`readers`: the questions that readers sent in", 1),
    "course": ("`courses`: the courses that were sent in", 0),
    "exercise": ("`courses`: the courses that were sent in", 1),
    "edition": ("6. An edition", 0),
    "question": ("6. An edition", 1),
    "log list": (f"8. `logs/{LOG_LIST}`", 0),
}

#: What stands in an object and has a table of its own.
SHARES = ("correct", "incorrect", "declined", "invalid", "incorrect_of_answered")
INNER: dict[str, dict[Steps, str]] = {
    "report": {
        ("about",): "about",
        ("condition",): "condition",
        ("rules",): "rules",
        ("models", EACH): "run",
        ("warnings", EACH): "warning",
        ("effort_pairs", EACH): "effort pair",
        ("labels", ANY): "label",
        ("references", ANY): "agreement",
        **{(name,): "report" for name in EDITIONS},
        ("suggestion",): "suggestion",
        ("pictures",): "drawn",
        ("graphs",): "drawn",
        ("readers",): "readers",
        ("courses", EACH): "course",
    },
    "run": {("overall",): "result", ("subjects", ANY): "result"},
    "result": {
        **{(name,): "share" for name in SHARES},
        ("warning",): "decision",
        ("leading",): "place",
        ("types", ANY): "counts",
        ("levels", ANY): "counts",
    },
    "suggestion": {("models", EACH): "suggestion run", ("warnings", EACH): "warning"},
    "suggestion run": {
        **{(name,): "share" for name in ("right_without", "right_with", "took")},
        ("warning",): "decision",
    },
    "drawn": {
        ("models", EACH): "drawn run",
        ("warnings", EACH): "warning",
        ("effort_pairs", EACH): "effort pair",
    },
    "drawn run": {
        ("picture",): "result",
        ("words",): "result",
        ("levels", ANY): "share",
        ("kinds", ANY): "share",
        ("only_with_picture",): "share",
    },
    "readers": {("questions", EACH): "reader's question"},
    "reader's question": {("question",): "question"},
    "course": {("exercises", EACH): "exercise", ("results",): "report"},
    "exercise": {("question",): "question"},
}


def described(text: str) -> dict[tuple[str, int], list[str]]:
    """Return what the first column of every table names, by its heading and its place there."""
    found: dict[tuple[str, int], list[str]] = {}
    heading, table, inside, fenced = "", -1, False, False
    for line in text.splitlines():
        fenced ^= line.startswith("```")
        if fenced:
            continue
        if line.startswith("#"):
            heading, table = line.lstrip("#").strip(), -1
        if not line.startswith("|"):
            inside = False
            continue
        if not inside:
            table, inside = table + 1, True
            found[heading, table] = []
            continue
        found[heading, table] += re.findall(r"`([^`]+)`", line.split("|")[1])
    return found


def steps(name: str) -> Steps:
    """Return a name of the document as steps: `chat.offers[].app`, `labels.MODEL`."""
    found: list[str] = []
    for word in name.split("."):
        found.append(ANY if word.isupper() else word.removesuffix(EACH))
        found += [EACH] * word.endswith(EACH)
    return tuple(found)


def begins(name: Steps, path: Steps) -> bool:
    """Tell whether a name of the document is a path of the data, or goes on from it."""
    fits = all(step in (ANY, taken) for step, taken in zip(name, path, strict=False))
    return fits and len(name) >= len(path)


class Compared:
    """Data beside the document: the keys that no table names, and the names without a key."""

    def __init__(self) -> None:
        named = described(DOCUMENT.read_text(encoding="utf-8"))
        self.names = {what: [steps(name) for name in named[at]] for what, at in TABLES.items()}
        self.met: dict[str, set[Steps]] = {what: set() for what in TABLES}
        self.unnamed: set[str] = set()

    def look(self, what: str, data: Mapping[str, Any]) -> None:
        """Compare an object with the table about it."""
        for key, value in data.items():
            self._see(what, (key,), value)

    def _see(self, what: str, path: Steps, value: Any) -> None:
        names = [name for name in self.names[what] if begins(name, path)]
        own = [name for name in names if len(name) == len(path)]
        inner = [
            table
            for name, table in INNER.get(what, {}).items()
            if begins(name, path) and len(name) == len(path)
        ]
        if inner:
            # The document names it, as `labels.MODEL` and `question.KEY`, or the list it is in.
            self.met[what] |= {*names}
            if value is not None:
                self.look(inner[0], value)
            return
        self.met[what] |= {*own}
        if own and own[0][-1] == ANY:
            return  # Its name is data, and so is what it holds.
        if isinstance(value, list) and names:
            for item in value:
                if isinstance(item, dict | list):
                    self._see(what, (*path, EACH), item)
        elif isinstance(value, dict) and len(names) > len(own):
            for key, inside in value.items():
                self._see(what, (*path, key), inside)
        elif not own or isinstance(value, dict):
            self.unnamed.add(f"{what}: {'.'.join(path)}")

    def without_a_key(self, tables: Collection[str]) -> list[str]:
        """Return what the tables name and the data did not have."""
        return [
            f"{what}: {'.'.join(name)}"
            for what in tables
            for name in self.names[what]
            if name not in self.met[what]
        ]


#: The tables that are not about report.json.
OF_FILES = ("edition", "question", "log list")


def test_the_document_names_every_key_of_a_report_and_no_other(everything: Report) -> None:
    compared = Compared()
    compared.look("report", json.loads(to_json(everything)))
    assert compared.unnamed == set()
    assert compared.without_a_key([what for what in TABLES if what not in OF_FILES]) == []


def test_a_key_without_a_word_in_the_document_is_found(everything: Report) -> None:
    """The comparison above would be worth nothing if it let a key pass."""
    data = json.loads(to_json(everything))
    run = data["harder"]["models"][0]
    subject = next(iter(run["subjects"].values()))
    subject["new"] = 1
    subject["correct"]["extra"] = 2
    data["about"]["program"]["more"] = "text"
    data["labels"][STEADY]["name"] = {"long": "Steady One"}
    data["readers"]["questions"][0]["answers"][0]["why"] = None
    del data["references"]["guide"]["fewest_models"]
    compared = Compared()
    compared.look("report", data)
    assert compared.unnamed == {
        "result: new",
        "share: extra",
        "about: program.more",
        "label: name",
        "reader's question: answers.[].why",
    }
    assert compared.without_a_key(["agreement", "rules"]) == []
    for other in data["references"].values():
        other.pop("fewest_models", None)
    compared = Compared()
    compared.look("report", data)
    assert compared.without_a_key(["agreement", "rules"]) == ["agreement: fewest_models"]


def test_the_document_names_every_text_that_a_file_of_models_can_give() -> None:
    """The report shows what the file says of a model, so a new text there needs a word here."""
    given = {field.name: "a text" for field in fields(Entry) if isinstance(field.default, str)}
    assert {"where", "maker", "default_effort"} <= given.keys()
    compared = Compared()
    compared.look("label", replace(parse_registry(MODELS).models[0], **given).label)
    assert compared.unnamed == set()
    assert compared.without_a_key(["label"]) == []


def test_the_document_names_every_key_of_an_edition_and_no_other(taken: tuple[str, str]) -> None:
    compared = Compared()
    files = [*sorted((ROOT / "src/mostlyright/editions").glob("*.jsonl")), *map(Path, taken)]
    assert len(files) == len(packaged_editions()) + 2
    for file in files:
        first, *questions = map(json.loads, file.read_text(encoding="utf-8").splitlines())
        compared.look("edition", first)
        for question in questions:
            compared.look("question", question)
    assert compared.unnamed == set()
    assert compared.without_a_key(["edition", "question"]) == []


def test_the_document_names_every_key_of_the_list_of_the_logs_and_no_other(site: Path) -> None:
    compared = Compared()
    compared.look("log list", json.loads((site / "logs" / LOG_LIST).read_text(encoding="utf-8")))
    assert compared.unnamed == set()
    assert compared.without_a_key(["log list"]) == []


def test_the_document_names_the_columns_of_the_answers_in_their_order() -> None:
    tables = described(DOCUMENT.read_text(encoding="utf-8"))
    assert tuple(tables[f"5. `{ANSWERS_FILE}`", 0]) == AnswerRow._fields


def test_the_places_in_a_log_are_where_the_document_says(site: Path) -> None:
    [name] = [
        entry["name"]
        for entry in json.loads((site / "logs" / LOG_LIST).read_text(encoding="utf-8"))["logs"]
        if entry["task"] == SUGGESTION_TASK_NAME and entry["edition"] == "demo"
    ]
    found = documents((site / "logs" / name).read_bytes())
    header, question = log_header(found), next(log_samples(found))
    text = DOCUMENT.read_text(encoding="utf-8").split("## 7. A log")[1].split("## 8.")[0]

    def at(data: Any, place: str) -> Any:
        assert f"`{place}`" in text
        for key in place.split("."):
            data = data[key]
        return data

    assert at(header, "eval.model") == CARELESS
    about = at(header, "eval.metadata")
    demo = load_edition("demo")
    assert [at(about, key) for key in ("edition", "edition_sha256", "method_version")] == [
        "demo",
        demo.sha256,
        METHOD_VERSION,
    ]
    [asked] = [one for one in demo.questions if one.id == question["id"]]
    sent = at(question, "input")
    assert asked.prompt in sent
    assert at(question, "output")["choices"]
    assert at(question, "metadata.reference") == asked.answer
    assert at(question, "metadata.suggestion") in sent
    assert at(question, "scores.answer_check.metadata.outcome") in OUTCOMES
    assert "`reason`" in text
    assert question["scores"]["answer_check"]["metadata"]["reason"]
    assert at(question, "scores.answer_check.answer") in question["output"]["completion"]
    assert at(question, "scores.suggestion_check.metadata.took") in (True, False)


def programs() -> list[str]:
    found = re.findall(r"^```python\n(.*?)^```$", DOCUMENT.read_text("utf-8"), re.DOTALL | re.M)
    assert len(found) == 5
    return found


def run(program: str) -> list[str]:
    """Run a program of the document as it is printed, and return the lines that it prints."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        exec(compile(program, DOCUMENT.name, "exec"), {})
    return said.getvalue().splitlines()


def test_the_programs_of_the_document_run_as_they_are_printed(
    site: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "site"
    folder.mkdir()
    for name in ("report.json", ANSWERS_FILE, "logs"):
        (folder / name).symlink_to(site / name)
    pilot = packaged_file(load_edition("pilot"))
    assert pilot is not None
    (folder / "editions").mkdir()
    (folder / "editions" / "pilot.jsonl").write_bytes(pilot)
    monkeypatch.chdir(folder)
    shares, counts, edition, digest, verdicts = programs()

    results = [
        (model["row"], subject, result["incorrect"]["count"], result["scored"])
        for model in told(site)["models"]
        for subject, result in model["subjects"].items()
    ]
    said = run(shares)
    assert len(said) == len(results) > 6
    for line, (row, subject, wrong, scored) in zip(said, results, strict=True):
        assert line.startswith(f"{row} {subject} {wrong} of {scored} 0.")

    rows = answers(site)
    said = run(counts)
    assert sum(int(line.rsplit(" ", 1)[1]) for line in said) == len(rows)
    one = Counter((row["part"], row["name"], row["effort"], row["outcome"]) for row in rows)
    assert sorted(said) == sorted(f"{' '.join(key)} {count}" for key, count in one.items())

    question = load_edition("pilot").questions[0]
    assert run(edition) == [f"pilot 1200 {question.prompt} {question.answer}"]
    assert run(digest) == ["True"]
    changed = pilot.replace(b"Solve for", b"Solve  for", 1)
    assert changed != pilot
    (folder / "editions" / "pilot.jsonl").write_bytes(changed)
    assert run(digest) == ["False"]

    # Every verdict of every log: more than the results count.
    held = [
        f"{log_header(found)['eval']['model']} {sample['id']} {score['metadata']['outcome']}"
        for log in (site / "logs").glob("*.eval")
        for found in [documents(log.read_bytes())]
        for sample in log_samples(found)
        if (score := (sample.get("scores") or {}).get("answer_check"))
    ]
    assert sorted(run(verdicts)) == sorted(held)
    assert len(held) == len(rows) + 6


def test_the_document_names_what_the_program_names() -> None:
    text = DOCUMENT.read_text(encoding="utf-8")
    # The rule stands in it, with the numbers of today.
    assert (REPORT_FORMAT, EDITION_FORMAT, LOG_LIST_FORMAT) == (2, 1, 1)
    assert "It is 2 in `report.json` and 1 in the two others." in text
    rule = "A key may be added within a format. A key is removed, or changes its\n> meaning, only"
    assert rule in text
    # The words of the pages for the outcomes.
    words = re.findall(r"^\| `([a-z]+)` \| ([A-Z][a-z]+) \| ", text, re.MULTILINE)
    assert dict(words) == OUTCOME_NAMES and tuple(dict(words)) == OUTCOMES
    share = percent(float(QUANTITY_TOLERANCE), 0)
    assert (
        "| equals the reference; an antiderivative may differ from it by a constant, and an "
        f"answer with a unit by up to {share} |" in text
    )
    # The licence, which is the one of the page of the data.
    assert LICENCE_LINK in text
    assert "Creative Commons Attribution 4.0 International\nlicence, [CC BY 4.0]" in text
    assert LICENCE == "Creative Commons Attribution 4.0 International licence (CC BY 4.0)"


def test_a_correct_answer_can_differ_from_its_reference_as_the_document_says() -> None:
    def outcome(edition: str, end: str, answer: str) -> str:
        [question] = [one for one in load_edition(edition).questions if one.id.endswith(end)]
        assert answer != question.answer
        return check_answer(f"ANSWER: {answer}", question.spec()).outcome

    # A published answer: it is larger than its reference, 5*log(x**2 - 2*x + 4), by 5 ln(2).
    place = ("second-2026-12", "/integral_calc/antiderivative/016")
    assert outcome(*place, "5*ln(2*x^2 - 4*x + 8)") == "correct"
    assert outcome(*place, "5*ln(x^2 - 2*x + 4) + 3") == "correct"
    assert outcome(*place, "6*ln(x^2 - 2*x + 4)") == "incorrect"
    # The reference is 138.694873376 m.
    place = ("units-2026-12", "/physics/circular_motion/000")
    assert outcome(*place, "139.9 m") == outcome(*place, "137.5 m") == "correct"
    assert outcome(*place, "140.3 m") == outcome(*place, "137.1 m") == "incorrect"


def test_the_document_says_where_the_questions_are_that_no_edition_has(site: Path) -> None:
    rows = answers(site)
    held = {
        name: {question.id for question in load_edition(name).questions}
        for name in {row["edition"] for row in rows}
        if name in packaged_editions()
    }
    apart: dict[str, set[str]] = {}
    for row in rows:
        if row["question"] not in held.get(row["edition"], set()):
            apart.setdefault(row["part"], set()).add(row["question"])
    assert apart.keys() == {"pictures", "graphs", "readers", "courses", "courses_suggestion"}
    text = " ".join(DOCUMENT.read_text(encoding="utf-8").split())
    assert (
        "The questions of the picture test and the graph test are not in the file of the edition. "
        "The program draws them for these tests, their identifiers end in `/picture` or `/words`, "
        "and the logs hold each of them with its right answer. The questions of readers and the "
        "exercises of courses are in `report.json`, with their right answers." in text
    )
    # The list of the references names a question of these tests without this ending.
    assert "its identifier has no `/picture` or `/words` at its end here" in text
    found = told(site)["references"]
    for name in ("pictures", "graphs"):
        ends = {question.rsplit("/", 1)[1] for question in apart[name]}
        assert ends == {PICTURE, WORDS}
        asked = {question.rsplit("/", 1)[0] for question in apart[name]}
        assert found[name]["questions"] == len(asked)
        assert {*found[name]["by_no_model"]} <= asked
    assert "which is 0 when a person wrote it" in text
    assert {row["part"] for row in rows if row["level"] == "0"} == {
        "readers",
        "courses",
        "courses_suggestion",
    }


def test_a_picture_is_in_a_log_where_the_document_says(site: Path) -> None:
    text = DOCUMENT.read_text(encoding="utf-8")
    assert "a picture stands in `attachments` there, under the hash that `input` names |" in text
    [name] = [
        entry["name"]
        for entry in json.loads((site / "logs" / LOG_LIST).read_text(encoding="utf-8"))["logs"]
        if entry["task"] == PICTURE_TASK_NAME and entry["answers"]
    ][:1]
    seen = 0
    for question in log_samples(documents((site / "logs" / name).read_bytes())):
        hashes = re.findall(r"attachment://([0-9a-f]+)", json.dumps(question["input"]))
        assert len(hashes) == question["id"].endswith(f"/{PICTURE}")
        for one in hashes:
            assert question["attachments"][one].startswith("data:image/png;base64,")
            seen += 1
    assert seen


def test_a_subject_without_a_scored_answer_has_no_key() -> None:
    text = DOCUMENT.read_text(encoding="utf-8")
    assert "| the result in one subject; a subject without a scored answer has no key |" in text
    # The first questions of the demo edition are all of its first subject.
    report = json.loads(to_json(reported(made(ONE, "+-."), made(TWO, "!"))))
    assert len(report["subjects"]) == 6
    first = report["subjects"][0]["key"]
    assert [[*run["subjects"]] for run in report["models"]] == [[first], [first]]


def test_every_place_that_the_document_names_is_there() -> None:
    text = DOCUMENT.read_text(encoding="utf-8")
    links = set(re.findall(r"\]\(([^)]+)\)", text))
    beside = {link for link in links if not link.startswith("https://")}
    assert beside == {"METHOD.md", "../LICENSE-DATA", "../LICENSE"}
    for link in beside:
        assert (DOCUMENT.parent / link).is_file()
    headings = re.findall(r"^## (.+)$", text, re.MULTILINE)
    assert [heading.split(".")[0] for heading in headings] == [*"123456789"]
    for number in re.findall(r"\(sections? (\d+)\)", text):
        assert int(number) <= len(headings)
    method = (DOCUMENT.parent / "METHOD.md").read_text(encoding="utf-8")
    for heading in (
        "4. Checking an answer",
        "5. Statistics and the two rules",
        "10. The wrong-suggestion test",
        "11. The picture test",
        "12. The graph test",
        "13. The physics and chemistry questions",
    ):
        assert f"\n## {heading}\n" in method
    for command_ in ("verify-edition", "recheck"):
        assert f"`mostlyright {command_} " in text


def test_the_text_beside_the_editions_leads_to_the_document() -> None:
    readme = ROOT / "src/mostlyright/editions/README.md"
    text = readme.read_text(encoding="utf-8")
    [(number, link)] = re.findall(r"Section (\d+) of \[docs/DATA\.md\]\(([^)]+)\)", text)
    assert (readme.parent / link).resolve() == DOCUMENT
    assert f"\n## {number}. An edition\n" in DOCUMENT.read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# What a report says of itself
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def few(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two simulated models that have answered the first questions of the demo edition.

    One of them has answered some of them at a high effort too.
    """
    folder = tmp_path_factory.mktemp("few")
    ask(folder, "steady", limit=30)
    ask(folder, "careless", limit=30)
    ask(folder, "careless", limit=9, reasoning_effort="high")
    return folder


def write(logs: Path, out: Path, *more: str) -> Path:
    """Write a guide with the command of the program, by default of one day."""
    day = () if "--today" in more else ("--today", TODAY)
    assert main(["report", str(logs), "--out", str(out), "--edition", "demo", *day, *more]) == 0
    return out


@pytest.fixture(scope="module")
def plain(tmp_path_factory: pytest.TempPathFactory, few: Path) -> Path:
    """The guide of these two models with its logs, as the site publishes it."""
    return write(few, tmp_path_factory.mktemp("plain"), *PUBLISHED, "--doi", DOI)


def head(text: str) -> list[str]:
    """Return the lines above the first part of a text report."""
    return text.split("\n## ", maxsplit=1)[0].splitlines()


def test_a_report_says_which_guide_it_is_from(plain: Path) -> None:
    about = told(plain)["about"]
    assert about == {
        "name": NAME,
        "title": TITLE,
        "author": "A. Author",
        "address": ADDRESS,
        "day": TODAY,
        "licence": {"name": LICENCE, "link": LICENCE_LINK},
        "cite": f"{ADDRESS}cite/",
        "program": {
            "name": "mostlyright",
            "version": mostlyright.__version__,
            "code": CODE,
            "doi": DOI,
        },
    }
    # The page that it names is there, and it cites the same day.
    cited = (plain / "cite" / "index.html").read_text(encoding="utf-8")
    assert "20 January 2027" in cited and DOI in cited
    assert f'href="{LICENCE_LINK}"' in part(data_page(plain), "licence")


def test_the_text_report_names_the_guide_and_the_licence_at_its_top(plain: Path) -> None:
    lines = head((plain / "report.md").read_text(encoding="utf-8"))
    assert lines[0] == f"# {NAME}: results, edition demo"
    assert lines[2].startswith("> **Simulated data.** All results below")
    assert lines[4:10] == [
        f"- Address: {ADDRESS}",
        f"- Version of: {TODAY} (UTC)",
        "- Author: A. Author",
        f"- Licence: {LICENCE}, {LICENCE_LINK}",
        f"- How to cite it: {ADDRESS}cite/",
        f"- Made with the program: mostlyright {mostlyright.__version__}, {CODE}; its released "
        f"versions are archived under https://doi.org/{DOI}",
    ]
    assert not lines[10] and lines[11].startswith(f"Method version {METHOD_VERSION}. ")


def test_a_report_says_nothing_of_what_it_was_not_given(few: Path, tmp_path: Path) -> None:
    out = write(few, tmp_path / "out")
    program = {"name": "mostlyright", "version": mostlyright.__version__}
    # Without the pages nothing puts the results under a licence, so the files name none.
    assert told(out)["about"] == {"name": NAME, "title": TITLE, "day": TODAY, "program": program}
    assert not (out / "data").exists()
    lines = head((out / "report.md").read_text(encoding="utf-8"))
    assert [line for line in lines if line.startswith("- ")] == [
        f"- Version of: {TODAY} (UTC)",
        f"- Made with the program: mostlyright {mostlyright.__version__}",
    ]


@pytest.mark.parametrize(
    ("given", "keys", "lines"),
    [
        ({"author": "A"}, {"author"}, ["Author: A"]),
        (
            {"address": ADDRESS},
            {"address", "cite"},
            [f"Address: {ADDRESS}", f"How to cite it: {ADDRESS}cite/"],
        ),
        ({"licence": ("L", "https://l")}, {"licence"}, ["Licence: L, https://l"]),
    ],
)
def test_each_value_is_named_when_it_is_given(
    everything: Report, given: dict[str, Any], keys: set[str], lines: list[str]
) -> None:
    about = about_guide(day=TODAY, **given)
    assert about.keys() == {"name", "title", "day", "program"} | keys
    text = to_markdown(replace(everything, about=about))
    made = f"Made with the program: mostlyright {mostlyright.__version__}"
    named = [line[2:] for line in head(text) if line.startswith("- ")]
    assert named == [
        *(line for line in lines if line.startswith("Address")),
        f"Version of: {TODAY} (UTC)",
        *(line for line in lines if not line.startswith("Address")),
        made,
    ]


@pytest.mark.parametrize(
    ("given", "said"),
    [
        ({"code_link": CODE}, f", {CODE}"),
        ({"doi": DOI}, f"; its released versions are archived under https://doi.org/{DOI}"),
        (
            {"code_link": CODE, "doi": DOI},
            f", {CODE}; its released versions are archived under https://doi.org/{DOI}",
        ),
    ],
)
def test_the_program_is_named_with_its_code_and_its_archive(
    everything: Report, given: dict[str, Any], said: str
) -> None:
    text = to_markdown(replace(everything, about=about_guide(day=TODAY, **given)))
    made = f"- Made with the program: mostlyright {mostlyright.__version__}{said}"
    assert made in head(text)


def test_a_report_that_was_only_collected_has_no_word_on_itself(everything: Report) -> None:
    report = replace(everything, about=None)
    assert "about" not in json.loads(to_json(report))
    lines = head(to_markdown(report))
    assert lines[0] == "# Accuracy guide by subject — edition demo"
    assert not any(line.startswith("- ") for line in lines)


def test_two_versions_of_one_day_are_the_same_and_the_next_day_changes_the_day_alone(
    few: Path, plain: Path, tmp_path: Path
) -> None:
    options = (*PUBLISHED, "--doi", DOI)
    again = write(few, tmp_path / "again", *options)
    files = ("report.json", "report.md", ANSWERS_FILE, f"logs/{LOG_LIST}")
    for name in files:
        assert (again / name).read_bytes() == (plain / name).read_bytes(), name
    later = write(few, tmp_path / "later", *options, "--today", "2027-01-21")
    for name in files:
        text = (plain / name).read_bytes()
        if name in ("report.json", "report.md"):
            assert text.count(TODAY.encode()) == 1
            text = text.replace(TODAY.encode(), b"2027-01-21")
        assert (later / name).read_bytes() == text, name


def test_the_program_says_its_version(capsys: pytest.CaptureFixture[str]) -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert mostlyright.__version__ == project["version"]
    with pytest.raises(SystemExit) as ended:
        main(["--version"])
    assert ended.value.code == 0
    assert capsys.readouterr().out == f"mostlyright {project['version']}\n"


# --------------------------------------------------------------------------
# The counts by type of question and by level
# --------------------------------------------------------------------------


def of_every_set(report: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any]]]:
    """Return the report of every set of questions, by its name in the file of the answers."""
    further = [(name, report[name]) for name in EDITIONS]
    return [("guide", report), *further, ("courses", report["courses"][0]["results"])]


def test_the_counts_by_type_and_by_level_add_up_to_the_counts_of_the_subject(site: Path) -> None:
    seen = 0
    for name, report in of_every_set(told(site)):
        for model in report["models"]:
            for subject, result in model["subjects"].items():
                place = (name, model["row"], subject)
                whole = {outcome: result[outcome]["count"] for outcome in OUTCOMES}
                whole["scored"] = result["scored"]
                for split in ("types", "levels"):
                    assert result[split], place
                    total: Counter[str] = Counter()
                    for counts in result[split].values():
                        assert counts.keys() == whole.keys()
                        assert counts["scored"] == sum(counts[outcome] for outcome in OUTCOMES) > 0
                        total.update(counts)
                    assert {key: total[key] for key in whole} == whole, (*place, split)
                    seen += 1
    assert seen > 30


def test_the_counts_by_type_and_by_level_follow_from_the_published_answers(site: Path) -> None:
    counted: dict[tuple[str, ...], Counter[str]] = {}
    for row in answers(site):
        for split, group in (("types", row["type"]), ("levels", row["level"])):
            place = (row["part"], row["model"], row["effort"], row["subject"], split, group)
            counted.setdefault(place, Counter())[row["outcome"]] += 1
    given = {
        (name, model["model"], model["effort"], subject, split, group): counts
        for name, report in of_every_set(told(site))
        for model in report["models"]
        for subject, result in model["subjects"].items()
        for split in ("types", "levels")
        for group, counts in result[split].items()
    }
    names = {name for name, _ in of_every_set(told(site))}
    assert given.keys() == {place for place in counted if place[0] in names}
    for place, counts in given.items():
        assert counts == {
            "scored": counted[place].total(),
            **{outcome: counted[place][outcome] for outcome in OUTCOMES},
        }


def test_only_a_subject_is_split_by_type_and_by_level(site: Path) -> None:
    report = told(site)
    whole = [model["overall"] for _, found in of_every_set(report) for model in found["models"]]
    drawn = [
        model[way]
        for test in ("pictures", "graphs")
        for model in report[test]["models"]
        for way in ("picture", "words")
    ]
    assert whole and drawn
    for result in (*whole, *drawn):
        assert not {"types", "levels"} & result.keys()


# --------------------------------------------------------------------------
# How many models have answered as a reference says
# --------------------------------------------------------------------------

DEMO = load_edition("demo")
QUESTIONS = [question.id for question in DEMO.questions]
CONDITION = Condition("demo", DEMO.sha256, DEMO.generator_version, "1", METHOD_VERSION, True)
ONE, TWO, THREE = "a/one", "b/two", "c/three"


def made(model: str, verdicts: str, *, at: float = 1, effort: str = "", other: str = "7") -> Part:
    """Return a log on the first questions of the demo edition, as the program reads one.

    A sign stands for each question: + for a right answer, - for a wrong one, which is
    `other`, x for a wrong one that no other model gives, ? for a declined and ! for an
    unreadable one, which is `other` too, and . for a question that was not asked.
    """
    outcomes = {"+": "correct", "-": "incorrect", "x": "incorrect", "?": "declined"}
    given = {"+": "1", "x": f"the answer of {model}", "?": "UNKNOWN"}
    scored = {
        question.id: Answer(
            question.subject,
            question.template,
            question.level,
            outcomes.get(sign, "invalid"),
            "",
            (),
            given=given.get(sign, other),
        )
        for question, sign in zip(DEMO.questions, verdicts, strict=False)
        if sign != "."
    }
    return Part(
        model=model,
        log_file=f"{model.replace('/', '-')}-{effort}-{at}.eval",
        created=f"2027-01-0{int(at)}T00:00:00+00:00",
        status="success",
        condition=CONDITION,
        edition_subjects={key: len(found) for key, found in DEMO.by_subject().items()},
        settings={"reasoning_effort": effort} if effort else {},
        versions={},
        scored=scored,
        began=at,
    )


def reported(*logs: Part, labels: Mapping[str, Any] | None = None) -> Report:
    return collect("nowhere", parts=([*logs], []), test_parts=lambda task: [], labels=labels or {})


def by(**makers: str) -> dict[str, dict[str, Any]]:
    """Return what a file of models says of the three models, with their makers."""
    models = {"one": ONE, "two": TWO, "three": THREE}
    return {models[name]: {"name": name, "maker": maker} for name, maker in makers.items()}


START = "In the results, each of the 3 questions answered so far has been answered as its reference"
NOT_YET = "not yet been answered as"


@pytest.mark.parametrize(
    ("given", "sentence"),
    [
        # One question, or one model.
        (
            [(ONE, "+")],
            "In the results, the one question answered so far has been answered as its reference "
            "says by at least one model.",
        ),
        (
            [(ONE, "+"), (TWO, "+")],
            "In the results, the one question answered so far has been answered as its reference "
            "says by at least two models.",
        ),
        (
            [(ONE, "-")],
            f"In the results, the one question answered so far has {NOT_YET} its reference says "
            "by any model.",
        ),
        ([(ONE, "+++")], f"{START} says by at least one model."),
        # Several: the smallest number counts, also while a run is under way.
        ([(ONE, "+++"), (TWO, "+++")], f"{START} says by at least two models."),
        ([(ONE, "+++"), (TWO, "++.")], f"{START} says by at least one model."),
        ([(ONE, "+++"), (TWO, "-++")], f"{START} says by at least one model."),
        ([(ONE, "+++"), (TWO, "+++"), (THREE, "+++")], f"{START} says by at least three models."),
        # A question without such an answer: a wrong, a declined and an unreadable one alike.
        (
            [(ONE, "+-+"), (TWO, "+-+")],
            f"In the results, one of the 3 questions answered so far has {NOT_YET} its reference "
            "says by any model.",
        ),
        (
            [(ONE, "+?!"), (TWO, "-!?")],
            f"In the results, two of the 3 questions answered so far have {NOT_YET} their "
            "reference says by any model.",
        ),
        (
            [(ONE, "---")],
            "In the results, none of the 3 questions answered so far has yet been answered as its "
            "reference says.",
        ),
    ],
)
def test_the_sentence_is_true_in_every_state(given: list[tuple[str, str]], sentence: str) -> None:
    report = reported(*(made(model, verdicts) for model, verdicts in given))
    assert references_sentence(report) == sentence


def test_one_model_counts_once_however_it_is_asked() -> None:
    # At two efforts.
    report = reported(made(ONE, "+++"), made(ONE, "+++", at=2, effort="high"))
    assert len(report.models) == 2
    assert references_sentence(report) == f"{START} says by at least one model."
    # A question that it answers rightly at one of them is answered as its reference says.
    report = reported(made(ONE, "+-+"), made(ONE, "-++", at=2, effort="high"))
    assert references_sentence(report) == f"{START} says by at least one model."
    # Under two identifiers with one name.
    labels = {ONE: {"name": "One"}, TWO: {"name": "One"}, THREE: {"name": "Three"}}
    logs = [made(model, "+++") for model in (ONE, TWO)]
    assert references_sentence(reported(*logs, labels=labels)).endswith("at least one model.")
    logs.append(made(THREE, "+++"))
    assert references_sentence(reported(*logs, labels=labels)).endswith("at least two models.")


@pytest.mark.parametrize(
    ("given", "labels", "end"),
    [
        # Of several makers, of one, and of one for some of the questions.
        (
            [(ONE, "+++"), (TWO, "+++")],
            by(one="A", two="B"),
            ", and not only by models of one maker.",
        ),
        (
            [(ONE, "+++"), (TWO, "+++")],
            by(one="A", two="a"),
            "; for each of them all these models come from one maker.",
        ),
        (
            [(ONE, "+++"), (TWO, "+++"), (THREE, "+..")],
            by(one="A", two="A", three="B"),
            "; for two of them all these models come from one maker.",
        ),
        # A maker that is not known: the sentence speaks of models alone.
        ([(ONE, "+++"), (TWO, "+++")], by(one="A"), "."),
        ([(ONE, "+++"), (TWO, "+++")], by(one="A", two=""), "."),
        # The maker of a model that was never right is not needed.
        (
            [(ONE, "+++"), (TWO, "+++"), (THREE, "---")],
            by(one="A", two="B"),
            ", and not only by models of one maker.",
        ),
    ],
)
def test_the_sentence_names_makers_only_when_all_are_known(
    given: list[tuple[str, str]], labels: dict[str, Any], end: str
) -> None:
    report = reported(*(made(model, verdicts) for model, verdicts in given), labels=labels)
    assert references_sentence(report) == f"{START} says by at least two models{end}"
    data = json.loads(to_json(report))["references"]["guide"]
    assert ("one_maker" in data) == (end != ".")


def test_questions_without_such_an_answer_come_before_the_makers() -> None:
    report = reported(made(ONE, "++-"), made(TWO, "++-"), labels=by(one="A", two="A"))
    assert "maker" not in references_sentence(report)
    assert report.references is not None
    assert report.references["guide"].one_maker == 2


def test_a_simulated_model_counts_only_among_its_own() -> None:
    simulated = made(STEADY, "+++")
    assert references_sentence(reported(simulated)) == f"{START} says by at least one model."
    report = reported(simulated, made(ONE, "+-+"))
    assert report.references is not None
    found = report.references["guide"]
    assert (found.questions, found.by_no_model) == (3, [QUESTIONS[1]])
    assert references_sentence(report).startswith("In the results, one of the 3 questions")


def drawn(model: str, task: str) -> Part:
    """Return a log of a test with pictures: one question, answered rightly in both ways."""
    log = made(model, "+")
    [(question, answer)] = log.scored.items()
    return replace(
        log,
        log_file=f"drawn-{log.log_file}",
        test_version=PICTURE_VERSION if task == PICTURE_TASK_NAME else GRAPH_VERSION,
        test_subjects={PICTURE: 1, WORDS: 1},
        scored={f"{question}/{way}": replace(answer, subject=way) for way in (PICTURE, WORDS)},
    )


@pytest.mark.parametrize("task", [PICTURE_TASK_NAME, GRAPH_TASK_NAME])
@pytest.mark.parametrize(
    ("guide", "test", "word", "note"),
    [
        (ONE, TWO, "none", ""),
        (STEADY, CARELESS, "all", "Every result on this page comes from simulated models."),
        # A test with pictures stands on its own, so a model can be in it alone.
        (ONE, STEADY, "some", "Some results on this page come from simulated models, marked"),
        (STEADY, ONE, "some", "Some results on this page come from simulated models, marked"),
    ],
)
def test_a_simulated_model_is_said_to_be_one_in_the_tests_with_pictures_too(
    task: str, guide: str, test: str, word: str, note: str
) -> None:
    logs = {task: [drawn(test, task)]}
    report = collect(
        "nowhere", parts=([made(guide, "+")], []), test_parts=lambda t: logs.get(t, [])
    )
    assert report.simulated == word
    assert (report.pictures is None, report.graphs is None) == (
        task != PICTURE_TASK_NAME,
        task != GRAPH_TASK_NAME,
    )
    page = render_page(report)
    assert page.count('<div class="simulated"') == bool(note) and note in page
    # Every row of a simulated model is marked where real ones stand beside it, and no other.
    rows = re.findall(r'<th scope="row">([^ <]+)[^<]*(<span class="tag">simulated</span>)?', page)
    assert {(name, bool(tag)) for name, tag in rows} == {
        (name, word == "some" and name.startswith("mockllm/")) for name in (guide, test)
    }


def test_a_real_model_in_a_test_with_pictures_keeps_simulated_answers_out_of_the_others(
    logs: Path, taken: tuple[str, str]
) -> None:
    """The questions of the readers and the courses hold no simulated model beside a real one."""
    given = {"readers": load_batches([taken[0]]), "courses": load_courses([taken[1]])}
    for model, word in ((CARELESS, "all"), (ONE, "some")):
        beside = [drawn(model, PICTURE_TASK_NAME)]
        report = collect(
            logs,
            edition="demo",
            test_parts=lambda task, beside=beside: beside if task == PICTURE_TASK_NAME else [],
            **given,
        )
        assert report.simulated == word
        assert report.readers is not None and report.courses is not None
        answered = bool(report.readers.runs), report.courses[0].results is not None
        assert answered == (word == "all", word == "all")


def test_a_report_without_an_answer_says_nothing() -> None:
    report = replace(reported(made(ONE, "+")), references={})
    assert not references_sentence(report)
    assert not references_sentence(replace(report, references=None))
    assert reference_lines(report) == []


def test_the_questions_are_added_up_over_every_set() -> None:
    def some(questions: int, fewest: int, maker: int | None = None, *without: str) -> Agreement:
        return Agreement(questions, {}, fewest, [*without], [], maker)

    report = reported(made(ONE, "+"))

    def said(**found: Agreement) -> str:
        return references_sentence(replace(report, references=found))

    three = {"guide": some(1200, 7), "pictures": some(120, 4), "graphs": some(120, 3)}
    once = "counts once, whether a model answered it with the picture or in words."
    assert said(**three) == (
        "In the results, each of the 1,440 questions answered so far, those of the picture test "
        "and the graph test among them, has been answered as its reference says by at least three "
        f"models. A question of the picture test or the graph test {once}"
    )
    del three["pictures"]
    assert "answered so far, those of the graph test among them, has been" in said(**three)
    assert said(**three).endswith(f" A question of the graph test {once}")
    assert once not in said(guide=some(5, 2))
    # A maker that is not known in one set is not known for the whole.
    assert "maker" not in said(guide=some(5, 2, 0), harder=some(5, 2, None))
    assert "for four of them all" in said(guide=some(5, 2, 1), harder=some(5, 2, 3))
    assert said(guide=some(5, 0, None, "x"), harder=some(5, 0, None, "y")).startswith(
        "In the results, two of the 10 questions answered so far have not yet been answered"
    )


def test_a_question_of_two_editions_is_said_to_count_in_each() -> None:
    both = {name: Agreement(10, {}, 2, [], []) for name in ("guide", "second")}
    report = replace(reported(made(ONE, "+")), references=both)
    shared = " A question that two editions share counts in each."
    assert shared not in references_sentence(report)
    for repeats, there in ((None, False), (0, False), (74, True)):
        second = replace(report, second=replace(report, second=None, repeats=repeats))
        assert references_sentence(second).endswith(shared) == there
        # Not before the second edition has an answer of its own.
        alone = replace(second, references={"guide": both["guide"]})
        assert shared not in references_sentence(alone)


def test_the_same_other_answer_of_two_models_is_listed() -> None:
    def listed(*logs: Part, labels: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
        found = reported(*logs, labels=labels).references
        assert found is not None
        return found["guide"].same_other_answer

    first = {"question": QUESTIONS[0], "answer": "(7, 5)", "models": [ONE, TWO]}
    # The same text, but for its spaces; an answer that could not be read is no answer.
    logs = [made(ONE, "-x+!", other="(7, 5)"), made(TWO, "-x+-", other="(7,5)")]
    assert listed(*logs) == [first]
    third = made(THREE, "x-+-", other="8")
    assert listed(*logs, third) == [first]
    assert listed(*logs, made(THREE, "-")) == [first]
    three = made(THREE, "-", other=" (7, 5) ")
    assert listed(*logs, three) == [{**first, "models": [ONE, TWO, THREE]}]
    # One model at two efforts, or under two identifiers, does not agree with another.
    same = [made(ONE, "-"), made(ONE, "-", at=2, effort="high")]
    assert listed(*same) == []
    one_name = {ONE: {"name": "One"}, TWO: {"name": "One"}}
    assert listed(made(ONE, "-"), made(TWO, "-"), labels=one_name) == []


def test_a_wrongly_drawn_picture_is_listed_where_the_document_says() -> None:
    """The models read the same wrong value from it, and they are right in words."""

    def misread(log: Part) -> Part:
        scored = {
            key: replace(answer, outcome="incorrect", given="7")
            if key.endswith(f"/{PICTURE}")
            else answer
            for key, answer in log.scored.items()
        }
        return replace(log, scored=scored)

    logs = {PICTURE_TASK_NAME: [misread(drawn(model, PICTURE_TASK_NAME)) for model in (ONE, TWO)]}
    report = collect("nowhere", parts=([made(ONE, "+")], []), test_parts=lambda t: logs.get(t, []))
    assert report.references is not None
    found = report.references["pictures"]
    assert (found.questions, found.fewest_models, found.by_no_model) == (1, 2, [])
    assert found.same_other_answer == [
        {"question": QUESTIONS[0], "answer": "7", "models": [ONE, TWO]}
    ]
    assert (
        "The list `by_no_model` cannot show a picture that was drawn wrongly: a right answer in "
        "words is enough to keep its question off the list. When two or more models read the same "
        "wrong answer from the picture, the question is in `same_other_answer`."
    ) in " ".join(DOCUMENT.read_text(encoding="utf-8").split())


def test_the_counts_of_agreement_follow_from_the_published_answers(site: Path) -> None:
    """The file of the answers gives the same counts, set by set, counted here on their own."""
    sets: dict[str, dict[str, dict[str, list[dict[str, str]]]]] = {}
    for row in answers(site):
        question = row["question"]
        if row["part"] in ("pictures", "graphs"):
            question = question.rsplit("/", 1)[0]
        given = sets.setdefault(row["part"], {}).setdefault(question, {})
        given.setdefault(row["name"], []).append(row)
    references = told(site)["references"]
    # The tests with a student's answer ask questions of another set again.
    assert references.keys() == sets.keys() - {"suggestion", "courses_suggestion"}
    assert references.keys() == {"guide", *EDITIONS, "pictures", "graphs", "readers", "courses"}
    for name, found in references.items():
        right = {
            question: {model for model, rows in given.items() for row in rows if is_right(row)}
            for question, given in sets[name].items()
        }
        assert found["questions"] == len(right)
        for least in (1, 2, 3):
            enough = sum(len(models) >= least for models in right.values())
            assert found["as_reference"][str(least)] == enough
        assert found["fewest_models"] == min(map(len, right.values()))
        assert found["by_no_model"] == sorted(key for key, models in right.items() if not models)
        # The two models come from two makers.
        assert found["one_maker"] == sum(len(models) == 1 for models in right.values())
    assert references["pictures"]["questions"] == references["graphs"]["questions"] == 120
    first = "readers-0001/integral_calc/question_file/001"
    assert references["readers"]["by_no_model"] == [first]
    assert references["readers"]["same_other_answer"] == [
        {"question": first, "answer": "1", "models": [CARELESS, STEADY]}
    ]


def is_right(row: Mapping[str, str]) -> bool:
    return row["outcome"] == "correct"


def test_a_withdrawn_question_is_not_counted(logs: Path, tmp_path: Path) -> None:
    def readers_of(*withdrawn: int) -> Agreement | None:
        reason = dict.fromkeys(withdrawn, readers.REASON)
        batch = readers.write_batch(tmp_path, readers.withdraw(readers.FIRST, reason))
        report = collect(logs, edition="demo", readers=load_batches([str(batch)]), **FURTHER)
        assert report.references is not None
        return report.references.get("readers")

    before, after = readers_of(), readers_of(1)
    assert before is not None and after is not None
    assert (before.questions, len(before.by_no_model), len(before.same_other_answer)) == (5, 1, 1)
    # The question that no model has answered as its reference says was a wrong one.
    assert (after.questions, after.by_no_model, after.same_other_answer) == (4, [], [])
    assert readers_of(1, 2, 3, 4, 5) is None


def test_a_file_of_models_can_name_the_makers() -> None:
    labels = parse_registry(MODELS).labels
    assert [labels[model]["maker"] for model in (STEADY, CARELESS)] == [
        "First Maker",
        "Second Maker",
    ]
    without = parse_registry(MODELS.replace('maker = "First Maker"\n', "")).labels
    assert "maker" not in without[STEADY]
    for wrong in ('""', "3", '["A"]'):
        with pytest.raises(RegistryError, match="maker must be a text"):
            parse_registry(MODELS.replace('"First Maker"', wrong))


# --------------------------------------------------------------------------
# The page of the data
# --------------------------------------------------------------------------


def references_of(page: str) -> str:
    """Return what the page of the data says of the references, with its list."""
    questions = part(page, "questions")
    assert questions.count('<p id="references">') == 1
    return questions[questions.index('<p id="references">') :]


def listed_questions(shown: str) -> list[tuple[str, str]]:
    """Return the questions in the list, each with the address that it leads to, or nothing."""
    items = re.findall(r"<li>(?:<a href=\"([^\"]+)\">)?<code>([^<]+)</code>(?:</a>)?</li>", shown)
    return [(unescape(question), unescape(address)) for address, question in items]


def test_every_question_in_the_list_leads_to_the_question(site: Path) -> None:
    found = told(site)["references"]
    without = [key for name in ANSWER_PARTS if name in found for key in found[name]["by_no_model"]]
    shown = references_of(data_page(site))
    listed = listed_questions(shown)
    assert [question for question, _ in listed] == without
    # More than twelve are folded, and the words above the fold count them.
    assert len(without) > 12
    assert f"<details><summary>The {len(without)} questions</summary><ul" in shown
    assert f"In the results, {len(without)} of the " in shown
    kinds = set()
    for question, address in listed:
        place, _, fragment = unquote(address).partition("#")
        assert place.startswith("../") and place.endswith("/")
        page = (site / "data" / place / "index.html").resolve().read_text(encoding="utf-8")
        assert not fragment or f'id="{fragment}"' in page, address
        kinds.add(place.split("/")[1])
        number = question.rsplit("/", 1)[1]
        if question.startswith("readers-"):
            assert place == f"../readers/{int(number)}/"
        else:
            assert fragment.endswith(f"-{number}")
    assert {"questions", "pictures", "graphs", "readers"} >= kinds > {"readers"}


def data_of(report: Report, **options: Any) -> str:
    """Return the page of the data of a report without a question of the day."""
    return render_site(report, None, site=Site(ADDRESS), **options)["data/index.html"]


@pytest.mark.parametrize("sign", ["-", "!"])
@pytest.mark.parametrize("count", [0, 1, 2, 12, 13])
def test_the_list_fits_the_number_of_its_questions(count: int, sign: str) -> None:
    """Its words name every reason, also that a reply was unreadable or cut off."""
    report = reported(made(ONE, sign * count + "+" * 3))
    shown = references_of(data_of(report))
    # Without the pages of the questions there is nothing to lead to.
    assert listed_questions(shown) == [(question, "") for question in sorted(QUESTIONS[:count])]
    assert ("<details>" in shown) == (count > 12)
    assert ("<ul" in shown) == (count > 0)
    several = (
        " A question can be on the list below because it is hard, because its replies are "
        "unreadable or cut off, or because its reference is wrong."
    )
    one = (
        " The question below can be hard, its replies can be unreadable or cut off, or its "
        "reference can be wrong."
    )
    why = {0: "", 1: one}.get(count, several)
    assert shown.startswith(
        '<p id="references">The right answer that the guide holds for a question is its reference. '
        f"{references_sentence(report)}{why}</p>"
    )


def test_a_course_and_its_exercises_are_led_to(taken: tuple[str, str], logs: Path) -> None:
    course = load_courses([taken[1]])[0].edition
    report = collect(logs, edition="demo", courses=load_courses([taken[1]]), **FURTHER)
    assert report.references is not None
    wrong = replace(report.references["courses"], by_no_model=[course.questions[1].id])
    shown = references_of(data_of(replace(report, references={"courses": wrong})))
    assert listed_questions(shown) == [(course.questions[1].id, "../courses/1/#exercise-2")]


def test_a_page_without_an_answer_has_no_word_on_the_references() -> None:
    report = replace(reported(made(ONE, "+")), references={})
    assert 'id="references"' not in data_of(report)


LOGGED = Published(answers={"guide": 3}, logs=[])


@pytest.mark.parametrize(
    ("options", "words"),
    [
        ({}, "In report.json, a wrong answer"),
        ({"logs": True}, "In report.json and the logs, a wrong answer"),
        (
            {"logs": True, "published": LOGGED},
            f"In report.json, {ANSWERS_FILE} and the logs, a wrong answer",
        ),
    ],
)
def test_the_page_says_what_the_files_call_a_wrong_answer(
    options: dict[str, Any], words: str
) -> None:
    [note] = re.findall(
        r'</dl><p class="built">(.*?)</p>', data_of(reported(made(ONE, "+")), **options)
    )
    said = re.sub(r"<[^>]+>", "", note)
    assert said == f"{words} is called incorrect and an unreadable one invalid."


@pytest.mark.parametrize(
    ("code_link", "end"),
    [
        (
            CODE,
            f'<a href="{CODE}/blob/HEAD/docs/DATA.md">a document beside the code</a>.',
        ),
        (
            f"{CODE}.git",
            f'<a href="{CODE}/blob/HEAD/docs/DATA.md">a document beside the code</a>.',
        ),
        (
            "https://example.org/code",
            "the document <code>docs/DATA.md</code> of "
            '<a href="https://example.org/code">the code</a>.',
        ),
    ],
)
def test_the_page_leads_to_the_document_when_the_guide_links_its_code(
    code_link: str, end: str
) -> None:
    report = reported(made(ONE, "+"))
    assert f" What its fields mean is written in {end}</p>" in data_of(report, code_link=code_link)
    # With the logs there is more than one file.
    page = data_of(report, code_link=code_link, logs=True)
    assert f" What their fields mean is written in {end}</p>" in page
    assert "fields mean" not in data_of(report)


# --------------------------------------------------------------------------
# A report that is made again
# --------------------------------------------------------------------------

#: What an earlier version of the program did not write into report.json.
ABOUT = "Not compared: what the report says of itself (about), because it does not follow"
COUNTS = "Not compared: the counts by type of question and by level (types and levels), because"
PAIRS = "Not compared: the questions that only one of two runs, or only one of two ways of asking"
AGREED = "Not compared: how many models have answered the questions as their reference says"


def copied(plain: Path, target: Path) -> Path:
    """Return a copy of a published guide with the logs of the first."""
    target.mkdir()
    for name in ("report.json", "report.md", ANSWERS_FILE):
        shutil.copyfile(plain / name, target / name)
    return target


def compared_again(capsys: pytest.CaptureFixture[str], plain: Path, copy: Path) -> tuple[int, str]:
    return rechecked(capsys, plain / "logs", "--report", copy / "report.json")


def test_a_report_comes_out_again_with_what_it_says_of_itself(
    plain: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status, said = compared_again(capsys, plain, plain)
    assert status == 0 and said.splitlines()[-1] == SAME_REPORT
    assert ABOUT in said and not any(words in said for words in (COUNTS, AGREED, PAIRS))
    assert "report.md: the same, byte for byte." in said


def test_an_earlier_report_without_the_new_keys_still_comes_out_again(
    plain: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    copy = copied(plain, tmp_path / "copy")
    data = told(copy)
    assert len(data["effort_pairs"]) == 1
    del data["about"], data["references"], data["effort_pairs"]
    for model in data["models"]:
        for result in model["subjects"].values():
            del result["types"], result["levels"]
    (copy / "report.json").write_text(json.dumps(data), encoding="utf-8")
    text = (copy / "report.md").read_text(encoding="utf-8")
    text = text.replace(f"# {NAME}: results, edition", "# Accuracy guide by subject — edition")
    text = re.sub(
        r"^(?:- (?:Address|Version of|Author|Licence|How to cite it|Made with).*\n)+\n",
        "",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    (copy / "report.md").write_text(text, encoding="utf-8")
    status, said = compared_again(capsys, plain, copy)
    assert status == 0 and said.splitlines()[-1] == SAME_REPORT
    earlier = "from an earlier version of the program, which did not write this."
    assert ABOUT not in said and all(words in said for words in (COUNTS, AGREED, PAIRS))
    assert said.count(earlier) == 3
    assert "report.md: the same, byte for byte." in said


@pytest.mark.parametrize(
    ("change", "place"),
    [
        (
            lambda data: next(
                iter(data["models"][0]["subjects"]["precalculus_review"]["types"].values())
            ).update(scored=99),
            ".subjects.precalculus_review.types.",
        ),
        (
            lambda data: data["models"][0]["subjects"]["precalculus_review"]["levels"].pop("1"),
            ".subjects.precalculus_review.levels.1: only in the report made now",
        ),
        (
            lambda data: data["references"]["guide"].update(questions=99),
            "references.guide.questions: published 99, now 30",
        ),
        (
            lambda data: data["references"]["guide"]["by_no_model"].append("demo/x"),
            "references.guide.by_no_model",
        ),
        (
            lambda data: data["effort_pairs"][0].update(questions=8),
            ".questions: published 8, now 9",
        ),
    ],
)
def test_a_number_that_was_changed_is_found(
    plain: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[dict[str, Any]], Any],
    place: str,
) -> None:
    copy = copied(plain, tmp_path / "copy")
    data = told(copy)
    change(data)
    (copy / "report.json").write_text(json.dumps(data), encoding="utf-8")
    status, said = compared_again(capsys, plain, copy)
    assert status == 1 and "The report is not the same: see above." in said
    assert "1 value of report.json did not come out again:" in said and place in said


@pytest.mark.parametrize("about", [{"licence": "CC", "program": 3}, {}, "text", None])
def test_a_damaged_word_of_a_report_on_itself_ends_nothing(
    plain: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], about: Any
) -> None:
    copy = copied(plain, tmp_path / "copy")
    data = told(copy)
    data["about"] = about
    (copy / "report.json").write_text(json.dumps(data), encoding="utf-8")
    status, said = compared_again(capsys, plain, copy)
    # The numbers come out again, and the text report, which begins with these words, does not.
    assert status == 1 and "report.md: " in said and "did not come out again" in said
    assert "of report.json did not come out again" not in said


def test_the_questions_with_a_doubtful_reference_are_listed_with_the_result(
    plain: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    found = told(plain)["references"]["guide"]
    _, said = compared_again(capsys, plain, plain)
    lines = said.splitlines()
    at = lines.index(f"Answered as the reference says by no model: {count_of(found)}.")
    assert lines[at + 1 : at + 1 + len(found["by_no_model"])] == [
        f"  {question}" for question in found["by_no_model"]
    ]
    assert lines[at - 1] in references_of(data_page(plain)).split("</p>")[0]
    # The same for programs.
    file = tmp_path / "found.json"
    rechecked(capsys, plain / "logs", "--report", plain / "report.json", "--json", file)
    data = json.loads(file.read_text(encoding="utf-8"))
    assert data["report"]["references"] == told(plain)["references"]


def count_of(found: Mapping[str, Any]) -> str:
    count = len(found["by_no_model"])
    return f"{count} question{'' if count == 1 else 's'}"


def test_the_lines_name_the_models_that_gave_the_same_other_answer() -> None:
    labels = {ONE: {"name": "Model One"}, TWO: {"name": "Model Two"}}
    report = reported(made(ONE, "-x"), made(TWO, "-+"), labels=labels)
    assert reference_lines(report) == [
        references_sentence(report),
        "Answered as the reference says by no model: 1 question.",
        f"  {QUESTIONS[0]}",
        "The same other answer from two or more models: 1 question.",
        f"  {QUESTIONS[0]}: 7, from Model One, Model Two",
    ]
    assert reference_lines(reported(made(ONE, "+++"))) == [
        f"{START} says by at least one model.",
        "Answered as the reference says by no model: 0 questions.",
        "The same other answer from two or more models: 0 questions.",
    ]
