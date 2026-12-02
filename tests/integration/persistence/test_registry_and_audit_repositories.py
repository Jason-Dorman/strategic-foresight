"""Sources, series and the audit log: round trips, unique keys and ordering."""

from dataclasses import replace
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.core.repositories import DuplicateRecordError
from foresight_engine.persistence.repositories.audit import SqlAuditLog
from foresight_engine.persistence.repositories.series import SqlSeriesRepository
from foresight_engine.persistence.repositories.sources import SqlSourceRepository
from tests.synthetic import a_series, a_source, an_audit_event, instant


@pytest.fixture
def ids() -> SequentialIdGenerator:
    return SequentialIdGenerator(start=3000)


def test_a_source_reads_back_unchanged_by_key(session: Session, ids: SequentialIdGenerator) -> None:
    sources = SqlSourceRepository(session)
    source = a_source(ids.new_id())

    sources.add(source)

    assert sources.find_by_key(source.key) == source
    assert sources.find_by_key("syn-unknown") is None


def test_a_second_source_with_the_same_key_is_rejected(
    session: Session, ids: SequentialIdGenerator
) -> None:
    sources = SqlSourceRepository(session)
    sources.add(a_source(ids.new_id()))

    with pytest.raises(DuplicateRecordError, match="uq_sources_key"):
        sources.add(a_source(ids.new_id()))


def test_a_series_reads_back_unchanged(session: Session, ids: SequentialIdGenerator) -> None:
    source = a_source(ids.new_id())
    SqlSourceRepository(session).add(source)
    series_repository = SqlSeriesRepository(session)
    series = a_series(ids.new_id(), source.id)

    series_repository.add(series)

    assert series_repository.find(source.id, series.upstream_key) == series
    assert series_repository.find(source.id, "syn-UNKNOWN") is None


def test_a_series_without_transforms_reads_back_with_none(
    session: Session, ids: SequentialIdGenerator
) -> None:
    source = a_source(ids.new_id())
    SqlSourceRepository(session).add(source)
    series_repository = SqlSeriesRepository(session)
    series = replace(a_series(ids.new_id(), source.id), allowed_transforms=frozenset())

    series_repository.add(series)

    assert series_repository.find(source.id, series.upstream_key) == series


def test_the_same_upstream_key_twice_for_one_source_is_rejected(
    session: Session, ids: SequentialIdGenerator
) -> None:
    source = a_source(ids.new_id())
    SqlSourceRepository(session).add(source)
    series_repository = SqlSeriesRepository(session)
    series_repository.add(a_series(ids.new_id(), source.id))

    with pytest.raises(DuplicateRecordError, match="series"):
        series_repository.add(a_series(ids.new_id(), source.id))


def test_audit_events_for_an_object_come_back_oldest_first(
    session: Session, ids: SequentialIdGenerator
) -> None:
    audit_log = SqlAuditLog(session)
    subject = UUID(int=0x5B)
    later = an_audit_event(ids.new_id(), subject, occurred_at=instant(2026, 3, 16, 15))
    earlier = replace(
        an_audit_event(ids.new_id(), subject, occurred_at=instant(2026, 3, 16, 14)),
        before_version_id=UUID(int=1),
        after_version_id=UUID(int=2),
    )
    unrelated = an_audit_event(ids.new_id(), UUID(int=0x07))

    for event in (later, earlier, unrelated):
        audit_log.append(event)

    assert audit_log.events_for("source", subject) == [earlier, later]


def test_an_audit_event_id_cannot_be_reused(session: Session, ids: SequentialIdGenerator) -> None:
    audit_log = SqlAuditLog(session)
    event = an_audit_event(ids.new_id(), UUID(int=0x5B))
    audit_log.append(event)

    with pytest.raises(DuplicateRecordError):
        audit_log.append(replace(event, action="source.disabled"))

    assert audit_log.events_for("source", event.object_id) == [event]
