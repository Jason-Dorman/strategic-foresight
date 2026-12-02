"""A24 — Withdrawal and date precision (spec 18).

Expected: the latest eligible tombstone suppresses an obsolete observation; date-only releases
cannot leak intraday.

A date-only release is available at the conservative end of its local day in the source's
time zone (spec 5.3). These tests check that end exactly, on ordinary days, across
daylight-saving changes, and in zones far from UTC, where reading the date as a UTC date would
leak the value hours early.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from foresight_engine.core.timestamps import UtcDateTime, as_utc
from foresight_engine.evidence.as_of import observations_as_of
from foresight_engine.evidence.point_in_time import RetrievalMode
from foresight_engine.evidence.records import ObservationVersion
from foresight_engine.persistence.repositories.point_in_time import SqlPointInTimeObservations
from tests.synthetic import NEW_YORK, SyntheticHistory, instant, release_at, release_on

Store = Callable[[list[ObservationVersion]], None]

_MICROSECOND = timedelta(microseconds=1)
_HONOLULU = ZoneInfo("Pacific/Honolulu")
_KIRITIMATI = ZoneInfo("Pacific/Kiritimati")
_LONG_AFTER = instant(2026, 12, 31)


def _before(moment: UtcDateTime) -> UtcDateTime:
    return UtcDateTime(moment - _MICROSECOND)


def _query(
    point_in_time: SqlPointInTimeObservations,
    history: SyntheticHistory,
    cutoff: UtcDateTime,
    mode: RetrievalMode = RetrievalMode.LIVE,
) -> tuple[ObservationVersion, ...]:
    return observations_as_of(point_in_time, history.series_id, cutoff, mode).observations


# --- Withdrawal ---

_RELEASED = instant(2026, 4, 14, 12, 30)
_WITHDRAWN = instant(2026, 5, 1, 14)


@pytest.mark.parametrize("mode", list(RetrievalMode))
def test_a24_an_eligible_tombstone_suppresses_the_obsolete_observation(
    history: SyntheticHistory,
    store: Store,
    point_in_time: SqlPointInTimeObservations,
    mode: RetrievalMode,
) -> None:
    original = history.value(release_at(_RELEASED), "310.2")
    history.withdrawal(release_at(_WITHDRAWN))
    store(history.versions)

    assert _query(point_in_time, history, _before(_WITHDRAWN), mode) == (original,)
    assert _query(point_in_time, history, _WITHDRAWN, mode) == ()


def test_a24_the_tombstone_wins_over_older_versions_however_many_there_are(
    history: SyntheticHistory, store: Store, point_in_time: SqlPointInTimeObservations
) -> None:
    history.value(release_at(_RELEASED), "310.2")
    history.value(release_at(instant(2026, 4, 20)), "310.4")
    history.withdrawal(release_at(_WITHDRAWN))
    store(history.versions)

    assert _query(point_in_time, history, _LONG_AFTER) == ()


def test_a24_a_tombstone_the_system_did_not_hold_yet_suppresses_nothing_live(
    history: SyntheticHistory, store: Store, point_in_time: SqlPointInTimeObservations
) -> None:
    original = history.value(release_at(_RELEASED), "310.2")
    ingested_later = instant(2026, 5, 3)
    history.withdrawal(release_at(_WITHDRAWN, ingested_at=ingested_later))
    store(history.versions)

    assert _query(point_in_time, history, _before(ingested_later)) == (original,)
    assert _query(point_in_time, history, ingested_later) == ()


def test_a24_a_republication_after_the_withdrawal_is_in_effect_again(
    history: SyntheticHistory, store: Store, point_in_time: SqlPointInTimeObservations
) -> None:
    history.value(release_at(_RELEASED), "310.2")
    history.withdrawal(release_at(_WITHDRAWN))
    republished = history.value(release_at(instant(2026, 5, 8)), "310.2")
    store(history.versions)

    assert _query(point_in_time, history, _LONG_AFTER) == (republished,)


# --- Date precision ---

_INGESTED_EARLY = instant(2026, 1, 1)
"""Ingested well before release (e.g. from a release calendar), so only availability decides."""


@dataclass(frozen=True)
class _DateOnlyCase:
    release_date: date
    zone: ZoneInfo
    end_of_day: datetime
    """The last instant of ``release_date`` in ``zone``, in UTC."""


@pytest.mark.parametrize(
    "case",
    [
        _DateOnlyCase(
            date(2026, 4, 14), NEW_YORK, datetime(2026, 4, 15, 3, 59, 59, 999999, tzinfo=UTC)
        ),
        # US daylight saving starts on 2026-03-08: the day ends at EDT (UTC-4).
        _DateOnlyCase(
            date(2026, 3, 8), NEW_YORK, datetime(2026, 3, 9, 3, 59, 59, 999999, tzinfo=UTC)
        ),
        # US daylight saving ends on 2026-11-01: the day ends at EST (UTC-5), 25 hours long.
        _DateOnlyCase(
            date(2026, 11, 1), NEW_YORK, datetime(2026, 11, 2, 4, 59, 59, 999999, tzinfo=UTC)
        ),
        # UTC-10: reading the date as a UTC date would leak the value ten hours early.
        _DateOnlyCase(
            date(2026, 4, 14), _HONOLULU, datetime(2026, 4, 15, 9, 59, 59, 999999, tzinfo=UTC)
        ),
        # UTC+14: the local day ends before the UTC date does.
        _DateOnlyCase(
            date(2026, 4, 14), _KIRITIMATI, datetime(2026, 4, 14, 9, 59, 59, 999999, tzinfo=UTC)
        ),
    ],
    ids=["new-york", "dst-start", "dst-end", "honolulu", "kiritimati"],
)
def test_a24_a_date_only_release_is_eligible_only_from_the_end_of_its_local_day(
    history: SyntheticHistory,
    store: Store,
    point_in_time: SqlPointInTimeObservations,
    case: _DateOnlyCase,
) -> None:
    provenance = release_on(case.release_date, ingested_at=_INGESTED_EARLY, zone=case.zone)
    release = history.value(provenance, "310.2")
    store(history.versions)
    end_of_day = as_utc(case.end_of_day)

    assert release.provenance.available_at == end_of_day
    assert _query(point_in_time, history, _before(end_of_day)) == ()
    assert _query(point_in_time, history, end_of_day) == (release,)


@pytest.mark.parametrize(
    "local_time",
    [
        datetime(2026, 4, 14, 0, 0, tzinfo=NEW_YORK),
        datetime(2026, 4, 14, 8, 30, tzinfo=NEW_YORK),
        datetime(2026, 4, 14, 23, 59, 59, 999998, tzinfo=NEW_YORK),
    ],
    ids=["local-midnight", "usual-release-time", "microsecond-before-end-of-day"],
)
@pytest.mark.parametrize("mode", list(RetrievalMode))
def test_a24_a_date_only_release_never_leaks_into_its_own_day(
    history: SyntheticHistory,
    store: Store,
    point_in_time: SqlPointInTimeObservations,
    local_time: datetime,
    mode: RetrievalMode,
) -> None:
    history.value(release_on(date(2026, 4, 14), ingested_at=_INGESTED_EARLY), "310.2")
    store(history.versions)

    assert _query(point_in_time, history, as_utc(local_time), mode) == ()


def test_a24_a_date_only_withdrawal_takes_effect_at_the_end_of_its_day(
    history: SyntheticHistory, store: Store, point_in_time: SqlPointInTimeObservations
) -> None:
    original = history.value(release_at(_RELEASED), "310.2")
    tombstone = history.withdrawal(release_on(date(2026, 5, 1), ingested_at=_INGESTED_EARLY))
    store(history.versions)
    takes_effect = tombstone.provenance.available_at
    assert takes_effect is not None

    assert _query(point_in_time, history, _before(takes_effect)) == (original,)
    assert _query(point_in_time, history, takes_effect) == ()
