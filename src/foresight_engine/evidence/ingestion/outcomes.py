"""What ingestion did with each item, and the report of one sync."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from foresight_engine.evidence.quarantine import QuarantineReason


class OutcomeKind(StrEnum):
    STORED = "stored"
    """A new version was stored: a first version, a correction or a tombstone."""

    DUPLICATE = "duplicate"
    """An identical version was already stored: the idempotent acknowledgement (spec 5.4).
    ``record_id`` and ``version`` identify the stored version."""

    QUARANTINED = "quarantined"
    """The item was refused and recorded in quarantine with ``reason``."""

    SKIPPED = "skipped"
    """Nothing to store, e.g. a withdrawal of an item that was never stored."""


@dataclass(frozen=True)
class ItemOutcome:
    """What happened to one envelope, or to an item that produced none."""

    kind: OutcomeKind
    reference: str
    record_id: UUID | None = None
    """The stored or matching version's id; for a quarantine, the new record's id (``None``
    when the same refusal was already recorded)."""
    version: int | None = None
    reason: QuarantineReason | None = None


class ItemRejectedError(Exception):
    """An envelope ingestion refuses, with the quarantine reason and a detail it wrote.

    ``detail`` is ingestion's own wording; it never repeats source content.
    """

    def __init__(self, reason: QuarantineReason, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class SyncReport:
    """The result of one committed sync of one source stream."""

    source_key: str
    stream: str
    previous_cursor: str | None
    cursor: str
    discovered: int
    outcomes: tuple[ItemOutcome, ...]

    def count(self, kind: OutcomeKind) -> int:
        return sum(1 for outcome in self.outcomes if outcome.kind is kind)


class RecordRefusedError(ItemRejectedError):
    """A record refused values its envelope passed. Normally an envelope/record validation gap;
    possibly a bug in a value ingestion computes itself, so it is logged as an error."""
