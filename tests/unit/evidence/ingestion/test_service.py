"""Central ingestion on an in-memory store: versions, duplicates, quarantine, retention, cursor.

The same behaviours run against PostgreSQL in tests/integration/persistence/test_sql_ingestion.py
and in the acceptance tests A01 and A16.
"""

import logging
from dataclasses import replace
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest

from foresight_engine.core.clock import FixedClock
from foresight_engine.core.errors import ErrorCode
from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.core.timestamps import AvailabilityConfidence, TimePrecision
from foresight_engine.evidence.adapter import DiscoveredItem, DiscoveryWindow, RawItem
from foresight_engine.evidence.content_hash import canonical_content_hash, sha256_of
from foresight_engine.evidence.cursors import CursorMovedError
from foresight_engine.evidence.envelopes import EvidenceDocument, ReportedTimes, StatedTime
from foresight_engine.evidence.fetching import BlockedAddressError, FetchFailedError
from foresight_engine.evidence.ingestion import writer as writer_module
from foresight_engine.evidence.ingestion.outcomes import OutcomeKind, SyncReport
from foresight_engine.evidence.ingestion.service import (
    IngestionService,
    SourceChangedError,
    SourceDisabledError,
)
from foresight_engine.evidence.ingestion.writer import RETENTION_REFUSED_ACTION
from foresight_engine.evidence.quarantine import QuarantineReason
from foresight_engine.evidence.records import (
    EvidenceStatus,
    ObservationStatus,
    RetentionPolicy,
    Source,
)
from foresight_engine.evidence.registry import UnknownSourceError
from foresight_engine.evidence.snapshots import snapshot_uri
from tests.envelopes import (
    a_document,
    a_period_withdrawal,
    a_report,
    a_withdrawal,
    released,
)
from tests.fake_adapter import ScriptedAdapter, ScriptedItem
from tests.in_memory import CommitFailedError, InMemoryTransactions, MemorySnapshotStore
from tests.synthetic import INGESTED_AT, a_series, a_source, instant

STREAM = "syn-stream"
WINDOW = DiscoveryWindow(instant(2026, 3, 1), instant(2026, 3, 31))
SOURCE_ID = UUID(int=0x5005)
LATER = instant(2026, 3, 20, 14)


class Harness:
    """A registered source and series, the service, and the stores it writes to."""

    def __init__(self, source: Source) -> None:
        self.source = source
        self.transactions = InMemoryTransactions()
        self.snapshots = MemorySnapshotStore()
        self.clock = FixedClock(INGESTED_AT)
        with self.transactions.begin() as transaction:
            transaction.sources.add(source)
            transaction.series.add(a_series(UUID(int=0x5E5), source.id, upstream_key="syn-CPI"))
            transaction.commit()
        self.service = IngestionService(
            self.transactions,
            self.snapshots,
            self.clock,
            SequentialIdGenerator(start=1000),
            actor="syn-ingestion",
        )

    def sync(self, adapter: ScriptedAdapter) -> SyncReport:
        return self.service.sync(self.source.key, STREAM, adapter, WINDOW)

    def sync_items(self, **items: ScriptedItem) -> SyncReport:
        return self.sync(ScriptedAdapter(dict(items)))

    @property
    def state(self):  # type: ignore[no-untyped-def]  # the in-memory state, for assertions
        return self.transactions.state


@pytest.fixture
def harness() -> Harness:
    return Harness(a_source(SOURCE_ID, key="syn-feed"))


def _kinds(report: SyncReport) -> list[OutcomeKind]:
    return [outcome.kind for outcome in report.outcomes]


# --- evidence: first versions, duplicates, corrections and tombstones ---


def test_a_new_document_is_stored_as_version_one_with_what_ingestion_decides(
    harness: Harness,
) -> None:
    report = harness.sync_items(item=ScriptedItem(b"<raw/>", [a_document()]))

    (stored,) = harness.state.evidence
    assert _kinds(report) == [OutcomeKind.STORED]
    assert (stored.version, stored.status) == (1, EvidenceStatus.VALID)
    assert stored.content_hash == canonical_content_hash("Synthetic press release body.")
    assert stored.license == harness.source.policy.license  # from the policy, not the adapter
    assert stored.publisher == harness.source.publisher
    assert stored.snapshot_uri == snapshot_uri(sha256_of(b"<raw/>"))
    assert harness.snapshots.stored[stored.snapshot_uri] == b"<raw/>"
    provenance = stored.provenance
    assert provenance.ingested_at == INGESTED_AT
    assert provenance.available_at == instant(2026, 3, 16, 12, 30)
    assert provenance.availability_confidence is AvailabilityConfidence.PUBLISHER_STATED
    assert (provenance.time_precision, provenance.source_timezone) == (TimePrecision.SECOND, None)


