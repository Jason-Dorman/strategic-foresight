"""A03 — Future information (spec 18), observation half.

Expected: a post-cutoff publication, an unavailable timestamp and a resolution result cannot
enter a forecast dossier. S04 proves it for the observations a dossier is built from: none of
them can come out of the as-of query, in either mode. The dossier half (evidence, frozen
dossier items, resolution metadata) is S14's.

Synthetic scenario: a forecast at T = 2026-05-01 12:00 UTC on "Will the April 2026 index print
above 311?". The April value, which resolves the question, is released on 2026-05-12.
"""

from collections.abc import Callable
from datetime import date

import pytest

from foresight_engine.core.timestamps import AvailabilityConfidence
from foresight_engine.evidence.as_of import observations_as_of
from foresight_engine.evidence.point_in_time import AsOfObservations, RetrievalMode
from foresight_engine.evidence.records import ObservationPeriod, ObservationVersion
from foresight_engine.persistence.repositories.point_in_time import SqlPointInTimeObservations
from tests.synthetic import (
    MARCH_2026,
    SyntheticHistory,
    availability_unknown,
    instant,
    release_at,
)

Store = Callable[[list[ObservationVersion]], None]

_T = instant(2026, 5, 1, 12)
_APRIL_2026 = ObservationPeriod(date(2026, 4, 1), date(2026, 4, 30))


@pytest.fixture
def scenario(history: SyntheticHistory, store: Store) -> dict[str, ObservationVersion]:
    """Every kind of version that must stay out, next to one that must come through."""
    versions = {
        "eligible_march": history.value(release_at(instant(2026, 4, 14, 12, 30)), "310.2"),
        "march_revision_published_after_t": history.value(
            release_at(instant(2026, 5, 12, 12, 30), confidence=AvailabilityConfidence.VERIFIED),
            "310.6",
        ),
        "april_flash_with_unknown_availability": history.value(
            availability_unknown(ingested_at=instant(2026, 4, 30)), "311.9", _APRIL_2026
        ),
        "april_resolution_value": history.value(
            release_at(instant(2026, 5, 12, 12, 30)), "311.4", _APRIL_2026
        ),
    }
    store(history.versions)
    return versions


@pytest.mark.parametrize("mode", list(RetrievalMode))
def test_a03_only_information_available_at_the_cutoff_comes_out(
    scenario: dict[str, ObservationVersion],
    history: SyntheticHistory,
    point_in_time: SqlPointInTimeObservations,
    mode: RetrievalMode,
) -> None:
    result = observations_as_of(point_in_time, history.series_id, _T, mode)

    assert result.observations == (scenario["eligible_march"],)
    assert result.for_period(_APRIL_2026) is None


@pytest.mark.parametrize(
    "excluded",
    [
        "march_revision_published_after_t",
        "april_flash_with_unknown_availability",
        "april_resolution_value",
    ],
)
@pytest.mark.parametrize("mode", list(RetrievalMode))
def test_a03_an_as_of_result_cannot_be_made_to_carry_future_information(
    scenario: dict[str, ObservationVersion],
    history: SyntheticHistory,
    excluded: str,
    mode: RetrievalMode,
) -> None:
    """The result type itself refuses it, so no later code path can smuggle it in."""
    with pytest.raises(ValueError, match="not eligible"):
        AsOfObservations(history.series_id, _T, mode, (scenario[excluded],))


def test_a03_the_resolution_value_appears_once_it_is_available(
    scenario: dict[str, ObservationVersion],
    history: SyntheticHistory,
    point_in_time: SqlPointInTimeObservations,
) -> None:
    """Control: the exclusion is about time, not about the data."""
    after_release = instant(2026, 5, 12, 12, 30)

    result = observations_as_of(point_in_time, history.series_id, after_release, RetrievalMode.LIVE)

    assert result.for_period(_APRIL_2026) == scenario["april_resolution_value"]
    assert result.for_period(MARCH_2026) == scenario["march_revision_published_after_t"]
