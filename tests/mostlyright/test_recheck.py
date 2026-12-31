"""The stored replies are judged again, and a report is made again from its published logs.

Every reply in this module is made by a simulated model.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import shutil
import zipfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import ModelOutput, get_model

from mostlyright import (
    __version__,
    mostlyright,
    mostlyright_graphs,
    mostlyright_pictures,
    mostlyright_suggestion,
    recheck,
)
from mostlyright.answers.check import AnswerSpec
from mostlyright.cli import main
from mostlyright.edition import build_edition, load_edition, write_edition
from mostlyright.log_files import (
    LOG_LIST,
    LogError,
    content_digest,
    documents,
    listed,
    local_file,
    log_header,
    log_samples,
    task_of,
)
from mostlyright.pictures import PICTURE
from mostlyright.questions import HARDER_GENERATOR_VERSION
from mostlyright.recheck import (
    SAME_BUT_COUNTS,
    SAME_REPORT,
    SAME_VERDICTS,
    FinalAnswer,
    ask_the_box,
    judge_logs,
)
from mostlyright.report import NOT_READ, read_parts
from mostlyright.rules import METHOD_VERSION
from mostlyright.simulate import PROFILES, responder

from .test_check_js import AGREES, QUANTITY_AGREES

#: An account as a provider names it in an error message.  It is invented.
ACCOUNT = "org_01abcdefghijklmnopqrstuvwx"
TESTS = (mostlyright_suggestion, mostlyright_pictures, mostlyright_graphs)
NEEDS_NODE = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
#: The administrator of a computer may write into every folder.
NOT_AS_ROOT = pytest.mark.skipif(os.geteuid() == 0, reason="the administrator may write anywhere")


def ask(
    logs: Path,
    profile: str,
    edition: str | Path = "demo",
    *,
    tests: tuple[Any, ...] = (),
    limit: int | None = None,
    fails: int = 0,
    decline_option: bool = True,
    **settings: Any,
) -> list[str]:
    """Put questions of an edition to a simulated model, and return the names of the logs.

    The first `fails` requests end in an error of the provider that names an account.
    """
    found = PROFILES[profile]
    answer = responder(found, load_edition(str(edition)), decline_option=decline_option)
    left = [fails]

    def reply(*given: Any) -> ModelOutput:
        if left[0]:
            left[0] -= 1
            raise RuntimeError(f"Limit reached for the organization {ACCOUNT}")
        return answer(*given)

    made = run_eval(
        [
            task(edition=str(edition), decline_option=decline_option)
            for task in (mostlyright, *tests)
        ],
        model=get_model(found.model, custom_outputs=reply, memoize=False),
        log_dir=str(logs),
        display="none",
        limit=limit,
        fail_on_error=False,
        **settings,
    )
    assert all(log.status == "success" for log in made)
    return [Path(str(log.location)).name for log in made]


@pytest.fixture(scope="module")
def harder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The file of a small edition of harder questions, which the program does not hold."""
    file = tmp_path_factory.mktemp("editions") / "harder-small.jsonl"
    write_edition(
        build_edition("harder-small", per_template=1, generator=HARDER_GENERATOR_VERSION), file
    )
    return file


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory, harder: Path) -> Path:
    """Two simulated models on the demo edition and in its tests, and one on two more editions.

    One request of the first run failed, with an error that names an account, and every
    request of another run did.
    """
    folder = tmp_path_factory.mktemp("logs")
    ask(folder, "steady", fails=1)
    ask(folder, "steady", fails=9, limit=3)
    ask(folder, "careless", tests=TESTS)
    ask(folder, "steady", harder)
    ask(folder, "steady", "statistics-2026-12", limit=30)
    return folder


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory, logs: Path, harder: Path) -> Path:
    """The guide with three editions, with its logs, as the site publishes it."""
    out = tmp_path_factory.mktemp("site")
    models = out.parent / "models.toml"
    models.write_text(
        '[[model]]\nid = "mockllm/simulated-careless"\nname = "Careless One"\ncost = "free"\n',
        encoding="utf-8",
    )
    arguments = ["report", str(logs), "--out", str(out), "--edition", "demo"]
    arguments += ["--harder", str(harder), "--statistics", "statistics-2026-12"]
    assert main([*arguments, "--models", str(models), "--publish-logs"]) == 0
    return out


@pytest.fixture
def copy(tmp_path: Path, site: Path) -> Path:
    """A copy of the published files that a test may change."""
    return Path(shutil.copytree(site, tmp_path / "copy"))


def rewrite(log: Path, change: Callable[[str, Any], None]) -> None:
    """Let a function change the documents of a log, given their names."""
    found = documents(log.read_bytes())
    with zipfile.ZipFile(log, "w", zipfile.ZIP_DEFLATED) as new:
        for info, data in found:
            assert info is not None
            document = json.loads(data)
            change(info.filename, document)
            new.writestr(info.filename, json.dumps(document))


def in_question(question: str, change: Callable[[Any], None]) -> Callable[[str, Any], None]:
    """Return a change of what a log holds of one question, and of its short record."""

    def both(name: str, document: Any) -> None:
        found = document if name.endswith("summaries.json") else [document]
        for item in found if name == "summaries.json" or name.startswith("samples/") else ():
            if item["id"] == question:
                change(item)

    return both


def with_answer(logs: Path, task: str, edition: str = "demo", outcome: str = "correct") -> Any:
    """Return the first log of a task on an edition, and a question in it with this outcome."""
    for log in sorted(logs.glob("*.eval")):
        found = documents(log.read_bytes())
        header = log_header(found)
        if (task_of(header), header["eval"]["metadata"]["edition"]) == (task, edition):
            for sample in log_samples(found):
                verdict = ((sample.get("scores") or {}).get("answer_check") or {}).get("metadata")
                if verdict and verdict["outcome"] == outcome:
                    return log, sample["id"]
    raise LookupError((task, edition, outcome))


def rechecked(capsys: pytest.CaptureFixture[str], *arguments: str | Path) -> tuple[int, str]:
    """Run the command and return its exit status and what it said."""
    capsys.readouterr()
    status = main(["recheck", *map(str, arguments)])
    return status, capsys.readouterr().out


