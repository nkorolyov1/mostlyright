"""One working session of a run: ask every model the questions still open.

A session reads the logs that exist and finds, for each model of the
registry, the questions that have no scored answer yet.  It asks them while
the limits of the provider and the spending limit allow, and writes one more
log for each model.  It never asks a question that already has a scored
answer, so a session can be started as often as one likes: when nothing is
open, it does nothing.

The logs are the only memory of a run.  What a session knows about earlier
sessions, it reads from them.

When the file of models switches on the wrong-suggestion test, a model whose
questions all have a scored answer is asked the questions of that test in
the sessions that follow, under the same limits.  A session asks a model one
of the two, never both.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from inspect_ai import Task, task_with
from inspect_ai import eval as run_eval
from inspect_ai.model import GenerateConfig, Model, ModelOutput, ModelUsage, get_model

from .edition import Edition, load_edition
from .pacing import (
    DAY_USED,
    MONEY_USED,
    PLAN_USED,
    Allowance,
    Meter,
    Purse,
    Stopper,
    limits_in_force,
)
from .registry import Entry, Registry
from .report import SUGGESTION_TASK_NAME, Condition, Part, read_parts
from .rules import METHOD_VERSION
from .simulate import stand_in_tokens
from .suggestion import SUGGESTION_VERSION, suggestions
from .tasks import PROMPT_VERSION, knownanswer, knownanswer_suggestion

NOT_STARTED = "not started"
IN_PROGRESS = "in progress"
FINISHED = "finished"
STOPPED = "stopped"

#: How a request is sent, when the registry does not say otherwise: sent again
#: up to six times after a failure, each attempt given fifteen minutes.
SENDING = {"max_retries": 6, "attempt_timeout": 900, "adaptive_connections": False}

#: A session stops asking a model when this many of its questions have failed.
FAIL_AFTER = 5

#: What a note about the wrong-suggestion test begins with.
SUGGESTION_NOTE = "wrong-suggestion test"


@dataclass(slots=True)
class Status:
    """Where the run of one model stands."""

    model: str
    name: str
    state: str
    answered: int
    total: int
    note: str = ""
    asked: int = 0
    #: False for a model that is switched off and has no answer: a page leaves it out.
    listed: bool = True
    #: The wrong-suggestion test, when the file of models switches it on: where it
    #: stands, how many of its questions have a scored answer, and how many were
    #: asked in this session.  It begins when the run above is finished.
    suggestion_state: str = ""
    suggestion_answered: int = 0
    suggestion_total: int = 0
    suggestion_asked: int = 0

    def public(self) -> dict[str, Any]:
        """Return what a page may show: no key names and no messages of providers."""
        return {
            "model": self.model,
            "name": self.name,
            "state": self.state,
            "answered": self.answered,
            "total": self.total,
        }


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")


def condition_of(registry: Registry, edition: Edition) -> Condition:
    """Return the condition under which the registry asks its questions."""
    return Condition(
        edition=edition.name,
        edition_sha256=edition.sha256,
        generator_version=edition.generator_version,
        prompt_version=PROMPT_VERSION,
        method_version=METHOD_VERSION,
        decline_option=registry.decline_option,
    )


def _belongs(part: Part, entry: Entry, condition: Condition, version: str = "") -> bool:
    """Return whether a log is one of the model's, made under the condition.

    ``version`` is the version of the wrong-suggestion test for a log of that
    test, and empty for the other logs.
    """
    return (
        part.model == entry.id
        and part.condition == condition
        and part.settings_key == entry.settings_key
        and part.suggestion_version == version
    )


def _answered(parts: list[Part], entry: Entry, condition: Condition, version: str = "") -> set[str]:
    found: set[str] = set()
    for part in parts:
        if _belongs(part, entry, condition, version):
            found |= part.scored.keys()
    return found


def _fill(purse: Purse, parts: list[Part], entry: Entry) -> None:
    """Put into the purse what every log of the model has cost, whatever its settings."""
    for part in parts:
        if part.model != entry.id:
            continue
        purse.spent += (
            purse.cost_of(part.tokens.get("input_tokens", 0), part.tokens.get("output_tokens", 0))
            if part.cost is None
            else part.cost
        )
        most_input, most_output, most_cost = part.largest
        purse.largest = max(purse.largest, most_cost, purse.cost_of(most_input, most_output))


def _declines(input: list[Any], tools: Any, tool_choice: Any, config: Any) -> ModelOutput:
    """Answer for a simulated model of a file of models: it declines every question.

    Such a model is there to rehearse a run without a key.  It calls nothing,
    and its token counts are stand-ins.
    """
    asked = sum(stand_in_tokens(message.text) for message in input)
    reply = "ANSWER: UNKNOWN"
    output = ModelOutput.from_content("mockllm", reply)
    answered = stand_in_tokens(reply)
    output.usage = ModelUsage(
        input_tokens=asked, output_tokens=answered, total_tokens=asked + answered
    )
    return output


def _model(entry: Entry, environ: Mapping[str, str]) -> Model:
    config = GenerateConfig(**{
        **SENDING,
        **entry.generate,
        "max_connections": entry.connections,
    })
    key = {"api_key": environ[entry.key]} if entry.key else {}
    if entry.simulated:
        key["custom_outputs"] = _declines  # type: ignore[assignment]
    # The check below wants models chosen by the caller of a task: this command is that caller.
    return get_model(  # inspect-evals-lint: ignore[get_model_location] -- the caller chooses here
        entry.id, config=config, memoize=False, **key, **entry.args
    )


def _block_file(state: Path, entry: Entry) -> Path:
    return state / "blocked" / f"{_slug(entry.id)}.txt"


@dataclass(slots=True)
class _Plan:
    entry: Entry
    answered: set[str]
    meter: Meter | None
    purse: Purse | None
    status: Status
    allowance: Allowance | None = None
    stopper: Stopper | None = None
    task: Task | None = None
    #: This session asks the questions of the wrong-suggestion test.
    suggestion: bool = False


def _note(plan: _Plan, note: str, state: str | None = None) -> None:
    """Record a note and a new state for the run that the session is about."""
    status = plan.status
    if plan.suggestion:
        status.note = f"{SUGGESTION_NOTE}: {note}" if note else ""
        if state is not None:
            status.suggestion_state = state
    else:
        status.note = note
        if state is not None:
            status.state = state


def _held(
    entry: Entry,
    blocked: Path,
    environ: Mapping[str, str],
    purse: Purse | None,
    meter: Meter | None,
) -> tuple[str | None, str] | None:
    """Return why a model cannot be asked anything now, with the state that this gives
    its run (None: the state stays), or None when it can be asked."""
    if not entry.enabled:
        return None, "switched off in the file of models"
    if blocked.exists():
        return STOPPED, f"stopped by an earlier session; see {blocked}"
    if entry.key and not environ.get(entry.key):
        return None, f"waiting for a key: {entry.key} is not set"
    if purse is not None and not purse.allows():
        return (
            STOPPED,
            f"{MONEY_USED}: {purse.spent:.2f} of {purse.budget:.2f} US dollars are spent",
        )
    if meter is not None and meter.left_today == 0:
        return None, f"{DAY_USED} ({meter.account()})"
    return None


def _plan(
    registry: Registry,
    parts: tuple[list[Part], list[Part]],
    condition: Condition,
    totals: tuple[int, int],
    state: Path,
    environ: Mapping[str, str],
) -> list[_Plan]:
    """Decide for every model whether this session asks it anything, and why not.

    ``parts`` holds the logs of the guide and those of the wrong-suggestion
    test; ``totals`` the number of questions of each, the second 0 when the
    test is not switched on.
    """
    guide, tested = parts
    total, suggestion_total = totals
    meters: dict[str, Meter] = {}
    plans = []
    for entry in registry.models:
        answered = _answered(guide, entry, condition)
        status = Status(
            model=entry.id,
            name=entry.name,
            state=IN_PROGRESS if answered else NOT_STARTED,
            answered=len(answered),
            total=total,
        )
        meter = purse = None
        if entry.limit is not None:
            if entry.limit not in meters:
                limit = registry.limits[entry.limit]
                meters[entry.limit] = Meter(limit, state / "requests" / f"{_slug(limit.name)}.json")
            meter = meters[entry.limit]
        if entry.price is not None and entry.budget_usd is not None:
            purse = Purse(entry.price, entry.budget_usd)
            # Every log of the model has cost money, those of the test included.
            _fill(purse, guide + tested, entry)
        allowance = Allowance(entry.plan_share) if entry.plan_share is not None else None
        plan = _Plan(entry, answered, meter, purse, status, allowance)
        plans.append(plan)
        if suggestion_total:
            done = _answered(tested, entry, condition, SUGGESTION_VERSION)
            status.suggestion_total = suggestion_total
            status.suggestion_answered = len(done)
            status.suggestion_state = (
                FINISHED if len(done) >= suggestion_total else IN_PROGRESS if done else NOT_STARTED
            )
        if len(answered) >= total:
            status.state = FINISHED
            if status.suggestion_state in ("", FINISHED):
                continue
            plan.suggestion, plan.answered = True, done
        held = _held(entry, _block_file(state, entry), environ, purse, meter)
        if held is None:
            plan.stopper = Stopper(plan.answered, meter, purse, allowance)
            continue
        _note(plan, held[1], held[0])
        if not entry.enabled and not plan.suggestion:
            status.listed = bool(answered)
    return plans


def _tasks(plans: list[_Plan], registry: Registry, environ: Mapping[str, str]) -> list[_Plan]:
    """Make a task for every model that is to be asked; a model that cannot start is noted."""
    ready = []
    for plan in plans:
        if plan.stopper is None:
            continue
        try:
            model = _model(plan.entry, environ)
        except Exception as problem:  # any provider may fail here, each in its own way
            _note(plan, f"could not be started: {type(problem).__name__}: {problem}")
            plan.stopper = None
            continue
        if str(model) != plan.entry.id:
            _note(
                plan,
                f"Inspect knows this model as {str(model)!r}; write that as its id, so that "
                "its logs are found again",
                STOPPED,
            )
            plan.stopper = None
            continue
        made = knownanswer_suggestion if plan.suggestion else knownanswer
        plan.task = task_with(
            made(edition=registry.edition, decline_option=registry.decline_option),
            model=model,
            early_stopping=plan.stopper,
        )
        ready.append(plan)
    return ready


def _after(
    plan: _Plan, log: Any, parts: list[Part], condition: Condition, total: int, state: Path
) -> None:
    """Bring the status of a model up to date after its part of the session.

    ``parts`` and ``total`` are those of the run that the session asked: the
    guide's, or the wrong-suggestion test's.
    """
    entry, status, stopper = plan.entry, plan.status, plan.stopper
    assert stopper is not None
    version = SUGGESTION_VERSION if plan.suggestion else ""
    answered = _answered(parts, entry, condition, version)
    name = Path(str(log.location)).name if log is not None else ""
    mine = [part for part in parts if part.log_file == name] if name else []
    if plan.suggestion:
        status.suggestion_asked = stopper.started
    else:
        status.asked = stopper.started
    if mine and mine[0].scored and not _belongs(mine[0], entry, condition, version):
        # The answers exist, but the next session would not find them and would ask
        # the same questions again.  Stop here until a person has looked at it.
        blocked = _block_file(state, entry)
        blocked.parent.mkdir(parents=True, exist_ok=True)
        blocked.write_text(
            f"The log {name} was written for {entry.id}, but its model, settings or "
            f"condition are not the ones of the file of models:\n"
            f"  log:  model {mine[0].model}, settings {mine[0].settings_key}\n"
            f"  file: model {entry.id}, settings {entry.settings_key}\n"
            "No more questions are put to this model until this file is removed.\n",
            encoding="utf-8",
        )
        _note(plan, f"the new log is not recognised as a log of this model; see {blocked}", STOPPED)
        return
    if plan.suggestion:
        status.suggestion_answered = len(answered)
    else:
        status.answered = len(answered)
    if len(answered) >= total:
        _note(plan, "", FINISHED)
        return
    _note(plan, "", IN_PROGRESS if answered else NOT_STARTED)
    if log is None:
        _note(plan, "this session was interrupted before its log was returned")
    elif log.status != "success":
        message = (log.error.message if log.error else "").strip().splitlines()
        _note(
            plan,
            f"this session ended with status {log.status}"
            + (f": {message[-1][:300]}" if message else ""),
        )
    elif stopper.reason == MONEY_USED and plan.purse is not None:
        _note(
            plan,
            f"{MONEY_USED}: about {plan.purse.spent:.2f} of {plan.purse.budget:.2f} "
            "US dollars are spent",
            STOPPED,
        )
    elif stopper.reason == PLAN_USED and plan.allowance is not None:
        _note(plan, f"{PLAN_USED}: {plan.allowance.used:.0%} is used")
    elif stopper.reason is not None:
        _note(plan, stopper.reason)
    else:
        _note(plan, f"{total - len(answered)} questions have no scored answer yet")


def run_once(
    registry: Registry,
    logs: Path,
    state: Path,
    *,
    environ: Mapping[str, str] | None = None,
    dry_run: bool = False,
    display: str = "none",
) -> list[Status]:
    """Hold one session and return where every model stands afterwards.

    Args:
        registry: the models, their limits and the edition.
        logs: the folder of logs; it is read first, and one log for each model
            that is asked is added to it.
        state: a folder for the count of today's requests.
        environ: where the keys are looked up; the environment of the process
            when left out.
        dry_run: decide what would be done, and call no model.
        display: how Inspect shows its progress.
    """
    environ = os.environ if environ is None else environ
    edition = load_edition(registry.edition)
    condition = condition_of(registry, edition)
    totals = (len(edition.questions), len(suggestions(edition)) if registry.suggestion_test else 0)
    parts = read_parts(logs)[0] if logs.is_dir() else []
    tested = read_parts(logs, SUGGESTION_TASK_NAME)[0] if logs.is_dir() else []
    plans = _plan(registry, (parts, tested), condition, totals, state, environ)
    if dry_run:
        for plan in plans:
            if plan.stopper is not None:
                left = plan.meter.left_today if plan.meter else None
                open_now = (totals[1] if plan.suggestion else totals[0]) - len(plan.answered)
                _note(
                    plan,
                    f"would ask up to {open_now if left is None else min(open_now, left)} "
                    f"of {open_now} open questions",
                )
        return [plan.status for plan in plans]
    ready = _tasks(plans, registry, environ)
    if ready:
        logs.mkdir(parents=True, exist_ok=True)
        meters = {plan.entry.id: plan.meter for plan in ready if plan.meter is not None}
        purses = {plan.entry.id: plan.purse for plan in ready if plan.purse is not None}
        allowances = {plan.entry.id: plan.allowance for plan in ready if plan.allowance}
        with limits_in_force(meters, purses, allowances):
            written = run_eval(
                [plan.task for plan in ready],
                model=None,
                log_dir=str(logs),
                max_tasks=len(ready),
                max_samples=max(plan.entry.connections for plan in ready),
                fail_on_error=FAIL_AFTER,
                log_buffer=1,
                display=display,  # type: ignore[arg-type]
            )
        parts = read_parts(logs)[0]
        tested = read_parts(logs, SUGGESTION_TASK_NAME)[0]
        # A model takes part in a session once.  An interrupted session can
        # return fewer logs than it had tasks, so the logs are found by model.
        by_model = {str(log.eval.model): log for log in written}
        for plan in ready:
            log = by_model.get(plan.entry.id)
            if plan.suggestion:
                _after(plan, log, tested, condition, totals[1], state)
            else:
                _after(plan, log, parts, condition, totals[0], state)
    return [plan.status for plan in plans]


def write_status(statuses: list[Status], path: Path) -> None:
    """Write where every model stands, for the person who runs the service."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([asdict(status) for status in statuses], indent=2) + "\n", encoding="utf-8"
    )
