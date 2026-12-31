"""The published logs of a guide are downloaded, and the commands on the page of the data work.

The guide of this module holds the answers of a simulated model, and a server on this computer
publishes it.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import partial
from html import unescape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from mostlyright import mostlyright_suggestion
from mostlyright.cli import main
from mostlyright.fetch import RESULTS, FetchError, fetch
from mostlyright.log_files import LOG_LIST, listed, log_list
from mostlyright.recheck import SAME_REPORT, SAME_VERDICTS
from mostlyright.visits import OTHER_ROBOTS, reader

from .test_recheck import ask

CODE = "https://github.com/example/guide"


@dataclass
class Served:
    """A folder that a server on this computer publishes, and what it was asked for."""

    folder: Path
    address: str = ""
    asked: list[str] = field(default_factory=list)
    agents: set[str] = field(default_factory=set)


@pytest.fixture
def served(tmp_path: Path) -> Iterator[Served]:
    found = Served(tmp_path / "served")
    found.folder.mkdir()

    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self) -> None:
            found.asked.append(self.path)
            found.agents.add(self.headers["User-Agent"])
            super().do_GET()

        def log_message(self, *args: Any) -> None:
            """Keep the output of the tests short."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(found.folder)))
    found.address = f"http://127.0.0.1:{server.server_port}/"
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield found
    server.shutdown()
    thread.join()
    server.server_close()


def _publish(folder: Path, logs: dict[str, bytes]) -> None:
    """Write files as a guide publishes them.  What a log holds does not matter here."""
    (folder / "logs").mkdir(exist_ok=True)
    for name in RESULTS:
        (folder / name).write_bytes(f"the file {name}".encode())
    for name, data in logs.items():
        (folder / "logs" / name).write_bytes(data)
    entries = [listed(name, data) for name, data in logs.items()]
    (folder / "logs" / LOG_LIST).write_text(log_list(entries), encoding="utf-8")


LOGS = {f"2027-01-0{day}_a.eval": f"log {day}".encode() * 100 for day in range(1, 6)}


def test_every_log_on_the_list_is_downloaded(served: Served, tmp_path: Path) -> None:
    _publish(served.folder, LOGS)
    (served.folder / "logs" / "not-listed.eval").write_bytes(b"x")
    out, said = tmp_path / "copy", []
    # The address may come without the slash at its end.
    assert fetch(served.address.rstrip("/"), out, said.append) == 5
    assert said == ["5 logs, 0 MB"]
    files = {str(path.relative_to(out)): path.read_bytes() for path in out.rglob("*")
             if path.is_file()}  # fmt: skip
    assert files == {
        **{f"logs/{name}": data for name, data in LOGS.items()},
        **{name: f"the file {name}".encode() for name in RESULTS},
        f"logs/{LOG_LIST}": (served.folder / "logs" / LOG_LIST).read_bytes(),
    }
    # The counting of visits does not take the program for a reader of the pages.
    [agent] = served.agents
    assert reader(agent) == OTHER_ROBOTS


def test_a_download_goes_on_where_it_stopped(served: Served, tmp_path: Path) -> None:
    _publish(served.folder, LOGS)
    out = tmp_path / "copy"
    fetch(served.address, out, print)
    names = list(LOGS)
    (out / "logs" / names[1]).unlink()
    (out / "logs" / names[3]).write_bytes(b"half of a l")
    served.asked.clear()
    assert fetch(served.address, out, print) == 5
    again = [path.rpartition("/")[2] for path in served.asked if path.endswith(".eval")]
    assert again == [names[1], names[3]]
    assert {path.name: path.read_bytes() for path in (out / "logs").glob("*.eval")} == LOGS


