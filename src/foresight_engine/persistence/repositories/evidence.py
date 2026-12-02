"""``evidence`` table: the SQL implementation of the ``EvidenceRepository`` port.

Append-only: this class has no update or delete, and the table's trigger refuses both.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from foresight_engine.core.digests import as_sha256
from foresight_engine.core.timestamps import UtcDateTime
from foresight_engine.evidence.records import EvidenceStatus, EvidenceVersion
from foresight_engine.persistence.repositories._provenance import provenance_from, provenance_values
from foresight_engine.persistence.repositories._writes import insert_row
from foresight_engine.persistence.schema import EvidenceRow


class SqlEvidenceRepository:
    """Evidence versions, stored in ``evidence``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def append(self, evidence: EvidenceVersion) -> None:
        insert_row(self._session, EvidenceRow, _values(evidence))

    def versions(self, source_id: UUID, upstream_id: str) -> Sequence[EvidenceVersion]:
        query = (
            select(EvidenceRow)
            .where(EvidenceRow.source_id == source_id, EvidenceRow.upstream_id == upstream_id)
            .order_by(EvidenceRow.version)
        )
        return [_evidence_from(row) for row in self._session.scalars(query)]


def _values(evidence: EvidenceVersion) -> dict[str, Any]:
    return {
        "id": evidence.id,
        "source_id": evidence.source_id,
        "upstream_id": evidence.upstream_id,
        "version": evidence.version,
        "status": evidence.status,
        "content_hash": evidence.content_hash,
        "document_type": evidence.document_type,
        "publisher": evidence.publisher,
        "license": evidence.license,
        "extraction_method": evidence.extraction_method,
        "title": evidence.title,
        "canonical_url": evidence.canonical_url,
        "snapshot_uri": evidence.snapshot_uri,
        "event_time": evidence.event_time,
        **provenance_values(evidence.provenance),
    }


def _evidence_from(row: EvidenceRow) -> EvidenceVersion:
    return EvidenceVersion(
        id=row.id,
        source_id=row.source_id,
        upstream_id=row.upstream_id,
        version=row.version,
        status=EvidenceStatus(row.status),
        content_hash=as_sha256(row.content_hash),
        document_type=row.document_type,
        publisher=row.publisher,
        license=row.license,
        extraction_method=row.extraction_method,
        provenance=provenance_from(row),
        title=row.title,
        canonical_url=row.canonical_url,
        snapshot_uri=row.snapshot_uri,
        event_time=None if row.event_time is None else UtcDateTime(row.event_time),
    )
