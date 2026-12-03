"""Quarantine: fetched items that ingestion refused, kept with a reason (spec 5.4).

A quarantined item is never used as evidence. It is a separate record, not an evidence or
observation status, because a refused item may not satisfy their constraints at all (it may
have no valid timestamp, or no series to belong to).

Quarantine records are append-only. The same refusal seen again (same source, reference,
reason and raw content) is recorded once: a daily re-fetch of a broken item doesn't grow the
table. Nothing is released from quarantine automatically; a fixed adapter re-fetches the item.

``detail`` is written by ingestion, never copied from the item: the item's content is untrusted
(spec 5.4). The only source text in a record is ``reference``, the item's upstream identifier,
which is bounded and free of control, surrogate, format and separator characters.
"""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from foresight_engine.core.digests import Sha256Digest
from foresight_engine.core.text import require_text
from foresight_engine.core.timestamps import UtcDateTime

MAX_DETAIL_LENGTH = 2000


class QuarantineReason(StrEnum):
    """Why ingestion refused an item. Persisted."""

    FETCH_REFUSED = "fetch_refused"
    """The fetch policy refused the destination or the response (allowlist, SSRF, size)."""

    NORMALIZATION_FAILED = "normalization_failed"
    """The adapter could not turn the fetched content into envelopes."""

    INVALID_ENVELOPE = "invalid_envelope"
    """An envelope failed validation: wrong types, missing or oversized fields."""

    INVALID_TIMESTAMP = "invalid_timestamp"
    """A timestamp is in no accepted form, names no real date or time, or was skipped by a
    daylight-saving transition."""

    AMBIGUOUS_TIMESTAMP = "ambiguous_timestamp"
    """A local time without an offset that occurs twice when clocks fall back."""

    UNKNOWN_SERIES = "unknown_series"
    """An observation for a series that is not registered for the source."""

    UNIT_MISMATCH = "unit_mismatch"
    """An observation whose unit differs from its series' unit."""


@dataclass(frozen=True)
class QuarantinedItem:
    """One refused item."""

    id: UUID
    source_id: UUID
    reference: str
    """The upstream id, series period or discovered reference of the refused item."""
    reason: QuarantineReason
    detail: str
    raw_content_hash: Sha256Digest | None
    """SHA-256 of the fetched bytes, when there were any. The bytes themselves are not kept."""
    quarantined_at: UtcDateTime

    def __post_init__(self) -> None:
        require_text("reference", self.reference)
        require_text("detail", self.detail)
        if len(self.detail) > MAX_DETAIL_LENGTH:
            raise ValueError(f"detail must be at most {MAX_DETAIL_LENGTH} characters")
