"""Central ingestion on PostgreSQL for acceptance tests: a registered source, the service, and
read access to what it committed. Writes go through ``SqlTransactions`` on sessions that join
the test's rolled-back transaction (``JoinedSessions``)."""

from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from foresight_engine.core.clock import FixedClock
from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.evidence.adapter import DiscoveryWindow
from foresight_engine.evidence.adapters.snapshot_store import LocalSnapshotStore
from foresight_engine.evidence.ingestion.outcomes import SyncReport
from foresight_engine.evidence.ingestion.service import IngestionService
from foresight_engine.evidence.records import Source
from foresight_engine.persistence.repositories.series import SqlSeriesRepository
from foresight_engine.persistence.repositories.sources import SqlSourceRepository
from foresight_engine.persistence.transactions import SqlTransactions
from tests.fake_adapter import ScriptedAdapter
from tests.integration.joined_sessions import JoinedSessions
from tests.synthetic import INGESTED_AT, a_series, instant

STREAM = "syn-stream"
WINDOW = DiscoveryWindow(instant(2026, 3, 1), instant(2026, 3, 31))
SERIES_ID = UUID(int=0xA0101)


class IngestionRig:
    def __init__(self, sessions: JoinedSessions, source: Source, snapshot_root: Path) -> None:
        self.source = source
        self.sessions = sessions
        self.snapshots = LocalSnapshotStore(snapshot_root)
        self.clock = FixedClock(INGESTED_AT)
        with sessions() as seeding:
            SqlSourceRepository(seeding).add(source)
            SqlSeriesRepository(seeding).add(a_series(SERIES_ID, source.id, "syn-CPI"))
            seeding.commit()
        self.service = IngestionService(
            SqlTransactions(sessions),
            self.snapshots,
            self.clock,
            SequentialIdGenerator(start=0xA0200),
        )
        self.reader: Session = sessions()

    def sync(self, adapter: ScriptedAdapter) -> SyncReport:
        return self.service.sync(self.source.key, STREAM, adapter, WINDOW)
