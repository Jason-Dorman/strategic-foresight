"""The central ingestion service: syncs one source stream through its adapter (spec 5.2, 5.4).

See the package docstring for the pipeline. Choices worth knowing:

* **Network outside transactions.** All fetching happens before the write transaction opens,
  so no database connection is held while waiting on a remote server.
* **One transaction per sync.** The records, quarantine entries, audit events and the cursor of
  one sync commit together or not at all. A retried sync is safe: everything already stored is
  acknowledged as a duplicate.
* **``ingested_at``** is read once, when the write transaction opens, after every fetch has
  finished. It is never earlier than the real acquisition, so no record looks available to a
  cutoff before this system had it. All records of one sync share it.
* **The source is checked twice:** before fetching, and again inside the write transaction. If
  it was disabled or its registration (policy, zone, …) changed meanwhile, nothing is written.
* **Snapshots** are written in the network phase, before the transaction. A failed commit can
  leave a snapshot that no record refers to; it is content-addressed, so the retry reuses it.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from foresight_engine.core.clock import Clock
from foresight_engine.core.digests import Sha256Digest
from foresight_engine.core.errors import SourceRestrictedError
from foresight_engine.core.ids import IdGenerator
from foresight_engine.evidence.adapter import (
    DiscoveredItem,
    Discovery,
    DiscoveryWindow,
    SourceAdapter,
)
from foresight_engine.evidence.content_hash import sha256_of
from foresight_engine.evidence.cursors import CursorAdvance
from foresight_engine.evidence.envelopes import EvidenceDocument
from foresight_engine.evidence.fetching import FetchRefusedError
from foresight_engine.evidence.ingestion.outcomes import (
    ItemOutcome,
    ItemRejectedError,
    OutcomeKind,
    SyncReport,
)
from foresight_engine.evidence.ingestion.writer import EnvelopeWriter, FetchedContent
from foresight_engine.evidence.quarantine import QuarantineReason
from foresight_engine.evidence.records import Source
from foresight_engine.evidence.registry import UnknownSourceError
from foresight_engine.evidence.repositories import SourceRepository
from foresight_engine.evidence.snapshots import SnapshotStore, retention_permits_snapshot
from foresight_engine.evidence.transactions import IngestionTransactions

_logger = logging.getLogger(__name__)


class SourceDisabledError(SourceRestrictedError):
    """The source is registered but disabled, so nothing may be fetched from it."""


class SourceChangedError(Exception):
    """The source's registration (its policy, say) changed while the sync was fetching.

    Nothing is written: what was fetched was handled under the old registration, e.g. its
    retention policy decided the snapshots. The next sync runs under the new one.
    """


class _Collected(Protocol):
    """One discovered item after the network phase, ready to be written."""

    def write(self, writer: EnvelopeWriter) -> tuple[ItemOutcome, ...]: ...


@dataclass(frozen=True)
class _Normalized:
    content: FetchedContent
    envelopes: tuple[object, ...]

    def write(self, writer: EnvelopeWriter) -> tuple[ItemOutcome, ...]:
        if not self.envelopes:
            return (ItemOutcome(OutcomeKind.SKIPPED, self.content.reference),)
        return tuple(writer.write(envelope, self.content) for envelope in self.envelopes)


@dataclass(frozen=True)
class _Refused:
    reference: str
    raw_hash: Sha256Digest | None
    rejection: ItemRejectedError

    def write(self, writer: EnvelopeWriter) -> tuple[ItemOutcome, ...]:
        return (writer.quarantine(self.reference, self.rejection, self.raw_hash),)


@dataclass(frozen=True)
class _Start:
    source: Source
    cursor: str | None


class IngestionService:
    """Syncs source streams: the only writer of observations, evidence and quarantine."""

    def __init__(
        self,
        transactions: IngestionTransactions,
        snapshots: SnapshotStore,
        clock: Clock,
        ids: IdGenerator,
        actor: str = "ingestion",
    ) -> None:
        self._transactions = transactions
        self._snapshots = snapshots
        self._clock = clock
        self._ids = ids
        self._actor = actor

    def sync(
        self, source_key: str, stream: str, adapter: SourceAdapter, window: DiscoveryWindow
    ) -> SyncReport:
        """Discover, fetch and store everything new in one stream of one source.

        Raises:
            UnknownSourceError: no source is registered under ``source_key``.
            SourceDisabledError: the source is disabled, before the sync or while it fetched.
            SourceChangedError: the source's registration changed while the sync fetched;
                nothing was written.
            CursorMovedError: another sync of the stream committed first; nothing was written.
            VersionRaceError: other writers kept taking an item's next version; nothing was written.
            FetchFailedError: a fetch failed in transit; nothing was written.
            Exception: anything ``discover`` raises; nothing was written.
        """
        start = self._start(source_key, stream)
        discovery = adapter.discover(start.cursor, window)
        collected = [self._collect(start.source, adapter, item) for item in discovery.items]
        return self._commit(start, stream, discovery, collected)

    def _start(self, source_key: str, stream: str) -> _Start:
        with self._transactions.begin() as transaction:
            source = transaction.sources.find_by_key(source_key)
            if source is None:
                raise UnknownSourceError(f"no source is registered under key {source_key!r}")
            if not source.enabled:
                raise SourceDisabledError(f"source {source_key!r} is disabled")
            return _Start(source, transaction.cursors.position(source.id, stream))

    def _collect(self, source: Source, adapter: SourceAdapter, item: DiscoveredItem) -> _Collected:
        try:
            raw = adapter.fetch(item)
        except FetchRefusedError as error:
            detail = f"the fetch policy refused the item ({type(error).__name__})"
            return _Refused(
                item.reference, None, ItemRejectedError(QuarantineReason.FETCH_REFUSED, detail)
            )
        raw_hash = sha256_of(raw.content)
        try:
            envelopes: tuple[object, ...] = tuple(adapter.normalize(raw))
        except Exception as error:  # untrusted content: any failure quarantines the item
            detail = f"the adapter could not normalize the item ({type(error).__name__})"
            rejection = ItemRejectedError(QuarantineReason.NORMALIZATION_FAILED, detail)
            return _Refused(item.reference, raw_hash, rejection)
        fetched = self._fetched_content(source, item, raw.content, raw_hash, envelopes)
        return _Normalized(fetched, envelopes)

    def _fetched_content(
        self,
        source: Source,
        item: DiscoveredItem,
        content: bytes,
        raw_hash: Sha256Digest,
        envelopes: Sequence[object],
    ) -> FetchedContent:
        """Keep a snapshot of a fetched document when, and only when, the policy permits."""
        if not any(isinstance(envelope, EvidenceDocument) for envelope in envelopes):
            return FetchedContent(item.reference, raw_hash, None, snapshot_withheld=False)
        if not retention_permits_snapshot(source.policy):
            return FetchedContent(item.reference, raw_hash, None, snapshot_withheld=True)
        snapshot = self._snapshots.put(content)
        return FetchedContent(item.reference, raw_hash, snapshot.uri, snapshot_withheld=False)

    def _commit(
        self, start: _Start, stream: str, discovery: Discovery, collected: Sequence[_Collected]
    ) -> SyncReport:
        source = start.source
        with self._transactions.begin() as transaction:
            _require_unchanged(transaction.sources, source)
            ingested_at = self._clock.now()
            writer = EnvelopeWriter(transaction, source, self._ids, ingested_at, self._actor)
            outcomes = tuple(outcome for item in collected for outcome in item.write(writer))
            transaction.cursors.advance(
                CursorAdvance(
                    new_id=self._ids.new_id(),
                    source_id=source.id,
                    stream=stream,
                    expected=start.cursor,
                    position=discovery.next_cursor,
                    succeeded_at=ingested_at,
                )
            )
            transaction.commit()
        report = SyncReport(
            source.key, stream, start.cursor, discovery.next_cursor, len(discovery.items), outcomes
        )
        _logger.info(
            "ingestion sync committed",
            extra={
                "source": source.key,
                "stream": stream,
                "discovered": report.discovered,
                **{kind.value: report.count(kind) for kind in OutcomeKind},
            },
        )
        return report


def _require_unchanged(sources: SourceRepository, fetched_as: Source) -> None:
    """Refuse to write what was fetched under a registration that no longer holds.

    The source row stays share-locked until the write transaction ends, so a registry update
    can't slip in between this check and the commit.
    """
    current = sources.lock_by_key(fetched_as.key)
    if current is None or not current.enabled:
        raise SourceDisabledError(f"source {fetched_as.key!r} was disabled during the sync")
    if current != fetched_as:
        raise SourceChangedError(f"source {fetched_as.key!r} changed during the sync; run it again")
