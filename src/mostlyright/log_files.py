"""The files of the logs: what a log holds, its digests, and the list of the published logs.

A log of Inspect is a zip file of JSON documents, one for every question that was asked, or
one JSON file.  Inspect reads it into objects of its own, which takes minutes for all the
logs of the guide; the functions here read the documents as they are.

The list of the published logs lies beside them (`LOG_LIST`).  It gives two digests of every
log: the one of its file, and the one of what the file holds (see `content_digest`).  The
copy of a log that named an account of a provider is packed again whenever the pages are
written (see `cli._copy_log`), and another version of the library that packs it can give the
file other bytes.  What it holds stays the same, and so does the second digest.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from pathlib import Path, PureWindowsPath
from typing import IO, Any
from urllib.parse import unquote

# Inspect packs its logs with Zstandard.  The module zipfile reads that from Python 3.14 on;
# for the versions before, loading Inspect's own reader of logs teaches it to.
import inspect_ai.log  # ruff: ignore[unused-import]

from .naming import EARLIER_PROGRAM, PROGRAM

#: What is said of a file that cannot be unpacked, or whose documents are cut short.
DAMAGED = "the file is damaged or incomplete"

#: The documents of a log, unpacked, each with its entry in the zip file.  A log that is one
#: JSON file is one document without an entry.
Documents = list[tuple[zipfile.ZipInfo | None, bytes]]

#: The name of the list of the published logs, in the folder that holds them.
LOG_LIST = "manifest.json"
LOG_LIST_FORMAT = 1

#: What the list says of itself, so that a reader can compute its digests without the program.
_ABOUT = (
    "The published logs. sha256 is the SHA-256 digest of the file. content_sha256 is the "
    "digest of what it holds, however it was packed: the SHA-256 digest of a text with one "
    "line for each document in the log, in the order of their names; a line is the SHA-256 "
    "digest of the unpacked document, two spaces, its name and a line feed. samples counts "
    "the questions that were asked in the log, and answers those of its answers that the "
    "tables count; not_in_the_tables says why a log has none."
)


class LogError(ValueError):
    """A file cannot be read as a log, or as the list of the logs; the text says why."""


#: The names that Inspect gives to logs in the JSON format begin with the time of the run.
_STAMPED = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}[:-]\d{2}[:-]\d{2}.*\.json")


def is_log(name: str) -> bool:
    """Tell by its name whether a file is a log, as Inspect does."""
    return name.endswith(".eval") or _STAMPED.fullmatch(name) is not None


def begun_after(name: str, day: str) -> bool:
    """Tell by the name of a log, which begins with its time in UTC, whether it is of a later day.

    A name without a time does not say it, and the answer is then no.
    """
    found = re.match(r"\d{4}-\d{2}-\d{2}(?=T)", name)
    return found is not None and found[0] > day


def log_paths(place: Path) -> list[Path]:
    """Return the logs in a folder and in the folders under it, or the one log given."""
    if place.is_file():
        return [place]
    return sorted(path for path in place.rglob("*") if path.is_file() and is_log(path.name))


#: The documents in which a log says what was run.  One that was never finished has the second.
HEADERS = ("header.json", "_journal/start.json")


def documents(data: bytes, only: Collection[str] = ()) -> Documents:
    """Return the documents in a log, given the bytes of its file.

    With `only`, names of documents such as `HEADERS`, the others are not unpacked.

    Raises:
        LogError: the file is damaged, or it was not written to its end.
    """
    found = _unpacked(io.BytesIO(data), lambda name: not only or name in only)
    if found is not None:
        return found
    if not data.lstrip().startswith(b"{"):
        raise LogError(DAMAGED)
    return [(None, data)]


def local_file(address: str) -> Path:
    """Return the path of a log for which Inspect gives an address, such as file:///logs/a.eval.

    Inspect writes a path into an address as it stands, or with signs such as a space encoded.
    Of a log that is not on this computer the result is no file.
    """
    place = address.removeprefix("file://")
    return found if (found := Path(place)).is_file() else Path(unquote(place))


def check(file: Path, *, answers: bool = False) -> None:
    """Raise a LogError when what a report takes from a log is damaged.

    Inspect's reader does not compare a document with the checksum that stands beside it in the
    file.  With one bit changed, an answer or the name of the task could be another one, and
    nobody would know.  Compared here is what the log says of its run or, with `answers`,
    everything but the questions themselves.  A log that is one JSON file has no checksums, and
    of a log that is not on this computer nothing is said.
    """
    if not file.is_file():
        return
    with file.open("rb") as log:
        found = _unpacked(log, lambda name: name in HEADERS or (answers and not _is_sample(name)))
    if found is None and file.suffix == ".eval":
        raise LogError(DAMAGED)


def _unpacked(file: IO[bytes], wanted: Callable[[str], bool]) -> Documents | None:
    """Return the documents in a zip file whose names are wanted, or None when it is no zip file.

    Raises:
        LogError: one of them is not as its checksum says, or the file is damaged in another way.
    """
    try:
        if not zipfile.is_zipfile(file):
            return None
        with zipfile.ZipFile(file) as log:
            entries = log.infolist()
            # Inspect writes no comments.  A damaged length of one hides the entries after it.
            if any(info.comment for info in entries):
                raise LogError(DAMAGED)
            return [(info, log.read(info)) for info in entries if wanted(info.filename)]
    except Exception as problem:  # zipfile and what unpacks for it fail in many ways
        raise LogError(DAMAGED) from problem


def _read_json(data: bytes) -> Any:
    """Return what a document of a log says; one that is cut short raises a LogError."""
    try:
        return json.loads(data)
    except (ValueError, RecursionError) as problem:
        raise LogError(DAMAGED) from problem


def why_unreadable(problem: Exception) -> str:
    """Say in a few words why a log cannot be used, given what reading or judging it raised."""
    if isinstance(problem, LogError):
        return str(problem)
    if isinstance(problem, OSError):
        return problem.strerror or str(problem)
    # The first line has the kind of the mistake; Pydantic gives a line for every value too.
    said = "".join(str(problem).splitlines()[:1])
    kind = type(problem).__name__
    return f"it is not as a log of the guide is ({kind}{f': {said}' if said else ''})"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def content_digest(found: Documents) -> str:
    """Return the digest of what a log holds, however it was packed (see `_ABOUT`).

    A log that is one JSON file has the digest of the file.
    """
    lines = sorted((info.filename, _sha256(data)) for info, data in found if info is not None)
    if not lines:
        return _sha256(b"".join(data for _, data in found))
    return _sha256("".join(f"{digest}  {name}\n" for name, digest in lines).encode("utf-8"))


def log_header(found: Documents) -> dict[str, Any]:
    """Return what a log says of its run: under `eval` its task, its model and its settings.

    A log that was never finished says it in the document with which it began.

    Raises:
        LogError: the documents are not those of a log.
    """
    named = {info.filename: data for info, data in found if info is not None}
    packed = [named[name] for name in HEADERS if name in named]
    header = None
    if packed or not named:
        header = _read_json(packed[0] if packed else b"".join(data for _, data in found))
    if not isinstance(header, dict) or not isinstance(header.get("eval"), dict):
        raise LogError("it is not a log of Inspect")
    return header


def log_samples(found: Documents) -> Iterator[dict[str, Any]]:
    """Yield the questions that were asked in a log, each with the reply and its scores."""
    for info, data in found:
        if info is None:
            yield from _read_json(data).get("samples") or ()
        elif _is_sample(info.filename):
            yield _read_json(data)


def _is_sample(name: str) -> bool:
    return name.startswith("samples/") and name.endswith(".json")


def attached_text(found: str, attached: Mapping[str, str]) -> str:
    """Return a text of a question in a log, or the address that holds its picture.

    Inspect stores a long text or a picture apart from its question, among the attachments.
    """
    return attached.get(found.removeprefix("attachment://"), found)


def log_records(found: Documents) -> list[dict[str, Any]] | None:
    """Return the short records of the questions in a log, from which a report is made.

    Inspect writes them beside the questions themselves, so that a program need not read every
    reply: the scores, the tokens and what tells one question from another.  A log that is one
    JSON file has none, and the result is None.  A log that was never finished has them in
    pieces.
    """
    named = {info.filename: data for info, data in found if info is not None}
    if not named:
        return None
    pieces = (
        [named["summaries.json"]]
        if "summaries.json" in named
        else [data for name, data in named.items() if name.startswith("_journal/summaries/")]
    )
    return [record for data in pieces for record in _read_json(data)]


def task_of(header: Mapping[str, Any]) -> str:
    """Return the task of a log by the name that it has today (see `naming`)."""
    name = str(header["eval"].get("task", "")).rsplit("/", maxsplit=1)[-1]
    if name.startswith(EARLIER_PROGRAM):
        return PROGRAM + name.removeprefix(EARLIER_PROGRAM)
    return name


def listed(name: str, data: bytes, found: Documents | None = None) -> dict[str, Any]:
    """Return what the list says of a log: its name, its size, its digests and its run.

    `data` are the bytes of its file, and `found` the documents in it when they were read
    already.  Of a file that cannot be read as a log the list says no more than its name, its
    size and its digests, and both digests are then the one of the file.
    """
    entry = {"name": name, "bytes": len(data), "sha256": _sha256(data)}
    try:
        found = documents(data) if found is None else found
        header = log_header(found)
        return entry | {
            "content_sha256": content_digest(found),
            "task": task_of(header),
            "edition": str((header["eval"].get("metadata") or {}).get("edition", "")),
            "model": str(header["eval"].get("model", "")),
            "samples": sum(1 for _ in log_samples(found))
            if found[0][0] is None
            else sum(info is not None and _is_sample(info.filename) for info, _ in found),
        }
    except (LogError, AttributeError, TypeError):
        return entry | {"content_sha256": entry["sha256"]}


def find_list(place: Path) -> Path | None:
    """Return the list of the published logs that belongs to a log or to a folder, or None.

    It lies beside the log, or in the folder.  When a folder has none and its folder `logs` has
    one, as a copy of the published results does, it is that one.
    """
    folders = [place, place / "logs"] if place.is_dir() else [place.parent]
    return next((file for folder in folders if (file := folder / LOG_LIST).is_file()), None)


def log_list(entries: Sequence[Mapping[str, Any]]) -> str:
    """Return the text of the list of the published logs."""
    listing = {"format": LOG_LIST_FORMAT, "about": _ABOUT, "logs": list(entries)}
    return json.dumps(listing, ensure_ascii=False, indent=1) + "\n"


def read_log_list(text: str | bytes) -> list[dict[str, Any]]:
    """Return the entries of a list of published logs.

    Raises:
        LogError: the text is no such list, or a name in it could lead out of its folder.
    """
    try:
        listing = json.loads(text)
    except (ValueError, RecursionError):
        raise LogError("it is not a file in the JSON format") from None
    entries = listing.get("logs") if isinstance(listing, dict) else None
    if not isinstance(entries, list) or listing.get("format") != LOG_LIST_FORMAT:
        raise LogError(f"it is not a list of logs of format {LOG_LIST_FORMAT}")
    for entry in entries:
        given = entry if isinstance(entry, dict) else {}
        texts = [given.get(key) for key in ("name", "sha256", "content_sha256")]
        if not all(isinstance(text, str) for text in texts) or type(given.get("bytes")) is not int:
            raise LogError("an entry of the list lacks a name, a size or a digest")
        # Read as on Windows, a name with a slash of either kind or with a drive is a path.
        if PureWindowsPath(entry["name"]).name != entry["name"] or not is_log(entry["name"]):
            raise LogError(f"the list names {entry['name']!r}, which is not the name of a log")
    return entries
