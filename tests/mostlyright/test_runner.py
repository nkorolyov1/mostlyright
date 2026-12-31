"""Sessions of a run: what is asked, what is left for another day, what is never repeated.

The models here are simulated ones that call nothing.  They decline every
question, which is a scored answer: that is enough to follow which questions
were asked and when.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mostlyright import pacing
from mostlyright.cli import main
from mostlyright.registry import Registry, parse_registry
from mostlyright.report import collect, read_parts
from mostlyright.runner import FINISHED, IN_PROGRESS, NOT_STARTED, STOPPED, run_once

TOTAL = 120  # questions in the demo edition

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

[[model]]
id = "mockllm/open"
name = "Open"
cost = "free"
connections = 4
"""


def _registry(text: str) -> Registry:
    return parse_registry(text)


def _yesterday(state: Path, limit: str) -> None:
    """Make the count of requests look as if it was made the day before."""
    path = state / "requests" / f"{limit}.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    saved["day"] = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
    path.write_text(json.dumps(saved), encoding="utf-8")


def test_a_run_stops_at_the_day_limit_and_goes_on_another_day(tmp_path: Path) -> None:
    registry = _registry(LIMITED)
    logs, state = tmp_path / "logs", tmp_path / "state"

    first = {status.model: status for status in run_once(registry, logs, state)}
    limited, unlimited = first["mockllm/limited"], first["mockllm/open"]
    assert (limited.state, limited.answered, limited.asked) == (IN_PROGRESS, 45, 45)
    assert limited.note == pacing.DAY_USED
    assert (unlimited.state, unlimited.answered, unlimited.asked) == (FINISHED, TOTAL, TOTAL)
    assert (
        json.loads((state / "requests" / "small.json").read_text(encoding="utf-8"))["count"] == 45
    )

    # The same day: the requests are used up, nothing is asked, and no log is written.
    before = sorted(path.name for path in logs.iterdir())
    again = {status.model: status for status in run_once(registry, logs, state)}
    assert (again["mockllm/limited"].answered, again["mockllm/limited"].asked) == (45, 0)
    assert again["mockllm/limited"].note.endswith("(45 of 50 sent, 5 kept for sending again)")
    assert again["mockllm/open"].state == FINISHED
    assert sorted(path.name for path in logs.iterdir()) == before

    answered = []
    for _ in range(2):
        _yesterday(state, "small")
        status = run_once(registry, logs, state)[0]
        answered.append((status.state, status.answered, status.asked))
    assert answered == [(IN_PROGRESS, 90, 45), (FINISHED, TOTAL, 30)]

    # Every question was asked once, and the three logs are one run in the report.
    parts = [part for part in read_parts(logs)[0] if part.model == "mockllm/limited"]
    asked = [key for part in parts for key in part.scored]
    assert len(asked) == len(set(asked)) == TOTAL
    report = collect(logs, labels=registry.labels)
    models = {model.model: model for model in report.models}
    assert len(models["mockllm/limited"].log_files) == 3
    assert models["mockllm/limited"].overall.scored == TOTAL
    assert report.skipped == []

    # A finished run is left alone.
    _yesterday(state, "small")
    assert [status.asked for status in run_once(registry, logs, state)] == [0, 0]
    assert sorted(path.name for path in logs.iterdir()) == sorted(
        name for model in report.models for name in model.log_files
    )


def test_a_limit_shared_by_two_models_is_counted_once(tmp_path: Path) -> None:
    text = LIMITED.replace('cost = "free"\nconnections = 4', 'cost = "free"\nlimit = "small"')
    statuses = run_once(_registry(text), tmp_path / "logs", tmp_path / "state")
    assert sum(status.asked for status in statuses) == 45
    assert sum(status.answered for status in statuses) == 45


PAID = """
edition = "demo"

[[model]]
id = "mockllm/paid"
cost = "paid"
price = {{ input = 40, output = 150 }}
budget_usd = {budget}
"""


def test_a_paid_model_stops_at_its_spending_limit(tmp_path: Path) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    status = run_once(_registry(PAID.format(budget=0.25)), logs, state)[0]
    part = read_parts(logs)[0][0]
    spent = (part.tokens["input_tokens"] * 40 + part.tokens["output_tokens"] * 150) / 1_000_000
    assert status.state == STOPPED
    assert "spending limit" in status.note
    assert 0 < status.answered < TOTAL
    # The limit is kept: what was spent stays below it.
    assert 0.2 < spent <= 0.25

    # Nothing more is asked until the person who pays raises the limit.
    same = run_once(_registry(PAID.format(budget=0.25)), logs, state)[0]
    assert (same.state, same.asked, same.answered) == (STOPPED, 0, status.answered)
    more = run_once(_registry(PAID.format(budget=5)), logs, state)[0]
    assert (more.state, more.answered) == (FINISHED, TOTAL)


