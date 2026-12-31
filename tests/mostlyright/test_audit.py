"""The sheet of verdicts that a person reads by hand: which verdicts it has, and what it says.

Every reply in this module comes from a simulated model.  The logs name an invented model in
its place, because a sheet is refused as soon as a simulated one has answered.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import subprocess
import zipfile
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from fractions import Fraction
from html import unescape
from pathlib import Path
from typing import Any

import pytest
from inspect_ai.log import read_eval_log, write_eval_log

from mostlyright import (
    __version__,
    mostlyright_pictures,
    mostlyright_suggestion,
)
from mostlyright.answers.check import check_answer
from mostlyright.audit import SCRIPT, AuditError, Row, Sheet, as_page, draw, facts, highest_share
from mostlyright.cli import main
from mostlyright.edition import load_edition
from mostlyright.log_files import documents, listed, log_list, log_paths
from mostlyright.prng import Rng
from mostlyright.rules import METHOD_VERSION
from mostlyright.stats import binomial_upper_tail

from .test_cited_day import dated
from .test_published_logs import _damage
from .test_recheck import NOT_AS_ROOT, ask, in_question, rewrite

NORTH, EAST = "north/alpha", "east/beta"
SEED = "a seed for the tests"
#: How many correct verdicts are drawn in these tests, out of the 75 or so of the group.
FEW = 20
NODE = shutil.which("node")


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two invented models: one on the demo edition and in two tests, one on numbers with units.

    One request failed, so its question has no verdict.
    """
    folder = tmp_path_factory.mktemp("logs")
    tests = (mostlyright_suggestion, mostlyright_pictures)
    first = ask(folder, "careless", tests=tests, fails=1)
    dated(folder, first, "2026-11-02T09:00:00", model=NORTH)
    second = ask(folder, "steady", "units-2026-12", limit=40)
    dated(folder, second, "2026-11-01T09:00:00", model=EAST)
    return folder


@pytest.fixture
def copy(tmp_path: Path, logs: Path) -> Path:
    """The same logs, for a test that changes them."""
    return Path(shutil.copytree(logs, tmp_path / "copy"))


@pytest.fixture(scope="module")
def sheet(logs: Path) -> Sheet:
    return draw(logs, SEED, FEW)


@pytest.fixture(scope="module")
def page(sheet: Sheet) -> str:
    return as_page(sheet)


#: A verdict as Inspect reads it from a log: the outcome, the final answer and the reference.
Verdict = tuple[str, str, str]


def verdicts(logs: Path) -> dict[tuple[str, str, int], Verdict]:
    """Return every verdict in a folder of logs, read by Inspect and not by the guide."""
    found = {}
    for path in logs.rglob("*.eval"):
        for sample in read_eval_log(str(path)).samples or ():
            score = (sample.scores or {}).get("answer_check")
            if score is not None and score.metadata:
                verdict = (
                    score.metadata["outcome"],
                    score.answer or "",
                    sample.metadata["reference"],
                )
                found[path.name, str(sample.id), sample.epoch] = verdict
    return found


def text(html: str) -> str:
    """Return the words of a page on one line, without its scripts and its style."""
    bare = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.DOTALL)
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", bare)).split())


def introduction(page: str) -> str:
    """Return the words of a page before its first row and before how to read one."""
    return text(page[: page.index("<h2>How to read a row")])


def rows(page: str) -> dict[tuple[str, str], str]:
    """Return the rows of a page as HTML, by the names of their logs and their questions."""
    found = {}
    for row in re.findall(r'<section class="row".*?</section>', page, flags=re.DOTALL):
        question = re.search(r"<h3>\d+\. ([^<]+)</h3>", row)
        log = re.search(r'<p class="where">[^<]*, ([^<,]+)</p>', row)
        assert question and log
        found[unescape(log[1]), unescape(question[1])] = row
    return found


# --------------------------------------------------------------------------
# Which verdicts are read
# --------------------------------------------------------------------------


def test_every_verdict_other_than_correct_is_in_the_sheet(sheet: Sheet, logs: Path) -> None:
    other = {key for key, verdict in verdicts(logs).items() if verdict[0] != "correct"}
    assert [(row.log, row.question, row.epoch) for row in sheet.not_correct] == sorted(
        other, key=lambda key: (key[1], key[0], key[2])
    )
    # They come from the questions of the guide and from its tests.
    parts = {row.part for row in sheet.not_correct}
    assert parts == {"questions", "wrong-suggestion test", "picture test"}
    assert {row.outcome for row in sheet.not_correct} == {"incorrect", "invalid"}


