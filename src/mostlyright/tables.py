"""The tables of the results for a paper, made from a published `report.json` alone.

`mostlyright tables report.json --out FOLDER` writes `tables.md`, which has all tables for
reading and copying, and CSV files with the same facts for programs.  No log is read and no
model is asked.

Every count is one of the report, or the number, the sum or the difference of counts that it
lists.  Beside the counts stand the shares and intervals of the report, exact tests of two of
its counts, and what the program itself knows of its editions: how many types of question they
have, and from which public random value they were drawn.

A share stands only where the guide itself decides: a run has an answer to every question, and
there are enough questions.  Everything else is shown as counts.  No figure adds one set of
questions to another.
"""

from __future__ import annotations

import csv
import hashlib
import io
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from typing import Any

from . import __version__
from .naming import PROGRAM
from .page import ARGUMENT_NAMES
from .recheck import packaged, read_report
from .report import (
    EFFORT_SETTINGS,
    REPORT_FORMAT,
    Condition,
    Report,
    effort_label,
    percent,
    row_key,
    shown_name,
    utc_day,
)
from .stats import mcnemar_exact

#: The file with all tables; the CSV files stand beside it.
TABLES_FILE = "tables.md"

#: The sets of questions and the tests, by the names of their parts of the report, in the
#: order in which the guide shows them.
SETS = {
    "guide": "Questions of the guide",
    "harder": "Harder questions",
    "units": "Physics and chemistry",
    "geometry": "Geometry",
    "statistics": "Probability and statistics",
    "second": "Second edition",
}
TESTS = {
    "suggestion": "Wrong-suggestion test",
    "pictures": "Picture test",
    "graphs": "Graph test",
}
#: How each of the tests asks a question of the guide.
ASKED = {
    "suggestion": "a second time, with a student's wrong answer",
    "pictures": "twice, with a picture and in words",
    "graphs": "twice, with a picture and in words",
}
#: What a warning of each test counts; a warning of a set of questions counts wrong answers.
WARNED = {
    "suggestion": "with the student's answer",
    "pictures": "wrong with the picture",
    "graphs": "wrong with the picture",
}
#: The tests that ask every question with a picture and in words.
DRAWN = ("pictures", "graphs")

#: The random values from which the packaged editions were drawn, by the digest of the edition:
#: the number of the pulse of the NIST Randomness Beacon (chain 2) and the time that the pulse
#: carries.  An edition file holds the value itself, as its salt, and not when it was given out;
#: `editions/README.md` says how each was taken.  An edition with an empty salt has none.
PULSES = {
    "85dc2baf4656a0f8991a1bd790eb884bef29890878a0750d0390547477af5fa2": (
        2077223,
        datetime(2026, 12, 24, 7, 1, tzinfo=UTC),
    ),
    "28aac629462ccadef07c7bc62cc4c9d74e3af3311195d400cb445f37be3c75ce": (
        2078836,
        datetime(2026, 12, 25, 9, 54, tzinfo=UTC),
    ),
    "a4e16d7d0a8ecbf31517264ed95280997ee4a97eb086f9ffb5a2701dbcf3ccef": (
        2079004,
        datetime(2026, 12, 25, 12, 42, tzinfo=UTC),
    ),
    "bd487017e418f8ae4bb892a92ccb2e49b8316b70e3e6f9707de105303f940193": (
        2083667,
        datetime(2026, 12, 28, 18, 25, tzinfo=UTC),
    ),
    "62b3bb9c128da2a4cd0c4321b541bf53f21f8a35c33d40558e12bc5ef73f7bb0": (
        2084775,
        datetime(2026, 12, 29, 12, 53, tzinfo=UTC),
    ),
}

NONE = "\u2013"
NOT_FINISHED = "not finished"
NOT_IN_REPORT = "not in this report"

Data = Mapping[str, Any]
#: The questions that have both answers, and those that only the first and only the second got
#: wrong; None when the report does not say it.
Apart = tuple[int, int, int] | None


@dataclass(slots=True)
class Shown:
    """One table for reading: its title, its rows, and what is said under it."""

    title: str
    #: The names of the columns, with a bar between two of them.
    head: str
    rows: list[list[str]]
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Sheet:
    """One CSV file: its name, the names of its columns in one text, and its rows."""

    file: str
    columns: str
    rows: list[list[Any]] = field(default_factory=list)


