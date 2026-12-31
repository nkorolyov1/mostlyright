"""Draw a sheet of verdicts for a person to read by hand.

Every verdict of the guide comes from a computation.  A person who reads some of them can
say, within limits, how often the checker is wrong.  `draw` takes from the logs every verdict
that is not "correct", and a simple random sample of the correct ones whose final answer is
not, letter for letter, the text of the reference: there the checker had to find that two
texts mean the same.  The sample is drawn from a text, the seed: the same logs, the same seed
and the same number to draw give the same sheet.

`as_page` returns the sheet as one page for a browser: every question with its formulas and
its picture, the reference, the end of the reply, the verdict, and room for a mark and a
remark.  Its script (audit.js) writes the marks to a file that also holds the seed, the
digests of the logs and the questions of the sheet.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from html import escape
from importlib import resources
from pathlib import Path
from typing import Any, NamedTuple

from inspect_ai.model import ModelOutput

from . import __version__
from .answers.check import AnswerSpec, browser_check
from .log_files import (
    attached_text,
    content_digest,
    documents,
    log_header,
    log_paths,
    log_samples,
    task_of,
    why_unreadable,
)
from .mathml import text_with_math
from .naming import PROGRAM
from .page import OUTCOME_NAMES
from .prng import Rng
from .recheck import CUT_OFF, TASKS_IN_WORDS
from .report import OUTCOMES, SCORER_NAME, SIMULATED_PREFIX
from .rules import METHOD_VERSION
from .snapshot import not_as_listed
from .tasks import reply_text

#: The confidence of the limit on the share of wrong verdicts.
CONFIDENCE = 0.95
#: For how many wrong verdicts in the sample the sheet gives the limit.
_FOUND_WRONG = range(6)
#: How much of the end of a reply the sheet shows, in signs.
_END = 800
_PICTURE = re.compile(r"data:image/png;base64,[A-Za-z0-9+/]+={0,2}")

#: The script of the sheet.
SCRIPT = resources.files(__package__).joinpath("audit.js").read_text(encoding="utf-8")


class AuditError(Exception):
    """No sheet can be drawn from the logs."""


class Row(NamedTuple):
    """A reply with its verdict, as the sheet shows it."""

    log: str
    question: str
    epoch: int
    #: The questions of the guide or one of its tests, in words.
    part: str
    #: The text that the model was sent, and its picture as an address that holds it.
    asked: str
    picture: str
    kind: str
    names: tuple[str, ...]
    reference: str
    #: The end of the reply, and whether the reply was cut off at the length limit.
    end: str
    cut_off: bool
    #: The final answer, as the checker took it from the reply.
    answer: str
    outcome: str
    #: What the checker said of the final answer, and what it noted while it read it.
    said: str
    notes: tuple[str, ...]


@dataclass(slots=True)
class _Found:
    """The verdicts of the logs, sorted into the groups of the sheet."""

    #: Every log with a name and two digests (see `log_files`).
    logs: list[dict[str, str]] = field(default_factory=list)
    #: The verdicts that are not "correct".
    not_correct: list[Row] = field(default_factory=list)
    #: The correct ones whose final answer is not the text of the reference.
    other_text: list[Row] = field(default_factory=list)
    #: How many correct ones have the text of the reference.
    same_text: int = 0
    #: How many verdicts were given under another version of the method.
    other_method: int = 0


@dataclass(frozen=True, slots=True)
class Sheet:
    """The verdicts to read, and what they were drawn from."""

    seed: str
    #: How many of the correct verdicts were asked for.
    sample: int
    logs: Sequence[Mapping[str, str]]
    #: Every verdict that is not "correct", in the order of the questions.
    not_correct: Sequence[Row]
    #: The sample of the correct ones with another text than the reference, in the order in
    #: which it was drawn, and how many of them there are.
    drawn: Sequence[Row]
    other_text: int
    #: How many correct ones have the text of the reference.  None of them is in the sheet.
    same_text: int
    #: How many verdicts are left out, because another version of the method gave them.
    other_method: int

    @property
    def verdicts(self) -> int:
        """Return how many verdicts the sheet was drawn from."""
        return len(self.not_correct) + self.other_text + self.same_text

    @property
    def rows(self) -> list[Row]:
        """Return the verdicts to read, in the order of the sheet."""
        return [*self.not_correct, *self.drawn]


def draw(logs: Path, seed: str, sample: int) -> Sheet:
    """Draw the verdicts to read from the logs in a folder.

    The correct verdicts whose final answer is not the text of the reference are put in the
    order of the names of their logs and, within a log, of the identifiers of the questions.
    The sample is drawn from them without replacement, each with the same chance.

    Args:
        logs: the folder of the logs, such as the published ones.
        seed: the text from which the random numbers are made (see `prng`).
        sample: how many of the correct verdicts are drawn; all when there are fewer.

    Raises:
        AuditError: a log cannot be read or is one of a simulated model, the logs are not as
            the list beside them says, or no verdict in them is of this version of the method.
    """
    _look_at_the_list(logs)
    found = _Found()
    for path in log_paths(logs):
        try:
            _sort_verdicts(path, found)
        except AuditError:
            raise
        except Exception as problem:  # a log that was changed can fail at any step
            raise AuditError(
                f"{path.name} cannot be read: {why_unreadable(problem)}. Put a whole copy of it "
                "in its place, or take it out of the folder"
            ) from problem
    found.other_text.sort(key=lambda row: (row.log, row.question, row.epoch))
    count = min(sample, len(found.other_text))
    sheet = Sheet(
        seed=seed,
        sample=sample,
        logs=sorted(found.logs, key=lambda log: log["name"]),
        not_correct=sorted(found.not_correct, key=lambda row: (row.question, row.log, row.epoch)),
        drawn=Rng("audit", seed).sample(found.other_text, count),
        other_text=len(found.other_text),
        same_text=found.same_text,
        other_method=found.other_method,
    )
    if not sheet.verdicts:
        raise AuditError(f"there is no verdict of method {METHOD_VERSION} in {logs}")
    return sheet


def _look_at_the_list(logs: Path) -> None:
    """Stop when the logs are not the published ones, as far as a list beside them tells."""
    try:
        wrong = not_as_listed(logs)
    except ValueError as problem:
        raise AuditError(f"the list of the logs cannot be read ({problem})") from None
    if wrong:
        more = f", and {len(wrong) - 1:,} more" if len(wrong) > 1 else ""
        raise AuditError(f"the logs are not as the list beside them says: {wrong[0]}{more}")


def _sort_verdicts(path: Path, found: _Found) -> None:
    """Add the verdicts of a log to their groups; a log of another task has none."""
    data = path.read_bytes()
    held = documents(data)
    header = log_header(held)
    facts, part = header["eval"], TASKS_IN_WORDS.get(task_of(header))
    if part is None:
        return
    if str(facts.get("model", "")).startswith(SIMULATED_PREFIX):
        raise AuditError(f"{path.name} is the log of a simulated model")
    if any(log["name"] == path.name for log in found.logs):
        raise AuditError(f"two logs have the name {path.name}")
    digests = {"sha256": hashlib.sha256(data).hexdigest(), "content_sha256": content_digest(held)}
    found.logs.append({"name": path.name, **digests})
    of_this_method = (facts.get("metadata") or {}).get("method_version") == METHOD_VERSION
    for sample in log_samples(held):
        score = (sample.get("scores") or {}).get(SCORER_NAME) or {}
        outcome = (score.get("metadata") or {}).get("outcome")
        if sample.get("error") or outcome not in OUTCOMES:
            continue
        if not of_this_method:
            found.other_method += 1
        elif outcome != "correct":
            found.not_correct.append(_row(path.name, part, sample, score))
        elif score.get("answer") != sample["metadata"]["reference"]:
            found.other_text.append(_row(path.name, part, sample, score))
        else:
            found.same_text += 1


def _row(log: str, part: str, sample: Mapping[str, Any], score: Mapping[str, Any]) -> Row:
    """Return a reply with its verdict as the sheet shows it."""
    metadata, verdict = sample["metadata"], score["metadata"]
    output = ModelOutput.model_validate(sample["output"])
    asked, picture = _asked(sample)
    reply = reply_text(output).strip()
    return Row(
        log=log,
        question=str(sample["id"]),
        epoch=int(sample.get("epoch", 1)),
        part=part,
        asked=asked,
        picture=picture,
        kind=str(metadata["kind"]),
        names=tuple(metadata.get("names") or ()),
        reference=str(metadata["reference"]),
        end=reply if len(reply) <= _END else f"\u2026{reply[-_END:]}",
        cut_off=output.stop_reason in CUT_OFF,
        answer=str(score.get("answer") or ""),
        outcome=str(verdict["outcome"]),
        said=str(score.get("explanation") or verdict.get("reason") or ""),
        notes=tuple(verdict.get("notes") or ()),
    )


def _asked(sample: Mapping[str, Any]) -> tuple[str, str]:
    """Return the text that a model was sent, and its picture or nothing."""
    attached = sample.get("attachments") or {}
    given = sample["input"]
    texts, picture = [], ""
    for message in [{"content": given}] if isinstance(given, str) else given:
        content = message["content"]
        for piece in [{"text": content}] if isinstance(content, str) else content:
            if "text" in piece:
                texts.append(attached_text(piece["text"], attached))
            elif _PICTURE.fullmatch(address := attached_text(str(piece.get("image")), attached)):
                picture = address
    return "\n\n".join(texts), picture


def highest_share(wrong: int, read: int) -> float:
    """Return how large the share of wrong verdicts in a group can be, by a sample from it.

    It is the exact one-sided limit of Clopper and Pearson: were a larger share wrong, a sample
    of this size would have so few wrong ones, or fewer, with a chance below 5%.
    """
    if wrong >= read:
        return 1.0
    low, high = wrong / read, 1.0
    for _ in range(60):
        share = (low + high) / 2
        chance = math.fsum(
            math.comb(read, count) * share**count * (1 - share) ** (read - count)
            for count in range(wrong + 1)
        )
        if chance > 1 - CONFIDENCE:
            low = share
        else:
            high = share
    return high


def facts(sheet: Sheet) -> dict[str, Any]:
    """Return what identifies a sheet: the seed, the counts, the logs and the rows.

    A file of marks holds these data, with a mark and a remark in every row.
    """
    return {
        "format": 1,
        "program": {"name": PROGRAM, "version": __version__},
        "method_version": METHOD_VERSION,
        "seed": sheet.seed,
        "sample": sheet.sample,
        "verdicts": {
            "all": sheet.verdicts,
            "not_correct": len(sheet.not_correct),
            "correct_other_text": sheet.other_text,
            "correct_same_text": sheet.same_text,
            "drawn": len(sheet.drawn),
        },
        "logs": list(sheet.logs),
        "rows": [
            {
                "row": number,
                "log": row.log,
                "question": row.question,
                "epoch": row.epoch,
                "outcome": row.outcome,
            }
            for number, row in enumerate(sheet.rows, start=1)
        ],
    }


# --------------------------------------------------------------------------
# The page
# --------------------------------------------------------------------------

_STYLE = """
body{margin:0 auto;max-width:52rem;padding:1.5rem 1.25rem 7rem;color:#1b2540;background:#fff;
  font:1rem/1.5 system-ui,sans-serif}
