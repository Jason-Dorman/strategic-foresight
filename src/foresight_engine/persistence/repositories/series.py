"""``series`` table: the SQL implementation of the ``SeriesRepository`` port."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from foresight_engine.evidence.records import Cadence, Series, Transform
from foresight_engine.persistence.repositories._writes import insert_row
from foresight_engine.persistence.schema import SeriesRow


class SqlSeriesRepository:
    """Configured time series, stored in ``series``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, series: Series) -> None:
        insert_row(self._session, SeriesRow, _values(series))

    def find(self, source_id: UUID, upstream_key: str) -> Series | None:
        query = select(SeriesRow).where(
            SeriesRow.source_id == source_id, SeriesRow.upstream_key == upstream_key
        )
        row = self._session.scalars(query).one_or_none()
        return None if row is None else _series_from(row)


def _values(series: Series) -> dict[str, Any]:
    return {
        "id": series.id,
        "source_id": series.source_id,
        "upstream_key": series.upstream_key,
        "title": series.title,
        "frequency": series.frequency,
        "unit": series.unit,
        "geography": series.geography,
        # Sorted, so equal sets are stored identically.
        "allowed_transforms": sorted(series.allowed_transforms),
    }


def _series_from(row: SeriesRow) -> Series:
    return Series(
        id=row.id,
        source_id=row.source_id,
        upstream_key=row.upstream_key,
        title=row.title,
        frequency=Cadence(row.frequency),
        unit=row.unit,
        geography=row.geography,
        allowed_transforms=frozenset(Transform(item) for item in row.allowed_transforms),
    )
