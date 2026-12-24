"""Asking a model through Claude Code, the command-line program of its maker.

A subscription to Claude includes Claude Code, and the program can be given
one prompt, with pictures if there are any, and print one reply.  This provider
starts it once for every question, as ``claude-code/<model>``.  Each start is a
session of its own: it has no tools, reads none of the settings, instruction
files or memory of the person at the computer, and knows nothing of any other
question.

This is not the programming interface of the maker, and the guide says so
beside the model.  Three differences matter:

- Claude Code adds two short texts of its own to every question, which cannot
  be switched off: a sentence that the model is a Claude agent, and a note with
  the folder, the operating system, the name of the model and the date, that it
  has no tools, and rules for handling downloaded files.  Another version may add
  other texts, so the version is one of the settings of a run, and a session of
  another version is refused.
- When a reply is cut off, Claude Code asks the model to go on.  No other model
  of the guide gets a second request, so only the first reply is used, as it ended.
- A subscription limits what its holder may use, all of it together.  After every
  reply Claude Code says how much of that is used; a run stops asking at the
  share that the file of models sets (see `mostlyright.pacing`).

The program signs in by itself, as the person at the computer.  This module
never reads that sign-in, hands on no key from the environment, and puts
nothing about the account into a log.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import anyio
from inspect_ai.model import (
    ChatCompletionChoice,
    ChatMessage,
    ChatMessageAssistant,
    ChatMessageUser,
    ContentImage,
    ContentText,
    GenerateConfig,
    ModelAPI,
    ModelCall,
    ModelOutput,
    ModelUsage,
    modelapi,
)
from inspect_ai.tool import ToolChoice, ToolInfo

from .pacing import plan_used
from .registry import PLAN_PREFIX
from .report import OPERATIONAL_SETTINGS

#: An environment variable that names the program, when it is not `claude` on the path.
PROGRAM_VARIABLE = "MOSTLYRIGHT_CLAUDE_CODE"

#: The settings that Claude Code can be given; both have to be written down.
SETTINGS = ("max_tokens", "effort")

#: What the program is told besides the question.
ARGUMENTS = (
    "-p",
    *("--tools", ""),
    *("--system-prompt", ""),
    *("--setting-sources", ""),
    "--strict-mcp-config",
    "--disable-slash-commands",
    "--restricted",
    "--no-session-persistence",
    *("--output-format", "stream-json"),
    "--include-partial-messages",
    "--verbose",
)

#: What it is told in addition when the question has a picture: the question then comes
#: as a message in JSON, not as a text.
WITH_PICTURE = ("--input-format", "stream-json")

#: A picture as a data address: its kind and its content.
_PICTURE = re.compile(r"data:(image/[a-z]+);base64,([A-Za-z0-9+/=]+)")

#: The variables that the program gets from the environment: no key is among them.
_HANDED_ON = ("HOME", "PATH", "USER", "LANG")
_SWITCHES = {
    "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",  # no instruction files
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",  # no memory of other sessions
    "CLAUDE_CODE_DISABLE_REFUSAL_FALLBACK": "1",  # no other model steps in
    "CLAUDE_CODE_DISABLE_NONSTREAMING_FALLBACK": "1",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "DISABLE_AUTOUPDATER": "1",  # the version stays the one of the run
}

_STOP_REASONS = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "max_tokens",
    "model_context_window_exceeded": "model_length",
    "refusal": "content_filter",
}


class ClaudeCodeError(Exception):
    """Claude Code gave no reply, or not under the conditions that the guide states."""


@dataclass(slots=True)
class Reply:
    """One reply of a model, as the program passed it on."""

    model: str
    usage: dict[str, Any]
    #: The parts of text, by their place in the reply.
    parts: dict[int, str] = field(default_factory=dict)
    stop_reason: str = ""
    #: False for a reply that broke off on its way and was asked for again.
    complete: bool = False


@dataclass(slots=True)
class Session:
    """What the program reported about one session."""

    version: str = ""
    tools: list[Any] = field(default_factory=list)
    servers: list[Any] = field(default_factory=list)
    replies: list[Reply] = field(default_factory=list)
    #: How much of the fullest limit of the subscription is used, from 0 to 1.
    plan: float | None = None
    error: str = ""


def _share(limits: dict[str, Any]) -> float | None:
    """Return how much of the fullest limit of the subscription is used, when it is said."""
    if limits.get("status") == "rejected" or limits.get("isUsingOverage"):
        return 1.0
    windows = (limits.get("unifiedWindows") or {}).values()
    shares = [limits.get("utilization"), *(window.get("utilization") for window in windows)]
    return max((float(share) for share in shares if isinstance(share, int | float)), default=None)


def _read_reply(event: dict[str, Any], replies: list[Reply]) -> None:
    """Take over one event of the stream in which the model's replies arrive."""
    kind = event.get("type")
    if kind == "message_start":
        message = event["message"]
        replies.append(Reply(model=message["model"], usage=dict(message.get("usage") or {})))
    elif not replies:
        return
    elif kind == "content_block_start" and event["content_block"]["type"] == "text":
        replies[-1].parts[event["index"]] = event["content_block"]["text"]
    elif kind == "content_block_delta" and event["delta"]["type"] == "text_delta":
        replies[-1].parts[event["index"]] += event["delta"]["text"]
    elif kind == "message_delta":
        replies[-1].stop_reason = event["delta"].get("stop_reason") or ""
        replies[-1].usage.update(event.get("usage") or {})
    elif kind == "message_stop":
        replies[-1].complete = True


