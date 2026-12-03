"""UTC-only timestamps and the vocabulary of time semantics (spec 5.2-5.3, GLOSSARY "Time").

Every timestamp in the system is a timezone-aware ``datetime`` in UTC. A naive datetime is
rejected rather than given a guessed zone: guessing is how information from the future leaks
into a forecast. The original timestamp text and its precision are recorded separately.

Assumption: release dates map to timezones through IANA names (``zoneinfo``); the ``tzdata``
package supplies the database where the operating system does not.
"""

from datetime import UTC, date, datetime, time, timedelta, tzinfo
from enum import StrEnum
from functools import cache
from importlib.resources import files
from typing import Annotated, NewType
from zoneinfo import ZoneInfo

from pydantic import AfterValidator

UtcDateTime = NewType("UtcDateTime", datetime)
"""A timezone-aware ``datetime`` whose ``tzinfo`` is UTC. Construct one with :func:`as_utc`."""


class InvalidInstantError(ValueError):
    """A datetime that does not denote exactly one representable instant.

    A ``ValueError`` so that pydantic reports it as a validation error.
    """


class NaiveDatetimeError(InvalidInstantError):
    """A datetime without timezone information reached code that requires an instant."""


class NonexistentLocalTimeError(InvalidInstantError):
    """A local time that a daylight-saving transition skipped, so it denotes no instant."""


class InstantOutOfRangeError(InvalidInstantError):
    """The instant falls outside the range ``datetime`` can represent in UTC."""


class AmbiguousLocalTimeError(InvalidInstantError):
    """A local time that occurs twice because clocks fell back, so it denotes two instants."""


def as_utc(value: datetime) -> UtcDateTime:
    """Return the same instant expressed in UTC.

    An ambiguous local time (repeated when clocks fall back) is resolved by its ``fold``
    attribute, which is an explicit choice. Code that builds local datetimes from source text
    uses :func:`local_instant` instead, which refuses the ambiguity.

    Raises:
        NaiveDatetimeError: ``value`` has no timezone, so the instant it denotes is unknown.
        NonexistentLocalTimeError: ``value`` lies in a daylight-saving gap and never occurred.
        InstantOutOfRangeError: the instant cannot be represented in UTC.
    """
    if value.utcoffset() is None:
        raise NaiveDatetimeError(
            f"datetime {value.isoformat()} has no timezone; refusing to guess one"
        )
    utc_value = _to_utc(value)
    if _was_skipped(value, utc_value):
        raise NonexistentLocalTimeError(
            f"local time {value.replace(tzinfo=None).isoformat()} in {value.tzinfo} was skipped "
            "by a daylight-saving transition; refusing to guess an instant"
        )
    return UtcDateTime(utc_value)


def _to_utc(value: datetime) -> datetime:
    try:
        return value.astimezone(UTC)
    except OverflowError as error:
        raise InstantOutOfRangeError(
            f"datetime {value.isoformat()} is outside the representable range in UTC"
        ) from error


def _was_skipped(value: datetime, utc_value: datetime) -> bool:
    """True when converting back from UTC does not reproduce the same local wall time."""
    round_trip = _local_date_time(utc_value, value.tzinfo)
    return round_trip != value.replace(tzinfo=None, fold=0)


def _local_date_time(instant: datetime, zone: tzinfo | None) -> datetime:
    """Naive local wall time of ``instant`` in ``zone`` (fold cleared, for comparisons)."""
    try:
        return instant.astimezone(zone).replace(tzinfo=None, fold=0)
    except OverflowError as error:
        raise InstantOutOfRangeError(
            f"{instant.isoformat()} has no local time in {zone}"
        ) from error


def local_instant(wall_time: datetime, zone: tzinfo) -> UtcDateTime:
    """The one instant that the naive local ``wall_time`` denotes in ``zone``.

    For local times read from source text, where nothing says which of two repeated instants
    was meant. Python's default (``fold=0``, the earlier one) would be a guess, and a guess
    that is an hour early can leak a release into a cutoff before it happened.

    Raises:
        ValueError: ``wall_time`` already carries a timezone; use :func:`as_utc` for it.
        NonexistentLocalTimeError: a daylight-saving transition skipped ``wall_time``.
        AmbiguousLocalTimeError: ``wall_time`` occurs twice in ``zone`` (clocks fell back).
        InstantOutOfRangeError: the instant cannot be represented in UTC.
    """
    if wall_time.tzinfo is not None:
        raise ValueError("local_instant() takes a naive wall time and the zone it was read in")
    earlier = as_utc(wall_time.replace(tzinfo=zone, fold=0))
    later = as_utc(wall_time.replace(tzinfo=zone, fold=1))
    if earlier != later:
        raise AmbiguousLocalTimeError(
            f"local time {wall_time.isoformat()} occurs twice in {zone} (clocks fell back); "
            "refusing to guess which instant was meant"
        )
    return earlier


UtcDateTimeField = Annotated[UtcDateTime, AfterValidator(as_utc)]
"""Pydantic field type: parses ISO 8601, rejects naive values and normalises to UTC."""


class TimePrecision(StrEnum):
    """Granularity a source actually provides for a timestamp. Values are persisted."""

    SECOND = "second"
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"
    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"