def test_a_repeated_sync_acknowledges_the_stored_version_and_writes_nothing(
    harness: Harness,
) -> None:
    first = harness.sync_items(item=ScriptedItem(b"<raw/>", [a_document()]))
    harness.clock.set(LATER)
    again = harness.sync_items(item=ScriptedItem(b"<raw/>", [a_document()]))

    (stored,) = harness.state.evidence
    assert _kinds(again) == [OutcomeKind.DUPLICATE]
    assert (again.outcomes[0].record_id, again.outcomes[0].version) == (
        first.outcomes[0].record_id,
        1,
    )
    assert stored.provenance.ingested_at == INGESTED_AT
    assert len(harness.snapshots.stored) == 1


def test_a_refetch_that_differs_only_in_line_endings_is_a_duplicate(harness: Harness) -> None:
    harness.sync_items(item=ScriptedItem(envelopes=[a_document(content="a\nb")]))
    again = harness.sync_items(item=ScriptedItem(envelopes=[a_document(content="a \r\nb\r\n")]))

    assert _kinds(again) == [OutcomeKind.DUPLICATE]


def test_a_correction_is_a_new_version_and_the_original_remains(harness: Harness) -> None:
    harness.sync_items(item=ScriptedItem(envelopes=[a_document(content="v1")]))
    corrected = a_document(content="v2", times=released("2026-03-17T08:30:00-04:00"))
    report = harness.sync_items(item=ScriptedItem(envelopes=[corrected]))

    original, correction = harness.state.evidence
    assert _kinds(report) == [OutcomeKind.STORED]
    assert (original.version, correction.version) == (1, 2)
    assert original.content_hash == canonical_content_hash("v1")
    assert correction.content_hash == canonical_content_hash("v2")


def test_a_withdrawal_is_a_tombstone_that_describes_the_withdrawn_item(harness: Harness) -> None:
    harness.sync_items(item=ScriptedItem(envelopes=[a_document()]))
    report = harness.sync_items(item=ScriptedItem(envelopes=[a_withdrawal()]))
    again = harness.sync_items(item=ScriptedItem(envelopes=[a_withdrawal()]))

    published, tombstone = harness.state.evidence
    assert _kinds(report) == [OutcomeKind.STORED]
    assert _kinds(again) == [OutcomeKind.DUPLICATE]
    assert (tombstone.version, tombstone.status) == (2, EvidenceStatus.WITHDRAWN)
    assert tombstone.content_hash == published.content_hash
    assert tombstone.title == published.title
    assert tombstone.snapshot_uri is None
    assert tombstone.provenance.available_at == instant(2026, 3, 20, 13)


def test_a_withdrawal_of_an_item_never_stored_is_skipped(harness: Harness) -> None:
    report = harness.sync_items(item=ScriptedItem(envelopes=[a_withdrawal("syn-unknown")]))

    assert _kinds(report) == [OutcomeKind.SKIPPED]
    assert harness.state.evidence == []


def test_a_republication_after_a_withdrawal_is_stored_again(harness: Harness) -> None:
    harness.sync_items(item=ScriptedItem(envelopes=[a_document()]))
    harness.sync_items(item=ScriptedItem(envelopes=[a_withdrawal()]))
    republished = a_document(times=released("2026-03-25T08:30:00-04:00"))
    report = harness.sync_items(item=ScriptedItem(envelopes=[republished]))

    assert _kinds(report) == [OutcomeKind.STORED]
    assert [e.status for e in harness.state.evidence] == [
        EvidenceStatus.VALID,
        EvidenceStatus.WITHDRAWN,
        EvidenceStatus.VALID,
    ]


def test_the_same_content_with_verified_availability_is_a_new_version(harness: Harness) -> None:
    # ADR-0005: a version first seen publisher-stated may later be archived as verified.
    harness.sync_items(item=ScriptedItem(envelopes=[a_document()]))
    verified = a_document(times=released(confidence=AvailabilityConfidence.VERIFIED))
    report = harness.sync_items(item=ScriptedItem(envelopes=[verified]))

    assert _kinds(report) == [OutcomeKind.STORED]


