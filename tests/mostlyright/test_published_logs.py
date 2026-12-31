"""What is published beside the pages: the logs and their list, and a table with every answer.

A log that was published stays published, and the page of the data says what the files hold and
how a reader can check the results.  Every reply in this module is made by a simulated model,
and every question of a reader or a teacher is invented.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
import shutil
import tempfile
import zipfile
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import pytest

from mostlyright import (
    cli,
    mostlyright_graphs,
    mostlyright_pictures,
    mostlyright_suggestion,
    recheck,
)
from mostlyright import report as report_module
from mostlyright import site as site_module
from mostlyright.cli import main
from mostlyright.edition import build_edition, write_edition
from mostlyright.log_files import (
    LOG_LIST,
    documents,
    is_log,
    listed,
    log_list,
    log_samples,
    read_log_list,
)
from mostlyright.page import OTHERS, Site
from mostlyright.report import (
    ANSWER_PARTS,
    ANSWERS_FILE,
    EDITIONS,
    AnswerRow,
    Report,
    ReportError,
    collect,
)
from mostlyright.site import Published, render_site

from . import test_courses as courses
from . import test_readers as readers
from .test_recheck import ACCOUNT, ask, rewrite

CODE = "https://github.com/example/guide"
ADDRESS = "https://example.org/guide/"


def publish(logs: Path, out: Path, *more: str | Path) -> dict[str, dict[str, Any]]:
    """Write a guide with its logs, and return the entries of their list by their names."""
    arguments = ["report", logs, "--out", out, "--publish-logs", "--code-link", CODE]
    assert main([str(argument) for argument in (*arguments, "--address", ADDRESS, *more)]) == 0
    entries = read_log_list((out / "logs" / LOG_LIST).read_text(encoding="utf-8"))
    names = [entry["name"] for entry in entries]
    assert names == sorted(path.name for path in (out / "logs").iterdir() if is_log(path.name))
    return {entry["name"]: entry for entry in entries}


def answers(out: Path) -> list[dict[str, str]]:
    """Return the lines of the published table of the answers."""
    text = gzip.decompress((out / ANSWERS_FILE).read_bytes()).decode("utf-8")
    found = csv.DictReader(io.StringIO(text, newline=""))
    assert tuple(found.fieldnames or ()) == AnswerRow._fields
    return list(found)


def data_page(out: Path) -> str:
    return (out / "data" / "index.html").read_text(encoding="utf-8")


def part(page: str, name: str) -> str:
    """Return a part of a page by its name, or nothing when the page has no such part."""
    found = re.findall(rf'<section class="part[^"]*" id="{name}">.*?</section>', page, re.DOTALL)
    assert len(found) < 2
    return found[0] if found else ""


def part_names(page: str) -> list[str]:
    """Return the names of the parts of a page: they stand on the part or on its heading."""
    return re.findall(r'<(?:section class="part"|h2) id="([^"]+)"', page)


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A simulated model at two efforts, one of them in two logs, and in one further test.

    One request failed, with an error that names an account.
    """
    folder = tmp_path_factory.mktemp("logs")
    ask(folder, "steady", limit=70)
    ask(folder, "steady", fails=1)
    ask(folder, "steady", limit=20, reasoning_effort="high")
    ask(folder, "careless", tests=(mostlyright_suggestion,))
    return folder


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory, logs: Path) -> Path:
    out = tmp_path_factory.mktemp("site")
    publish(logs, out)
    return out


# --------------------------------------------------------------------------
# The table of the answers
# --------------------------------------------------------------------------


def test_the_table_has_a_line_for_every_answer_that_the_results_count(site: Path) -> None:
    rows = answers(site)
    report = json.loads((site / "report.json").read_text(encoding="utf-8"))
    counted = Counter((row["part"], row["model"], row["effort"]) for row in rows)
    assert counted == {
        **{("guide", m["model"], m["effort"]): m["overall"]["scored"] for m in report["models"]},
        **{
            ("suggestion", m["model"], m["effort"]): m["scored"]
            for m in report["suggestion"]["models"]
        },
    }
    # Every question counts once in a run, also when two logs have an answer to it.
    keys = [(row["part"], row["model"], row["effort"], row["question"]) for row in rows]
    assert len(set(keys)) == len(keys)
    for model in report["models"]:
        mine = [row for row in rows if row["part"] == "guide" and row["model"] == model["model"]]
        mine = [row for row in mine if row["effort"] == model["effort"]]
        for outcome in ("correct", "incorrect", "declined", "invalid"):
            there = sum(row["outcome"] == outcome for row in mine)
            assert there == model["overall"][outcome]["count"], (model["row"], outcome)
        assert {row["log"] for row in mine} == set(model["log_files"])
    took = sum(row["took"] == "yes" for row in rows)
    assert took == sum(model["took"]["count"] for model in report["suggestion"]["models"])
    assert {row["took"] for row in rows if row["part"] == "guide"} == {""}


def test_a_line_says_what_its_log_holds(site: Path) -> None:
    held = {}
    for log in (site / "logs").glob("*.eval"):
        for sample in log_samples(documents(log.read_bytes())):
            held[log.name, sample["id"]] = sample
    for row in answers(site):
        sample = held[row["log"], row["question"]]
        score, metadata = sample["scores"]["answer_check"], sample["metadata"]
        assert row["outcome"] == score["metadata"]["outcome"]
        assert row["reason"] == score["metadata"]["reason"]
        assert row["answer"] == " ".join((score.get("answer") or "").split())
        told = (row["edition"], row["subject"], row["type"], int(row["level"]))
        assert told == tuple(metadata[key] for key in ("edition", "subject", "template", "level"))


