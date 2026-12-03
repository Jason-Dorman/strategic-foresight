"""Per-source request spacing (spec 5.2 "rate limit"; ``sources.rate_limit_per_minute``)."""

from foresight_engine.core.clock import MonotonicClock, Sleeper

_SECONDS_PER_MINUTE = 60.0


class RequestSpacing:
    """Spaces request starts evenly: at most ``per_minute`` in any minute, with no bursts.

    The first request goes at once; each later one waits until ``60 / per_minute`` seconds
    after the previous start. Redirects count as requests. One instance per source; not
    thread-safe (a source's syncs run one at a time).
    """

    def __init__(self, per_minute: int, clock: MonotonicClock, sleeper: Sleeper) -> None:
        if per_minute < 1:
            raise ValueError("per_minute must be at least 1")
        self._interval = _SECONDS_PER_MINUTE / per_minute
        self._clock = clock
        self._sleeper = sleeper
        self._next_start: float | None = None

    def acquire(self) -> None:
        """Wait, if needed, until the next request may start."""
        now = self._clock.seconds()
        if self._next_start is not None and now < self._next_start:
            self._sleeper.sleep(self._next_start - now)
            now = self._next_start
        self._next_start = now + self._interval
