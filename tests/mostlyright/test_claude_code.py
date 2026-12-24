"""Asking a model through Claude Code: what is sent, which reply counts, when a run stops.

A small program stands in for Claude Code.  It prints what Claude Code 2.1.355 printed in the
same situations, and writes down how it was started.
"""

from __future__ import annotations

import base64
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import anyio
import pytest
from inspect_ai.log import read_eval_log
from inspect_ai.model import (
    ChatMessageSystem,
    ChatMessageUser,
    Content,
    ContentAudio,
    ContentImage,
    ContentText,
    GenerateConfig,
    get_model,
)

from mostlyright.claude_code import (
    PROGRAM_VARIABLE,
    ClaudeCodeError,
    read_session,
)
from mostlyright.pacing import PLAN_USED, Allowance, Stopper, limits_in_force
from mostlyright.registry import RegistryError, parse_registry
from mostlyright.report import collect, read_parts
from mostlyright.runner import IN_PROGRESS, run_once
from mostlyright.tasks import reply_text

MODEL = "claude-opus-5-6"
VERSION = "2.1.355"
SETTINGS = GenerateConfig(max_tokens=16000, effort="medium")

PROGRAM = """#!{python} -I
import json, os, sys
from pathlib import Path
here = Path({here!r})
question = sys.stdin.read()
with open(here / "starts.jsonl", "a") as starts:
    starts.write(json.dumps({{"arguments": sys.argv[1:], "question": question,
        "environment": dict(os.environ), "folder": os.getcwd(),
        "files": os.listdir()}}) + "\\n")
count = len((here / "starts.jsonl").read_text().splitlines())
text = (here / "output.jsonl").read_text()
print(text.replace("SHARE", str(min(1, count / 100))))
"""


def _init(**changes: Any) -> dict[str, Any]:
    return {
        "type": "system",
        "subtype": "init",
        "session_id": "session-of-the-holder",
        "tools": [],
        "mcp_servers": [],
        "model": MODEL,
        "claude_code_version": VERSION,
        **changes,
    }


def _reply(
    *parts: str, stop: str | None = "end_turn", model: str = MODEL, whole: bool = True
) -> list[dict[str, Any]]:
    """Return the events of one reply; thinking stands between its parts of text."""
    usage = {"input_tokens": 2, "cache_creation_input_tokens": 757, "cache_read_input_tokens": 0}
    events: list[dict[str, Any]] = [
        {
            "type": "message_start",
            "message": {"model": model, "usage": {**usage, "output_tokens": 8}},
        }
    ]
    place = 0
    for part in parts:
        if place:
            block = {"type": "thinking", "thinking": ""}
            events.append({"type": "content_block_start", "index": place, "content_block": block})
            place += 1
        block = {"type": "text", "text": ""}
        events.append({"type": "content_block_start", "index": place, "content_block": block})
        for piece in (part[:5], part[5:]):
            delta = {"type": "text_delta", "text": piece}
            events.append({"type": "content_block_delta", "index": place, "delta": delta})
        place += 1
    if whole:
        end = {**usage, "output_tokens": 150, "output_tokens_details": {"thinking_tokens": 40}}
        events += [
            {"type": "message_delta", "delta": {"stop_reason": stop}, "usage": end},
            {"type": "message_stop"},
        ]
    return [{"type": "stream_event", "event": event} for event in events]


def _limits(share: Any = 0.81, **changes: Any) -> dict[str, Any]:
    window = {"utilization": share, "status": "allowed_warning"}
    info = {
        "status": "allowed_warning",
        "rateLimitType": "seven_day",
        "utilization": share,
        "isUsingOverage": False,
        "unifiedWindows": {"seven_day": window},
        "usageScopes": {"others": {"scope": {"utilization": 1, "at_limit": True}}},
        **changes,
    }
    return {"type": "rate_limit_event", "rate_limit_info": info}


def _result(error: str = "") -> dict[str, Any]:
    return {"type": "result", "subtype": "success", "is_error": bool(error), "result": error}


GO_ON = {
    "type": "user",
    "message": {"content": [{"type": "text", "text": "Output token limit hit. Resume directly"}]},
}


