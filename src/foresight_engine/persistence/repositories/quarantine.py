"""``quarantined_items`` table: implements the ``QuarantineRepository`` port.

Append-only: this class has no update or delete, and the table's trigger refuses both.
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from foresight_engine.core.digests import as_sha256
from foresight_engine.core.timestamps import UtcDateTime
from foresight_engine.evidence.quarantine import QuarantinedItem, QuarantineReason
from foresight_engine.persistence.repositories._writes import insert_row
from foresight_engine.persistence.schema import QuarantinedItemRow


class SqlQuarantineRepository:
    """Refused items, stored in ``quarantined_items``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, item: QuarantinedItem) -> None:
        insert_row(
            self._session,
            QuarantinedItemRow,
            {
                "id": item.id,
                "source_id": item.source_id,
                "reference": item.reference,
                "reason": item.reason,
                "detail": item.detail,
                "raw_content_hash": item.raw_content_hash,
                "quarantined_at": item.quarantined_at,
            },
        )

    def for_source(self, source_id: UUID) -> Sequence[QuarantinedItem]:
        query = (
            select(QuarantinedItemRow)
            .where(QuarantinedItemRow.source_id == source_id)
            .order_by(QuarantinedItemRow.quarantined_at, QuarantinedItemRow.id)
        )
        return [_item_from(row) for row in self._session.scalars(query)]


def _item_from(row: QuarantinedItemRow) -> QuarantinedItem:
    raw_hash = row.raw_content_hash
    return QuarantinedItem(
        id=row.id,
        source_id=row.source_id,
        reference=row.reference,
        reason=QuarantineReason(row.reason),
        detail=row.detail,
        raw_content_hash=None if raw_hash is None else as_sha256(raw_hash),
        quarantined_at=UtcDateTime(row.quarantined_at),
    )
