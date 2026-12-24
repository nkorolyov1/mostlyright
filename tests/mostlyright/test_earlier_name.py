"""Logs made when the program was called ``knownanswer`` are read like the others.

The program was renamed to ``mostlyright``.  A log is a record of a run and is
not rewritten, so the folder of a guide holds logs under both names: of the
same models, the same questions and the same settings.  A run that began
under the earlier name goes on under the name of today.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from inspect_ai import eval as run_eval
from inspect_ai.log import read_eval_log, write_eval_log
from inspect_ai.model import get_model

from mostlyright import mostlyright, mostlyright_pictures, mostlyright_suggestion
from mostlyright.edition import load_edition
from mostlyright.naming import EARLIER_PROGRAM, PROGRAM, earlier_name
from mostlyright.page import render_page
from mostlyright.registry import parse_registry
from mostlyright.report import (
    PICTURE_TASK_NAME,
    SUGGESTION_TASK_NAME,
    TASK_NAME,
    collect,
    read_parts,
)
from mostlyright.runner import FINISHED, IN_PROGRESS, run_once
from mostlyright.simulate import PROFILES, responder

TOTAL = 120  # questions in the demo edition


def test_the_earlier_names_of_the_tasks() -> None:
    assert (PROGRAM, EARLIER_PROGRAM) == ("mostlyright", "knownanswer")
    assert TASK_NAME == PROGRAM
    assert earlier_name(TASK_NAME) == "knownanswer"
    assert earlier_name(SUGGESTION_TASK_NAME) == "knownanswer_suggestion"
    assert earlier_name(PICTURE_TASK_NAME) == "knownanswer_pictures"
    # A task of another program has no earlier name.
    assert earlier_name("u_math") == "u_math"
    assert earlier_name("my_mostlyright") == "my_mostlyright"


def _as_made_earlier(path: Path) -> Path:
    """Write a log again as the program wrote it under its earlier name; remove the original.

    Under its earlier name the program wrote that name into the name of the
    task, the name of the set of questions and the name of the file.
    """
    log = read_eval_log(str(path))
    task = log.eval.task.rsplit("/", maxsplit=1)[-1]
    assert task.startswith(PROGRAM)
    old = earlier_name(task)
    log.eval.task = f"{EARLIER_PROGRAM}/{old}"
    log.eval.task_registry_name = log.eval.task
    log.eval.task_display_name = old
    assert log.eval.dataset.name is not None and log.eval.dataset.name.startswith(PROGRAM)
    log.eval.dataset.name = EARLIER_PROGRAM + log.eval.dataset.name.removeprefix(PROGRAM)
    new = path.with_name(
        path.name.replace(f"_{task.replace('_', '-')}_", f"_{old.replace('_', '-')}_")
    )
    assert new != path
    write_eval_log(log, str(new))
    path.unlink()
    return new


def _ask(make: object, folder: Path, *, earlier: bool, **options: object) -> str:
    """Ask a simulated model one task; return the task's name as the log records it.

    With ``earlier`` the log is left as the program wrote it under its earlier name.
    """
    profile = PROFILES["steady"]
    model = get_model(
        profile.model, custom_outputs=responder(profile, load_edition("demo")), memoize=False
    )
    [log] = run_eval(
        make(edition="demo"),  # type: ignore[operator]
        model=model,
        log_dir=str(folder),
        display="none",
        **options,
    )
    assert log.status == "success"
    path = Path(str(log.location).removeprefix("file://"))
    if earlier:
        path = _as_made_earlier(path)
    return read_eval_log(str(path), header_only=True).eval.task.rsplit("/", maxsplit=1)[-1]


def test_a_log_made_under_the_earlier_name_is_read(tmp_path: Path) -> None:
    assert _ask(mostlyright, tmp_path, earlier=True) == "knownanswer"
    [name] = [path.name for path in tmp_path.glob("*.eval")]
    assert "_knownanswer_" in name and "mostlyright" not in name
    parts, unread = read_parts(tmp_path)
    assert [part.log_file for part in parts] == [name]
    assert unread == []
    report = collect(tmp_path)
    [model] = report.models
    assert model.log_files == [name]
    assert model.overall.scored == TOTAL and model.overall.complete
    assert report.skipped == []


def test_the_logs_of_both_tests_are_read_under_the_earlier_name(tmp_path: Path) -> None:
    assert _ask(mostlyright, tmp_path, earlier=True) == "knownanswer"
    assert _ask(mostlyright_suggestion, tmp_path, earlier=True) == "knownanswer_suggestion"
    assert _ask(mostlyright_pictures, tmp_path, earlier=True) == "knownanswer_pictures"
    names = [path.name for path in tmp_path.glob("*.eval")]
    assert sorted(name.split("_")[1] for name in names) == [
        "knownanswer",
        "knownanswer-pictures",
        "knownanswer-suggestion",
    ]
    # Each task finds its own log and no other.
    for task, word in (
        (TASK_NAME, "_knownanswer_"),
        (SUGGESTION_TASK_NAME, "_knownanswer-suggestion_"),
        (PICTURE_TASK_NAME, "_knownanswer-pictures_"),
    ):
        parts, unread = read_parts(tmp_path, task)
        assert [word in part.log_file for part in parts] == [True]
        assert unread == []
    report = collect(tmp_path)
    assert report.suggestion is not None and len(report.suggestion.models) == 1
    assert report.pictures is not None and len(report.pictures.models) == 1


def test_one_run_is_joined_from_logs_of_both_names(tmp_path: Path) -> None:
    # The first 70 questions under the earlier name, then all of them under the name of today.
    assert _ask(mostlyright, tmp_path, earlier=True, limit=70) == "knownanswer"
    assert _ask(mostlyright, tmp_path, earlier=False) == "mostlyright"
    names = sorted(path.name for path in tmp_path.glob("*.eval"))
    assert ["_knownanswer_" in name for name in names] == [True, False]
    assert ["_mostlyright_" in name for name in names] == [False, True]
    report = collect(tmp_path)
    [model] = report.models  # one run of the model, not two
    assert sorted(model.log_files) == names
    assert model.overall.scored == TOTAL and model.overall.complete
    assert report.skipped == []


LIMITED = """
edition = "demo"

