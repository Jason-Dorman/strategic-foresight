"""UTC-only timestamps, time precision and conservative availability of date-only releases."""

import calendar
import io
import struct
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from pydantic import BaseModel, ValidationError

from foresight_engine.core.timestamps import (
    AmbiguousLocalTimeError,
    AvailabilityConfidence,
    InstantOutOfRangeError,
    InvalidInstantError,
    NaiveDatetimeError,
    NonexistentLocalTimeError,
    TimePrecision,
    UtcDateTime,
    UtcDateTimeField,
    as_utc,
    available_at_for_release_date,
    iana_zone,
    local_instant,
)

NEW_YORK = ZoneInfo("America/New_York")
_ZONES = [NEW_YORK, ZoneInfo("Europe/London"), ZoneInfo("Asia/Tokyo"), ZoneInfo("UTC")]
_MICROSECOND = timedelta(microseconds=1)
# Realistic release dates; the extremes of `date` overflow `datetime` when shifted to UTC.
_RELEASE_DATES = st.dates(min_value=date(1900, 1, 1), max_value=date(2200, 12, 31))
# Zones whose DST transitions fall at or across midnight, or shift by 30 minutes.
_TRICKY_ZONES = [
    NEW_YORK,
    ZoneInfo("Africa/Cairo"),
    ZoneInfo("America/Nuuk"),
    ZoneInfo("Asia/Beirut"),
    ZoneInfo("America/Asuncion"),
    ZoneInfo("America/Santiago"),
    ZoneInfo("America/Havana"),
    ZoneInfo("America/Sao_Paulo"),
    ZoneInfo("Australia/Lord_Howe"),
]


class _Event(BaseModel):
    at: UtcDateTimeField


# --- as_utc -------------------------------------------------------------------------------


def test_naive_datetime_is_rejected() -> None:
    with pytest.raises(NaiveDatetimeError):
        as_utc(datetime(2026, 12, 1, 12, 0))  # noqa: DTZ001 - deliberately naive


@pytest.mark.parametrize(
    "error_type", [NaiveDatetimeError, NonexistentLocalTimeError, InstantOutOfRangeError]
)
def test_invalid_instant_errors_are_value_errors(error_type: type[Exception]) -> None:
    # Pydantic turns ValueError raised by validators into a ValidationError (HTTP 422 later).
    assert issubclass(error_type, InvalidInstantError)
    assert issubclass(error_type, ValueError)


@pytest.mark.parametrize(
    "moment",
    [
        pytest.param(datetime(1, 1, 1, tzinfo=ZoneInfo("Asia/Tokyo")), id="before-datetime-min"),
        pytest.param(datetime(9999, 12, 31, 23, tzinfo=NEW_YORK), id="after-datetime-max"),
    ],
)
def test_instant_outside_the_representable_range_is_rejected(moment: datetime) -> None:
    with pytest.raises(InstantOutOfRangeError):
        as_utc(moment)


def test_utc_datetime_is_unchanged() -> None:
    moment = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    assert as_utc(moment) == moment
    assert as_utc(moment).tzinfo is UTC


def test_aware_datetime_is_converted_to_the_same_instant_in_utc() -> None:
    local = datetime(2026, 12, 1, 7, 0, tzinfo=NEW_YORK)  # EST, UTC-5

    result = as_utc(local)

    assert result == datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    assert result.tzinfo is UTC


@pytest.mark.parametrize(
    ("fold", "expected"),
    [
        pytest.param(0, datetime(2026, 11, 1, 5, 30, tzinfo=UTC), id="first-01:30-is-EDT"),
        pytest.param(1, datetime(2026, 11, 1, 6, 30, tzinfo=UTC), id="second-01:30-is-EST"),
    ],
)
def test_ambiguous_fall_back_time_respects_fold(fold: int, expected: datetime) -> None:
    ambiguous = datetime(2026, 11, 1, 1, 30, fold=fold, tzinfo=NEW_YORK)

    assert as_utc(ambiguous) == expected


