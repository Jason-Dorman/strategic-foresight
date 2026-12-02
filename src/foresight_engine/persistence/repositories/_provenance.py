"""Mapping :class:`TimeProvenance` to and from the columns shared by observations and evidence."""

from datetime import datetime
from typing import Any, Protocol
from zoneinfo import ZoneInfo

from foresight_engine.core.timestamps import (
    AvailabilityConfidence,
    TimePrecision,
    UtcDateTime,
)
from foresight_engine.evidence.records import TimeProvenance


class _ProvenanceRow(Protocol):
    @property
    def ingested_at(self) -> datetime: ...
    @property
    def available_at(self) -> datetime | None: ...
    @property
    def availability_confidence(self) -> str | None: ...
    @property
    def published_at(self) -> datetime | None: ...
    @property
    def vintage_at(self) -> datetime | None: ...
    @property
    def original_timestamp_text(self) -> str | None: ...
    @property
    def time_precision(self) -> str | None: ...
    @property
    def source_timezone(self) -> str | None: ...


def provenance_values(provenance: TimeProvenance) -> dict[str, Any]:
    """Column values for ``provenance``."""
    zone = provenance.source_timezone
    return {
        "ingested_at": provenance.ingested_at,
        "available_at": provenance.available_at,
        "availability_confidence": provenance.availability_confidence,
        "published_at": provenance.published_at,
        "vintage_at": provenance.vintage_at,
        "original_timestamp_text": provenance.original_timestamp_text,
        "time_precision": provenance.time_precision,
        "source_timezone": None if zone is None else zone_key(zone),
    }


def provenance_from(row: _ProvenanceRow) -> TimeProvenance:
    """The :class:`TimeProvenance` stored in ``row`` (timestamps are already UTC)."""
    confidence = row.availability_confidence
    precision = row.time_precision
    zone = row.source_timezone
    return TimeProvenance(
        ingested_at=UtcDateTime(row.ingested_at),
        available_at=_optional_instant(row.available_at),
        availability_confidence=None if confidence is None else AvailabilityConfidence(confidence),
        published_at=_optional_instant(row.published_at),
        vintage_at=_optional_instant(row.vintage_at),
        original_timestamp_text=row.original_timestamp_text,
        time_precision=None if precision is None else TimePrecision(precision),
        source_timezone=None if zone is None else ZoneInfo(zone),
    )


def zone_key(zone: ZoneInfo) -> str:
    """The IANA name to store for ``zone``.

    Raises:
        ValueError: ``zone`` was loaded from a file and has no name, so it could not be
            loaded again from the stored value.
    """
    if zone.key is None:
        raise ValueError("a time zone without an IANA name cannot be stored")
    return zone.key


def _optional_instant(value: datetime | None) -> UtcDateTime | None:
    return None if value is None else UtcDateTime(value)
