"""Audit events: the append-only record of who changed what, and when (spec 10.2, 15).

Every module that changes research records (approvals, resolutions, source policy changes,
manual job replays) appends an :class:`AuditEvent` through the :class:`AuditLog` port. Events
are never updated or deleted; the database refuses both (S03 migration ``0001``).

Assumptions and limitations:

* ``actor`` is a free-text identity (the operator, or a named job or service). Authentication
  arrives with S07, and then supplies the operator identity.
* ``before_version_id`` and ``after_version_id`` refer to versioned records of any table, so
  they are not foreign keys. Either may be absent, e.g. when a record is first created.
* Events carry identifiers only, never record content, so a secret cannot leak into the
  audit trail through them.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from foresight_engine.core.text import require_text
from foresight_engine.core.timestamps import UtcDateTime


@dataclass(frozen=True)
class AuditEvent:
    """One audited action on one object."""

    id: UUID
    occurred_at: UtcDateTime
    actor: str
    action: str
    object_type: str
    object_id: UUID
    before_version_id: UUID | None = None
    after_version_id: UUID | None = None

    def __post_init__(self) -> None:
        require_text("actor", self.actor)
        require_text("action", self.action)
        require_text("object_type", self.object_type)


class AuditLog(Protocol):
    """Append-only store of audit events."""

    def append(self, event: AuditEvent) -> None:
        """Store ``event``.

        Raises:
            DuplicateRecordError: an event with the same id is already stored.
        """
        ...

    def events_for(self, object_type: str, object_id: UUID) -> Sequence[AuditEvent]:
        """Every event about one object, oldest first (ties broken by id)."""
        ...