@pytest.mark.parametrize(
    "skipped",
    [
        pytest.param(datetime(2026, 3, 8, 2, 30, tzinfo=NEW_YORK), id="spring-forward-02:30"),
        pytest.param(datetime(1999, 4, 4, 2, 0, tzinfo=NEW_YORK), id="spring-forward-02:00"),
    ],
)
def test_local_time_skipped_by_dst_is_rejected(skipped: datetime) -> None:
    # 02:00-02:59 never happened on these days in New York; any instant would be a guess.
    with pytest.raises(NonexistentLocalTimeError):
        as_utc(skipped)


def _skipped_by_dst(moment: datetime) -> bool:
    round_trip = moment.astimezone(UTC).astimezone(moment.tzinfo)
    return round_trip.replace(tzinfo=None, fold=0) != moment.replace(tzinfo=None, fold=0)


@given(st.datetimes(timezones=st.sampled_from(_ZONES)))
def test_as_utc_preserves_the_instant(moment: datetime) -> None:
    assume(not _skipped_by_dst(moment))
    offset = moment.utcoffset()
    assert offset is not None

    result = as_utc(moment)

    assert result.tzinfo is UTC
    # Expected instant computed from the offset, not by comparing across zones: Python makes
    # inter-zone equality deliberately unreliable for times affected by a DST transition.
    assert result.replace(tzinfo=None) == moment.replace(tzinfo=None) - offset


# --- UtcDateTimeField (pydantic boundary) ---------------------------------------------------


def test_field_accepts_utc_iso_string() -> None:
    event = _Event.model_validate({"at": "2026-12-01T12:00:00Z"})

    assert event.at == datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    assert event.at.tzinfo is UTC


def test_field_normalizes_offset_to_utc() -> None:
    event = _Event.model_validate({"at": "2026-12-01T17:00:00+05:00"})

    assert event.at == datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    assert event.at.tzinfo is UTC


def test_field_rejects_naive_string() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        _Event.model_validate({"at": "2026-12-01T12:00:00"})


def test_field_turns_out_of_range_instant_into_validation_error() -> None:
    with pytest.raises(ValidationError, match="range"):
        _Event.model_validate({"at": "0001-01-01T00:00:00+05:00"})


# --- available_at_for_release_date ----------------------------------------------------------


@pytest.mark.parametrize(
    ("release_date", "expected"),
    [
        pytest.param(
            date(2026, 12, 1),
            datetime(2026, 12, 2, 4, 59, 59, 999999, tzinfo=UTC),
            id="winter-EST",
        ),
        pytest.param(
            date(2026, 7, 1),
            datetime(2026, 7, 2, 3, 59, 59, 999999, tzinfo=UTC),
            id="summer-EDT",
        ),
        pytest.param(
            date(2026, 3, 7),
            datetime(2026, 3, 8, 4, 59, 59, 999999, tzinfo=UTC),
            id="day-before-spring-forward",
        ),
        pytest.param(
            date(2026, 3, 8),
            datetime(2026, 3, 9, 3, 59, 59, 999999, tzinfo=UTC),
            id="spring-forward-day",
        ),
        pytest.param(
            date(2026, 11, 1),
            datetime(2026, 11, 2, 4, 59, 59, 999999, tzinfo=UTC),
            id="fall-back-day",
        ),
    ],
)
def test_release_date_is_available_at_end_of_local_day(
    release_date: date, expected: datetime
) -> None:
    assert available_at_for_release_date(release_date, NEW_YORK) == expected


