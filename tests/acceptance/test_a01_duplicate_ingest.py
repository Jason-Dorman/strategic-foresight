"""A01 — Duplicate ingest (spec 18).

Expected: the same upstream version and hash produces one evidence version; a retry returns
the existing identity.

Synthetic scenario: a press release is fetched by a sync, by a second sync, twice within one
sync (a feed listing it twice), and again after a sync whose commit failed. A monthly value
is fetched twice in the same way.
"""

from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import Connection

from foresight_engine.evidence.adapter import DiscoveredItem, RawItem
from foresight_engine.evidence.ingestion.outcomes import OutcomeKind
from foresight_engine.evidence.records import EvidenceVersion, ObservationPeriod
from foresight_engine.persistence.repositories.evidence import SqlEvidenceRepository
from foresight_engine.persistence.repositories.observations import SqlObservationRepository
from tests.acceptance._ingestion import SERIES_ID, IngestionRig
from tests.envelopes import a_document, a_period, a_report
from tests.fake_adapter import ScriptedAdapter, ScriptedItem
from tests.integration.joined_sessions import CommitRefusedError, JoinedSessions
from tests.synthetic import a_source, instant

_UPSTREAM_ID = "syn-doc-1"
_SOURCE_ID = UUID(int=0xA0100)


@pytest.fixture
def rig(connection: Connection, tmp_path: Path) -> IngestionRig:
    return IngestionRig(JoinedSessions(connection), a_source(_SOURCE_ID, "syn-feed"), tmp_path)


def _release(*references: str) -> ScriptedAdapter:
    return ScriptedAdapter({ref: ScriptedItem(b"<release/>", [a_document()]) for ref in references})


def _stored(rig: IngestionRig) -> Sequence[EvidenceVersion]:
    return SqlEvidenceRepository(rig.reader).versions(rig.source.id, _UPSTREAM_ID)


def test_a01_a_second_sync_of_the_same_version_stores_nothing_and_returns_its_identity(
    rig: IngestionRig,
) -> None:
    first = rig.sync(_release("item")).outcomes[0]
    rig.clock.set(instant(2026, 3, 17))
    retry = rig.sync(_release("item")).outcomes[0]

    assert first.kind is OutcomeKind.STORED
    assert (retry.kind, retry.record_id, retry.version) == (
        OutcomeKind.DUPLICATE,
        first.record_id,
        first.version,
    )
    assert len(_stored(rig)) == 1


def test_a01_the_same_version_twice_in_one_sync_is_stored_once(rig: IngestionRig) -> None:
    report = rig.sync(_release("listing-a", "listing-b"))

    first, second = report.outcomes
    assert (first.kind, second.kind) == (OutcomeKind.STORED, OutcomeKind.DUPLICATE)
    assert second.record_id == first.record_id
    assert len(_stored(rig)) == 1


def test_a01_a_retry_after_a_failed_commit_stores_the_version_once(rig: IngestionRig) -> None:
    class FailingCommit(ScriptedAdapter):
        def fetch(self, item: DiscoveredItem) -> RawItem:
            rig.sessions.fail_next_commit = True  # hits the write transaction
            return super().fetch(item)

    with pytest.raises(CommitRefusedError):
        rig.sync(FailingCommit({"item": ScriptedItem(b"<release/>", [a_document()])}))
    retry = rig.sync(_release("item"))

    assert retry.outcomes[0].kind is OutcomeKind.STORED
    assert [version.version for version in _stored(rig)] == [1]


def test_a01_a_series_value_fetched_twice_is_one_observation_version(rig: IngestionRig) -> None:
    adapter = ScriptedAdapter({"item": ScriptedItem(b"{}", [a_report()])})
    first = rig.sync(adapter).outcomes[0]
    retry = rig.sync(adapter).outcomes[0]

    period = ObservationPeriod(a_period().period_start, a_period().period_end)
    assert retry.record_id == first.record_id
    assert len(SqlObservationRepository(rig.reader).versions(SERIES_ID, period)) == 1