def test_the_sample_is_drawn_as_the_sheet_says_from_one_group_alone(
    sheet: Sheet, page: str, logs: Path
) -> None:
    correct = {key: verdict for key, verdict in verdicts(logs).items() if verdict[0] == "correct"}
    group = sorted(key for key, (_, answer, reference) in correct.items() if answer != reference)
    assert sheet.other_text == len(group) and sheet.same_text == len(correct) - len(group)
    assert len(group) > FEW and sheet.same_text > 0
    # Whoever has the logs and the seed can draw the same verdicts from this order.
    drawn = [(row.log, row.question, row.epoch) for row in sheet.drawn]
    assert drawn == Rng("audit", SEED).sample(group, FEW)
    assert len(set(drawn)) == FEW
    said = text(page)
    assert (
        f"The {len(group)} verdicts of the second group were put in the order of the names of "
        f"their logs and, within a log, of the identifiers of the questions. {FEW} of them were "
        "drawn without replacement, each with the same chance" in said
    )
    alone = introduction(as_page(replace(sheet, drawn=sheet.drawn[:1])))
    assert "of the questions. 1 of them was drawn without replacement" in alone
    # The replies in which the model wrote another text are of both kinds, with a unit and without.
    assert {row.kind == "quantity" for row in sheet.drawn} == {True, False}


def test_a_seed_gives_one_sheet_and_another_seed_another(
    logs: Path, page: str, sheet: Sheet, tmp_path: Path
) -> None:
    # Each log lies in a folder of its own, and the last one comes first.
    for number, path in enumerate(sorted(logs.iterdir(), reverse=True)):
        (tmp_path / str(number)).mkdir()
        shutil.copyfile(path, tmp_path / str(number) / path.name)
    assert as_page(draw(tmp_path, SEED, FEW)) == page
    other = draw(logs, "another seed", FEW)
    assert other.not_correct == sheet.not_correct
    assert {row.question for row in other.drawn} != {row.question for row in sheet.drawn}
    # So does another number to draw.
    fewer = draw(logs, SEED, FEW - 1)
    assert fewer.not_correct == sheet.not_correct and len(fewer.drawn) == FEW - 1
    assert "The same logs, the same seed and the same number to draw give the same sheet." in text(
        page
    )


def test_the_order_of_the_questions_within_a_log_changes_nothing(copy: Path, sheet: Sheet) -> None:
    # Inspect writes a question down when its answer is there, not in the order of the edition.
    for path in copy.iterdir():
        found = documents(path.read_bytes())
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as new:
            for info, data in reversed(found):
                assert info is not None
                new.writestr(info.filename, data)
    assert draw(copy, SEED, FEW).rows == sheet.rows


def test_a_small_group_is_read_whole(logs: Path, sheet: Sheet) -> None:
    whole = draw(logs, SEED, 10_000)
    assert len(whole.drawn) == whole.other_text == sheet.other_text
    said = introduction(as_page(whole))
    assert (
        "Every verdict of the first two groups is here, so the number of wrong ones among them "
        f"will be known. The seed, {SEED} , sets only the order of the second group." in said
    )
    # Nothing was drawn by chance, so there is no limit to state.
    assert "drawn at random" not in said and "at most" not in said and "confidence" not in said
    assert (
        "Of the third group no verdict is read here, and the sheet says nothing about it." in said
    )


def test_a_failed_request_has_no_verdict(logs: Path, sheet: Sheet) -> None:
    asked = sum(len(read_eval_log(str(path)).samples or ()) for path in logs.iterdir())
    assert sheet.verdicts == len(verdicts(logs)) == asked - 1


def test_a_failed_request_is_left_out_also_when_it_has_a_verdict(copy: Path, sheet: Sheet) -> None:
    # The results of the guide do not count such a reply either.
    row = next(row for row in sheet.not_correct if row.part == "questions")

    def fail(sample: Any) -> None:
        sample["error"] = {"message": "It failed.", "traceback": "", "traceback_ansi": ""}

    rewrite(copy / row.log, in_question(row.question, fail))
    found = draw(copy, SEED, FEW)
    assert found.verdicts == sheet.verdicts - 1
    assert [other for other in sheet.not_correct if other != row] == found.not_correct


# --------------------------------------------------------------------------
# What the sheet says of itself
# --------------------------------------------------------------------------


@pytest.mark.parametrize(("wrong", "read"), [(0, 300), (1, 300), (5, 300), (0, 1), (3, 4), (2, 60)])
def test_the_limit_is_the_exact_one(wrong: int, read: int) -> None:
    share = highest_share(wrong, read)
    # At the limit, so few wrong ones or fewer have a chance of 5%: computed again in fractions.
    chance = 1 - binomial_upper_tail(wrong + 1, read, Fraction(share).limit_denominator(10**9))
    assert float(chance) == pytest.approx(0.05, abs=1e-6)
    assert wrong / read < share < 1


def test_the_limit_of_a_sample_without_a_wrong_verdict_is_the_known_one() -> None:
    assert highest_share(0, 300) == pytest.approx(1 - 0.05 ** (1 / 300))
    assert highest_share(4, 4) == 1.0