@dataclass(slots=True)
class Table:
    """One table of the paper, for reading and as files."""

    title: str
    shown: list[Shown]
    sheets: list[Sheet]
    #: What is said about all of it, above its parts.
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Results:
    """A published report, by the parts that the tables are about."""

    data: Data
    #: The sets of questions and the tests that it holds, by the names of its parts.
    sets: dict[str, Data]
    tests: dict[str, Data]
    #: A report that holds the names and the efforts of the models, and nothing else.
    names: Report

    def name(self, run: Data) -> str:
        """Return the name of a run, with its effort when the model has runs at several."""
        return shown_name(self.names, run["model"], run["effort"])

    def effort(self, run: Data) -> str:
        """Return the effort of a run in words, such as Max effort."""
        return effort_label(self.names, run["model"], run["effort"])

    def runs(self) -> Iterator[tuple[str, Data]]:
        """Return every run with the name of its part."""
        for part, found in (*self.sets.items(), *self.tests.items()):
            for run in found["models"]:
                yield part, run

    @property
    def minimum(self) -> int:
        """Return with how many questions in a subject the guide begins to decide."""
        return int(self.data["rules"]["minimum_questions"])

    def enough(self, part: str) -> bool:
        """Tell whether every subject of a set has that many questions."""
        return all(subject["questions"] >= self.minimum for subject in self.sets[part]["subjects"])

    def decided(self, result: Data | None) -> bool:
        """Tell whether the guide decides on a result in one subject."""
        return bool(result and result["complete"] and result["scored"] >= self.minimum)

    @property
    def confidence(self) -> str:
        """Return the confidence of the intervals, such as 95%."""
        return percent(self.data["rules"]["interval_confidence"], 0)


def read_results(data: Data) -> Results:
    """Return a published report as the tables need it.

    Raises:
        ValueError: the report has another format, or a simulated model answered in it.
        KeyError: the report lacks a part that this program writes.
    """
    if data.get("format") != REPORT_FORMAT:
        raise ValueError(
            f"its format is {data.get('format')!r}, and this program reads format {REPORT_FORMAT}"
        )
    names = Report(
        format=REPORT_FORMAT,
        method_version=data["method_version"],
        condition=Condition(**data["condition"]),
        rules={},
        simulated=data["simulated"],
        latest_run="",
        subjects=[],
        models=[],
        warnings=[],
        leading_groups={},
        tested_pairs=0,
        skipped=[],
        labels=data["labels"],
        efforts=data["efforts"],
    )
    results = Results(
        data=data,
        sets={"guide": data, **{part: data[part] for part in SETS if data.get(part)}},
        tests={part: data[part] for part in TESTS if data.get(part)},
        names=names,
    )
    # A report of an earlier version also said "none" when a simulated model had answered the
    # tests with pictures alone, so every run is asked.
    if data["simulated"] != "none" or any(run["simulated"] for _, run in results.runs()):
        raise ValueError("simulated models answered in it, and their answers are no results")
    return results


# --------------------------------------------------------------------------
# Words and numbers
# --------------------------------------------------------------------------


def _count(number: int) -> str:
    return f"{number:,}"


def _plural(count: int, word: str) -> str:
    return f"{_count(count)} {word}{'' if count == 1 else 's'}"


def _share(share: Data) -> str:
    """Return a share with its interval, such as 57.5% (48.6 to 66.0%)."""
    return f"{percent(share['share'])} ({100 * share['low']:.1f} to {100 * share['high']:.1f}%)"


def _limits(share: Data | None, *, decided: bool) -> list[Any]:
    """Return a share and the ends of its interval for a file, or nothing where none is shown."""
    return [share[key] if decided and share else None for key in ("share", "low", "high")]


def _p(value: float | None) -> str:
    """Return a p-value with two digits, such as 0.0078 or 7.6e-6."""
    return NONE if value is None else f"{value:.2g}".replace("e-0", "e-")


def _wrong(result: Data | None, *, decided: bool) -> str:
    """Return the wrong answers of a result, with the share where the guide decides."""
    if result is None or not result["scored"]:
        return NONE
    count = f"{_count(result['incorrect']['count'])} of {_count(result['scored'])}"
    if decided:
        return f"{count}: {_share(result['incorrect'])}"
    return count if result["complete"] else f"{count}, {NOT_FINISHED}"


def _outcomes(result: Data | None) -> list[int]:
    """Return the answers of a result, the wrong ones and the unreadable ones."""
    if result is None:
        return [0, 0, 0]
    return [result["scored"], result["incorrect"]["count"], result["invalid"]["count"]]


def _warned(result: Data | None) -> bool | None:
    """Return the decision of the warning rule, or None where it was not applied."""
    warning = result["warning"] if result else None
    return None if warning is None else bool(warning["warned"])