@pytest.mark.parametrize(
    ("release_date", "zone", "expected"),
    [
        pytest.param(
            date(2025, 10, 30),
            ZoneInfo("Africa/Cairo"),
            # Clocks fall back from 24:00 to 23:00: the day's last instant is the *second* 23:59.
            datetime(2025, 10, 30, 21, 59, 59, 999999, tzinfo=UTC),
            id="cairo-fall-back-at-midnight",
        ),
        pytest.param(
            date(2026, 3, 28),
            ZoneInfo("America/Nuuk"),
            # Clocks spring forward over 23:59: the day ends just before the transition.
            datetime(2026, 3, 29, 0, 59, 59, 999999, tzinfo=UTC),
            id="nuuk-spring-forward-over-end-of-day",
        ),
    ],
)
def test_release_date_handles_transitions_at_midnight(
    release_date: date, zone: ZoneInfo, expected: datetime
) -> None:
    assert available_at_for_release_date(release_date, zone) == expected


def test_release_date_bracket_starts_at_the_start_of_the_local_day() -> None:
    # A zone whose clocks jump forward 24h at 00:30: only 00:00-00:30 of the day occurred.
    jumpy = ZoneInfo.from_file(io.BytesIO(_tzif_with_single_jump()), key="Test/Jump")

    available_at = available_at_for_release_date(date(2030, 6, 15), jumpy)

    local_wall_time = available_at.astimezone(jumpy).replace(tzinfo=None)
    assert local_wall_time == datetime(2030, 6, 15, 0, 29, 59, 999999)  # noqa: DTZ001 - wall time


def test_release_date_skipped_entirely_by_the_zone_is_rejected() -> None:
    # Samoa jumped across the date line: 2011-12-30 never occurred in Pacific/Apia.
    with pytest.raises(NonexistentLocalTimeError):
        available_at_for_release_date(date(2011, 12, 30), ZoneInfo("Pacific/Apia"))


def test_release_date_outside_the_representable_range_is_rejected() -> None:
    with pytest.raises(InstantOutOfRangeError):
        available_at_for_release_date(date.max, NEW_YORK)


def _is_last_instant_of_local_day(moment: datetime, day: date, zone: ZoneInfo) -> bool:
    later = [moment + step for step in (_MICROSECOND, timedelta(minutes=30), timedelta(hours=2))]
    return moment.astimezone(zone).date() == day and all(
        instant.astimezone(zone).date() > day for instant in later
    )


@pytest.mark.parametrize("zone", _TRICKY_ZONES, ids=str)
def test_every_release_date_ends_at_the_last_instant_of_its_local_day(zone: ZoneInfo) -> None:
    # Exhaustive sweep over recent years, which include each zone's real transition rules.
    day = date(2015, 1, 1)
    while day <= date(2027, 12, 31):
        available_at = available_at_for_release_date(day, zone)
        assert _is_last_instant_of_local_day(available_at, day, zone), (day, available_at)
        day += timedelta(days=1)


@given(_RELEASE_DATES, st.sampled_from(_ZONES + _TRICKY_ZONES))
def test_release_date_availability_is_the_last_instant_of_the_local_day(
    release_date: date, zone: ZoneInfo
) -> None:
    available_at = available_at_for_release_date(release_date, zone)

    assert available_at.tzinfo is UTC
    assert _is_last_instant_of_local_day(available_at, release_date, zone)


@given(_RELEASE_DATES, st.times(), st.integers(0, 1), st.sampled_from(_ZONES + _TRICKY_ZONES))
def test_no_instant_within_the_release_day_follows_availability(
    release_date: date, local_time: time, fold: int, zone: ZoneInfo
) -> None:
    # A24: a date-only release can never be eligible for a cutoff inside its own local day.
    instant_in_day = datetime.combine(release_date, local_time, tzinfo=zone).replace(fold=fold)
    assume(not _skipped_by_dst(instant_in_day))

    assert as_utc(instant_in_day) <= available_at_for_release_date(release_date, zone)


def test_release_availability_is_a_utc_datetime() -> None:
    available_at: UtcDateTime = available_at_for_release_date(date(2026, 12, 1), NEW_YORK)

    assert available_at.tzinfo is UTC


