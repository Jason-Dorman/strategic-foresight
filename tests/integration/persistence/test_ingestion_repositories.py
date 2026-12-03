"""The S05 repositories on PostgreSQL: quarantine, cursors (compare-and-set), source replace."""

from dataclasses import replace
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from foresight_engine.core.repositories import DuplicateRecordError
from foresight_engine.evidence.cursors import CursorAdvance, CursorMovedError
from foresight_engine.evidence.quarantine import QuarantinedItem, QuarantineReason
from foresight_engine.persistence.repositories.cursors import SqlCursorRepository
from foresight_engine.persistence.repositories.quarantine import SqlQuarantineRepository
from foresight_engine.persistence.repositories.sources import SqlSourceRepository
from tests.synthetic import INGESTED_AT, a_source, digest_of, instant

_SOURCE_ID = UUID(int=0x3000)


@pytest.fixture(autouse=True)
def _source(session: Session) -> None:
    SqlSourceRepository(session).add(a_source(_SOURCE_ID))


def _quarantined(number: int, **changes: object) -> QuarantinedItem:
    item = QuarantinedItem(
        id=UUID(int=0x3100 + number),
        source_id=_SOURCE_ID,
        reference="syn-item-1",
        reason=QuarantineReason.AMBIGUOUS_TIMESTAMP,
        detail="the published time occurs twice in America/New_York",
        raw_content_hash=digest_of("raw"),
        quarantined_at=INGESTED_AT,
    )
    return replace(item, **changes)  # type: ignore[arg-type]


# --- quarantine ---


def test_quarantined_items_read_back_oldest_first(session: Session) -> None:
    repository = SqlQuarantineRepository(session)
    later = _quarantined(1, quarantined_at=instant(2026, 3, 17), reference="syn-item-2")
    earlier = _quarantined(2)
    repository.add(later)
    repository.add(earlier)

    assert repository.for_source(_SOURCE_ID) == [earlier, later]


@pytest.mark.parametrize("raw_content_hash", [digest_of("raw"), None])
def test_the_same_refusal_is_stored_once_even_without_a_content_hash(
    session: Session, raw_content_hash: object
) -> None:
    repository = SqlQuarantineRepository(session)
    repository.add(_quarantined(1, raw_content_hash=raw_content_hash))

    with pytest.raises(DuplicateRecordError):
        repository.add(_quarantined(2, raw_content_hash=raw_content_hash, detail="other"))

    assert len(repository.for_source(_SOURCE_ID)) == 1  # and the session is still usable


@pytest.mark.parametrize(
    "changes",
    [
        {"reference": "syn-item-2"},
        {"reason": QuarantineReason.INVALID_TIMESTAMP},
        {"raw_content_hash": digest_of("other raw")},
        {"raw_content_hash": None},
    ],
)
def test_a_different_refusal_of_the_same_item_is_stored(
    session: Session, changes: dict[str, object]
) -> None:
    repository = SqlQuarantineRepository(session)
    repository.add(_quarantined(1))
    repository.add(_quarantined(2, **changes))

    assert len(repository.for_source(_SOURCE_ID)) == 2


# --- cursors ---


def _advance(expected: str | None, position: str, number: int = 1) -> CursorAdvance:
    return CursorAdvance(
        new_id=UUID(int=0x3200 + number),
        source_id=_SOURCE_ID,
        stream="syn-stream",
        expected=expected,
        position=position,
        succeeded_at=instant(2026, 3, 16, number),
    )


def test_a_stream_without_a_cursor_has_no_position(session: Session) -> None:
    assert SqlCursorRepository(session).position(_SOURCE_ID, "syn-stream") is None


def test_a_cursor_is_created_then_moved_by_compare_and_set(session: Session) -> None:
    cursors = SqlCursorRepository(session)

    cursors.advance(_advance(None, "c1"))
    cursors.advance(_advance("c1", "c2", number=2))

    assert cursors.position(_SOURCE_ID, "syn-stream") == "c2"
    assert cursors.position(_SOURCE_ID, "other-stream") is None


@pytest.mark.parametrize(
    "stale",
    [
        _advance(None, "c9", number=3),  # the stream gained a cursor meanwhile
        _advance("c0", "c9", number=3),  # the cursor moved meanwhile
    ],
)
def test_a_cursor_that_moved_since_the_sync_started_is_not_overwritten(
    session: Session, stale: CursorAdvance
) -> None:
    cursors = SqlCursorRepository(session)
    cursors.advance(_advance(None, "c1"))

    with pytest.raises(CursorMovedError):
        cursors.advance(stale)

    assert cursors.position(_SOURCE_ID, "syn-stream") == "c1"


# --- sources ---


def test_a_source_is_replaced_in_place(session: Session) -> None:
    sources = SqlSourceRepository(session)
    original = sources.find_by_key("syn-source")
    assert original is not None
    changed = replace(original, enabled=False, rate_limit_per_minute=5)

    sources.replace(changed)

    assert sources.find_by_key("syn-source") == changed


@pytest.mark.parametrize(
    "changes", [{"id": UUID(int=0x3999)}, {"key": "syn-renamed"}], ids=["id", "key"]
)
def test_replacing_needs_the_same_id_and_key(session: Session, changes: dict[str, object]) -> None:
    sources = SqlSourceRepository(session)
    stored = sources.find_by_key("syn-source")
    assert stored is not None

    with pytest.raises(LookupError):
        sources.replace(replace(stored, **changes))  # type: ignore[arg-type]

    assert sources.find_by_key("syn-source") == stored
