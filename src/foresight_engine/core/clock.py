"""Clock ports and their deterministic implementations.

Domain code never reads the system clock (ruff bans it). It receives a :class:`Clock` for
wall-clock UTC instants (audit timestamps, cutoffs) and a :class:`MonotonicClock` for measuring
elapsed time (timeouts, backoff, durations), which must not jump when the wall clock is adjusted,
and a :class:`Sleeper` for waiting (rate limits, retry backoff). System implementations live in
:mod:`foresight_engine.core.system`.
"""

from datetime import timedelta
from typing import Protocol

from foresight_engine.core.timestamps import UtcDateTime, as_utc


class Clock(Protocol):
    """Source of the current wall-clock instant."""

    def now(self) -> UtcDateTime:
        """Return the current instant in UTC."""
        ...


class MonotonicClock(Protocol):
    """Source of monotonically non-decreasing time for measuring durations."""

    def seconds(self) -> float:
        """Seconds since an arbitrary fixed origin. Only differences are meaningful."""
        ...


class Sleeper(Protocol):
    """Blocks the caller for a duration measured on a :class:`MonotonicClock`."""

    def sleep(self, seconds: float) -> None:
        """Wait ``seconds`` (non-negative) before returning."""
        ...


class FixedClock:
    """A :class:`Clock` that stands still until moved. For tests and point-in-time replay."""

    def __init__(self, start: UtcDateTime) -> None:
        self._now = as_utc(start)

    def now(self) -> UtcDateTime:
        return self._now

    def set(self, moment: UtcDateTime) -> None:
        """Jump to ``moment``, which may be earlier (e.g. replaying a different cutoff)."""
        self._now = as_utc(moment)

    def advance(self, delta: timedelta) -> None:
        """Move forward by ``delta``. Use :meth:`set` for a deliberate jump backwards."""
        if delta < timedelta(0):
            raise ValueError("advance() cannot move the clock backwards; use set()")
        self._now = UtcDateTime(self._now + delta)


class ManualMonotonicClock:
    """A :class:`MonotonicClock` advanced explicitly. For deterministic timing tests."""

    def __init__(self, start: float = 0.0) -> None:
        self._seconds = start

    def seconds(self) -> float:
        return self._seconds

    def advance(self, seconds: float) -> None:
        """Move forward by ``seconds``; monotonic time never goes backwards."""
        if seconds < 0:
            raise ValueError("a monotonic clock cannot move backwards")
        self._seconds += seconds


class ManualSleeper:
    """A :class:`Sleeper` that advances a :class:`ManualMonotonicClock` instead of waiting.

    Records every requested pause, so tests can assert on rate limiting and backoff.
    """

    def __init__(self, clock: ManualMonotonicClock) -> None:
        self._clock = clock
        self.pauses: list[float] = []

    def sleep(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("cannot sleep for a negative duration")
        self.pauses.append(seconds)
        self._clock.advance(seconds)