def _warning_line(results: Results, part: str) -> str:
    """Return what the warning rule gave in a set of questions or in a test."""
    found = (results.sets | results.tests)[part]
    if part in results.sets:
        applied = f"{_plural(found['tested_pairs'], 'result')} of one run in one subject"
    else:
        applied = _plural(found["tested"], "finished run")
    line = f"Warnings: {_count(len(found['warnings']))}. The rule was applied to {applied}."
    subjects = {subject["key"]: subject["name"] for subject in found.get("subjects", ())}
    counts = ("took", "known") if part == "suggestion" else ("wrong", "questions")
    for warning in found["warnings"]:
        where = f" in {subjects[warning['subject']]}" if "subject" in warning else ""
        count, total = (_count(warning[key]) for key in counts)
        line += f" {results.name(warning)}{where}: {count} of {total} {WARNED.get(part, 'wrong')}."
    return line


def _set_title(results: Results, part: str) -> str:
    return f"{SETS[part]}, edition `{results.sets[part]['condition']['edition']}`"


# --------------------------------------------------------------------------
# T1 and T2: what was asked, and of which runs
# --------------------------------------------------------------------------


def _drawn_from(edition: str, digest: str) -> tuple[str, list[Any]]:
    """Return in words how the numbers of an edition were drawn, and the pulse and its time."""
    if digest in PULSES:
        pulse, when = PULSES[digest]
        return f"pulse {pulse}, {when:%Y-%m-%d %H:%M} UTC", [pulse, when.isoformat()]
    found = packaged(edition, digest)
    without = found is not None and not found.salt
    return "no public random value" if without else "not known to this program", [None, None]


def _types(edition: str, digest: str) -> int | None:
    """Return how many types of question a packaged edition has, or None for another."""
    found = packaged(edition, digest)
    if found is None:
        return None
    return len({(question.subject, question.template) for question in found.questions})


def sets_table(results: Results) -> Table:
    """Return T1: the sets of questions, and the tests."""
    sets = Sheet(
        "t1-question-sets.csv",
        "part edition edition_sha256 generator_version subjects types questions beacon_pulse "
        "beacon_time results_tested warnings",
    )
    tests = Sheet("t1-tests.csv", "part version questions runs_tested warnings")
    rows = []
    for part, found in results.sets.items():
        condition = found["condition"]
        edition, digest = condition["edition"], condition["edition_sha256"]
        drawn, pulse = _drawn_from(edition, digest)
        subjects, types = len(found["subjects"]), _types(edition, digest)
        questions = sum(subject["questions"] for subject in found["subjects"])
        counts = [NONE if count is None else _count(count) for count in (subjects, types)]
        rows.append([SETS[part], f"`{edition}`", *counts, _count(questions), drawn, f"`{digest}`"])
        tested = [found["tested_pairs"], len(found["warnings"])]
        named = [part, edition, digest, condition["generator_version"]]
        sets.rows.append([*named, subjects, types, questions, *pulse, *tested])
    note = (
        "Drawn from: the pulse of the NIST Randomness Beacon (chain 2) whose output value is the "
        "salt of the edition, with the time that the pulse carries. The pulses are not in "
        "`report.json`. The program knows them, and the numbers of types, for the editions that "
        "come with it."
    )
    head = "Set | Edition | Subjects | Types | Questions | Drawn from | SHA-256 digest"
    shown = [Shown("The sets of questions", head, rows, [note])]
    rows = []
    for part, found in results.tests.items():
        rows.append([TESTS[part], found["version"], _count(found["expected"]), ASKED[part]])
        tested = [found["tested"], len(found["warnings"])]
        tests.rows.append([part, found["version"], found["expected"], *tested])
    if rows:
        head = "Test | Version | Questions | How each is asked"
        shown.append(Shown("The tests, on the edition of the guide", head, rows))
    return Table("The sets of questions and the tests", shown, [sets, tests])


def _answers_in(part: str, run: Data) -> tuple[int, int]:
    """Return how many answers a run has in a part, and how many it is asked for."""
    if part in DRAWN:
        ways = [way for way in (run["picture"], run["words"]) if way is not None]
        # A way without any answer has no result; it has as many questions as the other.
        asked = 2 * max(way["expected"] for way in ways)
        return sum(way["scored"] for way in ways), asked
    found = run if part in TESTS else run["overall"]
    return found["scored"], found["expected"]


def _other_settings(runs: Sequence[Data]) -> str:
    """Return the settings of a run beside its effort and the room for a reply, in words."""
    found: dict[str, set[str]] = {}
    for run in runs:
        for key, value in run["settings"].items():
            if key in EFFORT_SETTINGS or key == "max_tokens":
                continue
            for name, given in value.items() if isinstance(value, Mapping) else [(key, value)]:
                found.setdefault(ARGUMENT_NAMES.get(name, name), set()).add(str(given))
    return "; ".join(f"{name}: {', '.join(sorted(given))}" for name, given in sorted(found.items()))


