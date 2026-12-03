"""System implementations of the core clock, sleep, ID and randomness ports.

This is the only module permitted to call the clock, randomness and UUID APIs that ruff bans
everywhere else (``per-file-ignores`` in pyproject.toml). Entrypoints construct these and inject
them; domain code depends only on the ports.
"""

import random
import time
import uuid
from datetime import UTC, datetime

from foresight_engine.core.timestamps import UtcDateTime, as_utc


class SystemClock:
    """:class:`~foresight_engine.core.clock.Clock` reading the operating-system wall clock."""

    def now(self) -> UtcDateTime:
        return as_utc(datetime.now(tz=UTC))


class SystemMonotonicClock:
    """:class:`~foresight_engine.core.clock.MonotonicClock` backed by ``time.monotonic``."""

    def seconds(self) -> float:
        return time.monotonic()


class SystemSleeper:
    """:class:`~foresight_engine.core.clock.Sleeper` backed by ``time.sleep``."""

    def sleep(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("cannot sleep for a negative duration")
        time.sleep(seconds)


class RandomUuidGenerator:
    """:class:`~foresight_engine.core.ids.IdGenerator` producing random UUIDv4 identifiers."""

    def new_id(self) -> uuid.UUID:
        return uuid.uuid4()


class SeededRandomSource:
    """:class:`~foresight_engine.core.randomness.RandomSource` reproducible from its seed.

    Uses a private ``random.Random`` instance, never the global one. Not cryptographically
    secure; never use it for tokens or secrets.
    """

    def __init__(self, seed: int) -> None:
        self._rng = random.Random(seed)  # noqa: S311 - reproducible simulation/jitter, not security

    def random(self) -> float:
        return self._rng.random()

    def uniform(self, low: float, high: float) -> float:
        if low > high:
            raise ValueError(f"low ({low}) must not exceed high ({high})")
        # Floating-point rounding can land a hair outside the bounds; clamp to honour the contract.
        return min(max(self._rng.uniform(low, high), low), high)