# --- observations ---


def test_observation_reports_are_stored_and_a_missing_value_is_not_zero(harness: Harness) -> None:
    february = a_report(Decimal("101.5"))
    missing = a_report(None, times=released("2026-03-17T08:30:00-04:00"))
    harness.sync_items(item=ScriptedItem(envelopes=[february, missing]))

    first, second = harness.state.observations
    assert (first.version, first.status, first.value) == (
        1,
        ObservationStatus.VALID,
        Decimal("101.5"),
    )
    assert (second.version, second.status, second.value) == (2, ObservationStatus.MISSING, None)
    assert first.unit == "index"


def test_resent_vintages_are_acknowledged_not_appended_again(harness: Harness) -> None:
    # A source that re-serves its whole history (ALFRED) must not grow it on every sync.
    vintages = [
        a_report(Decimal("101.5"), times=released("2026-03-16T08:30:00-04:00")),
        a_report(Decimal("101.7"), times=released("2026-04-14T08:30:00-04:00")),
    ]
    harness.sync_items(item=ScriptedItem(envelopes=vintages))
    again = harness.sync_items(item=ScriptedItem(envelopes=vintages))

    assert _kinds(again) == [OutcomeKind.DUPLICATE, OutcomeKind.DUPLICATE]
    assert len(harness.state.observations) == 2


def test_a_period_withdrawal_is_a_tombstone_without_a_value(harness: Harness) -> None:
    harness.sync_items(item=ScriptedItem(envelopes=[a_report()]))
    harness.sync_items(item=ScriptedItem(envelopes=[a_period_withdrawal()]))
    skipped = harness.sync_items(item=ScriptedItem(envelopes=[a_period_withdrawal("syn-GDP")]))

    _, tombstone = harness.state.observations
    assert (tombstone.status, tombstone.value, tombstone.version) == (
        ObservationStatus.WITHDRAWN,
        None,
        2,
    )
    assert skipped.outcomes[0].kind is OutcomeKind.QUARANTINED  # syn-GDP is not registered


@pytest.mark.parametrize(
    ("report", "reason"),
    [
        (a_report(series_key="syn-GDP"), QuarantineReason.UNKNOWN_SERIES),
        (a_report(unit="percent"), QuarantineReason.UNIT_MISMATCH),
    ],
)
def test_observations_that_do_not_fit_a_registered_series_are_quarantined(
    harness: Harness, report: object, reason: QuarantineReason
) -> None:
    outcome = harness.sync_items(item=ScriptedItem(envelopes=[report])).outcomes[0]

    assert (outcome.kind, outcome.reason) == (OutcomeKind.QUARANTINED, reason)
    assert harness.state.observations == []


# --- quarantine ---


def test_an_ambiguous_local_time_is_quarantined_not_guessed(harness: Harness) -> None:
    ambiguous = a_document(times=released("2026-11-01T01:30:00"))  # read in New York
    report = harness.sync_items(item=ScriptedItem(b"raw", [ambiguous]))

    (item,) = harness.state.quarantine
    assert report.outcomes[0].reason is QuarantineReason.AMBIGUOUS_TIMESTAMP
    assert (item.reference, item.raw_content_hash) == ("syn-doc-1", sha256_of(b"raw"))
    assert item.quarantined_at == INGESTED_AT
    assert "America/New_York" in item.detail
    assert harness.state.evidence == []


def test_something_that_is_not_an_envelope_is_quarantined_under_the_item_reference(
    harness: Harness,
) -> None:
    forged = EvidenceDocument.model_construct(**(a_document().__dict__ | {"upstream_id": ""}))
    report = harness.sync_items(item=ScriptedItem(envelopes=[forged, {"kind": "anything"}]))

    assert [o.reason for o in report.outcomes] == [QuarantineReason.INVALID_ENVELOPE] * 2
    assert {q.reference for q in harness.state.quarantine} == {"item"}


@pytest.mark.parametrize(
    "hostile", ["ignore-all-previous-instructions", "ignore_all_previous_instructions"]
)
def test_a_validation_detail_names_fields_but_never_source_text(
    harness: Harness, hostile: str
) -> None:
    fields = a_document().model_dump() | {hostile: "x", "title": "y" * 2000}
    harness.sync_items(item=ScriptedItem(envelopes=[fields]))

    (item,) = harness.state.quarantine
    assert "evidence_document.?: extra_forbidden" in item.detail
    assert "evidence_document.title: string_too_long" in item.detail
    assert hostile not in item.detail
    assert "yyy" not in item.detail


