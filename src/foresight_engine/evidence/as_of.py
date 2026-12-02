"""The as-of observation query, which takes a cutoff and a mode (spec 5.3, 11).

This is the one place where a requested :class:`RetrievalMode` chooses a code path. Everything
below it calls :meth:`PointInTimeObservations.live` or
:meth:`PointInTimeObservations.historical_replay` explicitly.
"""

from uuid import UUID

from foresight_engine.core.timestamps import UtcDateTime
from foresight_engine.evidence.point_in_time import AsOfObservations, RetrievalMode
from foresight_engine.evidence.repositories import PointInTimeObservations


def observations_as_of(
    store: PointInTimeObservations, series_id: UUID, cutoff: UtcDateTime, mode: RetrievalMode
) -> AsOfObservations:
    """The series ``series_id`` as eligible at ``cutoff`` under ``mode``, tagged with ``mode``.

    Validating ``cutoff`` against the clock (a live cutoff must not be in the future) is the
    caller's job, because only the caller knows what the cutoff is for (spec 11).
    """
    queries = {
        RetrievalMode.LIVE: store.live,
        RetrievalMode.HISTORICAL_REPLAY: store.historical_replay,
    }
    return queries[mode](series_id, cutoff)
