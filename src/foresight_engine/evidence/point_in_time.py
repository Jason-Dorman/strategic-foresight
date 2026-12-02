"""Point-in-time eligibility and selection of observation versions (spec 5.3, 10.3).

These are the rules that keep information from the future out of a forecast. They are the
reference semantics: the SQL query in ``persistence`` implements the same selection, and an
integration test checks the two against each other on generated histories.

Eligibility at cutoff ``T`` (inclusive at ``T``):

* **Live:** ``available_at <= T`` and ``ingested_at <= T``. An unknown (null) ``available_at`` is
  never eligible.
* **Historical replay:** ``available_at <= T``, and either ``ingested_at <= T`` or the
  availability is ``verified``. Replay at ``T`` therefore sees what live saw at ``T``, plus
  archival versions ingested later whose availability by ``T`` is verified (PO decision Q-18).

Selection: for each period, the latest eligible version is chosen **before** its status is
looked at, so a later tombstone or ``missing`` version suppresses an earlier value. Withdrawn
periods are then left out; ``missing`` periods are kept, with no value, so a gap never turns
into an older figure or a zero.

"Latest" is the as-of order of spec 10.3: ``available_at``, then ``vintage_at`` (a version
with a vintage ranks above one without), then ``ingested_at``, then ``version``. ``version`` is
unique per period, so the order is total and the choice deterministic.

Assumptions and limitations:

* A tombstone with an unknown ``available_at`` is never eligible, so it suppresses nothing: the
  query cannot know a withdrawal it cannot date.
* Whether a cutoff may be in the future, or later than a question's close, is a forecasting
  concern (spec 11). These rules only answer "what was eligible at ``T``".
* A replay result is labelled ``historical_replay`` and must be kept out of live metrics by
  whoever stores or scores it (S14, S19). Replay at a past ``T`` may still be contaminated by
  what a model already knows (spec 5.3).
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from itertools import groupby
from uuid import UUID

from foresight_engine.core.timestamps import AvailabilityConfidence, UtcDateTime, as_utc
from foresight_engine.evidence.records import (
    ObservationPeriod,
    ObservationStatus,
    ObservationVersion,
    TimeProvenance,
)


class RetrievalMode(StrEnum):
    """Which eligibility rule a point-in-time retrieval used.

    The values are the labels that dossiers and forecast revisions will persist (S14, S17).
    """

    LIVE = "live"
    """Prospective: only what this system actually held, and the public could see, by the cutoff."""

    HISTORICAL_REPLAY = "historical_replay"
    """A reconstruction that may use verified archival versions ingested after the cutoff.

    Never mixed into live metrics (CLAUDE.md invariant 4).
    """


EligibilityRule = Callable[[TimeProvenance, UtcDateTime], bool]
"""Whether a version with this provenance may be used at this cutoff."""


def is_live_eligible(provenance: TimeProvenance, cutoff: UtcDateTime) -> bool:
    """Live rule: publicly available and held by this system, both by ``cutoff``."""
    return _available_by(provenance, cutoff) and provenance.ingested_at <= cutoff


def is_replay_eligible(provenance: TimeProvenance, cutoff: UtcDateTime) -> bool:
    """Replay rule: available by ``cutoff``; if ingested later, the availability is verified."""
    return _available_by(provenance, cutoff) and (
        provenance.ingested_at <= cutoff
        or provenance.availability_confidence is AvailabilityConfidence.VERIFIED
    )


def eligibility_rule(mode: RetrievalMode) -> EligibilityRule:
    """The eligibility rule that ``mode`` names."""
    return _RULES[mode]


_RULES: dict[RetrievalMode, EligibilityRule] = {
    RetrievalMode.LIVE: is_live_eligible,
    RetrievalMode.HISTORICAL_REPLAY: is_replay_eligible,
}


def _available_by(provenance: TimeProvenance, cutoff: UtcDateTime) -> bool:
    return provenance.available_at is not None and provenance.available_at <= cutoff


AsOfOrderKey = tuple[datetime, bool, datetime, datetime, int]


def as_of_order_key(observation: ObservationVersion) -> AsOfOrderKey:
    """Sort key whose maximum is the latest version of a period (spec 10.3).

    Raises:
        ValueError: the version has no ``available_at``. No rule admits such a version, so it
            has no place in the as-of order.
    """
    provenance = observation.provenance
    available_at = provenance.available_at
    if available_at is None:
        raise ValueError("a version with unknown availability has no as-of order")
    vintage = provenance.vintage_at
    return (
        available_at,
        vintage is not None,
        available_at if vintage is None else vintage,  # placeholder: the flag already ranks it
        provenance.ingested_at,
        observation.version,
    )


def latest_eligible(
    versions: Iterable[ObservationVersion], cutoff: UtcDateTime, rule: EligibilityRule
) -> tuple[ObservationVersion, ...]:
    """The as-of view of one series: per period, the latest version ``rule`` admits at ``cutoff``.

    Withdrawn periods are left out; the result is ordered by period. ``versions`` may hold
    any number of versions per period, in any order, and must all belong to one series.
    """
    eligible = sorted(
        (version for version in versions if rule(version.provenance, cutoff)),
        key=_period_key,
    )
    latest = (max(group, key=as_of_order_key) for _, group in groupby(eligible, key=_period_key))
    return tuple(version for version in latest if version.status is not ObservationStatus.WITHDRAWN)


def _period_key(observation: ObservationVersion) -> tuple[date, date]:
    return (observation.period.start, observation.period.end)


@dataclass(frozen=True)
class AsOfObservations:
    """What one series looked like at ``cutoff`` under ``mode``'s eligibility rule.

    Construction checks the result against the rule, so a value of this type can only hold
    versions that were eligible: a live result can never carry a version ingested after its
    cutoff. It does not check that each version is the *latest* eligible one; that needs the
    full history, which the query has and this value does not.
    """

    series_id: UUID
    cutoff: UtcDateTime
    mode: RetrievalMode
    observations: tuple[ObservationVersion, ...]
    """At most one version per period, ordered by period. ``valid`` or ``missing``, never
    ``withdrawn``."""

    def __post_init__(self) -> None:
        if as_utc(self.cutoff).tzinfo is not self.cutoff.tzinfo:  # as_utc refuses naive values
            raise ValueError("the cutoff must be a UTC instant, built with as_utc")
        rule = eligibility_rule(self.mode)
        for observation in self.observations:
            self._check_member(observation, rule)
        periods = [_period_key(observation) for observation in self.observations]
        if periods != sorted(set(periods)):
            raise ValueError("as-of observations must have one version per period, in order")

    def _check_member(self, observation: ObservationVersion, rule: EligibilityRule) -> None:
        if observation.series_id != self.series_id:
            raise ValueError("every as-of observation must belong to the queried series")
        if observation.status is ObservationStatus.WITHDRAWN:
            raise ValueError("a withdrawn period is left out of an as-of result, not returned")
        if not rule(observation.provenance, self.cutoff):
            raise ValueError(
                f"observation {observation.id} is not eligible at {self.cutoff.isoformat()} "
                f"in {self.mode} mode"
            )

    def for_period(self, period: ObservationPeriod) -> ObservationVersion | None:
        """The version in effect for ``period``, or ``None`` if none was eligible or it was
        withdrawn."""
        return next(
            (observation for observation in self.observations if observation.period == period),
            None,
        )
