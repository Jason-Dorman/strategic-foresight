"""Per-source request spacing on a manual monotonic clock."""

import pytest

from foresight_engine.core.clock import ManualMonotonicClock, ManualSleeper
from foresight_engine.evidence.adapters.http.rate_limit import RequestSpacing


def _spacing(per_minute: int) -> tuple[RequestSpacing, ManualMonotonicClock, ManualSleeper]:
    clock = ManualMonotonicClock(start=100.0)
    sleeper = ManualSleeper(clock)
    return RequestSpacing(per_minute, clock, sleeper), clock, sleeper


def test_the_first_request_goes_at_once_and_later_ones_are_spaced_evenly() -> None:
    spacing, clock, sleeper = _spacing(per_minute=120)

    for _ in range(3):
        spacing.acquire()

    assert sleeper.pauses == [0.5, 0.5]
    assert clock.seconds() == 101.0


def test_time_already_passed_counts_towards_the_spacing() -> None:
    spacing, clock, sleeper = _spacing(per_minute=60)

    spacing.acquire()
    clock.advance(0.75)
    spacing.acquire()
    clock.advance(5.0)
    spacing.acquire()

    assert sleeper.pauses == [0.25]


def test_no_more_than_the_limit_start_in_any_minute() -> None:
    spacing, clock, _ = _spacing(per_minute=10)
    starts = []
    for _ in range(25):
        spacing.acquire()
        starts.append(clock.seconds())

    assert all(sum(1 for start in starts if first <= start < first + 60) <= 10 for first in starts)


def test_a_limit_below_one_per_minute_is_refused() -> None:
    clock = ManualMonotonicClock()
    with pytest.raises(ValueError, match="at least 1"):
        RequestSpacing(0, clock, ManualSleeper(clock))
