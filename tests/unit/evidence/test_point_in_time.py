"""Point-in-time rules: eligibility, latest-version selection and the as-of result (spec 5.3).

The SQL query must agree with these rules; that is checked against PostgreSQL in
``tests/integration/persistence/test_point_in_time_observations.py``.
"""

from dataclasses import replace
from datetime import date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.core.timestamps import (
    AvailabilityConfidence,
    NaiveDatetimeError,
    UtcDateTime,
)
from foresight_engine.evidence.point_in_time import (
    AsOfObservations,
    EligibilityRule,
    RetrievalMode,
    as_of_order_key,
    eligibility_rule,
    is_live_eligible,
    is_replay_eligible,
    latest_eligible,
)
from foresight_engine.evidence.records import (
    ObservationPeriod,
    ObservationStatus,
    ObservationVersion,
)
from tests.histories import CUTOFFS, PERIODS, histories, provenances
from tests.synthetic import (
    MARCH_2026,
    SyntheticHistory,
    availability_unknown,
    instant,
    release_at,
)

_SERIES = UUID(int=7)
_T = instant(2026, 4, 10, 12)
_BEFORE_T = instant(2026, 4, 10, 11)
_AFTER_T = instant(2026, 4, 10, 13)
_MICROSECOND = timedelta(microseconds=1)
_APRIL = ObservationPeriod(date(2026, 4, 1), date(2026, 4, 30))

_RULES: list[EligibilityRule] = [is_live_eligible, is_replay_eligible]


def _history() -> SyntheticHistory:
    return SyntheticHistory(_SERIES, SequentialIdGenerator(start=100))


def _just_before(moment: UtcDateTime) -> UtcDateTime:
    return UtcDateTime(moment - _MICROSECOND)


class TestLiveEligibility:
    def test_available_and_ingested_by_the_cutoff_is_eligible(self) -> None:
        assert is_live_eligible(release_at(_BEFORE_T), _T)

    def test_the_cutoff_itself_is_inclusive(self) -> None:
        assert is_live_eligible(release_at(_T), _T)

    def test_available_a_microsecond_after_the_cutoff_is_not_eligible(self) -> None:
        assert not is_live_eligible(release_at(_T), _just_before(_T))

    def test_ingested_after_the_cutoff_is_not_eligible_even_if_verified(self) -> None:
        provenance = release_at(
            _BEFORE_T, ingested_at=_AFTER_T, confidence=AvailabilityConfidence.VERIFIED
        )

        assert not is_live_eligible(provenance, _T)

    def test_unknown_availability_is_never_eligible(self) -> None:
        assert not is_live_eligible(availability_unknown(ingested_at=_BEFORE_T), _T)

    def test_ingestion_before_availability_does_not_make_an_item_available(self) -> None:
        provenance = release_at(_AFTER_T, ingested_at=_BEFORE_T)  # e.g. an embargoed copy

        assert not is_live_eligible(provenance, _T)


class TestReplayEligibility:
    @pytest.mark.parametrize("confidence", list(AvailabilityConfidence))
    def test_a_version_held_by_the_cutoff_follows_the_live_rule(
        self, confidence: AvailabilityConfidence
    ) -> None:
        provenance = release_at(_BEFORE_T, ingested_at=_BEFORE_T, confidence=confidence)

        assert is_replay_eligible(provenance, _T)

    def test_a_later_ingested_version_is_eligible_when_its_availability_is_verified(
        self,
    ) -> None:
        provenance = release_at(
            _BEFORE_T, ingested_at=_AFTER_T, confidence=AvailabilityConfidence.VERIFIED
        )

        assert is_replay_eligible(provenance, _T)

    @pytest.mark.parametrize(
        "confidence",
        [AvailabilityConfidence.PUBLISHER_STATED, AvailabilityConfidence.CONSERVATIVE_ESTIMATE],
    )
    def test_a_later_ingested_version_without_verified_availability_is_not_eligible(
        self, confidence: AvailabilityConfidence
    ) -> None:
        provenance = release_at(_BEFORE_T, ingested_at=_AFTER_T, confidence=confidence)

        assert not is_replay_eligible(provenance, _T)

    def test_verified_availability_after_the_cutoff_is_not_eligible(self) -> None:
        provenance = release_at(_AFTER_T, confidence=AvailabilityConfidence.VERIFIED)

        assert not is_replay_eligible(provenance, _T)

    def test_unknown_availability_is_never_eligible(self) -> None:
        assert not is_replay_eligible(availability_unknown(ingested_at=_BEFORE_T), _T)


class TestModes:
    def test_each_mode_names_its_own_rule(self) -> None:
        assert eligibility_rule(RetrievalMode.LIVE) is is_live_eligible
        assert eligibility_rule(RetrievalMode.HISTORICAL_REPLAY) is is_replay_eligible

    def test_mode_values_are_the_persisted_labels(self) -> None:
        assert [mode.value for mode in RetrievalMode] == ["live", "historical_replay"]


