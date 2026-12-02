"""``observations`` table: the SQL implementation of the ``ObservationRepository`` port.

Append-only: this class has no update or delete, and the table's trigger refuses both.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from foresight_engine.evidence.records import (
    ObservationPeriod,
    ObservationStatus,
    ObservationVersion,
)
from foresight_engine.persistence.repositories._provenance import provenance_from, provenance_values
from foresight_engine.persistence.repositories._writes import insert_row
from foresight_engine.persistence.schema import ObservationRow


class SqlObservationRepository:
    """Observation versions, stored in ``observations``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def append(self, observation: ObservationVersion) -> None:
        insert_row(self._session, ObservationRow, _values(observation))

    def versions(self, series_id: UUID, period: ObservationPeriod) -> Sequence[ObservationVersion]:
        query = (
            select(ObservationRow)
            .where(
                ObservationRow.series_id == series_id,
                ObservationRow.period_start == period.start,
                ObservationRow.period_end == period.end,
            )
            .order_by(ObservationRow.version)
        )
        return [observation_from_row(row) for row in self._session.scalars(query)]


def _values(observation: ObservationVersion) -> dict[str, Any]:
    return {
        "id": observation.id,
        "series_id": observation.series_id,
        "period_start": observation.period.start,
        "period_end": observation.period.end,
        "version": observation.version,
        "status": observation.status,
        "value": observation.value,
        "unit": observation.unit,
        **provenance_values(observation.provenance),
    }


def observation_from_row(row: ObservationRow) -> ObservationVersion:
    """The domain record stored in ``row``."""
    return ObservationVersion(
        id=row.id,
        series_id=row.series_id,
        period=ObservationPeriod(row.period_start, row.period_end),
        version=row.version,
        status=ObservationStatus(row.status),
        value=row.value,
        unit=row.unit,
        provenance=provenance_from(row),
    )