[limits.small]
per_day = 50
per_minute = 60000

[[model]]
id = "mockllm/limited"
name = "Limited"
cost = "free"
limit = "small"
"""


def _yesterday(state: Path, limit: str) -> None:
    """Make the count of requests look as if it was made the day before."""
    path = state / "requests" / f"{limit}.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    saved["day"] = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
    path.write_text(json.dumps(saved), encoding="utf-8")


def test_a_run_begun_under_the_earlier_name_goes_on(tmp_path: Path) -> None:
    registry = parse_registry(LIMITED)
    logs, state = tmp_path / "logs", tmp_path / "state"

    # The first day, as the program did it under its earlier name: 45 of 120 questions.
    [first] = run_once(registry, logs, state)
    assert (first.state, first.answered, first.asked) == (IN_PROGRESS, 45, 45)
    [written] = list(logs.glob("*.eval"))
    old = _as_made_earlier(written)
    assert [path.name for path in logs.glob("*.eval")] == [old.name]
    assert "_knownanswer_" in old.name
    assert read_eval_log(str(old), header_only=True).eval.task == "knownanswer/knownanswer"

    # The next days, under the name of today: the run goes on where it stopped.
    answered = []
    for _ in range(2):
        _yesterday(state, "small")
        [status] = run_once(registry, logs, state)
        answered.append((status.state, status.answered, status.asked))
    assert answered == [(IN_PROGRESS, 90, 45), (FINISHED, TOTAL, 30)]

    # No question was asked twice, and the three logs are one run in the report.
    parts = read_parts(logs)[0]
    asked = [key for part in parts for key in part.scored]
    assert len(asked) == len(set(asked)) == TOTAL
    names = sorted(path.name for path in logs.glob("*.eval"))
    assert sum("_knownanswer_" in name for name in names) == 1
    assert sum("_mostlyright_" in name for name in names) == 2
    report = collect(logs, labels=registry.labels)
    [model] = report.models
    assert sorted(model.log_files) == names
    assert model.overall.scored == TOTAL
    assert report.skipped == []


def test_the_page_explains_a_log_with_the_earlier_name(tmp_path: Path) -> None:
    earlier, today = tmp_path / "earlier", tmp_path / "today"
    _ask(mostlyright, earlier, earlier=True)
    _ask(mostlyright, today, earlier=False)
    note = "was made when the program of the guide still had that name"
    with_note = render_page(collect(earlier), log_links="logs/")
    assert note in with_note
    assert "<code>knownanswer</code>" in with_note and "<code>mostlyright</code>" in with_note
    # A guide without such a log does not speak of the earlier name at all.
    without = render_page(collect(today), log_links="logs/")
    assert note not in without
    assert "knownanswer" not in without
