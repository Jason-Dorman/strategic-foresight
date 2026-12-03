"""Unit-of-work ports: one database transaction, with the repositories that write in it.

A service opens a transaction with ``begin()``, writes through the repositories it exposes and
calls ``commit()``. Leaving the ``with`` block without committing, normally or by an exception,
rolls everything back. The implementation is ``persistence.transactions``.

Each service sees only the repositories it needs (interface segregation); one implementation
satisfies all of these protocols.
"""

from contextlib import AbstractContextManager
from typing import Protocol

from foresight_engine.core.audit import AuditLog
from foresight_engine.evidence.repositories import (
    CursorRepository,
    EvidenceRepository,
    ObservationRepository,
    QuarantineRepository,
    SeriesRepository,
    SourceRepository,
)


class RegistryTransaction(Protocol):
    """What registering sources writes: the source registry and the audit trail."""

    @property
    def sources(self) -> SourceRepository: ...
    @property
    def audit(self) -> AuditLog: ...

    def commit(self) -> None:
        """Make every write in this transaction durable."""
        ...


class RegistryTransactions(Protocol):
    def begin(self) -> AbstractContextManager[RegistryTransaction]:
        """Open a transaction; it rolls back unless committed."""
        ...


class IngestionTransaction(Protocol):
    """What central ingestion reads and writes in one transaction."""

    @property
    def sources(self) -> SourceRepository: ...
    @property
    def series(self) -> SeriesRepository: ...
    @property
    def observations(self) -> ObservationRepository: ...
    @property
    def evidence(self) -> EvidenceRepository: ...
    @property
    def cursors(self) -> CursorRepository: ...
    @property
    def quarantine(self) -> QuarantineRepository: ...
    @property
    def audit(self) -> AuditLog: ...

    def commit(self) -> None:
        """Make every write in this transaction durable."""
        ...


class IngestionTransactions(Protocol):
    def begin(self) -> AbstractContextManager[IngestionTransaction]:
        """Open a transaction; it rolls back unless committed."""
        ...
