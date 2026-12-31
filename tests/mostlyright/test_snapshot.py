"""The folder with the results, the logs and the questions of a day, ready to be archived.

Every reply in this module comes from a simulated model.  Most of the logs name an invented
model in its place, because a snapshot is refused as soon as a simulated one has answered.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
import shutil
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from mostlyright import __version__, mostlyright_pictures, recheck
from mostlyright.cli import main
from mostlyright.edition import build_edition, write_edition
from mostlyright.log_files import LOG_LIST, documents, log_list, read_log_list
from mostlyright.questions import HARDER_GENERATOR_VERSION
from mostlyright.recheck import SAME_VERDICTS, make_report, read_report
from mostlyright.report import ANSWERS_FILE, INDEPENDENCE_NOTE, REPLIES_NOTE
from mostlyright.site import LICENCE, LICENCE_LINK
from mostlyright.snapshot import DIGESTS, READ_ME, SnapshotError, freeze, read_me

from . import test_courses as courses
from . import test_readers as readers
from .test_cited_day import FIRST, SECOND, THIRD, WRITTEN_SECOND, dated, files
from .test_published_logs import ACCOUNT, ADDRESS, CODE, _damage
from .test_recheck import NOT_AS_ROOT, ask

NORTH, EAST = "north/alpha", "east/beta"
AUTHOR, DOI = "A. Author", "10.1234/example.5"
TOLD = ("--edition", "demo", "--harder", "harder-2026-12", "--author", AUTHOR, "--address", ADDRESS,
        "--code-link", CODE, "--doi", DOI)  # fmt: skip


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two invented models that were asked on three days, the harder questions on the last."""
    folder = tmp_path_factory.mktemp("logs")
    dated(folder, ask(folder, "steady", fails=2, limit=30), f"{FIRST}T09:00:00", model=NORTH)
    dated(folder, ask(folder, "careless"), f"{SECOND}T10:00:00", model=EAST)
    dated(folder, ask(folder, "steady"), f"{SECOND}T23:00:00", model=NORTH)
    third = ask(folder, "careless", limit=9, reasoning_effort="high")
    dated(folder, third, f"{THIRD}T08:00:00", model=EAST)
    last = ask(folder, "steady", "harder-2026-12", limit=6)
    dated(folder, last, f"{THIRD}T09:00:00", model=NORTH)
    return folder


@pytest.fixture(scope="module")
def published(tmp_path_factory: pytest.TempPathFactory, logs: Path) -> Path:
    """The guide of all these logs as its site has it, from which a reader copies them."""
    out = tmp_path_factory.mktemp("site")
    assert main(["report", str(logs), "--out", str(out), "--publish-logs", *TOLD]) == 0
    return out


def frozen(logs: Path, out: Path, *options: str) -> Path:
    assert main(["snapshot", str(logs), "--out", str(out), *options]) == 0
    return out


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory: pytest.TempPathFactory, published: Path) -> Path:
    """The results of the second day, made from the logs as they were published."""
    out = tmp_path_factory.mktemp("frozen") / "results"
    return frozen(published / "logs", out, "--until", SECOND, *TOLD)


def words(out: Path) -> str:
    """Return the text beside the files, on one line."""
    return " ".join((out / READ_ME).read_text(encoding="utf-8").split())


# --------------------------------------------------------------------------
# What the folder holds
# --------------------------------------------------------------------------


def test_the_files_are_the_ones_that_the_report_of_the_day_has(
    snapshot: Path, logs: Path, tmp_path: Path
) -> None:
    guide = tmp_path / "guide"
    options = ("--until", SECOND, "--publish-logs", *TOLD)
    assert main(["report", str(logs), "--out", str(guide), *options]) == 0
    found, expected = files(snapshot), files(guide)
    beside = {READ_ME, DIGESTS}
    assert {name: found[name] for name in found.keys() - beside} == {
        name: data
        for name, data in expected.items()
        if name in {"report.json", "report.md", ANSWERS_FILE}
        or name.startswith(("logs/", "editions/"))
    }
    assert beside <= found.keys()
    days = [name.removeprefix("logs/")[:10] for name in found if name.endswith(".eval")]
    assert sorted(days) == [FIRST, SECOND, SECOND]
    assert "editions/demo.jsonl" in found and "editions/harder-2026-12.jsonl" not in found