class TestAsOfOrder:
    def test_later_availability_ranks_first(self) -> None:
        history = _history()
        early = history.value(release_at(_BEFORE_T, ingested_at=_AFTER_T), "1")
        late = history.value(release_at(_T, ingested_at=_T), "2")

        assert as_of_order_key(late) > as_of_order_key(early)

    def test_with_equal_availability_a_version_with_a_vintage_ranks_above_one_without(
        self,
    ) -> None:
        history = _history()
        with_vintage = history.value(release_at(_T), "1")
        without_vintage = history.value(replace(release_at(_T), vintage_at=None), "2")

        assert as_of_order_key(with_vintage) > as_of_order_key(without_vintage)

    def test_then_later_ingestion_then_higher_version_ranks_first(self) -> None:
        history = _history()
        first = history.value(release_at(_BEFORE_T, ingested_at=_T), "1")
        second = history.value(release_at(_BEFORE_T, ingested_at=_BEFORE_T), "2")
        third = history.value(release_at(_BEFORE_T, ingested_at=_T), "3")

        assert as_of_order_key(first) > as_of_order_key(second)
        assert as_of_order_key(third) > as_of_order_key(first)

    def test_unknown_availability_has_no_place_in_the_order(self) -> None:
        unknown = _history().value(availability_unknown(_T), "1")

        with pytest.raises(ValueError, match="unknown availability"):
            as_of_order_key(unknown)


class TestLatestEligible:
    def test_a_revision_replaces_the_original_once_eligible(self) -> None:
        history = _history()
        original = history.value(release_at(_BEFORE_T), "100")
        revision = history.value(release_at(_AFTER_T), "101")

        assert latest_eligible(history.versions, _T, is_live_eligible) == (original,)
        assert latest_eligible(history.versions, _AFTER_T, is_live_eligible) == (revision,)

    def test_a_tombstone_suppresses_older_versions(self) -> None:
        history = _history()
        history.value(release_at(_BEFORE_T), "100")
        history.withdrawal(release_at(_T))

        assert latest_eligible(history.versions, _T, is_live_eligible) == ()

    def test_a_republication_after_a_withdrawal_is_returned(self) -> None:
        history = _history()
        history.value(release_at(_BEFORE_T), "100")
        history.withdrawal(release_at(_T))
        republished = history.value(release_at(_AFTER_T), "100")

        assert latest_eligible(history.versions, _AFTER_T, is_live_eligible) == (republished,)

    def test_a_tombstone_not_yet_eligible_suppresses_nothing(self) -> None:
        history = _history()
        original = history.value(release_at(_BEFORE_T), "100")
        history.withdrawal(release_at(_BEFORE_T, ingested_at=_AFTER_T))

        assert latest_eligible(history.versions, _T, is_live_eligible) == (original,)

    def test_a_later_missing_value_hides_the_older_value_instead_of_falling_back(self) -> None:
        history = _history()
        history.value(release_at(_BEFORE_T), "100")
        missing = history.missing(release_at(_T))

        assert latest_eligible(history.versions, _T, is_live_eligible) == (missing,)

    def test_a_missing_value_stays_distinct_from_zero(self) -> None:
        history = _history()
        history.missing(release_at(_BEFORE_T))

        (only,) = latest_eligible(history.versions, _T, is_live_eligible)

        assert only.status is ObservationStatus.MISSING
        assert only.value is None

    def test_periods_are_chosen_independently_and_returned_in_order(self) -> None:
        history = _history()
        april = history.value(release_at(_BEFORE_T), "2", period=_APRIL)
        march = history.value(release_at(_BEFORE_T), "1", period=MARCH_2026)
        history.withdrawal(release_at(_BEFORE_T), period=ObservationPeriod(_APRIL.end, _APRIL.end))

        assert latest_eligible(history.versions, _T, is_live_eligible) == (march, april)

    def test_a_period_with_nothing_eligible_is_absent(self) -> None:
        history = _history()
        history.value(release_at(_AFTER_T), "1")
        history.value(availability_unknown(_BEFORE_T), "2")

        assert latest_eligible(history.versions, _T, is_live_eligible) == ()


