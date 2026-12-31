"""Judge the replies in logs again, and make a report again from its logs.

A log holds every reply with the verdict that the checker gave on it.  `judge_logs` gives each
reply to the checker once more and compares the two verdicts.  It also compares what a log
holds of a question, its text and its right answer among them, with what the program makes
of the same edition today; for the picture test and the graph test that draws every picture
again.  And it compares the short records of a log, from which a report is made, with the
questions and the verdicts themselves.  `make_report` makes a report again from its logs,
with the settings that its report.json names, and says where the two differ.
`reference_lines` lists the questions in which a wrong right answer of the guide would show.
`ask_the_box` gives the final answers to the answer box of the pages, which reads answers with
a program of its own.

No model is asked.  The checker is the one of this program: a result without a difference
shows that the published verdicts and numbers follow from the published replies by the rules
of the method.  It says nothing about the rules themselves.
"""

from __future__ import annotations

import asyncio
import base64
import gzip
import hashlib
import json
import math
import re
import shutil
import struct
import subprocess
import tempfile
import zlib
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, is_dataclass
from functools import cache
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NamedTuple

from inspect_ai.model import ModelOutput
from inspect_ai.scorer import Target

from . import __version__
from .answers.check import AnswerSpec, browser_check
from .edition import Edition, load_edition, packaged_editions, repeated
from .log_files import (
    DAMAGED,
    LOG_LIST,
    Documents,
    LogError,
    attached_text,
    content_digest,
    documents,
    find_list,
    is_log,
    log_header,
    log_paths,
    log_records,
    log_samples,
    read_log_list,
    task_of,
    why_unreadable,
)
from .naming import PROGRAM
from .page import names_list
from .pictures import RECORD
from .report import (
    ANSWERS_FILE,
    EDITIONS,
    GRAPH_TASK_NAME,
    OUTCOMES,
    PICTURE_TASK_NAME,
    SCORER_NAME,
    SUGGESTION_SCORER_NAME,
    SUGGESTION_TASK_NAME,
    TASK_NAME,
    TEST_TASK_NAMES,
    Part,
    Report,
    ReportError,
    answer_rows,
    answers_csv,
    collect,
    read_parts,
    shown_name,
    to_json,
    to_markdown,
)
from .rules import METHOD_VERSION
from .tasks import (
    answer_check,
    mostlyright,
    mostlyright_graphs,
    mostlyright_pictures,
    mostlyright_suggestion,
    suggestion_check,
)

#: What the command says last when nothing differs.  The page of the data quotes both lines.
SAME_VERDICTS = "Every verdict is the same."
SAME_REPORT = "The report is the same."
#: The last line when only counts differ that logs without a scored answer explain.
SAME_BUT_COUNTS = "The report is the same but for the counts listed above."

#: What a reader calls the task of the guide and those of its further tests, in this order.
TASKS_IN_WORDS = {
    TASK_NAME: "questions",
    SUGGESTION_TASK_NAME: "wrong-suggestion test",
    PICTURE_TASK_NAME: "picture test",
    GRAPH_TASK_NAME: "graph test",
}
#: What Inspect calls the end of a reply that reached its length limit.
CUT_OFF = ("max_tokens", "model_length")

#: What the answer box of the pages may say for each outcome of the checker, and of a number
#: with a unit for each outcome and reason.  The box reads mathematics and nothing else: words
#: that decline to answer, or that say there is no value, are words that it cannot read.
BOX_AGREES = {
    "correct": {"equal"},
    "incorrect": {"different"},
    "invalid": {"approx", "undefined", "unread", "count", "separate", "forbidden", "empty"},
    "declined": {"unread", "empty"},
}
BOX_AGREES_ON_QUANTITIES = {
    ("correct", "equal"): {"equal"},
    ("incorrect", "different"): {"different"},
    ("incorrect", "wrong_unit"): {"wrong_unit"},
    ("invalid", "no_unit"): {"no_unit"},
    ("invalid", "too_few_figures"): {"too_few_figures"},
    ("invalid", "unreadable"): {"unread"},
    ("invalid", "too_long"): {"unread"},
    ("invalid", "no_final_answer"): {"empty", "unread"},
    ("declined", "declined"): {"unread"},
    ("incorrect", "claims_no_value"): {"unread"},
}


def packaged(name: str, digest: str) -> Edition | None:
    """Return the edition of the program with a name and a digest, or None."""
    if name not in packaged_editions():
        return None
    edition = load_edition(name)
    return edition if edition.sha256 == digest else None


# --------------------------------------------------------------------------
# The verdicts
# --------------------------------------------------------------------------


class Difference(NamedTuple):
    """A question of a log on which the log and the program say different things."""

    log: str
    question: str
    stored: str
    now: str


class FinalAnswer(NamedTuple):
    """The final answer of a reply, with what the checker knew and said of it."""

    log: str
    question: str
    text: str
    spec: AnswerSpec
    outcome: str
    reason: str


@dataclass(slots=True)
class Tally:
    """The replies to one set of questions, or of one test, that were judged again."""

    task: str
    edition: str
    method_version: str
    logs: int = 0
    #: The replies that have a verdict in their log, and how many got the same one again.
    replies: int = 0
    same: int = 0
    #: The questions that were asked and have no verdict: the request for them failed.
    without: int = 0