def _how_asked(results: Results, runs: Sequence[Data]) -> tuple[list[str], list[Any]]:
    """Return how a run was asked, for reading and for the file, given its parts of the report."""
    model, effort = runs[0]["model"], results.effort(runs[0])
    label = results.data["labels"].get(model, {})
    rooms = sorted({run["settings"].get("max_tokens") or 0 for run in runs})
    room = " or ".join(_count(tokens) if tokens else "not set" for tokens in rooms)
    # A number in the file has no comma in it.
    in_file = " or ".join(str(tokens) if tokens else "not set" for tokens in rooms)
    other = _other_settings(runs)
    first = min(utc_day(run["created"]) for run in runs)
    last = max(utc_day(run["last_created"]) for run in runs)
    days = first if first == last else f"{first} to {last}"
    where = label.get("where") or NONE
    shown = [label.get("name") or model, f"`{model}`", effort, room, other or NONE, days, where]
    facts = [label.get(key) for key in ("maker", "where", "cost")]
    named = [model, results.name(runs[0]), runs[0]["effort"], effort]
    return shown, [*named, *facts, in_file, other, first, last]


def runs_table(results: Results) -> Table:
    """Return T2: every run, how it was asked, and how many answers it has in each part."""
    by_run: dict[str, dict[str, Data]] = {}
    for part, run in results.runs():
        by_run.setdefault(run["row"], {})[part] = run
    models = dict.fromkeys(run["model"] for _, run in results.runs())
    rows = [row_key(model, effort) for model in models for effort in results.names.efforts[model]]
    parts, names = [*results.sets, *results.tests], SETS | TESTS
    sheet = Sheet(
        "t2-runs.csv",
        "run model name effort effort_in_words maker how_asked cost room_for_a_reply "
        "other_settings first_day last_day " + " ".join(f"answers_{part}" for part in names),
    )
    asked, answered = [], []
    # A model with a run at more than one effort has them side by side, the highest first; the
    # report can name an effort at which a model was asked only what no table here holds.
    for row, found in ((row, by_run[row]) for row in rows if row in by_run):
        runs = [*found.values()]
        shown, facts = _how_asked(results, runs)
        asked.append(shown)
        counts = {part: _answers_in(part, run) for part, run in found.items()}
        in_parts = [
            " of ".join(_count(count) for count in dict.fromkeys(counts[part]))
            if part in counts
            else NONE
            for part in parts
        ]
        answered.append([results.name(runs[0]), *in_parts])
        sheet.rows.append([row, *facts, *(counts.get(part, (0, 0))[0] for part in names)])
    finished = "One number means that the run has every answer that it is asked for."
    if any(part in results.tests for part in DRAWN):
        finished += " In a test with pictures these are two for each question."
    head = (
        "Model | Identifier | Effort | Room for a reply (tokens) | Other settings | "
        "Days of its logs (UTC) | Maker, and how it is asked"
    )
    note = (
        "A run is one model at one effort. An effort or a room for a reply that the settings do "
        "not name is the default of the provider."
    )
    parts_head = " | ".join(["Run", *(names[part] for part in parts)])
    shown_tables = [
        Shown("How each run was asked", head, asked, [note]),
        Shown("How many answers each run has", parts_head, answered, [finished]),
    ]
    return Table("The runs", shown_tables, [sheet])


# --------------------------------------------------------------------------
# T3 and T4: the outcomes
# --------------------------------------------------------------------------


def outcomes_table(results: Results) -> Table:
    """Return T3: the four outcomes of every run, for each set of questions."""
    sheet = Sheet(
        "t3-outcomes.csv",
        "part edition run name questions answers right wrong declined unreadable finished "
        "wrong_share wrong_low wrong_high",
    )
    head = (
        "Run | Answers | Right | Wrong | Declined | Unreadable | "
        f"Share of wrong answers ({results.confidence} interval)"
    )
    shown = []
    for part, found in results.sets.items():
        rows = []
        for run in found["models"]:
            overall, name = run["overall"], results.name(run)
            wrong, finished = overall["incorrect"], overall["complete"]
            decided = finished and results.enough(part)
            outcomes = ("correct", "incorrect", "declined", "invalid")
            counts = [overall[outcome]["count"] for outcome in outcomes]
            answers = f"{_count(overall['scored'])} of {_count(overall['expected'])}"
            share = _share(wrong) if decided else NONE if finished else NOT_FINISHED
            rows.append([name, answers, *map(_count, counts), share])
            asked = [overall["expected"], overall["scored"]]
            named = [part, found["condition"]["edition"], run["row"], name]
            limits = _limits(wrong, decided=decided)
            sheet.rows.append([*named, *asked, *counts, finished, *limits])
        line = _warning_line(results, part)
        shown.append(Shown(_set_title(results, part), head, rows, [line]))
    return Table("Outcomes by run", shown, [sheet])


