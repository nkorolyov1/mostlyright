"""Put the results of a guide into one folder that can be kept and archived.

The files of a guide change with every answer that comes in.  `freeze` takes a guide that
`mostlyright report` has written and moves what holds its results into a folder of their own:
the reports, every answer, the questions and the logs.  A text beside them says what they are
and how they were made, and a list gives the SHA-256 digest of every other file.  When a log or
a file of questions is missing there is no such folder.  `not_as_listed` looks before that
whether the logs are the ones that were published.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import textwrap
from collections.abc import Collection, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, NamedTuple

from .fetch import RESULTS
from .log_files import (
    HEADERS,
    LOG_LIST,
    begun_after,
    documents,
    find_list,
    log_header,
    log_paths,
    read_log_list,
)
from .naming import NAME, PROGRAM, TITLE
from .page import citation, edition_address, long_date, names_list
from .report import (
    ANSWERS_FILE,
    EDITIONS,
    INDEPENDENCE_NOTE,
    NOT_READ,
    REPLIES_NOTE,
    utc_day,
)
from .site import LICENCE, LICENCE_LINK, where_drawn

#: The text that says what the folder is, and the list of the digests of its files.
READ_ME, DIGESTS = "README.txt", "SHA256SUMS"
#: The folders that a snapshot takes from a guide, beside its reports.
_FOLDERS = ("logs", "editions")
_WIDTH = 78
_DOCUMENTS = (
    "What the keys and the columns mean is written in docs/DATA.md, and how the results are "
    "measured in docs/METHOD.md, two documents of the program."
)


class SnapshotError(Exception):
    """The results cannot be put into a folder of their own."""


class Frozen(NamedTuple):
    """What a snapshot holds, in numbers, and the logs at hand that it does not hold."""

    logs: int
    answers: int
    left_out: int


def not_as_listed(logs: Path, until: str | None = None) -> list[str]:
    """Say what in a folder of logs is not as the list of the published logs beside them says.

    Every log must be the file that the list gives, as `fetch` keeps it.  With until, a day,
    the folder may lack the logs of later days.  Without a list there is nothing to compare,
    and nothing is returned.

    Raises:
        ValueError: there is a list, and it cannot be read.
    """
    file = find_list(logs)
    if file is None:
        return []
    listed = {entry["name"]: entry for entry in read_log_list(file.read_bytes())}
    said = []
    for path in log_paths(logs):
        entry = listed.pop(path.name, None)
        if entry is None:
            said.append(f"{path.name} is not on the list")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            said.append(f"{path.name} is not the file that the list gives")
    said += [
        f"{name} is on the list and not in the folder"
        for name in listed
        if until is None or not begun_after(name, until)
    ]
    return sorted(said)


def freeze(guide: Path, folder: Path) -> Frozen:
    """Move the results of a guide into a new folder, with a text and a list of digests.

    Args:
        guide: the folder of a guide that was written with its logs and its pages.  Its other
            files stay there.
        folder: the new folder.

    Raises:
        SnapshotError: simulated models answered in the guide, or a log or the questions of an
            edition are missing.
    """
    data = json.loads((guide / "report.json").read_bytes())
    if data["simulated"] != "none":
        raise SnapshotError("simulated models answered in it, and their answers are no results")
    logs = read_log_list((guide / "logs" / LOG_LIST).read_bytes())
    names, used = {log["name"] for log in logs}, {*_values(data, "log_files")}
    _look_for_gaps(data, guide, used - names)
    folder.mkdir()
    for name in (*RESULTS, *_FOLDERS):
        (guide / name).rename(folder / name)
    table = gzip.decompress((folder / ANSWERS_FILE).read_bytes()).decode("utf-8")
    answers = sum(1 for _ in csv.reader(io.StringIO(table))) - 1
    newest = _newest(folder / "logs", used)
    (folder / READ_ME).write_text(read_me(data, logs, answers, newest), encoding="utf-8")
    (folder / DIGESTS).write_text(_digests(folder), encoding="utf-8")
    left_out = {item["log"] for item in data["skipped"]} - names
    return Frozen(len(logs), answers, len(left_out))


def _values(found: Any, key: str) -> Iterator[Any]:
    """Yield every entry of the lists that a report.json holds under a key, in any part of it."""
    if isinstance(found, dict):
        for name, value in found.items():
            yield from value if name == key else _values(value, key)
    elif isinstance(found, list):
        for value in found:
            yield from _values(value, key)


def _look_for_gaps(data: Mapping[str, Any], guide: Path, missing: Collection[str]) -> None:
    """Stop when the folder would lack a log or the questions of an edition.

    `missing` are the logs that the results use and that were not published with them.
    """
    unread = [item["log"] for item in data["skipped"] if item["why"].startswith(NOT_READ)]
    if unread:
        it, its, whole = (
            ("it", "its place", "a whole copy")
            if len(unread) == 1
            else ("them", "their places", "whole copies")
        )
        raise SnapshotError(
            f"{names_list(unread)} {NOT_READ}. Damage or a run that is still writing {it} can be "
            f"the reason: wait, put {whole} in {its}, or take {it} out of the folder"
        )
    if missing:
        raise SnapshotError(
            f"{names_list(sorted(missing))} went missing from the folder of the logs while the "
            "results were made. Start the command again when all the logs are there"
        )
    digests: dict[str, str] = {}
    for part in ("", *EDITIONS):
        condition = (data.get(part) or {} if part else data).get("condition")
        if condition is None:
            continue
        name, digest = condition["edition"], condition["edition_sha256"]
        if digests.setdefault(name, digest) != digest:
            raise SnapshotError(
                f"two editions have the name {name}, and the folder can hold the questions of "
                "one alone. Give one of them another name"
            )
        file = guide / (edition_address(name) or "")
        if not file.is_file():
            raise SnapshotError(
                f"the questions of edition {name} are missing: this program does not hold the "
                "edition with which the logs were made. Use the version of the program that does"
            )


def _newest(logs: Path, used: Collection[str]) -> str:
    """Return the day (UTC) on which the newest of the logs behind the results was begun."""
    return max(
        utc_day(str(log_header(documents((logs / name).read_bytes(), HEADERS))["eval"]["created"]))
        for name in used
    )


def _digests(folder: Path) -> str:
    """Return the list of the digests of all files in a folder, as `sha256sum -c` reads it."""
    names = sorted(
        path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()
    )
    return "".join(
        f"{hashlib.sha256((folder / name).read_bytes()).hexdigest()}  {name}\n"
        for name in names
        if name != DIGESTS
    )


def read_me(
    data: Mapping[str, Any], logs: Sequence[Mapping[str, Any]], answers: int, newest: str
) -> str:
    """Return the text that says what a snapshot is, for a reader who has nothing but the folder.

    Args:
        data: its report.json, which was written with the pages of the guide.
        logs: the list of its logs.
        answers: how many answers the results count.
        newest: the day (UTC) on which the newest log behind the results was begun.
    """
    about, day = data["about"], data["about"]["day"]
    title = f"{NAME}: results and logs of {long_date(day)}"
    held = [*_files(logs, answers), "", *_paragraphs(*_where(data), _DOCUMENTS)]
    parts = [
        (title, "=", []),
        ("What this is", "-", _paragraphs(*_what(data, newest))),
        ("What is in it", "-", held),
        ("How it was made", "-", _paragraphs(*_made(about))),
        ("How to check it", "-", _checks(data)),
        ("The licence", "-", _paragraphs(*_licence(data))),
        ("How to cite it", "-", _paragraphs(_cited(data))),
        ("The models", "-", _paragraphs(REPLIES_NOTE, INDEPENDENCE_NOTE)),
    ]
    lines = []
    for heading, rule, body in parts:
        lines += [heading, rule * len(heading), "", *body, *([""] if body else [])]
    return "\n".join(lines).rstrip("\n") + "\n"


def _paragraphs(*texts: str) -> list[str]:
    """Return texts as lines of a page, with an empty line between two of them."""
    lines: list[str] = []
    for text in texts:
        lines += [""] * bool(lines)
        lines += textwrap.wrap(text, _WIDTH, break_long_words=False, break_on_hyphens=False)
    return lines


def _what(data: Mapping[str, Any], newest: str) -> Iterator[str]:
    """Yield what the folder holds and from which logs its results come."""
    about, until = data["about"], data.get("until")
    yield f"{TITLE}."
    if until is not None:
        which = (
            f"the logs that were begun by the end of {long_date(until)} (UTC), with every answer "
            "in them"
        )
    else:
        which = (
            f"the logs that were at hand on {long_date(about['day'])} (UTC). The newest log behind "
            f"them was begun on {long_date(newest)}"
        )
    yield f"This folder holds the results of the guide {NAME} from {which}."
    if about.get("address"):
        yield (
            "The results on the pages of the guide change when new answers come in; the ones in "
            f"this folder stay as they are. The guide: {about['address']}"
        )


def _files(logs: Sequence[Mapping[str, Any]], answers: int) -> list[str]:
    """Return the files of the folder with what each holds, in two columns."""
    unused = sum("not_in_the_tables" in log for log in logs)
    counted = (
        f"; from {unused} of them the results count no answer, and the list says why"
        if unused
        else ""
    )
    several = "s" * (len(logs) != 1)
    entries = (
        ("report.json", "every number of the results, for programs"),
        ("report.md", "the same results as text"),
        (ANSWERS_FILE, f"every answer that the results count, {answers:,} in all, one on a line"),
        ("editions/", "the questions of each edition with their right answers, one file for each"),
        (
            "logs/",
            f"{len(logs):,} log{several} of the runs, with each question, the reply of the model "
            f"and the verdict{counted}",
        ),
        (f"logs/{LOG_LIST}", "the list of the logs, with two digests of each"),
        (DIGESTS, "the SHA-256 digest of every other file"),
    )
    width = max(len(name) for name, _ in entries) + 4
    return [
        line
        for name, words in entries
        for line in textwrap.wrap(
            words, _WIDTH, initial_indent=f"  {name}".ljust(width), subsequent_indent=" " * width
        )
    ]


def _where(data: Mapping[str, Any]) -> Iterator[str]:
    """Yield where the questions stand that are in no file of an edition."""
    drawn = where_drawn([name for name in ("pictures", "graphs") if data.get(name) is not None])
    if drawn:
        yield drawn
    if sent_in := _sent_in(data):
        yield f"report.json holds {names_list(list(sent_in))}, with their right answers."


def _sent_in(data: Mapping[str, Any]) -> dict[str, list[tuple[str, str]]]:
    """Return what others sent in, in words, each with the names and digests of its editions."""
    readers, courses = data.get("readers"), data.get("courses")
    given = {
        "readers' questions": (readers or {}).get("batches") or [],
        "the exercises of the courses": courses or [],
    }
    return {
        words: [(str(one["edition"]), str(one["edition_sha256"])) for one in found]
        for words, found in given.items()
        if found
    }


def _made(about: Mapping[str, Any]) -> Iterator[str]:
    """Yield which program wrote the folder, and what it changed in the logs."""
    program = about["program"]
    yield (
        f'With the command "{PROGRAM} snapshot", version {program["version"]}. It made the '
        "reports and the table of the answers from the logs. No model was asked for it."
    )
    if program.get("code"):
        yield f"The program: {program['code']}"
    if program.get("doi"):
        # The one that wrote this folder need not be among them.
        yield (
            "The released versions of the program are archived under "
            f"https://doi.org/{program['doi']}"
        )
    yield (
        "In the logs, the account identifiers that providers write into their error messages are "
        "left out; nothing else is changed."
    )


def _checks(data: Mapping[str, Any]) -> list[str]:
    """Return the two commands that check the folder, each with what it does.

    A report with questions that readers or teachers sent in can be made again only by a
    program that holds their files.
    """
    from .recheck import packaged

    absent = [
        words
        for words, editions in _sent_in(data).items()
        if any(packaged(*edition) is None for edition in editions)
    ]
    does = (
        "gives every reply to the answer checker again and says which verdicts differ. The "
        "reports cannot be made again with it, because the program does not hold the files with "
        f"{names_list(absent)}."
        if absent
        else "gives every reply to the answer checker again, and makes the reports and the table "
        "of the answers again from the logs. It says where anything differs."
    )
    return [
        f"  sha256sum -c {DIGESTS}",
        "",
        *_paragraphs("compares every other file with its digest."),
        "",
        f"  {PROGRAM} recheck logs{'' if absent else ' --report report.json'}",
        "",
        *_paragraphs(does),
    ]


def _licence(data: Mapping[str, Any]) -> Iterator[str]:
    """Yield the licence of the folder and what it does not cover."""
    yield (
        "The questions, the reports, the table of the answers and the logs are published under "
        f"the {LICENCE}, {LICENCE_LINK}"
    )
    yield (
        "The licence covers what the guide holds rights in: the questions, the outcomes and the "
        "rest of the logs. The replies were generated by AI models, and their reuse can also "
        "depend on the terms of the maker of the model."
    )
    if data.get("readers") is not None:
        yield (
            "Readers' questions belong to their senders, who have published them under the "
            "licence CC BY 4.0."
        )
    if data.get("courses") is not None:
        yield (
            "The exercises of a course belong to its sender, who has published them under the "
            "licence CC BY 4.0."
        )


def _cited(data: Mapping[str, Any]) -> str:
    """Return how to cite the results."""
    about = data["about"]
    found = citation(
        author=about.get("author"),
        day=about["day"],
        edition=data["condition"]["edition"],
        method=data["method_version"],
        address=about.get("address"),
    )
    return f"{found.words} {found.address}".strip()
