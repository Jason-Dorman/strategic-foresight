"""Central ingestion and source registration through the SQL unit of work, on PostgreSQL.

S05 acceptance: "the cursor is unchanged when a commit fails" is proven here against a real
commit that PostgreSQL rolls back.
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import Connection, event
from sqlalchemy.orm import Session

from foresight_engine.core.clock import FixedClock
from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.evidence.adapter import (
    DiscoveredItem,
    DiscoveryWindow,
    RawItem,
    reference_from,
)
from foresight_engine.evidence.fetching import BlockedAddressError
from foresight_engine.evidence.ingestion.outcomes import OutcomeKind, SyncReport
from foresight_engine.evidence.ingestion.service import IngestionService
from foresight_engine.evidence.quarantine import QuarantineReason
from foresight_engine.evidence.records import ObservationPeriod
from foresight_engine.evidence.registry import (
    PackSources,
    Registration,
    SourceRegistry,
    register_sources,
)
from foresight_engine.persistence.repositories.audit import SqlAuditLog
from foresight_engine.persistence.repositories.cursors import SqlCursorRepository
from foresight_engine.persistence.repositories.evidence import SqlEvidenceRepository
from foresight_engine.persistence.repositories.observations import SqlObservationRepository
from foresight_engine.persistence.repositories.quarantine import SqlQuarantineRepository
from foresight_engine.persistence.repositories.series import SqlSeriesRepository
from foresight_engine.persistence.repositories.sources import SqlSourceRepository
from foresight_engine.persistence.transactions import SqlTransactions
from tests.envelopes import a_document, a_period, a_report, released
from tests.fake_adapter import ScriptedAdapter, ScriptedItem
from tests.in_memory import MemorySnapshotStore
from tests.integration.joined_sessions import CommitRefusedError, JoinedSessions
from tests.synthetic import INGESTED_AT, SOURCES_TOML, a_series, a_source, instant

_SOURCE_ID = UUID(int=0x4000)
_SERIES_ID = UUID(int=0x4001)
_STREAM = "syn-stream"
_WINDOW = DiscoveryWindow(instant(2026, 3, 1), instant(2026, 3, 31))


@pytest.fixture
def sessions(connection: Connection) -> JoinedSessions:
    return JoinedSessions(connection)


@pytest.fixture
def _seeded(sessions: JoinedSessions) -> None:
    """The source and series every test syncs into, committed through ``sessions``."""
    with sessions() as seeding:
        SqlSourceRepository(seeding).add(a_source(_SOURCE_ID, key="syn-feed"))
        SqlSeriesRepository(seeding).add(a_series(_SERIES_ID, _SOURCE_ID, upstream_key="syn-CPI"))
        seeding.commit()


@pytest.fixture
def session(sessions: JoinedSessions, _seeded: None) -> Session:
    """A session for assertions, seeing everything committed through ``sessions``."""
    return sessions()


@pytest.fixture
def sync(sessions: JoinedSessions, _seeded: None) -> Callable[[ScriptedAdapter], SyncReport]:
    service = IngestionService(
        SqlTransactions(sessions),
        MemorySnapshotStore(),
        FixedClock(INGESTED_AT),
        SequentialIdGenerator(start=0x4100),
    )
    return lambda adapter: service.sync("syn-feed", _STREAM, adapter, _WINDOW)


def _adapter(*envelopes: object, cursor: str = "c1") -> ScriptedAdapter:
    return ScriptedAdapter({"item": ScriptedItem(b"raw", list(envelopes))}, next_cursor=cursor)


def test_a_sync_stores_versions_and_moves_the_cursor(
    sync: Callable[[ScriptedAdapter], SyncReport], session: Session
) -> None:
    report = sync(_adapter(a_document(), a_report(Decimal("101.5"))))

    assert [o.kind for o in report.outcomes] == [OutcomeKind.STORED, OutcomeKind.STORED]
    (document,) = SqlEvidenceRepository(session).versions(_SOURCE_ID, "syn-doc-1")
    period = ObservationPeriod(a_period().period_start, a_period().period_end)
    (value,) = SqlObservationRepository(session).versions(_SERIES_ID, period)
    assert (document.version, value.value) == (1, Decimal("101.5"))
    assert SqlCursorRepository(session).position(_SOURCE_ID, _STREAM) == "c1"


def test_a_repeated_sync_is_acknowledged_with_the_stored_identities(
    sync: Callable[[ScriptedAdapter], SyncReport], session: Session
) -> None:
    first = sync(_adapter(a_document(), a_report()))
    again = sync(_adapter(a_document(), a_report(), cursor="c2"))

    assert [o.kind for o in again.outcomes] == [OutcomeKind.DUPLICATE] * 2
    assert [o.record_id for o in again.outcomes] == [o.record_id for o in first.outcomes]
    assert len(SqlEvidenceRepository(session).versions(_SOURCE_ID, "syn-doc-1")) == 1


@dataclass
class _FailingWriteCommit(ScriptedAdapter):
    """Arms the commit failure while fetching, so it hits the write transaction, not the
    read transaction that opened before discovery."""

    sessions: JoinedSessions | None = None

    def fetch(self, item: DiscoveredItem) -> RawItem:
        assert self.sessions is not None
        self.sessions.fail_next_commit = True
        return super().fetch(item)


def test_a_failed_commit_leaves_records_quarantine_and_cursor_unchanged(
    sync: Callable[[ScriptedAdapter], SyncReport], sessions: JoinedSessions, session: Session
) -> None:
    sync(_adapter(cursor="c1"))
    ambiguous = a_document("syn-doc-2", times=released("2026-11-01T01:30:00"))
    item = ScriptedItem(b"raw", [a_document(), a_report(), ambiguous])
    adapter = _FailingWriteCommit({"item": item}, next_cursor="c2", sessions=sessions)

    with pytest.raises(CommitRefusedError):
        sync(adapter)

    assert SqlCursorRepository(session).position(_SOURCE_ID, _STREAM) == "c1"
    assert SqlEvidenceRepository(session).versions(_SOURCE_ID, "syn-doc-1") == []
    assert SqlQuarantineRepository(session).for_source(_SOURCE_ID) == []


def test_quarantine_is_written_in_the_sync_transaction(
    sync: Callable[[ScriptedAdapter], SyncReport], session: Session
) -> None:
    sync(_adapter(a_document(times=released("2026-11-01T01:30:00"))))

    (item,) = SqlQuarantineRepository(session).for_source(_SOURCE_ID)
    assert (item.reason, item.reference) == (QuarantineReason.AMBIGUOUS_TIMESTAMP, "syn-doc-1")


def test_a_value_postgres_cannot_store_is_quarantined_and_the_sync_commits(
    sync: Callable[[ScriptedAdapter], SyncReport], session: Session
) -> None:
    oversized = a_report().model_dump() | {"value": Decimal("1E+200000")}
    report = sync(_adapter(oversized, a_document()))

    assert [o.kind for o in report.outcomes] == [OutcomeKind.QUARANTINED, OutcomeKind.STORED]
    assert SqlCursorRepository(session).position(_SOURCE_ID, _STREAM) == "c1"


def test_an_upstream_id_postgres_cannot_store_quarantines_one_item_and_the_sync_commits(
    sync: Callable[[ScriptedAdapter], SyncReport], session: Session
) -> None:
    # Security review: a lone surrogate (from JSON "\ud800") made the quarantine insert fail
    # and stalled the stream on every retry. Adapters build references with reference_from.
    hostile = reference_from("syn-\ud800-item")
    adapter = ScriptedAdapter(
        {
            hostile: ScriptedItem(fetch_error=BlockedAddressError("private")),
            "good": ScriptedItem(b"raw", [a_document()]),
        },
        next_cursor="c1",
    )

    report = sync(adapter)

    assert [o.kind for o in report.outcomes] == [OutcomeKind.QUARANTINED, OutcomeKind.STORED]
    (item,) = SqlQuarantineRepository(session).for_source(_SOURCE_ID)
    assert item.reference == "syn-\\U0000d800-item"
    assert SqlCursorRepository(session).position(_SOURCE_ID, _STREAM) == "c1"


def test_the_write_transaction_share_locks_the_source_against_registry_updates(
    sync: Callable[[ScriptedAdapter], SyncReport], connection: Connection
) -> None:
    # Round-2 review: without a lock, a registry update could commit between the re-check and
    # the sync's commit. FOR SHARE makes the update wait for the sync's transaction.
    statements: list[str] = []

    def record(*args: object) -> None:
        statements.append(str(args[2]))

    event.listen(connection, "before_cursor_execute", record)
    try:
        sync(_adapter(a_document()))
    finally:
        event.remove(connection, "before_cursor_execute", record)

    locking = [s for s in statements if "FROM sources" in s and "FOR SHARE" in s]
    assert len(locking) == 1


def test_sources_are_registered_and_updated_with_an_audit_trail(
    sessions: JoinedSessions, session: Session
) -> None:
    ids = SequentialIdGenerator(start=0x4500)

    def register(text: str) -> Registration:
        report = register_sources(
            SourceRegistry.from_packs([PackSources("macro_us", text)]),
            SqlTransactions(sessions),
            ids,
            FixedClock(INGESTED_AT),
            actor="syn-operator",
        )
        return report.outcomes[0][1]

    assert register(SOURCES_TOML) is Registration.REGISTERED
    assert register(SOURCES_TOML) is Registration.UNCHANGED
    disabled = SOURCES_TOML.replace("enabled = true", "enabled = false")
    assert register(disabled) is Registration.UPDATED

    source = SqlSourceRepository(session).find_by_key("syn-stats")
    assert source is not None
    assert source.enabled is False
    events = SqlAuditLog(session).events_for("source", source.id)
    assert [e.action for e in events] == ["source.registered", "source.updated"]