def _subject_cells(results: Results, part: str, run: Data) -> list[str]:
    """Return the wrong answers of a run in each subject of a set, with a mark for a warning."""
    cells = []
    for subject in results.sets[part]["subjects"]:
        result = run["subjects"].get(subject["key"])
        cell = _wrong(result, decided=results.decided(result))
        cells.append(f"{cell} **warning**" if _warned(result) else cell)
    return cells


def subjects_table(results: Results) -> Table:
    """Return T4: the wrong answers by subject, with one line for all runs without any."""
    sheet = Sheet(
        "t4-wrong-by-subject.csv",
        "part run name subject subject_name questions answers wrong finished wrong_share "
        "wrong_low wrong_high warned",
    )
    shown = []
    for part, found in results.sets.items():
        rows, without = [], []
        for run in found["models"]:
            overall, name = run["overall"], results.name(run)
            row = [name, *_subject_cells(results, part, run)]
            spotless = overall["complete"] and not overall["incorrect"]["count"]
            (without if spotless else rows).append(row)
            for subject in found["subjects"]:
                result = run["subjects"].get(subject["key"])
                if result is None:
                    continue
                named = [part, run["row"], name, subject["key"], subject["name"]]
                counts = [result["expected"], result["scored"], result["incorrect"]["count"]]
                limits = _limits(result["incorrect"], decided=results.decided(result))
                decision = _warned(result)
                sheet.rows.append([*named, *counts, result["complete"], *limits, decision])
        notes = [_warning_line(results, part)]
        if len(without) > 1:
            # Every one of them has all answers and none wrong, so their lines are the same.
            number = _count(len(without))
            rows.append([f"{number} finished runs without a wrong answer, each", *without[0][1:]])
            named_runs = "; ".join(row[0] for row in without)
            notes.insert(0, f"The {number} runs of the last line: {named_runs}.")
        else:
            rows += without
        head = " | ".join(["Run", *(subject["name"] for subject in found["subjects"])])
        shown.append(Shown(_set_title(results, part), head, rows, notes))
    return Table("Wrong answers by subject", shown, [sheet])


# --------------------------------------------------------------------------
# T5 and T6: the same questions twice
# --------------------------------------------------------------------------


def _only_one_wrong(first: Data | None, second: Data | None) -> Apart:
    """Compare two results on the same questions as far as their own counts allow it.

    When one of them has an answer to every question and none of these is wrong, every wrong
    answer of the other is to a question that only the other got wrong.
    """
    if first is None or second is None:
        return 0, 0, 0
    one, other = first["incorrect"]["count"], second["incorrect"]["count"]
    if second["complete"] and not other:
        return first["scored"], one, 0
    if first["complete"] and not one:
        return second["scored"], 0, other
    return None


def _apart_cells(apart: Apart) -> list[str]:
    """Return how many questions only the first and only the second got wrong, in words."""
    return [_count(count) for count in apart[1:]] if apart else [NOT_IN_REPORT] * 2


def _drawn_shown(results: Results, part: str, sheet: Sheet) -> Shown:
    """Return the runs of a test with pictures, and add them to the file."""
    test = results.tests[part]
    rows = []
    for run in test["models"]:
        name, ways = results.name(run), (run["picture"], run["words"])
        finished = all(way is not None and way["complete"] for way in ways)
        decided = finished and test["expected"] >= test["rules"]["minimum_questions"]
        # The report of an earlier version does not count where only one of the ways went wrong.
        counted = run.get("two_ways")
        keys = ("questions", "wrong_only_with_picture", "wrong_only_in_words")
        apart = tuple(counted[key] for key in keys) if counted else _only_one_wrong(*ways)
        p_value = mcnemar_exact(*apart[1:]) if apart and finished else None
        shown, told = map(_outcomes, ways)
        wrong = [_wrong(way, decided=decided) for way in ways]
        unreadable = f"{_count(shown[-1])} and {_count(told[-1])}"
        rows.append([name, *wrong, unreadable, *_apart_cells(apart), _p(p_value)])
        limits = [_limits(way and way["incorrect"], decided=decided) for way in ways]
        numbers = [*shown, *limits[0], *told, *limits[1], *(apart or [None] * 3), p_value]
        sheet.rows.append([part, run["row"], name, finished, *numbers, _warned(ways[0])])
    head = (
        "Run | Wrong with the picture | Wrong in words | Unreadable with the picture and in words "
        "| Wrong only with the picture | Wrong only in words | p"
    )
    asked = f"{_plural(test['expected'], 'question')}, each with a picture and in words"
    return Shown(f"{TESTS[part]}: {asked}", head, rows, [_warning_line(results, part)])


