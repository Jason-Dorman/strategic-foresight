"""``source_cursors`` table: implements the ``CursorRepository`` port.

A cursor moves by compare-and-set. The ``UPDATE`` matches the stored position the sync started
from; a concurrent sync that committed first has changed it, so no row matches and
``CursorMovedError`` is raised. PostgreSQL re-checks the condition after waiting for the other
transaction's row lock, so two syncs can't both advance from the same position.
"""

from typing import cast
from uuid import UUID

from sqlalchemy import CursorResult, select, update
from sqlalchemy.orm import Session

from foresight_engine.core.repositories import DuplicateRecordError
from foresight_engine.evidence.cursors import CursorAdvance, CursorMovedError
from foresight_engine.persistence.repositories._writes import insert_row
from foresight_engine.persistence.schema import SourceCursorRow


class SqlCursorRepository:
    """Sync positions, stored in ``source_cursors``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def position(self, source_id: UUID, stream: str) -> str | None:
        query = select(SourceCursorRow.cursor).where(
            SourceCursorRow.source_id == source_id, SourceCursorRow.stream == stream
        )
        return self._session.scalars(query).one_or_none()

    def advance(self, advance: CursorAdvance) -> None:
        if advance.expected is None:
            self._insert(advance)
        else:
            self._update(advance, advance.expected)

    def _insert(self, advance: CursorAdvance) -> None:
        try:
            insert_row(
                self._session,
                SourceCursorRow,
                {
                    "id": advance.new_id,
                    "source_id": advance.source_id,
                    "stream": advance.stream,
                    "cursor": advance.position,
                    "last_success_at": advance.succeeded_at,
                    "updated_at": advance.succeeded_at,
                },
            )
        except DuplicateRecordError as error:
            raise CursorMovedError(
                f"stream {advance.stream!r} gained a cursor during this sync"
            ) from error

    def _update(self, advance: CursorAdvance, expected: str) -> None:
        row = SourceCursorRow
        statement = (
            update(row)
            .where(
                row.source_id == advance.source_id,
                row.stream == advance.stream,
                row.cursor == expected,
            )
            .values(
                cursor=advance.position,
                last_success_at=advance.succeeded_at,
                updated_at=advance.succeeded_at,
            )
            .execution_options(synchronize_session=False)
        )
        result = cast(CursorResult[object], self._session.execute(statement))
        if result.rowcount != 1:
            raise CursorMovedError(
                f"the cursor of stream {advance.stream!r} moved during this sync"
            )