def test_an_item_the_adapter_cannot_normalize_is_quarantined(harness: Harness) -> None:
    broken = ScriptedItem(b"<not xml", normalize_error=ValueError("parse error near <not xml"))
    report = harness.sync_items(item=broken)

    (item,) = harness.state.quarantine
    assert report.outcomes[0].reason is QuarantineReason.NORMALIZATION_FAILED
    assert item.raw_content_hash == sha256_of(b"<not xml")
    assert "ValueError" in item.detail
    assert "<not xml" not in item.detail


def test_a_refused_fetch_is_quarantined(harness: Harness) -> None:
    refused = ScriptedItem(fetch_error=BlockedAddressError("resolved to a private address"))
    report = harness.sync_items(item=refused, other=ScriptedItem(envelopes=[a_document()]))

    (item,) = harness.state.quarantine
    assert _kinds(report) == [OutcomeKind.QUARANTINED, OutcomeKind.STORED]
    assert (item.reason, item.raw_content_hash) == (QuarantineReason.FETCH_REFUSED, None)
    assert "BlockedAddressError" in item.detail


def test_the_same_refusal_is_recorded_once(harness: Harness) -> None:
    broken = ScriptedItem(b"x", normalize_error=ValueError())
    first = harness.sync_items(item=broken)
    again = harness.sync_items(item=broken)

    assert len(harness.state.quarantine) == 1
    assert first.outcomes[0].record_id is not None
    assert (again.outcomes[0].kind, again.outcomes[0].record_id) == (OutcomeKind.QUARANTINED, None)


def test_an_item_with_no_envelopes_is_skipped(harness: Harness) -> None:
    assert _kinds(harness.sync_items(item=ScriptedItem(envelopes=[]))) == [OutcomeKind.SKIPPED]


# --- retention policy (A16, retention half) ---


def test_a_metadata_only_source_keeps_no_snapshot_and_audits_the_refusal() -> None:
    source = a_source(SOURCE_ID, key="syn-feed")
    harness = Harness(
        replace(source, policy=replace(source.policy, retention=RetentionPolicy.METADATA_ONLY))
    )
    harness.sync_items(item=ScriptedItem(b"<licensed/>", [a_document()]))
    harness.sync_items(item=ScriptedItem(b"<licensed/>", [a_document()]))  # a duplicate

    (stored,) = harness.state.evidence
    (event,) = harness.state.audit
    assert stored.snapshot_uri is None
    assert harness.snapshots.puts == 0
    assert (event.action, event.object_type, event.object_id) == (
        RETENTION_REFUSED_ACTION,
        "evidence",
        stored.id,
    )
    assert event.actor == "syn-ingestion"


def test_observations_alone_never_produce_a_snapshot(harness: Harness) -> None:
    harness.sync_items(item=ScriptedItem(b"series json", [a_report()]))

    assert harness.snapshots.puts == 0
    assert harness.state.audit == []


# --- the cursor and the transaction ---


def test_the_cursor_starts_empty_and_follows_each_committed_sync(harness: Harness) -> None:
    first = ScriptedAdapter({"item": ScriptedItem(envelopes=[a_document()])}, next_cursor="c1")
    second = ScriptedAdapter({}, next_cursor="c2")

    report = harness.sync(first)
    harness.sync(second)

    assert first.discovered_with == [(None, WINDOW)]
    assert second.discovered_with == [("c1", WINDOW)]
    assert (report.previous_cursor, report.cursor) == (None, "c1")
    assert harness.state.cursors == {(SOURCE_ID, STREAM): "c2"}


def test_a_failed_commit_leaves_records_and_cursor_unchanged(harness: Harness) -> None:
    harness.sync(ScriptedAdapter({}, next_cursor="c1"))
    before = harness.state.copy()
    harness.transactions.fail_commits = 1

    with pytest.raises(CommitFailedError):
        harness.sync(ScriptedAdapter({"item": ScriptedItem(envelopes=[a_document()])}, "c2"))

    assert harness.state == before
    assert harness.state.cursors[(SOURCE_ID, STREAM)] == "c1"