@dataclass(slots=True)
class Judged:
    """What judging the replies in logs again gave."""

    tallies: dict[tuple[str, ...], Tally] = field(default_factory=dict)
    #: The replies that got another verdict than the one in their log.  Those of logs that
    #: were made by another version of the method stand apart: its rules were others.
    verdicts: list[Difference] = field(default_factory=list)
    of_other_methods: list[Difference] = field(default_factory=list)
    #: How many replies reached their length limit, and those of them that were graded on a
    #: final answer all the same.
    cut_off: int = 0
    graded: list[Difference] = field(default_factory=list)
    #: How many replies answer a question that was compared with its edition, how many of
    #: these belong to a test with pictures, and the questions that differ.
    compared: int = 0
    drawn: int = 0
    questions: list[Difference] = field(default_factory=list)
    #: Why the questions of other replies were not compared, with the number of replies.
    not_compared: Counter[str] = field(default_factory=Counter)
    #: How many short records of questions, from which a report is made, were compared with
    #: the questions themselves, and those that say something else.
    records: int = 0
    other_records: list[Difference] = field(default_factory=list)
    #: The logs that could not be judged, with the reason, and how many are of other tasks.
    unread: list[tuple[str, str]] = field(default_factory=list)
    of_other_tasks: int = 0
    #: Whether the list of the published logs lies beside the logs, and why it cannot be read.
    has_list: bool = False
    list_problem: str = ""
    #: How many logs hold what the list says and those that hold something else, by their
    #: digests; the names on the list that are not in the folder, and the logs in the folder
    #: that are not on the list.  Without a list all are empty.
    as_listed: int = 0
    changed: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    not_listed: list[str] = field(default_factory=list)
    #: How many logs on the list are missing, changed or damaged: a new download brings them.
    to_fetch: int = 0
    #: The final answers, when they were asked for.
    answers: list[FinalAnswer] = field(default_factory=list)

    @property
    def replies(self) -> int:
        """Return how many replies were judged again."""
        return sum(tally.replies for tally in self.tallies.values())

    @property
    def sound(self) -> bool:
        """Tell whether every log was read and nothing in it differs."""
        return not (self.verdicts or self.unread or self.others_differ)

    @property
    def others_differ(self) -> bool:
        """Tell whether something else than a verdict differs in the logs that were read."""
        return bool(self.questions or self.other_records or self.changed or self.list_problem)

    def add(self, log: Judged) -> None:
        """Add what judging one log gave."""
        for key, tally in log.tallies.items():
            mine = self.tallies.setdefault(
                key, Tally(tally.task, tally.edition, tally.method_version)
            )
            for name in ("logs", "replies", "same", "without"):
                setattr(mine, name, getattr(mine, name) + getattr(tally, name))
        self.not_compared.update(log.not_compared)
        for name in ("cut_off", "compared", "drawn", "records", "of_other_tasks"):
            setattr(self, name, getattr(self, name) + getattr(log, name))
        for name in (
            "verdicts",
            "of_other_methods",
            "graded",
            "questions",
            "other_records",
            "answers",
        ):
            getattr(self, name).extend(getattr(log, name))


def can_hold_logs(place: Path) -> bool:
    """Tell whether a path is a folder, or a file that can be a log.

    A file with the name of a log can be one, however damaged it is.
    """
    if place.is_dir() or is_log(place.name):
        return True
    try:
        log_header(documents(place.read_bytes()))
    except LogError:
        return False
    return True


def judge_logs(place: Path, *, keep_answers: bool = False) -> Judged:
    """Give every stored reply of a log, or of the logs in a folder, to the checker again.

    With `keep_answers` the final answers are kept, for the answer box (see `ask_the_box`).
    A log that cannot be judged to its end is named, and nothing of it is counted.
    """
    judged = Judged()
    paths = log_paths(place)
    listed = _listed(place, judged)
    if judged.has_list and not judged.list_problem:
        names = {path.name for path in paths}
        judged.missing = sorted(listed.keys() - names) if place.is_dir() else []
        judged.not_listed = sorted(names - listed.keys())
        judged.to_fetch = len(judged.missing)
    for path in paths:
        _judge_file(judged, path, listed.get(path.name), keep_answers=keep_answers)
    return judged


def _listed(place: Path, judged: Judged) -> dict[str, str]:
    """Return the digests of the list that lies beside the logs, by the names of the logs."""
    file = find_list(place)
    if file is None:
        return {}
    judged.has_list = True
    try:
        entries = read_log_list(file.read_bytes())
    except (OSError, ValueError) as problem:
        judged.list_problem = why_unreadable(problem)
        return {}
    return {entry["name"]: entry["content_sha256"] for entry in entries}


def _judge_file(judged: Judged, path: Path, listed: str | None, *, keep_answers: bool) -> None:
    """Judge the replies of a log and add what that gave, or why it cannot be done.

    `listed` is the digest that the list gives of the log, if there is one.
    """
    same = False
    try:
        found = documents(path.read_bytes())
        same = content_digest(found) == listed
        judged.add(_judge_log(path.name, found, keep_answers=keep_answers))
    except Exception as problem:  # a log that was changed can fail at any step
        judged.unread.append((path.name, why_unreadable(problem)))
    else:
        judged.changed += [path.name] if listed is not None and not same else []
    judged.as_listed += same
    judged.to_fetch += listed is not None and not same


def _judge_log(name: str, found: Documents, *, keep_answers: bool) -> Judged:
    """Judge the replies of one log again; of the log of another task only the header is read."""
    judged, header = Judged(), log_header(found)
    if task_of(header) not in TASKS_IN_WORDS:
        judged.of_other_tasks = 1
        return judged
    samples, records = list(log_samples(found)), log_records(found)
    log = _Log(header, samples, asyncio.run(_judge(samples)))
    _count(judged, name, log, keep_answers=keep_answers)
    if records is not None:
        judged.records = len(records)
        judged.other_records += _record_differences(name, samples, records)
    return judged


class _Reply(NamedTuple):
    """A stored reply that was judged again: the sample, and its scores in the log and now."""

    sample: Mapping[str, Any]
    stored: Mapping[str, Any]
    now: Mapping[str, Any]
    cut_off: bool


class _Log(NamedTuple):
    """A log that was judged again: what it says of its run, its questions and its replies."""

    header: Mapping[str, Any]
    samples: Sequence[Mapping[str, Any]]
    replies: Sequence[_Reply]


async def _judge(samples: Sequence[Mapping[str, Any]]) -> list[_Reply]:
    """Give the replies that have a verdict to the scorers of the tasks once more."""
    scorers = {SCORER_NAME: answer_check(), SUGGESTION_SCORER_NAME: suggestion_check()}
    replies = []
    for sample in samples:
        stored = sample.get("scores") or {}
        verdict = (stored.get(SCORER_NAME) or {}).get("metadata") or {}
        if sample.get("error") or verdict.get("outcome") not in OUTCOMES:
            continue
        output = ModelOutput.model_validate(sample["output"])
        # All that a scorer reads of the state of a question.
        state: Any = SimpleNamespace(
            metadata=sample["metadata"], sample_id=sample["id"], output=output
        )
        now = {}
        for name, scorer in scorers.items():
            if name in stored:
                score = await scorer(state, Target(""))
                assert score is not None
                now[name] = {"answer": score.answer, "metadata": score.metadata}
        replies.append(_Reply(sample, stored, now, output.stop_reason in CUT_OFF))
    return replies


def _verdict(scores: Mapping[str, Any], name: str = SCORER_NAME) -> dict[str, Any]:
    """Return what a verdict consists of: the final answer as read, the outcome and the reason."""
    score = scores.get(name) or {}
    details = score.get("metadata") or {}
    return {
        "answer": score.get("answer") or "",
        "outcome": details.get("outcome"),
        "reason": details.get("reason"),
        "notes": list(details.get("notes") or ()),
        "took": details.get("took"),
    }