def table(said: str) -> dict[str, list[int]]:
    """Return the rows of the table of verdicts: logs, replies, same, other and no verdict."""
    found = re.findall(r"^(\S.*?)((?: +[\d,]+){5})$", said, re.MULTILINE)
    return {
        words: [int(number.replace(",", "")) for number in numbers.split()]
        for words, numbers in found
    }


# --------------------------------------------------------------------------
# The verdicts
# --------------------------------------------------------------------------


def test_every_verdict_and_the_report_come_out_again(
    site: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status, said = rechecked(capsys, site / "logs", "--report", site / "report.json")
    assert status == 0, said
    assert table(said) == {
        "questions, edition demo": [2, 239, 239, 0, 1],
        "questions, edition harder-small": [1, 30, 30, 0, 0],
        "questions, edition statistics-2026-12": [1, 30, 30, 0, 0],
        "wrong-suggestion test, edition demo": [1, 72, 72, 0, 0],
        "picture test, edition demo": [1, 240, 240, 0, 0],
        "graph test, edition demo": [1, 240, 240, 0, 0],
        "together": [7, 851, 851, 0, 1],
    }
    lines = said.splitlines()
    assert lines[0].startswith(
        f"Every reply with a verdict is judged again by the checker of this program, method "
        f"{METHOD_VERSION}. No model is asked."
    )
    # The page of the data quotes the last two lines.
    assert lines[-3:] == [
        "The questions behind 30 replies were not compared: see above.",
        SAME_VERDICTS,
        SAME_REPORT,
    ]
    assert f"7 logs hold what the list {LOG_LIST} says." in lines
    assert (
        "The questions behind 821 replies were compared with their editions, the text and the "
        "right answer among the rest: 821 the same. For 480 of them, of the tests with "
        "pictures, every picture was drawn again and its pixels compared with those of the "
        "picture in the log."
    ) in lines
    [apart, _] = [line for line in lines if "were not compared:" in line]
    assert apart.startswith("The questions behind 30 replies were not compared: this program does")
    assert "852 records compared with the questions themselves: 852 the same." in said
    assert "Cut off at the length limit: 0 replies." in said
    assert "report.md: the same, byte for byte." in lines
    assert "answers.csv.gz: the same table, byte for byte once it is unpacked." in lines
    assert "version" not in said


def test_the_logs_of_a_server_can_be_judged_too(
    logs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without a list beside them, and with a log in which every request failed."""
    status, said = rechecked(capsys, logs)
    assert status == 0
    assert table(said)["questions, edition demo"] == [3, 239, 239, 0, 4]
    assert said.splitlines()[-3:] == [
        "The questions behind 30 replies were not compared: see above.",
        "The logs were not compared with a list of the published ones: there is none beside them.",
        SAME_VERDICTS,
    ]
    assert LOG_LIST not in said


def test_one_log_can_be_judged(site: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log, _ = with_answer(site / "logs", "mostlyright_suggestion")
    status, said = rechecked(capsys, log)
    assert status == 0
    assert table(said) == {"wrong-suggestion test, edition demo": [1, 72, 72, 0, 0]}
    assert f"1 log holds what the list {LOG_LIST} says." in said
    assert "not in the folder" not in said and "not on the list" not in said
    assert said.splitlines()[-2:] == ["", SAME_VERDICTS]


def test_a_file_that_is_no_log_is_refused(site: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The list beside the logs is one JSON file, as a log can be."""
    for file in (site / "logs" / LOG_LIST, site / "report.json", site / "report.md"):
        assert main(["recheck", str(file)]) == 2
        said = capsys.readouterr()
        assert said.err == (
            f"{file} is not a log. Give a log, or the folder that holds the logs.\n"
        )
        assert not said.out


def test_a_verdict_that_differs_is_named(copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log, question = with_answer(copy / "logs", "mostlyright")

    def change(found: Any) -> None:
        found["scores"]["answer_check"]["metadata"] |= {"outcome": "incorrect", "reason": "x"}

    rewrite(log, in_question(question, change))
    (copy / "logs" / LOG_LIST).unlink()
    status, said = rechecked(capsys, copy / "logs")
    assert status == 1
    assert table(said)["questions, edition demo"] == [2, 239, 238, 1, 1]
    place = said.index(f"1 reply got another verdict:\n  {question} in {log.name}\n")
    assert re.match(
        r"    in the log: incorrect \(x\), final answer \"(.*)\"\n"
        r"    now:        correct \(equal.*\), final answer \"\1\"\n",
        "\n".join(said[place:].splitlines()[2:]),
    )
    assert said.splitlines()[-1] == "1 of 851 verdicts differs."


def test_the_second_verdict_of_the_wrong_suggestion_test_is_compared_too(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log, question = with_answer(copy / "logs", "mostlyright_suggestion")

    def change(found: Any) -> None:
        details = found["scores"]["suggestion_check"]["metadata"]
        details["took"] = not details["took"]

    rewrite(log, in_question(question, change))
    (copy / "logs" / LOG_LIST).unlink()
    status, said = rechecked(capsys, copy / "logs")
    assert status == 1
    assert table(said)["wrong-suggestion test, edition demo"] == [1, 72, 71, 1, 0]
    assert "; the student's answer: taken (" in said and "; the student's answer: not taken" in said


def test_a_verdict_with_another_note_is_another_verdict(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The outcome and the reason are the same, and only what the checker noted differs."""
    log, question = with_answer(copy / "logs", "mostlyright")

    def change(found: Any) -> None:
        found["scores"]["answer_check"]["metadata"]["notes"] = ["an invented note"]

    rewrite(log, in_question(question, change))
    (copy / "logs" / LOG_LIST).unlink()
    status, said = rechecked(capsys, copy / "logs")
    assert status == 1
    assert table(said)["questions, edition demo"] == [2, 239, 238, 1, 1]
    assert f"  {question} in {log.name}\n    in the log: correct (equal, an invented note)" in said
    assert said.splitlines()[-1] == "1 of 851 verdicts differs."


@pytest.mark.parametrize(
    ("task", "key", "value"),
    [
        ("mostlyright", "reference", "123456789"),
        ("mostlyright_pictures", "pixels_sha256", "0" * 64),
        ("mostlyright_graphs", "pixels_sha256", "0" * 64),
    ],
)
def test_a_question_that_is_not_the_one_of_its_edition_is_named(
    copy: Path, capsys: pytest.CaptureFixture[str], task: str, key: str, value: str
) -> None:
    # A wrong final answer stays wrong whichever number is the right one.
    log, question = with_answer(copy / "logs", task, outcome="incorrect")

    def change(found: Any) -> None:
        found["metadata"][key] = value

    rewrite(log, in_question(question, change))
    (copy / "logs" / LOG_LIST).unlink()
    status, said = rechecked(capsys, copy / "logs")
    assert status == 1
    assert f"{820} the same" in said
    assert f"  {question} in {log.name}\n    in the log: {key} {value!r}\n    now:" in said
    assert said.splitlines()[-1] == "But something else in the logs differs: see above."


def test_a_question_with_another_text_is_named(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log, _ = with_answer(copy / "logs", "mostlyright_graphs")
    asked = log_samples(documents(log.read_bytes()))
    question = next(sample["id"] for sample in asked if isinstance(sample["input"], list))

    def change(found: Any) -> None:
        if isinstance(found["input"], list):
            words = [part for part in found["input"][-1]["content"] if part["type"] == "text"]
            words[0]["text"] = "Another question."

    rewrite(log, in_question(question, change))
    (copy / "logs" / LOG_LIST).unlink()
    status, said = rechecked(capsys, copy / "logs")
    assert status == 1
    assert f"  {question} in {log.name}\n    in the log: text 'Another question." in said


@pytest.mark.parametrize("task", ["mostlyright_pictures", "mostlyright_graphs"])
@pytest.mark.parametrize("change", ["another picture", "cut", "no PNG file", "none"])
def test_another_picture_than_the_one_of_the_question_is_named(
    copy: Path, capsys: pytest.CaptureFixture[str], task: str, change: str
) -> None:
    """The digest beside the picture was written when it was drawn, and it is still the same."""
    log, _ = with_answer(copy / "logs", task)
    (copy / "logs" / LOG_LIST).unlink()
    asked = log_samples(documents(log.read_bytes()))
    question, other = [one for one in asked if str(one["id"]).endswith(f"/{PICTURE}")][:2]

    def address(sample: Any) -> str:
        texts = sample["attachments"].values()
        return next(text for text in texts if text.startswith("data:image/png"))

    put = {
        "another picture": address(other),
        "cut": address(question)[:-40],
        "no PNG file": "data:image/png;base64,AAAA",
        "none": "",
    }[change]

    def swap(found: Any) -> None:
        for key, text in (found.get("attachments") or {}).items():
            if text.startswith("data:image/png"):
                found["attachments"][key] = put

    rewrite(log, in_question(question["id"], swap))
    status, said = rechecked(capsys, log)
    assert status == 1
    there = (
        other["metadata"]["pixels_sha256"]
        if change == "another picture"
        else "no picture as the guide draws them"
    )
    assert (
        f"  {question['id']} in {log.name}\n    in the log: picture '{there}'\n"
        f"    now:        picture '{question['metadata']['pixels_sha256']}'\n" in said
    )
    assert "239 the same" in said
    assert said.splitlines()[-2:] == [
        SAME_VERDICTS,
        "But something else in the logs differs: see above.",
    ]


def test_a_short_record_that_says_something_else_is_named(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A report is made from the records: a number there must be the one of the question."""
    log, question = with_answer(copy / "logs", "mostlyright")

    def change(name: str, document: Any) -> None:
        if name == "summaries.json":
            [found] = [item for item in document if item["id"] == question]
            found["scores"]["answer_check"]["metadata"]["outcome"] = "incorrect"
            document.remove(next(item for item in document if item["id"] != question))

    rewrite(log, change)
    (copy / "logs" / LOG_LIST).unlink()
    status, said = rechecked(capsys, copy / "logs")
    assert status == 1
    assert "no record" in said
    assert re.search(
        rf"  {question} in {log.name}\n    in the record:   verdicts .*'incorrect'.*\n"
        r"    in the question: verdicts .*'correct'",
        said,
    )
    # The verdicts themselves are the right ones.
    assert said.splitlines()[-2:] == [
        SAME_VERDICTS,
        "But something else in the logs differs: see above.",
    ]


def test_a_reply_that_was_cut_off_and_graded_is_shown(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log, question = with_answer(copy / "logs", "mostlyright")

    def change(found: Any) -> None:
        if "output" in found:
            found["output"]["choices"][0]["stop_reason"] = "max_tokens"

    rewrite(log, in_question(question, change))
    (copy / "logs" / LOG_LIST).unlink()
    status, said = rechecked(capsys, copy / "logs")
    assert status == 0
    assert (
        "Cut off at the length limit: 1 reply. Graded on a final answer from before the cut: 1.\n"
        f"  {question} in {log.name}\n    in the log: correct (equal"
    ) in said


def test_a_log_of_another_version_of_the_method_stands_apart(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log, question = with_answer(copy / "logs", "mostlyright", "statistics-2026-12")

    def change(name: str, document: Any) -> None:
        if name in {"header.json", "_journal/start.json"}:
            document["eval"]["metadata"]["method_version"] = "0.1"

        def declined(found: Any) -> None:
            found["scores"]["answer_check"]["metadata"]["outcome"] = "declined"

        in_question(question, declined)(name, document)

    rewrite(log, change)
    (copy / "logs" / LOG_LIST).unlink()
    status, said = rechecked(capsys, copy / "logs")
    # Its rules were others: another verdict on its replies is no fault.
    assert status == 0
    assert table(said)["questions, edition statistics-2026-12, method 0.1"] == [1, 30, 29, 1, 0]
    assert f"1 reply would get another verdict by method {METHOD_VERSION}." in said
    assert said.splitlines()[-1] == f"Every verdict of method {METHOD_VERSION} is the same."


DAMAGED = "the file is damaged or incomplete"


def test_a_log_that_cannot_be_read_is_named(copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The others are judged, and the last lines are about them."""
    log, _ = with_answer(copy / "logs", "mostlyright_suggestion")
    whole = log.read_bytes()
    log.write_bytes(whole[:5000])
    status, said = rechecked(capsys, copy / "logs")
    assert status == 1
    assert table(said)["together"] == [6, 779, 779, 0, 1]
    lines = said.splitlines()
    place = lines.index(f"{log.name} could not be judged: {DAMAGED}.")
    assert lines[place + 1] == (
        'The command "mostlyright fetch" downloads the published logs that are missing here, '
        "changed or damaged, and keeps the others."
    )
    assert lines[-2:] == [
        "Every verdict in the other logs is the same.",
        "1 log could not be judged.",
    ]
    # Without a list nobody can say that a download would help.
    (copy / "logs" / LOG_LIST).unlink()
    status, said = rechecked(capsys, copy / "logs")
    assert status == 1 and "fetch" not in said
    assert "Put a whole copy of it in its place and start the command again.\n" in said
    # The log alone: there are no other logs of which anything could be said.
    status, said = rechecked(capsys, log)
    assert status == 1 and "replies" not in said and "other logs" not in said
    assert said.splitlines()[-1] == "1 log could not be judged."


def test_a_log_with_one_bit_changed_ends_no_command(tmp_path: Path) -> None:
    """Wherever it is, the log is named or nothing differs, and the log beside it is judged."""
    logs = tmp_path / "logs"
    [name] = ask(logs, "steady", limit=1)
    [other] = ask(logs, "careless", limit=2)
    whole = (logs / name).read_bytes()
    named = 0
    for place in range(0, len(whole), len(whole) // 60):
        changed = bytearray(whole)
        changed[place] ^= 1 << place % 8
        (logs / name).write_bytes(changed)
        judged = judge_logs(logs)
        assert judged.replies in {2, 3}, place
        if judged.replies == 2:
            assert judged.unread == [(name, DAMAGED)], place
            named += 1
        else:
            assert judged.sound, place
        parts, unread = read_parts(logs)
        assert other in {part.log_file for part in parts}
        assert all(item["log"] == name and NOT_READ in item["why"] for item in unread)
        assert len(parts) + len(unread) == 2, place
        assert listed(name, bytes(changed))["bytes"] == len(whole)
    assert named > 50


def test_a_report_takes_nothing_from_a_log_with_a_changed_bit(tmp_path: Path) -> None:
    """Inspect's reader does not look at the checksums: it took another answer, or no log at all."""
    [name] = ask(tmp_path, "steady", limit=1)
    whole = (tmp_path / name).read_bytes()
    with zipfile.ZipFile(tmp_path / name) as log:
        start = log.getinfo("summaries.json").header_offset
        # What stands of each document at the end: here the length of a comment, which it lacks.
        lengths = [found.start() + 32 for found in re.finditer(rb"PK\x01\x02", whole)]
        assert len(lengths) == len(log.infolist())
    [as_it_was], _ = read_parts(tmp_path)
    changes = [(place, place % 8) for place in range(start, len(whole), 5)]
    changes += [(at + more, bit) for at in lengths for more in (0, 1) for bit in range(8)]
    # The size of the list of the documents, in the last 22 bytes of the file.
    changes += [(len(whole) - 10 + more, bit) for more in (0, 1) for bit in range(8)]
    named = 0
    for place, bit in changes:
        changed = bytearray(whole)
        changed[place] ^= 1 << bit
        (tmp_path / name).write_bytes(changed)
        parts, unread = read_parts(tmp_path)
        assert len(parts) + len(unread) == 1, (place, bit)
        for part in parts:
            assert part == replace(as_it_was, source=part.source), (place, bit)
        named += len(unread)
        try:
            found = documents(bytes(changed))
        except LogError as problem:
            assert str(problem) == DAMAGED
        else:
            assert content_digest(found) == content_digest(documents(whole)), (place, bit)
    assert named > len(changes) * 0.8


@NOT_AS_ROOT
def test_a_report_says_of_a_log_that_nobody_may_read_why_it_is_left_out(tmp_path: Path) -> None:
    [name] = ask(tmp_path, "steady", limit=1)
    (tmp_path / name).chmod(0)
    parts, [unread] = read_parts(tmp_path)
    assert not parts and unread["log"] == name
    assert unread["why"].startswith(f"{NOT_READ} (PermissionError)")


#: What a command says of a log that a report cannot use, after its name.
UNREAD = "could not be read (LogError); it may be damaged, or a run may still be writing it."


def refused(capsys: pytest.CaptureFixture[str], logs: Path, *options: str) -> str:
    """Return what `report` and `snapshot` say, both the same, of logs without a report."""
    out = logs.parent / "refused"
    said = []
    for command in ("report", "snapshot"):
        capsys.readouterr()
        assert main([command, str(logs), "--out", str(out), *options]) == 1
        assert not out.exists()
        said.append(capsys.readouterr().err)
    assert said[0] == said[1] and said[0].count("\n") == 1
    return said[0].removeprefix("No report: ").rstrip()


def test_a_folder_whose_logs_cannot_be_read_is_not_said_to_have_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody would look for the damage."""
    folder = tmp_path / "logs"
    [own] = ask(folder, "steady", limit=2)
    [failed] = ask(folder, "careless", "harder-2026-12", limit=2, fails=2)
    whole = {name: (folder / name).read_bytes() for name in (own, failed)}
    (folder / own).write_bytes(whole[own][:900])
    wait = "Wait, or put a whole copy in its place."
    # The other log can be read: of another edition, and without an answer.
    assert refused(capsys, folder, "--edition", "demo") == (
        "No log of the task that can be read matches the edition and options asked for. "
        f"{own} {UNREAD} {wait}"
    )
    assert refused(capsys, folder) == (
        f"No log of this edition that can be read holds a scored answer. {own} {UNREAD} {wait}"
    )
    (folder / failed).write_bytes(whole[failed][:900])
    assert refused(capsys, folder) == (
        f"There is no log of the task mostlyright in {folder} that can be read. "
        f"{min(own, failed)} {UNREAD} 1 other log could not be read either. "
        "Wait, or put whole copies in their places."
    )
    (folder / failed).unlink()
    assert refused(capsys, folder) == (
        f"There is no log of the task mostlyright in {folder} that can be read. "
        f"{own} {UNREAD} {wait}"
    )
    # With every log whole, the sentences are the short ones.
    (folder / own).unlink()
    (folder / failed).write_bytes(whole[failed])
    assert refused(capsys, folder) == "No log of this edition holds a scored answer."
    assert refused(capsys, folder, "--edition", "demo") == (
        "No log of the task matches the edition and options asked for."
    )


def test_a_folder_with_the_logs_of_a_named_set_alone_is_not_said_to_have_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "logs"
    ask(folder, "steady", "harder-2026-12", limit=2)
    assert refused(capsys, folder, "--harder", "harder-2026-12") == (
        f"Every log of the task mostlyright in {folder} is of a set of questions that was named to "
        "have a table of its own. For a report of that set alone, leave out what names it, such "
        "as the option --harder."
    )
    assert main(["report", str(folder), "--out", str(tmp_path / "alone")]) == 0


def test_the_file_of_a_log_is_found_by_either_form_of_its_address(tmp_path: Path) -> None:
    for place, name in enumerate(("a b.eval", "a%20b.eval", "C#.eval", "why?.eval", "ü.eval")):
        file = tmp_path / str(place) / name
        file.parent.mkdir()
        file.touch()
        assert local_file(f"file://{file}") == local_file(file.as_uri()) == file
    assert not local_file("s3://logs/a.eval").is_file()


@pytest.mark.parametrize("name", ["C#", "why?", "a%20b"])
def test_a_report_is_made_in_a_folder_of_any_name(
    name: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Inspect looked for C# at C, and the folder was said to have no log."""
    folder, out = tmp_path / name / "logs", tmp_path / name / "site"
    [log] = ask(folder, "careless", limit=5)
    capsys.readouterr()
    command = ["report", str(folder), "--out", str(out), "--publish-logs", "--pages"]
    assert main([*command, "--today", "2026-11-04"]) == 0
    # For the question of the day, the reply of a model is read from its log once more.
    assert not capsys.readouterr().err and (out / "feed.xml").is_file()
    status, said = rechecked(capsys, out / "logs", "--report", out / "report.json")
    assert status == 0 and said.splitlines()[-1] == SAME_REPORT
    # There, too, a report takes nothing from a damaged log.
    whole = (folder / log).read_bytes()
    with zipfile.ZipFile(folder / log) as found:
        place = found.getinfo("summaries.json").header_offset + 200
    (folder / log).write_bytes(whole[:place] + bytes([whole[place] ^ 1]) + whole[place + 1 :])
    parts, [unread] = read_parts(folder)
    assert not parts and unread["log"] == log


def test_a_log_that_is_not_as_a_log_of_the_guide_is_named_with_the_reason(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log, question = with_answer(copy / "logs", "mostlyright_graphs")
    rewrite(log, in_question(question, lambda found: found.pop("epoch")))
    status, said = rechecked(capsys, copy / "logs", "--report", copy / "report.json")
    assert status == 1
    why = "it is not as a log of the guide is (KeyError: 'epoch')"
    assert f"{log.name} could not be judged: {why}." in said
    # A published log that the program cannot judge would come out of a download the same.
    file = copy / "logs" / LOG_LIST
    listing = json.loads(file.read_text(encoding="utf-8"))
    [entry] = [entry for entry in listing["logs"] if entry["name"] == log.name]
    entry["content_sha256"] = content_digest(documents(log.read_bytes()))
    file.write_text(json.dumps(listing), encoding="utf-8")
    status, said = rechecked(capsys, copy / "logs")
    assert status == 1 and f"{log.name} could not be judged: {why}." in said
    assert f"7 logs hold what the list {LOG_LIST} says." in said
    assert "fetch" not in said and "whole copy" not in said


def test_the_logs_are_compared_with_their_list(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    changed, question = with_answer(copy / "logs", "mostlyright_graphs")
    gone, _ = with_answer(copy / "logs", "mostlyright_suggestion")
    gone.unlink()

    def change(found: Any) -> None:
        found["working_time"] = 5.0

    rewrite(changed, in_question(question, change))
    status, said = rechecked(capsys, copy / "logs")
    assert status == 1
    assert f"{changed.name} holds something else than the list {LOG_LIST} says" in said
    assert f"1 log is on the list {LOG_LIST} and not in the folder:\n  {gone.name}\n" in said
    assert f"5 logs hold what the list {LOG_LIST} says." in said
    assert "fetch" in said
    assert said.splitlines()[-4:] == [
        "The questions behind 30 replies were not compared: see above.",
        "1 log of the list is not in the folder: see above.",
        SAME_VERDICTS,
        "But something else in the logs differs: see above.",
    ]
    # Packed otherwise, a log holds the same.
    again, _ = with_answer(copy / "logs", "mostlyright_pictures")
    held, before = documents(again.read_bytes()), again.read_bytes()
    with zipfile.ZipFile(again, "w", zipfile.ZIP_DEFLATED) as new:
        for info, data in held:
            assert info is not None
            new.writestr(info.filename, data)
    assert again.read_bytes() != before
    status, said = rechecked(capsys, copy / "logs")
    assert f"5 logs hold what the list {LOG_LIST} says." in said
    for text, why in (
        ("[]", "it is not a list of logs of format 1"),
        ("cut", "it is not a file in the JSON format"),
    ):
        (copy / "logs" / LOG_LIST).write_text(text, encoding="utf-8")
        status, said = rechecked(capsys, copy / "logs")
        assert status == 1
        assert f"The list {LOG_LIST} beside the logs cannot be read: {why}." in said
        assert "not on the list" not in said and "there is none" not in said


def test_a_log_that_is_not_on_the_list_is_named(
    copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its verdicts are judged like the others, and it is none of the published logs."""
    [other] = ask(copy / "logs", "cautious", limit=3)
    file = tmp_path / "found.json"
    # The list lies in the folder of the logs, also when the folder above is given.
    for place in (copy / "logs", copy):
        status, said = rechecked(capsys, place, "--json", file)
        assert status == 0
        assert table(said)["together"][:2] == [8, 854]
        assert f"7 logs hold what the list {LOG_LIST} says." in said
        assert f"1 log is not on the list {LOG_LIST}:\n  {other}\n" in said
        assert said.splitlines()[-2:] == ["1 log is not on the list: see above.", SAME_VERDICTS]
        found = json.loads(file.read_text(encoding="utf-8"))
        assert found["logs_not_listed"] == [other] and found["logs_missing"] == []
        assert found["list_of_logs"] is True and found["logs_as_listed"] == 7


def test_a_folder_without_a_verdict_is_no_success(
    tmp_path: Path, logs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["recheck", str(tmp_path / "nowhere")]) == 2
    assert "There is no" in capsys.readouterr().err
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main(["recheck", str(empty)]) == 2
    assert "There is no reply with a verdict in" in capsys.readouterr().err
    # A log in which every request failed has none either.
    for log in logs.glob("*.eval"):
        if len(list(log_samples(documents(log.read_bytes())))) == 3:
            shutil.copy(log, empty)
    assert len(list(empty.iterdir())) == 1
    assert main(["recheck", str(empty)]) == 2


def test_programs_can_read_what_was_found(
    site: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "new folder" / "found.json"
    status, _ = rechecked(capsys, site / "logs", "--report", site / "report.json", "--json", file)
    assert status == 0
    found = json.loads(file.read_text(encoding="utf-8"))
    assert (found["logs"], found["replies"], found["same"]) == (7, 851, 851)
    assert found["method_version"] == METHOD_VERSION
    assert found["other_verdicts"] == found["other_questions"] == found["other_records"] == []
    assert sum(one["replies"] for one in found["sets"]) == 851
    assert found["report"]["same"] is True and "box" not in found
    assert found["program"] == {"name": "mostlyright", "version": __version__}
    assert found["questions_not_compared"]
    assert found["logs_missing"] == found["logs_not_listed"] == []


def test_a_file_that_cannot_be_written_is_refused_before_the_work_begins(
    site: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(recheck, "judge_logs", None)
    for file, why in (
        (tmp_path, "Is a directory"),
        (site / "report.json" / "found.json", "Not a directory"),
    ):
        assert main(["recheck", str(site / "logs"), "--json", str(file)]) == 2
        said = capsys.readouterr()
        assert said.err == f"{file} cannot be used: {why}. Give another file or folder.\n"
        assert not said.out
    assert not [*tmp_path.iterdir()]


@NOT_AS_ROOT
def test_the_verdict_is_said_also_when_its_file_cannot_be_written_at_the_end(
    site: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = tmp_path / "closed"
    folder.mkdir(mode=0o555)
    file = folder / "found.json"
    assert main(["recheck", str(site / "logs"), "--json", str(file)]) == 2
    told = f"{file} cannot be used: Permission denied. Give another file or folder.\n"
    said = capsys.readouterr()
    assert (said.out, said.err) == ("", told)
    # The disk can also fill up while the replies are judged.
    monkeypatch.setattr("mostlyright.cli._try_to_write", lambda path: None)
    log, _ = with_answer(site / "logs", "mostlyright", "harder-small")
    assert main(["recheck", str(log), "--json", str(file)]) == 2
    said = capsys.readouterr()
    assert said.out.splitlines()[-1] == SAME_VERDICTS
    assert said.err == told
    assert not [*folder.iterdir()]


@NOT_AS_ROOT
@pytest.mark.parametrize("command", ["report", "build-edition"])
def test_the_older_commands_name_a_place_that_cannot_be_written_to_as_well(
    command: str, logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    closed, file = tmp_path / "closed", tmp_path / "file"
    closed.mkdir(mode=0o555)
    file.write_text("mine", encoding="utf-8")
    given = {
        "report": ["report", str(logs), "--edition", "demo"],
        "build-edition": ["build-edition", "mars-2030", "--per-template", "1"],
    }[command]
    for out in (closed / "new", file / "new"):
        assert main([*given, "--out", str(out)]) == 2
        said = capsys.readouterr()
        named = tuple(f"{path} cannot be used: " for path in (out, out.parent))
        assert said.err.startswith(named) and said.err.count("\n") == 1
        assert said.err.endswith(". Give another file or folder.\n") and not said.out
    assert not [*closed.iterdir()] and file.read_text(encoding="utf-8") == "mine"
    assert {path.name for path in tmp_path.iterdir()} == {"closed", "file"}


def test_an_edition_that_is_not_there_is_named_in_one_line(
    site: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    report = ["report", str(site / "logs"), "--out", str(out), "--harder", "nosuch"]
    for command in (report, ["verify-edition", "nosuch"]):
        assert main(command) in {1, 2}, command
        said = capsys.readouterr()
        assert "There is no edition 'nosuch'. Packaged editions: demo, " in said.err
        assert said.err.count("\n") == 1 and not said.out
    assert not out.exists()


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------


def test_a_number_of_the_report_that_differs_is_named(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = copy / "report.json"
    report = json.loads(file.read_text(encoding="utf-8"))
    [model] = [item for item in report["models"] if item["model"] == "mockllm/simulated-steady"]
    model["overall"]["correct"]["count"] += 1
    report["harder"]["subjects"][0]["questions"] += 1
    file.write_text(json.dumps(report), encoding="utf-8")
    status, said = rechecked(capsys, copy / "logs", "--report", file)
    assert status == 1
    right, place = model["overall"]["correct"]["count"], f"models[{model['row']}].overall"
    assert f"{place}.correct.count: published {right}, now {right - 1}" in said
    assert re.search(r"  harder\.subjects\[\w+\]\.questions: published (\d+), now \d+$", said, re.M)
    assert "2 values of report.json did not come out again:" in said
    assert said.splitlines()[-2:] == [SAME_VERDICTS, "The report is not the same: see above."]


def test_the_settings_of_the_report_come_from_its_file(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The editions and the names of the models stand in report.json: nothing is guessed."""
    file = copy / "report.json"
    report = json.loads(file.read_text(encoding="utf-8"))
    assert "Careless One" in (copy / "report.md").read_text(encoding="utf-8")
    for part in (report, report["harder"], report["statistics"]):
        for label in part.get("labels", {}).values():
            label["name"] = "Another Name"
    file.write_text(json.dumps(report), encoding="utf-8")
    status, said = rechecked(capsys, copy / "logs", "--report", file)
    # The numbers are the same, and the files with the other name are not.
    assert status == 1
    assert "did not come out again:" not in said
    assert re.search(r"^report\.md: \d+ of its \d+ lines did not come out again", said, re.M)
    assert re.search(r"^answers\.csv\.gz: \d+ of its 852 lines did not", said, re.M)


def test_the_first_lines_that_differ_are_shown(
    copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text, table_file = copy / "report.md", copy / "answers.csv.gz"
    lines = text.read_text(encoding="utf-8").splitlines(keepends=True)
    kept = lines[2]
    lines[2] = "An invented line.\n"
    text.write_text("".join(lines), encoding="utf-8")
    rows = gzip.decompress(table_file.read_bytes()).decode("utf-8").splitlines(keepends=True)
    table_file.write_bytes(gzip.compress("".join([*rows[:10], *rows[17:]]).encode("utf-8")))
    file = tmp_path / "found.json"
    status, said = rechecked(
        capsys, copy / "logs", "--report", copy / "report.json", "--json", file
    )
    assert status == 1
    assert (
        f"report.md: 1 of its {len(lines):,} lines did not come out again, and 1 other line did. "
        f"The first of them:\n  published: An invented line.\n  now:       {kept}" in said
    )
    shown = "".join(f"  now:       {row}" for row in rows[10:15])
    assert (
        f"answers.csv.gz: 0 of its {len(rows) - 7:,} lines did not come out again, and 7 other "
        f"lines did. The first of them:\n{shown}" in said
    )
    assert rows[15] not in said
    first, second = json.loads(file.read_text(encoding="utf-8"))["report"]["other_files"]
    assert (first["published"], first["now"]) == (["An invented line."], [kept.rstrip("\n")])
    assert (second["published"], len(second["now"])) == ([], 5)


@pytest.mark.parametrize(
    ("damage", "why"),
    [
        (lambda data: data[:3000], DAMAGED),
        (lambda data: data[:2000] + bytes([data[2000] ^ 255]) + data[2001:], DAMAGED),
        (lambda data: b"no gzip", DAMAGED),
    ],
)
def test_a_table_of_the_answers_that_is_damaged_is_named(
    copy: Path,
    capsys: pytest.CaptureFixture[str],
    damage: Callable[[bytes], bytes],
    why: str,
) -> None:
    file = copy / "answers.csv.gz"
    file.write_bytes(damage(file.read_bytes()))
    status, said = rechecked(capsys, copy / "logs", "--report", copy / "report.json")
    assert status == 1
    assert f"answers.csv.gz cannot be read: {why}.\n" in said
    assert "report.md: the same, byte for byte." in said
    assert said.splitlines()[-2:] == [SAME_VERDICTS, "The report is not the same: see above."]


@NOT_AS_ROOT
def test_a_text_report_that_may_not_be_read_is_named(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (copy / "report.md").chmod(0)
    status, said = rechecked(capsys, copy / "logs", "--report", copy / "report.json")
    assert status == 1
    assert "report.md cannot be read: Permission denied.\n" in said
    assert "answers.csv.gz: the same table, byte for byte once it is unpacked." in said


@pytest.mark.parametrize(
    ("about", "said_so"),
    [
        ({"program": {"version": "0.0.9"}}, True),
        ({"program": {"version": __version__}}, False),
        ({"program": 3}, False),
        ({"program": {"version": 3}}, False),
        ({}, False),
        ("text", False),
        (None, False),
    ],
)
def test_a_report_of_another_version_of_the_program_is_said_to_be_one(
    copy: Path, capsys: pytest.CaptureFixture[str], about: Any, said_so: bool
) -> None:
    """Whatever the report says of itself, the comparison goes to its end."""
    file = copy / "report.json"
    report = json.loads(file.read_text(encoding="utf-8")) | {"about": about}
    file.write_text(json.dumps(report), encoding="utf-8")
    log, _ = with_answer(copy / "logs", "mostlyright", "statistics-2026-12")
    small = copy / "one"
    small.mkdir()
    shutil.copy(log, small)
    status, said = rechecked(capsys, small, "--report", file)
    assert status == 1
    words = f"The report was made by version 0.0.9 of the program; this is version {__version__}."
    assert (words in said) is said_so
    assert ("The report was made by version" in said) is said_so


def test_the_report_says_which_logs_are_missing_or_not_its_own(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gone, _ = with_answer(copy / "logs", "mostlyright", "harder-small")
    gone.unlink()
    [other] = ask(copy / "logs", "cautious", limit=5)
    status, said = rechecked(capsys, copy / "logs", "--report", copy / "report.json")
    assert status == 1
    assert f"In the folder, not named in the report and so left out of it:\n  {other}\n" in said
    assert f"Used by the report and not among the logs that were read:\n  {gone.name}\n" in said
    assert "cautious" not in said
    assert "harder: only in the published report" in said


def test_requests_that_failed_in_a_log_that_is_not_published_are_no_difference(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The report counts them, and a log without a scored answer stays unpublished."""
    folder, out = tmp_path / "logs", tmp_path / "site"
    ids = [question.id for question in load_edition("demo").questions]
    [kept] = ask(folder, "steady", limit=10)
    [failed] = ask(folder, "steady", fails=9, sample_id=ids[10:13])
    assert main(["report", str(folder), "--out", str(out), "--publish-logs"]) == 0
    assert [path.name for path in (out / "logs").glob("*.eval")] == [kept]
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert report["models"][0]["unscored"] == 3
    assert [item["log"] for item in report["skipped"]] == [failed]
    status, said = rechecked(capsys, out / "logs", "--report", out / "report.json")
    assert "unscored: published 3, now 0" in said
    assert "It also counts 1 log without a scored answer, and those are not published:" in said
    assert "report.md: the same, byte for byte, with these counts." in said
    assert "answers.csv.gz: the same table, byte for byte once it is unpacked." in said
    assert said.splitlines()[-2:] == [SAME_VERDICTS, SAME_BUT_COUNTS]
    assert status == 0
    # With that log at hand nothing is higher, and another number is a difference.
    status, said = rechecked(capsys, folder, "--report", out / "report.json")
    assert status == 0 and "higher in the published report" not in said
    assert said.splitlines()[-1] == SAME_REPORT
    report["models"][0]["unscored"] = 4
    (out / "report.json").write_text(json.dumps(report), encoding="utf-8")
    status, said = rechecked(capsys, folder, "--report", out / "report.json")
    assert status == 1 and "unscored: published 4, now 3" in said


def test_a_report_with_a_setting_missing_is_said_not_to_come_out_again(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = copy / "report.json"
    report = json.loads(file.read_text(encoding="utf-8"))
    del report["condition"]["decline_option"]
    file.write_text(json.dumps(report), encoding="utf-8")
    status, said = rechecked(capsys, copy / "logs", "--report", file)
    assert status == 1
    assert (
        "The report could not be made again: it lacks something that this program writes into a "
        "report ('decline_option').\n" in said
    )
    assert said.splitlines()[-1] == "The report could not be made again: see above."


def test_a_report_in_another_form_is_said_not_to_come_out_again(site: Path) -> None:
    """Such a file ended the command with a traceback, after all the logs had been judged."""
    whole = (site / "report.json").read_text(encoding="utf-8")
    for key, value in {
        "condition": ["demo"],
        "models": [{"log_files": 5}],
        "skipped": [None],
        "labels": "names",
        "readers": {"batches": [{}]},
        "courses": [5],
    }.items():
        remade = recheck.make_report({**json.loads(whole), key: value}, site / "logs", site)
        assert not remade.same and remade.report is None, key
        [line] = [line for line in recheck.report_lines(remade) if "made again" in line]
        assert line.startswith(
            "The report could not be made again: it lacks something that this program writes "
            "into a report ("
        ), (key, line)


def test_a_file_that_is_no_report_is_refused_before_the_work_begins(
    site: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(recheck, "judge_logs", None)
    wrong = tmp_path / "wrong.json"
    for text in ("{}", "[1]", "no JSON", '{"condition": {}}'):
        wrong.write_text(text, encoding="utf-8")
        assert main(["recheck", str(site / "logs"), "--report", str(wrong)]) == 2, text
        assert "cannot be used" in capsys.readouterr().err
    assert main(["recheck", str(site / "logs"), "--report", str(tmp_path / "no.json")]) == 2
    log, _ = with_answer(site / "logs", "mostlyright", "harder-small")
    assert main(["recheck", str(log), "--report", str(site / "report.json")]) == 2
    assert "give that" in capsys.readouterr().err


def test_the_command_report_makes_the_same_report_from_the_published_logs(
    site: Path, harder: Path, tmp_path: Path
) -> None:
    """The README gives the command, with every edition and the file of the models."""
    arguments = ["report", str(site / "logs"), "--out", str(tmp_path), "--edition", "demo"]
    arguments += ["--harder", str(harder), "--statistics", "statistics-2026-12"]
    assert main([*arguments, "--models", str(site.parent / "models.toml")]) == 0
    assert (tmp_path / "report.md").read_bytes() == (site / "report.md").read_bytes()
    again, published = (
        json.loads((folder / "report.json").read_text(encoding="utf-8"))
        for folder in (tmp_path, site)
    )
    # A log without a scored answer is not published, so only the list of unused logs differs.
    assert (len(again.pop("skipped")), len(published.pop("skipped"))) == (0, 1)
    assert again == published


# --------------------------------------------------------------------------
# The answer box
# --------------------------------------------------------------------------


def test_the_command_counts_agreement_as_the_tests_of_the_box_do() -> None:
    assert recheck.BOX_AGREES == AGREES
    assert recheck.BOX_AGREES_ON_QUANTITIES == QUANTITY_AGREES


@NEEDS_NODE
def test_the_box_judges_the_same_answers(site: Path, capsys: pytest.CaptureFixture[str]) -> None:
    status, said = rechecked(capsys, site / "logs", "--box")
    assert status == 0
    rows = re.findall(
        r"^(\w+) +(\d+) +(\d+) +(\d+) +(\d+)$", said[said.index("kind of answer") :], re.MULTILINE
    )
    kinds = {kind: tuple(map(int, numbers)) for kind, *numbers in rows}
    answers, agree, differ, no_box = kinds.pop("together")
    assert {"number", "tuple", "expression", "set", "antiderivative"} <= kinds.keys()
    assert answers == agree and differ == 0
    assert answers + no_box == sum(asked + without for asked, _, _, without in kinds.values())
    assert "They differ on:" not in said


@NEEDS_NODE
def test_an_answer_on_which_the_box_differs_is_shown() -> None:
    spec = AnswerSpec("number", "35")
    box = ask_the_box([
        FinalAnswer("a.eval", "q/1", "35", spec, "correct", "equal"),
        FinalAnswer("a.eval", "q/2", "36", spec, "correct", "equal"),
    ])
    assert box is not None
    assert (box.kinds["number"].asked, box.kinds["number"].agree) == (2, 1)
    [difference] = box.differ
    assert (difference.question, difference.now) == ("q/2", "different")
    said = "\n".join(recheck.box_lines(box))
    assert 'the checker: correct (equal), final answer "36"' in said
    assert "the box:     different" in said


def test_without_node_the_box_is_left_out(
    site: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(recheck, "shutil", SimpleNamespace(which=lambda name: None))
    log, _ = with_answer(site / "logs", "mostlyright", "harder-small")
    status, said = rechecked(capsys, log, "--box")
    assert status == 0
    assert "The answer box was not asked: it needs Node.js, which is not installed." in said


@pytest.mark.parametrize(
    ("error", "why"),
    [
        (
            'check.js:1\n???\nSyntaxError: Unexpected token "?"\n',
            'SyntaxError: Unexpected token "?"',
        ),
        ("", "it ended with 1"),
    ],
)
def test_a_node_that_cannot_run_the_box_is_said_and_ends_nothing(
    site: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    error: str,
    why: str,
) -> None:
    run = SimpleNamespace(run=lambda *_, **__: SimpleNamespace(returncode=1, stderr=error))
    monkeypatch.setattr(recheck, "shutil", SimpleNamespace(which=lambda name: name))
    monkeypatch.setattr(recheck, "subprocess", run)
    log, _ = with_answer(site / "logs", "mostlyright", "harder-small")
    status, said = rechecked(capsys, log, "--box")
    assert status == 0
    assert f"The answer box was not asked: Node.js could not run it ({why})." in said
    assert said.splitlines()[-1] == SAME_VERDICTS
