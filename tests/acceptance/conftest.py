"""Acceptance-test fixtures (spec 18): a registered synthetic series in a rolled-back session.

The database fixtures come from ``tests/integration/database_fixtures.py``; any test that uses
them is marked ``integration`` by ``tests/conftest.py``.
"""

from collections.abc import Callable
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.evidence.records import ObservationVersion
from foresight_engine.persistence.repositories.observations import SqlObservationRepository
from foresight_engine.persistence.repositories.point_in_time import SqlPointInTimeObservations
from foresight_engine.persistence.repositories.series import SqlSeriesRepository
from foresight_engine.persistence.repositories.sources import SqlSourceRepository
from tests.synthetic import SyntheticHistory, a_series, a_source


@pytest.fixture
def series_id(session: Session) -> UUID:
    ids = SequentialIdGenerator(start=9000)
    source = a_source(ids.new_id(), key="syn-statistics-office")
    series = a_series(ids.new_id(), source.id, upstream_key="syn-CPI")
    SqlSourceRepository(session).add(source)
    SqlSeriesRepository(session).add(series)
    return series.id


@pytest.fixture
def history(series_id: UUID) -> SyntheticHistory:
    return SyntheticHistory(series_id, SequentialIdGenerator(start=9100))


@pytest.fixture
def observations(session: Session) -> SqlObservationRepository:
    return SqlObservationRepository(session)


@pytest.fixture
def point_in_time(session: Session) -> SqlPointInTimeObservations:
    return SqlPointInTimeObservations(session)


@pytest.fixture
def store(observations: SqlObservationRepository) -> Callable[[list[ObservationVersion]], None]:
    """Append versions as central ingestion would."""

    def append_all(versions: list[ObservationVersion]) -> None:
        for version in versions:
            observations.append(version)

    return append_all