class TestAsOfObservations:
    def _result(self, *observations: ObservationVersion) -> AsOfObservations:
        return AsOfObservations(_SERIES, _T, RetrievalMode.LIVE, observations)

    def test_holds_eligible_versions_and_finds_them_by_period(self) -> None:
        march = _history().value(release_at(_BEFORE_T), "1")

        result = self._result(march)

        assert result.for_period(MARCH_2026) == march
        assert result.for_period(_APRIL) is None

    def test_refuses_a_naive_cutoff(self) -> None:
        naive = UtcDateTime(datetime(2026, 4, 10, 12))  # noqa: DTZ001 - deliberately naive

        with pytest.raises(NaiveDatetimeError):
            AsOfObservations(_SERIES, naive, RetrievalMode.LIVE, ())

    def test_refuses_a_cutoff_in_another_zone(self) -> None:
        local = UtcDateTime(datetime(2026, 4, 10, 8, tzinfo=ZoneInfo("America/New_York")))

        with pytest.raises(ValueError, match="UTC instant"):
            AsOfObservations(_SERIES, local, RetrievalMode.LIVE, ())

    def test_refuses_a_version_ineligible_under_its_mode(self) -> None:
        later = _history().value(release_at(_BEFORE_T, ingested_at=_AFTER_T), "1")

        with pytest.raises(ValueError, match="not eligible"):
            self._result(later)

    def test_a_replay_result_may_hold_a_verified_later_ingested_version(self) -> None:
        archival = _history().value(
            release_at(_BEFORE_T, ingested_at=_AFTER_T, confidence=AvailabilityConfidence.VERIFIED),
            "1",
        )

        result = AsOfObservations(_SERIES, _T, RetrievalMode.HISTORICAL_REPLAY, (archival,))

        assert result.mode is RetrievalMode.HISTORICAL_REPLAY

    def test_refuses_a_withdrawn_version(self) -> None:
        tombstone = _history().withdrawal(release_at(_BEFORE_T))

        with pytest.raises(ValueError, match="withdrawn"):
            self._result(tombstone)

    def test_refuses_a_version_of_another_series(self) -> None:
        other = replace(_history().value(release_at(_BEFORE_T), "1"), series_id=UUID(int=8))

        with pytest.raises(ValueError, match="series"):
            self._result(other)

    def test_refuses_two_versions_of_one_period(self) -> None:
        history = _history()
        first = history.value(release_at(_BEFORE_T), "1")
        second = history.value(release_at(_BEFORE_T), "2")

        with pytest.raises(ValueError, match="one version per period"):
            self._result(first, second)

    def test_refuses_periods_out_of_order(self) -> None:
        history = _history()
        april = history.value(release_at(_BEFORE_T), "2", period=_APRIL)
        march = history.value(release_at(_BEFORE_T), "1")

        with pytest.raises(ValueError, match="in order"):
            self._result(april, march)


# --- Properties over generated histories (derandomized; TESTING-STRATEGY rule 5) ---

_rules = st.sampled_from(_RULES)
_cutoffs = st.sampled_from(CUTOFFS)


@given(histories(_SERIES), _cutoffs, _rules)
def test_every_selected_version_is_eligible_and_none_is_withdrawn(
    versions: list[ObservationVersion], cutoff: UtcDateTime, rule: EligibilityRule
) -> None:
    for selected in latest_eligible(versions, cutoff, rule):
        assert rule(selected.provenance, cutoff)
        assert selected.status is not ObservationStatus.WITHDRAWN


@given(histories(_SERIES), _cutoffs, _rules)
def test_each_selected_version_outranks_every_eligible_version_of_its_period(
    versions: list[ObservationVersion], cutoff: UtcDateTime, rule: EligibilityRule
) -> None:
    for selected in latest_eligible(versions, cutoff, rule):
        rivals = [
            version
            for version in versions
            if version.period == selected.period and rule(version.provenance, cutoff)
        ]
        assert all(as_of_order_key(selected) >= as_of_order_key(rival) for rival in rivals)


@given(histories(_SERIES), _cutoffs, _rules, st.data())
def test_versions_ineligible_at_the_cutoff_never_change_the_result(
    versions: list[ObservationVersion],
    cutoff: UtcDateTime,
    rule: EligibilityRule,
    data: st.DataObject,
) -> None:
    """No leakage: adding anything not eligible at T, of any status, changes nothing at T."""
    later = SyntheticHistory(_SERIES, SequentialIdGenerator(start=10_000), list(versions))
    ineligible = provenances().filter(lambda provenance: not rule(provenance, cutoff))
    for provenance, period, withdraw in data.draw(
        st.lists(st.tuples(ineligible, st.sampled_from(PERIODS), st.booleans()), max_size=6)
    ):
        if withdraw:
            later.withdrawal(provenance, period)
        else:
            later.value(provenance, "999", period)

    assert latest_eligible(later.versions, cutoff, rule) == latest_eligible(versions, cutoff, rule)


@given(histories(_SERIES), _cutoffs, _rules, st.data())
def test_the_order_of_the_input_does_not_matter(
    versions: list[ObservationVersion],
    cutoff: UtcDateTime,
    rule: EligibilityRule,
    data: st.DataObject,
) -> None:
    shuffled = data.draw(st.permutations(versions))

    assert latest_eligible(shuffled, cutoff, rule) == latest_eligible(versions, cutoff, rule)


@given(histories(_SERIES), _cutoffs)
def test_replay_equals_live_when_nothing_was_ingested_after_the_cutoff(
    versions: list[ObservationVersion], cutoff: UtcDateTime
) -> None:
    held = [version for version in versions if version.provenance.ingested_at <= cutoff]

    assert latest_eligible(held, cutoff, is_replay_eligible) == latest_eligible(
        held, cutoff, is_live_eligible
    )


@given(histories(_SERIES), _cutoffs, _rules)
def test_a_selection_is_always_a_valid_as_of_result(
    versions: list[ObservationVersion], cutoff: UtcDateTime, rule: EligibilityRule
) -> None:
    mode = RetrievalMode.LIVE if rule is is_live_eligible else RetrievalMode.HISTORICAL_REPLAY

    AsOfObservations(_SERIES, cutoff, mode, latest_eligible(versions, cutoff, rule))
