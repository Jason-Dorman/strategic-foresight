"""Writing one envelope as a versioned record, or as a quarantine record (spec 5.4).

The writer works inside one ingestion transaction for one source. For each envelope it:

1. validates it again (an adapter's envelope is not trusted to be what its type says);
2. reads its stated times into ``TimeProvenance``;
3. resolves what it refers to (a registered series, the item's stored versions);
4. stores a new version, acknowledges a duplicate, or skips a withdrawal of nothing.

Any refusal on the way is recorded in quarantine with a reason. The values the source does
not decide are set here: the license in force (the source policy's, never the adapter's), the
snapshot location (only when the policy permitted keeping one) and ``ingested_at``.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from pydantic import ValidationError

from foresight_engine.core.audit import AuditEvent
from foresight_engine.core.digests import Sha256Digest
from foresight_engine.core.ids import IdGenerator
from foresight_engine.core.repositories import DuplicateRecordError
from foresight_engine.core.timestamps import UtcDateTime
from foresight_engine.evidence.content_hash import canonical_content_hash
from foresight_engine.evidence.envelopes import (
    ENVELOPE,
    KNOWN_FIELD_NAMES,
    Envelope,
    EvidenceDocument,
    EvidenceWithdrawal,
    ObservationReport,
    ObservationWithdrawal,
    SeriesPeriod,
)
from foresight_engine.evidence.ingestion.outcomes import (
    ItemOutcome,
    ItemRejectedError,
    OutcomeKind,
    RecordRefusedError,
)
from foresight_engine.evidence.ingestion.provenance import ProvenanceReader
from foresight_engine.evidence.ingestion.versioning import (
    ItemHistory,
    evidence_content,
    observation_content,
    store_version,
)
from foresight_engine.evidence.quarantine import (
    MAX_DETAIL_LENGTH,
    QuarantinedItem,
    QuarantineReason,
)
from foresight_engine.evidence.records import (
    EvidenceStatus,
    EvidenceVersion,
    ObservationPeriod,
    ObservationStatus,
    ObservationVersion,
    Series,
    Source,
)
from foresight_engine.evidence.transactions import IngestionTransaction

_logger = logging.getLogger(__name__)

RETENTION_REFUSED_ACTION = "snapshot.retention_refused"
"""Audit action recorded when a source's policy kept a fetched document from being retained."""

_MAX_REPORTED_PROBLEMS = 10


@dataclass(frozen=True)
class FetchedContent:
    """What ingestion knows about the fetched item an envelope came from."""

    reference: str
    """The discovered item's reference."""
    raw_hash: Sha256Digest | None
    snapshot_uri: str | None
    """Where the permitted snapshot of the item is stored, if one was kept."""
    snapshot_withheld: bool
    """The source's retention policy refused to keep the item's content."""


