"""Stated times become TimeProvenance without guessing; unusable times become rejections."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from foresight_engine.core.timestamps import (
    AvailabilityConfidence,
    TimePrecision,
    available_at_for_release_date,
)
from foresight_engine.evidence.envelopes import ReportedTimes, StatedAvailability, StatedTime
from foresight_engine.evidence.ingestion.outcomes import ItemRejectedError
from foresight_engine.evidence.ingestion.provenance import ProvenanceReader
from foresight_engine.evidence.quarantine import QuarantineReason
from tests.synthetic import INGESTED_AT

NEW_YORK = ZoneInfo("America/New_York")
READER = ProvenanceReader(NEW_YORK, INGESTED_AT)


def _available(text: str, timezone: str | None = None) -> StatedAvailability:
    return StatedAvailability(
        at=StatedTime(text=text, timezone=timezone), confidence=AvailabilityConfidence.VERIFIED
    )


def test_a_date_only_vintage_is_available_at_the_end_of_its_day_in_the_source_zone() -> None:
    # The ALFRED shape (Q-19): an archival vintage date, verified, day precision.
    provenance = READER.read(
        ReportedTimes(availability=_available("2026-03-15"), vintage=StatedTime(text="2026-03-15"))
    )

    end_of_day = available_at_for_release_date(date(2026, 3, 15), NEW_YORK)
    assert provenance.available_at == end_of_day
    assert provenance.vintage_at == end_of_day
    assert provenance.availability_confidence is AvailabilityConfidence.VERIFIED
    assert (provenance.original_timestamp_text, provenance.time_precision) == (
        "2026-03-15",
        TimePrecision.DAY,
    )
    assert provenance.source_timezone is NEW_YORK
    assert provenance.ingested_at == INGESTED_AT


def test_a_zone_named_by_the_envelope_overrides_the_source_zone() -> None:
    provenance = READER.read(ReportedTimes(availability=_available("2026-03-15", "Asia/Tokyo")))

    tokyo = ZoneInfo("Asia/Tokyo")
    assert provenance.available_at == available_at_for_release_date(date(2026, 3, 15), tokyo)
    assert provenance.source_timezone is tokyo


def test_availability_is_never_filled_in_from_publication() -> None:
    provenance = READER.read(ReportedTimes(published=StatedTime(text="2026-03-16T08:30:00Z")))

    assert provenance.available_at is None
    assert provenance.availability_confidence is None
    assert provenance.published_at == datetime(2026, 3, 16, 8, 30, tzinfo=UTC)
    assert provenance.original_timestamp_text == "2026-03-16T08:30:00Z"


def test_the_recorded_text_is_the_availability_then_publication_then_vintage() -> None:
    times = ReportedTimes(
        published=StatedTime(text="2026-03-16T08:00:00Z"),
        availability=_available("2026-03-16T08:30:00Z"),
        vintage=StatedTime(text="2026-03-16"),
    )

    assert READER.read(times).original_timestamp_text == "2026-03-16T08:30:00Z"
    assert READER.read(times.model_copy(update={"availability": None})).original_timestamp_text == (
        "2026-03-16T08:00:00Z"
    )
    only_vintage = ReportedTimes(vintage=StatedTime(text="2026-03-16"))
    assert READER.read(only_vintage).time_precision is TimePrecision.DAY


def test_no_stated_times_give_an_item_with_unknown_availability() -> None:
    provenance = READER.read(ReportedTimes())

    assert provenance.available_at is None
    assert provenance.original_timestamp_text is None


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("2026-11-01T01:30:00", QuarantineReason.AMBIGUOUS_TIMESTAMP),
        ("2026-03-08T02:30:00", QuarantineReason.INVALID_TIMESTAMP),
        ("next Tuesday", QuarantineReason.INVALID_TIMESTAMP),
        ("9999-12-31T23:59:59-05:00", QuarantineReason.INVALID_TIMESTAMP),
    ],
)
def test_an_unusable_time_is_rejected_with_a_reason(text: str, reason: QuarantineReason) -> None:
    with pytest.raises(ItemRejectedError) as rejected:
        READER.read(ReportedTimes(availability=_available(text)))

    assert rejected.value.reason is reason
    assert "availability" in rejected.value.detail
    assert text not in rejected.value.detail


def test_an_event_time_is_read_on_its_own() -> None:
    assert READER.instant("event", StatedTime(text="2026-03-14T18:00:00Z")) == datetime(
        2026, 3, 14, 18, tzinfo=UTC
    )
    assert READER.instant("event", None) is None
