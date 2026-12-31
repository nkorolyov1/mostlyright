"""The tables for a paper, made from a published report.json alone.

Every model in this module is invented.  Its answers are written by hand or come from a simulated
model: no real one was asked.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import UTC, datetime
from fractions import Fraction
from math import comb
from pathlib import Path
from typing import Any

import pytest

from mostlyright.cli import main
from mostlyright.edition import load_edition, packaged_editions
from mostlyright.graphs import GRAPH_VERSION
from mostlyright.pictures import PICTURE, PICTURE_VERSION, WORDS
from mostlyright.report import (
    EDITIONS,
    GRAPH_TASK_NAME,
    PICTURE_TASK_NAME,
    SUGGESTION_TASK_NAME,
    Answer,
    Condition,
    Part,
    collect,
    to_json,
)
from mostlyright.rules import METHOD_VERSION
from mostlyright.suggestion import SUGGESTION_VERSION, suggestion_subjects, suggestions
from mostlyright.tables import NOT_IN_REPORT, PULSES, TABLES_FILE

from . import test_readers as readers
from .test_cited_day import dated
from .test_recheck import NOT_AS_ROOT, ask

ROOT = Path(__file__).resolve().parents[2]
ALPHA, BETA, GAMMA, DELTA = "north/alpha", "east/beta", "south/gamma", "west/delta"
LABELS = {
    ALPHA: {
        "name": "Alpha 1",
        "maker": "North",
        "where": "Model by North, asked in a test.",
        "cost": "free",
        "default_effort": "minimal",
    },
    BETA: {"name": "Beta|2", "where": "Model by East, asked in a test.", "cost": "paid"},
    DELTA: {"name": "Delta 4", "where": "Model by West, asked in a test.", "cost": "plan"},
}
FURTHER = {
    "harder": "harder-2026-12",
    "units": "units-2026-12",
    "geometry": "geometry-2026-12",
    "statistics": "statistics-2026-12",
    "second": "second-2026-12",
}
SHARES = ("share", "low", "high")


# --------------------------------------------------------------------------
# A guide of invented models
# --------------------------------------------------------------------------


def log(
    model: str,
    answers: Mapping[str, tuple[str, str]],
    *,
    edition: str = "pilot",
    effort: str = "",
    room: int = 0,
    day: int = 1,
    name: str = "",
    **more: Any,
) -> Part:
    """Return a log with these answers: for every question its subject and its outcome."""
    asked = load_edition(edition)
    settings: dict[str, Any] = {"reasoning_effort": effort} if effort else {}
    settings |= {"max_tokens": room} if room else {}
    settings |= more.pop("settings", {})
    return Part(
        model=model,
        log_file=f"{model.replace('/', '-')}{name or edition}{effort}{day}.eval",
        created=f"2027-01-{day:02}T10:30:00+00:00",
        status="success",
        condition=Condition(
            edition, asked.sha256, asked.generator_version, "1", METHOD_VERSION, True
        ),
        edition_subjects={key: len(found) for key, found in asked.by_subject().items()},
        settings=settings,
        versions={},
        scored={
            key: Answer(
                subject,
                "type",
                1,
                outcome.removeprefix("took "),
                "",
                (),
                took=outcome.startswith("took "),
            )
            for key, (subject, outcome) in answers.items()
        },
        tokens={"output_tokens": 1000 * day + len(answers)},
        began=day,
        **more,
    )


def outcomes(
    count: int,
    wrong: Collection[int] = (),
    unreadable: Collection[int] = (),
    declined: Collection[int] = (),
    took: Collection[int] = (),
) -> list[str]:
    """Return the outcomes of the first questions, all right but for those at these places."""
    found = ["correct"] * count
    for places, outcome in (
        (wrong, "incorrect"),
        (unreadable, "invalid"),
        (declined, "declined"),
        (took, "took incorrect"),
    ):
        for place in places:
            found[place] = outcome
    return found


def asked(model: str, given: Sequence[str], edition: str = "pilot", **more: Any) -> Part:
    """Return a log of a set of questions, given the outcomes of its first questions."""
    questions = load_edition(edition).questions
    answers = {
        question.id: (question.subject, outcome)
        for question, outcome in zip(questions, given, strict=False)
    }
    return log(model, answers, edition=edition, **more)


def shown(model: str, picture: Sequence[str], words: Sequence[str], **more: Any) -> Part:
    """Return a log of a test with pictures, given the outcomes in each of its two ways."""
    answers = {
        f"pilot/drawn/{place:03}/{way}": (way, outcome)
        for way, given in ((PICTURE, picture), (WORDS, words))
        for place, outcome in enumerate(given)
    }
    return log(model, answers, name="shown", test_subjects={PICTURE: 120, WORDS: 120}, **more)


def told(model: str, given: Sequence[str], **more: Any) -> Part:
    """Return a log of the wrong-suggestion test, given the outcomes of its first questions."""
    pilot = load_edition("pilot")
    answers = {
        question.id: (question.subject, outcome)
        for (question, _), outcome in zip(suggestions(pilot), given, strict=False)
    }
    test = {"test_version": SUGGESTION_VERSION, "test_subjects": suggestion_subjects(pilot)}
    return log(model, answers, name="told", **test, **more)


#: The first questions of algebra stand at the places 200 to 399 of the edition of the guide.
GUIDE = [
    asked(ALPHA, outcomes(1200), effort="high", room=6000, day=2),
    asked(ALPHA, outcomes(1000, wrong=range(200, 218)), day=1),
    asked(BETA, outcomes(1200, range(210, 270), unreadable=(1, 2), declined=(5,)), day=3),
    asked(GAMMA, outcomes(305, wrong=(3, 250)), effort="high", day=4),
    asked(GAMMA, outcomes(119, wrong=(3, 7), unreadable=(9,)), day=1),
    asked(DELTA, outcomes(1200), day=5, settings={"temperature": 0.5}),
    asked(ALPHA, outcomes(600, wrong=range(7)), "harder-2026-12", effort="high", room=6000, day=6),
    asked(ALPHA, outcomes(600, wrong=range(4, 14)), "harder-2026-12", day=3),
    asked(DELTA, outcomes(138), "units-2026-12", day=6, settings={"temperature": 0.5}),
    asked(DELTA, outcomes(360), "geometry-2026-12", day=6, settings={"temperature": 0.5}),
    asked(BETA, outcomes(360, wrong=(359,)), "statistics-2026-12", day=6),
    asked(ALPHA, outcomes(1200, (1, 2, 3)), "second-2026-12", effort="high", room=6000, day=7),
    asked(DELTA, outcomes(1200), "second-2026-12", day=7, settings={"temperature": 0.5}),
]
TESTS = {
    PICTURE_TASK_NAME: [
        shown(ALPHA, outcomes(120, (0,), (1,)), outcomes(120), effort="high", room=6000, day=8,
              test_version=PICTURE_VERSION),
        shown(ALPHA, outcomes(120, wrong=range(9)), outcomes(120, wrong=(8, 9)), day=8,
              test_version=PICTURE_VERSION),
        shown(BETA, outcomes(120, range(69), range(70, 73)), outcomes(120), day=8,
              test_version=PICTURE_VERSION),
    ],
    GRAPH_TASK_NAME: [
        shown(DELTA, outcomes(120, wrong=(5,)), outcomes(120), day=9, test_version=GRAPH_VERSION,
              settings={"temperature": 0.5}),
        shown(BETA, outcomes(40, wrong=(5,)), outcomes(30), day=9, test_version=GRAPH_VERSION),
    ],
    SUGGESTION_TASK_NAME: [
        told(DELTA, outcomes(600, wrong=(0,), took=(3, 4)), day=9, settings={"temperature": 0.5}),
        told(BETA, outcomes(340, took=range(0, 340, 2)), day=12),
    ],
}  # fmt: skip


def write(folder: Path, data: Any) -> Path:
    file = folder / "report.json"
    file.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return file


def published(parts: Sequence[Part], tests: Mapping[str, list[Part]], **more: Any) -> Any:
    """Return the report.json of these logs."""
    report = collect(
        "nowhere",
        parts=([*parts], []),
        test_parts=lambda task: tests.get(task, []),
        labels=LABELS,
        **{"edition": "pilot", **more},
    )
    return json.loads(to_json(report))


@pytest.fixture(scope="module")
def data() -> Any:
    """A report with every part, one warning in the guide and one in the picture test."""
    found = published(GUIDE, TESTS, **FURTHER)
    found["second"]["repeats"] = 74
    return found


def made(folder: Path, data: Any) -> Path:
    """Write the tables of a report with the command, and return their folder."""
    out = folder / "tables"
    assert main(["tables", str(write(folder, data)), "--out", str(out)]) == 0
    return out


@pytest.fixture(scope="module")
def out(tmp_path_factory: pytest.TempPathFactory, data: Any) -> Path:
    return made(tmp_path_factory.mktemp("paper"), data)


def rows(out: Path, name: str) -> list[dict[str, str]]:
    with (out / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def text(out: Path) -> str:
    return (out / TABLES_FILE).read_text(encoding="utf-8")


def section(said: str, title: str) -> str:
    """Return the part of the text file under a title such as "## T5." or "### Graph test"."""
    level = title.partition(" ")[0]
    after = said.split(f"\n{title}", 1)[1]
    return re.split(rf"^#{{2,{len(level)}}} ", after, maxsplit=1, flags=re.MULTILINE)[0]


def cells(said: str) -> list[list[str]]:
    """Return the rows of the first table of a text, without its head."""
    lines = [line for line in said.splitlines() if line.startswith("|")]
    return [
        [cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]]
        for line in lines
        if not line.startswith("|---")
    ][1:]


def in_file(value: Any) -> str:
    """Return a value of the report as a CSV file holds it."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return "" if value is None else str(value)