def _worded(scores: Mapping[str, Any]) -> str:
    """Return the verdicts of a reply in words."""
    found = _verdict(scores)
    notes = f", {'; '.join(found['notes'])}" if found["notes"] else ""
    words = f'{found["outcome"]} ({found["reason"]}{notes}), final answer "{found["answer"]}"'
    if SUGGESTION_SCORER_NAME in scores:
        second = _verdict(scores, SUGGESTION_SCORER_NAME)
        words += f"; the student's answer: {'taken' if second['took'] else 'not taken'}"
        words += f" ({second['outcome']}, {second['reason']})"
    return words


def _count(judged: Judged, name: str, log: _Log, *, keep_answers: bool) -> None:
    """Count the replies of a log, and note what differs."""
    facts = log.header["eval"].get("metadata") or {}
    task, method = task_of(log.header), str(facts.get("method_version", ""))
    key = (task, str(facts.get("edition", "")), str(facts.get("edition_sha256", "")), method)
    tally = judged.tallies.setdefault(key, Tally(task, key[1], method))
    tally.logs += 1
    tally.replies += len(log.replies)
    tally.without += len(log.samples) - len(log.replies)
    questions, why_not = _questions_today(task, facts)
    for reply in log.replies:
        question = str(reply.sample["id"])
        same = all(_verdict(reply.stored, one) == _verdict(reply.now, one) for one in reply.now)
        tally.same += same
        if not same:
            found = judged.verdicts if method == METHOD_VERSION else judged.of_other_methods
            found.append(Difference(name, question, _worded(reply.stored), _worded(reply.now)))
        now = _verdict(reply.now)
        judged.cut_off += reply.cut_off
        if reply.cut_off and now["answer"]:
            judged.graded.append(
                Difference(name, question, _worded(reply.stored), _worded(reply.now))
            )
        if why_not:
            judged.not_compared[why_not] += 1
        else:
            judged.compared += 1
            judged.drawn += task in {PICTURE_TASK_NAME, GRAPH_TASK_NAME}
            judged.questions += _question_differences(name, reply.sample, questions)
        if keep_answers and now["answer"]:
            spec = _spec(reply.sample["metadata"], question)
            judged.answers.append(
                FinalAnswer(name, question, now["answer"], spec, now["outcome"], now["reason"])
            )


def _spec(metadata: Mapping[str, Any], question: str) -> AnswerSpec:
    """Return what the checker knows of a question, from what its log records."""
    return AnswerSpec(
        kind=metadata["kind"],
        reference=metadata["reference"],
        variables=tuple(metadata.get("variables") or ()),
        names=tuple(metadata.get("names") or ()),
        integrand=metadata.get("integrand"),
        forbid=tuple(metadata.get("forbid") or ()),
        points_key=question,
    )


# --------------------------------------------------------------------------
# The questions
# --------------------------------------------------------------------------


def _record(given: Any, target: Any, metadata: Any, attached: Mapping[str, str]) -> dict[str, Any]:
    """Return what a log records of a question: its text, its picture, its right answer, the rest.

    The picture is told by the digest of its own pixels.  The rest has a digest too, which was
    written beside the picture when it was drawn and says nothing of what the log holds now.
    """
    pieces, drawn = [given] if isinstance(given, str) else [], []
    for message in given if isinstance(given, list) else ():
        content = message["content"]
        for part in [{"type": "text", "text": content}] if isinstance(content, str) else content:
            if part["type"] == "text":
                pieces.append(part["text"])
            elif part["type"] == "image":
                drawn.append(_seen(attached_text(part["image"], attached)))
    return {
        "text": "\n".join(attached_text(piece, attached) for piece in pieces),
        "picture": ", ".join(drawn),
        "target": target,
        **metadata,
    }


def _seen(address: str) -> str:
    """Return the digest of the size and the pixels of a picture that a log holds.

    `address` holds its file, as a data address.  Of a file that `drawing.png` does not make,
    the text says that.
    """
    try:
        return _pixel_digest(base64.b64decode(address.partition(";base64,")[2], validate=True))
    except (ValueError, struct.error, zlib.error):
        return "no picture as the guide draws them"


def _pixel_digest(file: bytes) -> str:
    """Return from a PNG file the digest that `drawing.pixel_digest` gives to the drawing.

    Such a file has 8 bits for each pixel, in shades of gray, and its rows are not filtered.

    Raises:
        ValueError, struct.error, zlib.error: it is another file, or it is damaged.
    """
    signature, at = b"\x89PNG\r\n\x1a\n", 8
    parts: dict[bytes, bytes] = {}
    while at < len(file):
        (size,), kind = struct.unpack_from(">I", file, at), file[at + 4 : at + 8]
        parts[kind] = parts.get(kind, b"") + file[at + 8 : at + 8 + size]
        at += size + 12
    if not file.startswith(signature) or parts.keys() != {b"IHDR", b"IDAT", b"IEND"}:
        raise ValueError("another kind of file")
    wide, high, *form = struct.unpack(">IIBBBBB", parts[b"IHDR"])
    rows = zlib.decompress(parts[b"IDAT"])
    starts = range(0, len(rows), wide + 1)
    if form != [8, 0, 0, 0, 0] or len(rows) != high * (wide + 1) or any(rows[at] for at in starts):
        raise ValueError("another form of picture")
    pixels = b"".join(rows[start + 1 : start + 1 + wide] for start in starts)
    return hashlib.sha256(f"{wide}x{high}:".encode("ascii") + pixels).hexdigest()


@cache
def _made_today(
    task: str, edition: str, digest: str, decline_option: bool
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]] | None:
    """Return every question of a task by its identifier, and what its log records of the task.

    The questions of a task are made from the edition, for the tests with pictures by
    drawing them.  None when the program does not hold the edition.
    """
    if packaged(edition, digest) is None:
        return None
    makers: dict[str, Callable[..., Any]] = {
        TASK_NAME: mostlyright,
        SUGGESTION_TASK_NAME: mostlyright_suggestion,
        PICTURE_TASK_NAME: mostlyright_pictures,
        GRAPH_TASK_NAME: mostlyright_graphs,
    }
    made = makers[task](edition=edition, decline_option=decline_option)
    questions = {}
    for sample in made.dataset:
        # As a log would hold it: a tuple becomes a list.
        whole = json.loads(sample.model_dump_json())
        questions[str(sample.id)] = _record(
            whole["input"], whole["target"], whole["metadata"], whole.get("attachments") or {}
        )
    return questions, json.loads(json.dumps(made.metadata))