def test_the_list_has_the_digest_of_every_file(snapshot: Path) -> None:
    listed = {}
    for line in (snapshot / DIGESTS).read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        listed[name] = digest
    assert [*listed] == sorted(listed)
    assert listed == {
        name: hashlib.sha256(data).hexdigest()
        for name, data in files(snapshot).items()
        if name != DIGESTS
    }


@pytest.mark.skipif(shutil.which("sha256sum") is None, reason="needs the program sha256sum")
def test_the_program_for_digests_reads_the_list_and_sees_a_changed_file(
    snapshot: Path, tmp_path: Path
) -> None:
    copy = shutil.copytree(snapshot, tmp_path / "copy")

    def check() -> subprocess.CompletedProcess[str]:
        asked = ["sha256sum", "-c", DIGESTS]
        return subprocess.run(asked, cwd=copy, capture_output=True, text=True, check=False)

    assert check().returncode == 0
    log = next((copy / "logs").glob("*.eval"))
    data = bytearray(log.read_bytes())
    data[100] ^= 1
    log.write_bytes(data)
    changed = check()
    assert changed.returncode == 1 and f"logs/{log.name}: FAILED" in changed.stdout


def test_the_same_logs_and_day_give_the_same_bytes(
    snapshot: Path, logs: Path, tmp_path: Path
) -> None:
    """From the logs as they were made it is the same, too: the published ones hold as much."""
    again = frozen(logs, tmp_path / "again", "--until", SECOND, *TOLD)
    assert files(again) == files(snapshot)


def test_the_results_come_out_the_same_from_the_folder_alone(snapshot: Path) -> None:
    remade = make_report(read_report(snapshot / "report.json"), snapshot / "logs", snapshot)
    assert remade.same and {*remade.same_files} == {"report.md", ANSWERS_FILE}
    assert remade.not_named == remade.missing == []


def test_no_log_names_an_account(snapshot: Path, logs: Path) -> None:
    def named(folder: Path) -> bool:
        return any(
            ACCOUNT.encode() in document
            for path in folder.rglob("*.eval")
            for _, document in documents(path.read_bytes())
        )

    assert named(logs) and not named(snapshot)


# --------------------------------------------------------------------------
# What the text beside the files says
# --------------------------------------------------------------------------


def test_the_text_says_what_the_folder_is_and_how_it_was_made(snapshot: Path) -> None:
    said = words(snapshot)
    raw = (snapshot / READ_ME).read_text(encoding="utf-8")
    assert raw.splitlines()[0] == f"Mostly Right: results and logs of {WRITTEN_SECOND}"
    assert max(map(len, raw.splitlines())) <= 80 and "\n\n\n" not in raw
    assert (
        f"from the logs that were begun by the end of {WRITTEN_SECOND} (UTC), with every answer in "
        "them." in said
    )
    rows = list(
        csv.reader(io.StringIO(gzip.decompress((snapshot / ANSWERS_FILE).read_bytes()).decode()))
    )
    assert len(rows) == 1 + 240
    assert "every answer that the results count, 240 in all, one on a line" in said
    # Every question of the first log was asked again in the third: the later answer is unused.
    entries = read_log_list((snapshot / "logs" / LOG_LIST).read_bytes())
    unused = sum("not_in_the_tables" in entry for entry in entries)
    assert unused == 0 and "logs/ 3 logs of the runs, with each question" in said
    assert f'With the command "mostlyright snapshot", version {__version__}.' in said
    assert f"The guide: {ADDRESS} What is in it" in said
    assert (
        f"The program: {CODE} The released versions of the program are archived under "
        f"https://doi.org/{DOI}" in said
    )
    assert f"{LICENCE}, {LICENCE_LINK}" in said
    assert "their reuse can also depend on the terms of the maker of the model." in said
    assert f"{AUTHOR} (2026). Mostly Right:" in said
    assert f"version of {WRITTEN_SECOND}. {ADDRESS}" in said
    assert REPLIES_NOTE in said and INDEPENDENCE_NOTE in said
    assert "Readers' questions" not in said and "exercises of a course" not in said
    assert "editions/ the questions of each edition with their right answers, one file" in said
    assert "picture test" not in said and "report.json holds" not in said
    assert "sha256sum -c SHA256SUMS compares every other file with its digest." in said
    assert "mostlyright recheck logs --report report.json gives every reply" in said


