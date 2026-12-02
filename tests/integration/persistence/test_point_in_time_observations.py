"""The SQL as-of query: selection before validity filtering, both modes, and agreement with the
reference rules in ``evidence.point_in_time`` on generated histories."""

from dataclasses import replace
from datetime import datetime, timedelta
from uuid import UUID

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy.orm import Session

from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.core.timestamps import (
    AvailabilityConfidence,
    NaiveDatetimeError,
    UtcDateTime,
)
from foresight_engine.evidence.point_in_time import (
    RetrievalMode,
    is_live_eligible,
    is_replay_eligible,
    latest_eligible,
)
from foresight_engine.evidence.records import (
    ObservationPeriod,
    ObservationStatus,
    ObservationVersion,
)
from foresight_engine.persistence.repositories.observations import SqlObservationRepository
from foresight_engine.persistence.repositories.point_in_time import SqlPointInTimeObservations
from foresight_engine.persistence.repositories.series import SqlSeriesRepository
from foresight_engine.persistence.repositories.sources import SqlSourceRepository
from tests.histories import CUTOFFS, histories
from tests.synthetic import (
    MARCH_2026,
    SyntheticHistory,
    a_series,
    a_source,
    availability_unknown,
    instant,
    release_at,
)

_T = instant(2026, 4, 10, 12)
_BEFORE_T = instant(2026, 4, 10, 11)
_AFTER_T = instant(2026, 4, 10, 13)
_MARCH_31 = ObservationPeriod(MARCH_2026.end, MARCH_2026.end)


@pytest.fixture
def ids() -> SequentialIdGenerator:
    return SequentialIdGenerator(start=2000)


@pytest.fixture
def series_ids(session: Session, ids: SequentialIdGenerator) -> tuple[UUID, UUID]:
    """Two series of one source, so a query for one can be shown to ignore the other."""
    source = a_source(ids.new_id())
    first = a_series(ids.new_id(), source.id, upstream_key="syn-FIRST")
    second = a_series(ids.new_id(), source.id, upstream_key="syn-SECOND")
    SqlSourceRepository(session).add(source)
    SqlSeriesRepository(session).add(first)
    SqlSeriesRepository(session).add(second)
    return first.id, second.id


@pytest.fixture
def series_id(series_ids: tuple[UUID, UUID]) -> UUID:
    return series_ids[0]


@pytest.fixture
def history(series_id: UUID) -> SyntheticHistory:
    return SyntheticHistory(series_id, SequentialIdGenerator(start=3000))


@pytest.fixture
def as_of(session: Session) -> SqlPointInTimeObservations:
    return SqlPointInTimeObservations(session)


def _store(session: Session, versions: list[ObservationVersion]) -> None:
    repository = SqlObservationRepository(session)
    for version in versions:
        repository.append(version)


def test_live_returns_the_revision_only_once_it_is_eligible(
    session: Session, history: SyntheticHistory, as_of: SqlPointInTimeObservations
) -> None:
    original = history.value(release_at(_BEFORE_T), "100.0")
    revision = history.value(release_at(_AFTER_T), "100.4")
    _store(session, history.versions)

    assert as_of.live(history.series_id, _T).observations == (original,)
    assert as_of.live(history.series_id, _AFTER_T).observations == (revision,)


def test_the_cutoff_is_inclusive_to_the_microsecond(
    session: Session, history: SyntheticHistory, as_of: SqlPointInTimeObservations
) -> None:
    release = history.value(release_at(_T), "1")
    _store(session, history.versions)

    assert as_of.live(history.series_id, _T).observations == (release,)
    assert (
        as_of.live(history.series_id, UtcDateTime(_T - timedelta(microseconds=1))).observations
        == ()
    )


def test_a_tombstone_suppresses_older_versions_before_validity_filtering(
    session: Session, history: SyntheticHistory, as_of: SqlPointInTimeObservations
) -> None:
    original = history.value(release_at(_BEFORE_T), "100.0")
    history.withdrawal(release_at(_T))
    _store(session, history.versions)

    assert as_of.live(history.series_id, _BEFORE_T).observations == (original,)
    assert as_of.live(history.series_id, _T).observations == ()


def test_a_later_missing_value_is_returned_without_a_value(
    session: Session, history: SyntheticHistory, as_of: SqlPointInTimeObservations
) -> None:
    history.value(release_at(_BEFORE_T), "100.0")
    missing = history.missing(release_at(_T))
    _store(session, history.versions)

    (only,) = as_of.live(history.series_id, _T).observations

    assert only == missing
    assert only.status is ObservationStatus.MISSING
    assert only.value is None


