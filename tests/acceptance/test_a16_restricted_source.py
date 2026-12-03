"""A16 — Restricted source (spec 18), the retention half (S05).

Expected: disallowed content retention is blocked and audited. (Export is blocked in S21 and
provider transmission in S15; their halves are added there.)

Synthetic scenario: the same licensed press release is ingested from sources whose policies
keep metadata only, excerpts, or full content. Only full content may be snapshotted.
"""

from dataclasses import replace
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import Connection

from foresight_engine.evidence.ingestion.outcomes import OutcomeKind
from foresight_engine.evidence.ingestion.writer import RETENTION_REFUSED_ACTION
from foresight_engine.evidence.quarantine import QuarantineReason
from foresight_engine.evidence.records import RetentionPolicy, Source
from foresight_engine.persistence.repositories.audit import SqlAuditLog
from foresight_engine.persistence.repositories.evidence import SqlEvidenceRepository
from foresight_engine.persistence.repositories.quarantine import SqlQuarantineRepository
from tests.acceptance._ingestion import IngestionRig
from tests.envelopes import a_document
from tests.fake_adapter import ScriptedAdapter, ScriptedItem
from tests.integration.joined_sessions import JoinedSessions
from tests.synthetic import a_source

_LICENSED = b"<release>licensed full text</release>"


def _source(retention: RetentionPolicy) -> Source:
    source = a_source(UUID(int=0xA1600), key="syn-licensed")
    return replace(
        source,
        policy=replace(source.policy, license="syn-restrictive-license", retention=retention),
    )


def _rig(connection: Connection, tmp_path: Path, retention: RetentionPolicy) -> IngestionRig:
    return IngestionRig(JoinedSessions(connection), _source(retention), tmp_path)


def _sync_licensed(rig: IngestionRig) -> None:
    rig.sync(ScriptedAdapter({"item": ScriptedItem(_LICENSED, [a_document()])}))


@pytest.mark.parametrize("retention", [RetentionPolicy.METADATA_ONLY, RetentionPolicy.EXCERPTS])
def test_a16_content_a_policy_does_not_permit_is_not_retained_and_the_refusal_is_audited(
    connection: Connection, tmp_path: Path, retention: RetentionPolicy
) -> None:
    rig = _rig(connection, tmp_path, retention)

    _sync_licensed(rig)

    (stored,) = SqlEvidenceRepository(rig.reader).versions(rig.source.id, "syn-doc-1")
    assert stored.snapshot_uri is None
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]
    assert stored.license == "syn-restrictive-license"
    (event,) = SqlAuditLog(rig.reader).events_for("evidence", stored.id)
    assert (event.action, event.after_version_id) == (RETENTION_REFUSED_ACTION, stored.id)


def test_a16_full_content_is_retained_as_an_immutable_verified_snapshot(
    connection: Connection, tmp_path: Path
) -> None:
    rig = _rig(connection, tmp_path, RetentionPolicy.FULL_CONTENT)

    _sync_licensed(rig)

    (stored,) = SqlEvidenceRepository(rig.reader).versions(rig.source.id, "syn-doc-1")
    assert stored.snapshot_uri is not None
    assert rig.snapshots.get(stored.snapshot_uri) == _LICENSED
    assert SqlAuditLog(rig.reader).events_for("evidence", stored.id) == []


def test_a16_an_adapter_cannot_claim_a_different_license(
    connection: Connection, tmp_path: Path
) -> None:
    # The license comes from the source policy; an envelope has no field for it.
    rig = _rig(connection, tmp_path, RetentionPolicy.METADATA_ONLY)
    claimed = a_document().model_dump() | {"license": "public-domain"}

    report = rig.sync(ScriptedAdapter({"item": ScriptedItem(_LICENSED, [claimed])}))

    assert report.outcomes[0].kind is OutcomeKind.QUARANTINED
    (item,) = SqlQuarantineRepository(rig.reader).for_source(rig.source.id)
    assert item.reason is QuarantineReason.INVALID_ENVELOPE
    assert SqlEvidenceRepository(rig.reader).versions(rig.source.id, "syn-doc-1") == []