def test_the_sheet_says_what_it_can_show(sheet: Sheet, page: str) -> None:
    said = text(page)
    count = Counter(row.outcome for row in sheet.not_correct)
    assert (
        f"version {__version__}, from 4 logs, which hold {sheet.verdicts} replies with a verdict "
        f"under version {METHOD_VERSION} of the method. Verdict" in said
    )
    assert (
        f"Not “Correct”: {count['incorrect']} wrong, {count['invalid']} unreadable "
        f"{len(sheet.not_correct)} all" in said
    )
    assert (
        f"“Correct”, and the final answer is not the text of the reference {sheet.other_text} "
        f"{FEW}, drawn at random" in said
    )
    assert (
        "“Correct”, and the final answer is the text of the reference, letter for letter "
        f"{sheet.same_text} none" in said
    )
    assert "Every verdict of the first group is here" in said
    # The limit is stated for the one group that the sample comes from, and as one-sided.
    assert "For the second group the sample gives a limit" in said
    assert "with a confidence of at least 95%. It is one-sided" in said
    assert f"Wrong among the {FEW} drawn Wrong among all {sheet.other_text}, at most" in said
    assert "The limit is about the second group alone, not about all verdicts." in said
    limits = re.findall(r'<tr><td class="num">(\d+)</td><td class="num">([\d.]+)%</td></tr>', page)
    assert [int(wrong) for wrong, _ in limits] == [0, 1, 2, 3, 4, 5]
    for wrong, limit in limits:
        # Rounded up, and by less than a tenth.
        exact = 100 * highest_share(int(wrong), FEW)
        assert exact <= float(limit) + 1e-9 < exact + 0.1 + 1e-9


def test_the_sample_of_three_hundred_allows_the_limits_of_the_plan(sheet: Sheet) -> None:
    large = replace(sheet, drawn=[*sheet.drawn] * 15, other_text=9_857)
    limits = re.findall(r'<td class="num">\d</td><td class="num">([\d.]+%)</td>', as_page(large))
    assert limits == ["1.0%", "1.6%", "2.1%", "2.6%", "3.1%", "3.5%"]
    small = replace(sheet, drawn=sheet.drawn[:2])
    limits = re.findall(r'<td class="num">\d</td><td class="num">([\d.]+%)</td>', as_page(small))
    assert limits == ["77.7%", "97.5%", "100.0%"]


def test_verdicts_of_another_version_of_the_method_are_left_out(copy: Path, sheet: Sheet) -> None:
    units = next(path for path in sorted(copy.iterdir()) if path.name.startswith("2026-11-01"))
    change_header(units, method_version="0.1")
    found = draw(copy, SEED, FEW)
    assert found.other_method == 40 and found.verdicts == sheet.verdicts - 40
    assert not [row for row in found.rows if row.kind == "quantity"]
    said = introduction(as_page(found))
    assert (
        f"hold {found.verdicts} replies with a verdict under version {METHOD_VERSION} of the method. "
        "Left out: 40 replies with a verdict under another version. Verdict" in said
    )
    assert "Left out" not in introduction(as_page(sheet))


def change_header(log: Path, *, model: str = "", **metadata: str) -> None:
    """Let a log name another model or another setting."""
    found = read_eval_log(str(log))
    found.eval.model = model or found.eval.model
    found.eval.metadata = {**(found.eval.metadata or {}), **metadata}
    write_eval_log(found, str(log))


def test_one_log_with_one_reply_is_told_in_the_singular(sheet: Sheet) -> None:
    one = replace(
        sheet, logs=sheet.logs[:1], not_correct=[], drawn=sheet.drawn[:1], other_text=1, same_text=0
    )
    assert "from 1 log, which holds 1 reply with a verdict under version" in introduction(
        as_page(one)
    )


def test_a_sheet_can_hold_no_verdict_other_than_correct(sheet: Sheet) -> None:
    said = text(as_page(replace(sheet, not_correct=[])))
    assert "Not “Correct” 0 all" in said
    assert "first group is here" not in said and "What it can show For the second group" in said
    assert (
        "Verdicts other than “Correct”" not in said and "“Correct” verdicts, in the order" in said
    )
    # The rows are numbered from one all the same.
    assert "in the order drawn 1. " in said


def test_the_logs_are_listed_with_their_digests(sheet: Sheet, page: str, logs: Path) -> None:
    expected = [
        {
            key: listed(path.name, path.read_bytes())[key]
            for key in ("name", "sha256", "content_sha256")
        }
        for path in sorted(logs.iterdir())
    ]
    assert facts(sheet)["logs"] == expected
    said = text(page)
    assert "The name of each log and the SHA-256 digest of its file" in said
    assert all(f"{log['name']} {log['sha256']}" in said for log in expected)


# --------------------------------------------------------------------------
# What a row shows
# --------------------------------------------------------------------------


