"""As-of observation queries: the SQL implementation of ``PointInTimeObservations`` (spec 10.3).

One statement per query, so the result comes from one consistent snapshot::

    SELECT * FROM (
        SELECT DISTINCT ON (period_start, period_end) *
        FROM observations
        WHERE series_id = :series_id AND <eligibility at :cutoff>
        ORDER BY period_start, period_end, available_at DESC, vintage_at DESC NULLS LAST,
                 ingested_at DESC, version DESC
    ) AS latest
    WHERE status <> 'withdrawn'
    ORDER BY period_start, period_end

The inner query picks the latest eligible version of each period *before* the status filter,
so a tombstone suppresses older versions. The eligibility clauses and the order mirror
:mod:`foresight_engine.evidence.point_in_time`, which is the reference;
``tests/integration/persistence/test_point_in_time_observations.py`` checks that they agree.
The live and replay clauses are separate functions: replay is a separate code path.
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from foresight_engine.core.timestamps import AvailabilityConfidence, UtcDateTime, as_utc
from foresight_engine.evidence.point_in_time import AsOfObservations, RetrievalMode
from foresight_engine.evidence.records import ObservationStatus
from foresight_engine.persistence.repositories.observations import observation_from_row
from foresight_engine.persistence.schema import ObservationRow


class SqlPointInTimeObservations:
    """As-of views of the ``observations`` table. Read-only."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def live(self, series_id: UUID, cutoff: UtcDateTime) -> AsOfObservations:
        """Raises ``InvalidInstantError`` (e.g. ``NaiveDatetimeError``) for a cutoff that is not
        an instant, before querying."""
        instant = as_utc(cutoff)
        rows = self._latest_per_period(series_id, _live_eligibility(instant))
        return _as_of(series_id, instant, RetrievalMode.LIVE, rows)

    def historical_replay(self, series_id: UUID, cutoff: UtcDateTime) -> AsOfObservations:
        """Raises ``InvalidInstantError`` (e.g. ``NaiveDatetimeError``) for a cutoff that is not
        an instant, before querying."""
        instant = as_utc(cutoff)
        rows = self._latest_per_period(series_id, _replay_eligibility(instant))
        return _as_of(series_id, instant, RetrievalMode.HISTORICAL_REPLAY, rows)

    def _latest_per_period(
        self, series_id: UUID, eligible: ColumnElement[bool]
    ) -> Sequence[ObservationRow]:
        row = ObservationRow
        latest = (
            select(row)
            .where(row.series_id == series_id, eligible)
            .ext(distinct_on(row.period_start, row.period_end))
            .order_by(
                row.period_start,
                row.period_end,
                row.available_at.desc(),
                row.vintage_at.desc().nulls_last(),
                row.ingested_at.desc(),
                row.version.desc(),
            )
            .subquery("latest")
        )
        chosen = aliased(ObservationRow, latest)
        query = (
            select(chosen)
            .where(chosen.status != ObservationStatus.WITHDRAWN)
            .order_by(chosen.period_start, chosen.period_end)
        )
        return self._session.scalars(query).all()


def _live_eligibility(cutoff: UtcDateTime) -> ColumnElement[bool]:
    """``available_at <= T AND ingested_at <= T``; a null ``available_at`` never qualifies."""
    row = ObservationRow
    return and_(
        row.available_at.is_not(None),
        row.available_at <= cutoff,
        row.ingested_at <= cutoff,
    )


def _replay_eligibility(cutoff: UtcDateTime) -> ColumnElement[bool]:
    """Available by T; ingested by T, or else availability verified (PO decision Q-18)."""
    row = ObservationRow
    return and_(
        row.available_at.is_not(None),
        row.available_at <= cutoff,
        or_(
            row.ingested_at <= cutoff,
            row.availability_confidence == AvailabilityConfidence.VERIFIED,
        ),
    )


def _as_of(
    series_id: UUID, cutoff: UtcDateTime, mode: RetrievalMode, rows: Sequence[ObservationRow]
) -> AsOfObservations:
    return AsOfObservations(
        series_id=series_id,
        cutoff=cutoff,
        mode=mode,
        observations=tuple(observation_from_row(row) for row in rows),
    )