def read_session(output: str) -> Session:
    """Read what the program printed: one JSON object on every line."""
    session = Session()
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "stream_event":
            _read_reply(event["event"], session.replies)
        elif kind == "system" and event.get("subtype") == "init":
            session.version = str(event.get("claude_code_version", ""))
            session.tools = event.get("tools") or []
            session.servers = event.get("mcp_servers") or []
        elif kind == "rate_limit_event":
            session.plan = _share(event.get("rate_limit_info") or {})
        elif kind == "result" and event.get("is_error"):
            session.error = str(event.get("result") or event.get("subtype") or "")
    return session


def _question(message: ChatMessageUser) -> tuple[tuple[str, ...], str, Any]:
    """Return how a question is handed to the program.

    That is what the program is told besides, what it reads, and what the log
    keeps of that: a picture is named there by its digest, because the log
    holds the picture itself in the question.
    """
    if isinstance(message.content, str) or all(
        isinstance(part, ContentText) for part in message.content
    ):
        return (), message.text, message.text
    sent: list[dict[str, Any]] = []
    kept: list[dict[str, Any]] = []
    for part in message.content:
        if isinstance(part, ContentText):
            sent.append({"type": "text", "text": part.text})
            kept.append(sent[-1])
            continue
        picture = _PICTURE.fullmatch(part.image) if isinstance(part, ContentImage) else None
        if picture is None:
            raise ClaudeCodeError(
                "a question holds text and pictures, each picture in the question"
            )
        kind, data = picture.groups()
        source = {"type": "base64", "media_type": kind, "data": data}
        sent.append({"type": "image", "source": source})
        digest = hashlib.sha256(data.encode("ascii")).hexdigest()
        kept.append({"type": "image", "media_type": kind, "base64_sha256": digest})
    line = json.dumps({"type": "user", "message": {"role": "user", "content": sent}})
    return WITH_PICTURE, line + "\n", kept


def _empty_folder() -> Path:
    """Return the empty folder in which every session starts.

    Claude Code names it to the model, so it is the same for every question.
    """
    folder = Path(tempfile.gettempdir()) / "empty-folder"
    folder.mkdir(exist_ok=True)
    if any(folder.iterdir()):
        raise ClaudeCodeError(f"{folder} is not empty; every session starts in an empty folder")
    return folder


def _usage(reply: Reply) -> ModelUsage:
    usage = reply.usage
    new, written, read, answered = (
        int(usage.get(name) or 0)
        for name in (
            "input_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
            "output_tokens",
        )
    )
    thinking = (usage.get("output_tokens_details") or {}).get("thinking_tokens")
    return ModelUsage(
        # Every session begins anew: what the program marks for its cache was read in full.
        input_tokens=new + written,
        input_tokens_cache_read=read,
        output_tokens=answered,
        total_tokens=new + written + read + answered,
        reasoning_tokens=thinking,
    )


