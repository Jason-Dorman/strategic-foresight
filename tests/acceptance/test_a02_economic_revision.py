"""A02 — Economic revision (spec 18).

Expected: the original observation remains; a live or as-of query before the revision's
availability cannot return the revision.

Synthetic scenario: a monthly index for March 2026 is first released on 2026-04-14 at 08:30
New York time and revised on 2026-05-12 at 08:30. The revision is ingested five minutes after
it is published.
"""

from collections.abc import Callable
from datetime import datetime, timedelta

import pytest

from foresight_engine.core.timestamps import UtcDateTime, as_utc
from foresight_engine.evidence.as_of import observations_as_of
from foresight_engine.evidence.point_in_time import RetrievalMode
from foresight_engine.evidence.records import ObservationVersion
from foresight_engine.persistence.repositories.observations import SqlObservationRepository
from foresight_engine.persistence.repositories.point_in_time import SqlPointInTimeObservations
from tests.synthetic import MARCH_2026, NEW_YORK, SyntheticHistory, release_at

Store = Callable[[list[ObservationVersion]], None]

_FIRST_RELEASE = as_utc(datetime(2026, 4, 14, 8, 30, tzinfo=NEW_YORK))
_REVISED = as_utc(datetime(2026, 5, 12, 8, 30, tzinfo=NEW_YORK))
_REVISION_INGESTED = UtcDateTime(_REVISED + timedelta(minutes=5))
_MICROSECOND = timedelta(microseconds=1)


@pytest.fixture
def revised(
    history: SyntheticHistory, store: Store
) -> tuple[ObservationVersion, ObservationVersion]:
    original = history.value(release_at(_FIRST_RELEASE), "310.2")
    revision = history.value(release_at(_REVISED, ingested_at=_REVISION_INGESTED), "310.6")
    store(history.versions)
    return original, revision


def test_a02_the_original_observation_remains_after_the_revision(
    revised: tuple[ObservationVersion, ObservationVersion],
    observations: SqlObservationRepository,
) -> None:
    original, revision = revised

    assert observations.versions(original.series_id, MARCH_2026) == [original, revision]


@pytest.mark.parametrize(
    "cutoff",
    [
        _FIRST_RELEASE,
        UtcDateTime(_REVISED - timedelta(days=1)),
        UtcDateTime(_REVISED - _MICROSECOND),
    ],
    ids=["at-first-release", "day-before-revision", "microsecond-before-revision"],
)
@pytest.mark.parametrize("mode", list(RetrievalMode))
def test_a02_a_query_before_the_revision_is_available_returns_the_original(
    revised: tuple[ObservationVersion, ObservationVersion],
    point_in_time: SqlPointInTimeObservations,
    cutoff: UtcDateTime,
    mode: RetrievalMode,
) -> None:
    original, _ = revised

    result = observations_as_of(point_in_time, original.series_id, cutoff, mode)

    assert result.observations == (original,)


def test_a02_live_keeps_the_original_until_the_revision_is_ingested(
    revised: tuple[ObservationVersion, ObservationVersion],
    point_in_time: SqlPointInTimeObservations,
) -> None:
    """Published but not yet held by the system: a live forecast could not have seen it."""
    original, _ = revised
    cutoff = UtcDateTime(_REVISION_INGESTED - _MICROSECOND)

    result = observations_as_of(point_in_time, original.series_id, cutoff, RetrievalMode.LIVE)

    assert result.observations == (original,)


def test_a02_once_available_and_ingested_the_revision_supersedes_the_original(
    revised: tuple[ObservationVersion, ObservationVersion],
    point_in_time: SqlPointInTimeObservations,
) -> None:
    original, revision = revised

    result = observations_as_of(
        point_in_time, original.series_id, _REVISION_INGESTED, RetrievalMode.LIVE
    )

    assert result.observations == (revision,)


def test_a02_before_the_first_release_nothing_is_returned(
    revised: tuple[ObservationVersion, ObservationVersion],
    point_in_time: SqlPointInTimeObservations,
) -> None:
    original, _ = revised
    cutoff = UtcDateTime(_FIRST_RELEASE - _MICROSECOND)

    result = observations_as_of(point_in_time, original.series_id, cutoff, RetrievalMode.LIVE)

    assert result.observations == ()
