"""One working session of a run: ask every model the questions still open.

A session reads the logs that exist and finds, for each model of the
registry, the questions that have no scored answer yet.  It asks them while
the limits of the provider and the spending limit allow, and writes one more
log for each model.  It never asks a question that already has a scored
answer, so a session can be started as often as one likes: when nothing is
open, it does nothing.

The logs are the only memory of a run.  What a session knows about earlier
sessions, it reads from them.

The file of models can name an edition of harder questions and switch on further
tests: the wrong-suggestion test, and the picture test and the graph test for the
models that can be sent a picture.  It can also name a second edition of the
questions of the guide.  A model whose questions all have a scored answer is asked
these in the sessions that follow, one set after the other, in this order and under
the same limits.  A session asks a model the questions of one set, never more.

The file can also name batches of questions that readers sent in (see `readers`).
They are few and their senders wait, so every batch is asked in a pass of its own at
the start of a session, before the pass that is described above.  A question that
was withdrawn is not asked any more, and neither it nor an answer to it counts.

The file can also name courses that were sent in (see `courses`).  The sender of a
course waits as well, so every course has a pass of its own after the batches: a
model is asked its exercises, and in the sessions after that each of them a second
time with a student's wrong answer.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from inspect_ai import Task, task_with
from inspect_ai import eval as run_eval
from inspect_ai.model import GenerateConfig, Model, ModelOutput, ModelUsage, get_model

from .courses import Course, load_courses
from .edition import (
    Edition,
    load_edition,
    load_geometry_edition,
    load_harder_edition,
    load_second_edition,
    load_statistics_edition,
    load_units_edition,
)
from .graphs import GRAPH_VERSION, GRAPHS_ASKED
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
from .pictures import ASKED, PICTURE_VERSION
from .readers import Batch, load_batches
from .registry import Entry, Registry
from .report import (
    GRAPH_TASK_NAME,
    PICTURE_TASK_NAME,
    SUGGESTION_TASK_NAME,
    TASK_NAME,
    Condition,
    Part,
    read_parts,
)
from .rules import METHOD_VERSION
from .simulate import stand_in_tokens
from .suggestion import suggestion_version, suggestions
from .tasks import (
    PROMPT_VERSION,
    mostlyright,
    mostlyright_graphs,
    mostlyright_pictures,
    mostlyright_suggestion,
)

NOT_STARTED = "not started"
IN_PROGRESS = "in progress"
FINISHED = "finished"
STOPPED = "stopped"

#: How a request is sent, when the registry does not say otherwise: sent again
#: up to six times after a failure, each attempt given fifteen minutes.
SENDING = {"max_retries": 6, "attempt_timeout": 900, "adaptive_connections": False}

#: A session stops asking a model when this many of its questions have failed.
FAIL_AFTER = 5

#: The names of what comes after the questions of the guide, in a status and in a note.
HARDER_QUESTIONS = "harder questions"
SUGGESTION_TEST = "wrong-suggestion test"
PICTURE_TEST = "picture test"
GRAPH_TEST = "graph test"
UNIT_QUESTIONS = "physics and chemistry"
GEOMETRY_QUESTIONS = "geometry"
STATISTICS_QUESTIONS = "probability and statistics"
SECOND_EDITION = "second edition"


@dataclass(frozen=True, slots=True)
class Questions:
    """What a session can ask: the questions of the guide, or a set that comes after them."""

    #: The name of the set; empty for the questions of the guide.
    name: str
    #: The task that asks them, by its name in the logs, and what makes the task.
    task: str
    make: Callable[..., Task]
    #: The edition that the task is given, and the condition that its logs record.
    edition: str
    condition: Condition
    #: How many questions there are to answer; withdrawn ones do not count.
    total: int
    #: The version of a further test; empty for the questions of an edition.
    version: str = ""
    #: The questions come with pictures, so only some models can be asked.
    pictures: bool = False
    #: The ids of the questions that were withdrawn, which only a batch and a course can have.
    withdrawn: frozenset[str] = frozenset()

    @property
    def edition_name(self) -> str:
        """Return the name of the edition, also when the task is given a file."""
        return self.condition.edition


def _batch(registry: Registry, batch: Batch) -> Questions:
    """Return a batch of readers' questions, which are asked as those of the guide are."""
    found = batch.edition
    condition = condition_of(registry, found)
    withdrawn = batch.withdrawn
    total = len(found.questions) - len(withdrawn)
    return Questions(
        "", TASK_NAME, mostlyright, batch.source, condition, total, withdrawn=withdrawn
    )


