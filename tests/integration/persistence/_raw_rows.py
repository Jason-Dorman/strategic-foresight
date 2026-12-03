"""Valid rows written with plain SQL, bypassing the domain records and repositories.

Constraint tests start from one of these rows and break one column, to prove the database
itself refuses the bad value, whatever code wrote it.
"""

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, insert

from foresight_engine.persistence.schema import (
    AuditEventRow,
    Base,
    EvidenceRow,
    JobRunRow,
    ObservationRow,
    QuarantinedItemRow,
    SeriesRow,
    SourceCursorRow,
    SourceRow,
)
from tests.synthetic import AVAILABLE_AT, INGESTED_AT, digest_of, instant

SOURCE_ID = UUID(int=0x501)
SERIES_ID = UUID(int=0x5E1)


def source_row(**overrides: Any) -> dict[str, Any]:
    return {
        "id": SOURCE_ID,
        "key": "syn-raw-source",
        "name": "Synthetic source",
        "publisher": "Synthetic publisher",
        "domain": "macro_us",
        "content_kind": "time_series",
        "retrieval_method": "api",
        "canonical_url": "https://example.invalid/syn",
        "trust_tier": "primary",
        "cadence": "monthly",
        "rate_limit_per_minute": 60,
        "timezone": "America/New_York",
        "license": "synthetic-test-license",
        "retention_policy": "metadata_only",
        "export_allowed": False,
        "provider_transmission_allowed": False,
        "enabled": True,
        **overrides,
    }


def series_row(**overrides: Any) -> dict[str, Any]:
    return {
        "id": SERIES_ID,
        "source_id": SOURCE_ID,
        "upstream_key": "syn-RAW",
        "title": "Synthetic series",
        "frequency": "monthly",
        "unit": "index",
        "geography": "US",
        "allowed_transforms": ["difference"],
        **overrides,
    }


def source_cursor_row(**overrides: Any) -> dict[str, Any]:
    return {
        "id": UUID(int=0xC0),
        "source_id": SOURCE_ID,
        "stream": "syn-stream",
        "cursor": "syn-cursor-1",
        "last_success_at": None,
        "updated_at": INGESTED_AT,
        **overrides,
    }


def _provenance(**overrides: Any) -> dict[str, Any]:
    return {
        "ingested_at": INGESTED_AT,
        "available_at": AVAILABLE_AT,
        "availability_confidence": "conservative_estimate",
        "published_at": None,
        "vintage_at": AVAILABLE_AT,
        "original_timestamp_text": "2026-03-15",
        "time_precision": "day",
        "source_timezone": "America/New_York",
        **overrides,
    }


def observation_row(**overrides: Any) -> dict[str, Any]:
    columns = {
        "id": UUID(int=0x0B5),
        "series_id": SERIES_ID,
        "period_start": date(2026, 3, 1),
        "period_end": date(2026, 3, 31),
        "version": 1,
        "status": "valid",
        "value": Decimal("1.5"),
        "unit": "index",
    }
    provenance = {key: overrides.pop(key) for key in list(overrides) if key in _provenance()}
    return {**columns, **_provenance(**provenance), **overrides}


def evidence_row(**overrides: Any) -> dict[str, Any]:
    columns = {
        "id": UUID(int=0xE1),
        "source_id": SOURCE_ID,
        "upstream_id": "syn-item-1",
        "version": 1,
        "status": "valid",
        "content_hash": digest_of("syn"),
        "document_type": "press_release",
        "publisher": "Synthetic publisher",
        "license": "synthetic-test-license",
        "extraction_method": "syn-extractor-v1",
        "title": "Synthetic item",
        "canonical_url": "https://example.invalid/syn/item-1",
        "snapshot_uri": None,
        "event_time": None,
    }
    provenance = {key: overrides.pop(key) for key in list(overrides) if key in _provenance()}
    return {**columns, **_provenance(**provenance), **overrides}


def job_run_row(**overrides: Any) -> dict[str, Any]:
    return {
        "id": UUID(int=0x10B),
        "job_type": "sync_source",
        "idempotency_key": "sync_source:syn-raw-source:2026-03-16",
        "payload": {"source": "syn-raw-source"},
        "payload_hash": digest_of("payload"),
        "status": "queued",
        "priority": 0,
        "attempts": 0,
        "max_attempts": 5,
        "run_after": INGESTED_AT,
        "lease_expires_at": None,
        "enqueued_at": INGESTED_AT,
        "started_at": None,
        "finished_at": None,
        "last_error": None,
        **overrides,
    }


def audit_event_row(**overrides: Any) -> dict[str, Any]:
    return {
        "id": UUID(int=0xA0),
        "occurred_at": instant(2026, 3, 16, 14),
        "actor": "syn-operator",
        "action": "source.enabled",
        "object_type": "source",
        "object_id": SOURCE_ID,
        "before_version_id": None,
        "after_version_id": None,
        **overrides,
    }


def quarantined_item_row(**overrides: Any) -> dict[str, Any]:
    return {
        "id": UUID(int=0x0A7),
        "source_id": SOURCE_ID,
        "reference": "syn-item-1",
        "reason": "invalid_envelope",
        "detail": "envelope failed validation: title: string_too_long",
        "raw_content_hash": digest_of("raw"),
        "quarantined_at": INGESTED_AT,
        **overrides,
    }


ROW_BUILDERS: dict[type[Base], Any] = {
    SourceRow: source_row,
    SeriesRow: series_row,
    SourceCursorRow: source_cursor_row,
    ObservationRow: observation_row,
    EvidenceRow: evidence_row,
    JobRunRow: job_run_row,
    AuditEventRow: audit_event_row,
    QuarantinedItemRow: quarantined_item_row,
}


def insert_parents(connection: Connection) -> None:
    """Insert the source and series that every other raw row refers to."""
    connection.execute(insert(SourceRow).values(source_row()))
    connection.execute(insert(SeriesRow).values(series_row()))