KEYED = """
edition = "demo"

[[model]]
id = "mockllm/keyed"
cost = "free"
key = "MOSTLYRIGHT_TEST_KEY"

[[model]]
id = "mockllm/off"
cost = "free"
enabled = false
"""


def test_a_model_waits_for_its_key(tmp_path: Path) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    keyed, off = run_once(_registry(KEYED), logs, state, environ={})
    assert (keyed.state, keyed.asked) == (NOT_STARTED, 0)
    assert keyed.note == "waiting for a key: MOSTLYRIGHT_TEST_KEY is not set"
    assert "MOSTLYRIGHT_TEST_KEY" not in json.dumps(keyed.public())
    assert (off.state, off.listed) == (NOT_STARTED, False)
    assert not logs.exists()
    keyed, off = run_once(_registry(KEYED), logs, state, environ={"MOSTLYRIGHT_TEST_KEY": "x"})
    assert (keyed.state, keyed.answered) == (FINISHED, TOTAL)
    assert off.asked == 0


def test_a_dry_run_calls_nothing(tmp_path: Path) -> None:
    statuses = run_once(_registry(LIMITED), tmp_path / "logs", tmp_path / "state", dry_run=True)
    assert [status.note for status in statuses] == [
        "would ask up to 45 of 120 open questions",
        "would ask up to 120 of 120 open questions",
    ]
    assert not (tmp_path / "logs").exists()
    assert not (tmp_path / "state").exists()


def test_a_stopped_model_is_asked_nothing(tmp_path: Path) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    blocked = state / "blocked" / "mockllm-open.txt"
    blocked.parent.mkdir(parents=True)
    blocked.write_text("stopped for a test\n", encoding="utf-8")
    statuses = {status.model: status for status in run_once(_registry(LIMITED), logs, state)}
    assert (statuses["mockllm/open"].state, statuses["mockllm/open"].asked) == (STOPPED, 0)
    assert statuses["mockllm/limited"].asked == 45


def test_an_interrupted_session_keeps_its_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mostlyright import runner

    logs, state = tmp_path / "logs", tmp_path / "state"
    whole = runner.run_eval

    def interrupted(*args: Any, **kwargs: Any) -> list[Any]:
        # Inspect wrote both logs, but the interrupted session returned one.
        return [log for log in whole(*args, **kwargs) if log.eval.model != "mockllm/limited"]

    monkeypatch.setattr(runner, "run_eval", interrupted)
    statuses = {status.model: status for status in run_once(_registry(LIMITED), logs, state)}
    limited = statuses["mockllm/limited"]
    assert (limited.state, limited.answered) == (IN_PROGRESS, 45)
    assert limited.note == "this session was interrupted before its log was returned"
    assert statuses["mockllm/open"].state == FINISHED


def test_new_settings_begin_a_new_run(tmp_path: Path) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    text = 'edition = "demo"\n[[model]]\nid = "mockllm/open"\ncost = "free"\n'
    assert run_once(_registry(text), logs, state)[0].state == FINISHED
    changed = text + "[model.generate]\nmax_tokens = 5000\n"
    status = run_once(_registry(changed), logs, state)[0]
    assert (status.state, status.asked) == (FINISHED, TOTAL)
    report = collect(logs)
    assert report.models[0].settings == {"max_tokens": 5000}
    assert [item["why"] for item in report.skipped] == [
        "an earlier run of the model with other settings"
    ]


def test_a_model_with_arguments_is_found_again_in_its_logs(tmp_path: Path) -> None:
    """Arguments and an address of a model are settings: a log must show the same ones."""
    logs, state = tmp_path / "logs", tmp_path / "state"
    text = (
        'edition = "demo"\n[[model]]\nid = "mockllm/routed"\ncost = "free"\n'
        '[model.args]\nbase_url = "https://models.example/v1"\n'
        'provider = { only = ["maker/fp8"], allow_fallbacks = false }\n'
    )
    registry = _registry(text)
    assert registry.models[0].settings == {
        "model_args": {"provider": {"allow_fallbacks": False, "only": ["maker/fp8"]}},
        "model_base_url": "https://models.example/v1",
    }
    first = run_once(registry, logs, state)[0]
    assert (first.state, first.answered, first.note) == (FINISHED, TOTAL, "")
    assert not (state / "blocked").exists()
    assert run_once(registry, logs, state)[0].asked == 0
    assert collect(logs).models[0].settings == registry.models[0].settings