def _course(registry: Registry, course: Course) -> list[Questions]:
    """Return the exercises of a course, then the same exercises with a student's answer."""
    found = course.edition
    condition = condition_of(registry, found)
    withdrawn = course.withdrawn_ids
    second = sum(question.id not in withdrawn for question, _ in suggestions(found))
    return [
        Questions(
            "",
            TASK_NAME,
            mostlyright,
            course.source,
            condition,
            len(found.questions) - len(withdrawn),
            withdrawn=withdrawn,
        ),
        Questions(
            SUGGESTION_TEST,
            SUGGESTION_TASK_NAME,
            mostlyright_suggestion,
            course.source,
            condition,
            second,
            version=suggestion_version(found),
            withdrawn=withdrawn,
        ),
    ]


def _question_sets(registry: Registry, edition: Edition) -> list[Questions]:
    """Return the questions of the guide, the harder ones, those of the tests switched on, those
    of physics and chemistry, those of geometry, those of probability and statistics, then the
    second edition."""
    name, condition = registry.edition, condition_of(registry, edition)
    found = [Questions("", TASK_NAME, mostlyright, name, condition, len(edition.questions))]
    if registry.harder_edition is not None:
        harder = load_harder_edition(registry.harder_edition)
        found.append(
            Questions(
                HARDER_QUESTIONS,
                TASK_NAME,
                mostlyright,
                registry.harder_edition,
                condition_of(registry, harder),
                len(harder.questions),
            )
        )
    if registry.suggestion_test:
        found.append(
            Questions(
                SUGGESTION_TEST,
                SUGGESTION_TASK_NAME,
                mostlyright_suggestion,
                name,
                condition,
                len(suggestions(edition)),
                version=suggestion_version(edition),
            )
        )
    if registry.picture_test:
        found.append(
            Questions(
                PICTURE_TEST,
                PICTURE_TASK_NAME,
                mostlyright_pictures,
                name,
                condition,
                sum(ASKED.values()),
                version=PICTURE_VERSION,
                pictures=True,
            )
        )
    if registry.graph_test:
        found.append(
            Questions(
                GRAPH_TEST,
                GRAPH_TASK_NAME,
                mostlyright_graphs,
                name,
                condition,
                sum(GRAPHS_ASKED.values()),
                version=GRAPH_VERSION,
                pictures=True,
            )
        )
    if registry.units_edition is not None:
        units = load_units_edition(registry.units_edition)
        found.append(
            Questions(
                UNIT_QUESTIONS,
                TASK_NAME,
                mostlyright,
                registry.units_edition,
                condition_of(registry, units),
                len(units.questions),
            )
        )
    if registry.geometry_edition is not None:
        geometry = load_geometry_edition(registry.geometry_edition)
        found.append(
            Questions(
                GEOMETRY_QUESTIONS,
                TASK_NAME,
                mostlyright,
                registry.geometry_edition,
                condition_of(registry, geometry),
                len(geometry.questions),
            )
        )
    if registry.statistics_edition is not None:
        statistics = load_statistics_edition(registry.statistics_edition)
        found.append(
            Questions(
                STATISTICS_QUESTIONS,
                TASK_NAME,
                mostlyright,
                registry.statistics_edition,
                condition_of(registry, statistics),
                len(statistics.questions),
            )
        )
    if registry.second_edition is not None:
        second = load_second_edition(registry.second_edition, edition)
        found.append(
            Questions(
                SECOND_EDITION,
                TASK_NAME,
                mostlyright,
                registry.second_edition,
                condition_of(registry, second),
                len(second.questions),
            )
        )
    return found


@dataclass(slots=True)
class Progress:
    """How far a model is with a set that comes after the questions of the guide."""

    state: str
    answered: int
    total: int
    #: How many of its questions were asked in this session.
    asked: int = 0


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
    #: The harder questions, the further tests and the second edition that the model takes,
    #: by name, in the order in which they are asked.  They begin when the run above is
    #: finished.  The batches of readers' questions stand before them, and then the
    #: courses that were sent in, each with its wrong-suggestion test; they are asked
    #: first, whatever the state of the run.
    tests: dict[str, Progress] = field(default_factory=dict)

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


def _belongs(part: Part, entry: Entry, questions: Questions) -> bool:
    """Return whether a log is one in which the model was asked these questions."""
    return (
        part.model == entry.id
        and part.condition == questions.condition
        and part.settings_key == entry.settings_key
        and part.test_version == questions.version
    )


#: The logs of a folder, by the name of the task that made them.
Logs = Mapping[str, list[Part]]


def _answered(logs: Logs, entry: Entry, questions: Questions) -> set[str]:
    """Return which of these questions, without the withdrawn, the model has a scored answer to."""
    found: set[str] = set()
    for part in logs[questions.task]:
        if _belongs(part, entry, questions):
            found |= part.scored.keys()
    return found - questions.withdrawn


