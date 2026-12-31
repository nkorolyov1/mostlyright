"""The results of an earlier day, built from all the logs with `report --until`.

Every reply in this module comes from a simulated model, and the days of the logs are invented.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path
from typing import Any

import pytest
from inspect_ai.log import read_eval_log, write_eval_log

import mostlyright
from mostlyright.cli import main
from mostlyright.recheck import make_report, read_report, report_lines
from mostlyright.report import ANSWERS_FILE, history, read_parts
from mostlyright.rules import METHOD_VERSION

from .test_published_logs import ADDRESS, CODE
from .test_recheck import ask

STEADY, CARELESS = "mockllm/simulated-steady", "mockllm/simulated-careless"
FIRST, SECOND, THIRD = "2026-11-02", "2026-11-03", "2026-11-04"
WRITTEN_SECOND = "3 November 2026"
#: What the guide is built with in these tests; the harder questions are asked on the third day.
OPTIONS = ("--edition", "demo", "--harder", "harder-2026-12", "--address", ADDRESS)
PUBLISHED = (*OPTIONS, "--publish-logs", "--code-link", CODE)


def dated(
    logs: Path, names: list[str], begun: str, *, model: str = "", **metadata: str
) -> list[Path]:
    """Give logs another time at which they were begun, in UTC, and the names that go with it.

    The answers follow a minute after one another, as they do in a run.  With model, the logs
    name this invented model in place of the simulated one that gave the answers.
    """
    first = datetime.fromisoformat(f"{begun}+00:00")
    found = []
    for name in names:
        log = read_eval_log(str(logs / name))
        log.eval.created = first.isoformat()
        log.eval.model = model or log.eval.model
        log.eval.metadata = {**(log.eval.metadata or {}), **metadata}
        log.stats.started_at = first.isoformat()
        for place, sample in enumerate(log.samples or ()):
            sample.started_at = (first + timedelta(minutes=place)).isoformat()
            sample.completed_at = (first + timedelta(minutes=place + 1)).isoformat()
        log.stats.completed_at = (first + timedelta(minutes=len(log.samples or ()))).isoformat()
        stamp = re.sub(r"[:+]", "-", first.isoformat())
        path = logs / f"{stamp}_{name.split('_', 1)[1]}"
        write_eval_log(log, str(path))
        (logs / name).unlink()
        found.append(path)
    return found


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two simulated models that were asked on three days, and four files that are no logs."""
    folder = tmp_path_factory.mktemp("logs")
    dated(folder, ask(folder, "steady", limit=30), f"{FIRST}T09:00:00")
    # This log was begun a minute before midnight, and its answers came after it.
    dated(folder, ask(folder, "steady"), f"{SECOND}T23:59:00")
    dated(folder, ask(folder, "careless", limit=50), f"{SECOND}T10:00:00")
    # On the third day: the rest, a picture test, another effort and the harder questions.
    third = ask(folder, "careless", tests=(mostlyright.mostlyright_pictures,))
    third += ask(folder, "careless", limit=9, reasoning_effort="high")
    third += ask(folder, "steady", "harder-2026-12", limit=6)
    dated(folder, third, f"{THIRD}T00:00:00")
    for name in (f"{SECOND}T11-00-00-00-00", f"{THIRD}T11-00-00-00-00", "copy", f"{THIRD}-copy"):
        (folder / f"{name}_mostlyright_x.eval").write_bytes(b"cut off")
    return folder


@pytest.fixture(scope="module")
def two_days(tmp_path_factory: pytest.TempPathFactory, logs: Path) -> Path:
    """The files of the first two days alone, and those whose names do not say a time."""
    folder = tmp_path_factory.mktemp("two") / "logs"
    folder.mkdir()
    for path in logs.iterdir():
        if not path.name.startswith(f"{THIRD}T"):
            shutil.copy2(path, folder)
    assert len([*folder.iterdir()]) == 6 and len([*logs.iterdir()]) == 11
    return folder


