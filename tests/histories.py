"""Hypothesis strategies for synthetic observation histories (point-in-time property tests).

Instants come from a small grid, so generated histories are full of the cases that matter:
equal availability, equal ingestion, cutoffs exactly on a version's instants and one
microsecond before them, versions ingested before they became available and long after,
unknown availability, and tombstones and missing values ranked above values.
"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from hypothesis import strategies as st

from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.core.timestamps import AvailabilityConfidence, UtcDateTime
from foresight_engine.evidence.records import (
    ObservationPeriod,
    ObservationStatus,
    ObservationVersion,
    TimeProvenance,
)
from tests.synthetic import instant

GRID = tuple(UtcDateTime(instant(2026, 4, 1) + timedelta(hours=hour)) for hour in range(4))
"""The instants a generated history uses."""

CUTOFFS = tuple(
    sorted({*GRID, *(UtcDateTime(moment - timedelta(microseconds=1)) for moment in GRID)})
)
"""Cutoffs on every grid instant and just before it."""

PERIODS = (
    ObservationPeriod(date(2026, 1, 1), date(2026, 1, 31)),
    ObservationPeriod(date(2026, 2, 1), date(2026, 2, 28)),
    ObservationPeriod(date(2026, 3, 1), date(2026, 3, 31)),
)

_moments = st.sampled_from(GRID)
_optional_moments = st.none() | _moments


@st.composite
def provenances(draw: st.DrawFn) -> TimeProvenance:
    """Any consistent provenance on the grid, including unknown availability."""
    available_at = draw(_optional_moments)
    confidence = None if available_at is None else draw(st.sampled_from(AvailabilityConfidence))
    return TimeProvenance(
        ingested_at=draw(_moments),
        available_at=available_at,
        availability_confidence=confidence,
        vintage_at=draw(_optional_moments),
    )


@st.composite
def histories(
    draw: st.DrawFn, series_id: UUID, *, max_versions: int = 12
) -> list[ObservationVersion]:
    """Versions of ``series_id`` over :data:`PERIODS`, numbered per period from 1."""
    ids = SequentialIdGenerator(start=series_id.int + 1)
    count = draw(st.integers(min_value=0, max_value=max_versions))
    versions: list[ObservationVersion] = []
    for _ in range(count):
        period = draw(st.sampled_from(PERIODS))
        status = draw(st.sampled_from(ObservationStatus))
        versions.append(
            ObservationVersion(
                id=ids.new_id(),
                series_id=series_id,
                period=period,
                version=1 + sum(1 for stored in versions if stored.period == period),
                status=status,
                value=_value(draw) if status is ObservationStatus.VALID else None,
                unit="index",
                provenance=draw(provenances()),
            )
        )
    return versions


def _value(draw: st.DrawFn) -> Decimal:
    return Decimal(draw(st.integers(min_value=-5, max_value=5)))