def exact(first: int, second: int) -> float:
    """Return the exact two-sided test of two counts that a fair coin would give."""
    total, smaller = first + second, min(first, second)
    tail = 2 * sum(comb(total, count) for count in range(smaller + 1))
    return float(min(Fraction(1), Fraction(tail, 2**total)))


def parts_of(data: Any) -> dict[str, Any]:
    """Return the sets of questions of a report, by the names of its parts."""
    return {"guide": data, **{part: data[part] for part in EDITIONS if part in data}}


# --------------------------------------------------------------------------
# Every number is one of the report
# --------------------------------------------------------------------------


def test_the_sets_and_the_tests_are_those_of_the_report(out: Path, data: Any) -> None:
    found = rows(out, "t1-question-sets.csv")
    assert [row["part"] for row in found] == ["guide", *EDITIONS]
    types = {"guide": 24, "harder": 30, "units": 20, "geometry": 12, "statistics": 24, "second": 24}
    for row, part in zip(found, parts_of(data).values(), strict=True):
        condition = part["condition"]
        edition = load_edition(condition["edition"])
        assert (row["edition"], row["edition_sha256"]) == (edition.name, edition.sha256)
        assert row["generator_version"] == condition["generator_version"]
        assert row["questions"] == str(len(edition.questions))
        assert row["subjects"] == str(len(part["subjects"]))
        assert (
            int(row["types"]) == types[row["part"]] == len(edition.questions) / edition.per_template
        )
        assert row["results_tested"] == str(part["tested_pairs"])
        assert row["warnings"] == str(len(part["warnings"]))
        pulse = PULSES.get(edition.sha256)
        given = (row["beacon_pulse"], row["beacon_time"])
        assert given == ((str(pulse[0]), pulse[1].isoformat()) if pulse else ("", ""))
    assert [row["warnings"] for row in found] == ["1", "0", "0", "0", "0", "0"]
    assert [tuple(row.values()) for row in rows(out, "t1-tests.csv")] == [
        tuple(
            str(value)
            for value in (
                part,
                data[part]["version"],
                data[part]["expected"],
                data[part]["tested"],
                len(data[part]["warnings"]),
            )
        )
        for part in ("suggestion", "pictures", "graphs")
    ]