def test_ties_on_availability_go_to_the_vintage_then_ingestion_then_version(
    session: Session, history: SyntheticHistory, as_of: SqlPointInTimeObservations
) -> None:
    """spec 10.3 order: available_at, vintage_at (NULLS LAST), ingested_at, then version."""
    with_vintage = history.value(release_at(_BEFORE_T), "1")
    history.value(replace(release_at(_BEFORE_T), vintage_at=None), "2")
    history.value(replace(release_at(_BEFORE_T), vintage_at=None), "3", period=_MARCH_31)
    later_version = history.value(
        replace(release_at(_BEFORE_T), vintage_at=None), "4", period=_MARCH_31
    )
    _store(session, history.versions)

    assert as_of.live(history.series_id, _T).observations == (with_vintage, later_version)


def test_unknown_availability_is_excluded_in_both_modes(
    session: Session, history: SyntheticHistory, as_of: SqlPointInTimeObservations
) -> None:
    history.value(availability_unknown(_BEFORE_T), "1")
    _store(session, history.versions)

    assert as_of.live(history.series_id, _AFTER_T).observations == ()
    assert as_of.historical_replay(history.series_id, _AFTER_T).observations == ()


def test_replay_admits_a_later_ingested_version_only_with_verified_availability(
    session: Session, history: SyntheticHistory, as_of: SqlPointInTimeObservations
) -> None:
    verified = history.value(
        release_at(_BEFORE_T, ingested_at=_AFTER_T, confidence=AvailabilityConfidence.VERIFIED),
        "1",
    )
    history.value(  # stated by the publisher only: not admitted after the fact
        release_at(_BEFORE_T, ingested_at=_AFTER_T), "2", period=_MARCH_31
    )
    _store(session, history.versions)

    replay = as_of.historical_replay(history.series_id, _T)
    live = as_of.live(history.series_id, _T)

    assert replay.observations == (verified,)
    assert replay.mode is RetrievalMode.HISTORICAL_REPLAY
    assert live.observations == ()
    assert live.mode is RetrievalMode.LIVE


def test_results_carry_the_query_and_ignore_other_series(
    session: Session,
    series_ids: tuple[UUID, UUID],
    as_of: SqlPointInTimeObservations,
) -> None:
    first, second = series_ids
    first_history = SyntheticHistory(first, SequentialIdGenerator(start=4000))
    second_history = SyntheticHistory(second, SequentialIdGenerator(start=5000))
    mine = first_history.value(release_at(_BEFORE_T), "1")
    second_history.value(release_at(_BEFORE_T), "2")
    _store(session, [*first_history.versions, *second_history.versions])

    result = as_of.live(first, _T)

    assert (result.series_id, result.cutoff, result.observations) == (first, _T, (mine,))


def test_a_naive_cutoff_is_refused_even_when_nothing_would_match(
    as_of: SqlPointInTimeObservations,
) -> None:
    naive = UtcDateTime(datetime(2026, 4, 20, 12))  # noqa: DTZ001 - deliberately naive

    with pytest.raises(NaiveDatetimeError):
        as_of.live(UUID(int=999_999), naive)
    with pytest.raises(NaiveDatetimeError):
        as_of.historical_replay(UUID(int=999_999), naive)


def test_an_unknown_series_gives_an_empty_result(as_of: SqlPointInTimeObservations) -> None:
    assert as_of.live(UUID(int=999_999), _T).observations == ()


# --- Differential test: the SQL query agrees with the reference rules ---


@settings(max_examples=60, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.data())
def test_sql_selection_matches_the_reference_rules_in_both_modes(
    session: Session, series_id: UUID, as_of: SqlPointInTimeObservations, data: st.DataObject
) -> None:
    """Each example runs in its own savepoint, rolled back, so examples never see each other.

    The ``session`` fixture is function-scoped, which Hypothesis warns about; the savepoint
    gives each example the isolation that a fresh fixture would.
    """
    versions = data.draw(histories(series_id))
    savepoint = session.begin_nested()
    try:
        _store(session, versions)
        for cutoff in CUTOFFS:
            _assert_agrees(as_of, versions, series_id, cutoff)
    finally:
        savepoint.rollback()


def _assert_agrees(
    as_of: SqlPointInTimeObservations,
    versions: list[ObservationVersion],
    series_id: UUID,
    cutoff: UtcDateTime,
) -> None:
    live = latest_eligible(versions, cutoff, is_live_eligible)
    replay = latest_eligible(versions, cutoff, is_replay_eligible)
    assert as_of.live(series_id, cutoff).observations == live
    assert as_of.historical_replay(series_id, cutoff).observations == replay