def test_the_lines_come_in_a_fixed_order_and_the_file_has_no_time(
    logs: Path, site: Path, tmp_path: Path
) -> None:
    rows = answers(site)
    order = [
        (ANSWER_PARTS.index(row["part"]), row["edition"], row["model"], row["effort"] != "high",
         row["question"])
        for row in rows
    ]  # fmt: skip
    assert order == sorted(order)
    publish(logs, tmp_path)
    for name in (ANSWERS_FILE, f"logs/{LOG_LIST}"):
        assert (tmp_path / name).read_bytes() == (site / name).read_bytes(), name


def test_the_table_is_the_same_file_whichever_python_packs_it(
    logs: Path, site: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The tenth byte of a gzip file names the system, and versions of Python differ in it."""
    pack = gzip.compress
    before = (site / ANSWERS_FILE).read_bytes()
    assert before[9] == 255
    for system in (3, 255):
        monkeypatch.setattr(
            gzip,
            "compress",
            lambda data, *, mtime, system=system: (
                pack(data, mtime=mtime)[:9] + bytes([system]) + pack(data, mtime=mtime)[10:]
            ),
        )
        publish(logs, tmp_path / str(system))
        assert (tmp_path / str(system) / ANSWERS_FILE).read_bytes() == before


def test_every_set_and_every_test_has_a_name_in_the_table_and_on_the_page() -> None:
    assert tuple(site_module._ANSWER_PARTS) == ANSWER_PARTS
    assert set(OTHERS) == set(EDITIONS) <= set(ANSWER_PARTS)


def test_no_log_is_read_twice_for_one_report(
    logs: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    read: Counter[str] = Counter()
    original = report_module._read_answers

    def counting(found: Any) -> None:
        read[found.log_file] += 1
        original(found)

    monkeypatch.setattr(report_module, "_read_answers", counting)
    publish(logs, tmp_path)
    assert read == Counter(path.name for path in logs.iterdir())


def test_an_account_in_an_answer_is_not_in_the_table(tmp_path: Path) -> None:
    [log] = ask(tmp_path / "logs", "steady", limit=2)

    def change(name: str, document: Any) -> None:
        if name == "summaries.json":
            document[0]["scores"]["answer_check"]["answer"] = f"see {ACCOUNT}"

    rewrite(tmp_path / "logs" / log, change)
    publish(tmp_path / "logs", tmp_path / "site")
    assert "see [account id removed]" in {row["answer"] for row in answers(tmp_path / "site")}


# --------------------------------------------------------------------------
# The logs and their list
# --------------------------------------------------------------------------


def test_the_list_describes_every_published_log(site: Path) -> None:
    text = (site / "logs" / LOG_LIST).read_text(encoding="utf-8")
    counted = Counter(row["log"] for row in answers(site))
    entries = read_log_list(text)
    assert len(entries) == 5 and text == log_list(entries)
    for entry in entries:
        data = (site / "logs" / entry["name"]).read_bytes()
        assert entry["bytes"] == len(data)
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        # The digest of the content, computed as the list itself says.
        with zipfile.ZipFile(io.BytesIO(data)) as log:
            held = {name: hashlib.sha256(log.read(name)).hexdigest() for name in log.namelist()}
        lines = "".join(f"{held[name]}  {name}\n" for name in sorted(held))
        assert entry["content_sha256"] == hashlib.sha256(lines.encode()).hexdigest()
        assert entry["samples"] == len(list(log_samples(documents(data))))
        assert entry["answers"] == counted[entry["name"]] > 0
        assert entry["edition"] == "demo" and entry["model"].startswith("mockllm/simulated-")
        assert entry["task"] in {"mostlyright", "mostlyright_suggestion"}
        assert "not_in_the_tables" not in entry


def test_a_log_packed_otherwise_keeps_the_digest_of_its_content(site: Path) -> None:
    log = next(iter(sorted((site / "logs").glob("*.eval"))))
    found = documents(log.read_bytes())
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_BZIP2) as other:
        for info, data in reversed(found):
            assert info is not None
            other.writestr(info.filename, data)
    ours, theirs = listed(log.name, log.read_bytes()), listed(log.name, file.getvalue())
    assert ours.pop("sha256") != theirs.pop("sha256")
    assert ours.pop("bytes") != theirs.pop("bytes")
    assert ours == theirs


def test_a_log_in_the_other_format_of_inspect_is_listed(tmp_path: Path) -> None:
    [name] = ask(tmp_path / "logs", "steady", limit=4, log_format="json")
    assert name.endswith(".json")
    entry = publish(tmp_path / "logs", tmp_path / "site")[name]
    assert (entry["samples"], entry["answers"], entry["edition"]) == (4, 4, "demo")
    assert entry["sha256"] == entry["content_sha256"]
    # The list is a file in the JSON format too, and Inspect does not take it for a log.
    assert main(["report", str(tmp_path / "site" / "logs"), "--out", str(tmp_path / "again")]) == 0
    report = json.loads((tmp_path / "again" / "report.json").read_text(encoding="utf-8"))
    assert report["skipped"] == []


def test_a_file_that_is_no_log_has_its_digests_in_the_list() -> None:
    entry = listed("a.eval", b"no log")
    digest = hashlib.sha256(b"no log").hexdigest()
    assert entry == {"name": "a.eval", "bytes": 6, "sha256": digest, "content_sha256": digest}
    empty = io.BytesIO()
    zipfile.ZipFile(empty, "w").close()
    assert set(listed("b.eval", empty.getvalue())) == set(entry)


@pytest.mark.parametrize(
    "name", ["../a.eval", "a/b.eval", "a\\b.eval", "C:a.eval", "/a.eval", "a.txt", "", "."]
)
def test_a_list_with_a_name_that_leads_elsewhere_is_refused(name: str) -> None:
    entry = {"name": name, "bytes": 1, "sha256": "0", "content_sha256": "0"}
    assert read_log_list(log_list([entry | {"name": "a.eval"}]))[0]["name"] == "a.eval"
    with pytest.raises(ValueError, match="not the name of a log"):
        read_log_list(log_list([entry | {"name": name}]))


def test_a_text_that_is_no_list_of_logs_is_refused() -> None:
    lacking = log_list([{"name": "a.eval", "bytes": 1, "sha256": "0"}])
    for text in ("[]", "{}", '{"format": 2, "logs": []}', '{"format": 1}', lacking):
        with pytest.raises(ValueError, match=r"not a list of logs|lacks"):
            read_log_list(text)


# --------------------------------------------------------------------------
# The logs that stay
# --------------------------------------------------------------------------


def _copied(logs: Path, target: Path, names: Sequence[str] = ()) -> Path:
    target.mkdir(exist_ok=True)
    for log in logs.iterdir():
        if not names or log.name in names:
            shutil.copy(log, target)
    return target


def test_a_log_stays_published_when_a_newer_run_takes_its_place(tmp_path: Path) -> None:
    folder, out = tmp_path / "logs", tmp_path / "site"
    [earlier] = ask(folder, "steady", limit=5)
    before = publish(folder, out)
    assert set(before) == {earlier} and "not_in_the_tables" not in before[earlier]
    page = data_page(out)
    # Nothing about earlier runs where there is none.
    assert not part(page, "other-logs") and "published log is not" not in page
    assert "Other logs" not in page

    [later] = ask(folder, "steady", limit=5, max_tokens=900)
    after = publish(folder, out)
    why = "an earlier run of the model with other settings"
    assert set(after) == {earlier, later}
    assert (after[earlier]["not_in_the_tables"], after[earlier]["answers"]) == (why, 0)
    assert after[earlier]["sha256"] == before[earlier]["sha256"]
    assert {row["log"] for row in answers(out)} == {later}
    page = data_page(out)
    told = part(page, "other-logs")
    assert '<a href="#other-logs">Other logs</a>' in page
    assert "The tables have no answer from this log, for the reason that stands beside it:" in told
    assert f'<a href="../logs/{earlier}">' in told and f": {why}.</li>" in told
    assert later not in told
    assert told.index("published log is not removed") > told.index(why)
    # The part is the place where the page names the log: not among the unused ones again.
    assert page.count(f"{why}.") == 1
    assert "logs in the folder were not used" not in page

    # Written into a new folder, the pages come with the earlier log as well.
    fresh = tmp_path / "fresh"
    assert publish(folder, fresh) == after
    assert data_page(fresh) == page


def test_a_log_stays_published_when_it_is_no_longer_in_the_folder_of_the_logs(
    logs: Path, tmp_path: Path
) -> None:
    folder, out = _copied(logs, tmp_path / "logs"), tmp_path / "site"
    names = sorted(publish(folder, out))
    (folder / names[0]).unlink()
    entries = publish(folder, out)
    assert sorted(entries) == names
    why = "it is not among the logs from which these tables were made"
    assert [entry.get("not_in_the_tables") for entry in entries.values()] == [
        why,
        *[None] * (len(names) - 1),
    ]
    assert f": {why}.</li>" in part(data_page(out), "other-logs")


def test_a_published_log_that_is_no_longer_at_hand_can_have_a_reason_of_its_own(
    logs: Path, tmp_path: Path
) -> None:
    """The tables would not have its answers either if it were still in the folder."""
    folder, out = _copied(logs, tmp_path / "logs"), tmp_path / "site"
    first, second, third = sorted(publish(folder, out))[:3]

    def older(name: str, document: Any) -> None:
        if name in {"header.json", "_journal/start.json"}:
            document["eval"]["metadata"]["method_version"] = "0.1"

    def without_its_edition(name: str, document: Any) -> None:
        if name in {"header.json", "_journal/start.json"}:
            del document["eval"]["metadata"]["edition"]

    rewrite(out / "logs" / first, older)
    rewrite(out / "logs" / second, without_its_edition)
    (out / "logs" / third).write_bytes((out / "logs" / third).read_bytes()[:900])
    for name in (first, second, third):
        (folder / name).unlink()
    entries = publish(folder, out)
    not_here = "it is not among the logs from which these tables were made"
    assert [entries[name]["not_in_the_tables"] for name in (first, second, third)] == [
        "it was checked by method 0.1, and the tables hold results of method 0.2",
        not_here,
        not_here,
    ]
    told = part(data_page(out), "other-logs")
    assert "no answer from these logs, for the reason that stands beside each:" in told


def test_a_log_of_an_earlier_version_of_the_method_is_published_with_its_reason(
    logs: Path, tmp_path: Path
) -> None:
    folder = _copied(logs, tmp_path / "logs")
    [log] = [name for name in publish(folder, tmp_path / "before") if "suggestion" in name]

    def change(name: str, document: Any) -> None:
        if name in {"header.json", "_journal/start.json"}:
            document["eval"]["metadata"]["method_version"] = "0.1"

    rewrite(folder / log, change)
    out = tmp_path / "site"
    entry = publish(folder, out)[log]
    assert entry["answers"] == 0 and entry["not_in_the_tables"] == (
        "it was checked by method 0.1, and the tables hold results of method 0.2"
    )
    assert f": {entry['not_in_the_tables']}.</li>" in part(data_page(out), "other-logs")
    assert {row["part"] for row in answers(out)} == {"guide"}


def test_an_edition_that_the_guide_does_not_show_stays_out_of_the_published_logs(
    logs: Path, tmp_path: Path
) -> None:
    """The questions of an edition may not be public yet: its log would give them away."""
    folder = _copied(logs, tmp_path / "logs")
    file = tmp_path / "other.jsonl"
    write_edition(build_edition("other", per_template=1, salt="another draw"), file)
    [log] = ask(folder, "steady", file, limit=6)
    [failed] = ask(folder, "steady", fails=6, limit=2)
    out = tmp_path / "site"
    assert not {log, failed} & publish(folder, out, "--edition", "demo").keys()
    assert not (out / "logs" / log).exists()
    page = data_page(out)
    assert not part(page, "other-logs")
    # Both are named among the logs that were not used, as before, and without a link.
    assert log in page and f"logs/{log}" not in page


def test_what_is_no_log_is_removed_from_the_published_folder(site: Path, tmp_path: Path) -> None:
    out = tmp_path / "site"
    shutil.copytree(site, out)
    names = {path.name for path in (out / "logs").iterdir()}
    for name in ("a.eval.partial", "notes.txt", "other.json"):
        (out / "logs" / name).write_bytes(b"left over")
    (out / "logs" / "torn.eval").write_bytes(b"no log")
    folder = tmp_path / "logs"
    folder.mkdir()
    [log] = ask(folder, "steady", limit=3)
    entries = publish(folder, out)
    assert {path.name for path in (out / "logs").iterdir()} == {*names, log, "torn.eval"}
    # A log that cannot be read stays too, and the list says of it what it can.
    assert entries["torn.eval"]["bytes"] == 6 and "task" not in entries["torn.eval"]


def _damage(log: Path) -> None:
    """Change a byte in the middle of the first question of a log."""
    with zipfile.ZipFile(log) as held:
        info = next(info for info in held.infolist() if info.filename.startswith("samples/"))
        place = info.header_offset + 30 + len(info.filename) + info.compress_size // 2
    data = bytearray(log.read_bytes())
    data[place] ^= 255
    log.write_bytes(data)


def test_a_damaged_log_is_not_published_unread(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody can tell whether it names an account.  Its short records can still be read."""
    folder, out = _copied(logs, tmp_path / "logs"), tmp_path / "site"
    names = sorted(publish(folder, out))
    before = {path: path.read_bytes() for path in out.rglob("*") if path.is_file()}
    _damage(folder / names[1])
    capsys.readouterr()
    assert main(["report", str(folder), "--out", str(out), "--publish-logs"]) == 1
    assert capsys.readouterr().err == (
        f"{folder / names[1]} cannot be published: the file is damaged or incomplete. Put a "
        "whole copy of it in its place, or take it out of the folder.\n"
    )
    assert {path: path.read_bytes() for path in out.rglob("*") if path.is_file()} == before
    # A published log that is damaged stays, and the list says of it what it can.
    shutil.copy(out / "logs" / names[1], folder)
    [earlier] = ask(tmp_path / "earlier", "steady", limit=3)
    _damage(tmp_path / "earlier" / earlier)
    shutil.copy(tmp_path / "earlier" / earlier, out / "logs")
    entries = publish(folder, out)
    assert set(entries) == {*names, earlier}
    assert "task" not in entries[earlier] and "task" in entries[names[1]]
    assert entries[earlier]["sha256"] == entries[earlier]["content_sha256"]


def test_the_pages_stay_as_they_are_when_the_log_of_a_run_is_damaged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A server writes the pages again when a day begins, and nobody looks on."""
    models, folder, out = tmp_path / "models.toml", tmp_path / "logs", tmp_path / "site"
    models.write_text(
        'edition = "demo"\n\n[[model]]\nid = "mockllm/simulated"\ncost = "free"\n',
        encoding="utf-8",
    )
    command = ["run", "--models", str(models), "--logs", str(folder), "--site", str(out)]
    command += ["--state", str(tmp_path / "state"), "--publish-logs", "--pages"]
    assert main(command) == 0
    [log] = folder.glob("*.eval")
    whole = log.read_bytes()
    before = {path: path.read_bytes() for path in out.rglob("*") if path.is_file()}
    _damage(log)
    capsys.readouterr()
    assert main([*command, "--page-only"]) == 1
    assert capsys.readouterr().err == (
        f"{log} cannot be published: the file is damaged or incomplete. Put a whole copy of it "
        "in its place, or take it out of the folder.\n"
    )
    assert {path: path.read_bytes() for path in out.rglob("*") if path.is_file()} == before
    log.write_bytes(whole)
    assert main([*command, "--page-only"]) == 0


def test_the_page_of_a_new_guide_takes_the_place_of_no_results(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It says that no model has been measured yet, and a server publishes it after a status 0."""
    models, folder, out = tmp_path / "models.toml", tmp_path / "logs", tmp_path / "site"
    models.write_text(
        'edition = "demo"\n\n[[model]]\nid = "mockllm/simulated"\ncost = "free"\n',
        encoding="utf-8",
    )

    def written(logs: Path, site: Path) -> tuple[int, str]:
        command = ["run", "--models", str(models), "--logs", str(logs), "--site", str(site)]
        command += ["--state", str(tmp_path / "state"), "--publish-logs", "--page-only"]
        capsys.readouterr()
        return main(command), capsys.readouterr().err

    # A model was asked, and no request had a reply: that page is right.
    ask(folder, "steady", limit=2, fails=2)
    new = "<h2>No results yet</h2>"
    assert written(folder, out)[0] == 0
    assert new in (out / "index.html").read_text(encoding="utf-8")
    [name] = ask(folder, "steady", limit=2)
    assert written(folder, out) == (0, "")
    before = {path: path.read_bytes() for path in out.rglob("*") if path.is_file()}
    assert new not in before[out / "index.html"].decode("utf-8")

    def stays(logs: Path, status: int, why: str) -> None:
        found, said = written(logs, out)
        assert found == status and why in said
        assert said.endswith(f"Nothing was written to {out}.\n")
        assert {path: path.read_bytes() for path in out.rglob("*") if path.is_file()} == before

    stays(out / "logs", 2, "The published copies of the logs would take the place of the logs")
    stays(tmp_path / "nowhere", 1, f"There is no folder {tmp_path / 'nowhere'}. Nothing")
    # After a change of the method, the logs before it are still there.
    earlier = folder / f"2026-01-01{name[10:]}"
    shutil.copy(folder / name, earlier)

    def of_another_method(document: str, data: Any) -> None:
        if document in {"header.json", "_journal/start.json"}:
            data["eval"]["metadata"]["method_version"] = "0.1"

    rewrite(earlier, of_another_method)
    stays(folder, 1, "The logs were made under different conditions, which cannot be compared:")
    fresh = tmp_path / "fresh"
    assert written(folder, fresh)[0] == 1 and not fresh.exists()
    earlier.unlink()
    for log in folder.glob("*.eval"):
        log.write_bytes(log.read_bytes()[:900])
    stays(folder, 1, f"There is no log of the task mostlyright in {folder} that can be read. ")
    assert written(folder, fresh)[0] == 1 and not fresh.exists()


def test_the_logs_are_published_from_a_folder(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Of one log alone the results came out, and no log was published beside them."""
    log = next(iter(sorted(logs.glob("*.eval"))))
    for given in (log, tmp_path / "nowhere"):
        out = tmp_path / "site"
        assert main(["report", str(given), "--out", str(out), "--publish-logs"]) == 2
        assert capsys.readouterr().err == (
            f"{given} is not a folder. Give the folder that holds the logs.\n"
        )
        assert not out.exists()
    assert main(["report", str(log), "--out", str(tmp_path / "one")]) == 0


def test_the_logs_themselves_never_become_the_published_ones(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A report written beside the folder of the logs would replace the logs by their copies."""
    folder = _copied(logs, tmp_path / "logs")
    (folder / "notes.txt").write_text("mine", encoding="utf-8")
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    arguments = ["report", str(folder), "--out", str(tmp_path / "logs" / ".."), "--publish-logs"]
    assert main(arguments) == 2
    assert "choose another folder for the report" in capsys.readouterr().err
    assert {path.name: path.read_bytes() for path in folder.iterdir()} == before
    assert [path.name for path in tmp_path.iterdir()] == ["logs"]
    # Without published logs there is nothing against it.
    assert main(arguments[:-1]) == 0


@pytest.mark.parametrize("account", [ACCOUNT, ACCOUNT.replace("_", "-")])
def test_an_account_is_taken_out_in_either_way_of_writing_it(account: str, tmp_path: Path) -> None:
    source, target = tmp_path / "a.eval", tmp_path / "b.eval"
    source.write_text(f'{{"error": "Limit of {account} reached"}}', encoding="utf-8")
    entry = cli._copy_log(source, target)
    text = '{"error": "Limit of [account id removed] reached"}'
    assert target.read_text(encoding="utf-8") == text
    assert entry["sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_a_simulated_log_is_not_published_beside_real_ones(tmp_path: Path) -> None:
    """A trial with a simulated model may lie in the folder: its answers are nobody's."""
    folder = tmp_path / "logs"
    [real] = ask(folder, "steady", limit=4)

    def change(name: str, document: Any) -> None:
        if name in {"header.json", "_journal/start.json"}:
            document["eval"]["model"] = "maker/a-model"

    rewrite(folder / real, change)
    batch = readers.write_batch(tmp_path / "taken", readers.FIRST)
    readers.ask(folder, str(batch), "mockllm/simulated-steady", {})
    out = tmp_path / "site"
    assert set(publish(folder, out, "--readers", batch)) == {real}
    assert {row["log"] for row in answers(out)} == {real}
    assert not part(data_page(out), "other-logs")


def test_the_answers_to_withdrawn_questions_are_not_in_the_table(
    logs: Path, tmp_path: Path
) -> None:
    folder = _copied(logs, tmp_path / "logs")
    batch = readers.write_batch(tmp_path / "taken", readers.FIRST)
    course = courses.write_course(tmp_path / "taken", courses.COURSE)
    readers.ask(folder, str(batch), "mockllm/simulated-steady", {1: "1"})
    courses.ask(folder, str(course), "mockllm/simulated-steady", {2: "0"}, frozenset({1}))
    arguments = ("--readers", str(batch), "--course", str(course))
    out = tmp_path / "before"
    entries = publish(folder, out, *arguments)
    rows = Counter(row["part"] for row in answers(out))
    assert (rows["readers"], rows["courses"], rows["courses_suggestion"]) == (5, 5, 5)
    assert not any("not_in_the_tables" in entry for entry in entries.values())
    told = part(data_page(out), "answers")
    for name in ("readers", "courses", "courses_suggestion"):
        assert f"<code>{name}</code> (" in told
    assert "withdrawn" not in told

    # Two questions and two exercises are withdrawn, and then all of them.
    reason = dict.fromkeys((1, 2), "It can be read in two ways.")
    readers.write_batch(tmp_path / "taken", readers.withdraw(readers.FIRST, reason))
    courses.write_course(tmp_path / "taken", courses.withdraw(courses.COURSE, reason))
    out = tmp_path / "some"
    publish(folder, out, *arguments)
    rows = Counter(row["part"] for row in answers(out))
    assert (rows["readers"], rows["courses"], rows["courses_suggestion"]) == (3, 3, 3)
    assert "An answer to a withdrawn question is not in the file." in part(
        data_page(out), "answers"
    )
    reason = dict.fromkeys(range(1, 6), "It can be read in two ways.")
    readers.write_batch(tmp_path / "taken", readers.withdraw(readers.FIRST, reason))
    courses.write_course(tmp_path / "taken", courses.withdraw(courses.COURSE, reason))
    out = tmp_path / "all"
    entries = publish(folder, out, *arguments)
    assert {row["part"] for row in answers(out)} == {"guide", "suggestion"}
    apart = [entry for entry in entries.values() if "not_in_the_tables" in entry]
    assert {entry["edition"] for entry in apart} == {"readers-0001", "course-0001"}
    reasons = {(entry["task"], entry["edition"]): entry["not_in_the_tables"] for entry in apart}
    # The model has a run on the course, so its second asking has the reason of its first.
    gone = "every answer that counted in it is to a withdrawn exercise"
    assert len(apart) == 3 and reasons == {
        ("mostlyright", "readers-0001"): "its answers are to questions that were withdrawn",
        ("mostlyright", "course-0001"): gone,
        ("mostlyright_suggestion", "course-0001"): gone,
    }
    courses.write_course(tmp_path / "taken", courses.withdraw_course(courses.COURSE))
    out = tmp_path / "course"
    entries = publish(folder, out, *arguments)
    found = [entry for entry in entries.values() if entry["edition"] == "course-0001"]
    assert [entry["not_in_the_tables"] for entry in found] == [gone, gone]


def test_a_second_asking_of_a_course_stands_beside_its_real_reason(
    logs: Path, tmp_path: Path
) -> None:
    """One model answered every exercise; the first one answered only two, now withdrawn."""
    folder = _copied(logs, tmp_path / "logs")
    course = courses.write_course(tmp_path / "taken", courses.COURSE)

    def asked(model: str, **settings: Any) -> list[str]:
        before = {*folder.iterdir()}
        courses.ask(folder, str(course), model, {}, frozenset({1}), **settings)
        return sorted(log.name for log in {*folder.iterdir()} - before)

    two = asked("mockllm/simulated-steady", limit=2)
    asked("mockllm/simulated-careless")
    reason = dict.fromkeys((1, 2), "It can be read in two ways.")
    courses.write_course(tmp_path / "taken", courses.withdraw(courses.COURSE, reason))

    def reasons() -> dict[str, str]:
        out = Path(tempfile.mkdtemp(dir=tmp_path))
        entries = publish(folder, out, "--course", str(course)).items()
        return {
            name: entry["not_in_the_tables"]
            for name, entry in entries
            if "not_in_the_tables" in entry
        }

    gone = "every answer that counted in it is to a withdrawn exercise"
    assert reasons() == dict.fromkeys(two, gone)
    [first] = [name for name in two if "suggestion" not in name]
    [second] = [name for name in two if "suggestion" in name]

    def cooler(name: str, document: Any) -> None:
        if name == "header.json":
            document["eval"]["model_generate_config"]["temperature"] = 0.5

    whole = (folder / second).read_bytes()
    rewrite(folder / second, cooler)
    assert reasons() == {
        first: gone,
        second: "a wrong-suggestion test with other settings than the run on this course",
    }
    # Without the log of its run on the course, the model still has its run in the guide.
    (folder / second).write_bytes(whole)
    (folder / first).unlink()
    assert reasons() == {
        second: "a wrong-suggestion test of a model that has no run on this course"
    }


# --------------------------------------------------------------------------
# The page of the data
# --------------------------------------------------------------------------


ENTRY = {"name": "a.eval", "bytes": 1_500_000, "sha256": "0", "content_sha256": "0"}
PUBLISHED = Published(answers={"guide": 1240, "harder": 5}, logs=[ENTRY])
SITE = Site(ADDRESS)


@pytest.fixture(scope="module")
def report(logs: Path) -> Report:
    return collect(logs)


def shown(report: Report, published: Published | None = PUBLISHED, **options: Any) -> str:
    """Return the page of the data of a guide that publishes its logs."""
    given = {"site": SITE, "code_link": CODE, "logs": True} | options
    return render_site(report, None, published=published, **given)["data/index.html"]


def commands(page: str) -> list[str]:
    """Return the commands on the page, one after the other."""
    frames = re.findall(r'<pre class="prompt-words commands">(.*?)</pre>', page, re.DOTALL)
    return [unescape(line) for frame in frames for line in frame.splitlines()]


def test_the_page_says_what_the_table_holds(site: Path) -> None:
    page = data_page(site)
    told = part(page, "answers")
    rows = answers(site)
    assert f"one line for every scored answer that the results count, {len(rows):,} in all." in told
    # Every column is named, in the order of the file, and only the parts that it has.
    listing = told[told.index("<ul") :]
    columns = re.findall(r"<code>([a-z]+)</code>", re.sub(r": .*?</li>", ": </li>", listing))
    assert tuple(columns) == AnswerRow._fields
    there = {row["part"] for row in rows}
    assert there == {"guide", "suggestion"}
    for name in ANSWER_PARTS:
        assert (f"<code>{name}</code> (" in told) == (name in there), name
    assert "In the picture test" not in told and "withdrawn" not in told
    assert "The final answers were written by AI models and can be wrong" in told
    for outcome in {row["outcome"] for row in rows}:
        assert f"<code>{outcome}</code>" in told
    published = "The questions, the reports, the table of the answers and the logs are published"
    assert f"{published} under the" in part(page, "licence")
    # Each tile has its file, and the bar at the top leads to every part.
    tiles = re.findall(r'<dt><a href="([^"]+)">', page[page.index("files-grid") :])
    assert tiles == [
        "../report.json",
        "../report.md",
        f"../{ANSWERS_FILE}",
        "#questions",
        "../feed.xml",
        f"../logs/{LOG_LIST}",
        "#runs",
    ]
    for link in re.findall(r'href="\.\./([^"#]+)"', page):
        assert (site / unquote(link)).exists(), link
    names = part_names(page)
    assert names == ["questions", "answers", "runs", "check-it-yourself", "licence"]
    assert all(f'<a href="#{name}">' in page for name in names)


@pytest.mark.parametrize(
    ("names", "named"),
    [
        (("pictures",), "the picture test"),
        (("graphs",), "the graph test"),
        (("pictures", "graphs"), "the picture test and the graph test"),
    ],
)
def test_the_way_of_asking_is_explained_with_the_tests_that_have_it(
    report: Report, names: tuple[str, ...], named: str
) -> None:
    answers = {"guide": 3} | dict.fromkeys(names, 2)
    told = part(shown(report, Published(answers=answers, logs=[ENTRY])), "answers")
    assert (
        f"the type and the level of the question. In {named} the subject is the way in which the "
        "question was put: <code>picture</code> or <code>words</code>.</li>" in told
    )
    these = "this test" if len(names) == 1 else "these tests"
    assert (
        f"the identifier of the question in it. The questions of {named} are not in the file of "
        f"the edition. The program draws them for {these}, their identifiers end in "
        "<code>/picture</code> or <code>/words</code>, and the logs hold each of them with its "
        "right answer.</li>" in told
    )
    assert f"{sum(answers.values())} in all." in told


def test_the_page_says_where_every_question_of_the_table_is(
    logs: Path, site: Path, tmp_path: Path
) -> None:
    """A question that is in no file of an edition is one of those that the page names."""
    folder, out = _copied(logs, tmp_path / "logs"), tmp_path / "site"
    batch = readers.write_batch(tmp_path / "taken", readers.FIRST)
    course = courses.write_course(tmp_path / "taken", courses.COURSE)
    ask(folder, "careless", tests=(mostlyright_pictures, mostlyright_graphs), limit=8)
    readers.ask(folder, str(batch), "mockllm/simulated-steady", {})
    courses.ask(folder, str(course), "mockllm/simulated-steady", {2: "0"}, frozenset({1}))
    publish(folder, out, "--edition", "demo", "--readers", batch, "--course", course)

    def absent(guide: Path) -> dict[str, list[dict[str, str]]]:
        """Return the lines whose question is not in the file of its edition, by their part."""
        held = {
            (file.stem, json.loads(line).get("id"))
            for file in (guide / "editions").iterdir()
            for line in file.read_text(encoding="utf-8").splitlines()
        }
        found: dict[str, list[dict[str, str]]] = {}
        for row in answers(guide):
            if (row["edition"], row["question"]) not in held:
                found.setdefault(row["part"], []).append(row)
        return found

    assert not absent(site)
    told = part(data_page(site), "answers")
    for words in ("not in the file", "in report.json, with", "that a person wrote"):
        assert words not in told
    apart = absent(out)
    drawn = apart.pop("pictures") + apart.pop("graphs")
    assert apart.keys() == {"readers", "courses", "courses_suggestion"}
    told = part(data_page(out), "answers")
    assert "The questions of the picture test and the graph test are not in the file" in told
    assert all(row["question"].endswith(("/picture", "/words")) for row in drawn)
    samples = {
        (log.name, sample["id"]): sample
        for log in (out / "logs").glob("*.eval")
        for sample in log_samples(documents(log.read_bytes()))
    }
    for row in drawn:
        assert samples[row["log"], row["question"]]["metadata"]["reference"]
    assert (
        "Readers’ questions and the exercises of the courses are in report.json, with their right "
        "answers.</li>" in told
    )
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    there = {one["question"]["id"]: one["question"] for one in report["readers"]["questions"]}
    there |= {
        one["question"]["id"]: one["question"]
        for sent in report["courses"]
        for one in sent["exercises"]
    }
    others = [row for rows in apart.values() for row in rows]
    assert all(there[row["question"]]["answer"] for row in others)
    # These are the questions with the level 0.
    assert "The level of a question that a person wrote is 0.</li>" in told
    assert {row["question"] for row in answers(out) if row["level"] == "0"} == {*there}


def test_without_published_logs_the_page_names_none_of_it(logs: Path, tmp_path: Path) -> None:
    arguments = ["report", str(logs), "--out", str(tmp_path), "--code-link", CODE]
    assert main([*arguments, "--address", ADDRESS]) == 0
    assert not (tmp_path / "logs").exists() and not (tmp_path / ANSWERS_FILE).exists()
    page = data_page(tmp_path)
    for words in (
        ANSWERS_FILE,
        LOG_LIST,
        "Check it yourself",
        "recheck",
        "pre.commands",
        "nth-child(7)",
    ):
        assert words not in page, words
    assert part_names(page) == ["questions", "runs", "licence"]
    assert "the table of the answers" not in page


def test_the_commands_come_from_the_state_of_the_report(
    report: Report, monkeypatch: pytest.MonkeyPatch
) -> None:
    whole = "uv run mostlyright recheck copy/logs --report copy/report.json"
    download = f"uv run mostlyright fetch {ADDRESS} --out copy"
    clone = [f"git clone {CODE}", "cd guide"]
    verify = "uv run mostlyright verify-edition demo"
    page = shown(report)
    assert commands(page) == [*clone, verify, download, whole]
    assert "Download the results and the log (2 MB)." in page
    assert f"“{recheck.SAME_VERDICTS}” and “{recheck.SAME_REPORT}”" in page

    # Every further edition that the program holds has a command, and no other one does.
    condition = report.condition
    held = replace(report, condition=replace(condition, edition="held", edition_sha256="1"))
    other = replace(report, condition=replace(condition, edition="not-held", edition_sha256="2"))
    monkeypatch.setattr(
        recheck, "packaged", lambda name, digest: name if name in {"demo", "held"} else None
    )
    page = shown(replace(report, harder=held, geometry=other))
    assert commands(page)[2:4] == [verify, f"{verify.removesuffix('demo')}held"]
    assert "not-held" not in "".join(commands(page))
    # Questions from a question file are not drawn: there is nothing to draw again.
    given = replace(report, condition=replace(condition, generator_version="question-file-1"))
    assert commands(shown(given)) == [*clone, download, whole]
    assert "Make the questions again" not in shown(given)
    monkeypatch.setattr(recheck, "packaged", lambda name, digest: None)
    assert commands(shown(report)) == [*clone, download, whole]


def test_questions_that_were_sent_in_need_a_program_that_holds_them(
    logs: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _copied(logs, tmp_path / "logs")
    batch = readers.write_batch(tmp_path / "taken", readers.FIRST)
    readers.ask(folder, str(batch), "mockllm/simulated-steady", {})
    out = tmp_path / "site"
    publish(folder, out, "--readers", batch)
    told = part(data_page(out), "check-it-yourself")
    # This program does not hold the batch, so it cannot make this report again.
    assert commands(told)[-1] == "uv run mostlyright recheck copy/logs"
    assert "make the results again" not in told and recheck.SAME_REPORT not in told
    assert f"ends with the line “{recheck.SAME_VERDICTS}” Otherwise" in told
    assert main(["recheck", str(out / "logs"), "--report", str(out / "report.json")]) == 1
    assert main(["recheck", str(out / "logs")]) == 0
    monkeypatch.setattr(recheck, "packaged", lambda name, digest: name)
    publish(folder, out, "--readers", batch)
    told = part(data_page(out), "check-it-yourself")
    assert commands(told)[-1].endswith("--report copy/report.json")


def test_the_page_of_an_earlier_day_has_no_commands_for_the_results_of_today(
    report: Report,
) -> None:
    """The address of the guide leads to the results as they are now."""
    assert part(shown(report), "check-it-yourself")
    page = shown(replace(report, until="2026-11-03"))
    assert not part(page, "check-it-yourself") and not commands(page)
    assert "Check it yourself" not in page and "recheck" not in page


def test_the_way_to_the_program_depends_on_what_the_guide_links(report: Report) -> None:
    assert not part(shown(report, code_link=None), "check-it-yourself")
    assert "Check it yourself" not in shown(report, code_link=None)
    # Only an address that Git can copy stands in a command.
    for link in ("https://example.org/code", "https://github.com/example/guide/tree/main/a"):
        page = shown(report, code_link=link)
        assert f'its <a href="{link}">code</a> is public.' in page
        assert "git clone" not in page
    for link in (f"{CODE}/", f"{CODE}.git"):
        assert commands(shown(report, code_link=link))[:2] == [f"git clone {link}", "cd guide"]
    # Nor does an address with signs that a terminal would read.
    for site in (Site(), Site("https://example.org/$(guide)/"), Site("https://example.org/a;b/")):
        page = shown(report, site=site)
        assert "uv run mostlyright fetch ADDRESS --out copy" in commands(page)
        assert "Write the address of this guide for ADDRESS." in page
    assert "for ADDRESS" not in shown(report)


def test_a_name_of_a_log_is_escaped_on_the_page(report: Report) -> None:
    entry = ENTRY | {"name": "<b>&.eval", "not_in_the_tables": "it says <i>no</i>"}
    page = shown(report, Published(answers={"guide": 1}, logs=[entry]))
    told = part(page, "other-logs")
    assert "<b>" not in told and "<i>" not in told
    assert "&lt;b&gt;&amp;.eval" in told and "it says &lt;i&gt;no&lt;/i&gt;." in told


def test_a_size_is_said_as_a_reader_would() -> None:
    sizes = {1: "1 kB", 1_499: "1 kB", 999_499: "999 kB", 1_000_000: "1 MB", 232_642_021: "233 MB"}
    for count, words in sizes.items():
        assert site_module._size(count) == words, count


# --------------------------------------------------------------------------
# The report of several editions
# --------------------------------------------------------------------------


def test_a_folder_with_several_editions_says_how_a_report_is_made(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The published logs hold every edition of the guide."""
    folder = _copied(logs, tmp_path / "logs")
    file = tmp_path / "other.jsonl"
    write_edition(build_edition("other", per_template=1, salt="another draw"), file)
    ask(folder, "steady", file, limit=3)
    with pytest.raises(ReportError, match="--harder, --units, --geometry, --statistics or"):
        collect(folder)
    assert main(["report", str(folder), "--out", str(tmp_path / "site")]) == 1
    assert "mostlyright recheck LOGS --report report.json" in capsys.readouterr().err
    # Two ways of asking one edition are no second edition.
    ask(tmp_path / "ways", "steady", limit=3)
    ask(tmp_path / "ways", "steady", limit=3, decline_option=False)
    with pytest.raises(ReportError, match="decline-option") as problem:
        collect(tmp_path / "ways")
    assert "--harder" not in str(problem.value)
