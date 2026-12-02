"""Observation versions: revisions coexist, identities are unique, missing is not zero."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.core.repositories import DuplicateRecordError
from foresight_engine.evidence.records import (
    ObservationPeriod,
    ObservationStatus,
    TimeProvenance,
)
from foresight_engine.persistence.repositories.observations import SqlObservationRepository
from foresight_engine.persistence.repositories.series import SqlSeriesRepository
from foresight_engine.persistence.repositories.sources import SqlSourceRepository
from foresight_engine.persistence.schema import ObservationRow
from tests.synthetic import MARCH_2026, a_series, a_source, an_observation, instant


@pytest.fixture
def ids() -> SequentialIdGenerator:
    return SequentialIdGenerator(start=1000)


@pytest.fixture
def series_id(session: Session, ids: SequentialIdGenerator) -> UUID:
    source = a_source(ids.new_id())
    series = a_series(ids.new_id(), source.id)
    SqlSourceRepository(session).add(source)
    SqlSeriesRepository(session).add(series)
    return series.id


@pytest.fixture
def repository(session: Session) -> SqlObservationRepository:
    return SqlObservationRepository(session)


def test_a_stored_observation_reads_back_unchanged(
    repository: SqlObservationRepository, ids: SequentialIdGenerator, series_id: UUID
) -> None:
    observation = an_observation(ids.new_id(), series_id)

    repository.append(observation)

    assert repository.versions(series_id, MARCH_2026) == [observation]


def test_a_revision_is_a_new_version_and_the_original_is_kept(
    repository: SqlObservationRepository, ids: SequentialIdGenerator, series_id: UUID
) -> None:
    original = an_observation(ids.new_id(), series_id, value=Decimal("101.25"))
    revision = replace(
        an_observation(ids.new_id(), series_id, version=2, value=Decimal("101.75")),
        provenance=TimeProvenance(
            ingested_at=instant(2026, 4, 16, 13),
            available_at=instant(2026, 4, 15, 12, 30),
            availability_confidence=original.provenance.availability_confidence,
            vintage_at=instant(2026, 4, 15, 12, 30),
        ),
    )

    repository.append(original)
    repository.append(revision)

    assert repository.versions(series_id, MARCH_2026) == [original, revision]


def test_a_withdrawal_is_stored_as_a_tombstone_version(
    repository: SqlObservationRepository, ids: SequentialIdGenerator, series_id: UUID
) -> None:
    original = an_observation(ids.new_id(), series_id)
    tombstone = an_observation(
        ids.new_id(), series_id, version=2, status=ObservationStatus.WITHDRAWN, value=None
    )

    repository.append(original)
    repository.append(tombstone)

    assert [v.status for v in repository.versions(series_id, MARCH_2026)] == [
        ObservationStatus.VALID,
        ObservationStatus.WITHDRAWN,
    ]


def test_the_same_version_of_the_same_period_is_rejected_and_the_session_stays_usable(
    repository: SqlObservationRepository, ids: SequentialIdGenerator, series_id: UUID
) -> None:
    first = an_observation(ids.new_id(), series_id, value=Decimal(1))
    clashing = an_observation(ids.new_id(), series_id, value=Decimal(2))
    next_version = an_observation(ids.new_id(), series_id, version=2, value=Decimal(2))
    repository.append(first)

    with pytest.raises(DuplicateRecordError, match="observations"):
        repository.append(clashing)
    repository.append(next_version)

    assert repository.versions(series_id, MARCH_2026) == [first, next_version]


def test_the_same_id_is_rejected_even_for_a_different_version(
    repository: SqlObservationRepository, ids: SequentialIdGenerator, series_id: UUID
) -> None:
    first = an_observation(ids.new_id(), series_id)
    repository.append(first)

    with pytest.raises(DuplicateRecordError):
        repository.append(replace(first, version=2))


def test_the_same_version_number_is_fine_for_a_different_period(
    repository: SqlObservationRepository, ids: SequentialIdGenerator, series_id: UUID
) -> None:
    april = ObservationPeriod(date(2026, 4, 1), date(2026, 4, 30))

    repository.append(an_observation(ids.new_id(), series_id))
    repository.append(an_observation(ids.new_id(), series_id, period=april))

    assert len(repository.versions(series_id, april)) == 1


def test_a_missing_value_is_stored_distinct_from_zero(
    session: Session,
    repository: SqlObservationRepository,
    ids: SequentialIdGenerator,
    series_id: UUID,
) -> None:
    april = ObservationPeriod(date(2026, 4, 1), date(2026, 4, 30))
    zero = an_observation(ids.new_id(), series_id, value=Decimal(0))
    missing = an_observation(
        ids.new_id(), series_id, period=april, status=ObservationStatus.MISSING, value=None
    )

    repository.append(zero)
    repository.append(missing)

    zeros = session.scalar(select(func.count()).where(ObservationRow.value == 0))
    nulls = session.scalar(select(func.count()).where(ObservationRow.value.is_(None)))
    assert (zeros, nulls) == (1, 1)
    assert repository.versions(series_id, MARCH_2026)[0].value == Decimal(0)
    assert repository.versions(series_id, april)[0].status is ObservationStatus.MISSING


@pytest.mark.parametrize(
    "value",
    ["0.1", "-3.25", "1E-30", "123456789012345678901234567890.123456789", "0.000"],
)
def test_values_round_trip_exactly(
    repository: SqlObservationRepository, ids: SequentialIdGenerator, series_id: UUID, value: str
) -> None:
    observation = an_observation(ids.new_id(), series_id, value=Decimal(value))

    repository.append(observation)

    stored = repository.versions(series_id, MARCH_2026)[0].value
    assert stored == Decimal(value)
    assert str(stored) == str(Decimal(value))


def test_negative_zero_reads_back_as_an_equal_zero(
    repository: SqlObservationRepository, ids: SequentialIdGenerator, series_id: UUID
) -> None:
    # PostgreSQL numeric has no signed zero. The value is equal, so the record is too.
    observation = an_observation(ids.new_id(), series_id, value=Decimal("-0"))

    repository.append(observation)

    assert repository.versions(series_id, MARCH_2026) == [observation]


def test_timestamps_read_back_as_utc_whatever_the_session_time_zone(
    session: Session,
    repository: SqlObservationRepository,
    ids: SequentialIdGenerator,
    series_id: UUID,
) -> None:
    observation = an_observation(ids.new_id(), series_id)
    repository.append(observation)

    session.execute(text("SET LOCAL TimeZone = 'America/New_York'"))
    stored = repository.versions(series_id, MARCH_2026)[0].provenance

    assert stored == observation.provenance
    assert stored.ingested_at.utcoffset() is not None
    assert stored.ingested_at.tzname() == "UTC"


def test_an_unknown_series_is_a_programming_error_not_a_duplicate(
    repository: SqlObservationRepository, ids: SequentialIdGenerator
) -> None:
    with pytest.raises(IntegrityError):
        repository.append(an_observation(ids.new_id(), series_id=UUID(int=0xDEAD)))