def built(logs: Path, out: Path, *options: str) -> Path:
    assert main(["report", str(logs), "--out", str(out), *options]) == 0
    return out


@pytest.fixture(scope="module")
def as_of(tmp_path_factory: pytest.TempPathFactory, logs: Path) -> Path:
    """The guide of the second day, built from all the logs."""
    out = tmp_path_factory.mktemp("until")
    return built(logs, out, "--until", SECOND, *PUBLISHED)


@pytest.fixture(scope="module")
def alone(tmp_path_factory: pytest.TempPathFactory, two_days: Path) -> Path:
    """The guide that the program makes of the logs of the first two days alone."""
    out = tmp_path_factory.mktemp("alone")
    return built(two_days, out, "--today", SECOND, *PUBLISHED)


@pytest.fixture(scope="module")
def whole(tmp_path_factory: pytest.TempPathFactory, logs: Path) -> Path:
    """The guide of all the logs."""
    return built(logs, tmp_path_factory.mktemp("whole"), "--today", THIRD, *PUBLISHED)


NOTE = re.compile(
    r'<div role="note" style="[^"]*"><div class="wrap" style="[^"]*">([^<]*)</div></div>'
)


#: The part of the page of the data with the commands, and its place in the bar above it.
CHECK_IT_YOURSELF = re.compile(
    r'<li><a href="#check-it-yourself">Check it yourself</a></li>'
    r'|<section class="part" id="check-it-yourself">.*?</section>',
    re.DOTALL,
)