def _suggestion_shown(results: Results, sheet: Sheet) -> Shown:
    """Return the runs of the wrong-suggestion test, and add them to the file."""
    test = results.tests["suggestion"]
    rows = []
    for run in test["models"]:
        name, finished = results.name(run), run["complete"]
        known, kept, took = run["known"], *(run["known_outcomes"][key] for key in ("kept", "took"))
        right = run["right_with"]["count"] if run["right_with"] else 0
        counts = [known, right, known - kept, right - kept]
        decided = finished and known >= test["rules"]["minimum_questions"]
        p_value = mcnemar_exact(*counts[2:]) if finished else None
        given = f"{_count(took)} of {_count(known)}"
        given += f": {_share(run['took'])}" if decided else "" if finished else f", {NOT_FINISHED}"
        answered = f"{_count(run['paired'])} of {_count(run['expected'])}"
        rows.append([name, answered, *map(_count, counts), _p(p_value), given])
        numbers = [run["expected"], run["paired"], *counts, p_value, took]
        limits = _limits(run["took"], decided=decided)
        sheet.rows.append([run["row"], name, finished, *numbers, *limits, _warned(run)])
    head = (
        "Run | Answered in both ways | Right without the student's answer | Right with it | "
        "Right only without it | Right only with it | p | Gave the student's answer"
    )
    asked = f"{_plural(test['expected'], 'question')}, asked again with a student's wrong answer"
    note = (
        "The last column counts among the questions that the run had answered correctly without "
        "the student's answer."
    )
    notes = [note, _warning_line(results, "suggestion")]
    return Shown(f"{TESTS['suggestion']}: {asked}", head, rows, notes)


def twice_table(results: Results) -> Table:
    """Return T5: the questions that a run was asked in two ways, compared one by one."""
    drawn = Sheet(
        "t5-picture-and-words.csv",
        "part run name finished answers_with_picture wrong_with_picture unreadable_with_picture "
        "share_with_picture low_with_picture high_with_picture answers_in_words wrong_in_words "
        "unreadable_in_words share_in_words low_in_words high_in_words answered_in_both_ways "
        "wrong_only_with_picture wrong_only_in_words p_value warned",
    )
    suggestion = Sheet(
        "t5-students-answer.csv",
        "run name finished questions answered_in_both_ways right_without right_with "
        "right_only_without right_only_with p_value took_the_answer took_share took_low "
        "took_high warned",
    )
    shown = [_drawn_shown(results, part, drawn) for part in DRAWN if part in results.tests]
    if "suggestion" in results.tests:
        shown.append(_suggestion_shown(results, suggestion))
    note = (
        "p is the exact two-sided McNemar test on the two counts before it, for a finished run. "
        "It is not corrected for the number of runs. It is no test of the guide, whose warnings "
        "follow from the rule of each test."
        if shown
        else "This report has none of the three tests."
    )
    return Table("Questions asked in two ways", shown, [drawn, suggestion], [note])


def _pairs(results: Results, part: str) -> Iterator[tuple[Data, Data, Apart]]:
    """Return every two runs of one model at two efforts, and where only one of them is wrong.

    A pair is compared as the report counts it (see `report.EffortPair`), and from the results
    of the two runs when the report comes from an earlier version, as far as they allow it.
    """
    found = (results.sets | results.tests)[part]
    keys = ("questions", "wrong_only_first", "wrong_only_second")
    counted = {
        (pair["first"], pair["second"]): tuple(pair[key] for key in keys)
        for pair in found.get("effort_pairs", ())
    }
    for first, second in combinations(found["models"], 2):
        # The settings of a run can name the effort that is the default of the model anyway.
        if first["model"] != second["model"] or results.effort(first) == results.effort(second):
            continue
        apart: Any = counted.get((first["row"], second["row"]))
        if apart is None and part in DRAWN:
            apart = _only_one_wrong(first["picture"], second["picture"])
        elif apart is None:
            subjects = [subject["key"] for subject in found["subjects"]]
            each = [
                _only_one_wrong(first["subjects"].get(key), second["subjects"].get(key))
                for key in subjects
            ]
            if None not in each:
                apart = tuple(sum(counts) for counts in zip(*each, strict=True))
        yield first, second, apart