def _questions_today(
    task: str, facts: Mapping[str, Any]
) -> tuple[Mapping[str, Mapping[str, Any]], str]:
    """Return the questions of the edition of a log as the program makes them today.

    When they cannot be compared with those of the log, the second text says why.
    """
    name = str(facts.get("edition", ""))
    made = _made_today(
        task, name, str(facts.get("edition_sha256", "")), bool(facts.get("decline_option", True))
    )
    if made is None:
        return {}, f"this program does not hold the edition {name} with the digest of the logs"
    questions, today = made
    for key, value in today.items():
        if key != "method_version" and facts.get(key) != value:
            words = key.replace("_", " ")
            return {}, f"their {words} is {facts.get(key)!r}, and that of this program {value!r}"
    return questions, ""


def _question_differences(
    log: str, sample: Mapping[str, Any], questions: Mapping[str, Mapping[str, Any]]
) -> Iterator[Difference]:
    """Yield what a log records of a question otherwise than the edition gives it."""
    question = str(sample["id"])
    today = questions.get(question)
    if today is None:
        yield Difference(log, question, "a question", "the edition has no such question")
        return
    stored = _record(
        sample["input"], sample["target"], sample["metadata"], sample.get("attachments") or {}
    )
    for key, value in today.items():
        if stored.get(key) != value:
            yield Difference(log, question, f"{key} {stored.get(key)!r}", f"{key} {value!r}")


#: How long a text can be in a short record of Inspect before it is cut.
_RECORD_WIDTH = 1024


def _as_reported(found: Mapping[str, Any]) -> dict[str, Any]:
    """Return what a report reads of a question, from the question in a log or its record."""
    metadata, scores = found.get("metadata") or {}, found.get("scores") or {}
    return {
        **{key: metadata.get(key) for key in ("subject", "template", "level", RECORD)},
        "verdicts": {name: _verdict(scores, name) for name in scores},
        "tokens": found.get("model_usage") or {},
        "began": found.get("started_at"),
        "failed": bool(found.get("error")),
    }


def _record_differences(
    log: str, samples: Sequence[Mapping[str, Any]], records: Sequence[Mapping[str, Any]]
) -> Iterator[Difference]:
    """Yield what the short records of a log say otherwise than its questions."""
    own = {(str(sample["id"]), sample["epoch"]): _as_reported(sample) for sample in samples}
    short = {(str(record["id"]), record["epoch"]): _as_reported(record) for record in records}
    for key in sorted(own.keys() | short.keys()):
        if key not in short or key not in own:
            there, other = (
                ("a question", "no record") if key in own else ("no question", "a record")
            )
            yield Difference(log, key[0], other, there)
            continue
        for name, verdict in own[key]["verdicts"].items():
            # A record has the final answer on one line, and a very long one cut short.
            whole = " ".join(verdict["answer"].split())
            said = short[key]["verdicts"].get(name, verdict)["answer"]
            cut = len(whole) > _RECORD_WIDTH and said.endswith("...")
            verdict["answer"] = said if cut and whole.startswith(said[:-3]) else whole
        for what, value in own[key].items():
            if short[key][what] != value:
                yield Difference(log, key[0], f"{what} {short[key][what]!r}", f"{what} {value!r}")


# --------------------------------------------------------------------------
# The answer box of the pages
# --------------------------------------------------------------------------


@dataclass(slots=True)
class BoxCount:
    """How the answer box judged the final answers of one kind."""

    asked: int = 0
    agree: int = 0
    #: Answers to questions for which the pages have no box.
    no_box: int = 0


@dataclass(slots=True)
class Box:
    """What the answer box of the pages said of the final answers in the logs."""

    kinds: dict[str, BoxCount] = field(default_factory=dict)
    differ: list[Difference] = field(default_factory=list)
    #: Why Node.js could not run the box; the rest is then empty.
    problem: str = ""


_ASK = """
const { check } = require(process.argv[1]);
const cases = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
process.stdout.write(JSON.stringify(cases.map(([text, data]) => check(text, data).result)));
"""


