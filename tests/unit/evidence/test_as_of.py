"""The as-of query sends each mode down its own code path, and tags the result with it."""

from uuid import UUID

import pytest

from foresight_engine.core.timestamps import UtcDateTime
from foresight_engine.evidence.as_of import observations_as_of
from foresight_engine.evidence.point_in_time import AsOfObservations, RetrievalMode
from tests.synthetic import instant

_SERIES = UUID(int=7)
_T = instant(2026, 4, 10, 12)


class _RecordingStore:
    """A fake ``PointInTimeObservations`` that records which path was taken."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, UUID, UtcDateTime]] = []

    def live(self, series_id: UUID, cutoff: UtcDateTime) -> AsOfObservations:
        self.calls.append(("live", series_id, cutoff))
        return AsOfObservations(series_id, cutoff, RetrievalMode.LIVE, ())

    def historical_replay(self, series_id: UUID, cutoff: UtcDateTime) -> AsOfObservations:
        self.calls.append(("historical_replay", series_id, cutoff))
        return AsOfObservations(series_id, cutoff, RetrievalMode.HISTORICAL_REPLAY, ())


@pytest.mark.parametrize("mode", list(RetrievalMode))
def test_each_mode_takes_its_own_path_and_the_result_carries_the_mode(
    mode: RetrievalMode,
) -> None:
    store = _RecordingStore()

    result = observations_as_of(store, _SERIES, _T, mode)

    assert store.calls == [(mode.value, _SERIES, _T)]
    assert result.mode is mode