def test_every_row_has_its_verdict_and_what_it_was_made_from(sheet: Sheet, page: str) -> None:
    shown = rows(page)
    assert [*shown] == [(row.log, row.question) for row in sheet.rows]
    names = {"correct": "Correct", "incorrect": "Wrong", "invalid": "Unreadable"}
    for number, row in enumerate(sheet.rows, start=1):
        said = text(shown[row.log, row.question])
        assert said.startswith(f"{number}. {row.question} {row.part.capitalize()}, {row.log} ")
        assert f"Reference {' '.join(row.reference.split())} " in said
        assert f"End of the reply {' '.join(row.end.split())} Final answer" in said
        answer = " ".join(row.answer.split()) or "None"
        assert (
            f"Final answer, as the checker took it from the reply {answer} Verdict "
            f"{names[row.outcome]} . " in said
        )
        assert said.endswith("Is the verdict right? Yes No Remark:")
    # The name of a model would tell the reader more than the reply does.
    assert NORTH not in page and EAST not in page and "alpha" not in page and "beta" not in page


def test_the_sheet_says_that_log_in_a_reference_is_the_natural_logarithm(page: str) -> None:
    assert "In a reference, log is the natural logarithm, ln . Sections 4 and 13" in text(page)
    with_log = [
        question
        for question in load_edition("pilot").questions
        if "log(" in question.answer and question.kind == "number"
    ][:20]
    assert len(with_log) == 20
    for question in with_log:
        answer = question.answer.replace("log(", "ln(").replace("**", "^")
        assert check_answer(f"ANSWER: {answer}", question.spec()).outcome == "correct"


def test_a_question_stands_as_it_was_sent(logs: Path, sheet: Sheet, page: str) -> None:
    shown, sent = rows(page), {}
    for path in logs.iterdir():
        for sample in read_eval_log(str(path)).samples or ():
            given = sample.input if isinstance(sample.input, str) else sample.input[-1].text
            sent[path.name, str(sample.id)] = given
    plain = [row for row in sheet.rows if "$" not in row.asked]
    assert len(plain) > 10
    for row in plain:
        assert " ".join(sent[row.log, row.question].split()) in text(shown[row.log, row.question])
    # Formulas are drawn, and none is left as LaTeX.
    drawn = [shown[row.log, row.question] for row in sheet.rows if "$" in row.asked]
    assert drawn and all("<math" in row for row in drawn)
    assert not [row for row in drawn if "$" in row[: row.index("<dl>")]]
    # The instructions on the form of the answer stand after the question, and smaller.
    forms = [re.findall(r'<p( class="form")?>', row[: row.index("<dl>")]) for row in shown.values()]
    assert all(not found[0] and found[-2:] == [' class="form"'] * 2 for found in forms)


def test_a_row_of_a_test_with_pictures_has_the_picture_that_was_sent(
    logs: Path, sheet: Sheet, page: str
) -> None:
    sent = {}
    for path in logs.iterdir():
        for sample in read_eval_log(str(path), resolve_attachments=True).samples or ():
            if not isinstance(sample.input, str) and not isinstance(sample.input[-1].content, str):
                for part in sample.input[-1].content:
                    if part.type == "image":
                        sent[path.name, str(sample.id)] = part.image
    shown = rows(page)
    with_picture = [row for row in sheet.rows if row.question.endswith("/picture")]
    assert {row.part for row in with_picture} == {"picture test"}
    for row in sheet.rows:
        found = re.findall(r'<img src="([^"]+)"', shown[row.log, row.question])
        assert found == ([sent[row.log, row.question]] if row in with_picture else [])
        assert not found or found[0].startswith("data:image/png;base64,")


def replied(copy: Path, reply: str, stop: str = "stop") -> str:
    """Let a model have written another reply to a question of the sheet; return its new row."""
    row = next(row for row in draw(copy, SEED, 1).not_correct if row.part == "questions")

    def change(sample: Any) -> None:
        choice = sample.get("output", {"choices": [{"message": {}}]})["choices"][0]
        choice["message"]["content"], choice["stop_reason"] = reply, stop

    rewrite(copy / row.log, in_question(row.question, change))
    return rows(as_page(draw(copy, SEED, 1)))[row.log, row.question]


def test_a_long_reply_shows_its_end(copy: Path) -> None:
    row = replied(copy, "BEGIN " + "0123456789" * 90 + " THE LAST LINE")
    shown = re.search(r"<pre>(.*?)</pre>", row)
    assert shown is not None
    assert shown[1].startswith("…") and len(shown[1]) == 801
    assert shown[1].endswith("0123456789 THE LAST LINE") and "BEGIN" not in row


def test_a_reply_that_was_cut_off_or_has_no_text_is_said_to_be_so(copy: Path) -> None:
    said = text(replied(copy, "It begins", "max_tokens"))
    assert "End of the reply It begins It was cut off at the length limit. Final answer" in said
    said = text(replied(copy, "", "stop"))
    assert "End of the reply The reply has no text. Final answer" in said


