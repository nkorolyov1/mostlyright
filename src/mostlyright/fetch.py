"""Download the published logs of a guide and the results beside them.

The guide publishes a list of its logs with their digests (see `log_files`).  `fetch` reads
that list, downloads every log on it and keeps a log only when its file has the digest of the
list.  Nothing is sent but the requests for these files.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
from collections.abc import Callable
from http import HTTPStatus
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .log_files import LOG_LIST, read_log_list
from .naming import PROGRAM
from .report import ANSWERS_FILE

#: The results that lie beside the folder of the logs: for programs, as text, and every answer.
RESULTS = ("report.json", "report.md", ANSWERS_FILE)
#: How long to wait for the server, in seconds.
_PATIENCE = 60
#: After how many logs the command says how far it is.
_STEP = 25
#: What a server says when a file is not there, and what it says when another try can help,
#: beside its own failures, which are all from 500 on.
_NOT_THERE = {HTTPStatus.NOT_FOUND, HTTPStatus.GONE}
_LATER = {HTTPStatus.REQUEST_TIMEOUT, HTTPStatus.TOO_MANY_REQUESTS}


class FetchError(Exception):
    """The published files could not be downloaded as their list gives them."""


def fetch(address: str, out: Path, say: Callable[[str], None]) -> int:
    """Download the logs of a guide, their list and the results into a folder.

    A log that is there already with the digest of the list stays, so a download that was
    stopped goes on where it stopped when it is started again.

    Args:
        address: the public address of the main page of the guide.
        out: the folder; the logs go into its folder `logs`.
        say: gets a line of text on how far the download is.

    Returns:
        How many logs are on the list; all of them are then in the folder.

    Raises:
        FetchError: a file cannot be downloaded, or it is not the one of the list.
    """
    base = address if address.endswith("/") else f"{address}/"
    listing = _get(
        f"{base}logs/{LOG_LIST}",
        "Give the address of the main page of a guide that publishes its logs",
    )
    lacking = "The guide should have it, so its maker has to put it there"
    try:
        entries = read_log_list(listing)
    except ValueError as problem:
        raise FetchError(f"{base}logs/{LOG_LIST} is not a list of logs: {problem}") from None
    folder = out / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    size = sum(entry["bytes"] for entry in entries) / 1e6
    say(f"{len(entries):,} log{'s' * (len(entries) != 1)}, {size:,.0f} MB")
    for name in RESULTS:
        _put(out / name, _get(f"{base}{name}", lacking))
    for number, entry in enumerate(entries, start=1):
        target = folder / entry["name"]
        if not (target.is_file() and _digest(target.read_bytes()) == entry["sha256"]):
            data = _get(f"{base}logs/{quote(entry['name'])}", lacking)
            if _digest(data) != entry["sha256"]:
                raise FetchError(
                    f"{entry['name']} is not the file that the list gives. The guide may have "
                    "been written anew in the meantime: start the command again."
                )
            _put(target, data)
        if number % _STEP == 0 and number < len(entries):
            say(f"{number:,} logs done")
    _put(folder / LOG_LIST, listing)
    return len(entries)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _put(path: Path, data: bytes) -> None:
    """Write a file whole, so that a download that is stopped leaves no part of one."""
    partial = path.with_name(f".{path.name}.partial")
    try:
        partial.write_bytes(data)
        os.replace(partial, path)
    except OSError as problem:
        with contextlib.suppress(OSError):
            partial.unlink()
        raise OSError(problem.errno, problem.strerror, str(path)) from None


def _get(address: str, not_there: str) -> bytes:
    """Return the file at an address; `not_there` says what to do when the server has none."""
    request = Request(address, headers={"User-Agent": f"{PROGRAM} fetch"})
    try:
        with urlopen(request, timeout=_PATIENCE) as answer:
            return bytes(answer.read())
    except HTTPError as problem:
        if problem.code in _NOT_THERE:
            raise FetchError(f"{address} is not there. {not_there}.") from None
        why = f"the server says {problem.code} {problem.reason}"
        again = problem.code >= HTTPStatus.INTERNAL_SERVER_ERROR or problem.code in _LATER
    except (OSError, HTTPException) as problem:
        # What urlopen says of a connection that failed is wrapped in an error of its own.
        inner = getattr(problem, "reason", problem)
        why, again = str(getattr(inner, "strerror", None) or inner), True
    except ValueError as problem:
        why, again = str(problem), False
    advice = " Start the command again to go on." if again else ""
    raise FetchError(f"{address} could not be downloaded: {why}.{advice}")