@modelapi(name=PLAN_PREFIX.rstrip("/"))
class ClaudeCode(ModelAPI):
    """A model of Anthropic, asked through Claude Code, in a new session for every question."""

    def __init__(
        self,
        model_name: str,
        base_url: str | None = None,
        api_key: str | None = None,
        config: GenerateConfig | None = None,
        claude_code_version: str | None = None,
    ) -> None:
        """Find the program, and refuse settings that it would not apply."""
        config = config or GenerateConfig()
        super().__init__(model_name, base_url, api_key, [], config)
        if not claude_code_version:
            raise ClaudeCodeError("claude_code_version is missing: the version of Claude Code")
        if base_url or api_key:
            raise ClaudeCodeError("Claude Code takes no address and no key: it signs in by itself")
        self.version = claude_code_version
        program = shutil.which(os.environ.get(PROGRAM_VARIABLE) or "claude")
        if program is None:
            raise ClaudeCodeError("the program claude was not found")
        self.program = program
        self._settings(config)

    def _settings(self, config: GenerateConfig) -> tuple[int, str]:
        given = set(config.model_dump(exclude_none=True)) - OPERATIONAL_SETTINGS
        if given != set(SETTINGS):
            raise ClaudeCodeError(
                f"Claude Code needs the settings {' and '.join(SETTINGS)} and takes no other; "
                f"given: {', '.join(sorted(given)) or 'none'}"
            )
        assert config.max_tokens is not None
        return config.max_tokens, str(config.effort)

    def should_retry(self, ex: BaseException) -> bool:
        """Leave it to a later session to ask again: the program has tried by itself."""
        return False

    def _reply(self, session: Session) -> Reply:
        """Return the first reply, once the session was what the guide says it is."""
        if session.version and session.version != self.version:
            raise ClaudeCodeError(
                f"this is Claude Code {session.version}, and the file of models names "
                f"{self.version}; another version begins a new run"
            )
        if session.tools or session.servers:
            raise ClaudeCodeError("the session had tools, and the guide says that it has none")
        reply = next((reply for reply in session.replies if reply.complete), None)
        if reply is None:
            raise ClaudeCodeError(
                "a limit of the subscription is reached"
                if session.plan is not None and session.plan >= 1
                else session.error or "the session ended without a reply"
            )
        if reply.model != self.model_name:
            raise ClaudeCodeError(f"the reply came from {reply.model}, not from {self.model_name}")
        return reply

    async def generate(
        self,
        input: list[ChatMessage],
        tools: list[ToolInfo],
        tool_choice: ToolChoice,
        config: GenerateConfig,
    ) -> tuple[ModelOutput, ModelCall]:
        """Ask one question in a session of its own and return the model's first reply."""
        if tools or len(input) != 1 or not isinstance(input[0], ChatMessageUser):
            raise ClaudeCodeError("a session takes one message of a user, and no tools")
        more, question, kept = _question(input[0])
        max_tokens, effort = self._settings(config)
        arguments = [*ARGUMENTS, *more, "--model", self.model_name, "--effort", effort]
        switches = {**_SWITCHES, "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(max_tokens)}
        handed_on = {name: os.environ[name] for name in _HANDED_ON if name in os.environ}
        finished = await anyio.run_process(
            [self.program, *arguments],
            input=question.encode(),
            cwd=_empty_folder(),
            env={**handed_on, **switches},
            check=False,
        )
        session = read_session(finished.stdout.decode("utf-8", errors="replace"))
        if session.plan is not None:
            plan_used(f"{PLAN_PREFIX}{self.model_name}", session.plan)
        reply = self._reply(session)
        text = [ContentText(text=reply.parts[place]) for place in sorted(reply.parts)]
        output = ModelOutput(
            model=reply.model,
            choices=[
                ChatCompletionChoice(
                    message=ChatMessageAssistant(
                        content=list(text), model=reply.model, source="generate"
                    ),
                    stop_reason=_STOP_REASONS.get(reply.stop_reason, "unknown"),  # type: ignore[arg-type]
                )
            ],
            usage=_usage(reply),
        )
        # What is recorded says how the question was asked, and nothing about the account.
        call = ModelCall.create(
            request={
                "program": f"Claude Code {session.version or self.version}",
                "arguments": arguments,
                "environment": switches,
                "input": kept,
            },
            response={
                "model": reply.model,
                "stop_reason": reply.stop_reason,
                "usage": reply.usage,
                "replies": len(session.replies),
            },
        )
        return output, call