class EnvelopeWriter:
    """Stores the envelopes of one sync of one source, in one transaction."""

    def __init__(
        self,
        transaction: IngestionTransaction,
        source: Source,
        ids: IdGenerator,
        ingested_at: UtcDateTime,
        actor: str,
    ) -> None:
        self._transaction = transaction
        self._source = source
        self._ids = ids
        self._ingested_at = ingested_at
        self._actor = actor
        self._times = ProvenanceReader(source.timezone, ingested_at)
        self._series: dict[str, Series | None] = {}

    def write(self, envelope: object, fetched: FetchedContent) -> ItemOutcome:
        """Store, acknowledge, skip or quarantine one envelope."""
        try:
            validated = ENVELOPE.validate_python(envelope)
        except ValidationError as error:
            rejection = ItemRejectedError(
                QuarantineReason.INVALID_ENVELOPE, _validation_detail(error)
            )
            return self.quarantine(fetched.reference, rejection, fetched.raw_hash)
        reference = _reference_of(validated)
        try:
            return self._store(validated, fetched)
        except RecordRefusedError as refusal:
            # An error, not a warning: every value ingestion computes itself is valid by
            # construction, so this may be a bug in ingestion and must be seen.
            _logger.error(
                "a record refused its values; the item is quarantined",
                extra={"source": self._source.key, "reference": reference},
                exc_info=True,
            )
            return self.quarantine(reference, refusal, fetched.raw_hash)
        except ItemRejectedError as rejection:
            return self.quarantine(reference, rejection, fetched.raw_hash)

    def _store(self, envelope: Envelope, fetched: FetchedContent) -> ItemOutcome:
        match envelope:
            case EvidenceDocument():
                return self._document(envelope, fetched)
            case EvidenceWithdrawal():
                return self._evidence_withdrawal(envelope)
            case ObservationReport():
                return self._observation(envelope)
            case ObservationWithdrawal():
                return self._observation_withdrawal(envelope)

    def quarantine(
        self, reference: str, rejection: ItemRejectedError, raw_hash: Sha256Digest | None
    ) -> ItemOutcome:
        """Record a refused item. The same refusal seen before is recorded once."""
        item = QuarantinedItem(
            id=self._ids.new_id(),
            source_id=self._source.id,
            reference=reference,
            reason=rejection.reason,
            detail=_bounded(rejection.detail),
            raw_content_hash=raw_hash,
            quarantined_at=self._ingested_at,
        )
        record_id: UUID | None = item.id
        try:
            self._transaction.quarantine.add(item)
        except DuplicateRecordError:
            record_id = None
        _logger.warning(
            "ingestion quarantined an item",
            extra={"source": self._source.key, "reason": item.reason, "detail": item.detail},
        )
        return ItemOutcome(
            OutcomeKind.QUARANTINED, reference, record_id=record_id, reason=item.reason
        )

    # --- evidence ---

    def _document(self, envelope: EvidenceDocument, fetched: FetchedContent) -> ItemOutcome:
        provenance = self._times.read(envelope.times)
        event_time = self._times.instant("event", envelope.event_time)
        content_hash = canonical_content_hash(envelope.content)
        source = self._source

        def build(_: Sequence[EvidenceVersion], new_id: UUID, version: int) -> EvidenceVersion:
            return _record(
                EvidenceVersion,
                id=new_id,
                source_id=source.id,
                upstream_id=envelope.upstream_id,
                version=version,
                status=EvidenceStatus.VALID,
                content_hash=content_hash,
                document_type=envelope.document_type,
                publisher=envelope.publisher or source.publisher,
                license=source.policy.license,
                extraction_method=envelope.extraction_method,
                provenance=provenance,
                title=envelope.title,
                canonical_url=envelope.canonical_url,
                snapshot_uri=fetched.snapshot_uri,
                event_time=event_time,
            )

        outcome = store_version(
            self._evidence_history(envelope.upstream_id), build, self._ids, envelope.upstream_id
        )
        if outcome.kind is OutcomeKind.STORED and fetched.snapshot_withheld:
            self._audit_retention_refused(outcome)
        return outcome

    def _evidence_withdrawal(self, envelope: EvidenceWithdrawal) -> ItemOutcome:
        provenance = self._times.read(envelope.times)
        policy = self._source.policy

        def build(
            stored: Sequence[EvidenceVersion], new_id: UUID, version: int
        ) -> EvidenceVersion | None:
            if not stored:
                return None
            latest = stored[-1]
            # The tombstone describes the item it withdraws, so it repeats its descriptive
            # fields; its content hash is the hash of the content withdrawn.
            return _record(
                replace,
                latest,
                id=new_id,
                version=version,
                status=EvidenceStatus.WITHDRAWN,
                license=policy.license,
                extraction_method=envelope.extraction_method,
                provenance=provenance,
                snapshot_uri=None,
            )

        return store_version(
            self._evidence_history(envelope.upstream_id), build, self._ids, envelope.upstream_id
        )

    def _evidence_history(self, upstream_id: str) -> ItemHistory[EvidenceVersion]:
        repository = self._transaction.evidence
        return ItemHistory(
            load=lambda: repository.versions(self._source.id, upstream_id),
            append=repository.append,
            content=evidence_content,
        )

    def _audit_retention_refused(self, outcome: ItemOutcome) -> None:
        if outcome.record_id is None:
            raise ValueError("a stored outcome carries the stored version's id")
        self._transaction.audit.append(
            AuditEvent(
                id=self._ids.new_id(),
                occurred_at=self._ingested_at,
                actor=self._actor,
                action=RETENTION_REFUSED_ACTION,
                object_type="evidence",
                object_id=outcome.record_id,
                after_version_id=outcome.record_id,
            )
        )

    # --- observations ---

    def _observation(self, envelope: ObservationReport) -> ItemOutcome:
        series = self._registered_series(envelope.period)
        if envelope.unit != series.unit:
            raise ItemRejectedError(
                QuarantineReason.UNIT_MISMATCH,
                f"the observation's unit differs from the registered series unit {series.unit!r}",
            )
        provenance = self._times.read(envelope.times)
        value = envelope.value
        status = ObservationStatus.MISSING if value is None else ObservationStatus.VALID

        def build(
            _: Sequence[ObservationVersion], new_id: UUID, version: int
        ) -> ObservationVersion:
            return _record(
                ObservationVersion,
                id=new_id,
                series_id=series.id,
                period=_period(envelope.period),
                version=version,
                status=status,
                value=value,
                unit=series.unit,
                provenance=provenance,
            )

        return store_version(
            self._observation_history(series, envelope.period),
            build,
            self._ids,
            _period_reference(envelope.period),
        )

    def _observation_withdrawal(self, envelope: ObservationWithdrawal) -> ItemOutcome:
        series = self._registered_series(envelope.period)
        provenance = self._times.read(envelope.times)

        def build(
            stored: Sequence[ObservationVersion], new_id: UUID, version: int
        ) -> ObservationVersion | None:
            if not stored:
                return None
            return _record(
                replace,
                stored[-1],
                id=new_id,
                version=version,
                status=ObservationStatus.WITHDRAWN,
                value=None,
                provenance=provenance,
            )

        return store_version(
            self._observation_history(series, envelope.period),
            build,
            self._ids,
            _period_reference(envelope.period),
        )

    def _observation_history(
        self, series: Series, period: SeriesPeriod
    ) -> ItemHistory[ObservationVersion]:
        repository = self._transaction.observations
        return ItemHistory(
            load=lambda: repository.versions(series.id, _period(period)),
            append=repository.append,
            content=observation_content,
        )

    def _registered_series(self, period: SeriesPeriod) -> Series:
        key = period.series_key
        if key not in self._series:
            self._series[key] = self._transaction.series.find(self._source.id, key)
        series = self._series[key]
        if series is None:
            raise ItemRejectedError(
                QuarantineReason.UNKNOWN_SERIES,
                "the observation names a series that is not registered for this source",
            )
        return series