def test_without_a_day_the_text_names_the_day_on_which_it_was_made(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = frozen(logs, tmp_path / "all", "--edition", "demo", "--today", "2027-03-04")
    data = json.loads((out / "report.json").read_text(encoding="utf-8"))
    made = datetime.fromisoformat(data["about"]["day"])
    # The day of the question of the day says nothing about a folder without this question.
    assert abs((datetime.now(UTC).date() - made.date()).days) <= 1 and "until" not in data
    said = words(out)
    day = f"{made.day} {made:%B %Y}"
    assert f"Mostly Right: results and logs of {day}" in said
    assert f"from the logs that were at hand on {day} (UTC)." in said
    # The harder questions were asked later, and their edition was not named.
    assert "The newest log behind them was begun on 4 November 2026." in said
    assert "begun by the end of" not in said
    # What the program was not told is not in the text.
    for left_out in ("The guide:", "The program:", "are archived under", "None"):
        assert left_out not in said.replace(INDEPENDENCE_NOTE, "")
    assert "How to cite it -------------- Mostly Right:" in said
    printed = capsys.readouterr().out
    assert "4 logs and the 249 answers that the results count" in printed
    assert "Not in it: 1 of the logs at hand, from which the results have no answer" in printed


@pytest.mark.parametrize("part", ["readers", "courses"])
def test_questions_that_others_sent_in_keep_their_owner(part: str, snapshot: Path) -> None:
    data = json.loads((snapshot / "report.json").read_text(encoding="utf-8"))
    logs = read_log_list((snapshot / "logs" / LOG_LIST).read_bytes())
    said = " ".join(read_me(data | {part: {}}, logs, 240, SECOND).split())
    of_readers = "Readers' questions belong to their senders, who have published them under the"
    of_teachers = "The exercises of a course belong to its sender, who has published them under"
    assert (of_readers in said) == (part == "readers")
    assert (of_teachers in said) == (part == "courses")


def test_logs_that_the_results_do_not_use_are_counted_in_the_text(snapshot: Path) -> None:
    data = json.loads((snapshot / "report.json").read_text(encoding="utf-8"))
    logs = read_log_list((snapshot / "logs" / LOG_LIST).read_bytes())
    logs[0]["not_in_the_tables"] = "an earlier run"
    assert (
        "3 logs of the runs, with each question, the reply of the model and the verdict; from 1 "
        "of them the results count no answer, and the list says why"
    ) in " ".join(read_me(data, logs, 240, SECOND).split())


@pytest.fixture(scope="module")
def sent_in(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, tuple[str, ...]]:
    """Logs of a model that readers' questions and a course were asked last, with the options."""
    folder = tmp_path_factory.mktemp("sent") / "logs"
    folder.mkdir()
    taken = folder.parent / "taken"
    batch = readers.write_batch(taken, readers.FIRST)
    course = courses.write_course(taken, courses.COURSE)
    model = "mockllm/simulated-steady"

    def asked(day: str, ask_them: Callable[[], object]) -> None:
        before = {*folder.iterdir()}
        ask_them()
        names = sorted(path.name for path in {*folder.iterdir()} - before)
        dated(folder, names, f"{day}T09:00:00", model=NORTH)

    asked(FIRST, lambda: ask(folder, "steady", limit=6, tests=(mostlyright_pictures,)))
    asked(SECOND, lambda: readers.ask(folder, str(batch), model, {}))
    asked(THIRD, lambda: courses.ask(folder, str(course), model, {2: "0"}, frozenset({1})))
    return folder, ("--readers", str(batch), "--course", str(course))


def test_questions_that_others_sent_in_are_said_to_be_in_the_report(
    sent_in: tuple[Path, tuple[str, ...]],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logs, options = sent_in
    out = frozen(logs, tmp_path / "out", *options)
    said = words(out)
    # The newest log is one of the course, which no table of the runs names.
    assert "The newest log behind them was begun on 4 November 2026." in said
    assert (
        "The questions of the picture test are not in the file of the edition. The program draws "
        "them for this test, their identifiers end in /picture or /words, and the logs hold each "
        "of them with its right answer." in said
    )
    assert (
        "report.json holds readers' questions and the exercises of the courses, with their right "
        "answers." in said
    )
    assert [path.name for path in (out / "editions").iterdir()] == ["demo.jsonl"]
    data = json.loads((out / "report.json").read_text(encoding="utf-8"))
    questions = [one["question"] for one in data["readers"]["questions"]]
    questions += [one["question"] for course in data["courses"] for one in course["exercises"]]
    assert len(questions) == 10 and all(one["prompt"] and one["answer"] for one in questions)
    # This program does not hold their files, so it cannot make the reports again.
    assert (
        "mostlyright recheck logs gives every reply to the answer checker again and says which "
        "verdicts differ. The reports cannot be made again with it, because the program does not "
        "hold the files with readers' questions and the exercises of the courses." in said
    )
    assert "--report" not in said
    capsys.readouterr()
    monkeypatch.chdir(out)
    assert main(["recheck", "logs"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == SAME_VERDICTS
    assert main(["recheck", "logs", "--report", "report.json"]) == 1
    said = capsys.readouterr().out
    assert (
        "\nThe report could not be made again: it has the questions of readers-0001 and "
        "course-0001, which this program does not hold. Use the version of the program that "
        "does.\n" in said
    )
    assert said.splitlines()[-2:] == [
        SAME_VERDICTS,
        "The report could not be made again: see above.",
    ]
    # A program that holds them can.
    held = recheck.packaged
    batches = {"readers-0001"}
    monkeypatch.setattr(
        recheck, "packaged", lambda name, digest: name in batches or held(name, digest)
    )
    entries = read_log_list((out / "logs" / LOG_LIST).read_bytes())
    said = " ".join(read_me(data, entries, 1, THIRD).split())
    assert "hold the files with the exercises of the courses." in said and "--report" not in said
    batches.add("course-0001")
    said = " ".join(read_me(data, entries, 1, THIRD).split())
    assert "mostlyright recheck logs --report report.json gives every reply" in said
    assert "does not hold" not in said


def test_the_newest_log_can_be_one_with_the_questions_of_readers(
    sent_in: tuple[Path, tuple[str, ...]], tmp_path: Path
) -> None:
    logs, options = sent_in
    said = words(frozen(logs, tmp_path / "out", "--edition", "demo", *options[:2]))
    assert "The newest log behind them was begun on 3 November 2026." in said
    assert "report.json holds readers' questions, with their right answers." in said
    said = words(frozen(logs, tmp_path / "guide", "--edition", "demo"))
    assert "The newest log behind them was begun on 2 November 2026." in said
    assert "report.json holds" not in said


def test_the_text_names_the_tests_with_pictures_that_have_answers(snapshot: Path) -> None:
    data = json.loads((snapshot / "report.json").read_text(encoding="utf-8"))
    logs = read_log_list((snapshot / "logs" / LOG_LIST).read_bytes())
    for parts, named in (
        ((), []),
        (("graphs",), ["of the graph test are"]),
        (("pictures", "graphs"), ["of the picture test and the graph test are"]),
    ):
        there = {part: {"models": []} for part in parts}
        said = " ".join(read_me(data | there, logs, 9, SECOND).split())
        assert re.findall(r"The questions (.*? are) not in the file of the edition", said) == named


# --------------------------------------------------------------------------
# What is refused
# --------------------------------------------------------------------------


def refused(logs: Path, out: Path, capsys: pytest.CaptureFixture[str], *options: str) -> str:
    """Ask for a snapshot that is refused, and return what is said of it; nothing is left."""
    beside = sorted(out.parent.iterdir()) if out.parent.is_dir() else []
    capsys.readouterr()
    assert main(["snapshot", str(logs), "--out", str(out), *(options or TOLD)]) == 1
    said = capsys.readouterr()
    assert not said.out
    assert (sorted(out.parent.iterdir()) if out.parent.is_dir() else []) == beside
    return said.err


def test_simulated_results_are_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    made = tmp_path / "logs"
    ask(made, "steady", limit=3)
    said = refused(made, tmp_path / "out", capsys, "--edition", "demo")
    assert said == (
        "No snapshot: simulated models answered in it, and their answers are no results.\n"
    )


def test_a_folder_that_holds_something_is_left_alone(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "notes.txt").write_text("mine", encoding="utf-8")
    assert "is there already and not empty" in refused(logs, out, capsys)
    assert (out / "notes.txt").read_text(encoding="utf-8") == "mine"
    file = tmp_path / "file"
    file.write_text("mine", encoding="utf-8")
    assert "is there already and not empty" in refused(logs, file, capsys)


def test_an_empty_folder_is_taken(logs: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    assert READ_ME in files(frozen(logs, out, "--until", FIRST, "--edition", "demo"))
    assert [path.name for path in tmp_path.iterdir()] == ["out"]


def test_the_folders_above_are_made_when_the_results_are_complete(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    above = tmp_path / "of a year"
    out = above / "of a month" / "results"
    refused(logs, out, capsys, "--until", "2026-11-01")
    assert not [*tmp_path.iterdir()]
    assert READ_ME in files(frozen(logs, out, "--until", FIRST, "--edition", "demo"))
    assert [path.name for path in tmp_path.rglob("*")][:3] == [above.name, "of a month", "results"]


@NOT_AS_ROOT
def test_a_place_that_cannot_be_written_to_is_named_before_the_work_begins(
    logs: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("mostlyright.cli._report", None)
    closed, file = tmp_path / "closed", tmp_path / "file"
    closed.mkdir(mode=0o555)
    file.write_text("mine", encoding="utf-8")
    for out, why in (
        (closed / "new" / "results", "Permission denied"),
        (file / "results", "Not a directory"),
    ):
        assert main(["snapshot", str(logs), "--out", str(out)]) == 2
        said = capsys.readouterr()
        assert said.err == f"{out} cannot be used: {why}. Give another file or folder.\n"
        assert not said.out
    assert not [*closed.iterdir()]


def test_one_log_is_no_folder_of_logs(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A snapshot of a log alone had the answers and no log."""
    for given in (next(logs.glob("*.eval")), tmp_path / "nowhere"):
        assert refused(given, tmp_path / "out", capsys) == (
            f"No snapshot: {given} is not a folder. Give the folder that holds the logs.\n"
        )


def test_the_questions_of_every_edition_have_to_be_at_hand(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    made = tmp_path / "logs"
    file, other = tmp_path / "mars.jsonl", tmp_path / "other.jsonl"
    write_edition(build_edition("mars-2030", per_template=1, salt="another draw"), file)
    dated(made, ask(made, "steady", file, limit=3), f"{FIRST}T09:00:00", model=NORTH)
    lacking = (
        "No snapshot: the questions of edition mars-2030 are missing: this program does not hold "
        "the edition with which the logs were made. Use the version of the program that does.\n"
    )
    assert refused(made, tmp_path / "out", capsys, "--edition", "mars-2030") == lacking
    # So it is when the questions of a further edition are there.
    dated(made, ask(made, "steady", "harder-2026-12", limit=3), f"{FIRST}T10:00:00", model=NORTH)
    options = ("--edition", "mars-2030", "--harder", "harder-2026-12")
    assert refused(made, tmp_path / "out", capsys, *options) == lacking
    # Two editions of one name cannot both have a file.
    second = tmp_path / "more"
    dated(second, ask(second, "steady", limit=3), f"{FIRST}T09:00:00", model=NORTH)
    write_edition(build_edition("demo", per_template=1, generator=HARDER_GENERATOR_VERSION), other)
    dated(second, ask(second, "steady", other, limit=3), f"{FIRST}T10:00:00", model=NORTH)
    digest = json.loads((tmp_path / "other.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert digest["name"] == "demo"
    said = refused(second, tmp_path / "out", capsys, "--harder", str(other))
    assert said == (
        "No snapshot: two editions have the name demo, and the folder can hold the questions of "
        "one alone. Give one of them another name.\n"
    )


def test_a_damaged_log_is_named(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without a list nobody can say what it held, so the results may lack its answers."""
    copy = Path(shutil.copytree(logs, tmp_path / "logs"))
    first, second = sorted(copy.glob("*.eval"))[:2]
    data = first.read_bytes()
    first.write_bytes(data[: len(data) // 2])
    assert refused(copy, tmp_path / "out", capsys) == (
        f"No snapshot: {first.name} could not be read. Damage or a run that is still writing it "
        "can be the reason: wait, put a whole copy in its place, or take it out of the folder.\n"
    )
    whole = second.read_bytes()
    second.write_bytes(whole[:900])
    said = refused(copy, tmp_path / "out", capsys)
    assert f"{first.name} and {second.name} could not be read. Damage or a run that is" in said
    assert "put whole copies in their places, or take them out of the folder." in said
    # A log can also be read well enough for the results, and hold a damaged reply.
    first.write_bytes(data)
    second.write_bytes(whole)
    _damage(second)
    assert refused(copy, tmp_path / "out", capsys) == (
        f"{second} cannot be published: the file is damaged or incomplete. Put a whole copy of "
        "it in its place, or take it out of the folder.\n"
    )


def test_a_log_that_the_results_use_is_never_missing(published: Path, tmp_path: Path) -> None:
    guide = Path(shutil.copytree(published, tmp_path / "guide"))
    listing = guide / "logs" / LOG_LIST
    entries = read_log_list(listing.read_bytes())
    listing.write_text(log_list(entries[1:]), encoding="utf-8")
    with pytest.raises(SnapshotError) as stopped:
        freeze(guide, tmp_path / "out")
    assert str(stopped.value).startswith(f"{entries[0]['name']} went missing from the folder")
    assert not (tmp_path / "out").exists()


def test_a_folder_among_the_logs_is_refused(logs: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The next report from these logs would take the copies for logs of their own."""
    assert "lies in the folder of the logs" in refused(logs, logs / "results", capsys)


def test_logs_that_give_no_report_leave_nothing(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    said = refused(logs, tmp_path / "out", capsys, "--until", "2026-11-01")
    assert said.startswith("No report from the logs begun by the end of 2026-11-01 (UTC):")


def changed_byte(folder: Path) -> str:
    path = next(folder.glob(f"{SECOND}T10*.eval"))
    data = bytearray(path.read_bytes())
    data[-1] ^= 1
    path.write_bytes(data)
    return f"{path.name} is not the file that the list gives"


def other_answers(folder: Path) -> str:
    """Put another log under the name of one: every byte of it is sound."""
    path, other = next(folder.glob(f"{SECOND}T10*.eval")), next(folder.glob(f"{SECOND}T23*.eval"))
    path.write_bytes(other.read_bytes())
    return f"{path.name} is not the file that the list gives"


def without_a_log(folder: Path) -> str:
    path = next(folder.glob(f"{SECOND}T10*.eval"))
    path.unlink()
    return f"{path.name} is on the list and not in the folder"


def one_more(folder: Path) -> str:
    path = next(folder.glob(f"{SECOND}T10*.eval"))
    shutil.copy2(path, folder / f"{SECOND}T12-00-00-00-00_mostlyright_more.eval")
    return f"{SECOND}T12-00-00-00-00_mostlyright_more.eval is not on the list"


def unreadable_list(folder: Path) -> str:
    (folder / LOG_LIST).write_text("{}", encoding="utf-8")
    return "the list cannot be read: it is not a list of logs of format 1"


@pytest.mark.parametrize(
    "change", [changed_byte, other_answers, without_a_log, one_more, unreadable_list]
)
def test_logs_that_are_not_the_published_ones_are_refused(
    change: Callable[[Path], str],
    published: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    copy = shutil.copytree(published / "logs", tmp_path / "logs")
    expected = change(copy)
    assert refused(copy, tmp_path / "out", capsys, "--until", SECOND, *TOLD) == (
        f"No snapshot: the logs are not as the list beside them says.\n  {expected}\n"
    )


def test_the_list_is_found_when_the_folder_above_the_logs_is_given(
    published: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    copy = Path(shutil.copytree(published, tmp_path / "copy"))
    expected = changed_byte(copy / "logs")
    assert refused(copy, tmp_path / "out", capsys).endswith(f"  {expected}\n")


def test_the_results_of_a_day_do_not_need_the_logs_of_later_days(
    published: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    copy = shutil.copytree(published / "logs", tmp_path / "logs")
    for path in copy.glob(f"{THIRD}*"):
        path.unlink()
    out = frozen(copy, tmp_path / "out", "--until", SECOND, *TOLD)
    assert json.loads((out / "report.json").read_bytes())["until"] == SECOND
    # For the results of all days, the logs of the third day are missing.
    said = refused(copy, tmp_path / "all", capsys)
    assert said.count(" is on the list and not in the folder\n") == 2


def test_the_options_are_those_of_the_report(capsys: pytest.CaptureFixture[str]) -> None:
    """A part that `report` can take in is never missing in a snapshot."""

    def options(command: str) -> set[str]:
        with pytest.raises(SystemExit) as stopped:
            main([command, "--help"])
        said = capsys.readouterr().out
        assert not stopped.value.code and said.startswith(f"usage: mostlyright {command} ")
        return {word.strip(",]") for word in said.split() if word.startswith("--")}

    assert options("snapshot") >= options("report") > {"--harder", "--readers", "--until"}
