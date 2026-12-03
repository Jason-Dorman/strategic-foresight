"""SQL unit of work: implements the ``RegistryTransactions`` and ``IngestionTransactions`` ports.

Each transaction is one SQLAlchemy ``Session`` with every repository bound to it. Leaving the
``with`` block closes the session, which rolls back anything not committed, including after an
exception. The session factory is injected: entrypoints pass a ``sessionmaker`` bound to the
engine, and integration tests a factory that joins their rolled-back test transaction.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session

from foresight_engine.persistence.repositories.audit import SqlAuditLog
from foresight_engine.persistence.repositories.cursors import SqlCursorRepository
from foresight_engine.persistence.repositories.evidence import SqlEvidenceRepository
from foresight_engine.persistence.repositories.observations import SqlObservationRepository
from foresight_engine.persistence.repositories.quarantine import SqlQuarantineRepository
from foresight_engine.persistence.repositories.series import SqlSeriesRepository
from foresight_engine.persistence.repositories.sources import SqlSourceRepository


class SqlTransaction:
    """One open transaction and the repositories that write in it."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self.sources = SqlSourceRepository(session)
        self.series = SqlSeriesRepository(session)
        self.observations = SqlObservationRepository(session)
        self.evidence = SqlEvidenceRepository(session)
        self.cursors = SqlCursorRepository(session)
        self.quarantine = SqlQuarantineRepository(session)
        self.audit = SqlAuditLog(session)

    def commit(self) -> None:
        self._session.commit()


class SqlTransactions:
    """Opens :class:`SqlTransaction` s on sessions from ``session_factory``."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    @contextmanager
    def begin(self) -> Iterator[SqlTransaction]:
        with self._session_factory() as session:
            yield SqlTransaction(session)