def test_questions_start_only_as_fast_as_they_can_be_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The spending limit relies on this: Inspect asks before each question, not all at once."""
    most = 0
    schedule = pacing.Stopper.schedule_sample

    async def watched(self: pacing.Stopper, id: str | int, epoch: int) -> object:
        nonlocal most
        stop = await schedule(self, id, epoch)
        most = max(most, self.in_flight)
        return stop

    monkeypatch.setattr(pacing.Stopper, "schedule_sample", watched)
    text = 'edition = "demo"\n[[model]]\nid = "mockllm/open"\ncost = "free"\nconnections = 3\n'
    assert run_once(_registry(text), tmp_path / "logs", tmp_path / "state")[0].state == FINISHED
    assert 1 <= most <= 3


def test_the_command_writes_the_page(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    models = tmp_path / "models.toml"
    site = tmp_path / "site"
    arguments = [
        "run",
        "--models",
        str(models),
        "--logs",
        str(tmp_path / "logs"),
        "--state",
        str(tmp_path / "state"),
        "--site",
        str(site),
        "--sample-link",
        "sample/",
        "--author",
        "A. Person",
        "--code-link",
        "https://example.org/code",
    ]
    models.write_text(
        'edition = "demo"\n[[model]]\nid = "provider/model"\nname = "Model A"\n'
        'cost = "free"\nkey = "MOSTLYRIGHT_ABSENT_KEY"\n'
        '[model.chat]\nchecked = 2026-12-21\n[[model.chat.offers]]\napp = "Some App"\n'
        'plans = "Free plan"\nsource = "https://example.org/models"\n',
        encoding="utf-8",
    )
    assert main([*arguments, "--dry-run"]) == 0
    assert not site.exists()
    assert main(arguments) == 0
    output = capsys.readouterr().out
    assert "provider/model: not started, 0 of 120; waiting for a key" in output
    page = (site / "index.html").read_text(encoding="utf-8")
    assert "<h2>No results yet</h2>" in page
    assert "Model A" in page
    assert "MOSTLYRIGHT_ABSENT_KEY" not in page
    assert "Mostly Right is made by A. Person." in page
    assert '<a href="https://example.org/code">example.org/code</a>' in page
    assert "Some App: Free plan" in page
    assert "Checked on 21 December 2026" in page
    assert '<a href="sample/">' in page
    status = json.loads((tmp_path / "state" / "status.json").read_text(encoding="utf-8"))
    assert status[0]["note"] == "waiting for a key: MOSTLYRIGHT_ABSENT_KEY is not set"

    models.write_text(LIMITED, encoding="utf-8")
    assert main([*arguments, "--publish-logs"]) == 0
    page = (site / "index.html").read_text(encoding="utf-8")
    assert "Simulated data." in page
    assert '<h2 id="models">Models in this guide</h2>' in page
    assert "<h2>Runs in progress</h2>" in page
    assert "45 of 120" in page
    published = sorted(path.name for path in (site / "logs").glob("*.eval"))
    assert published == sorted(path.name for path in (tmp_path / "logs").iterdir())
    assert all(f'href="logs/{name}"' in page for name in published)
    assert (site / "report.json").is_file()
    assert not (site / "questions").exists()

    # With --pages, the pages around the main page are written too.
    assert main([*arguments, "--publish-logs", "--pages", "--page-only"]) == 0
    page = (site / "index.html").read_text(encoding="utf-8")
    assert '<nav class="menu" aria-label="Pages of the guide">' in page
    for folder in ("questions", "use", "method", "data", "cite", "about"):
        assert (site / folder / "index.html").is_file(), folder
    assert "logs/" in (site / "data" / "index.html").read_text(encoding="utf-8")


def test_the_page_can_be_written_again_without_asking_any_model(tmp_path: Path) -> None:
    models = tmp_path / "models.toml"
    models.write_text(LIMITED, encoding="utf-8")
    logs, site, state = tmp_path / "logs", tmp_path / "site", tmp_path / "state"
    arguments = ["run", "--models", str(models), "--logs", str(logs)]
    arguments += ["--state", str(state), "--site", str(site)]
    assert main([*arguments, "--page-only"]) == 0
    assert not logs.exists()
    assert not (state / "status.json").exists()
    assert "<h2>No results yet</h2>" in (site / "index.html").read_text(encoding="utf-8")

    assert main(arguments) == 0
    asked = sorted(path.name for path in logs.iterdir())
    after_session = (site / "index.html").read_text(encoding="utf-8")
    (site / "index.html").unlink()
    assert main([*arguments, "--page-only"]) == 0
    # No model was asked, and the page is the one that the session wrote.
    assert sorted(path.name for path in logs.iterdir()) == asked
    assert (site / "index.html").read_text(encoding="utf-8") == after_session
    with pytest.raises(SystemExit):
        main([*arguments, "--page-only", "--dry-run"])


def test_the_command_refuses_a_bad_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    models = tmp_path / "models.toml"
    models.write_text('[[model]]\nid = "p/m"\ncost = "paid"\nkey = "K"\n', encoding="utf-8")
    arguments = ["--models", str(models), "--logs", str(tmp_path / "l")]
    assert main(["run", *arguments, "--state", str(tmp_path / "s")]) == 2
    assert "a paid model needs price and budget_usd" in capsys.readouterr().err
    assert (
        main(["report", str(tmp_path), "--out", str(tmp_path / "o"), "--models", str(models)]) == 2
    )