def test_a_reply_cannot_change_the_page(copy: Path) -> None:
    # Whatever a model writes is text: the page takes no tag from it.
    row = replied(copy, "</pre></section><script>alert(1)</script><img src=x onerror=alert(2)>")
    assert "<script" not in row and row.count("<img") == 0 and row.count("</section>") == 1
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in row


def test_the_reference_stands_in_decimals_where_that_helps(sheet: Sheet, page: str) -> None:
    given = {
        ("number", "13*sqrt(2)"): "As decimals: 18.38477631",
        ("number", "-1692"): "",
        ("set", "-sqrt(3), 1, sqrt(3)"): "As decimals: -1.732050808, 1, 1.732050808",
        ("tuple", "(3130, 3210)"): "",
        ("tuple", "(23/8, 1/4)"): "As decimals: 2.875, 0.25",
        ("expression", "3*x"): "",
        ("quantity", "10.2095958569 mg"): "",
    }
    several = [
        sheet.rows[0]._replace(kind=kind, reference=reference, names=(), question=f"q/{number}")
        for number, (kind, reference) in enumerate(given)
    ]
    shown = rows(as_page(replace(sheet, not_correct=several, drawn=[])))
    for (_, reference), row, decimals in zip(given, shown.values(), given.values(), strict=True):
        middle = f"Reference {reference} {decimals}".rstrip()
        assert f"{middle} End of the reply" in text(row)


# --------------------------------------------------------------------------
# What is refused
# --------------------------------------------------------------------------


def test_the_answers_of_a_simulated_model_are_refused(copy: Path) -> None:
    last = sorted(copy.iterdir())[-1]
    change_header(last, model="mockllm/simulated-careless")
    with pytest.raises(
        AuditError, match=f"^{re.escape(last.name)} is the log of a simulated model$"
    ):
        draw(copy, SEED, FEW)


def test_logs_that_are_not_the_published_ones_are_refused(copy: Path, page: str) -> None:
    entries = [listed(path.name, path.read_bytes()) for path in log_paths(copy)]
    names = [entry["name"] for entry in entries]
    (copy / "manifest.json").write_text(log_list(entries), encoding="utf-8")
    assert as_page(draw(copy, SEED, FEW)) == page
    (copy / names[0]).unlink()
    missing = f"says: {names[0]} is on the list and not in the folder"
    with pytest.raises(AuditError, match=f"{re.escape(missing)}$"):
        draw(copy, SEED, FEW)
    change_header(copy / names[1], note="changed")
    with pytest.raises(AuditError, match=r", and 1 more$"):
        draw(copy, SEED, FEW)
    (copy / "manifest.json").write_text("{}", encoding="utf-8")
    with pytest.raises(AuditError, match=r"^the list of the logs cannot be read \("):
        draw(copy, SEED, FEW)