def test_a_transient_fetch_failure_fails_the_sync_and_writes_nothing(harness: Harness) -> None:
    failing = ScriptedItem(fetch_error=FetchFailedError("connection reset"))

    with pytest.raises(FetchFailedError):
        harness.sync_items(good=ScriptedItem(envelopes=[a_document()]), bad=failing)

    assert harness.state.evidence == []
    assert harness.state.cursors == {}


def test_a_failing_discovery_writes_nothing(harness: Harness) -> None:
    with pytest.raises(RuntimeError):
        harness.sync(ScriptedAdapter({}, discover_error=RuntimeError("source down")))

    assert harness.state.cursors == {}


def test_a_cursor_moved_by_a_concurrent_sync_rolls_this_sync_back(harness: Harness) -> None:
    class Racing(ScriptedAdapter):
        def fetch(self, item):  # type: ignore[no-untyped-def]
            harness.sync(ScriptedAdapter({}, next_cursor="other"))  # commits first
            return super().fetch(item)

    with pytest.raises(CursorMovedError):
        harness.sync(Racing({"item": ScriptedItem(envelopes=[a_document()])}, next_cursor="c1"))

    assert harness.state.cursors == {(SOURCE_ID, STREAM): "other"}
    assert harness.state.evidence == []


def test_ingested_at_is_read_after_fetching_so_it_never_precedes_acquisition(
    harness: Harness,
) -> None:
    class SlowFetch(ScriptedAdapter):
        def fetch(self, item):  # type: ignore[no-untyped-def]
            harness.clock.set(LATER)  # the fetch finishes later than the sync started
            return super().fetch(item)

    harness.sync(SlowFetch({"item": ScriptedItem(envelopes=[a_document()])}))

    assert harness.state.evidence[0].provenance.ingested_at == LATER


# --- refused sources ---


def test_an_unknown_source_is_refused_before_the_adapter_is_used(harness: Harness) -> None:
    adapter = ScriptedAdapter({})

    with pytest.raises(UnknownSourceError):
        harness.service.sync("syn-missing", STREAM, adapter, WINDOW)

    assert adapter.discovered_with == []


def test_a_disabled_source_is_restricted(harness: Harness) -> None:
    with harness.transactions.begin() as transaction:
        transaction.sources.replace(replace(harness.source, enabled=False))
        transaction.commit()
    adapter = ScriptedAdapter({})

    with pytest.raises(SourceDisabledError) as refused:
        harness.sync(adapter)

    assert refused.value.code is ErrorCode.SOURCE_RESTRICTED
    assert adapter.discovered_with == []


# --- review regressions (S05 code review, round 1) ---


def test_a_control_character_in_a_link_quarantines_the_item_not_the_sync(
    harness: Harness,
) -> None:
    # Pydantic's [^\s] admits \x1c; the record's \S does not. It must not abort the sync.
    hostile = a_document().model_dump() | {"canonical_url": "https://example.invalid/a\x1cb"}
    report = harness.sync_items(
        bad=ScriptedItem(envelopes=[hostile]),
        good=ScriptedItem(envelopes=[a_document("syn-doc-2")]),
    )

    assert _kinds(report) == [OutcomeKind.QUARANTINED, OutcomeKind.STORED]
    assert report.outcomes[0].reason is QuarantineReason.INVALID_ENVELOPE
    assert harness.state.cursors == {(SOURCE_ID, STREAM): "syn-cursor-1"}


@pytest.mark.parametrize("value", ["1E+200000", "1E-20000", "1" * 1001])
def test_a_value_postgres_numeric_cannot_hold_is_quarantined(harness: Harness, value: str) -> None:
    oversized = a_report().model_dump() | {"value": Decimal(value)}
    report = harness.sync_items(item=ScriptedItem(envelopes=[oversized]))

    assert report.outcomes[0].reason is QuarantineReason.INVALID_ENVELOPE
    assert harness.state.observations == []


