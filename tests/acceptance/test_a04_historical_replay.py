"""A04 — Historical replay (spec 18), observation half.

Expected: a later-ingested archival version is allowed only with verified availability and the
replay tag, and is excluded from live scores. S04 proves the retrieval part: such a version
comes out of the replay path only, tagged ``historical_replay``, and never out of the live path,
and a live-tagged result cannot hold it. Keeping replay forecasts out of live scores is S14 and
S19's half.

Synthetic scenario: an archive of vintages loaded on 2026-06-01, replayed at T = 2026-04-20.
The March 2026 value's first vintage is dated 2026-04-14 in the archive (verified, day
precision; PO decision Q-19). A second archived item has only a publisher-stated date.
"""

from collections.abc import Callable
from datetime import date

import pytest

from foresight_engine.core.timestamps import AvailabilityConfidence
from foresight_engine.evidence.as_of import observations_as_of
from foresight_engine.evidence.point_in_time import AsOfObservations, RetrievalMode
from foresight_engine.evidence.records import ObservationPeriod, ObservationVersion
from foresight_engine.persistence.repositories.point_in_time import SqlPointInTimeObservations
from tests.synthetic import SyntheticHistory, instant, release_on

Store = Callable[[list[ObservationVersion]], None]

_T = instant(2026, 4, 20, 12)
_ARCHIVE_LOADED = instant(2026, 6, 1)
_FEBRUARY_2026 = ObservationPeriod(date(2026, 2, 1), date(2026, 2, 28))


@pytest.fixture
def archive(history: SyntheticHistory, store: Store) -> dict[str, ObservationVersion]:
    versions = {
        "verified_vintage": history.value(
            release_on(date(2026, 4, 14), ingested_at=_ARCHIVE_LOADED), "310.2"
        ),
        "publisher_stated": history.value(
            release_on(
                date(2026, 3, 13),
                ingested_at=_ARCHIVE_LOADED,
                confidence=AvailabilityConfidence.PUBLISHER_STATED,
            ),
            "309.8",
            _FEBRUARY_2026,
        ),
    }
    store(history.versions)
    return versions


def test_a04_replay_admits_the_verified_archival_version_and_tags_the_result(
    archive: dict[str, ObservationVersion],
    history: SyntheticHistory,
    point_in_time: SqlPointInTimeObservations,
) -> None:
    replay = observations_as_of(
        point_in_time, history.series_id, _T, RetrievalMode.HISTORICAL_REPLAY
    )

    assert replay.observations == (archive["verified_vintage"],)
    assert replay.mode is RetrievalMode.HISTORICAL_REPLAY


def test_a04_replay_refuses_a_later_ingested_version_without_verified_availability(
    archive: dict[str, ObservationVersion],
    history: SyntheticHistory,
    point_in_time: SqlPointInTimeObservations,
) -> None:
    replay = observations_as_of(
        point_in_time, history.series_id, _T, RetrievalMode.HISTORICAL_REPLAY
    )

    assert replay.for_period(_FEBRUARY_2026) is None
    assert archive["publisher_stated"] not in replay.observations


@pytest.mark.usefixtures("archive")
def test_a04_the_live_path_never_returns_a_later_ingested_version(
    history: SyntheticHistory,
    point_in_time: SqlPointInTimeObservations,
) -> None:
    live = observations_as_of(point_in_time, history.series_id, _T, RetrievalMode.LIVE)

    assert live.observations == ()
    assert live.mode is RetrievalMode.LIVE


def test_a04_a_replayed_version_cannot_be_relabelled_as_live(
    archive: dict[str, ObservationVersion], history: SyntheticHistory
) -> None:
    with pytest.raises(ValueError, match="not eligible"):
        AsOfObservations(history.series_id, _T, RetrievalMode.LIVE, (archive["verified_vintage"],))


@pytest.mark.usefixtures("archive")
def test_a04_replay_never_admits_a_verified_version_before_its_availability(
    history: SyntheticHistory,
    point_in_time: SqlPointInTimeObservations,
) -> None:
    """Verification lets late ingestion in; it never moves availability earlier."""
    before_release = instant(2026, 4, 14, 12)

    replay = observations_as_of(
        point_in_time, history.series_id, before_release, RetrievalMode.HISTORICAL_REPLAY
    )

    assert replay.observations == ()
