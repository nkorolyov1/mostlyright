"""Keeping a run inside the limits of a provider and inside a spending limit.

Four small pieces work together:

- a `Meter` counts the requests of one limit, spaces them out within a
  minute and never lets more through in a day than the limit allows;
- a `Purse` adds up what the calls of one paid model have cost;
- an `Allowance` holds how much of a subscription is used, for a model that
  is asked through a program which its holder has signed in to;
- a `Stopper` is asked before every question whether it may still start.
  When the day's requests, the money or the share of the subscription are
  used up, it lets the questions that were already started finish and skips
  the rest, so that the run ends in good order and continues another day.

Inspect calls the meter before every request, also before a request that is
sent again after a failure, because providers count those as well.  One
request in ten of a day is kept for those: questions start only while the
other nine tenths last, so that a session ends the same day it began.
"""

from __future__ import annotations

import contextlib
import json
import os
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime, timedelta
from datetime import time as clock_time
from pathlib import Path
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

import anyio
from inspect_ai.hooks import BeforeModelGenerate, Hooks, ModelUsageData, hooks
from inspect_ai.util import EarlyStop

from .registry import Limit

if TYPE_CHECKING:
    from inspect_ai.dataset import Sample
    from inspect_ai.log import EvalSpec
    from inspect_ai.scorer import SampleScore

ANSWERED = "answered in an earlier part of the run"
WITHDRAWN = "withdrawn: the question is not asked any more"
DAY_USED = "today's requests for new questions are used up"
MONEY_USED = "the spending limit of the model is reached"
PLAN_USED = "the subscription is used up to the share set for the run"
MANAGER = "mostlyright_limits"

#: Of the requests of a day, one in this many is kept for sending again.
SPARE = 10


class Meter:
    """The requests of one limit: how many today, and when the next may go."""

    def __init__(
        self,
        limit: Limit,
        path: Path | None = None,
        *,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = anyio.sleep,
    ) -> None:
        """Start counting; a count of the same day is read from the file at path."""
        self.limit = limit
        self._path = path
        self._clock = clock
        self._sleep = sleep
        self._zone = ZoneInfo(limit.day)
        self._day = self._today()
        self._count = self._stored()
        self._reserved = 0
        self._last: float | None = None
        self._lock: anyio.Lock | None = None

    def _today(self) -> str:
        return datetime.fromtimestamp(self._clock(), self._zone).date().isoformat()

    def _stored(self) -> int:
        if self._path is None:
            return 0
        try:
            saved = json.loads(self._path.read_text(encoding="utf-8"))
            return int(saved["count"]) if saved["day"] == self._day else 0
        except (OSError, ValueError, KeyError, TypeError):
            return 0

    def _save(self) -> None:
        if self._path is None:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fresh = self._path.with_name(self._path.name + ".new")
        fresh.write_text(json.dumps({"day": self._day, "count": self._count}), encoding="utf-8")
        os.replace(fresh, self._path)

    def _roll(self) -> None:
        today = self._today()
        if today != self._day:
            self._day, self._count, self._reserved = today, 0, 0

    def _seconds_to_next_day(self) -> float:
        now = datetime.fromtimestamp(self._clock(), self._zone)
        midnight = datetime.combine(now.date() + timedelta(days=1), clock_time.min, self._zone)
        return midnight.timestamp() - self._clock()

    @property
    def used_today(self) -> int:
        """Return the number of requests sent today."""
        self._roll()
        return self._count

    @property
    def spare(self) -> int:
        """Return how many of the day's requests are kept for requests sent again."""
        return 0 if self.limit.per_day is None else self.limit.per_day // SPARE

    @property
    def left_today(self) -> int | None:
        """Return how many questions may still start today; None when no day limit is set."""
        if self.limit.per_day is None:
            return None
        self._roll()
        return max(0, self.limit.per_day - self.spare - self._count - self._reserved)

    def account(self) -> str:
        """Return today's count in words, for the person who runs the service."""
        text = f"{self.used_today} of {self.limit.per_day} sent"
        return f"{text}, {self.spare} kept for sending again" if self.spare else text

    def reserve(self) -> bool:
        """Set one of today's requests aside for a question that is about to start."""
        left = self.left_today
        if left is not None and left <= 0:
            return False
        self._reserved += 1
        return True

    async def before_request(self) -> None:
        """Wait until the next request may be sent, and count it.

        Requests are let through one at a time.  When the day's count is full,
        this waits for the next day: the limit is never passed, whatever the
        caller does.
        """
        if self._lock is None:
            self._lock = anyio.Lock()
        async with self._lock:
            while True:
                self._roll()
                wait = 0.0
                if self.limit.per_day is not None and self._count >= self.limit.per_day:
                    wait = self._seconds_to_next_day() + 1.0
                elif self.limit.per_minute and self._last is not None:
                    wait = self._last + 60.0 / self.limit.per_minute - self._clock()
                if wait <= 0:
                    break
                await self._sleep(wait)
            self._count += 1
            self._reserved = max(0, self._reserved - 1)
            self._last = self._clock()
            self._save()


