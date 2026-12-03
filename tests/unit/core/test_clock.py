"""Clock, monotonic-clock and sleeper ports: deterministic and system implementations."""

from datetime import UTC, datetime, timedelta

import pytest

from foresight_engine.core.clock import (
    Clock,
    FixedClock,
    ManualMonotonicClock,
    ManualSleeper,
    MonotonicClock,
    Sleeper,
)
from foresight_engine.core.system import SystemClock, SystemMonotonicClock, SystemSleeper
from foresight_engine.core.timestamps import NaiveDatetimeError, as_utc

START = as_utc(datetime(2026, 12, 1, 12, 0, tzinfo=UTC))


def test_fixed_clock_returns_its_instant() -> None:
    clock = FixedClock(START)

    assert clock.now() == START
    assert clock.now() == START


def test_fixed_clock_advances() -> None:
    clock = FixedClock(START)

    clock.advance(timedelta(hours=2))

    assert clock.now() == datetime(2026, 12, 1, 14, 0, tzinfo=UTC)


def test_fixed_clock_can_be_set() -> None:
    clock = FixedClock(START)
    later = as_utc(datetime(2027, 1, 1, tzinfo=UTC))

    clock.set(later)

    assert clock.now() == later


def test_fixed_clock_rejects_naive_start() -> None:
    with pytest.raises(NaiveDatetimeError):
        FixedClock(datetime(2026, 12, 1))  # type: ignore[arg-type]  # noqa: DTZ001


def test_fixed_clock_rejects_moving_backwards() -> None:
    clock = FixedClock(START)

    with pytest.raises(ValueError, match="backwards"):
        clock.advance(timedelta(seconds=-1))


def test_manual_monotonic_clock_starts_at_zero_and_advances() -> None:
    clock = ManualMonotonicClock()

    clock.advance(1.5)
    clock.advance(0.5)

    assert clock.seconds() == 2.0


def test_manual_monotonic_clock_rejects_moving_backwards() -> None:
    clock = ManualMonotonicClock()

    with pytest.raises(ValueError, match="backwards"):
        clock.advance(-0.1)


def test_system_clock_returns_utc() -> None:
    assert SystemClock().now().tzinfo is UTC


def test_system_monotonic_clock_never_goes_backwards() -> None:
    clock = SystemMonotonicClock()

    first = clock.seconds()
    second = clock.seconds()

    assert second >= first


def test_implementations_satisfy_the_ports() -> None:
    clocks: list[Clock] = [FixedClock(START), SystemClock()]
    timers: list[MonotonicClock] = [ManualMonotonicClock(), SystemMonotonicClock()]

    assert all(c.now().tzinfo is UTC for c in clocks)
    assert all(t.seconds() >= 0 for t in timers)


def test_manual_sleeper_advances_its_clock_and_records_each_pause() -> None:
    clock = ManualMonotonicClock(start=5.0)
    sleeper = ManualSleeper(clock)

    sleeper.sleep(1.5)
    sleeper.sleep(0.0)

    assert clock.seconds() == 6.5
    assert sleeper.pauses == [1.5, 0.0]


@pytest.mark.parametrize("sleeper", [ManualSleeper(ManualMonotonicClock()), SystemSleeper()])
def test_sleepers_refuse_a_negative_duration(sleeper: Sleeper) -> None:
    with pytest.raises(ValueError, match="negative"):
        sleeper.sleep(-0.001)


def test_system_sleeper_returns_after_a_zero_pause() -> None:
    SystemSleeper().sleep(0)