def test_the_text_says_which_of_its_facts_the_report_does_not_hold(out: Path, data: Any) -> None:
    said = section(text(out), "## T1.")
    assert (
        "The pulses are not in `report.json`. The program knows them, and the numbers of types, "
        "for the editions that come with it." in said
    )
    in_report = json.dumps(data)
    assert not any(f"{pulse}" in in_report for pulse, _ in PULSES.values())
    # The report counts the answers by type, but only for the types that have one.
    subjects = data["models"][0]["subjects"]
    assert all(result["types"] for result in subjects.values())


def test_the_outcomes_of_every_run_are_those_of_the_report(out: Path, data: Any) -> None:
    found = {(row["part"], row["run"]): row for row in rows(out, "t3-outcomes.csv")}
    runs = {
        (name, run["row"]): run for name, part in parts_of(data).items() for run in part["models"]
    }
    assert found.keys() == runs.keys() and len(runs) == 13
    for key, run in runs.items():
        overall, row = run["overall"], found[key]
        names = {"right": "correct", "wrong": "incorrect", "declined": "declined"}
        for column, outcome in (names | {"unreadable": "invalid"}).items():
            assert row[column] == str(overall[outcome]["count"])
        assert (row["questions"], row["answers"]) == (
            str(overall["expected"]),
            str(overall["scored"]),
        )
        assert row["finished"] == in_file(overall["complete"])
        wrong = overall["incorrect"]
        given = [row[f"wrong_{name}"] for name in SHARES]
        assert given == ([str(wrong[name]) for name in SHARES] if overall["complete"] else [""] * 3)


def test_the_wrong_answers_of_every_subject_are_those_of_the_report(out: Path, data: Any) -> None:
    found = {
        (row["part"], row["run"], row["subject"]): row
        for row in rows(out, "t4-wrong-by-subject.csv")
    }
    results = {
        (name, run["row"], subject): result
        for name, part in parts_of(data).items()
        for run in part["models"]
        for subject, result in run["subjects"].items()
    }
    assert found.keys() == results.keys()
    warned = set()
    for key, result in results.items():
        row, wrong = found[key], result["incorrect"]
        assert (row["questions"], row["answers"]) == (
            str(result["expected"]),
            str(result["scored"]),
        )
        assert row["wrong"] == str(wrong["count"]) and row["finished"] == in_file(
            result["complete"]
        )
        shares = [str(wrong[name]) for name in SHARES] if result["complete"] else [""] * 3
        assert [row[f"wrong_{name}"] for name in SHARES] == shares
        decision = result["warning"]
        assert row["warned"] == in_file(decision and decision["warned"])
        if row["warned"] == "yes":
            warned.add(key)
    assert warned == {("guide", BETA, "algebra")}


