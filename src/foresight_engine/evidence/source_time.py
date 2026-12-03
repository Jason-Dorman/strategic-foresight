"""Parsing timestamps exactly as sources write them (spec 5.2, 5.3; CLAUDE.md invariant 1).

A source timestamp becomes a :class:`ParsedTimestamp`: the instant in UTC, the text exactly as
written, its precision, and the zone used to read it when the text carried no offset.

Accepted forms (anything else is refused, never guessed):

* ISO 8601 date: ``2026-03-16``. Precision ``day``. The instant is the conservative end of that
  day in the zone (:func:`available_at_for_release_date`), so a date-only value can never fall
  inside its own day (spec 5.3, A24).
* ISO 8601 date and time: ``2026-03-16T08:30``, ``2026-03-16 08:30:00.5``, with ``Z`` or an
  offset such as ``-04:00`` / ``-0400``, or without one. Precision ``minute`` without seconds,
  otherwise ``second``.
* RFC 5322 (RSS ``pubDate``, HTTP ``Date``): ``Mon, 16 Mar 2026 08:30:00 -0400``. A four-digit
  year and either a numeric offset or one of the RFC's zone names (``UT``, ``GMT``, ``Z``,
  ``EST`` … ``PDT``) are required. ``-0000`` means UTC with the local zone unknown (RFC 5322
  3.3). A stated weekday must match the date.

A local time without an offset is read in the zone given, through :func:`local_instant`: a time
skipped by daylight saving raises ``NonexistentLocalTimeError``, and a time repeated when clocks
fall back raises ``AmbiguousLocalTimeError``. It is never resolved by Python's default
``fold=0``. A source states which offset it means by writing the offset in the text.

Limitations: no week dates, ordinal dates, month-only or hour-only forms, and no sub-second
precision (a fraction is kept in the instant, but the precision recorded is ``second``).
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from foresight_engine.core.timestamps import (
    TimePrecision,
    UtcDateTime,
    as_utc,
    available_at_for_release_date,
    local_instant,
)

MAX_TIMESTAMP_LENGTH = 64
"""Longest timestamp text accepted. Source text is untrusted; real timestamps are far shorter."""


class UnsupportedTimestampError(ValueError):
    """The text is not one of the accepted forms, or names a date or time that doesn't exist.

    The message never repeats the text: it is untrusted source content.
    """


@dataclass(frozen=True)
class ParsedTimestamp:
    """A source timestamp, parsed."""

    text: str
    """The timestamp exactly as the source wrote it."""
    instant: UtcDateTime
    """The instant it denotes; for a date-only text, the conservative end of that local day."""
    precision: TimePrecision
    zone: ZoneInfo | None
    """The zone used to read the text, or ``None`` when the text carried its own offset."""


_ISO = re.compile(
    r"(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})"
    r"(?:[T ](?P<hour>\d{2}):(?P<minute>\d{2})"
    r"(?::(?P<second>\d{2})(?:\.(?P<fraction>\d{1,6}))?)?"
    r"(?P<offset>Z|[+-]\d{2}:?\d{2})?)?",
    re.ASCII,
)
_RFC_5322 = re.compile(
    r"(?:(?P<weekday>[A-Za-z]{3}),\s*)?(?P<day>\d{1,2})\s+(?P<month>[A-Za-z]{3})\s+"
    r"(?P<year>\d{4})\s+(?P<hour>\d{2}):(?P<minute>\d{2})(?::(?P<second>\d{2}))?\s+"
    r"(?P<zone>[+-]\d{4}|[A-Za-z]{1,3})",
    re.ASCII,
)
_MAX_OFFSET_HOURS = 23
_MAX_OFFSET_MINUTES = 59
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_RFC_5322_ZONE_HOURS = {
    "ut": 0,
    "gmt": 0,
    "z": 0,
    "est": -5,
    "edt": -4,
    "cst": -6,
    "cdt": -5,
    "mst": -7,
    "mdt": -6,
    "pst": -8,
    "pdt": -7,
}


def parse_source_timestamp(text: str, zone: ZoneInfo) -> ParsedTimestamp:
    """Parse ``text`` as written by a source whose local times are in ``zone``.

    Raises:
        UnsupportedTimestampError: the text is too long, in no accepted form, or names a date
            or time that doesn't exist (e.g. 2026-02-30, 24:00).
        NonexistentLocalTimeError: a local time skipped by a daylight-saving transition, or a
            date the zone skipped entirely.
        AmbiguousLocalTimeError: a local time that occurs twice because clocks fell back.
        InstantOutOfRangeError: the instant cannot be represented in UTC.
    """
    stripped = text.strip()
    if len(stripped) > MAX_TIMESTAMP_LENGTH:
        raise UnsupportedTimestampError(
            f"timestamp text is longer than {MAX_TIMESTAMP_LENGTH} characters"
        )
    iso = _ISO.fullmatch(stripped)
    if iso is not None:
        return _from_iso(text, iso, zone)
    rfc = _RFC_5322.fullmatch(stripped)
    if rfc is not None:
        return _from_rfc_5322(text, rfc)
    raise UnsupportedTimestampError("timestamp text is not an accepted ISO 8601 or RFC 5322 form")


def _from_iso(text: str, match: re.Match[str], zone: ZoneInfo) -> ParsedTimestamp:
    day = _date(int(match["year"]), int(match["month"]), int(match["day"]))
    if match["hour"] is None:
        return ParsedTimestamp(
            text, available_at_for_release_date(day, zone), TimePrecision.DAY, zone
        )
    wall_time = _wall_time(day, match["hour"], match["minute"], match["second"], match["fraction"])
    precision = TimePrecision.MINUTE if match["second"] is None else TimePrecision.SECOND
    offset = match["offset"]
    if offset is None:
        return ParsedTimestamp(text, local_instant(wall_time, zone), precision, zone)
    stated = wall_time.replace(tzinfo=_iso_offset(offset))
    return ParsedTimestamp(text, as_utc(stated), precision, None)


def _from_rfc_5322(text: str, match: re.Match[str]) -> ParsedTimestamp:
    month = _index_of(match["month"], _MONTHS, "month name") + 1
    day = _date(int(match["year"]), month, int(match["day"]))
    weekday = match["weekday"]
    if weekday is not None and _index_of(weekday, _WEEKDAYS, "weekday") != day.weekday():
        raise UnsupportedTimestampError("the stated weekday does not match the date")
    wall_time = _wall_time(day, match["hour"], match["minute"], match["second"], None)
    precision = TimePrecision.MINUTE if match["second"] is None else TimePrecision.SECOND
    stated = wall_time.replace(tzinfo=_rfc_5322_zone(match["zone"]))
    return ParsedTimestamp(text, as_utc(stated), precision, None)


def _date(year: int, month: int, day: int) -> date:
    try:
        return date(year, month, day)
    except ValueError as error:
        raise UnsupportedTimestampError("timestamp names a date that does not exist") from error


def _wall_time(
    day: date, hour: str, minute: str, second: str | None, fraction: str | None
) -> datetime:
    microsecond = 0 if fraction is None else int(fraction.ljust(6, "0"))
    try:
        return datetime.combine(day, time(int(hour), int(minute), int(second or 0), microsecond))
    except ValueError as error:
        raise UnsupportedTimestampError("timestamp names a time that does not exist") from error


def _iso_offset(text: str) -> timezone:
    if text == "Z":
        return UTC
    digits = text[1:].replace(":", "")
    return _fixed_offset(text[0], int(digits[:2]), int(digits[2:]))


def _rfc_5322_zone(text: str) -> timezone:
    if text[0] in "+-":
        # "-0000" denotes UTC with the local zone unknown (RFC 5322 3.3); the offset is still 0.
        return _fixed_offset(text[0], int(text[1:3]), int(text[3:]))
    hours = _RFC_5322_ZONE_HOURS.get(text.lower())
    if hours is None:
        raise UnsupportedTimestampError("timestamp names a time zone RFC 5322 doesn't define")
    return timezone(timedelta(hours=hours))


def _fixed_offset(sign: str, hours: int, minutes: int) -> timezone:
    if hours > _MAX_OFFSET_HOURS or minutes > _MAX_OFFSET_MINUTES:
        raise UnsupportedTimestampError("timestamp has an out-of-range UTC offset")
    offset = timedelta(hours=hours, minutes=minutes)
    return timezone(-offset if sign == "-" else offset)


def _index_of(name: str, names: tuple[str, ...], kind: str) -> int:
    try:
        return names.index(name.lower())
    except ValueError as error:
        raise UnsupportedTimestampError(f"timestamp has an unknown {kind}") from error