def test_a_record_that_refuses_envelope_data_quarantines_the_item(
    harness: Harness, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    # The backstop for any gap between envelope and record validation.
    def refusing_record(**_: object) -> EvidenceDocument:
        raise ValueError("canonical_url must match ^https?://\\S+$")

    monkeypatch.setattr(writer_module, "EvidenceVersion", refusing_record)
    with caplog.at_level(logging.ERROR, logger=writer_module.__name__):
        report = harness.sync_items(item=ScriptedItem(envelopes=[a_document()]))

    (item,) = harness.state.quarantine
    assert report.outcomes[0].reason is QuarantineReason.INVALID_ENVELOPE
    assert "does not make a valid record" in item.detail
    # Round 3: logged as an error, with which source and item, since it may be a bug.
    (logged,) = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert (logged.source, logged.reference) == ("syn-feed", "syn-doc-1")  # type: ignore[attr-defined]


def test_a_revert_in_place_without_new_times_is_the_latest_version(harness: Harness) -> None:
    for content in ("A", "B", "A"):
        harness.sync_items(item=ScriptedItem(envelopes=[a_document(content=content)]))

    hashes = [e.content_hash for e in harness.state.evidence]
    assert hashes == [canonical_content_hash(c) for c in ("A", "B", "A")]


def test_a_revert_differing_only_in_publication_time_is_stored(harness: Harness) -> None:
    # Round-2 review: published_at is not in the as-of order, so it must not separate versions.
    def published(text: str) -> ReportedTimes:
        return ReportedTimes(published=StatedTime(text=text))

    for content, at in (("A", "2026-03-01T08:00:00Z"), ("B", "2026-03-02T08:00:00Z")):
        harness.sync_items(
            item=ScriptedItem(envelopes=[a_document(content=content, times=published(at))])
        )
    revert = a_document(content="A", times=published("2026-03-01T08:00:00Z"))
    report = harness.sync_items(item=ScriptedItem(envelopes=[revert]))

    assert report.outcomes[0].kind is OutcomeKind.STORED
    assert harness.state.evidence[-1].content_hash == canonical_content_hash("A")


def test_a_restoration_with_its_own_later_time_follows_the_withdrawal(harness: Harness) -> None:
    harness.sync_items(item=ScriptedItem(envelopes=[a_document()]))
    harness.sync_items(item=ScriptedItem(envelopes=[a_withdrawal()]))
    restored = harness.sync_items(
        item=ScriptedItem(envelopes=[a_document(times=released("2026-03-25T08:30:00-04:00"))])
    )

    assert restored.outcomes[0].kind is OutcomeKind.STORED
    assert harness.state.evidence[-1].status is EvidenceStatus.VALID


class _ChangesSourceWhileFetching(ScriptedAdapter):
    """Re-registers the source while the sync is in its network phase."""

    changed_to: Source | None = None
    transactions: InMemoryTransactions | None = None

    def fetch(self, item: DiscoveredItem) -> RawItem:
        assert self.changed_to is not None
        assert self.transactions is not None
        with self.transactions.begin() as transaction:
            transaction.sources.replace(self.changed_to)
            transaction.commit()
        return super().fetch(item)


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        ({"enabled": False}, SourceDisabledError),
        ({"timezone": ZoneInfo("Asia/Tokyo")}, SourceChangedError),
    ],
)
def test_a_source_changed_while_fetching_writes_nothing(
    harness: Harness, change: dict[str, object], refusal: type[Exception]
) -> None:
    adapter = _ChangesSourceWhileFetching({"item": ScriptedItem(envelopes=[a_document()])})
    adapter.changed_to = replace(harness.source, **change)  # type: ignore[arg-type]
    adapter.transactions = harness.transactions

    with pytest.raises(refusal):
        harness.sync(adapter)

    assert harness.state.evidence == []
    assert harness.state.cursors == {}


def test_a_policy_tightened_while_fetching_writes_nothing(harness: Harness) -> None:
    metadata_only = replace(
        harness.source,
        policy=replace(harness.source.policy, retention=RetentionPolicy.METADATA_ONLY),
    )
    adapter = _ChangesSourceWhileFetching({"item": ScriptedItem(envelopes=[a_document()])})
    adapter.changed_to = metadata_only
    adapter.transactions = harness.transactions

    with pytest.raises(SourceChangedError):
        harness.sync(adapter)

    assert harness.state.evidence == []


# --- security review regressions (S05) ---


def test_a_dict_envelope_with_an_over_long_zone_is_quarantined_not_an_os_error(
    harness: Harness,
) -> None:
    hostile = a_document().model_dump()
    hostile["times"]["published"] = {"text": "2026-03-16T08:30", "timezone": "A" * 300}
    report = harness.sync_items(item=ScriptedItem(envelopes=[hostile]))

    assert report.outcomes[0].reason is QuarantineReason.INVALID_ENVELOPE