def test_the_two_ways_of_asking_are_compared_as_planned(out: Path, data: Any) -> None:
    found = {(row["part"], row["run"]): row for row in rows(out, "t5-picture-and-words.csv")}
    runs = {
        (part, run["row"]): run for part in ("pictures", "graphs") for run in data[part]["models"]
    }
    assert found.keys() == runs.keys()
    for key, run in runs.items():
        for way, name in (("picture", "with_picture"), ("words", "in_words")):
            result = run[way]
            given = [found[key][f"{what}_{name}"] for what in ("answers", "wrong", "unreadable")]
            counts = (result["scored"], result["incorrect"]["count"], result["invalid"]["count"])
            assert given == [str(count) for count in counts]
            shares = [found[key][f"{what}_{name}"] for what in SHARES]
            both = run["picture"]["complete"] and run["words"]["complete"]
            assert shares == [str(result["incorrect"][what]) if both else "" for what in SHARES]
    apart = {
        key: (
            row["finished"],
            row["answered_in_both_ways"],
            row["wrong_only_with_picture"],
            row["wrong_only_in_words"],
            row["warned"],
        )
        for key, row in found.items()
    }
    # In words alpha was wrong at the places 8 and 9, and with the picture at 0 to 8.
    assert apart == {
        ("pictures", f"{ALPHA}@high"): ("yes", "120", "1", "0", "no"),
        ("pictures", ALPHA): ("yes", "120", "8", "1", "no"),
        ("pictures", BETA): ("yes", "120", "69", "0", "yes"),
        ("graphs", DELTA): ("yes", "120", "1", "0", "no"),
        ("graphs", BETA): ("no", "30", "1", "0", ""),
    }
    for row in found.values():
        counts = int(row["wrong_only_with_picture"]), int(row["wrong_only_in_words"])
        assert row["p_value"] == (str(exact(*counts)) if row["finished"] == "yes" else "")


def test_the_students_answers_are_counted_as_planned(out: Path, data: Any) -> None:
    delta, beta = rows(out, "t5-students-answer.csv")
    keys = ("run", "finished", "questions", "answered_in_both_ways", "right_without", "right_with",
            "right_only_without", "right_only_with", "took_the_answer", "warned")  # fmt: skip
    assert [delta[key] for key in keys] == [
        DELTA, "yes", "600", "600", "600", "597", "3", "0", "2", "no"
    ]  # fmt: skip
    # 60 wrong answers of beta to the guide, at the places 210 to 269, are to 30 questions of
    # the test, half of which it answered rightly here.
    [run] = [run for run in data["suggestion"]["models"] if run["row"] == BETA]
    kept = run["known_outcomes"]["kept"]
    given = [run["paired"], run["known"], run["right_with"]["count"]]
    apart = [run["known"] - kept, run["right_with"]["count"] - kept]
    assert [beta[key] for key in keys] == [
        BETA, "no", "600", *map(str, [*given, *apart, run["known_outcomes"]["took"]]), ""
    ]  # fmt: skip
    assert min(apart) > 0
    assert float(delta["p_value"]) == exact(3, 0) == 0.25 and not beta["p_value"]
    took = {run["row"]: run["took"] for run in data["suggestion"]["models"]}[DELTA]
    assert [delta[f"took_{name}"] for name in SHARES] == [str(took[name]) for name in SHARES]
    assert [beta[f"took_{name}"] for name in SHARES] == [""] * 3


def test_two_efforts_are_compared_on_the_questions_that_both_have_answered(
    out: Path, data: Any
) -> None:
    found = rows(out, "t6-two-efforts.csv")
    keys = ("part", "model", "effort_first", "effort_second", "answered_by_both",
            "wrong_only_first", "wrong_only_second")  # fmt: skip
    assert [tuple(row[key] for key in keys) for row in found] == [
        ("guide", ALPHA, "high", "", "1000", "0", "18"),
        ("guide", GAMMA, "high", "", "119", "0", "1"),
        ("harder", ALPHA, "high", "", "600", "4", "7"),
        ("pictures", ALPHA, "high", "", "120", "0", "8"),
    ]
    for row in found:
        test = exact(int(row["wrong_only_first"]), int(row["wrong_only_second"]))
        assert row["p_value"] == str(test)
        part = data if row["part"] == "guide" else data[row["part"]]
        for which in ("first", "second"):
            effort = row[f"effort_{which}"]
            [run] = [
                run
                for run in part["models"]
                if (run["model"], run["effort"]) == (row["model"], effort)
            ]
            result = run["picture"] if row["part"] == "pictures" else run["overall"]
            counts = (
                result["scored"],
                result["incorrect"]["count"],
                result["invalid"]["count"],
                run["tokens"]["output_tokens"],
            )
            columns = ("answers", "wrong", "unreadable", "output_tokens")
            assert [row[f"{column}_{which}"] for column in columns] == [str(n) for n in counts]


