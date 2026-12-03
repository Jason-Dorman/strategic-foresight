"""Deduplication against any stored version, version numbering and the race for a number."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest

from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.core.repositories import DuplicateRecordError
from foresight_engine.core.timestamps import AvailabilityConfidence
from foresight_engine.evidence.ingestion.outcomes import OutcomeKind
from foresight_engine.evidence.ingestion.versioning import (
    ATTEMPTS,
    Build,
    ItemHistory,
    VersionRaceError,
    evidence_content,
    next_version,
    observation_content,
    store_version,
)
from foresight_engine.evidence.records import EvidenceVersion, TimeProvenance
from tests.synthetic import an_evidence, an_observation, instant, release_at

_T1 = instant(2026, 3, 1, 12)
_T2 = instant(2026, 4, 1, 12)


@dataclass(frozen=True)
class _Item:
    id: UUID
    version: int
    content: str
    provenance: TimeProvenance = field(default_factory=lambda: release_at(_T1))


def _history(
    stored: list[_Item], append: Callable[[_Item], None] | None = None
) -> ItemHistory[_Item]:
    return ItemHistory(
        load=lambda: list(stored),
        append=stored.append if append is None else append,
        content=lambda item: item.content,
    )


def _build(content: str | None, stated: TimeProvenance | None = None) -> Build[_Item]:
    def build(_: Sequence[_Item], new_id: UUID, version: int) -> _Item | None:
        if content is None:
            return None
        return _Item(new_id, version, content, stated or release_at(_T1))

    return build


def test_a_new_item_is_stored_as_version_one() -> None:
    stored: list[_Item] = []

    outcome = store_version(_history(stored), _build("a"), SequentialIdGenerator(), "syn-1")

    assert (outcome.kind, outcome.version, outcome.reference) == (OutcomeKind.STORED, 1, "syn-1")
    assert outcome.record_id is not None
    assert stored == [_Item(outcome.record_id, 1, "a")]


def test_a_re_served_older_vintage_is_acknowledged_with_its_identity() -> None:
    # ALFRED re-serves every vintage; each has its own stated times.
    first = _Item(UUID(int=1), 1, "a", release_at(_T1))
    second = _Item(UUID(int=2), 2, "b", release_at(_T2))
    stored = [first, second]

    outcome = store_version(
        _history(stored), _build("a", release_at(_T1)), SequentialIdGenerator(9), "syn-1"
    )

    assert (outcome.kind, outcome.record_id, outcome.version) == (
        OutcomeKind.DUPLICATE,
        first.id,
        1,
    )
    assert stored == [first, second]


def test_a_revert_in_place_without_new_times_is_stored_so_it_is_the_latest() -> None:
    # A, then B, then A again, all stated at the same time: the source now says A.
    stored = [_Item(UUID(int=1), 1, "a"), _Item(UUID(int=2), 2, "b")]

    outcome = store_version(_history(stored), _build("a"), SequentialIdGenerator(9), "syn-1")

    assert (outcome.kind, outcome.version) == (OutcomeKind.STORED, 3)


def test_a_repeat_of_the_latest_version_with_the_same_times_is_a_duplicate() -> None:
    stored = [_Item(UUID(int=1), 1, "a"), _Item(UUID(int=2), 2, "b")]

    outcome = store_version(_history(stored), _build("b"), SequentialIdGenerator(9), "syn-1")

    assert (outcome.kind, outcome.record_id) == (OutcomeKind.DUPLICATE, UUID(int=2))


def test_new_content_gets_the_next_version_number() -> None:
    stored = [_Item(UUID(int=1), 1, "a"), _Item(UUID(int=2), 2, "b")]

    outcome = store_version(_history(stored), _build("c"), SequentialIdGenerator(9), "syn-1")

    assert (outcome.kind, outcome.version) == (OutcomeKind.STORED, 3)


def test_nothing_to_store_is_skipped() -> None:
    outcome = store_version(_history([]), _build(None), SequentialIdGenerator(), "syn-1")

    assert outcome.kind is OutcomeKind.SKIPPED


def test_losing_a_race_to_an_identical_version_acknowledges_the_winner() -> None:
    stored: list[_Item] = []
    winner = _Item(UUID(int=500), 1, "a", release_at(_T1))

    def racing_append(_item: _Item) -> None:
        stored.append(winner)  # another writer committed the same version first
        raise DuplicateRecordError("evidence")

    outcome = store_version(
        _history(stored, racing_append), _build("a"), SequentialIdGenerator(), "syn-1"
    )

    assert (outcome.kind, outcome.record_id, outcome.version) == (
        OutcomeKind.DUPLICATE,
        winner.id,
        1,
    )


def test_losing_a_race_to_different_content_takes_the_next_number() -> None:
    stored: list[_Item] = []
    raced = False

    def racing_append(item: _Item) -> None:
        nonlocal raced
        if not raced:
            raced = True
            stored.append(_Item(UUID(int=500), 1, "other"))
            raise DuplicateRecordError("evidence")
        stored.append(item)

    outcome = store_version(
        _history(stored, racing_append), _build("a"), SequentialIdGenerator(), "syn-1"
    )

    assert (outcome.kind, outcome.version) == (OutcomeKind.STORED, 2)


def test_losing_every_race_gives_up() -> None:
    def always_taken(_item: _Item) -> None:
        raise DuplicateRecordError("evidence")

    with pytest.raises(VersionRaceError, match=f"{ATTEMPTS} times"):
        store_version(_history([], always_taken), _build("a"), SequentialIdGenerator(), "syn-1")


def test_next_version_follows_the_highest_stored_number() -> None:
    assert next_version([]) == 1
    assert next_version([_Item(UUID(int=1), 3, "a"), _Item(UUID(int=2), 1, "b")]) == 4


# --- what counts as the same version ---


def _evidence() -> EvidenceVersion:
    return an_evidence(UUID(int=1), UUID(int=2))


@pytest.mark.parametrize(
    "decided_by_ingestion",
    [
        {"id": UUID(int=99)},
        {"version": 7},
        {"license": "another-license"},
        {"extraction_method": "syn-extractor-v2"},
        {"snapshot_uri": "snapshot://sha256/" + "a" * 64},
    ],
)
def test_what_ingestion_decides_does_not_make_a_new_evidence_version(
    decided_by_ingestion: dict[str, Any],
) -> None:
    evidence = _evidence()

    assert evidence_content(replace(evidence, **decided_by_ingestion)) == evidence_content(evidence)


def test_a_later_ingestion_time_does_not_make_a_new_version() -> None:
    evidence = _evidence()
    later = replace(evidence.provenance, ingested_at=instant(2027, 1, 1))

    assert evidence_content(replace(evidence, provenance=later)) == evidence_content(evidence)


@pytest.mark.parametrize(
    "stated_by_source",
    [
        {"title": "Revised title"},
        {"content_hash": an_evidence(UUID(int=1), UUID(int=2), content="v2").content_hash},
        {"canonical_url": "https://example.invalid/syn/moved"},
        {"event_time": instant(2026, 3, 15)},
        {"publisher": "Syndicating outlet"},
    ],
)
def test_what_the_source_states_makes_a_new_evidence_version(
    stated_by_source: dict[str, Any],
) -> None:
    evidence = _evidence()

    assert evidence_content(replace(evidence, **stated_by_source)) != evidence_content(evidence)


def test_a_verified_archival_copy_of_a_vintage_is_a_new_version() -> None:
    # ADR-0005: first seen publisher-stated, later archived as verified (A04).
    evidence = _evidence()
    verified = replace(
        evidence.provenance, availability_confidence=AvailabilityConfidence.PUBLISHER_STATED
    )

    assert evidence_content(replace(evidence, provenance=verified)) != evidence_content(evidence)


def test_observation_values_compare_numerically() -> None:
    one = an_observation(UUID(int=1), UUID(int=2), value=Decimal("1.0"))

    assert observation_content(replace(one, value=Decimal("1.00"))) == observation_content(one)
    assert observation_content(replace(one, value=Decimal("1.01"))) != observation_content(one)
