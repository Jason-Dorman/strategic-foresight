"""Source cursors: where the next sync of a source stream starts (spec 10.2 ``source_cursors``).

A cursor is opaque text that only the source's adapter interprets. Ingestion writes it in the
same transaction as the records the sync fetched, as that transaction's last write, so the
cursor moves exactly when the records are committed: a failed commit leaves it where it was
(spec 17 FND-05).

Moving a cursor is a compare-and-set. Two syncs of the same stream that both started from the
same position can't both advance it: the second finds the cursor moved and is rolled back, and
its records, which the first already stored, are not written twice.
"""

from dataclasses import dataclass
from uuid import UUID

from foresight_engine.core.text import require_text
from foresight_engine.core.timestamps import UtcDateTime


@dataclass(frozen=True)
class CursorAdvance:
    """Move one stream's cursor from ``expected`` to ``position``."""

    new_id: UUID
    """The id of the cursor record, used only when the stream has none yet."""
    source_id: UUID
    stream: str
    expected: str | None
    """The position the sync started from; ``None`` when the stream had no cursor."""
    position: str
    succeeded_at: UtcDateTime

    def __post_init__(self) -> None:
        require_text("stream", self.stream)


class CursorMovedError(Exception):
    """The cursor is no longer where the sync started: another sync of the stream committed
    first. The caller's transaction must be rolled back; the next sync starts from the new
    position."""