@pytest.fixture
def program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Put a stand-in for Claude Code in its place; the caller says what it prints."""
    path = tmp_path / "claude"
    path.write_text(PROGRAM.format(python=sys.executable, here=str(tmp_path)), encoding="utf-8")
    path.chmod(0o755)
    monkeypatch.setenv(PROGRAM_VARIABLE, str(path))
    monkeypatch.setenv("TMPDIR", str(tmp_path / "temporary"))
    monkeypatch.setattr("tempfile.tempdir", None)
    (tmp_path / "temporary").mkdir()

    def prints(*events: Any) -> None:
        lines: list[str] = []
        for event in events:
            lines += [json.dumps(item) for item in (event if isinstance(event, list) else [event])]
        text = "\n".join(lines).replace('"SHARE"', "SHARE")
        (tmp_path / "output.jsonl").write_text(text, encoding="utf-8")

    return prints


def _ask(question: str | list[Content] = "What is 2 + 2?", version: str = VERSION) -> Any:
    model = get_model(
        f"claude-code/{MODEL}", config=SETTINGS, memoize=False, claude_code_version=version
    )
    return anyio.run(
        lambda: model.api.generate([ChatMessageUser(content=question)], [], "none", SETTINGS)
    )


def _starts(folder: Path) -> list[dict[str, Any]]:
    lines = (folder / "starts.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_a_question_is_asked_alone_in_a_session_without_tools(
    program: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key-that-stays-here")
    monkeypatch.setenv("CLAUDE_CODE_SOMETHING", "of the session around")
    program(_init(), _reply("The sum is 4.\n\nANS", "WER: 4"), _limits(), _result())
    output, call = _ask()

    # The parts of text are joined as they are (method 0.2), and thinking is left out.
    assert reply_text(output) == "The sum is 4.\n\nANSWER: 4"
    assert (output.model, output.stop_reason) == (MODEL, "stop")
    usage = output.usage
    assert (usage.input_tokens, usage.output_tokens, usage.reasoning_tokens) == (759, 150, 40)
    assert usage.total_cost is None

    [start] = _starts(tmp_path)
    assert start["question"] == "What is 2 + 2?"
    arguments = start["arguments"]
    for option, value in (("--tools", ""), ("--system-prompt", ""), ("--setting-sources", "")):
        assert arguments[arguments.index(option) + 1] == value
    assert arguments[arguments.index("--model") + 1] == MODEL
    assert arguments[arguments.index("--effort") + 1] == "medium"
    assert {"-p", "--restricted", "--strict-mcp-config", "--no-session-persistence"} <= set(
        arguments
    )
    assert start["environment"]["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "16000"
    assert "ANTHROPIC_API_KEY" not in start["environment"]
    assert "CLAUDE_CODE_SOMETHING" not in start["environment"]
    assert (Path(start["folder"]).name, start["files"]) == ("empty-folder", [])

    # The log says how the question was asked, and nothing about the holder of the subscription.
    recorded = json.dumps([call.request, call.response])
    assert f"Claude Code {VERSION}" in recorded
    for private in ("session-of-the-holder", "utilization", str(tmp_path), "a-key-that"):
        assert private not in recorded


def test_a_picture_goes_with_its_question(program: Any, tmp_path: Path) -> None:
    program(_init(), _reply("ANSWER: (1, 2, 3)"), _limits(), _result())
    data = base64.b64encode(b"the bytes of a picture").decode("ascii")
    question = [
        ContentImage(image=f"data:image/png;base64,{data}"),
        ContentText(text="Which numbers belong to A, B and C?"),
    ]
    output, call = _ask(question)
    assert reply_text(output) == "ANSWER: (1, 2, 3)"

    # The program reads one message in JSON: the picture first, then the text.
    [start] = _starts(tmp_path)
    arguments = start["arguments"]
    assert arguments[arguments.index("--input-format") + 1] == "stream-json"
    assert start["question"].count("\n") == 1
    text = {"type": "text", "text": "Which numbers belong to A, B and C?"}
    source = {"type": "base64", "media_type": "image/png", "data": data}
    assert json.loads(start["question"]) == {
        "type": "user",
        "message": {"role": "user", "content": [{"type": "image", "source": source}, text]},
    }

    # The record of the call names the picture by its digest: the question itself holds it.
    digest = hashlib.sha256(data.encode("ascii")).hexdigest()
    picture = {"type": "image", "media_type": "image/png", "base64_sha256": digest}
    assert call.request["input"] == [picture, text]
    assert data not in json.dumps(call.request)

    # Without a picture everything stays as it was.
    _ask([ContentText(text="What is 2 + 2?")])
    assert "--input-format" not in _starts(tmp_path)[1]["arguments"]
    assert _starts(tmp_path)[1]["question"] == "What is 2 + 2?"


@pytest.mark.parametrize(
    "part",
    [
        ContentImage(image="https://example.org/picture.png"),
        ContentImage(image="picture.png"),
        ContentImage(image="data:text/html;base64,PGI+"),
        ContentAudio(audio="data:audio/wav;base64,AAAA", format="wav"),
    ],
)
def test_only_a_picture_in_the_question_itself_is_sent(
    program: Any, tmp_path: Path, part: Content
) -> None:
    program(_init(), _reply("ANSWER: 4"))
    with pytest.raises(ClaudeCodeError, match="each picture in the question"):
        _ask([part, ContentText(text="What is it?")])
    assert not (tmp_path / "starts.jsonl").exists()


def test_only_the_first_reply_counts_as_it_ended(program: Any) -> None:
    # Claude Code asks a model to go on when its reply was cut off; the guide does not.
    program(
        _init(),
        _reply("A long", stop="max_tokens"),
        GO_ON,
        _reply("ANSWER: 4"),
        _limits(),
        _result(),
    )
    output, call = _ask()
    assert (reply_text(output), output.stop_reason) == ("A long", "max_tokens")
    assert call.response["replies"] == 2

    refused = "API Error: the safeguards flagged this message"
    program(_init(), _reply(stop="refusal"), _limits(), _result(refused))
    output, _ = _ask()
    assert (reply_text(output), output.stop_reason) == ("", "content_filter")


def test_a_reply_that_broke_off_on_its_way_is_not_the_first(program: Any) -> None:
    program(_init(), _reply("ANSWER: 5", whole=False), _reply("ANSWER: 4"), _limits(), _result())
    assert reply_text(_ask()[0]) == "ANSWER: 4"


@pytest.mark.parametrize(
    ("events", "message"),
    [
        ([_init(claude_code_version="2.1.356"), _reply("ANSWER: 4")], "another version begins"),
        ([_init(tools=["Bash"]), _reply("ANSWER: 4")], "the session had tools"),
        ([_init(mcp_servers=[{"name": "x"}]), _reply("ANSWER: 4")], "the session had tools"),
        ([_init(), _reply("ANSWER: 4", model="claude-sonnet-5-6")], "came from claude-sonnet-5-6"),
        ([_init(), _result("API Error: overloaded")], "API Error: overloaded"),
        ([_init(), _limits(status="rejected"), _result("until Friday")], "limit of the subscr"),
        ([], "ended without a reply"),
    ],
)
def test_a_session_that_is_not_as_stated_gives_no_answer(
    program: Any, events: list[Any], message: str
) -> None:
    program(*events)
    with pytest.raises(ClaudeCodeError, match=message):
        _ask()


@pytest.mark.parametrize(
    ("settings", "arguments", "message"),
    [
        ({"max_tokens": 16000}, {}, "given: max_tokens"),
        ({}, {}, "given: none"),
        ({"max_tokens": 9, "effort": "low", "temperature": 0.0}, {}, "takes no other"),
        ({"max_tokens": 9, "effort": "low"}, {"claude_code_version": ""}, "is missing"),
        ({"max_tokens": 9, "effort": "low"}, {"api_key": "k"}, "no address and no key"),
        ({"max_tokens": 9, "effort": "low"}, {"base_url": "https://a.b"}, "no address and no key"),
    ],
)
def test_settings_that_the_program_would_not_apply_are_refused(
    program: Any, settings: dict[str, Any], arguments: dict[str, Any], message: str
) -> None:
    given = {"claude_code_version": VERSION, **arguments}
    with pytest.raises(ClaudeCodeError, match=message):
        get_model(f"claude-code/{MODEL}", config=GenerateConfig(**settings), memoize=False, **given)


def test_the_program_has_to_be_there_and_gets_one_message(
    program: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program(_init(), _reply("ANSWER: 4"))
    model = get_model(
        f"claude-code/{MODEL}", config=SETTINGS, memoize=False, claude_code_version=VERSION
    )
    messages = [ChatMessageSystem(content="Be brief."), ChatMessageUser(content="What is 2 + 2?")]
    with pytest.raises(ClaudeCodeError, match="one message"):
        anyio.run(lambda: model.api.generate(messages, [], "none", SETTINGS))
    assert not (tmp_path / "starts.jsonl").exists()
    (tmp_path / "temporary" / "empty-folder").mkdir()
    (tmp_path / "temporary" / "empty-folder" / "CLAUDE.md").write_text("x", encoding="utf-8")
    with pytest.raises(ClaudeCodeError, match="is not empty"):
        _ask()
    monkeypatch.setenv(PROGRAM_VARIABLE, str(tmp_path / "absent"))
    with pytest.raises(ClaudeCodeError, match="was not found"):
        _ask()


def test_the_share_of_the_fullest_limit_is_read() -> None:
    def share(event: dict[str, Any]) -> float | None:
        return read_session("not JSON\n" + json.dumps(event)).plan

    assert share(_limits(0.81)) == 0.81
    both = {"five_hour": {"utilization": 0.93}, "seven_day": {"utilization": 0.4}}
    assert share(_limits(0.4, unifiedWindows=both)) == 0.93
    assert share(_limits(None, unifiedWindows={}, status="allowed")) is None
    # A limit that is reached, or charges beyond the subscription, use all of it.
    assert share(_limits(0.4, status="rejected")) == 1.0
    assert share(_limits(0.4, isUsingOverage=True)) == 1.0


REGISTRY = f"""
edition = "demo"

