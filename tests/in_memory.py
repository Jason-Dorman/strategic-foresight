"""In-memory test doubles for the ingestion ports: a unit of work and a snapshot store.

``InMemoryTransactions`` satisfies ``IngestionTransactions`` and ``RegistryTransactions``. A
transaction works on a copy of the committed state; ``commit()`` publishes the copy, and
leaving the ``with`` block without committing discards it, as a database rollback would. It
enforces the same identities as the database: a repeated id or version identity raises
``DuplicateRecordError``, and a cursor moves only by compare-and-set.

``fail_commits`` makes the next commits raise, to test that a failed commit changes nothing.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from uuid import UUID

from foresight_engine.core.audit import AuditEvent
from foresight_engine.core.repositories import DuplicateRecordError
from foresight_engine.evidence.content_hash import sha256_of
from foresight_engine.evidence.cursors import CursorAdvance, CursorMovedError
from foresight_engine.evidence.quarantine import QuarantinedItem
from foresight_engine.evidence.records import (
    EvidenceVersion,
    ObservationPeriod,
    ObservationVersion,
    Series,
    Source,
)
from foresight_engine.evidence.snapshots import SnapshotNotFoundError, SnapshotRef, snapshot_uri


class CommitFailedError(Exception):
    """Raised by a commit that ``InMemoryTransactions.fail_commits`` told to fail."""


@dataclass
class StoredState:
    sources: dict[UUID, Source] = field(default_factory=dict)
    series: dict[UUID, Series] = field(default_factory=dict)
    observations: list[ObservationVersion] = field(default_factory=list)
    evidence: list[EvidenceVersion] = field(default_factory=list)
    cursors: dict[tuple[UUID, str], str] = field(default_factory=dict)
    quarantine: list[QuarantinedItem] = field(default_factory=list)
    audit: list[AuditEvent] = field(default_factory=list)

    def copy(self) -> "StoredState":
        return replace(
            self,
            sources=dict(self.sources),
            series=dict(self.series),
            observations=list(self.observations),
            evidence=list(self.evidence),
            cursors=dict(self.cursors),
            quarantine=list(self.quarantine),
            audit=list(self.audit),
        )


class _Sources:
    def __init__(self, state: StoredState) -> None:
        self._state = state

    def add(self, source: Source) -> None:
        if source.id in self._state.sources or self.find_by_key(source.key) is not None:
            raise DuplicateRecordError("sources")
        self._state.sources[source.id] = source

    def find_by_key(self, key: str) -> Source | None:
        return next((s for s in self._state.sources.values() if s.key == key), None)

    def lock_by_key(self, key: str) -> Source | None:
        return self.find_by_key(key)  # one in-memory transaction at a time: nothing to lock

    def replace(self, source: Source) -> None:
        stored = self._state.sources.get(source.id)
        if stored is None or stored.key != source.key:
            raise LookupError("no such source")
        self._state.sources[source.id] = source


class _Series:
    def __init__(self, state: StoredState) -> None:
        self._state = state

    def add(self, series: Series) -> None:
        if series.id in self._state.series or self.find(series.source_id, series.upstream_key):
            raise DuplicateRecordError("series")
        self._state.series[series.id] = series

    def find(self, source_id: UUID, upstream_key: str) -> Series | None:
        return next(
            (
                s
                for s in self._state.series.values()
                if s.source_id == source_id and s.upstream_key == upstream_key
            ),
            None,
        )


class _Observations:
    def __init__(self, state: StoredState) -> None:
        self._state = state

    def append(self, observation: ObservationVersion) -> None:
        for stored in self._state.observations:
            same_version = (stored.series_id, stored.period, stored.version) == (
                observation.series_id,
                observation.period,
                observation.version,
            )
            if stored.id == observation.id or same_version:
                raise DuplicateRecordError("observations")
        self._state.observations.append(observation)

    def versions(self, series_id: UUID, period: ObservationPeriod) -> Sequence[ObservationVersion]:
        matching = [
            o for o in self._state.observations if o.series_id == series_id and o.period == period
        ]
        return sorted(matching, key=lambda o: o.version)


class _Evidence:
    def __init__(self, state: StoredState) -> None:
        self._state = state

    def append(self, evidence: EvidenceVersion) -> None:
        for stored in self._state.evidence:
            same_version = (stored.source_id, stored.upstream_id, stored.version) == (
                evidence.source_id,
                evidence.upstream_id,
                evidence.version,
            )
            if stored.id == evidence.id or same_version:
                raise DuplicateRecordError("evidence")
        self._state.evidence.append(evidence)

    def versions(self, source_id: UUID, upstream_id: str) -> Sequence[EvidenceVersion]:
        matching = [
            e
            for e in self._state.evidence
            if e.source_id == source_id and e.upstream_id == upstream_id
        ]
        return sorted(matching, key=lambda e: e.version)


class _Cursors:
    def __init__(self, state: StoredState) -> None:
        self._state = state

    def position(self, source_id: UUID, stream: str) -> str | None:
        return self._state.cursors.get((source_id, stream))

    def advance(self, advance: CursorAdvance) -> None:
        key = (advance.source_id, advance.stream)
        if self._state.cursors.get(key) != advance.expected:
            raise CursorMovedError("moved")
        self._state.cursors[key] = advance.position


class _Quarantine:
    def __init__(self, state: StoredState) -> None:
        self._state = state

    def add(self, item: QuarantinedItem) -> None:
        refusal = (item.source_id, item.reference, item.reason, item.raw_content_hash)
        for stored in self._state.quarantine:
            stored_refusal = (
                stored.source_id,
                stored.reference,
                stored.reason,
                stored.raw_content_hash,
            )
            if stored.id == item.id or stored_refusal == refusal:
                raise DuplicateRecordError("quarantined_items")
        self._state.quarantine.append(item)

    def for_source(self, source_id: UUID) -> Sequence[QuarantinedItem]:
        return [q for q in self._state.quarantine if q.source_id == source_id]


class _Audit:
    def __init__(self, state: StoredState) -> None:
        self._state = state

    def append(self, event: AuditEvent) -> None:
        if any(stored.id == event.id for stored in self._state.audit):
            raise DuplicateRecordError("audit_events")
        self._state.audit.append(event)

    def events_for(self, object_type: str, object_id: UUID) -> Sequence[AuditEvent]:
        return [
            e
            for e in self._state.audit
            if e.object_type == object_type and e.object_id == object_id
        ]


class InMemoryTransaction:
    def __init__(self, state: StoredState, owner: "InMemoryTransactions") -> None:
        self.state = state
        self._owner = owner
        self.committed = False
        self.sources = _Sources(state)
        self.series = _Series(state)
        self.observations = _Observations(state)
        self.evidence = _Evidence(state)
        self.cursors = _Cursors(state)
        self.quarantine = _Quarantine(state)
        self.audit = _Audit(state)

    def commit(self) -> None:
        if self._owner.fail_commits > 0:
            self._owner.fail_commits -= 1
            raise CommitFailedError("injected commit failure")
        self.committed = True


class InMemoryTransactions:
    def __init__(self, state: StoredState | None = None) -> None:
        self.state = StoredState() if state is None else state
        self.fail_commits = 0
        self.opened = 0

    @contextmanager
    def begin(self) -> Iterator[InMemoryTransaction]:
        self.opened += 1
        transaction = InMemoryTransaction(self.state.copy(), self)
        yield transaction
        if transaction.committed:
            self.state = transaction.state


class MemorySnapshotStore:
    """A ``SnapshotStore`` in a dict, keyed by URI, recording every ``put``."""

    def __init__(self) -> None:
        self.stored: dict[str, bytes] = {}
        self.puts = 0

    def put(self, content: bytes) -> SnapshotRef:
        digest = sha256_of(content)
        uri = snapshot_uri(digest)
        self.stored[uri] = content
        self.puts += 1
        return SnapshotRef(uri, digest)

    def get(self, uri: str) -> bytes:
        try:
            return self.stored[uri]
        except KeyError as error:
            raise SnapshotNotFoundError(uri) from error
