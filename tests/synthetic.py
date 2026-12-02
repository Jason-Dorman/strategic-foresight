"""Builders of valid, clearly synthetic domain records for tests (TESTING-STRATEGY "Fixture rules").

Every key and upstream id starts with ``syn-``. Each builder returns a valid record; tests
change one field at a time with ``dataclasses.replace`` or the keyword arguments.
"""

import hashlib
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from foresight_engine.core.audit import AuditEvent
from foresight_engine.core.digests import Sha256Digest, as_sha256
from foresight_engine.core.timestamps import (
    AvailabilityConfidence,
    TimePrecision,
    UtcDateTime,
    as_utc,
    available_at_for_release_date,
)
from foresight_engine.evidence.records import (
    Cadence,
    ContentKind,
    EvidenceStatus,
    EvidenceVersion,
    ObservationPeriod,
    ObservationStatus,
    ObservationVersion,
    RetentionPolicy,
    RetrievalMethod,
    Series,
    Source,
    SourcePolicy,
    TimeProvenance,
    Transform,
    TrustTier,
)

NEW_YORK = ZoneInfo("America/New_York")
INGESTED_AT = as_utc(datetime(2026, 3, 16, 13, 5, tzinfo=UTC))
RELEASE_DATE = date(2026, 3, 15)
AVAILABLE_AT = available_at_for_release_date(RELEASE_DATE, NEW_YORK)
"""End of 2026-03-15 in New York, i.e. 2026-03-16 03:59:59.999999 UTC (spec 5.3)."""
MARCH_2026 = ObservationPeriod(date(2026, 3, 1), date(2026, 3, 31))


def instant(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> UtcDateTime:
    """A UTC instant, e.g. ``instant(2026, 3, 15, 12)``."""
    return as_utc(datetime(year, month, day, hour, minute, tzinfo=UTC))


def digest_of(text: str) -> Sha256Digest:
    """The SHA-256 digest of ``text``, standing in for a canonical content hash."""
    return as_sha256(hashlib.sha256(text.encode()).hexdigest())


def a_source(source_id: UUID, key: str = "syn-source") -> Source:
    return Source(
        id=source_id,
        key=key,
        name="Synthetic statistics office",
        publisher="Synthetic publisher",
        domain="macro_us",
        content_kind=ContentKind.TIME_SERIES,
        retrieval_method=RetrievalMethod.API,
        canonical_url="https://example.invalid/syn",
        trust_tier=TrustTier.PRIMARY,
        cadence=Cadence.MONTHLY,
        rate_limit_per_minute=60,
        timezone=NEW_YORK,
        policy=SourcePolicy(
            license="synthetic-test-license",
            retention=RetentionPolicy.FULL_CONTENT,
            export_allowed=False,
            provider_transmission_allowed=False,
        ),
        enabled=True,
    )


def a_series(series_id: UUID, source_id: UUID, upstream_key: str = "syn-SERIES") -> Series:
    return Series(
        id=series_id,
        source_id=source_id,
        upstream_key=upstream_key,
        title="Synthetic monthly index",
        frequency=Cadence.MONTHLY,
        unit="index",
        geography="US",
        allowed_transforms=frozenset({Transform.PERCENT_CHANGE, Transform.DIFFERENCE}),
    )


def a_provenance() -> TimeProvenance:
    """Provenance of a date-only release, made available at a conservative end of day."""
    return TimeProvenance(
        ingested_at=INGESTED_AT,
        available_at=AVAILABLE_AT,
        availability_confidence=AvailabilityConfidence.CONSERVATIVE_ESTIMATE,
        published_at=None,
        vintage_at=AVAILABLE_AT,
        original_timestamp_text=RELEASE_DATE.isoformat(),
        time_precision=TimePrecision.DAY,
        source_timezone=NEW_YORK,
    )


def an_observation(observation_id: UUID, series_id: UUID, **changes: Any) -> ObservationVersion:
    """A valid March 2026 observation, version 1, with ``changes`` applied."""
    observation = ObservationVersion(
        id=observation_id,
        series_id=series_id,
        period=MARCH_2026,
        version=1,
        status=ObservationStatus.VALID,
        value=Decimal("101.25"),
        unit="index",
        provenance=a_provenance(),
    )
    return replace(observation, **changes)


def an_evidence(
    evidence_id: UUID,
    source_id: UUID,
    *,
    version: int = 1,
    upstream_id: str = "syn-press-release-1",
    content: str = "synthetic body v1",
) -> EvidenceVersion:
    return EvidenceVersion(
        id=evidence_id,
        source_id=source_id,
        upstream_id=upstream_id,
        version=version,
        status=EvidenceStatus.VALID,
        content_hash=digest_of(content),
        document_type="press_release",
        publisher="Synthetic publisher",
        license="synthetic-test-license",
        extraction_method="syn-extractor-v1",
        provenance=a_provenance(),
        title="Synthetic press release",
        canonical_url="https://example.invalid/syn/press-release-1",
        snapshot_uri=None,
        event_time=instant(2026, 3, 14, 18),
    )


def an_audit_event(
    event_id: UUID,
    object_id: UUID,
    occurred_at: UtcDateTime = INGESTED_AT,
) -> AuditEvent:
    return AuditEvent(
        id=event_id,
        occurred_at=occurred_at,
        actor="syn-operator",
        action="source.enabled",
        object_type="source",
        object_id=object_id,
        before_version_id=None,
        after_version_id=None,
    )
