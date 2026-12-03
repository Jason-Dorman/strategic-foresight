"""Repository ports for the evidence layer, implemented in :mod:`foresight_engine.persistence`.

Each port is small and stores one kind of record. Writes take part in the caller's
transaction: committing it is the caller's decision (central ingestion, through the
unit-of-work ports in ``evidence.transactions``).

Observation and evidence versions are append-only. The ports have no update or delete, and
the database refuses both even to code that bypasses these ports.

Point-in-time retrieval is a separate, read-only port, :class:`PointInTimeObservations`, with
one method per mode so that replay is never reached by accident (spec 10.3).

Quarantine records are append-only too. Sources and cursors are mutable operational state:
source changes are audited by the registry, and cursors move by compare-and-set.
"""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from foresight_engine.core.timestamps import UtcDateTime
from foresight_engine.evidence.cursors import CursorAdvance
from foresight_engine.evidence.point_in_time import AsOfObservations
from foresight_engine.evidence.quarantine import QuarantinedItem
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

    def lock_by_key(self, key: str) -> Source | None:
        """Like :meth:`find_by_key`, but holds the source unchanged until the caller's
        transaction ends: a concurrent :meth:`replace` waits for it (a shared row lock)."""
        ...

    def replace(self, source: Source) -> None:
        """Overwrite the registered source with the same id and key with ``source``.

        The caller audits the change (spec 10.2: source changes are audited).

        Raises:
            LookupError: no source with this id and key is registered. A key never changes.
        """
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
        query: never use it to build forecast inputs. Use :class:`PointInTimeObservations`.
        """
        ...


class PointInTimeObservations(Protocol):
    """As-of views of a series: what was eligible at a cutoff (spec 5.3, 10.3).

    Both methods select the latest eligible version of each period before looking at its
    status, so tombstones suppress older versions, and they leave withdrawn periods out. The
    rules are in :mod:`foresight_engine.evidence.point_in_time`. An unknown series gives an
    empty result, the same as a series with nothing eligible yet.
    """

    def live(self, series_id: UUID, cutoff: UtcDateTime) -> AsOfObservations:
        """The series as a live forecast at ``cutoff`` may see it. Tagged ``live``."""
        ...

    def historical_replay(self, series_id: UUID, cutoff: UtcDateTime) -> AsOfObservations:
        """The series reconstructed for a replay at ``cutoff``. Tagged ``historical_replay``.

        Admits verified archival versions ingested after ``cutoff``. Never use the result for
        live forecasts or live metrics.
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


class CursorRepository(Protocol):
    """Sync positions, one per (source, stream)."""

    def position(self, source_id: UUID, stream: str) -> str | None:
        """The stream's stored position, or ``None`` if it has never been synced."""
        ...

    def advance(self, advance: CursorAdvance) -> None:
        """Move the cursor from ``advance.expected`` to ``advance.position``.

        Raises:
            CursorMovedError: the stored position is not ``advance.expected``. Nothing is
                written; the caller must roll back its transaction.
        """
        ...


class QuarantineRepository(Protocol):
    """Append-only store of items ingestion refused."""

    def add(self, item: QuarantinedItem) -> None:
        """Record a refused item.

        Raises:
            DuplicateRecordError: the same id, or the same refusal (source, reference, reason
                and raw content hash, a missing hash counting as equal), is already recorded.
                Nothing is written, and the caller's transaction remains usable.
        """
        ...

    def for_source(self, source_id: UUID) -> Sequence[QuarantinedItem]:
        """Every refusal recorded for a source, oldest first (ties broken by id)."""
        ...