class AvailabilityConfidence(StrEnum):
    """Where an ``available_at`` value came from. Values are persisted.

    This records the *source* of the time, not its precision: precision is ``TimePrecision``.
    A date-only record from the authority or an archive is ``VERIFIED`` with day precision and
    a conservative end-of-day ``available_at`` (PO decision Q-19).

    An availability that cannot be established at all is stored as a null ``available_at``,
    which makes the item ineligible for live forecasting (spec 5.3). Historical replay admits a
    version ingested after its cutoff only when it is ``VERIFIED`` (Q-18).
    """

    VERIFIED = "verified"
    """From the publishing authority or an archival record, e.g. an ALFRED vintage date."""

    PUBLISHER_STATED = "publisher_stated"
    """Time the source claims it published; not independently verified."""

    CONSERVATIVE_ESTIMATE = "conservative_estimate"
    """Derived conservatively from data that is neither the authority's nor an archive's, e.g.
    the end of the day a third party dated an item."""


_MICROSECOND = timedelta(microseconds=1)


def available_at_for_release_date(release_date: date, zone: ZoneInfo) -> UtcDateTime:
    """Conservative availability for a release known only by its local date (spec 5.3).

    Returns the last instant whose local date in ``zone`` is ``release_date``, so the release is
    never eligible for a cutoff inside its own local day (acceptance test A24). Record it with
    ``TimePrecision.DAY`` and the confidence of the date itself: ``VERIFIED`` for a date from the
    authority or an archive, otherwise ``PUBLISHER_STATED`` or ``CONSERVATIVE_ESTIMATE`` (Q-19).

    Daylight-saving transitions at the end of the day are handled exactly:

    * clocks falling back at midnight repeat 23:59:59.999999; the *later* occurrence is used;
    * clocks springing forward over 23:59:59.999999; the day ends just before the transition.

    Raises:
        NonexistentLocalTimeError: the zone skipped ``release_date`` entirely (e.g. Samoa,
            2011-12-30), so no release can have happened on it.
        InstantOutOfRangeError: the end of the day cannot be represented in UTC.
    """
    end_of_day = datetime.combine(release_date, time.max, tzinfo=zone)
    later = _to_utc(end_of_day.replace(fold=1))  # the later instant if 23:59:59.999999 repeats
    if not _was_skipped(end_of_day, later):
        return UtcDateTime(later)
    # 23:59:59.999999 was skipped, so the day ends just before a forward jump. Bracket it from
    # the start of the day (on the date) to the old-offset reading of 23:59:59.999999 (after it).
    start_of_day = datetime.combine(release_date, time.min, tzinfo=zone)
    first_instant = _to_utc(start_of_day)  # fold=0: the earlier instant if midnight repeats
    if _was_skipped(start_of_day, first_instant):
        # Both ends of the day fall in the gap, so the whole date was skipped. (Assumes no zone
        # has two forward jumps on one date, which holds for all of tzdata.)
        raise NonexistentLocalTimeError(f"{release_date} never occurred in {zone}")
    return _last_instant_on_local_date(
        release_date, zone, on_date=first_instant, after_date=_to_utc(end_of_day.replace(fold=0))
    )


def _last_instant_on_local_date(
    local_date: date, zone: ZoneInfo, *, on_date: datetime, after_date: datetime
) -> UtcDateTime:
    """Bisect to the microsecond for the last instant whose local date is ``local_date``.

    Requires ``on_date`` to fall on ``local_date`` and ``after_date`` to fall after it, with the
    local date changing exactly once in between (true inside one transition bracket).
    """
    while after_date - on_date > _MICROSECOND:
        middle = on_date + (after_date - on_date) // 2
        if _local_date_time(middle, zone).date() == local_date:
            on_date = middle
        else:
            after_date = middle
    return UtcDateTime(on_date)


HOST_DEPENDENT_ZONE_NAMES = frozenset({"localtime", "posixrules", "Factory"})  # see below
"""Names ``zoneinfo`` can load that are not real zones: ``localtime`` is the host's own zone,
so the same text would mean different instants on different machines, and ``Factory`` (which
the ``tzdata`` list includes) means "no zone set"."""


def iana_zone(name: str) -> ZoneInfo:
    """The IANA time zone ``name``, refusing names that aren't portable zone names.

    Raises:
        ValueError: ``name`` is not one of the IANA zones in the installed time zone database,
            or is host-dependent (:data:`HOST_DEPENDENT_ZONE_NAMES`). The message never repeats
            the name, which may come from a source.
    """
    if name in HOST_DEPENDENT_ZONE_NAMES or name not in _iana_zone_names():
        raise ValueError("must be an IANA time zone name such as America/New_York")
    return ZoneInfo(name)


@cache
def _iana_zone_names() -> frozenset[str]:
    """The zone names of the pinned ``tzdata`` package, read once from its own zone list.

    Taken from the package, not from ``available_timezones()``, whose answer also depends on
    the host's ``/usr/share/zoneinfo``: a name accepted on one host must load on every host.
    Cached for the process like ``zoneinfo``'s own cache: it is static package data, not state,
    so it is not injected (an accepted exception to CLAUDE.md rule 1).
    """
    return frozenset(files("tzdata").joinpath("zones").read_text(encoding="utf-8").split())