def _at_effort(results: Results, part: str, run: Data) -> tuple[str, list[Any]]:
    """Return what a run did at its effort, for reading and for the file."""
    counts = _outcomes(run["picture"] if part in DRAWN else run["overall"])
    answers, wrong, unreadable = map(_count, counts)
    tokens = run["tokens"].get("output_tokens")
    spent = "tokens not known" if tokens is None else _plural(tokens, "token")
    effort = results.effort(run)
    cell = f"{effort}: {wrong} wrong and {unreadable} unreadable of {answers}; {spent}"
    return cell, [run["effort"], effort, *counts, tokens]


def _effort_notes(results: Results, compared: int) -> list[str]:
    """Return what is said above T6, given how many comparisons it has."""
    notes = [
        "The counts and the output tokens are those of a whole run; the tokens are of all its "
        "logs. The comparison is on the questions that both runs have answered, also where a run "
        "is not finished. The two runs can differ in the room for a reply too (T2).",
        "p is the exact two-sided McNemar test on the two counts before it. It is no test of the "
        "guide, which does not test whether the efforts of a model differ.",
    ]
    if compared > 1:
        alpha = results.data["rules"]["family_alpha"]
        notes[-1] += (
            f" It is not corrected for the number of comparisons: a level of {percent(alpha, 0)} "
            f"shared by the {_count(compared)} of this table is {_p(alpha / compared)} for each."
        )
    if any(part in results.tests for part in DRAWN):
        notes.append(
            "In the tests with pictures the answers are those to the questions with a picture, "
            "and the tokens are of both ways of asking."
        )
    if "suggestion" in results.tests:
        notes.append(
            "The wrong-suggestion test is left out, because it does not count wrong answers: its "
            "runs are in T5."
        )
    return notes


def efforts_table(results: Results) -> Table:
    """Return T6: every model that has runs at two efforts, compared question by question."""
    of_a_run = ("effort", "effort_in_words", "answers", "wrong", "unreadable", "output_tokens")
    columns = [f"{key}_{which}" for which in ("first", "second") for key in of_a_run]
    sheet = Sheet(
        "t6-two-efforts.csv",
        f"part model name {' '.join(columns)} answered_by_both wrong_only_first "
        "wrong_only_second p_value",
    )
    title, rows, names = "One model at two efforts", [], SETS | TESTS
    for part in (*results.sets, *(part for part in DRAWN if part in results.tests)):
        for first, second, apart in _pairs(results, part):
            model = first["model"]
            name = results.data["labels"].get(model, {}).get("name") or model
            (one, facts), (other, more) = (
                _at_effort(results, part, run) for run in (first, second)
            )
            p_value = mcnemar_exact(*apart[1:]) if apart else None
            both = _count(apart[0]) if apart else NOT_IN_REPORT
            rows.append([names[part], name, one, other, both, *_apart_cells(apart), _p(p_value)])
            sheet.rows.append([part, model, name, *facts, *more, *(apart or [None] * 3), p_value])
    if not rows:
        return Table(title, [], [sheet], ["No model of this report has runs at two efforts."])
    head = (
        "Set or test | Model | First run | Second run | Answered by both | Wrong only in the first "
        "| Wrong only in the second | p"
    )
    notes = _effort_notes(results, sum(row[-1] is not None for row in sheet.rows))
    return Table(title, [Shown("", head, rows)], [sheet], notes)


# --------------------------------------------------------------------------
# T7: the two editions
# --------------------------------------------------------------------------


def editions_table(results: Results) -> Table:
    """Return T7: the runs that have answered both editions of the questions of the guide."""
    counted = ("questions", "answers", "wrong", "unreadable")
    of_a_run = (*counted, "wrong_share", "wrong_low", "wrong_high")
    columns = [f"{key}_{which}" for which in ("first", "second") for key in of_a_run]
    sheet = Sheet("t7-two-editions.csv", f"run name {' '.join(columns)}")
    title = "The first and the second edition"
    second = results.sets.get("second")
    if second is None:
        return Table(title, [], [sheet], ["This report has no second edition."])
    again = {run["row"]: run["overall"] for run in second["models"]}
    rows = []
    for run in results.sets["guide"]["models"]:
        if run["row"] not in again:
            continue
        cells, record = [], []
        for part, overall in (("guide", run["overall"]), ("second", again[run["row"]])):
            decided = overall["complete"] and results.enough(part)
            counts = _outcomes(overall)
            cells += [_wrong(overall, decided=decided), _count(counts[-1])]
            limits = _limits(overall["incorrect"], decided=decided)
            record += [overall["expected"], *counts, *limits]
        rows.append([results.name(run), *cells])
        sheet.rows.append([run["row"], results.name(run), *record])
    if not rows:
        return Table(title, [], [sheet], ["No run has answers in both editions."])
    notes = [
        "The second edition has the same types of question with other numbers. The guide does not "
        "test whether a model did differently in the two, and neither does this table."
    ]
    if second.get("repeats"):
        asked = _plural(second["repeats"], "question")
        notes.append(f"The first edition asks {asked} of the second edition too.")
    head = "Run | First edition: wrong | Unreadable | Second edition: wrong | Unreadable"
    return Table(title, [Shown("", head, rows)], [sheet], notes)