def files(folder: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def told(out: Path) -> Any:
    return json.loads((out / "report.json").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# The results of a day
# --------------------------------------------------------------------------


def test_the_guide_of_a_day_is_the_one_of_the_logs_until_then(as_of: Path, alone: Path) -> None:
    """Every file is the same, but for the notes that name the day."""
    found, expected = files(as_of), files(alone)
    assert found.keys() == expected.keys()
    apart = {name for name in found if found[name] != expected[name]}
    assert apart == {name for name in found if name.endswith(".html")} | {
        "report.json",
        "report.md",
    }
    for name in apart - {"report.json", "report.md"}:
        page, other = found[name].decode("utf-8"), expected[name].decode("utf-8")
        if name == "data/index.html":
            # From the address of the guide, its commands fetch the results of today.
            assert "uv run mostlyright" in other and "uv run mostlyright" not in page
            other, left_out = CHECK_IT_YOURSELF.subn("", other)
            assert left_out == 2
        assert NOTE.sub("", page) == other, name
    report = told(as_of)
    assert report.pop("until") == SECOND
    assert report == told(alone)
    note = (
        f"> These are the results from the logs that were begun by the end of {SECOND} (UTC), "
        "with every answer in them.\n\n"
    ).encode()
    assert found["report.md"].count(note) == 1
    assert found["report.md"].replace(note, b"") == expected["report.md"]


def test_the_later_logs_would_have_changed_the_results(whole: Path, as_of: Path) -> None:
    """The comparison above would say nothing if the third day had brought nothing."""
    assert "until" not in told(whole)
    now, then = told(whole), told(as_of)
    assert {run["row"] for run in now["models"]} == {STEADY, CARELESS, f"{CARELESS}@high"}
    assert {run["row"] for run in then["models"]} == {STEADY, CARELESS}
    assert {"harder", "pictures"} <= now.keys() and not {"harder", "pictures"} & then.keys()
    scored = [
        [run["overall"]["scored"] for run in data["models"] if run["row"] == CARELESS]
        for data in (then, now)
    ]
    assert scored == [[50], [120]]


def test_a_log_that_was_begun_before_midnight_counts_whole(as_of: Path, logs: Path) -> None:
    [run] = [run for run in told(as_of)["models"] if run["row"] == STEADY]
    assert run["overall"]["scored"] == 120
    newest = max(part.created for part in read_parts(logs, until=SECOND)[0])
    assert newest.startswith(f"{SECOND}T23:59")
    assert len(read_parts(logs, until=FIRST)[0]) == 1


def test_the_results_of_a_day_are_those_that_the_news_are_made_from(
    as_of: Path, logs: Path
) -> None:
    parts, _ = read_parts(logs)
    condition = next(part.condition for part in parts if part.condition.edition == "demo")
    [day] = [found for found in history(parts, condition) if found.day == SECOND]
    assert {
        row: {key: (found.scored, found.incorrect.count) for key, found in model.subjects.items()}
        for row, model in day.models.items()
    } == {
        run["row"]: {
            key: (found["scored"], found["incorrect"]["count"])
            for key, found in run["subjects"].items()
        }
        for run in told(as_of)["models"]
    }


def test_a_damaged_log_counts_for_the_day_in_its_name(logs: Path) -> None:
    def unread(until: str | None) -> list[str]:
        return sorted(item["log"].split("_")[0] for item in read_parts(logs, until=until)[1])

    # A name that does not begin with a time says no day, so its log stays on the list.
    always = [f"{THIRD}-copy", "copy"]
    assert unread(FIRST) == always
    assert unread(SECOND) == [f"{SECOND}T11-00-00-00-00", *always]
    assert unread(None) == unread(THIRD) == [
        f"{SECOND}T11-00-00-00-00", f"{THIRD}-copy", f"{THIRD}T11-00-00-00-00", "copy"
    ]  # fmt: skip


# --------------------------------------------------------------------------
# What the pages say of it
# --------------------------------------------------------------------------


def test_every_page_of_an_earlier_day_says_so_at_its_top(as_of: Path, whole: Path) -> None:
    pages = [name for name in files(as_of) if name.endswith(".html")]
    assert {"index.html", "cite/index.html", "data/index.html", "about/index.html"} <= {*pages}
    for name in pages:
        page = (as_of / name).read_text(encoding="utf-8")
        body = page[page.index("<body") :]
        [words] = NOTE.findall(page)
        which = "This page shows" if name == "index.html" else "These pages show"
        assert unescape(words) == (
            f"{which} the results from the logs that were begun by the end of {WRITTEN_SECOND} "
            "(UTC), with every answer in them."
        )
        # Nothing but the link that leads past the menu stands above the note.
        above = re.sub(r"<a class=\"skip\".*?</a>", "", body[: body.index('<div role="note"')])
        assert not re.sub(r"<[^>]*>", "", above).strip(), name
    for name, page in files(whole).items():
        if name.endswith(".html"):
            assert not NOTE.search(page.decode("utf-8")), name
            assert b"were begun by the end of 3" not in page


def test_the_citation_names_the_day_of_the_results(logs: Path, tmp_path: Path) -> None:
    """The question of another day may be shown, and the results are still those of their day."""
    options = ("--until", SECOND, "--today", "2026-11-20", *OPTIONS)
    out = built(logs, tmp_path / "out", *options)
    assert told(out)["about"]["day"] == SECOND
    cite = unescape((out / "cite/index.html").read_text(encoding="utf-8"))
    assert f"version of {WRITTEN_SECOND}." in cite and "20 November" not in cite
    assert "20 November 2026" in (out / "index.html").read_text(encoding="utf-8")


CITED_DAY = (
    "The results of a cited day can be built from the logs: with the option --until and that day, "
    "the program takes the logs that were begun by the end of the day, in UTC, each with every "
    "answer in it. Its readme says how."
)


@pytest.mark.parametrize(
    ("options", "said"),
    [
        (("--publish-logs", "--code-link", CODE), True),
        (("--code-link", CODE), False),
        (("--publish-logs",), False),
        ((), False),
    ],
)
def test_the_page_cite_says_how_to_build_a_cited_day_when_a_reader_can(
    options: tuple[str, ...], said: bool, two_days: Path, tmp_path: Path
) -> None:
    out = built(two_days, tmp_path / "out", *OPTIONS, "--today", SECOND, *options)
    page = (out / "cite/index.html").read_text(encoding="utf-8")
    words = " ".join(unescape(re.sub(r"<[^>]*>", "", page)).split())
    assert (CITED_DAY in words) is said
    assert ("--until" in page) is said
    if said:
        assert f'Its <a href="{CODE}">readme</a> says how.' in page


# --------------------------------------------------------------------------
# What is refused
# --------------------------------------------------------------------------


def no_report(logs: Path, until: str, capsys: pytest.CaptureFixture[str], *options: str) -> str:
    """Return why there is no report of a day, after the words that name the day."""
    out = logs.parent / "no report"
    capsys.readouterr()
    assert main(["report", str(logs), "--out", str(out), "--until", until, *options]) == 1
    assert not out.exists()
    said = capsys.readouterr()
    start = f"No report from the logs begun by the end of {until} (UTC): "
    assert not said.out and said.err.startswith(start) and said.err.count("\n") == 1
    return said.err.removeprefix(start).rstrip()


def test_a_day_before_the_first_log_is_answered_with_the_day_of_that_log(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The folder has logs, and it would be wrong to say that it has none."""
    whole = tmp_path / "whole"
    shutil.copytree(logs, whole, ignore=shutil.ignore_patterns("*_x.eval"))
    first = "the first log with an answer for this report in {} was begun on {}. "
    later = "Give that day or a later one."
    assert no_report(whole, "2026-11-01", capsys) == first.format(whole, FIRST) + later
    # The harder questions were asked on the third day.
    harder = ("--edition", "harder-2026-12")
    assert no_report(whole, SECOND, capsys, *harder) == first.format(whole, THIRD) + later
    built(whole, tmp_path / "third", "--until", THIRD, *harder)
    # They are no report when they are named beside the questions of the guide.
    folder = tmp_path / "logs"
    dated(folder, ask(folder, "steady", "harder-2026-12", limit=3), f"{FIRST}T09:00:00")
    without = ask(folder, "steady", limit=3, decline_option=False)
    dated(folder, without, f"{SECOND}T09:00:00")
    beside = ("--harder", "harder-2026-12")
    assert no_report(folder, FIRST, capsys, *beside) == first.format(folder, SECOND) + later
    # Nor is a log with another choice than the one that was asked for.
    dated(folder, ask(folder, "steady", limit=3), f"{THIRD}T09:00:00")
    choice = ("--edition", "demo", "--decline-option", "yes")
    assert no_report(folder, FIRST, capsys, *choice) == first.format(folder, THIRD) + later


def test_a_day_before_a_log_of_today_is_answered_without_a_day_to_give(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The option takes only a day that is over."""
    folder = tmp_path / "logs"
    begun = f"{datetime.now(UTC) + timedelta(days=1):%Y-%m-%dT%H:%M:%S}"
    dated(folder, ask(folder, "steady", limit=3), begun)
    assert no_report(folder, FIRST, capsys) == (
        f"the first log with an answer for this report in {folder} was begun on {begun[:10]}. "
        "Leave --until out."
    )


def test_a_folder_without_a_log_gives_no_report_of_any_day(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "logs"
    folder.mkdir()
    why = f"There is no log of the task mostlyright in {folder}."
    assert no_report(folder, FIRST, capsys) == why


def test_a_day_before_the_first_log_is_answered_with_its_day_also_when_none_suits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With an edition that no log has, the folder was said to have no log."""
    folder = tmp_path / "logs"
    dated(folder, ask(folder, "steady", limit=2), f"{SECOND}T09:00:00")
    first = f"the first log of the task mostlyright in {folder} was begun on {SECOND}. "
    asked = ("--edition", "harder-2026-12")
    assert no_report(folder, FIRST, capsys, *asked) == first + "Give that day or a later one."
    why = "No log of the task matches the edition and options asked for."
    assert no_report(folder, SECOND, capsys, *asked) == why


def test_a_log_that_cannot_be_read_is_named_when_it_may_be_an_earlier_one(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It may be the one that was meant.  Two of the four files do not say of which day they are."""
    assert no_report(logs, "2026-11-01", capsys) == (
        f"the first log with an answer for this report in {logs} that can be read was begun on "
        f"{FIRST}. Give that day or a later one. {THIRD}-copy_mostlyright_x.eval could not be "
        "read (LogError); it may be damaged, or a run may still be writing it. 1 other log could "
        "not be read either. Wait, or put whole copies in their places."
    )
    folder = tmp_path / "logs"
    [log] = dated(folder, ask(folder, "steady", limit=2), f"{THIRD}T09:00:00")
    damaged = f"{SECOND}T09-00-00-00-00_mostlyright_damaged.eval"
    (folder / damaged).write_bytes(log.read_bytes()[:900])
    note = (
        f"{damaged} could not be read (LogError); it may be damaged, or a run may still be "
        "writing it. Wait, or put a whole copy in its place."
    )
    assert no_report(folder, FIRST, capsys) == (
        f"the first log with an answer for this report in {folder} that can be read was begun on "
        f"{THIRD}. Give that day or a later one. {note}"
    )
    # One of a later day is not the first one.
    later = f"{THIRD[:-1]}9T09-00-00-00-00_mostlyright_damaged.eval"
    (folder / damaged).rename(folder / later)
    assert no_report(folder, FIRST, capsys) == (
        f"the first log with an answer for this report in {folder} was begun on {THIRD}. "
        "Give that day or a later one."
    )
    (folder / later).rename(folder / damaged)
    log.unlink()
    for day in (FIRST, SECOND):
        assert no_report(folder, day, capsys) == (
            f"There is no log of the task mostlyright in {folder} that can be read. {note}"
        )


@pytest.mark.parametrize("days", [0, 1])
def test_a_day_that_is_not_over_is_refused(
    days: int, logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """More logs can be made until its end, so its results are not settled."""
    day = (datetime.now(UTC) + timedelta(days=days)).date().isoformat()
    with pytest.raises(SystemExit) as stopped:
        main(["report", str(logs), "--out", str(tmp_path / "out"), "--until", day])
    assert stopped.value.code == 2
    assert "give a day that is over in UTC" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_a_report_under_another_version_of_the_method_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The pages name the method of the program, and its number would stand over old verdicts."""
    made = tmp_path / "logs"
    made.mkdir()
    dated(made, ask(made, "steady"), f"{FIRST}T09:00:00", method_version="0.1")
    capsys.readouterr()
    for more in ((), ("--until", FIRST)):
        assert main(["report", str(made), "--out", str(tmp_path / "out"), *more]) == 1
        said = capsys.readouterr()
        assert not said.out
        assert "judged by version 0.1 of the method" in said.err
        assert f"this program has version {METHOD_VERSION}" in said.err
        assert not (tmp_path / "out").exists()


# --------------------------------------------------------------------------
# Making it again
# --------------------------------------------------------------------------


def test_the_report_of_a_day_comes_out_the_same_from_all_the_logs(logs: Path, as_of: Path) -> None:
    remade = make_report(read_report(as_of / "report.json"), logs, as_of)
    assert remade.same and {*remade.same_files} == {"report.md", ANSWERS_FILE}
    # The logs of the third day are no part of it, and nobody has to be told of them.
    assert remade.not_named == remade.missing == []


def test_a_report_with_a_later_log_than_its_day_does_not_come_out_the_same(
    logs: Path, whole: Path
) -> None:
    remade = make_report(told(whole) | {"until": SECOND}, logs, whole)
    assert not remade.same and remade.missing
    assert "Used by the report and not among the logs that were read:" in report_lines(remade)
