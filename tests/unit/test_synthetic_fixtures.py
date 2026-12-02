"""The shared synthetic records model time honestly, so tests built on them avoid leakage."""

from datetime import datetime, time, timedelta

from foresight_engine.core.timestamps import AvailabilityConfidence, TimePrecision
from tests.synthetic import AVAILABLE_AT, NEW_YORK, RELEASE_DATE, a_provenance, instant


def test_the_date_only_release_is_available_only_after_its_whole_local_day() -> None:
    last_local_instant = datetime.combine(RELEASE_DATE, time.max, tzinfo=NEW_YORK)

    expected_utc = instant(2026, 3, 16, 3, 59) + timedelta(seconds=59, microseconds=999999)

    assert last_local_instant == AVAILABLE_AT
    assert expected_utc == AVAILABLE_AT


def test_the_standard_provenance_describes_that_date_only_release() -> None:
    provenance = a_provenance()

    assert provenance.available_at == AVAILABLE_AT
    assert provenance.availability_confidence is AvailabilityConfidence.CONSERVATIVE_ESTIMATE
    assert provenance.time_precision is TimePrecision.DAY
    assert provenance.original_timestamp_text == RELEASE_DATE.isoformat()
    assert provenance.ingested_at > provenance.available_at