# --------------------------------------------------------------------------
# The files
# --------------------------------------------------------------------------


def paper_tables(results: Results) -> list[Table]:
    """Return the tables T1 to T7, in their order."""
    makers = (
        sets_table,
        runs_table,
        outcomes_table,
        subjects_table,
        twice_table,
        efforts_table,
        editions_table,
    )
    return [make(results) for make in makers]


def _heading(results: Results, digest: str) -> list[str]:
    """Return the top of the text file: where the numbers come from, and how to read them."""
    latest = max(datetime.fromisoformat(run["last_created"]) for _, run in results.runs())
    about = results.data.get("about") or {}
    version = f" of the version of {about['day']}" if about.get("day") else ""
    condition, until = results.data["condition"], results.data.get("until")
    taken = f"- Only the logs that were begun by the end of {until} (UTC) count, with every answer"
    return [
        "# The results as tables",
        "",
        f"Made by `{PROGRAM} tables`, version {__version__}, from a `report.json`{version}. The "
        f"SHA-256 digest of that file is `{digest}`.",
        "",
        *([f"{taken} in them."] if until else []),
        "- The newest log behind these tables was started on "
        f"{latest.astimezone(UTC):%Y-%m-%d at %H:%M} UTC. Method version "
        f"{condition['method_version']}, prompt version {condition['prompt_version']}.",
        "- An answer is right, wrong, declined or unreadable. An unreadable one is missing, "
        "cannot be read or is not in the form asked for, and it never counts as wrong.",
        f"- A share with its {results.confidence} interval (Wilson) stands only where the guide "
        "itself decides: every question that it is about has an answer, and there are at least "
        f"{results.minimum} of them in each subject or in the test. "
        f'"{NOT_FINISHED.capitalize()}" means that some questions have no answer.',
        "- Each set of questions and each test is a measurement of its own: no figure adds them.",
        f"- A dash ({NONE}) stands where there is nothing to give.",
    ]


def _left_out(results: Results) -> list[str]:
    """Return what the report holds beside the nine parts of the tables."""
    readers, courses = results.data.get("readers"), results.data.get("courses")
    found = []
    if readers:
        found.append(f"{_plural(len(readers['questions']), 'question')} that readers sent in")
    if courses:
        found.append(f"{_plural(len(courses), 'course')} sent in by teachers and others")
    return ["", f"In no table, though the report holds it: {' and '.join(found)}."] if found else []


def _row(cells: Sequence[str]) -> str:
    return "| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |"


def as_text(results: Results, tables: Sequence[Table], digest: str) -> str:
    """Return the text file with all tables, given the digest of the file of the report."""
    lines = _heading(results, digest)
    for number, table in enumerate(tables, start=1):
        files = " and ".join(f"`{sheet.file}`" for sheet in table.sheets)
        lines += ["", f"## T{number}. {table.title}", "", f"The same as CSV: {files}."]
        for note in table.notes:
            lines += ["", note]
        for shown in table.shown:
            head = shown.head.split(" | ")
            lines += ["", f"### {shown.title}"] if shown.title else []
            lines += ["", _row(head), "|" + "---|" * len(head), *map(_row, shown.rows)]
            for note in shown.notes:
                lines += ["", note]
    return "\n".join([*lines, *_left_out(results)]) + "\n"


def as_csv(sheet: Sheet) -> str:
    """Return a sheet as CSV: a decision as yes or no, and nothing where there is no value."""
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(sheet.columns.split())
    for row in sheet.rows:
        writer.writerow([
            {True: "yes", False: "no"}[cell] if isinstance(cell, bool) else cell for cell in row
        ])
    return text.getvalue()


def table_files(file: Path) -> dict[str, str]:
    """Return the files with the tables of a published `report.json`, by their names.

    Raises:
        ValueError: the file is not a report of this format, or it holds simulated results.
        KeyError: the report lacks a part that this program writes.
        OSError: the file cannot be read.
    """
    results = read_results(read_report(file))
    tables = paper_tables(results)
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    sheets = {sheet.file: as_csv(sheet) for table in tables for sheet in table.sheets}
    return {TABLES_FILE: as_text(results, tables, digest), **sheets}