def _tzif_with_single_jump() -> bytes:
    """A version-1 TZif zone that jumps from UTC-12 to UTC+12 at 2030-06-15 00:30 local.

    Only 00:00-00:30 of 2030-06-15 ever occurs locally; the rest of the day is skipped.
    """
    transition = calendar.timegm((2030, 6, 15, 12, 30, 0))  # 00:30 at UTC-12
    abbreviations = b"M12\x00P12\x00"
    header = b"TZif" + b"\x00" + bytes(15) + struct.pack(">6l", 0, 0, 0, 1, 2, len(abbreviations))
    body = (
        struct.pack(">l", transition)
        + struct.pack(">B", 1)
        + struct.pack(">lBB", -12 * 3600, 0, 0)
        + struct.pack(">lBB", 12 * 3600, 0, 4)
        + abbreviations
    )
    return header + body


# --- Persisted enum values ------------------------------------------------------------------


def test_time_precision_values_are_stable() -> None:
    # These strings are persisted from S03; changing one requires a migration.
    assert [p.value for p in TimePrecision] == [
        "second",
        "minute",
        "hour",
        "day",
        "month",
        "quarter",
        "year",
    ]


def test_availability_confidence_values_are_stable() -> None:
    assert [c.value for c in AvailabilityConfidence] == [
        "verified",
        "publisher_stated",
        "conservative_estimate",
    ]


# --- local_instant: local wall times read from source text (S05) ---


def _wall(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    """A naive local wall time, as parsed from source text."""
    return datetime.combine(date(year, month, day), time(hour, minute))


def test_local_instant_converts_an_unambiguous_wall_time() -> None:
    assert local_instant(_wall(2026, 3, 16, 8, 30), NEW_YORK) == datetime(
        2026, 3, 16, 12, 30, tzinfo=UTC
    )


def test_local_instant_refuses_the_repeated_hour_when_clocks_fall_back() -> None:
    # 01:30 on 2026-11-01 happens at 05:30 UTC (EDT) and again at 06:30 UTC (EST).
    with pytest.raises(AmbiguousLocalTimeError, match="occurs twice"):
        local_instant(_wall(2026, 11, 1, 1, 30), NEW_YORK)


def test_local_instant_refuses_a_wall_time_skipped_when_clocks_spring_forward() -> None:
    with pytest.raises(NonexistentLocalTimeError):
        local_instant(_wall(2026, 3, 8, 2, 30), NEW_YORK)


@pytest.mark.parametrize("fold", [0, 1])
def test_local_instant_ignores_a_fold_set_on_the_input(fold: int) -> None:
    # The fold of a value parsed from text is not information from the source.
    with pytest.raises(AmbiguousLocalTimeError):
        local_instant(_wall(2026, 11, 1, 1, 30).replace(fold=fold), NEW_YORK)


def test_local_instant_refuses_an_aware_value() -> None:
    with pytest.raises(ValueError, match="naive wall time"):
        local_instant(datetime(2026, 3, 16, 8, 30, tzinfo=UTC), NEW_YORK)


def test_ambiguity_is_an_invalid_instant() -> None:
    assert issubclass(AmbiguousLocalTimeError, InvalidInstantError)


@given(
    wall_time=st.datetimes(min_value=_wall(1970, 1, 2, 0, 0), max_value=_wall(2100, 12, 30, 0, 0))
)
def test_local_instant_agrees_with_both_folds_whenever_it_answers(wall_time: datetime) -> None:
    try:
        instant = local_instant(wall_time, NEW_YORK)
    except (AmbiguousLocalTimeError, NonexistentLocalTimeError):
        return
    for fold in (0, 1):
        assert as_utc(wall_time.replace(tzinfo=NEW_YORK, fold=fold)) == instant


# --- iana_zone: portable zone names only (S05) ---


def test_an_iana_zone_name_gives_its_zone() -> None:
    assert iana_zone("America/New_York") is NEW_YORK


@pytest.mark.parametrize(
    "name", ["localtime", "posixrules", "Factory", "Eastern", "", "A" * 300, "../etc/passwd"]
)
def test_host_dependent_or_unknown_zone_names_are_refused(name: str) -> None:
    with pytest.raises(ValueError, match="IANA time zone name"):
        iana_zone(name)
