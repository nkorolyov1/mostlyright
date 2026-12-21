"""Limits: requests in a minute and in a day, and money."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import anyio

from knownanswer.pacing import ANSWERED, DAY_USED, MONEY_USED, Meter, Purse, Stopper
from knownanswer.registry import Limit


class Clock:
    """A clock that moves only when someone sleeps."""

    def __init__(self, start: datetime) -> None:
        self.now = start.timestamp()
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def _meter(limit: Limit, clock: Clock, path: Path | None = None) -> Meter:
    return Meter(limit, path, clock=clock, sleep=clock.sleep)


def test_requests_are_spaced_within_a_minute() -> None:
    clock = Clock(datetime(2026, 12, 19, 10, 0, tzinfo=UTC))
    meter = _meter(Limit("a", per_minute=20), clock)

    async def three() -> None:
        await meter.before_request()
        await meter.before_request()
        clock.now += 10
        await meter.before_request()

    anyio.run(three)
    # 20 a minute is one every 3 seconds; after a pause of 10 seconds nothing is waited.
    assert clock.slept == [3.0]
    assert meter.used_today == 3
    assert meter.left_today is None


def test_a_day_limit_is_never_passed() -> None:
    clock = Clock(datetime(2026, 12, 19, 23, 0, tzinfo=UTC))
    meter = _meter(Limit("a", per_day=3), clock)

    async def four() -> None:
        for _ in range(4):
            await meter.before_request()

    anyio.run(four)
    # The fourth request waited for midnight and is the first of the next day.
    assert clock.slept == [3601.0]
    assert meter.used_today == 1
    assert meter.left_today == 2


def test_the_day_begins_at_midnight_of_the_named_zone() -> None:
    # 07:30 UTC on 19 December is 23:30 on the 18th in Los Angeles.
    clock = Clock(datetime(2026, 12, 19, 7, 30, tzinfo=UTC))
    meter = _meter(Limit("a", per_day=1, day="America/Los_Angeles"), clock)

    async def two() -> None:
        await meter.before_request()
        await meter.before_request()

    anyio.run(two)
    assert clock.slept == [1801.0]


def test_questions_reserve_their_requests() -> None:
    clock = Clock(datetime(2026, 12, 19, 10, 0, tzinfo=UTC))
    meter = _meter(Limit("a", per_day=3), clock)
    assert [meter.reserve(), meter.reserve(), meter.reserve(), meter.reserve()] == [
        True,
        True,
        True,
        False,
    ]
    assert meter.left_today == 0
    anyio.run(meter.before_request)
    # A request that was reserved does not use a second place.
    assert meter.used_today == 1
    assert meter.left_today == 0
    assert not meter.reserve()


def test_one_request_in_ten_is_kept_for_sending_again() -> None:
    clock = Clock(datetime(2026, 12, 19, 10, 0, tzinfo=UTC))
    meter = _meter(Limit("a", per_day=20), clock)
    assert (meter.spare, meter.left_today) == (2, 18)
    assert sum(meter.reserve() for _ in range(25)) == 18

    async def twenty() -> None:
        for _ in range(20):
            await meter.before_request()

    # The 18 questions and two requests that are sent again all go out today.
    anyio.run(twenty)
    assert clock.slept == []
    assert meter.account() == "20 of 20 sent, 2 kept for sending again"
    assert _meter(Limit("b", per_day=3), clock).account() == "0 of 3 sent"


def test_the_count_of_a_day_is_kept_in_a_file(tmp_path: Path) -> None:
    path = tmp_path / "requests" / "a.json"
    clock = Clock(datetime(2026, 12, 19, 10, 0, tzinfo=UTC))
    limit = Limit("a", per_day=5)
    first = _meter(limit, clock, path)
    anyio.run(first.before_request)
    anyio.run(first.before_request)
    assert json.loads(path.read_text(encoding="utf-8")) == {"day": "2026-12-19", "count": 2}
    assert _meter(limit, clock, path).left_today == 3
    later = Clock(datetime(2026, 12, 20, 0, 5, tzinfo=UTC))
    assert _meter(limit, later, path).left_today == 5
    path.write_text("not json", encoding="utf-8")
    assert _meter(limit, clock, path).left_today == 5


def test_a_meter_rolls_over_at_midnight() -> None:
    clock = Clock(datetime(2026, 12, 19, 23, 59, tzinfo=UTC))
    meter = _meter(Limit("a", per_day=2), clock)
    assert meter.reserve()
    assert meter.reserve()
    assert meter.left_today == 0
    clock.now += 120
    assert meter.left_today == 2


def test_a_purse_adds_up() -> None:
    purse = Purse((2.0, 10.0), budget=1.0, spent=0.25)
    assert purse.cost_of(1_000_000, 0) == 2.0
    assert purse.cost_of(500, 1000) == 0.011
    purse.add(500, 1000)
    assert abs(purse.spent - 0.261) < 1e-12
    purse.add(500, 1000, reported=0.5)
    assert abs(purse.spent - 0.761) < 1e-12
    assert purse.largest == 0.5
    # 0.761 spent and 0.5 for the dearest reply so far: no room for one more.
    assert not purse.allows()
    assert Purse((2.0, 10.0), budget=1.0).allows()
    assert not Purse((2.0, 10.0), budget=1.0, spent=1.0).allows()
    # Room is kept for the questions that are under way.
    busy = Purse((2.0, 10.0), budget=1.0, spent=0.3)
    busy.largest = 0.3
    assert busy.allows()
    busy.start()
    assert busy.allows()
    busy.start()
    assert not busy.allows()
    busy.add(0, 0, reported=0.3)
    assert (busy.pending, busy.allows()) == (1, False)


def test_a_stopper_skips_answered_questions_and_stops_at_a_limit() -> None:
    clock = Clock(datetime(2026, 12, 19, 10, 0, tzinfo=UTC))
    meter = _meter(Limit("a", per_day=2), clock)
    stopper = Stopper({"q1"}, meter)

    async def ask() -> list[str | None]:
        found = []
        for name in ("q1", "q2", "q3", "q4", "q5"):
            stop = await stopper.schedule_sample(name, 1)
            found.append(None if stop is None else stop.reason)
        return found

    assert anyio.run(ask) == [ANSWERED, None, None, DAY_USED, DAY_USED]
    assert (stopper.started, stopper.in_flight, stopper.reason) == (2, 2, DAY_USED)
    anyio.run(stopper.complete_sample, "q2", 1, {})
    assert stopper.in_flight == 1
    assert anyio.run(stopper.complete_task) == {"started": 2, "stopped": DAY_USED}
    assert anyio.run(stopper.start_task, None, [], 1) == "knownanswer_limits"


def test_a_stopper_stops_when_the_money_is_spent() -> None:
    purse = Purse((1.0, 1.0), budget=0.01)
    stopper = Stopper(set(), purse=purse)
    assert anyio.run(stopper.schedule_sample, "q1", 1) is None
    purse.add(4000, 4000)
    stop = anyio.run(stopper.schedule_sample, "q2", 1)
    assert stop is not None
    assert stop.reason == MONEY_USED