def test_a_log_that_is_not_the_one_of_the_list_is_refused(
    served: Served, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _publish(served.folder, LOGS)
    name = list(LOGS)[2]
    (served.folder / "logs" / name).write_bytes(b"something else")
    out = tmp_path / "copy"
    assert main(["fetch", served.address, "--out", str(out)]) == 1
    assert f"{name} is not the file that the list gives." in capsys.readouterr().err
    # Neither the log nor a part of it is there, and no list that would vouch for it.
    left = {path.name for path in (out / "logs").iterdir()}
    assert left == set(list(LOGS)[:2])


def test_a_file_that_is_not_there_ends_the_download(
    served: Served, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "copy"
    assert main(["fetch", served.address, "--out", str(out)]) == 1
    # Another try would not help: the address is not the one of a guide with its logs.
    assert capsys.readouterr().err == (
        f"{served.address}logs/{LOG_LIST} is not there. Give the address of the main page of a "
        "guide that publishes its logs.\n"
    )
    assert not out.exists()
    _publish(served.folder, LOGS)
    for lacking in (served.folder / RESULTS[2], served.folder / "logs" / list(LOGS)[1]):
        held = lacking.read_bytes()
        lacking.unlink()
        assert main(["fetch", served.address, "--out", str(out)]) == 1
        path = lacking.relative_to(served.folder).as_posix()
        assert capsys.readouterr().err == (
            f"{served.address}{path} is not there. The guide should have it, so its maker has to "
            "put it there.\n"
        )
        lacking.write_bytes(held)
    # Nor does a folder that cannot be written to end in a trace of the program.
    (tmp_path / "file").write_bytes(b"")
    assert main(["fetch", served.address, "--out", str(tmp_path / "file")]) == 1
    assert capsys.readouterr().err == (
        f"{tmp_path / 'file' / 'logs'} cannot be used: Not a directory. Give another file or "
        "folder.\n"
    )


@pytest.mark.parametrize(
    ("status", "helps"), [(503, True), (429, True), (408, True), (403, False), (401, False)]
)
def test_another_try_is_advised_when_it_can_help(
    served: Served, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int, helps: bool
) -> None:
    monkeypatch.setattr(
        SimpleHTTPRequestHandler, "send_head", lambda self: self.send_error(status, "A reason")
    )
    with pytest.raises(FetchError) as stopped:
        fetch(served.address, tmp_path / "copy", print)
    advice = " Start the command again to go on." if helps else ""
    assert str(stopped.value) == (
        f"{served.address}logs/{LOG_LIST} could not be downloaded: the server says {status} A "
        f"reason.{advice}"
    )


def test_a_connection_that_fails_is_said_in_words(served: Served, tmp_path: Path) -> None:
    """No server listens at the port 1 of this computer."""
    with pytest.raises(FetchError) as stopped:
        fetch("http://127.0.0.1:1/", tmp_path / "copy", print)
    assert str(stopped.value) == (
        f"http://127.0.0.1:1/logs/{LOG_LIST} could not be downloaded: Connection refused. Start "
        "the command again to go on."
    )


def test_no_name_on_a_list_leads_out_of_the_folder(served: Served, tmp_path: Path) -> None:
    _publish(served.folder, LOGS)
    entry = listed("a.eval", b"evil") | {"name": "../../evil.eval"}
    (served.folder / "logs" / LOG_LIST).write_text(log_list([entry]), encoding="utf-8")
    with pytest.raises(FetchError, match="is not a list of logs"):
        fetch(served.address, tmp_path / "copy", print)
    assert not list(tmp_path.rglob("evil.eval")) and not (tmp_path / "copy").exists()


def test_the_command_takes_the_address_of_a_page_on_the_web_only(tmp_path: Path) -> None:
    for wrong in (tmp_path.as_uri(), "example.org", "ftp://example.org/"):
        with pytest.raises(SystemExit):
            main(["fetch", wrong, "--out", str(tmp_path / "copy")])


def test_the_commands_on_the_page_do_what_it_says(
    served: Served,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logs = tmp_path / "logs"
    ask(logs, "careless", tests=(mostlyright_suggestion,))
    ask(logs, "careless", limit=30, max_tokens=900)
    ask(logs, "steady", limit=30)
    arguments = ["report", str(logs), "--out", str(served.folder), "--publish-logs"]
    assert main([*arguments, "--code-link", CODE, "--address", served.address]) == 0
    page = (served.folder / "data" / "index.html").read_text(encoding="utf-8")
    [told] = re.findall(r'<section class="part" id="check-it-yourself">.*?</section>', page, re.S)
    frames = re.findall(r'<pre class="prompt-words commands">(.*?)</pre>', told, re.DOTALL)
    commands = [unescape(line) for frame in frames for line in frame.splitlines()]
    assert commands == [
        f"git clone {CODE}",
        "cd guide",
        "uv run mostlyright verify-edition demo",
        f"uv run mostlyright fetch {served.address} --out copy",
        "uv run mostlyright recheck copy/logs --report copy/report.json",
    ]
    # They run one after the other in one folder, with nothing else at hand.
    shutil.rmtree(logs)
    clone = tmp_path / "guide"
    clone.mkdir()
    monkeypatch.chdir(clone)
    for command in commands[2:]:
        capsys.readouterr()
        assert command.startswith("uv run mostlyright ")
        assert main(command.split()[3:]) == 0, command
    assert capsys.readouterr().out.splitlines()[-2:] == [SAME_VERDICTS, SAME_REPORT]
    last = unescape(re.sub(r"<[^>]+>", "", told))
    assert f"ends with the lines “{SAME_VERDICTS}” and “{SAME_REPORT}”" in last
    count = len(list((served.folder / "logs").glob("*.eval")))
    assert count == 4 and f"Download the results and the {count} logs (" in last
    for file in (served.folder / "logs").iterdir():
        there = clone / "copy" / "logs" / file.name
        assert _digest(there) == _digest(file)


def _digest(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()
