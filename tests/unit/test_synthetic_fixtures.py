"""The shared synthetic records model time honestly, so tests built on them avoid leakage."""

from datetime import date, datetime, time, timedelta
from uuid import UUID

from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.core.timestamps import AvailabilityConfidence, TimePrecision
from foresight_engine.evidence.records import ObservationPeriod, ObservationStatus
from tests.synthetic import (
    AVAILABLE_AT,
    INGESTED_AT,
    NEW_YORK,
    RELEASE_DATE,
    SyntheticHistory,
    a_provenance,
    availability_unknown,
    instant,
    release_at,
    release_on,
)


def test_the_date_only_release_is_available_only_after_its_whole_local_day() -> None:
    last_local_instant = datetime.combine(RELEASE_DATE, time.max, tzinfo=NEW_YORK)

    expected_utc = instant(2026, 3, 16, 3, 59) + timedelta(seconds=59, microseconds=999999)

    assert last_local_instant == AVAILABLE_AT
    assert expected_utc == AVAILABLE_AT


def test_the_standard_provenance_describes_that_date_only_release() -> None:
    provenance = a_provenance()

    assert provenance.available_at == AVAILABLE_AT
    assert provenance.availability_confidence is AvailabilityConfidence.VERIFIED
    assert provenance.time_precision is TimePrecision.DAY
    assert provenance.original_timestamp_text == RELEASE_DATE.isoformat()
    assert provenance.ingested_at > provenance.available_at


def test_a_date_only_release_defaults_to_a_verified_archival_date() -> None:
    provenance = release_on(RELEASE_DATE, ingested_at=INGESTED_AT)

    assert provenance.available_at == AVAILABLE_AT
    assert provenance.availability_confidence is AvailabilityConfidence.VERIFIED
    assert provenance.time_precision is TimePrecision.DAY
    assert provenance.source_timezone == NEW_YORK


def test_a_timed_release_is_ingested_when_released_unless_told_otherwise() -> None:
    released = instant(2026, 4, 14, 12, 30)

    assert release_at(released).ingested_at == released
    assert release_at(released, ingested_at=INGESTED_AT).ingested_at == INGESTED_AT


def test_a_synthetic_history_numbers_versions_per_period() -> None:
    history = SyntheticHistory(UUID(int=1), SequentialIdGenerator(start=10))
    april = ObservationPeriod(date(2026, 4, 1), date(2026, 4, 30))

    first = history.value(availability_unknown(INGESTED_AT), "1")
    other = history.missing(availability_unknown(INGESTED_AT), april)
    second = history.withdrawal(availability_unknown(INGESTED_AT))

    assert (first.version, other.version, second.version) == (1, 1, 2)
    assert history.versions == [first, other, second]
    assert (other.status, second.status) == (ObservationStatus.MISSING, ObservationStatus.WITHDRAWN)