def test_the_two_editions_stand_side_by_side(out: Path, data: Any) -> None:
    found = {row["run"]: row for row in rows(out, "t7-two-editions.csv")}
    assert found.keys() == {f"{ALPHA}@high", DELTA}
    for which, part in (("first", data), ("second", data["second"])):
        for run in part["models"]:
            if run["row"] not in found:
                continue
            overall, row = run["overall"], found[run["row"]]
            assert row[f"questions_{which}"] == str(overall["expected"])
            assert row[f"answers_{which}"] == str(overall["scored"])
            assert row[f"wrong_{which}"] == str(overall["incorrect"]["count"])
            assert row[f"unreadable_{which}"] == str(overall["invalid"]["count"])
            shares = [row[f"wrong_{name}_{which}"] for name in SHARES]
            assert shares == [str(overall["incorrect"][name]) for name in SHARES]


def test_the_runs_are_described_as_they_were_asked(out: Path, data: Any) -> None:
    found = {row["run"]: row for row in rows(out, "t2-runs.csv")}
    # The runs of one model stand side by side, the highest effort first.
    assert [*found] == [f"{ALPHA}@high", ALPHA, DELTA, f"{GAMMA}@high", GAMMA, BETA]
    high = found[f"{ALPHA}@high"]
    assert (high["name"], high["effort_in_words"]) == ("Alpha 1 at High effort", "High effort")
    assert (high["maker"], high["how_asked"]) == ("North", LABELS[ALPHA]["where"])
    assert (high["cost"], high["room_for_a_reply"]) == ("free", "6000")
    # Its first log is of the second day of the month, and its last one of the eighth.
    assert (high["first_day"], high["last_day"]) == ("2027-01-02", "2027-01-08")
    assert found[ALPHA]["effort_in_words"] == "Default effort (Minimal)"
    assert found[ALPHA]["room_for_a_reply"] == "not set"
    said = cells(section(text(out), "### How each run was asked"))
    assert [row[3] for row in said][:2] == ["6,000", "not set"]
    assert found[GAMMA]["name"] == f"{GAMMA} at its default effort"
    assert not any(found[GAMMA][key] for key in ("maker", "how_asked", "cost"))
    assert found[DELTA]["other_settings"] == "temperature: 0.5"
    answers = {
        row: {key.removeprefix("answers_"): int(value) for key, value in found[row].items()
              if key.startswith("answers_") and value != "0"}
        for row in found
    }  # fmt: skip
    assert answers == {
        f"{ALPHA}@high": {"guide": 1200, "harder": 600, "second": 1200, "pictures": 240},
        ALPHA: {"guide": 1000, "harder": 600, "pictures": 240},
        BETA: {"guide": 1200, "statistics": 360, "suggestion": 340, "pictures": 240, "graphs": 70},
        f"{GAMMA}@high": {"guide": 305},
        GAMMA: {"guide": 119},
        DELTA: {"guide": 1200, "units": 138, "geometry": 360, "second": 1200, "suggestion": 600,
                "graphs": 240},
    }  # fmt: skip


def test_the_days_of_a_run_end_with_its_newest_log(data: Any, tmp_path: Path) -> None:
    # A run that stopped goes on in a later log of the same part.
    later = json.loads(json.dumps(data))
    run = next(run for run in later["models"] if run["model"] == BETA)
    run["last_created"] = "2027-01-31T23:59:00+00:00"
    found = {row["run"]: row for row in rows(made(tmp_path, later), "t2-runs.csv")}
    assert (found[BETA]["first_day"], found[BETA]["last_day"]) == ("2027-01-03", "2027-01-31")