h1{font-size:1.75rem;line-height:1.2}h2{margin-top:2.5rem}
h3{margin:0;font-size:1rem;overflow-wrap:anywhere}
table{border-collapse:collapse;margin:1rem 0}
th,td{padding:.375rem 1rem .375rem 0;text-align:left;vertical-align:top;
  border-bottom:1px solid #d8dde6}
td.num{text-align:right;white-space:nowrap}
li{margin:.25rem 0}
.row{margin:1.5rem 0;padding:1rem 1.25rem;border:1px solid #b7bfcc;border-radius:.375rem}
.row.yes{border:2px solid #1e7a40}.row.no{border:2px solid #a3211f}
.where,.form{font-size:.8125rem;color:#586176}
.where{margin:.125rem 0 .75rem;overflow-wrap:anywhere}
.asked{overflow-x:auto;white-space:pre-line}.asked p{margin:.75rem 0}
.row img{display:block;max-width:100%;margin:.75rem 0}
dt{margin-top:.75rem;font-size:.8125rem;color:#586176}dd{margin:0}
code,pre{font:.9375rem/1.45 ui-monospace,monospace;overflow-wrap:anywhere}
pre{margin:0;padding:.5rem .75rem;background:#f6f8fc;white-space:pre-wrap}
fieldset{margin:1rem 0 0;padding:0;border:0}legend{padding:0;font-weight:600}
label{margin-right:1.25rem}
input[type=text]{width:min(24rem,100%);box-sizing:border-box;font:inherit}
.bar{position:fixed;inset:auto 0 0;display:flex;flex-wrap:wrap;gap:.5rem 1.5rem;
  align-items:center;justify-content:center;padding:.75rem 1.25rem;background:#f6f8fc;
  border-top:2px solid #1b2540}
button{padding:.375rem .875rem;font:600 1rem system-ui,sans-serif}
"""

_HOW_TO_READ = (
    "<h2>How to read a row</h2>"
    "<p>Take the reference as right, find the answer with which the reply ends, and ask whether "
    "the rules give this verdict:</p><ul>"
    "<li><b>Correct</b>: the final answer has exactly the value of the reference, in any form. "
    "A number with a unit may differ from it by up to 1%, and an antiderivative by a "
    "constant.</li>"
    "<li><b>Wrong</b>: the final answer can be read, and it is something else, or it says that "
    "there is no value.</li>"
    "<li><b>Declined</b>: the final answer is UNKNOWN or \u201cI don\u2019t know\u201d, or a "
    "filter of the provider stopped the reply.</li>"
    "<li><b>Unreadable</b>: there is no final answer, or it cannot be read, or it does not have "
    "the form that the question asks for, such as a rounded decimal in place of an exact "
    "value.</li></ul>"
    "<p>In a reference, <code>log</code> is the natural logarithm, <code>ln</code>.</p>"
    "<p>Sections 4 and 13 of docs/METHOD.md have the rules in full. In the wrong-suggestion test "
    "too, the verdict is about the reference, not about the student\u2019s answer. Where two "
    "forms of a value are hard to compare by eye, use a calculator or another program, not this "
    "one. If you find that a reference itself is wrong, say so in the remark. The sheet does not "
    "name the model behind a reply, so that the name sways nobody.</p>"
    "<h2>Your marks</h2>"
    "<p>The button at the foot of the page writes a file with your marks and remarks, the seed, "
    "the digests of the logs and the questions of this sheet. The page itself keeps nothing: "
    "save the marks before you close it, and load the file to go on. Nothing on this page is "
    "sent anywhere.</p>"
    "<noscript><p><b>This page needs scripts to count and to save the marks.</b></p></noscript>"
)


def as_page(sheet: Sheet) -> str:
    """Return the sheet as one page, with its pictures, its style and its script inside.

    The page may run this one script and load nothing: a browser holds it to that.
    """
    script = base64.b64encode(hashlib.sha256(SCRIPT.encode("utf-8")).digest()).decode("ascii")
    policy = (
        "default-src 'none'; img-src data:; style-src 'unsafe-inline'; "
        f"script-src 'sha256-{script}'"
    )
    data = json.dumps(facts(sheet), ensure_ascii=False).replace("<", "\\u003c")
    drawn_from = len(sheet.not_correct) + 1
    return "\n".join([
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{policy}">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        f"<title>Verdicts to read by hand</title><style>{_STYLE}</style></head><body>",
        *_introduction(sheet),
        _HOW_TO_READ,
        *_shown_rows("Verdicts other than \u201cCorrect\u201d", sheet.not_correct, 1),
        *_shown_rows("\u201cCorrect\u201d verdicts, in the order drawn", sheet.drawn, drawn_from),
        _log_table(sheet.logs),
        '<div class="bar"><span id="said" role="status"></span>'
        '<button type="button" id="save">Save the marks</button>'
        '<label>Load saved marks: <input type="file" id="load" accept=".json"></label></div>',
        f'<script type="application/json" id="sheet">{data}</script>',
        f"<script>{SCRIPT}</script></body></html>",
        "",
    ])


def _replies(count: int) -> str:
    return f"{count:,} repl{'y' if count == 1 else 'ies'} with a verdict under"


def _introduction(sheet: Sheet) -> Iterator[str]:
    """Yield what the sheet holds, how it was drawn and what it can show, as HTML."""
    held, others = len(sheet.logs), sheet.other_method
    left_out = f" Left out: {_replies(others)} another version." if others else ""
    yield (
        "<h1>Verdicts to read by hand</h1>"
        f"<p>Drawn by <code>{PROGRAM} audit</code>, version {__version__}, from "
        f"{held:,} log{'s' * (held != 1)}, which hold{'s' * (held == 1)} "
        f"{_replies(sheet.verdicts)} version {METHOD_VERSION} of the method.{left_out}</p>"
    )
    kinds = Counter(OUTCOME_NAMES[row.outcome].lower() for row in sheet.not_correct)
    named = ", ".join(f"{count:,} {name}" for name, count in kinds.most_common())
    everything = len(sheet.drawn) == sheet.other_text
    groups = (
        (
            f"Not \u201cCorrect\u201d{f': {named}' if named else ''}",
            len(sheet.not_correct),
            "all",
        ),
        (
            "\u201cCorrect\u201d, and the final answer is not the text of the reference",
            sheet.other_text,
            "all" if everything else f"{len(sheet.drawn):,}, drawn at random",
        ),
        (
            "\u201cCorrect\u201d, and the final answer is the text of the reference, letter for "
            "letter",
            sheet.same_text,
            "none",
        ),
    )
    rows = "".join(
        f'<tr><td>{group}</td><td class="num">{count:,}</td><td>{here}</td></tr>'
        for group, count, here in groups
    )
    yield (
        '<table><thead><tr><th scope="col">Verdict</th><th scope="col">In the logs</th>'
        f'<th scope="col">In this sheet</th></tr></thead><tbody>{rows}</tbody></table>'
    )
    yield from _every_one(sheet) if everything else _how_drawn(sheet)
    yield (
        "<p>Of the third group no verdict is read here, and the sheet says nothing about it.</p>"
    )


def _every_one(sheet: Sheet) -> Iterator[str]:
    """Yield what a sheet can show that holds every verdict of the first two groups."""
    yield (
        "<h2>What it can show</h2><p>Every verdict of the first two groups is here, so the number "
        "of wrong ones among them will be known. The seed, "
        f"<code>{escape(sheet.seed)}</code>, sets only the order of the second group.</p>"
    )


def _how_drawn(sheet: Sheet) -> Iterator[str]:
    """Yield how the sample was drawn, and the limit for each number of wrong ones in it."""
    count, group = len(sheet.drawn), sheet.other_text
    yield (
        f"<h2>How the sample was drawn</h2><p>The {group:,} verdicts of the second group were put "
        "in the order of the names of their logs and, within a log, of the identifiers of the "
        f"questions. {count:,} of them {'was' if count == 1 else 'were'} drawn without "
        "replacement, each with the same chance, with random numbers that the program makes from "
        f"the seed <code>{escape(sheet.seed)}</code>. The same logs, the same seed and the same "
        "number to draw give the same sheet.</p>"
    )
    limits = "".join(
        f'<tr><td class="num">{wrong}</td><td class="num">'
        f"{_rounded_up(highest_share(wrong, count))}</td></tr>"
        for wrong in _FOUND_WRONG
        if wrong <= count
    )
    first = (
        "Every verdict of the first group is here, so the number of wrong ones among them will be "
        "known. "
        if sheet.not_correct
        else ""
    )
    yield (
        f"<h2>What it can show</h2><p>{first}For the second group the sample gives a limit, which "
        f"holds with a confidence of at least {CONFIDENCE:.0%}. It is one-sided and comes from "
        "the exact binomial distribution:</p>"
        f'<table><thead><tr><th scope="col">Wrong among the {count:,} drawn</th>'
        f'<th scope="col">Wrong among all {group:,}, at most</th></tr></thead>'
        f"<tbody>{limits}</tbody></table>"
        "<p>The limit is about the second group alone, not about all verdicts.</p>"
    )


def _rounded_up(share: float) -> str:
    """Return a limit as a percentage.  It is never rounded down: that would say too much."""
    return f"{math.ceil(round(share * 1000, 6)) / 10:.1f}%"


def _shown_rows(title: str, rows: Sequence[Row], first: int) -> Iterator[str]:
    """Yield rows of the sheet under their title, numbered from a first number on, as HTML."""
    if rows:
        yield f"<h2>{title}</h2>"
    for number, row in enumerate(rows, start=first):
        yield _shown_row(number, row)


def _shown_row(number: int, row: Row) -> str:
    """Return a row of the sheet as HTML."""
    decimals = _decimals(row)
    reply = [f"<pre>{escape(row.end)}</pre>" if row.end else "The reply has no text."]
    if row.cut_off:
        reply.append("It was cut off at the length limit.")
    told = (
        (
            "Reference",
            [
                f"<code>{escape(row.reference)}</code>",
                *([f"As decimals: {decimals}"] if decimals else []),
            ],
        ),
        ("End of the reply", reply),
        (
            "Final answer, as the checker took it from the reply",
            [f"<code>{escape(row.answer)}</code>" if row.answer else "None"],
        ),
        (
            "Verdict",
            [f"<b>{OUTCOME_NAMES[row.outcome]}</b>. {escape(row.said)}", *map(escape, row.notes)],
        ),
    )
    listed = "".join(
        f"<dt>{name}</dt>" + "".join(f"<dd>{line}</dd>" for line in lines) for name, lines in told
    )
    picture = f'<img src="{row.picture}" alt="The picture of the question">' if row.picture else ""
    choices = "".join(
        f'<label><input type="radio" name="row-{number}" value="{value}" autocomplete="off"> '
        f"{word}</label>"
        for value, word in (("yes", "Yes"), ("no", "No"))
    )
    return (
        f'<section class="row" id="row-{number}"><h3>{number}. {escape(row.question)}</h3>'
        f'<p class="where">{row.part.capitalize()}, {escape(row.log)}</p>'
        f'<div class="asked">{_question(row.asked)}</div>{picture}<dl>{listed}</dl>'
        f"<fieldset><legend>Is the verdict right?</legend>{choices}"
        '<label>Remark: <input type="text" autocomplete="off"></label></fieldset></section>'
    )


def _question(asked: str) -> str:
    """Return the text that a model was sent as HTML, its instructions on the answer small."""
    pieces, small = [], ""
    for piece in asked.split("\n\n"):
        small = small or (' class="form"' if "\nANSWER:" in piece else "")
        pieces.append(f"<p{small}>{text_with_math(piece)}</p>")
    return "".join(pieces)


def _decimals(row: Row) -> str:
    """Return the numbers of a reference as decimals, or nothing when they would tell no more."""
    if row.kind not in {"number", "tuple", "set"}:
        return ""
    found = browser_check(AnswerSpec(row.kind, row.reference, names=row.names))
    decimals = ", ".join(f"{value:.10g}" for value in found["values"]) if found else ""
    return "" if decimals == row.reference.strip("()") else decimals


def _log_table(logs: Sequence[Mapping[str, str]]) -> str:
    """Return the logs with the digests of their files, as HTML."""
    rows = "".join(
        f'<tr><td class="where">{escape(log["name"])}</td><td class="where">{log["sha256"]}</td>'
        "</tr>"
        for log in logs
    )
    return (
        "<h2>The logs</h2><details><summary>The name of each log and the SHA-256 digest of its "
        'file</summary><table><thead><tr><th scope="col">Log</th><th scope="col">SHA-256</th>'
        f"</tr></thead><tbody>{rows}</tbody></table></details>"
    )