def _period(period: SeriesPeriod) -> ObservationPeriod:
    return ObservationPeriod(period.period_start, period.period_end)


def _period_reference(period: SeriesPeriod) -> str:
    return f"{period.series_key}@{period.period_start.isoformat()}/{period.period_end.isoformat()}"


def _reference_of(
    envelope: EvidenceDocument | EvidenceWithdrawal | ObservationReport | ObservationWithdrawal,
) -> str:
    match envelope:
        case EvidenceDocument() | EvidenceWithdrawal():
            return envelope.upstream_id
        case ObservationReport() | ObservationWithdrawal():
            return _period_reference(envelope.period)


def _validation_detail(error: ValidationError) -> str:
    """Where and how validation failed: field paths and error codes, never input values.

    A path segment that isn't one of the envelope models' own field names, a kind or a list
    index (an unknown field's name comes from the source) is shown as ``?``.
    """
    problems = error.errors(include_url=False, include_context=False, include_input=False)
    described = [
        f"{_location(problem['loc'])}: {problem['type']}"
        for problem in problems[:_MAX_REPORTED_PROBLEMS]
    ]
    more = len(problems) - len(described)
    suffix = f"; and {more} more" if more > 0 else ""
    return "envelope failed validation: " + "; ".join(described) + suffix


def _location(location: tuple[int | str, ...]) -> str:
    parts = [
        str(part) if isinstance(part, int) or part in KNOWN_FIELD_NAMES else "?"
        for part in location
    ]
    return ".".join(parts) or "envelope"


def _bounded(detail: str) -> str:
    if len(detail) <= MAX_DETAIL_LENGTH:
        return detail
    return detail[: MAX_DETAIL_LENGTH - 1] + "…"


def _record[**P, T](make: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    """Build a record from envelope data; a record that refuses the data quarantines the item.

    The envelope checks are meant to catch everything the records refuse; this is the backstop,
    so a gap between the two quarantines one item instead of failing every retry of the sync.
    Record validation messages name fields, never their values.
    """
    try:
        return make(*args, **kwargs)
    except ValueError as error:
        raise RecordRefusedError(
            QuarantineReason.INVALID_ENVELOPE, f"the envelope does not make a valid record: {error}"
        ) from error