def _read_logs(folder: Path) -> Logs:
    """Read the logs of the guide, with those of every other edition, and of every test."""
    tasks = (TASK_NAME, SUGGESTION_TASK_NAME, PICTURE_TASK_NAME, GRAPH_TASK_NAME)
    return {task: read_parts(folder, task)[0] if folder.is_dir() else [] for task in tasks}


def _fill(purse: Purse, logs: Logs, entry: Entry) -> None:
    """Put into the purse what every log of the model has cost, whatever its settings."""
    for part in (part for parts in logs.values() for part in parts):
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
    #: What this session is about for the model: the guide, or a set that comes after it.
    questions: Questions
    allowance: Allowance | None = None
    stopper: Stopper | None = None
    task: Task | None = None

    @property
    def progress(self) -> Status | Progress:
        """Return the record of how far the model is with these questions."""
        return self.status.tests[self.questions.name] if self.questions.name else self.status


def _note(plan: _Plan, note: str, state: str | None = None) -> None:
    """Record a note and a new state for the run that the session is about."""
    name = plan.questions.name
    plan.status.note = f"{name}: {note}" if name and note else note
    if state is not None:
        plan.progress.state = state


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


def _state(answered: int, total: int) -> str:
    return FINISHED if answered >= total else IN_PROGRESS if answered else NOT_STARTED


def _plan(
    registry: Registry,
    sets: list[Questions],
    logs: Logs,
    state: Path,
    environ: Mapping[str, str],
) -> list[_Plan]:
    """Decide for every model whether this session asks it anything, and why not.

    ``sets`` holds the questions of the guide, then the sets that come after them.
    """
    guide, *tests = sets
    meters: dict[str, Meter] = {}
    plans = []
    for entry in registry.models:
        answered = _answered(logs, entry, guide)
        status = Status(
            model=entry.id,
            name=entry.name,
            state=_state(len(answered), guide.total),
            answered=len(answered),
            total=guide.total,
        )
        meter = purse = None
        if entry.limit is not None:
            if entry.limit not in meters:
                limit = registry.limits[entry.limit]
                meters[entry.limit] = Meter(limit, state / "requests" / f"{_slug(limit.name)}.json")
            meter = meters[entry.limit]
        if entry.price is not None and entry.budget_usd is not None:
            purse = Purse(entry.price, entry.budget_usd)
            # Every log of the model has cost money, whatever was asked in it.
            _fill(purse, logs, entry)
        allowance = Allowance(entry.plan_share) if entry.plan_share is not None else None
        plan = _Plan(entry, answered, meter, purse, status, guide, allowance)
        plans.append(plan)
        for test in tests:
            if test.pictures and not entry.pictures:
                continue
            done = _answered(logs, entry, test)
            status.tests[test.name] = Progress(_state(len(done), test.total), len(done), test.total)
            if plan.progress.state == FINISHED:
                # Everything before this set is answered: the session is about it.
                plan.questions, plan.answered = test, done
        if plan.progress.state == FINISHED:
            continue
        held = _held(entry, _block_file(state, entry), environ, purse, meter)
        if held is None:
            plan.stopper = Stopper(
                plan.answered, meter, purse, allowance, withdrawn=plan.questions.withdrawn
            )
            continue
        _note(plan, held[1], held[0])
        if not entry.enabled and plan.questions is guide:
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
        plan.task = task_with(
            plan.questions.make(
                edition=plan.questions.edition, decline_option=registry.decline_option
            ),
            model=model,
            early_stopping=plan.stopper,
        )
        ready.append(plan)
    return ready


def _after(plan: _Plan, log: Any, logs: Logs, state: Path) -> None:
    """Bring the status of a model up to date after its part of the session."""
    entry, stopper, total = plan.entry, plan.stopper, plan.questions.total
    assert stopper is not None
    parts, answered = logs[plan.questions.task], _answered(logs, entry, plan.questions)
    name = Path(str(log.location)).name if log is not None else ""
    mine = [part for part in parts if part.log_file == name] if name else []
    plan.progress.asked = stopper.started
    if mine and mine[0].scored and not _belongs(mine[0], entry, plan.questions):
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
    plan.progress.answered = len(answered)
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


@dataclass(slots=True)
class _Session:
    """What the passes of one session share."""

    registry: Registry
    logs: Path
    state: Path
    environ: Mapping[str, str]
    dry_run: bool
    display: str
    #: The logs as they are now: read again after each pass that asked something.
    known: Logs
    #: The share of a subscription that is used, by model, as the last pass left it.
    used: dict[str, float] = field(default_factory=dict)
    #: In a dry run: how many requests the earlier passes would have sent, by model.
    planned: dict[str, int] = field(default_factory=dict)
    #: A pass was interrupted: nothing more is asked in this session.
    interrupted: bool = False


