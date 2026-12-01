"""Random-source port.

Randomness (retry jitter, later Monte Carlo simulation) comes from an injected, seeded
:class:`RandomSource` so every run can be reproduced from its seed (spec 8.4). The
implementation lives in :mod:`foresight_engine.core.system`.
"""

from typing import Protocol


class RandomSource(Protocol):
    """Seeded source of pseudo-random numbers. Not for security purposes."""

    def random(self) -> float:
        """Return a float in the half-open interval [0.0, 1.0)."""
        ...

    def uniform(self, low: float, high: float) -> float:
        """Return a float in the closed interval [low, high]. Requires ``low <= high``."""
        ...
