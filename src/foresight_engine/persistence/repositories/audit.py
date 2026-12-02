"""``audit_events`` table: implements :class:`~foresight_engine.core.audit.AuditLog`.

Append-only: this class has no update or delete, and the table's trigger refuses both.
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from foresight_engine.core.audit import AuditEvent
from foresight_engine.core.timestamps import UtcDateTime
from foresight_engine.persistence.repositories._writes import insert_row
from foresight_engine.persistence.schema import AuditEventRow


class SqlAuditLog:
    """Audit events, stored in ``audit_events``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def append(self, event: AuditEvent) -> None:
        insert_row(
            self._session,
            AuditEventRow,
            {
                "id": event.id,
                "occurred_at": event.occurred_at,
                "actor": event.actor,
                "action": event.action,
                "object_type": event.object_type,
                "object_id": event.object_id,
                "before_version_id": event.before_version_id,
                "after_version_id": event.after_version_id,
            },
        )

    def events_for(self, object_type: str, object_id: UUID) -> Sequence[AuditEvent]:
        query = (
            select(AuditEventRow)
            .where(AuditEventRow.object_type == object_type, AuditEventRow.object_id == object_id)
            .order_by(AuditEventRow.occurred_at, AuditEventRow.id)
        )
        return [_event_from(row) for row in self._session.scalars(query)]


def _event_from(row: AuditEventRow) -> AuditEvent:
    return AuditEvent(
        id=row.id,
        occurred_at=UtcDateTime(row.occurred_at),
        actor=row.actor,
        action=row.action,
        object_type=row.object_type,
        object_id=row.object_id,
        before_version_id=row.before_version_id,
        after_version_id=row.after_version_id,
    )