def _would_ask(plan: _Plan, session: _Session) -> None:
    """Note what a pass would ask of a model; nothing is asked in a dry run."""
    before = session.planned.get(plan.entry.id, 0)
    left = max(0, plan.meter.left_today - before) if plan.meter else None
    open_now = plan.questions.total - len(plan.answered)
    asked = open_now if left is None else min(open_now, left)
    session.planned[plan.entry.id] = before + asked
    _note(plan, f"would ask up to {asked} of {open_now} open questions")


def _go_on(plans: list[_Plan], session: _Session) -> None:
    """Take over what the earlier passes of the session left behind."""
    for plan in plans:
        if plan.stopper is None:
            continue
        if session.interrupted:
            _note(plan, "not asked: the session was interrupted")
            plan.stopper = None
        elif plan.allowance is not None and plan.entry.id in session.used:
            plan.allowance.used = session.used[plan.entry.id]
            if not plan.allowance.allows():
                _note(plan, f"{PLAN_USED}: {plan.allowance.used:.0%} is used")
                plan.stopper = None


def _pass(session: _Session, sets: list[Questions]) -> list[Status]:
    """Ask every model the questions of one of these sets; return where the models stand."""
    registry, state, environ = session.registry, session.state, session.environ
    plans = _plan(registry, sets, session.known, state, environ)
    if session.dry_run:
        for plan in plans:
            if plan.stopper is not None:
                _would_ask(plan, session)
        return [plan.status for plan in plans]
    _go_on(plans, session)
    ready = _tasks(plans, registry, environ)
    if ready:
        session.logs.mkdir(parents=True, exist_ok=True)
        meters = {plan.entry.id: plan.meter for plan in ready if plan.meter is not None}
        purses = {plan.entry.id: plan.purse for plan in ready if plan.purse is not None}
        allowances = {plan.entry.id: plan.allowance for plan in ready if plan.allowance}
        with limits_in_force(meters, purses, allowances):
            written = run_eval(
                [plan.task for plan in ready],
                model=None,
                log_dir=str(session.logs),
                max_tasks=len(ready),
                max_samples=max(plan.entry.connections for plan in ready),
                fail_on_error=FAIL_AFTER,
                log_buffer=1,
                display=session.display,  # type: ignore[arg-type]
            )
        session.known = _read_logs(session.logs)
        # A model takes part in a pass once.  An interrupted session can
        # return fewer logs than it had tasks, so the logs are found by model.
        by_model = {str(log.eval.model): log for log in written}
        for plan in ready:
            log = by_model.get(plan.entry.id)
            _after(plan, log, session.known, state)
            if log is None or log.status == "cancelled":
                session.interrupted = True
            if plan.allowance is not None:
                session.used[plan.entry.id] = plan.allowance.used
    return [plan.status for plan in plans]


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
    sets = _question_sets(registry, load_edition(registry.edition))
    batches = [_batch(registry, batch) for batch in load_batches(registry.readers)]
    courses = [_course(registry, course) for course in load_courses(registry.courses)]
    session = _Session(registry, logs, state, environ, dry_run, display, _read_logs(logs))
    # Each batch of readers' questions has a pass of its own, so that no session is spent
    # on a few questions, and none of them can keep a model from the questions of the guide.
    passes = [_pass(session, [batch]) for batch in batches]
    # So has each course: a model that has not finished the questions of the guide is
    # asked its exercises all the same.
    taken = [_pass(session, course) for course in courses]
    statuses = _pass(session, sets)
    for (plain, _), held in zip(reversed(courses), reversed(taken), strict=True):
        name = plain.edition_name
        for status, found in zip(statuses, held, strict=True):
            second = {f"{name}: {test}": progress for test, progress in found.tests.items()}
            progress = Progress(found.state, found.answered, found.total, found.asked)
            status.tests = {name: progress, **second, **status.tests}
            if found.note and found.note not in status.note.split("; "):
                note = f"{name}: {found.note}"
                status.note = f"{note}; {status.note}" if status.note else note
    for batch, held in zip(reversed(batches), reversed(passes), strict=True):
        for status, found in zip(statuses, held, strict=True):
            progress = Progress(found.state, found.answered, found.total, found.asked)
            status.tests = {batch.edition_name: progress, **status.tests}
            # What holds a model back is said once, not again for every pass.
            if found.note and found.note not in status.note.split("; "):
                note = f"{batch.edition_name}: {found.note}"
                status.note = f"{note}; {status.note}" if status.note else note
    return statuses


def write_status(statuses: list[Status], path: Path) -> None:
    """Write where every model stands, for the person who runs the service."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([asdict(status) for status in statuses], indent=2) + "\n", encoding="utf-8"
    )
