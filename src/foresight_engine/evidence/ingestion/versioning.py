"""Deduplication and version numbering for one item's history (spec 5.2, 5.4; ADR-0005, ADR-0007).

An item is an evidence item (source, upstream id) or an observation item (series, period).
Compared are their *version content*: everything the source said about a version, without what
ingestion decides (id, version number, ``ingested_at``, the license in force, the extraction
method and the snapshot location).

A candidate is a **duplicate** when the most recently stored version with the same *as-of
times* (``available_at`` and ``vintage_at``, the stated times the as-of order ranks by) has the
same version content. It is
acknowledged with that version's identity and nothing is written (acceptance test A01).

* A source that re-serves its whole history (ALFRED returns every vintage) doesn't append it
  again: each vintage has its own stated times and matches its own stored version.
* A source that changes an item in place without new times (A, then B, then A again, all with
  the same times) has the revert stored, so the item's latest version is what the source says
  now. Comparing with *any* stored version would acknowledge the revert as the old A and leave B
  in force.
* A repeat with the times of a version that a later-timed version superseded (A at t1, B at t2,
  then A at t1 again) is acknowledged: the as-of order ranks the later-timed version first, so a
  new copy at t1 would change nothing. To restore an item after a withdrawal or a correction,
  the source (or adapter) must state the restoration's own, later time.

Otherwise the candidate is stored with the next version number. Two writers racing for the same
number collide on the unique key; the loser re-reads the history and tries again, so it
acknowledges the winner's identical version instead of storing a copy (ADR-0005).
"""

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from foresight_engine.core.ids import IdGenerator
from foresight_engine.core.repositories import DuplicateRecordError
from foresight_engine.evidence.ingestion.outcomes import ItemOutcome, OutcomeKind
from foresight_engine.evidence.records import (
    EvidenceVersion,
    ObservationVersion,
    TimeProvenance,
)

ATTEMPTS = 3
"""How often a candidate is renumbered after losing a race before ingestion gives up."""


class VersionRaceError(Exception):
    """Another writer kept taking the next version number of the same item. The sync fails
    and is retried; nothing in it is committed."""


class Versioned(Protocol):
    @property
    def id(self) -> UUID: ...
    @property
    def version(self) -> int: ...
    @property
    def provenance(self) -> TimeProvenance: ...


@dataclass(frozen=True)
class ItemHistory[R: Versioned]:
    """How to read and extend one item's stored versions."""

    load: Callable[[], Sequence[R]]
    """Every stored version, in ascending version order."""
    append: Callable[[R], None]
    """Store a new version; raises ``DuplicateRecordError`` if its identity is taken."""
    content: Callable[[R], Hashable]
    """The version content that decides whether two versions are the same."""


type Build[R] = Callable[[Sequence[R], UUID, int], R | None]
"""Builds the candidate from the stored history, a new id and the next version number, or
returns ``None`` when there is nothing to store (a withdrawal of an item never stored)."""


def store_version[R: Versioned](
    history: ItemHistory[R], build: Build[R], ids: IdGenerator, reference: str
) -> ItemOutcome:
    """Store the candidate ``build`` makes, unless the item already has the same version.

    Raises:
        VersionRaceError: the next version number was taken :data:`ATTEMPTS` times in a row.
    """
    for _ in range(ATTEMPTS):
        stored = history.load()
        candidate = build(stored, ids.new_id(), next_version(stored))
        if candidate is None:
            return ItemOutcome(OutcomeKind.SKIPPED, reference)
        match = _same_version(stored, candidate, history.content)
        if match is not None:
            return ItemOutcome(OutcomeKind.DUPLICATE, reference, match.id, match.version)
        try:
            history.append(candidate)
        except DuplicateRecordError:
            continue  # another writer took this number; re-read and decide again
        return ItemOutcome(OutcomeKind.STORED, reference, candidate.id, candidate.version)
    raise VersionRaceError(f"{reference}: the next version number was taken {ATTEMPTS} times")


def next_version(stored: Sequence[Versioned]) -> int:
    """One more than the highest stored version, or 1 for a new item."""
    return 1 + max((version.version for version in stored), default=0)


def _same_version[R: Versioned](
    stored: Sequence[R], candidate: R, content: Callable[[R], Hashable]
) -> R | None:
    """The stored version the candidate repeats, if any (see the module docstring)."""
    times = stated_times(candidate.provenance)
    same_times = [version for version in stored if stated_times(version.provenance) == times]
    if same_times and content(same_times[-1]) == content(candidate):
        return same_times[-1]
    return None


def stated_times(provenance: TimeProvenance) -> Hashable:
    """The stated times that place a version in the as-of order (spec 10.3). ``published_at``
    is not one of them, so versions differing only in it are compared by content alone."""
    return (provenance.available_at, provenance.vintage_at)


def provenance_content(provenance: TimeProvenance) -> Hashable:
    """Every time fact the source stated; not ``ingested_at``, which ingestion decides."""
    zone = provenance.source_timezone
    return (
        provenance.available_at,
        provenance.availability_confidence,
        provenance.published_at,
        provenance.vintage_at,
        provenance.original_timestamp_text,
        provenance.time_precision,
        None if zone is None else zone.key,
    )


def evidence_content(evidence: EvidenceVersion) -> Hashable:
    """The version content of an evidence version (see the module docstring)."""
    return (
        evidence.status,
        evidence.content_hash,
        evidence.document_type,
        evidence.title,
        evidence.canonical_url,
        evidence.publisher,
        evidence.event_time,
        provenance_content(evidence.provenance),
    )


def observation_content(observation: ObservationVersion) -> Hashable:
    """The version content of an observation version. Values compare numerically, so
    ``1.0`` and ``1.00`` are the same value."""
    return (
        observation.status,
        observation.value,
        observation.unit,
        provenance_content(observation.provenance),
    )
