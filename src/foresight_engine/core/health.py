"""Readiness: whether the process's dependencies can serve requests (spec 11 ``/health/ready``).

Liveness needs no port: a process that can answer at all is live. Readiness asks each
:class:`DependencyCheck` in turn and is ready only when every one is available. All checks run,
even after a failure, so the report names every dependency that is down.

Assumptions and limitations:

* A check answers yes or no. It must catch the failures it expects (refused connection, timeout,
  bad credentials) and return ``False``; anything else is a programming error and propagates.
* A check must bound its own duration (e.g. a connect timeout). Readiness adds no deadline.
* The report deliberately carries no error detail: it is served unauthenticated, so causes are
  logged by the check instead.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol


class DependencyCheck(Protocol):
    """One dependency that must be reachable for the process to be ready."""

    @property
    def name(self) -> str:
        """Stable, non-secret identifier reported to callers, e.g. ``"database"``."""
        ...

    def is_available(self) -> bool:
        """Probe the dependency now. Never cached; bounded by the check's own timeout."""
        ...


@dataclass(frozen=True)
class DependencyStatus:
    """The outcome of one :class:`DependencyCheck`."""

    name: str
    available: bool


@dataclass(frozen=True)
class ReadinessReport:
    """Every dependency's status, in check order."""

    dependencies: tuple[DependencyStatus, ...]

    @property
    def ready(self) -> bool:
        """True when every dependency is available (vacuously true with none)."""
        return all(status.available for status in self.dependencies)


def assess_readiness(checks: Iterable[DependencyCheck]) -> ReadinessReport:
    """Run every check and collect the results."""
    return ReadinessReport(
        tuple(DependencyStatus(check.name, available=check.is_available()) for check in checks)
    )