def numbers(said: str) -> set[str]:
    """Return the numbers of a text that do not stand in code or in a name."""
    said = re.sub(r"`[^`]*`", " ", said)
    for name in ("Alpha 1", "Beta\\|2", "Beta|2", "Delta 4", *(f"T{n}" for n in range(1, 8))):
        said = said.replace(name, " ")
    return set(re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?(?:e-\d+)?", said))


def test_the_text_has_no_number_that_the_files_do_not_have(out: Path) -> None:
    """The files were compared with the report above; the text has their numbers, rounded."""
    known = set()
    for file in out.glob("*.csv"):
        for row in rows(out, file.name):
            for column, value in row.items():
                if re.fullmatch(r"\d+", value):
                    known.add(f"{int(value):,}")
                elif re.search(r"share|low|high", column):
                    known.add(f"{100 * float(value or 0):.1f}")
                elif column == "p_value" and value:
                    known.add(f"{float(value):.2g}".replace("e-0", "e-"))
                else:
                    known |= numbers(value)
    # What stands above T2 is compared in other tests: the file, the newest log and the pulses.
    said = text(out)
    found = numbers(said[said.index("\n## T2.") :])
    level = f"{0.05 / 4:.2g}"
    # Not in a file: the confidence of the intervals, the level of 5% and what is left of it for
    # each comparison of T6, and how many questions both editions ask.
    assert found - known <= {"95", "5", level, "74"}
    assert f"a level of 5% shared by the 4 of this table is {level} for each." in said


# --------------------------------------------------------------------------
# What the text says
# --------------------------------------------------------------------------


def test_the_text_shows_the_rows_of_the_files(out: Path) -> None:
    said = text(out)
    guide = cells(section(said, "### Questions of the guide, edition `pilot`"))
    assert [row[0] for row in guide] == [
        row["name"].replace("|", "\\|")
        for row in rows(out, "t3-outcomes.csv")
        if row["part"] == "guide"
    ]
    by_name = {row[0]: row[1:] for row in guide}
    assert by_name["Beta\\|2"] == [
        "1,200 of 1,200", "1,137", "60", "1", "2", "5.0% (3.9 to 6.4%)"
    ]  # fmt: skip
    assert by_name["Alpha 1 at its default effort (Minimal)"] == [
        "1,000 of 1,200", "982", "18", "0", "0", "not finished"
    ]  # fmt: skip
    subjects = section(said, "## T4.")
    guide = cells(section(subjects, "### Questions of the guide, edition `pilot`"))
    assert guide[-1] == [
        "2 finished runs without a wrong answer, each", *["0 of 200: 0.0% (0.0 to 1.9%)"] * 6
    ]  # fmt: skip
    by_name = {row[0]: row[1:] for row in guide}
    assert by_name["Beta\\|2"][1] == "60 of 200: 30.0% (24.1 to 36.7%) **warning**"
    assert by_name[f"{GAMMA} at High effort"][:3] == [
        "1 of 200: 0.5% (0.1 to 2.8%)", "1 of 105, not finished", "\u2013"
    ]  # fmt: skip
    assert "The 2 runs of the last line: Alpha 1 at High effort; Delta 4." in subjects
    # A run without a wrong answer that is the only one has a line of its own.
    [row] = cells(section(subjects, "### Geometry, edition `geometry-2026-12`"))
    assert row == ["Delta 4", *["0 of 180: 0.0% (0.0 to 2.1%)"] * 2]
    efforts = cells(section(said, "## T6."))
    assert efforts[0] == [
        "Questions of the guide",
        "Alpha 1",
        "High effort: 0 wrong and 0 unreadable of 1,200; 3,200 tokens",
        "Default effort (Minimal): 18 wrong and 0 unreadable of 1,000; 2,000 tokens",
        "1,000",
        "0",
        "18",
        "7.6e-6",
    ]
    [_, delta] = cells(section(said, "## T7."))
    assert delta[0] == "Delta 4" and delta[1:3] == delta[3:]
    assert "The first edition asks 74 questions of the second edition too." in said


def test_every_part_says_what_its_warning_rule_gave(out: Path, data: Any) -> None:
    said = text(out)
    outcomes_of, twice = section(said, "## T3."), section(said, "## T5.")
    lines = re.findall(r"^Warnings: .*$", outcomes_of + twice, re.MULTILINE)
    one = "The rule was applied to"
    pairs = [part["tested_pairs"] for part in parts_of(data).values()]
    assert lines == [
        f"Warnings: 1. {one} {pairs[0]} results of one run in one subject. Beta|2 in Algebra: 60 "
        "of 200 wrong.",
        *(f"Warnings: 0. {one} {count} results of one run in one subject." for count in pairs[1:]),
        f"Warnings: 1. {one} 3 finished runs. Beta|2: 69 of 120 wrong with the picture.",
        f"Warnings: 0. {one} 1 finished run.",
        f"Warnings: 0. {one} 1 finished run.",
    ]


def test_a_warning_about_the_students_answer_says_what_it_counts(data: Any, tmp_path: Path) -> None:
    found = json.loads(json.dumps(data))
    warning = {"model": DELTA, "effort": "", "took": 90, "known": 600}
    found["suggestion"]["warnings"] = [warning]
    said = section(text(made(tmp_path, found)), "### Wrong-suggestion test")
    assert "Delta 4: 90 of 600 with the student's answer." in said


def test_the_head_names_the_file_and_the_newest_log(out: Path, data: Any) -> None:
    digest = hashlib.sha256((out.parent / "report.json").read_bytes()).hexdigest()
    head = text(out).split("\n## ")[0]
    assert f"from a `report.json`. The SHA-256 digest of that file is `{digest}`." in head
    # The newest log is one of the wrong-suggestion test, which `latest_run` does not count.
    assert data["latest_run"].startswith("2027-01-05")
    assert "The newest log behind these tables was started on 2027-01-12 at 10:30 UTC." in head


def test_a_newer_log_with_questions_of_readers_is_behind_no_table(tmp_path: Path) -> None:
    """The report holds these questions, and no table does."""
    logs = tmp_path / "logs"
    dated(logs, ask(logs, "steady", limit=3), "2026-12-01T09:00:00", model=DELTA)
    batch = readers.write_batch(tmp_path / "taken", readers.FIRST)
    before = {*logs.iterdir()}
    readers.ask(logs, str(batch), "mockllm/simulated-steady", {})
    later = [log.name for log in {*logs.iterdir()} - before]
    dated(logs, later, "2026-12-05T09:00:00", model=DELTA)
    options = ["--edition", "demo", "--readers", str(batch)]
    assert main(["report", str(logs), "--out", str(tmp_path), *options]) == 0
    data = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert data["readers"]["runs"][0]["answered"] == 5
    said = text(made(tmp_path, data))
    assert "- The newest log behind these tables was started on 2026-12-01 at 09:00 UTC." in said
    assert "though the report holds it: 5 questions that readers sent in." in said


def test_a_report_with_a_day_is_named_by_it(data: Any, tmp_path: Path) -> None:
    out = made(tmp_path, data | {"about": {"day": "2027-01-13", "name": "A guide"}})
    assert "from a `report.json` of the version of 2027-01-13. The SHA-256" in text(out)


def test_a_report_of_the_logs_up_to_a_day_says_so(data: Any, out: Path, tmp_path: Path) -> None:
    said = text(made(tmp_path, {**data, "until": "2026-12-24"}))
    assert (
        "\n\n- Only the logs that were begun by the end of 2026-12-24 (UTC) count, with every "
        "answer in them.\n- The newest log behind these tables was started on " in said
    )
    assert "Only the logs" not in text(out)


def test_what_no_table_holds_is_named(data: Any, out: Path, tmp_path: Path) -> None:
    assert "In no table" not in text(out)
    found = made(tmp_path, data | {"readers": {"questions": [{}, {}, {}]}, "courses": [{}]})
    assert text(found).splitlines()[-1] == (
        "In no table, though the report holds it: 3 questions that readers sent in and 1 course "
        "sent in by teachers and others."
    )


# --------------------------------------------------------------------------
# Other reports
# --------------------------------------------------------------------------


def test_a_set_with_few_questions_has_counts_and_no_share(tmp_path: Path) -> None:
    demo = [asked(DELTA, outcomes(120, wrong=(1,)), "demo"), asked(BETA, outcomes(120), "demo"),
            asked(ALPHA, outcomes(120), "demo")]  # fmt: skip
    out = made(tmp_path, published(demo, {}, edition="demo"))
    for name in ("t3-outcomes.csv", "t4-wrong-by-subject.csv"):
        for row in rows(out, name):
            assert row["finished"] == "yes" and [row[f"wrong_{key}"] for key in SHARES] == [""] * 3
    said = text(out)
    assert "%" not in "".join(cell for row in cells(section(said, "## T3.")) for cell in row)
    assert cells(section(said, "## T4."))[-1][1] == "0 of 20"
    assert "Warnings: 0. The rule was applied to 0 results of one run in one subject." in said


def test_a_report_with_the_guide_alone_says_what_it_does_not_have(tmp_path: Path) -> None:
    out = made(tmp_path, published([asked(DELTA, outcomes(1200))], {}))
    said = text(out)
    assert "This report has none of the three tests." in section(said, "## T5.")
    assert "No model of this report has runs at two efforts." in section(said, "## T6.")
    assert "This report has no second edition." in section(said, "## T7.")
    assert "### The tests, on the edition of the guide" not in said
    assert "In a test with pictures" not in said
    for name in ("t1-tests", "t5-picture-and-words", "t5-students-answer", "t6-two-efforts",
                 "t7-two-editions"):  # fmt: skip
        # The file is there with its columns, so that no older one is taken for it.
        assert rows(out, f"{name}.csv") == []
        assert (out / f"{name}.csv").read_text(encoding="utf-8").count("\n") == 1


def test_an_earlier_report_is_compared_as_far_as_its_counts_allow(
    data: Any, tmp_path: Path
) -> None:
    earlier = json.loads(json.dumps(data))
    for part in (*parts_of(earlier).values(), earlier["pictures"], earlier["graphs"]):
        del part["effort_pairs"]
    for part in ("pictures", "graphs"):
        for run in earlier[part]["models"]:
            del run["two_ways"]
    (tmp_path / "earlier").mkdir()
    now, then = made(tmp_path, data), made(tmp_path / "earlier", earlier)
    for name, keys in (
        ("t5-picture-and-words.csv", ("wrong_only_with_picture", "wrong_only_in_words")),
        ("t6-two-efforts.csv", ("wrong_only_first", "wrong_only_second")),
    ):
        left_out = []
        for one, other in zip(rows(now, name), rows(then, name), strict=True):
            if other[keys[0]]:
                assert one == other
            else:
                assert not other[keys[1]] and not other["p_value"]
                left_out.append((one["part"], one["name"]))
        # Where both have wrong answers, only the newer report can say which are the same.
        assert (
            left_out
            == {
                "t5-picture-and-words.csv": [
                    ("pictures", "Alpha 1 at its default effort (Minimal)"),
                    # Not all its questions have both answers, so nothing follows.
                    ("graphs", "Beta|2"),
                ],
                "t6-two-efforts.csv": [
                    ("guide", GAMMA),
                    ("harder", "Alpha 1"),
                    ("pictures", "Alpha 1"),
                ],
            }[name]
        )
    efforts = cells(section(text(then), "## T6."))
    assert efforts[1][4:] == [NOT_IN_REPORT] * 3 + ["\u2013"]
    assert efforts[0] == cells(section(text(now), "## T6."))[0]
    # One comparison is left, so there is no level to share.
    assert "shared by" not in text(then)


def test_one_effort_that_is_named_in_two_ways_is_no_pair(tmp_path: Path) -> None:
    """A run at the effort that is the default of the model beside one that names no effort."""
    named = asked(ALPHA, outcomes(1200, wrong=(1,)), effort="minimal", day=2)
    data = published([asked(ALPHA, outcomes(1200)), named], {})
    assert len(data["effort_pairs"]) == 1
    out = made(tmp_path, data)
    assert rows(out, "t6-two-efforts.csv") == []


def simulated(data: Any) -> Any:
    data["simulated"] = "some"
    return data


def drawn_by_a_simulated_model(data: Any) -> Any:
    """Return a report as an earlier version wrote it: it did not look at this test."""
    data["pictures"]["models"][0]["simulated"] = True
    return data


def of_another_format(data: Any) -> Any:
    data["format"] = 3
    return data


def without_efforts(data: Any) -> Any:
    del data["efforts"]
    return data


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (simulated, "simulated models answered in it, and their answers are no results."),
        (drawn_by_a_simulated_model, "simulated models answered in it"),
        (of_another_format, "its format is 3, and this program reads format 2."),
        (without_efforts, "it lacks something that this program writes into a report ('efforts')."),
        (lambda data: [data], "it is not the report.json of a guide."),
        (lambda data: {"models": []}, "it is not the report.json of a guide."),
        (lambda data: "no JSON", "it is not the report.json of a guide."),
    ],
)
def test_a_file_that_gives_no_tables_is_refused(
    change: Callable[[Any], Any],
    why: str,
    data: Any,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    file = write(tmp_path, change(json.loads(json.dumps(data))))
    capsys.readouterr()
    assert main(["tables", str(file), "--out", str(tmp_path / "tables")]) == 1
    said = capsys.readouterr()
    assert not said.out and said.err.startswith(f"No tables from {file}: ") and why in said.err
    assert not (tmp_path / "tables").exists()


def test_a_missing_file_is_named(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = tmp_path / "none.json"
    assert main(["tables", str(file), "--out", str(tmp_path / "tables")]) == 1
    assert capsys.readouterr().err == f"No tables from {file}: No such file or directory.\n"


@NOT_AS_ROOT
def test_a_place_that_cannot_be_written_to_is_named(
    data: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file, closed = write(tmp_path, data), tmp_path / "closed"
    closed.mkdir(mode=0o555)
    capsys.readouterr()
    for out, why in ((closed / "tables", "Permission denied"), (file, "File exists")):
        assert main(["tables", str(file), "--out", str(out)]) == 2
        said = capsys.readouterr()
        assert said.err == f"{out} cannot be used: {why}. Give another file or folder.\n"
        assert not said.out
    assert not [*closed.iterdir()] and json.loads(file.read_text(encoding="utf-8")) == data


# --------------------------------------------------------------------------
# What the program knows of its editions
# --------------------------------------------------------------------------


def test_the_pulse_of_every_packaged_edition_is_the_one_of_the_documents() -> None:
    """A new edition with a salt needs its pulse here, and its documents must name the same."""
    drawn = {
        edition.sha256: edition
        for edition in map(load_edition, packaged_editions())
        if edition.salt
    }
    assert drawn.keys() == PULSES.keys()
    beside = (ROOT / "src/mostlyright/editions/README.md").read_text(encoding="utf-8")
    method = (ROOT / "docs/METHOD.md").read_text(encoding="utf-8")
    for digest, (pulse, when) in PULSES.items():
        assert when.tzinfo is UTC and when < datetime.now(UTC)
        day = f"{when.day} {when:%B %Y, %H:%M} UTC"
        for document in (beside, method):
            words = " ".join(document.split())
            place = words.index(f"`{drawn[digest].name}` is the output value of pulse {pulse} ")
            sentence = words[place : place + 400]
            assert day in sentence and f"/chain/2/pulse/{pulse}>" in sentence