def test_a_log_that_cannot_be_read_ends_the_drawing(copy: Path) -> None:
    # Without it the group would be another one, and so would every number of the sheet.
    name = "2026-11-03T00-00-00-00-00_mostlyright_x.eval"
    cannot = (
        f"{name} cannot be read: the file is damaged or incomplete. Put a whole copy of it in its "
        "place, or take it out of the folder"
    )
    whole = max(copy.iterdir()).read_bytes()
    for data in (b"cut off", b"", whole[: len(whole) // 2]):
        (copy / name).write_bytes(data)
        with pytest.raises(AuditError) as stopped:
            draw(copy, SEED, FEW)
        assert str(stopped.value) == cannot


def test_a_damaged_reply_in_a_log_ends_the_drawing(
    copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The log opens and its header is whole; one of its packed documents is not."""
    log, file = max(copy.iterdir()), tmp_path / "sheet.html"
    _damage(log)
    assert main(["audit", str(copy), "--seed", SEED, "--out", str(file)]) == 1
    said = capsys.readouterr()
    assert said.err == (
        f"No sheet: {log.name} cannot be read: the file is damaged or incomplete. Put a whole "
        "copy of it in its place, or take it out of the folder.\n"
    )
    assert not said.out and not file.exists()


def test_a_log_that_is_there_twice_is_refused(copy: Path) -> None:
    first = min(copy.iterdir())
    (copy / "again").mkdir()
    shutil.copyfile(first, copy / "again" / first.name)
    with pytest.raises(AuditError, match=f"^two logs have the name {re.escape(first.name)}$"):
        draw(copy, SEED, FEW)


def test_a_folder_without_a_verdict_is_refused(tmp_path: Path, copy: Path) -> None:
    with pytest.raises(AuditError, match=f"^there is no verdict of method {METHOD_VERSION} in "):
        draw(tmp_path / "nothing", SEED, FEW)
    for path in copy.iterdir():
        change_header(path, method_version="0.1")
    with pytest.raises(AuditError, match=f"^there is no verdict of method {METHOD_VERSION} in "):
        draw(copy, SEED, FEW)


def test_logs_of_other_tasks_are_passed_over(copy: Path, page: str) -> None:
    other = read_eval_log(str(min(copy.iterdir())))
    other.eval.task = "another_task"
    write_eval_log(other, str(copy / "2026-11-05T00-00-00-00-00_another-task_x.eval"))
    assert as_page(draw(copy, SEED, FEW)) == page


# --------------------------------------------------------------------------
# The command
# --------------------------------------------------------------------------


def test_the_command_writes_the_sheet(
    logs: Path, page: str, sheet: Sheet, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "new" / "sheet.html"
    arguments = [
        "audit",
        str(logs),
        "--seed",
        f" {SEED} ",
        "--out",
        str(file),
        "--sample",
        str(FEW),
    ]
    assert main(arguments) == 0
    assert file.read_text(encoding="utf-8") == page
    assert [*file.parent.iterdir()] == [file]
    assert capsys.readouterr().out == (
        f"{len(sheet.rows)} of {sheet.verdicts} verdicts: {file}. The sheet has the "
        f'{len(sheet.not_correct)} that are not "correct" and {FEW} of the {sheet.other_text} '
        "correct ones whose final answer is not the text of the reference. Open it in a browser.\n"
    )


def test_the_command_counts_a_single_verdict_in_the_singular(
    logs: Path, sheet: Sheet, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "sheet.html"

    def said(verdict: list[Row], other_text: int) -> str:
        small = replace(
            sheet, not_correct=verdict, drawn=sheet.drawn[:1], other_text=other_text, same_text=0
        )
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr("mostlyright.audit.draw", lambda *_: small)
            assert main(["audit", str(logs), "--seed", SEED, "--out", str(file)]) == 0
        return capsys.readouterr().out

    end = "whose final answer is not the text of the reference. Open it in a browser.\n"
    assert said(sheet.not_correct[:1], 9) == (
        f'2 of 10 verdicts: {file}. The sheet has the 1 that is not "correct" and 1 of the 9 '
        f"correct ones {end}"
    )
    assert said([], 1) == (
        f'1 of 1 verdict: {file}. The sheet has the 0 that are not "correct" and 1 of the 1 '
        f"correct one {end}"
    )


@NOT_AS_ROOT
def test_a_place_that_cannot_be_written_to_is_named_before_the_logs_are_read(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("mostlyright.audit.draw", None)
    closed, folder = tmp_path / "closed", tmp_path / "folder.html"
    closed.mkdir(mode=0o555)
    folder.mkdir()
    for file, why in (
        (closed / "sheet.html", "Permission denied"),
        (closed / "new" / "sheet.html", "Permission denied"),
        (folder, "Is a directory"),
    ):
        assert main(["audit", str(logs), "--seed", SEED, "--out", str(file)]) == 2
        said = capsys.readouterr()
        assert said.err == f"{file} cannot be used: {why}. Give another file or folder.\n"
        assert not said.out
    assert not [*closed.iterdir()] and not [*folder.iterdir()]
    assert {path.name for path in tmp_path.iterdir()} == {"closed", "folder.html"}


def test_the_command_says_why_there_is_no_sheet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "sheet.html"
    assert main(["audit", str(tmp_path), "--seed", SEED, "--out", str(file)]) == 1
    said = capsys.readouterr()
    assert said.err == f"No sheet: there is no verdict of method {METHOD_VERSION} in {tmp_path}.\n"
    assert not said.out and not file.exists()


@pytest.mark.parametrize(
    ("option", "value", "why"),
    [
        ("--seed", "  ", "give a text"),
        ("--out", "audit-marks.json", "give a name that ends in .html"),
        ("--sample", "0", "give a whole number above zero"),
        ("--sample", "-3", "give a whole number above zero"),
        ("--sample", "2.5", "give a whole number above zero"),
    ],
)
def test_the_command_refuses_options_that_cannot_be_meant(
    option: str, value: str, why: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    given = {"--seed": SEED, "--out": str(tmp_path / "sheet.html")} | {option: value}
    with pytest.raises(SystemExit):
        main(["audit", str(tmp_path), *(f"{name}={text}" for name, text in given.items())])
    assert f"argument {option}: {why}" in capsys.readouterr().err


# --------------------------------------------------------------------------
# The page and its script
# --------------------------------------------------------------------------


def scripts(page: str) -> list[str]:
    return re.findall(r"<script>(.*?)</script>", page, flags=re.DOTALL)


def test_the_page_runs_its_one_script_and_can_reach_nothing(page: str) -> None:
    found = scripts(page)
    assert found == [SCRIPT]
    digest = base64.b64encode(hashlib.sha256(found[0].encode("utf-8")).digest()).decode("ascii")
    policy = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', page)
    assert policy is not None
    assert policy[1].split("; ") == [
        "default-src 'none'",
        "img-src data:",
        "style-src 'unsafe-inline'",
        f"script-src 'sha256-{digest}'",
    ]
    # What has an address holds it in itself, and nothing is kept in the browser.
    assert set(re.findall(r'\b(?:src|href|action)="([^"]{0,22})', page)) == {
        "data:image/png;base64,"
    }
    for name in ("localStorage", "sessionStorage", "indexedDB", "cookie", "fetch(", "XMLHttp"):
        assert name not in page


def data_of(page: str) -> dict[str, Any]:
    found = re.search(r'<script type="application/json" id="sheet">(.*?)</script>', page)
    assert found is not None
    return dict(json.loads(found[1]))


def test_the_page_holds_what_identifies_the_sheet(page: str, sheet: Sheet) -> None:
    held = data_of(page)
    assert held == facts(sheet)
    assert held["seed"] == SEED and held["sample"] == FEW and held["format"] == 1
    assert held["program"] == {"name": "mostlyright", "version": __version__}
    assert held["method_version"] == METHOD_VERSION
    assert held["verdicts"] == {
        "all": sheet.verdicts,
        "not_correct": len(sheet.not_correct),
        "correct_other_text": sheet.other_text,
        "correct_same_text": sheet.same_text,
        "drawn": FEW,
    }
    assert [row["row"] for row in held["rows"]] == [*range(1, len(sheet.rows) + 1)]
    assert [(row["log"], row["question"], row["outcome"]) for row in held["rows"]] == [
        (row.log, row.question, row.outcome) for row in sheet.rows
    ]


def test_a_seed_with_signs_of_html_stays_a_text(sheet: Sheet) -> None:
    seed = "</script><b>&amp;"
    page = as_page(replace(sheet, seed=seed))
    assert data_of(page)["seed"] == seed and scripts(page) == [SCRIPT]
    assert "<code>&lt;/script&gt;&lt;b&gt;&amp;amp;</code>" in page


#: A stand-in for a browser: as much of a page as the script of the sheet uses.  Each step is
#: a mark, a remark, a save, or a file to load with the answer to a question of the page.
_BROWSER = """
const fs = require("fs");
const [script, input] = process.argv.slice(1);
const { sheet, steps } = JSON.parse(fs.readFileSync(input, "utf8"));
const handlers = {}, asked = [], downloads = [];
const listen = (name) => ({ addEventListener: (kind, act) => { handlers[name + ":" + kind] = act; } });
const rows = sheet.rows.map(() => {
  const choices = ["yes", "no"].map((value) => ({ value, checked: false }));
  const remark = { value: "" };
  return { choices, remark, querySelectorAll: () => choices, querySelector: () => remark };
});
const said = {};
const parts = { sheet: { textContent: JSON.stringify(sheet) }, said, save: listen("save"),
  load: listen("load") };
sheet.rows.forEach((row, at) => { parts["row-" + row.row] = rows[at]; });
let answer = true;
global.confirm = (question) => { asked.push(question); return answer; };
global.window = listen("window");
global.setTimeout = () => 0;
URL.createObjectURL = (blob) => blob;
const page = { getElementById: (id) => parts[id], ...listen("page"),
  createElement: () => ({ click() { downloads.push(this); } }) };
const { start } = require(script);
start(page);
const input_event = () => handlers["page:input"]({ target: { id: "" } });
const leaving = () => {
  let stopped = false;
  handlers["window:beforeunload"]({ preventDefault: () => { stopped = true; } });
  return stopped;
};
const state = () => ({ said: said.textContent, leaving: leaving(),
  classes: rows.map((row) => row.className),
  marks: rows.map((row) => [(row.choices.find((one) => one.checked) || { value: "" }).value,
    row.remark.value]) });
(async () => {
  const out = [state()];
  for (const step of steps) {
    if (step.mark) {
      const [at, value] = step.mark;
      rows[at].choices.forEach((choice) => { choice.checked = choice.value === value; });
      input_event();
    } else if (step.remark) {
      rows[step.remark[0]].remark.value = step.remark[1];
      input_event();
    } else if (step.save) {
      handlers["save:click"]();
      const file = downloads.pop();
      out.push({ ...state(), name: file.download, text: await file.href.text() });
      continue;
    } else {
      answer = step.answer !== false;
      handlers["page:input"]({ target: { id: "load" } });
      const files = [{ text: () => Promise.resolve(step.load) }];
      handlers["load:change"]({ target: { files, value: "" } });
      await new Promise((done) => setImmediate(done));
    }
    out.push({ ...state(), asked: asked.splice(0) });
  }
  process.stdout.write(JSON.stringify(out));
})();
"""


@pytest.fixture
def in_a_browser(tmp_path: Path) -> Callable[..., list[dict[str, Any]]]:
    """Return a function that uses the page and says what it shows at first and after each step."""

    def use(sheet: dict[str, Any], *steps: dict[str, Any]) -> list[dict[str, Any]]:
        assert NODE is not None
        script, given = tmp_path / "audit.js", tmp_path / "given.json"
        script.write_text(SCRIPT, encoding="utf-8")
        given.write_text(json.dumps({"sheet": sheet, "steps": steps}), encoding="utf-8")
        done = subprocess.run(
            [NODE, "-e", _BROWSER, str(script), str(given)],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        assert done.returncode == 0, done.stderr[-2000:]
        return list(json.loads(done.stdout))

    return use


needs_node = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")


@needs_node
def test_the_marks_go_into_a_file_with_all_that_identifies_the_sheet(
    page: str, sheet: Sheet, in_a_browser: Callable[..., list[dict[str, Any]]]
) -> None:
    held, count = data_of(page), len(sheet.rows)
    opened, *_, noted, saved = in_a_browser(
        held,
        {"mark": [0, "yes"]},
        {"mark": [2, "no"]},
        {"remark": [2, " “a” <b> "]},
        {"save": True},
    )
    assert opened["said"] == f"0 of {count} rows marked, 0 of them “No”."
    assert not opened["leaving"] and set(opened["classes"]) == {"row "}
    assert noted["said"] == f"2 of {count} rows marked, 1 of them “No”. Not saved yet."
    assert noted["leaving"] and noted["classes"][:3] == ["row yes", "row ", "row no"]
    assert saved["said"] == f"2 of {count} rows marked, 1 of them “No”." and not saved["leaving"]
    assert saved["name"] == "audit-marks.json"
    file = json.loads(saved["text"])
    marks = [(row.pop("agree"), row.pop("remark")) for row in file["rows"]]
    assert file == held
    assert marks == [("yes", ""), ("", ""), ("no", "“a” <b>"), *[("", "")] * (count - 3)]


@needs_node
def test_a_file_of_marks_is_loaded_into_its_own_sheet_alone(
    logs: Path, page: str, in_a_browser: Callable[..., list[dict[str, Any]]]
) -> None:
    held = data_of(page)
    *_, saved = in_a_browser(
        held, {"mark": [1, "no"]}, {"remark": [1, "why"]}, {"mark": [4, "yes"]}, {"save": True}
    )
    file = json.loads(saved["text"])
    opened, loaded = in_a_browser(held, {"load": saved["text"]})
    assert loaded["marks"] == saved["marks"] != opened["marks"]
    assert loaded["said"] == saved["said"] and not loaded["leaving"] and loaded["asked"] == []
    # A newer version of the program, or a log that was packed again, leaves the rows the same.
    later = {**file, "program": {"name": "mostlyright", "version": "9.9"}, "logs": []}
    assert in_a_browser(held, {"load": json.dumps(later)})[1]["marks"] == saved["marks"]

    other = {**file, "seed": "another"}
    changed = {**file, "rows": [dict(row) for row in file["rows"]]}
    changed["rows"][0]["outcome"] = "correct"
    fewer = {**file, "rows": file["rows"][:-1]}
    empty = {**file, "rows": [None] * len(file["rows"])}
    wrong = [json.dumps(given) for given in (other, changed, fewer, empty, [], None, 7)]
    for text_of_file in ("", "no JSON", *wrong):
        first, refused = in_a_browser(held, {"load": text_of_file})
        assert refused["said"] == "This file holds no marks of this sheet. Nothing was changed."
        assert refused["marks"] == first["marks"]
    # The marks of a sheet from another seed belong to other verdicts.
    elsewhere = data_of(as_page(draw(logs, "another seed", FEW)))
    refused = in_a_browser(elsewhere, {"load": saved["text"]})[1]
    assert refused["said"] == "This file holds no marks of this sheet. Nothing was changed."


@needs_node
def test_marks_that_are_not_saved_are_not_replaced_without_a_question(
    page: str, in_a_browser: Callable[..., list[dict[str, Any]]]
) -> None:
    held = data_of(page)
    *_, saved = in_a_browser(held, {"mark": [1, "no"]}, {"save": True})
    _, marked, kept, replaced = in_a_browser(
        held,
        {"mark": [0, "yes"]},
        {"load": saved["text"], "answer": False},
        {"load": saved["text"], "answer": True},
    )
    question = ["Replace the marks on this page? They are not saved."]
    assert kept["marks"] == marked["marks"] and kept["leaving"] and kept["asked"] == question
    assert replaced["marks"] == saved["marks"] and not replaced["leaving"]
    assert replaced["asked"] == question


@needs_node
def test_a_mark_that_is_neither_yes_nor_no_is_no_mark(
    page: str, in_a_browser: Callable[..., list[dict[str, Any]]]
) -> None:
    held = data_of(page)
    strange = {**held, "rows": [{**row, "agree": "maybe", "remark": 5} for row in held["rows"]]}
    _, loaded = in_a_browser(held, {"load": json.dumps(strange)})
    assert {tuple(mark) for mark in loaded["marks"]} == {("", "")}
    assert loaded["said"] == f"0 of {len(held['rows'])} rows marked, 0 of them “No”."
