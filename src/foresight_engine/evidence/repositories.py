"""Repository ports for the evidence layer, implemented in :mod:`foresight_engine.persistence`.

Each port is small and stores one kind of record. Writes take part in the caller's
transaction: committing it is the caller's decision (central ingestion from S05).

Observation and evidence versions are append-only. The ports have no update or delete, and
the database refuses both even to code that bypasses these ports.

Point-in-time retrieval (as-of queries with a cutoff and mode) is added in S04.
"""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from foresight_engine.evidence.records import (
    EvidenceVersion,
    ObservationPeriod,
    ObservationVersion,
    Series,
    Source,
)


class SourceRepository(Protocol):
    """The source registry."""

    def add(self, source: Source) -> None:
        """Register ``source``.

        Raises:
            DuplicateRecordError: a source with the same id or key is already registered.
        """
        ...

    def find_by_key(self, key: str) -> Source | None:
        """The source registered under ``key``, if any."""
        ...


class SeriesRepository(Protocol):
    """Configured time series."""

    def add(self, series: Series) -> None:
        """Register ``series``.

        Raises:
            DuplicateRecordError: the same id, or the same upstream key for the same source,
                is already registered.
        """
        ...

    def find(self, source_id: UUID, upstream_key: str) -> Series | None:
        """The series a source identifies by ``upstream_key``, if registered."""
        ...


class ObservationRepository(Protocol):
    """Append-only store of observation versions."""

    def append(self, observation: ObservationVersion) -> None:
        """Store a new observation version.

        Raises:
            DuplicateRecordError: the same id, or the same version of the same (series,
                period), is already stored. Nothing is written, and the caller's transaction
                remains usable.
        """
        ...

    def versions(self, series_id: UUID, period: ObservationPeriod) -> Sequence[ObservationVersion]:
        """Every stored version for one series and period, in ascending version order.

        This is the full history, regardless of availability. It is not a point-in-time
        query: never use it to build forecast inputs (S04 adds those).
        """
        ...


class EvidenceRepository(Protocol):
    """Append-only store of evidence versions."""

    def append(self, evidence: EvidenceVersion) -> None:
        """Store a new evidence version.

        Raises:
            DuplicateRecordError: the same id, or the same version of the same (source,
                upstream id), is already stored. Nothing is written, and the caller's
                transaction remains usable.
        """
        ...

    def versions(self, source_id: UUID, upstream_id: str) -> Sequence[EvidenceVersion]:
        """Every stored version of one upstream item, in ascending version order.

        The full history, regardless of availability; not a point-in-time query.
        """
        ...
