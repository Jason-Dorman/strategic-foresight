"""Parsing source timestamps: original text and precision kept, no guessed instants (S05)."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from foresight_engine.core.timestamps import (
    AmbiguousLocalTimeError,
    InstantOutOfRangeError,
    NonexistentLocalTimeError,
    TimePrecision,
    available_at_for_release_date,
)
from foresight_engine.evidence.source_time import (
    MAX_TIMESTAMP_LENGTH,
    UnsupportedTimestampError,
    parse_source_timestamp,
)

NEW_YORK = ZoneInfo("America/New_York")
TOKYO = ZoneInfo("Asia/Tokyo")


@pytest.mark.parametrize(
    ("text", "instant", "precision"),
    [
        ("2026-03-16T08:30:00Z", datetime(2026, 3, 16, 8, 30, tzinfo=UTC), TimePrecision.SECOND),
        (
            "2026-03-16T08:30:00-04:00",
            datetime(2026, 3, 16, 12, 30, tzinfo=UTC),
            TimePrecision.SECOND,
        ),
        (
            "2026-03-16T08:30:00-0400",
            datetime(2026, 3, 16, 12, 30, tzinfo=UTC),
            TimePrecision.SECOND,
        ),
        ("2026-03-16 08:30+05:30", datetime(2026, 3, 16, 3, 0, tzinfo=UTC), TimePrecision.MINUTE),
        (
            "2026-03-16T08:30:00.25Z",
            datetime(2026, 3, 16, 8, 30, 0, 250000, tzinfo=UTC),
            TimePrecision.SECOND,
        ),
    ],
)
def test_an_iso_time_with_an_offset_is_read_without_a_zone(
    text: str, instant: datetime, precision: TimePrecision
) -> None:
    parsed = parse_source_timestamp(text, TOKYO)

    assert parsed.instant == instant
    assert parsed.precision is precision
    assert parsed.zone is None
    assert parsed.text == text


def test_a_local_iso_time_is_read_in_the_given_zone() -> None:
    parsed = parse_source_timestamp("2026-03-16T08:30", NEW_YORK)

    assert parsed.instant == datetime(2026, 3, 16, 12, 30, tzinfo=UTC)
    assert parsed.precision is TimePrecision.MINUTE
    assert parsed.zone is NEW_YORK


def test_a_date_is_available_at_the_conservative_end_of_that_local_day() -> None:
    parsed = parse_source_timestamp("2026-03-15", NEW_YORK)

    assert parsed.instant == available_at_for_release_date(date(2026, 3, 15), NEW_YORK)
    assert parsed.instant == datetime(2026, 3, 16, 3, 59, 59, 999999, tzinfo=UTC)
    assert parsed.precision is TimePrecision.DAY
    assert parsed.zone is NEW_YORK


def test_the_original_text_is_kept_exactly_including_surrounding_space() -> None:
    assert parse_source_timestamp(" 2026-03-15 ", NEW_YORK).text == " 2026-03-15 "


def test_an_ambiguous_fall_back_time_is_refused_not_resolved_by_fold_zero() -> None:
    # 01:30 on 2026-11-01 occurs twice in New York; fold=0 would pick the earlier, a guess.
    with pytest.raises(AmbiguousLocalTimeError):
        parse_source_timestamp("2026-11-01T01:30:00", NEW_YORK)


def test_the_same_fall_back_time_is_accepted_when_the_source_states_its_offset() -> None:
    first = parse_source_timestamp("2026-11-01T01:30:00-04:00", NEW_YORK)
    second = parse_source_timestamp("2026-11-01T01:30:00-05:00", NEW_YORK)

    assert second.instant - first.instant == timedelta(hours=1)


def test_a_time_skipped_by_spring_forward_is_refused() -> None:
    with pytest.raises(NonexistentLocalTimeError):
        parse_source_timestamp("2026-03-08T02:30", NEW_YORK)


@pytest.mark.parametrize(
    ("text", "instant", "precision"),
    [
        (
            "Mon, 16 Mar 2026 08:30:00 -0400",
            datetime(2026, 3, 16, 12, 30, tzinfo=UTC),
            TimePrecision.SECOND,
        ),
        (
            "Mon, 16 Mar 2026 08:30:00 GMT",
            datetime(2026, 3, 16, 8, 30, tzinfo=UTC),
            TimePrecision.SECOND,
        ),
        ("16 Mar 2026 08:30 +0000", datetime(2026, 3, 16, 8, 30, tzinfo=UTC), TimePrecision.MINUTE),
        (
            "Sun, 01 Nov 2026 01:30:00 EST",
            datetime(2026, 11, 1, 6, 30, tzinfo=UTC),
            TimePrecision.SECOND,
        ),
        (
            "Sun, 01 Nov 2026 01:30:00 EDT",
            datetime(2026, 11, 1, 5, 30, tzinfo=UTC),
            TimePrecision.SECOND,
        ),
        (
            "mon, 16 mar 2026 08:30:00 ut",
            datetime(2026, 3, 16, 8, 30, tzinfo=UTC),
            TimePrecision.SECOND,
        ),
        # -0000: UTC, with the local zone unknown (RFC 5322 3.3).
        (
            "Mon, 16 Mar 2026 08:30:00 -0000",
            datetime(2026, 3, 16, 8, 30, tzinfo=UTC),
            TimePrecision.SECOND,
        ),
    ],
)
def test_rfc_5322_dates_are_read_with_their_stated_zone(
    text: str, instant: datetime, precision: TimePrecision
) -> None:
    parsed = parse_source_timestamp(text, TOKYO)

    assert (parsed.instant, parsed.precision, parsed.zone) == (instant, precision, None)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "yesterday",
        "2026-03",  # month only
        "2026-W12-1",  # week date
        "2026-075",  # ordinal date
        "20260316",  # basic format
        "2026-03-16T08",  # hour only
        "2026-02-30",  # no such date
        "2026-03-16T24:00",  # no such time
        "2026-03-16T08:30+24:00",  # offset out of range
        "2026-03-16T08:30+05:60",
        "Mon, 16 Mar 2026 08:30:00",  # RFC 5322 without a zone
        "Mon, 16 Mar 2026 08:30:00 XYZ",  # a zone RFC 5322 doesn't define
        "Tue, 16 Mar 2026 08:30:00 GMT",  # 2026-03-16 is a Monday
        "Mon, 16 Mar 26 08:30:00 GMT",  # two-digit year
        "Mon, 16 Foo 2026 08:30:00 GMT",
        "Xyz, 16 Mar 2026 08:30:00 GMT",
    ],
)
def test_unaccepted_forms_are_refused(text: str) -> None:
    with pytest.raises(UnsupportedTimestampError):
        parse_source_timestamp(text, NEW_YORK)


def test_an_over_long_text_is_refused_before_parsing() -> None:
    with pytest.raises(UnsupportedTimestampError, match="longer than"):
        parse_source_timestamp("2" * (MAX_TIMESTAMP_LENGTH + 1), NEW_YORK)


def test_refusal_messages_never_repeat_the_source_text() -> None:
    secretive = "2026-02-30T08:30:00Z"
    with pytest.raises(UnsupportedTimestampError) as refused:
        parse_source_timestamp(secretive, NEW_YORK)

    assert secretive not in str(refused.value)


def test_an_instant_outside_the_representable_range_is_refused() -> None:
    with pytest.raises(InstantOutOfRangeError):
        parse_source_timestamp("9999-12-31T23:59:59-05:00", NEW_YORK)