[[model]]
id = "claude-code/{MODEL}"
name = "Claude Opus 5.6 (command line)"
where = "Asked through its command-line program."
cost = "plan"
plan_share = 0.2
connections = 4

[model.generate]
max_tokens = 16000
effort = "medium"

[model.args]
claude_code_version = "{VERSION}"
"""


def test_a_run_stops_at_its_share_of_the_subscription(program: Any, tmp_path: Path) -> None:
    # Every reply of the stand-in uses one more hundredth of the subscription.
    program(_init(), _reply("ANSWER: UNKNOWN"), _limits("SHARE"), _result())
    registry = parse_registry(REGISTRY)
    logs, state = tmp_path / "logs", tmp_path / "state"
    [status] = run_once(registry, logs, state)
    assert status.state == IN_PROGRESS
    assert status.note.startswith(PLAN_USED)
    # At a share of 0.2 nothing new starts; the questions under way are finished.
    assert 20 <= status.answered == status.asked <= 23

    # The logs are found again as the ones of this model, and no question is asked twice.
    [again] = run_once(registry, logs, state)
    assert again.answered == status.answered + again.asked
    parts = read_parts(logs)[0]
    asked = [key for part in parts for key in part.scored]
    assert len(asked) == len(set(asked)) == again.answered
    [model] = collect(logs, labels=registry.labels).models
    assert model.model == f"claude-code/{MODEL}"
    assert model.settings["model_args"] == {"claude_code_version": VERSION}
    log = read_eval_log(next(logs.glob("*.eval")))
    assert str(tmp_path) not in log.model_dump_json()


def test_an_allowance_belongs_to_the_run_under_way() -> None:
    allowance = Allowance(0.5)
    stopper = Stopper(set(), allowance=allowance)

    async def may_start(question: str) -> bool:
        return await stopper.schedule_sample(question, 1) is None

    assert anyio.run(may_start, "a")
    from mostlyright.pacing import plan_used

    plan_used("claude-code/x", 0.9)  # no run is under way: nothing happens
    assert allowance.used == 0.0
    with limits_in_force({}, {}, {"claude-code/x": allowance}):
        plan_used("claude-code/x", 0.5)
    assert not anyio.run(may_start, "b")
    assert stopper.reason == PLAN_USED


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ('cost = "plan"', 'cost = "free"', "is for models asked through Claude Code"),
        (f'id = "claude-code/{MODEL}"', 'id = "a/b"', "is for models asked through Claude Code"),
        ("plan_share = 0.2\n", "", "needs plan_share"),
        ("plan_share = 0.2", "plan_share = 1.2", "at most 1"),
        ("plan_share = 0.2", "plan_share = 0", "must be a number above 0"),
        ("plan_share = 0.2", 'plan_share = 0.2\nkey = "SOME_KEY"', "has no key"),
        ("plan_share = 0.2", "plan_share = 0.2\nbudget_usd = 5", "belong to paid models only"),
    ],
)
def test_the_file_of_models_is_checked(old: str, new: str, message: str) -> None:
    assert REGISTRY.count(old) == 1
    with pytest.raises(RegistryError, match=message):
        parse_registry(REGISTRY.replace(old, new))
    entry = parse_registry(REGISTRY).models[0]
    assert (entry.cost, entry.plan_share, entry.key) == ("plan", 0.2, None)