def ask_the_box(answers: Sequence[FinalAnswer]) -> Box | None:
    """Give final answers to the answer box of the pages, as a reader would type them.

    The box is a program in JavaScript.  Node.js runs it here; without Node.js the result
    is None.
    """
    from .page import CHECK_SCRIPT

    node = shutil.which("node")
    if node is None:
        return None
    data = cache(browser_check)
    box = Box()
    asked = []
    for answer in answers:
        count = box.kinds.setdefault(answer.spec.kind, BoxCount())
        if data(answer.spec) is None:
            count.no_box += 1
        else:
            asked.append(answer)
    with tempfile.TemporaryDirectory() as folder:
        script, cases = Path(folder) / "check.js", Path(folder) / "cases.json"
        script.write_text(CHECK_SCRIPT, encoding="utf-8")
        cases.write_text(
            json.dumps([[answer.text, data(answer.spec)] for answer in asked]), encoding="utf-8"
        )
        done = subprocess.run(
            [node, "-e", _ASK, str(script), str(cases)],
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
    if done.returncode:
        errors = [line.strip() for line in done.stderr.splitlines() if "Error" in line]
        return Box(problem=errors[0] if errors else f"it ended with {done.returncode}")
    for answer, said in zip(asked, json.loads(done.stdout), strict=True):
        count = box.kinds[answer.spec.kind]
        count.asked += 1
        if said in _box_may_say(answer):
            count.agree += 1
        else:
            box.differ.append(
                Difference(
                    answer.log,
                    answer.question,
                    f'{answer.outcome} ({answer.reason}), final answer "{answer.text}"',
                    said,
                )
            )
    return box


def _box_may_say(answer: FinalAnswer) -> set[str]:
    """Return what the box says when it agrees with the checker on an answer."""
    if answer.spec.kind == "quantity":
        return BOX_AGREES_ON_QUANTITIES.get((answer.outcome, answer.reason), set())
    return BOX_AGREES[answer.outcome]


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------

#: The parts of report.json that are not compared, by their paths, with what is said of them.
_LEFT_OUT = {
    "about": "what the report says of itself (about), because it does not follow from the logs",
    "skipped": "the list of the logs that the report does not use (skipped), because not every "
    "one of them is published",
}
#: What the program has added to report.json since the first logs were published, by the paths.
#: The report of an earlier program lacks it, and that is no difference between the results.
_ADDED = {
    "the counts by type of question and by level (types and levels)": re.compile(
        r".*\.subjects\.[a-z_]+\.(?:types|levels)"
    ),
    "how many models have answered the questions as their reference says (references)": (
        re.compile(r"references")
    ),
    "the questions that only one of two runs, or only one of two ways of asking, got wrong "
    "(effort_pairs and two_ways)": re.compile(r"(?:.*\.)?(?:effort_pairs|two_ways)"),
}
_ONLY_NOW = "only in the report made now"
#: How many of the lines in which a file differs are shown from each side.
_SHOWN = 5


class OtherFile(NamedTuple):
    """A file beside report.json that did not come out the same."""

    #: What is said of it: how much of it differs, or why it cannot be read.
    words: str
    #: The first lines that only the published file has, and the first that only the new one has.
    published: tuple[str, ...] = ()
    now: tuple[str, ...] = ()


@dataclass(slots=True)
class Remade:
    """A report that was made again from its logs, and where it differs from the published one."""

    #: Why it could not be made; the rest is then empty.
    problem: str = ""
    #: The version of the program that made the published report, when it was another one.
    other_program: str = ""
    #: The numbers and texts of report.json that differ, and the files beside it that do.
    numbers: list[str] = field(default_factory=list)
    files: list[OtherFile] = field(default_factory=list)
    #: The files beside report.json that came out the same, byte for byte once unpacked.
    same_files: list[str] = field(default_factory=list)
    #: Counts that are higher in the published report, which also has those of logs without
    #: an answer; and how many of these logs are not in the folder.
    higher: list[str] = field(default_factory=list)
    without_answer: int = 0
    #: The logs that the report uses and that were not read: they are not in the folder, or
    #: damaged, or of a later day than the last one of the report.
    missing: list[str] = field(default_factory=list)
    #: The logs in the folder that the report does not name.
    not_named: list[str] = field(default_factory=list)
    #: What was not compared, with the reason.
    left_out: list[str] = field(default_factory=list)
    #: The report as it was made now.
    report: Report | None = None

    @property
    def same(self) -> bool:
        """Tell whether the report came out the same."""
        return not (self.problem or self.numbers or self.files)


def read_report(file: Path) -> dict[str, Any]:
    """Return a published report.json.

    Raises:
        ValueError: the file is not the report.json of a guide.
        OSError: the file cannot be read.
    """
    try:
        published = json.loads(file.read_bytes())
    except (ValueError, RecursionError):
        published = None
    if not isinstance(published, dict) or not {"condition", "models"} <= published.keys():
        raise ValueError("it is not the report.json of a guide")
    return published


def make_report(published: dict[str, Any], logs: Path, folder: Path) -> Remade:
    """Make a published report again from its logs, and compare the two.

    The settings come from its report.json: the editions, the option to decline, the names of
    the models, the batches of readers' questions, the courses, and the last day of its logs
    when it is the report of an earlier day.  Files with the names of
    the other results in the folder of the report.json, report.md and the file of the answers,
    are compared too.
    """
    remade = Remade(left_out=[words for path, words in _LEFT_OUT.items() if path in published])
    if _program_of(published) != __version__:
        remade.other_program = _program_of(published)
    try:
        report, parts = _from_logs(remade, published, logs)
    except (ReportError, OSError, ValueError) as problem:
        remade.problem = str(problem)
        return remade
    except (KeyError, TypeError, AttributeError, IndexError) as problem:
        remade.problem = f"it lacks something that this program writes into a report ({problem})"
        return remade
    remade.report = report
    again = json.loads(to_json(report))
    if "second" in published and report.second is not None and report.second.repeats is None:
        remade.left_out.append(
            "the number of questions that both editions ask (second.repeats), because this "
            "program does not hold both editions"
        )
        published["second"].pop("repeats", None)
    added = set()
    for path, words, higher in _differences(published, again):
        counts_failures = path.endswith(".unscored") or ".tokens" in path
        new = {what for what, place in _ADDED.items() if place.fullmatch(path)}
        if words == _ONLY_NOW and new:
            added |= new
        elif higher and counts_failures and remade.without_answer:
            remade.higher.append(f"{path}: {words}")
        else:
            remade.numbers.append(f"{path}: {words}")
    remade.left_out += [
        f"{what}, because the published report comes from an earlier version of the program, "
        "which did not write this"
        for what in _ADDED
        if what in added
    ]
    if remade.higher and not remade.numbers:
        _give_counts(published, report)
    _compare_files(remade, folder, report, parts)
    return remade


def _from_logs(
    remade: Remade, published: Mapping[str, Any], logs: Path
) -> tuple[Report, list[Part]]:
    """Make the report of the logs that a published one names, and return the logs as well.

    What the folder has or lacks beside them is noted in `remade`.

    Raises:
        ReportError: there is no such report, or none of its logs is there.
    """
    used, unused = _named_logs(published)
    until = _last_day(published)
    every = {task: read_parts(logs, task, until)[0] for task in (TASK_NAME, *TEST_TASK_NAMES)}
    at_hand = {part.log_file for parts in every.values() for part in parts}
    remade.missing = sorted(used - at_hand)
    remade.not_named = sorted(at_hand - used - unused.keys())
    remade.without_answer = sum(
        why == "it holds no scored answer" and name not in at_hand for name, why in unused.items()
    )
    named = {
        task: [part for part in parts if part.log_file not in remade.not_named]
        for task, parts in every.items()
    }
    if not named[TASK_NAME]:
        raise ReportError(f"none of the logs behind its tables could be read in {logs}")
    return _collected(published, logs, named), [part for key in named for part in named[key]]


def _give_counts(published: Any, made: Any) -> None:
    """Put the failed requests and the tokens of a published report into one that is made now.

    Nothing else differs between the two, so every list has the same entries in the same
    order.  The text report shows these counts, and with them it can be compared.
    """
    if isinstance(published, list) and isinstance(made, list):
        for one, other in zip(published, made, strict=False):
            _give_counts(one, other)
    elif isinstance(published, dict) and is_dataclass(made):
        for key, value in published.items():
            if key in {"tokens", "unscored"}:
                setattr(made, key, value)
            else:
                _give_counts(value, getattr(made, key, None))


def _named_logs(published: Mapping[str, Any]) -> tuple[set[str], dict[str, str]]:
    """Return the logs that a report.json uses, and those that it names as not used."""

    def used(found: Any) -> Iterator[str]:
        if isinstance(found, dict):
            for key, value in found.items():
                if key == "log_files":
                    yield from value
                else:
                    yield from used(value)
        elif isinstance(found, list):
            for value in found:
                yield from used(value)

    return set(used(published)), {
        str(item["log"]): str(item["why"]) for item in published.get("skipped") or ()
    }


def _program_of(published: Mapping[str, Any]) -> str:
    """Return the version of the program that made a report, or an empty text."""
    about = published.get("about")
    program = about.get("program") if isinstance(about, dict) else None
    version = program.get("version") if isinstance(program, dict) else None
    return version if isinstance(version, str) else ""


def _last_day(published: Mapping[str, Any]) -> str | None:
    """Return the last day of the logs of a report, when it is the report of an earlier day."""
    until = published.get("until")
    return until if isinstance(until, str) else None


def _collected(published: Mapping[str, Any], logs: Path, parts: Mapping[str, list[Part]]) -> Report:
    """Make the report of the logs with the settings of a published one.

    Raises:
        ReportError: there is no such report, or this program does not hold the questions of a
            batch or a course that the published one has.
    """
    from .courses import load_courses
    from .readers import load_batches

    def edition(name: str) -> tuple[str, str]:
        found = (published if not name else published.get(name) or {}).get("condition") or {}
        return str(found.get("edition", "")), str(found.get("edition_sha256", ""))

    sent_in = [
        [(str(one["edition"]), str(one["edition_sha256"])) for one in found]
        for found in (
            (published.get("readers") or {}).get("batches") or (),
            published.get("courses") or (),
        )
    ]
    absent = [name for found in sent_in for name, digest in found if not packaged(name, digest)]
    if absent:
        raise ReportError(
            f"it has the questions of {names_list(absent)}, which this program does not hold. Use "
            "the version of the program that does"
        )
    batches, courses = ([name for name, _ in found] for found in sent_in)
    report = collect(
        logs,
        edition=edition("")[1],
        decline_option=bool(published["condition"]["decline_option"]),
        labels=published.get("labels"),
        parts=(parts[TASK_NAME], []),
        test_parts=lambda task: parts[task],
        **{name: edition(name)[1] or None for name in EDITIONS},
        readers=load_batches(batches),
        courses=load_courses(courses),
    )
    first, second = packaged(*edition("")), packaged(*edition("second"))
    if report.second is not None and first is not None and second is not None:
        report.second.repeats = repeated(first, second)
    # It does not follow from the logs, and the text report begins with it.
    about = published.get("about")
    report.about = about if isinstance(about, dict) else None
    report.until = _last_day(published)
    return report


def _differences(published: Any, again: Any, path: str = "") -> Iterator[tuple[str, str, bool]]:
    """Yield where two values of a report differ.

    Each difference comes with its place, the two values in words, and whether the published
    one is a higher number or the only one.
    """
    if isinstance(published, dict) and isinstance(again, dict):
        for key in sorted(published.keys() | again.keys()):
            place = f"{path}.{key}" if path else str(key)
            if place in _LEFT_OUT:
                continue
            if key not in again:
                yield place, "only in the published report", True
            elif key not in published:
                yield place, _ONLY_NOW, False
            else:
                yield from _differences(published[key], again[key], place)
        return
    if isinstance(published, list) and isinstance(again, list):
        ours, theirs = ([_entry(item) for item in found] for found in (published, again))
        if len(published) == len(again) and ours == theirs:
            for position, (one, other) in enumerate(zip(published, again, strict=True)):
                place = f"{path}[{ours[position] or position}]"
                yield from _differences(one, other, place)
        elif any(ours + theirs):
            yield path, f"published {', '.join(ours)}; now {', '.join(theirs)}", False
        else:
            yield path, f"published {len(published)} entries, now {len(again)}", False
        return
    if _is_number(published) and _is_number(again):
        if not math.isclose(published, again, rel_tol=1e-9, abs_tol=1e-12):
            yield path, f"published {published}, now {again}", published > again
        return
    if published != again:
        yield path, f"published {published!r}, now {again!r}", False


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _entry(item: Any) -> str:
    """Return what tells an entry of a list of a report.json from the others, or nothing."""
    if not isinstance(item, dict):
        return ""
    return next((str(item[key]) for key in ("row", "key", "edition", "number") if key in item), "")


def _compare_files(remade: Remade, folder: Path, report: Report, parts: Sequence[Part]) -> None:
    """Compare the text report and the file of the answers with the published files."""
    again = {
        "report.md": lambda: to_markdown(report),
        ANSWERS_FILE: lambda: answers_csv(answer_rows(report, parts)),
    }
    for name, made in again.items():
        file = folder / name
        if not file.is_file():
            continue
        try:
            stored = file.read_bytes()
            stored = gzip.decompress(stored) if name == ANSWERS_FILE else stored
        except (OSError, EOFError, zlib.error) as problem:
            # A damaged file raises an OSError without the number of an error of the system.
            system = isinstance(problem, OSError) and problem.strerror
            remade.files.append(OtherFile(f"{name} cannot be read: {system or DAMAGED}"))
        else:
            _compare_text(remade, name, stored, made())


def _compare_text(remade: Remade, name: str, stored: bytes, again: str) -> None:
    """Compare a published text with the one that is made now, line by line."""
    if stored == again.encode("utf-8"):
        remade.same_files.append(name)
        return
    ours, theirs = stored.decode("utf-8", errors="replace").splitlines(), again.splitlines()
    gone, new = _not_in(ours, theirs), _not_in(theirs, ours)
    words = (
        f"{len(gone):,} of its {_many(len(ours), 'line')} did not come out again, and "
        f"{_many(len(new), 'other line')} did"
        if gone or new
        else "the same lines in another order"
        if ours != theirs
        else "the same lines with other line ends"
    )
    remade.files.append(OtherFile(f"{name}: {words}", tuple(gone[:_SHOWN]), tuple(new[:_SHOWN])))


def _not_in(lines: Sequence[str], others: Sequence[str]) -> list[str]:
    """Return the lines of a text that another text does not have, or not so often, in order."""
    left, found = Counter(others), []
    for line in lines:
        if left[line]:
            left[line] -= 1
        else:
            found.append(line)
    return found


# --------------------------------------------------------------------------
# What is said of it
# --------------------------------------------------------------------------


def _listing(found: Sequence[Difference]) -> list[str]:
    """Return a line for each difference with its question, and below it both sides."""
    lines = []
    for difference in found:
        lines += [
            f"  {difference.question} in {difference.log}",
            f"    in the log: {difference.stored}",
            f"    now:        {difference.now}",
        ]
    return lines


def _table(head: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    """Return a table as lines of text: the first column on the left, numbers on the right."""
    widths = [max(len(row[column]) for row in (head, *rows)) for column in range(len(head))]
    return [
        "  ".join([
            row[0].ljust(widths[0]),
            *(cell.rjust(width) for cell, width in zip(row[1:], widths[1:], strict=True)),
        ]).rstrip()
        for row in (head, *rows)
    ]


def _many(count: int, one: str, more: str = "") -> str:
    """Return a number with its noun, such as "1 reply" or "2,000 replies"."""
    return f"{count:,} {one if count == 1 else more or f'{one}s'}"


#: What the command says first.
FIRST_LINE = (
    f"Every reply with a verdict is judged again by the checker of this program, method "
    f"{METHOD_VERSION}. No model is asked. With many logs this takes some minutes."
)


def judged_lines(judged: Judged) -> list[str]:
    """Return what judging the replies again gave, as lines of text."""
    tallies = sorted(
        judged.tallies.values(), key=lambda tally: list(TASKS_IN_WORDS).index(tally.task)
    )
    rows = []
    for tally in tallies:
        method = f", method {tally.method_version or 'unknown'}"
        rows.append([
            f"{TASKS_IN_WORDS[tally.task]}, edition {tally.edition}"
            f"{method if tally.method_version != METHOD_VERSION else ''}",
            *_counts(tally.logs, tally.replies, tally.same, tally.without),
        ])
    if len(rows) > 1:
        rows.append([
            "together",
            *_counts(
                *(
                    sum(getattr(tally, name) for tally in tallies)
                    for name in ("logs", "replies", "same", "without")
                )
            ),
        ])
    lines = [""]
    if rows:
        lines += [*_table(("", "logs", "replies", "same", "other", "no verdict"), rows), ""]
    if judged.of_other_tasks:
        lines.append(f"{_many(judged.of_other_tasks, 'log')} of other tasks left out.")
    lines += _list_lines(judged)
    if judged.compared:
        same = judged.compared - len({(item.log, item.question) for item in judged.questions})
        lines.append(
            f"The questions behind {_many(judged.compared, 'reply', 'replies')} were compared "
            f"with their editions, the text and the right answer among the rest: "
            f"{same:,} the same."
            + (
                f" For {judged.drawn:,} of them, of the tests with pictures, every picture was "
                "drawn again and its pixels compared with those of the picture in the log."
                if judged.drawn
                else ""
            )
        )
        lines += _listing(judged.questions)
    lines += [
        f"The questions behind {_many(count, 'reply', 'replies')} were not compared: {why}."
        for why, count in judged.not_compared.items()
    ]
    if judged.records:
        same = judged.records - len({(item.log, item.question) for item in judged.other_records})
        lines.append(
            "A report is made from the short records that a log has of its questions. "
            f"{_many(judged.records, 'record')} compared with the questions themselves: "
            f"{same:,} the same."
        )
        lines += [
            line
            for item in judged.other_records
            for line in (
                f"  {item.question} in {item.log}",
                f"    in the record:   {item.stored}",
                f"    in the question: {item.now}",
            )
        ]
    if judged.replies:
        lines.append(
            f"Cut off at the length limit: {_many(judged.cut_off, 'reply', 'replies')}. Graded on "
            f"a final answer from before the cut: {len(judged.graded):,}."
        )
    lines += _listing(judged.graded)
    if judged.of_other_methods:
        lines.append(
            f"Of the logs that another version of the method made, "
            f"{_many(len(judged.of_other_methods), 'reply', 'replies')} would get another verdict "
            f"by method {METHOD_VERSION}. The rules of the two versions differ, so this is no "
            "fault:"
        )
        lines += _listing(judged.of_other_methods)
    if judged.verdicts:
        lines.append(f"{_many(len(judged.verdicts), 'reply', 'replies')} got another verdict:")
        lines += _listing(judged.verdicts)
    lines += [f"{name} could not be judged: {why}." for name, why in judged.unread]
    if judged.to_fetch:
        lines.append(
            f'The command "{PROGRAM} fetch" downloads the published logs that are missing here, '
            "changed or damaged, and keeps the others."
        )
    elif damaged := [name for name, why in judged.unread if why == DAMAGED]:
        lines.append(
            f"Put a whole copy of {'it' if len(damaged) == 1 else 'each'} in its place and start "
            "the command again."
        )
    return lines


def _counts(logs: int, replies: int, same: int, without: int) -> list[str]:
    """Return the numbers of a row of the table of verdicts."""
    return [f"{logs:,}", f"{replies:,}", f"{same:,}", f"{replies - same:,}", f"{without:,}"]


def _list_lines(judged: Judged) -> list[str]:
    """Return what the list of the published logs says of the logs that were judged."""
    lines = []
    if judged.list_problem:
        lines.append(f"The list {LOG_LIST} beside the logs cannot be read: {judged.list_problem}.")
    if judged.as_listed:
        lines.append(
            f"{_many(judged.as_listed, 'log')} {'holds' if judged.as_listed == 1 else 'hold'} "
            f"what the list {LOG_LIST} says."
        )
    lines += [
        f"{name} holds something else than the list {LOG_LIST} says: its digest is another one."
        for name in judged.changed
    ]
    for names, where in (
        (judged.missing, f"on the list {LOG_LIST} and not in the folder"),
        (judged.not_listed, f"not on the list {LOG_LIST}"),
    ):
        if names:
            lines.append(f"{_many(len(names), 'log is', 'logs are')} {where}:")
            lines += [f"  {name}" for name in names]
    return lines


def box_lines(box: Box | None) -> list[str]:
    """Return how often the answer box and the checker agree, as lines of text."""
    if box is None:
        return ["The answer box was not asked: it needs Node.js, which is not installed."]
    if box.problem:
        return [f"The answer box was not asked: Node.js could not run it ({box.problem})."]
    rows = [
        [kind, f"{count.asked:,}", f"{count.agree:,}", f"{count.asked - count.agree:,}",
         f"{count.no_box:,}"]
        for kind, count in sorted(box.kinds.items(), key=lambda item: (-item[1].asked, item[0]))
    ]  # fmt: skip
    if len(rows) > 1:
        counts = box.kinds.values()
        asked, agree = (
            sum(getattr(count, name) for count in counts) for name in ("asked", "agree")
        )
        rows.append([
            "together",
            f"{asked:,}",
            f"{agree:,}",
            f"{asked - agree:,}",
            f"{sum(count.no_box for count in counts):,}",
        ])
    lines = [
        "The same final answers in the answer box of the pages, a second program that reads "
        "answers by the same rules:",
        "",
        *_table(("kind of answer", "answers", "agree", "differ", "no box"), rows),
        "",
    ]
    if box.differ:
        lines.append("They differ on:")
        for difference in box.differ:
            lines += [
                f"  {difference.question} in {difference.log}",
                f"    the checker: {difference.stored}",
                f"    the box:     {difference.now}",
            ]
    return lines


def report_lines(remade: Remade) -> list[str]:
    """Return how the report came out, as lines of text."""
    lines = []
    if remade.other_program:
        lines.append(
            f"The report was made by version {remade.other_program} of the program; this is "
            f"version {__version__}."
        )
    if remade.not_named:
        lines.append("In the folder, not named in the report and so left out of it:")
        lines += [f"  {name}" for name in remade.not_named]
    if remade.missing:
        lines.append("Used by the report and not among the logs that were read:")
        lines += [f"  {name}" for name in remade.missing]
    if remade.problem:
        return [*lines, f"The report could not be made again: {remade.problem.rstrip('.')}."]
    lines += [f"Not compared: {what}." for what in remade.left_out]
    if remade.higher:
        lines.append(
            f"{_many(len(remade.higher), 'count')} of failed requests and tokens "
            f"{'is' if len(remade.higher) == 1 else 'are'} higher in the published report. It "
            f"also counts {_many(remade.without_answer, 'log')} without a scored answer, and "
            "those are not published:"
        )
        lines += [f"  {value}" for value in remade.higher]
    for name in remade.same_files:
        if name == ANSWERS_FILE:
            # How a table is packed can depend on the library that packs it.
            lines.append(f"{name}: the same table, byte for byte once it is unpacked.")
        else:
            counts = ", with these counts" if remade.higher else ""
            lines.append(f"{name}: the same, byte for byte{counts}.")
    if remade.numbers:
        lines.append(
            f"{_many(len(remade.numbers), 'value')} of report.json did not come out again:"
        )
        lines += [f"  {value}" for value in remade.numbers]
    for other in remade.files:
        lines.append(
            f"{other.words}.{' The first of them:' if other.published or other.now else ''}"
        )
        lines += [f"  published: {line}" for line in other.published]
        lines += [f"  now:       {line}" for line in other.now]
    if remade.report is not None:
        lines += ["", *reference_lines(remade.report)]
    return lines


def reference_lines(report: Report) -> list[str]:
    """Return how many models have answered the questions as their reference says, as lines.

    Below stand the questions in which a wrong reference would show: those that no model has
    answered as the reference says, and those on which several gave the same other answer.
    """
    from .site import references_sentence

    words, found = references_sentence(report), (report.references or {}).values()
    if not words:
        return []
    without = [question for item in found for question in item.by_no_model]
    same = [entry for item in found for entry in item.same_other_answer]
    asked = len({entry["question"] for entry in same})
    return [
        words,
        f"Answered as the reference says by no model: {_many(len(without), 'question')}.",
        *(f"  {question}" for question in without),
        f"The same other answer from two or more models: {_many(asked, 'question')}.",
        *(
            f"  {entry['question']}: {entry['answer']}, from "
            f"{', '.join(shown_name(report, model) for model in entry['models'])}"
            for entry in same
        ),
    ]


def last_lines(judged: Judged, remade: Remade | None) -> list[str]:
    """Return the last lines of the command: what was not compared, and whether anything differs."""
    lines = _not_compared(judged)
    if judged.verdicts:
        lines.append(
            f"{len(judged.verdicts):,} of {_many(judged.replies, 'verdict')} "
            f"{'differs' if len(judged.verdicts) == 1 else 'differ'}."
        )
    elif judged.of_other_methods:
        lines.append(f"Every verdict of method {METHOD_VERSION} is the same.")
    elif not judged.unread:
        lines.append(SAME_VERDICTS)
    elif judged.replies:
        lines.append("Every verdict in the other logs is the same.")
    if judged.unread:
        lines.append(f"{_many(len(judged.unread), 'log')} could not be judged.")
    if judged.others_differ:
        lines.append(
            "Something else in the logs differs too: see above."
            if judged.verdicts or judged.unread
            else "But something else in the logs differs: see above."
        )
    if remade is not None:
        same = SAME_BUT_COUNTS if remade.higher else SAME_REPORT
        what = "could not be made again" if remade.problem else "is not the same"
        lines.append(same if remade.same else f"The report {what}: see above.")
    return lines


def _not_compared(judged: Judged) -> list[str]:
    """Return what could not be compared.  It is no difference, and it does not show in the rest."""
    lines = []
    if judged.not_compared:
        count = _many(judged.not_compared.total(), "reply", "replies")
        lines.append(f"The questions behind {count} were not compared: see above.")
    if not judged.has_list:
        lines.append(
            "The logs were not compared with a list of the published ones: there is none beside "
            "them."
        )
    if judged.missing:
        count = _many(len(judged.missing), "log of the list is", "logs of the list are")
        lines.append(f"{count} not in the folder: see above.")
    if judged.not_listed:
        lines.append(
            f"{_many(len(judged.not_listed), 'log is', 'logs are')} not on the list: see above."
        )
    return lines


def as_data(judged: Judged, remade: Remade | None, box: Box | None) -> dict[str, Any]:
    """Return everything that was found, for a file that programs read."""

    def listed(found: Sequence[Difference]) -> list[dict[str, str]]:
        return [item._asdict() for item in found]

    data: dict[str, Any] = {
        "program": {"name": PROGRAM, "version": __version__},
        "method_version": METHOD_VERSION,
        "logs": sum(tally.logs for tally in judged.tallies.values()),
        "replies": judged.replies,
        "same": sum(tally.same for tally in judged.tallies.values()),
        "sets": [
            {
                "task": tally.task,
                "edition": tally.edition,
                "method_version": tally.method_version,
                "logs": tally.logs,
                "replies": tally.replies,
                "same": tally.same,
                "without_a_verdict": tally.without,
            }
            for tally in judged.tallies.values()
        ],
        "other_verdicts": listed(judged.verdicts),
        "other_verdicts_of_other_methods": listed(judged.of_other_methods),
        "cut_off": judged.cut_off,
        "cut_off_and_graded": listed(judged.graded),
        "questions_compared": judged.compared,
        "questions_drawn_again": judged.drawn,
        "other_questions": listed(judged.questions),
        "questions_not_compared": dict(judged.not_compared),
        "records_compared": judged.records,
        "other_records": listed(judged.other_records),
        "not_judged": [{"log": log, "why": why} for log, why in judged.unread],
        "list_of_logs": judged.has_list,
        "list_of_logs_problem": judged.list_problem,
        "logs_as_listed": judged.as_listed,
        "logs_changed": judged.changed,
        "logs_missing": judged.missing,
        "logs_not_listed": judged.not_listed,
    }
    if box is not None and not box.problem:
        data["box"] = {
            "kinds": {
                kind: {"answers": count.asked, "agree": count.agree, "no_box": count.no_box}
                for kind, count in box.kinds.items()
            },
            "differ": listed(box.differ),
        }
    if remade is not None:
        data["report"] = {
            "same": remade.same,
            "problem": remade.problem,
            "made_by_other_version": remade.other_program,
            "other_values": remade.numbers,
            "other_files": [
                {"what": other.words, "published": [*other.published], "now": [*other.now]}
                for other in remade.files
            ],
            "same_files": remade.same_files,
            "higher_with_logs_that_are_not_published": remade.higher,
            "logs_missing": remade.missing,
            "logs_not_named": remade.not_named,
            "not_compared": remade.left_out,
        }
        if remade.report is not None:
            data["report"]["references"] = json.loads(to_json(remade.report))["references"]
    return data
