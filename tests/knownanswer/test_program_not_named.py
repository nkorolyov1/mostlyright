"""The pages describe the program that asks a model with a subscription; they do not name it.

They still say how such a model is asked: its name carries it, and so do the table of
models and the method.  The logs, report.json and the documents of the repository keep
the name of the program: a log is a record, and whoever repeats a run has to know which
program to install.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from knownanswer import page, report
from knownanswer.page import ARGUMENT_NAMES, PLAN_IDENTIFIER, PLAN_NOTE
from knownanswer.registry import PLAN_PREFIX, parse_registry
from knownanswer.report import listed_identifier
from knownanswer.site import changes

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = "Claude Code"
MODEL = f"{PLAN_PREFIX}claude-opus-5-6"
NAME = "Claude Opus 5.6 (command line)"


def test_the_texts_of_the_pages_do_not_name_the_program() -> None:
    assert PROGRAM not in PLAN_NOTE and PROGRAM not in PLAN_IDENTIFIER
    assert "asked through the command-line program of its maker" in PLAN_NOTE
    for change in changes():
        assert PROGRAM not in change.text, change.day
    for words in ARGUMENT_NAMES.values():
        assert "claude" not in words.lower()


def test_the_file_of_models_gives_the_pages_no_name_of_the_program() -> None:
    registry = parse_registry((ROOT / "deploy" / "models.toml").read_text(encoding="utf-8"))
    planned = [entry for entry in registry.models if entry.cost == "plan"]
    assert len(planned) == 4
    for entry in planned:
        assert entry.id.startswith(PLAN_PREFIX)
        # The name still says how the model was asked, and the sentence says through what.
        assert entry.name.endswith(" (command line)")
        assert "asked through its command-line program" in entry.where
    for entry in registry.models:
        assert PROGRAM not in json.dumps(entry.label)


def test_a_model_of_a_subscription_is_listed_under_its_name_at_the_program() -> None:
    assert listed_identifier(MODEL) == "claude-opus-5-6"
    assert listed_identifier("google/gemini-3.5-flash-lite") == "google/gemini-3.5-flash-lite"
    label = {"name": NAME, "where": "Asked.", "cost": "plan"}
    table = page._models([(MODEL, NAME, label)])
    assert '<td data-label="Identifier"><code>claude-opus-5-6</code></td>' in table
    assert f"{PLAN_NOTE} {PLAN_IDENTIFIER}</p>" in table
    assert PLAN_PREFIX not in table and PROGRAM not in table
    # A model asked through a programming interface keeps its whole identifier.
    table = page._models([("a/b", "B", {"name": "B", "cost": "free"})])
    assert "<code>a/b</code>" in table and PLAN_IDENTIFIER not in table


def test_the_text_report_lists_the_same_identifier() -> None:
    named = SimpleNamespace(labels={MODEL: {"name": NAME}})
    assert report._markdown_name(named, MODEL) == f"{NAME} (`claude-opus-5-6`)"  # type: ignore[arg-type]
    # Without a name from the file of models, the identifier of the logs is all there is.
    assert report._markdown_name(SimpleNamespace(labels={}), MODEL) == MODEL  # type: ignore[arg-type]


def test_the_settings_of_a_run_give_the_version_of_the_program_in_words() -> None:
    def shown(settings: dict[str, object]) -> str:
        return page._settings(SimpleNamespace(settings=settings))  # type: ignore[arg-type]

    asked = {"effort": "max", "max_tokens": 64000, "model_args": {"claude_code_version": "2.1.355"}}
    assert shown(asked) == (
        "effort = max, max_tokens = 64000, version of the command-line program = 2.1.355"
    )
    # An argument without a name on the pages is shown as the logs have it.
    mixed = {"model_args": {"claude_code_version": "2.1.355", "other": 1}}
    assert shown(mixed) == (
        "version of the command-line program = 2.1.355, model_args = {&#x27;other&#x27;: 1}"
    )
    assert shown({"model_args": {"other": 1}}) == "model_args = {&#x27;other&#x27;: 1}"
    assert shown({"temperature": 0}) == "temperature = 0"
    assert shown({}) == "Provider defaults"