class Purse:
    """What the calls of one paid model have cost, against the limit set for it."""

    def __init__(self, price: tuple[float, float], budget: float, spent: float = 0.0) -> None:
        """Start from what earlier parts of the run have cost."""
        self.price = price
        self.budget = budget
        self.spent = spent
        #: The cost of the dearest reply so far, and the questions that were
        #: started and whose cost is not known yet.
        self.largest = 0.0
        self.pending = 0

    def cost_of(self, input_tokens: int, output_tokens: int) -> float:
        """Return the price of a number of tokens, in US dollars."""
        return (input_tokens * self.price[0] + output_tokens * self.price[1]) / 1_000_000

    def add(self, input_tokens: int, output_tokens: int, reported: float | None = None) -> None:
        """Add one reply: the cost that the provider reported, or the price of its tokens."""
        cost = self.cost_of(input_tokens, output_tokens) if reported is None else reported
        self.spent += cost
        self.largest = max(self.largest, cost)
        self.pending = max(0, self.pending - 1)

    def allows(self) -> bool:
        """Return whether one more question may start.

        Room is kept for that question and for those under way, each counted
        at the cost of the dearest reply so far.  The limit is therefore kept
        as long as no reply costs more than every reply before it.
        """
        room = self.largest * (self.pending + 1)
        return self.spent < self.budget and self.spent + room <= self.budget

    def start(self) -> None:
        """Note that a question was started whose cost is not known yet."""
        self.pending += 1


class Allowance:
    """How much of a subscription is used, against the share at which a run stops.

    A subscription limits what its holder uses in some hours and in a week, all of
    it together.  The share is the one of the fullest limit, as the program that asks
    the model reported it last; it counts the other work of the holder as well.
    """

    def __init__(self, share: float) -> None:
        """Start before the first report, when nothing is known yet."""
        self.share = share
        self.used = 0.0

    def allows(self) -> bool:
        """Return whether one more question may start."""
        return self.used < self.share


class Stopper:
    """Decides, before every question of one model, whether it may start."""

    def __init__(
        self,
        answered: set[str],
        meter: Meter | None = None,
        purse: Purse | None = None,
        allowance: Allowance | None = None,
        *,
        withdrawn: frozenset[str] = frozenset(),
    ) -> None:
        """Skip the answered and the withdrawn questions; stop at the limits of the other three."""
        self.answered = answered
        self.withdrawn = withdrawn
        self.meter = meter
        self.purse = purse
        self.allowance = allowance
        self.started = 0
        self.in_flight = 0
        self.reason: str | None = None

    async def start_task(self, task: EvalSpec, samples: list[Sample], epochs: int) -> str:
        """Return the name under which the skipped questions are recorded."""
        return MANAGER

    async def schedule_sample(self, id: str | int, epoch: int) -> EarlyStop | None:
        """Return None when the question may start, and why not otherwise."""
        if str(id) in self.withdrawn:
            return EarlyStop(id=id, epoch=epoch, reason=WITHDRAWN)
        if str(id) in self.answered:
            return EarlyStop(id=id, epoch=epoch, reason=ANSWERED)
        if self.reason is None:
            if self.purse is not None and not self.purse.allows():
                self.reason = MONEY_USED
            elif self.allowance is not None and not self.allowance.allows():
                self.reason = PLAN_USED
            elif self.meter is not None and not self.meter.reserve():
                self.reason = DAY_USED
        if self.reason is not None:
            return EarlyStop(id=id, epoch=epoch, reason=self.reason)
        self.started += 1
        self.in_flight += 1
        if self.purse is not None:
            self.purse.start()
        return None

    async def complete_sample(
        self, id: str | int, epoch: int, scores: dict[str, SampleScore]
    ) -> None:
        """Note that a question is no longer under way."""
        self.in_flight = max(0, self.in_flight - 1)

    async def complete_task(
        self,
    ) -> dict[str, Any]:
        """Return what is recorded in the log about this part of the run."""
        return {"started": self.started, "stopped": self.reason or ""}


_METERS: dict[str, Meter] = {}
_PURSES: dict[str, Purse] = {}
_ALLOWANCES: dict[str, Allowance] = {}


@contextlib.contextmanager
def limits_in_force(
    meters: Mapping[str, Meter],
    purses: Mapping[str, Purse],
    allowances: Mapping[str, Allowance] | None = None,
) -> Any:
    """Apply the limits, each by the name of its model, while a run is under way."""
    _METERS.update(meters)
    _PURSES.update(purses)
    _ALLOWANCES.update(allowances or {})
    try:
        yield
    finally:
        _METERS.clear()
        _PURSES.clear()
        _ALLOWANCES.clear()


def plan_used(model: str, share: float) -> None:
    """Take over how much of a subscription is used, as reported after a reply of a model."""
    allowance = _ALLOWANCES.get(model)
    if allowance is not None:
        allowance.used = share


@hooks(
    name="mostlyright_limits",
    description="Keeps the requests and the spending of a run inside the limits set for it.",
)
class LimitsHook(Hooks):
    """Connects Inspect to the meters and purses of the run that is under way."""

    def enabled(self) -> bool:
        """Do nothing unless a run has put limits in force."""
        return bool(_METERS or _PURSES)

    async def on_before_model_generate(self, data: BeforeModelGenerate) -> None:
        """Wait for the meter of the model before every request."""
        meter = _METERS.get(data.model_name)
        if meter is not None:
            await meter.before_request()

    async def on_model_usage(self, data: ModelUsageData) -> None:
        """Add the cost of a reply to the purse of the model."""
        purse = _PURSES.get(data.model_name)
        if purse is not None:
            purse.add(data.usage.input_tokens, data.usage.output_tokens, data.usage.total_cost)
