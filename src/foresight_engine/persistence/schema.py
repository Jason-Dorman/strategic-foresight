"""SQLAlchemy models of the stored schema (spec 10.2; DATA-MODEL.md).

These models describe the schema the Alembic migrations create. They are the target of the
drift check: after the migrations run, comparing the database with this metadata must find no
difference (tests/integration/persistence/test_migrations.py). The migrations, not
``metadata.create_all``, create the real schema.

Rows of these classes never leave the persistence package. Repositories map them to and from
the domain records in ``evidence.records`` and ``core.audit``.

Not described here, because the drift check cannot compare them: the append-only triggers on
``observations``, ``evidence`` and ``audit_events`` (migration ``0001``) and on
``quarantined_items`` (migration ``0002``).

Conventions: UUID primary keys supplied by the application's ``IdGenerator`` (no database
defaults, so tests are deterministic); every instant is ``timestamptz`` through
:class:`UtcTimestamp`; enumerations are text columns with check constraints.
"""

from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    MetaData,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from foresight_engine.core.digests import SHA256_HEX_PATTERN
from foresight_engine.core.timestamps import AvailabilityConfidence, TimePrecision
from foresight_engine.evidence.quarantine import MAX_DETAIL_LENGTH, QuarantineReason
from foresight_engine.evidence.records import (
    DOMAIN_PATTERN,
    SOURCE_KEY_PATTERN,
    WEB_URL_PATTERN,
    Cadence,
    ContentKind,
    EvidenceStatus,
    ObservationStatus,
    RetentionPolicy,
    RetrievalMethod,
    Transform,
    TrustTier,
)
from foresight_engine.persistence.types import UtcTimestamp

NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}

JOB_STATUSES = ("queued", "running", "succeeded", "dead_letter")
"""Job states from ADR-0003. The job system (S09) adds the domain type that uses them."""


def _one_of(column: str, values: Iterable[str]) -> str:
    """SQL that a text column holds one of ``values`` (NULL passes: nullability is separate)."""
    return f"{column} IN ({', '.join(_literal(value) for value in values)})"


def _literal(value: str) -> str:
    if "'" in value:  # values are code constants; refuse anything that would need escaping
        raise ValueError(f"unexpected quote in constant {value!r}")
    return f"'{value}'"


def _not_blank(column: str) -> str:
    """SQL that a text column contains a non-whitespace character (NULL passes)."""
    return rf"{column} ~ '\S'"


def _matches(column: str, pattern: str) -> str:
    return f"{column} ~ {_literal(pattern)}"


def _check(sql: str, name: str) -> CheckConstraint:
    return CheckConstraint(sql, name=name)


def _finite_checks(*columns: str) -> tuple[CheckConstraint, ...]:
    """Refuse 'infinity' and '-infinity' instants (NULL passes).

    ``timestamptz`` accepts both, but '-infinity' would satisfy every ``available_at <= cutoff``
    test, and Python cannot represent either, so one such row would break every read.
    """
    return tuple(_check(f"isfinite({column})", f"{column}_finite") for column in columns)


def _not_blank_checks(*columns: str) -> tuple[CheckConstraint, ...]:
    return tuple(_check(_not_blank(column), f"{column}_not_blank") for column in columns)


class Base(DeclarativeBase):
    """Declarative base: one metadata with a naming convention, and the column type map."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        str: Text,
        datetime: UtcTimestamp,
        date: Date,
        UUID: Uuid,
        Decimal: Numeric,
    }


metadata = Base.metadata


class SourceRow(Base):
    """``sources``: the source registry. Mutable (e.g. ``enabled``); changes are audited."""

    __tablename__ = "sources"
    __table_args__ = (
        UniqueConstraint("key"),
        _check(_matches("key", SOURCE_KEY_PATTERN), "key_format"),
        _check(_matches("domain", DOMAIN_PATTERN), "domain_format"),
        _check(_matches("canonical_url", WEB_URL_PATTERN), "canonical_url_format"),
        _check(_one_of("content_kind", ContentKind), "content_kind_values"),
        _check(_one_of("retrieval_method", RetrievalMethod), "retrieval_method_values"),
        _check(_one_of("trust_tier", TrustTier), "trust_tier_values"),
        _check(_one_of("cadence", Cadence), "cadence_values"),
        _check(_one_of("retention_policy", RetentionPolicy), "retention_policy_values"),
        _check("rate_limit_per_minute >= 1", "rate_limit_positive"),
        *_not_blank_checks("name", "publisher", "timezone", "license"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    key: Mapped[str]
    name: Mapped[str]
    publisher: Mapped[str]
    domain: Mapped[str]
    content_kind: Mapped[str]
    retrieval_method: Mapped[str]
    canonical_url: Mapped[str | None]
    trust_tier: Mapped[str]
    cadence: Mapped[str]
    rate_limit_per_minute: Mapped[int]
    timezone: Mapped[str]
    license: Mapped[str]
    retention_policy: Mapped[str]
    export_allowed: Mapped[bool]
    provider_transmission_allowed: Mapped[bool]
    enabled: Mapped[bool]


class SourceCursorRow(Base):
    """``source_cursors``: one sync position per source stream (spec 10.2). Mutable.

    Ingestion moves a cursor by compare-and-set, as the last write of the transaction that
    stores the items it covers, so it moves exactly when they are committed (S05).
    """

    __tablename__ = "source_cursors"
    __table_args__ = (
        UniqueConstraint("source_id", "stream"),
        *_not_blank_checks("stream"),
        *_finite_checks("last_success_at", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    stream: Mapped[str]
    cursor: Mapped[str]
    last_success_at: Mapped[datetime | None]
    updated_at: Mapped[datetime]


class SeriesRow(Base):
    """``series``: configured time series, unique per source and upstream key."""

    __tablename__ = "series"
    __table_args__ = (
        UniqueConstraint("source_id", "upstream_key"),
        _check(_one_of("frequency", Cadence), "frequency_values"),
        _check(
            "allowed_transforms <@ ARRAY["
            + ", ".join(_literal(transform) for transform in Transform)
            + "]::text[]",
            "allowed_transforms_values",
        ),
        *_not_blank_checks("upstream_key", "title", "unit", "geography"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    upstream_key: Mapped[str]
    title: Mapped[str]
    frequency: Mapped[str]
    unit: Mapped[str]
    geography: Mapped[str]
    allowed_transforms: Mapped[list[str]] = mapped_column(ARRAY(Text))


class _TimeProvenanceColumns:
    """The columns of :class:`~foresight_engine.evidence.records.TimeProvenance`.

    A column-declaration mixin, SQLAlchemy's idiom for columns repeated across tables. It
    carries no behaviour; each table adds :func:`_time_provenance_checks` itself.
    """

    ingested_at: Mapped[datetime]
    available_at: Mapped[datetime | None]
    availability_confidence: Mapped[str | None]
    published_at: Mapped[datetime | None]
    vintage_at: Mapped[datetime | None]
    original_timestamp_text: Mapped[str | None]
    time_precision: Mapped[str | None]
    source_timezone: Mapped[str | None]


def _time_provenance_checks() -> tuple[CheckConstraint, ...]:
    return (
        _check(
            "(available_at IS NULL) = (availability_confidence IS NULL)",
            "confidence_iff_available_at",
        ),
        _check(
            "(original_timestamp_text IS NULL) = (time_precision IS NULL)",
            "precision_iff_timestamp_text",
        ),
        _check(
            _one_of("availability_confidence", AvailabilityConfidence),
            "availability_confidence_values",
        ),
        _check(_one_of("time_precision", TimePrecision), "time_precision_values"),
        *_not_blank_checks("original_timestamp_text", "source_timezone"),
        *_finite_checks("ingested_at", "available_at", "published_at", "vintage_at"),
    )


class ObservationRow(_TimeProvenanceColumns, Base):
    """``observations``: append-only versions of series values (trigger in migration 0001)."""

    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("series_id", "period_start", "period_end", "version"),
        _check("period_start <= period_end", "period_ordered"),
        _check("version >= 1", "version_positive"),
        _check(_one_of("status", ObservationStatus), "status_values"),
        _check(
            f"(status = {_literal(ObservationStatus.VALID)}) = (value IS NOT NULL)",
            "value_iff_valid",
        ),
        _check(
            "value NOT IN ('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric)",
            "value_finite",
        ),
        *_not_blank_checks("unit"),
        *_time_provenance_checks(),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    series_id: Mapped[UUID] = mapped_column(ForeignKey("series.id"))
    period_start: Mapped[date]
    period_end: Mapped[date]
    version: Mapped[int]
    status: Mapped[str]
    value: Mapped[Decimal | None]
    unit: Mapped[str]


class EvidenceRow(_TimeProvenanceColumns, Base):
    """``evidence``: append-only versions of document-like items (trigger in migration 0001)."""

    __tablename__ = "evidence"
    __table_args__ = (
        UniqueConstraint("source_id", "upstream_id", "version"),
        Index(None, "available_at"),
        Index(None, "ingested_at"),
        _check("version >= 1", "version_positive"),
        _check(_one_of("status", EvidenceStatus), "status_values"),
        _check(_matches("content_hash", SHA256_HEX_PATTERN), "content_hash_format"),
        _check(_matches("canonical_url", WEB_URL_PATTERN), "canonical_url_format"),
        *_not_blank_checks(
            "upstream_id",
            "document_type",
            "publisher",
            "license",
            "extraction_method",
            "title",
            "snapshot_uri",
        ),
        *_finite_checks("event_time"),
        *_time_provenance_checks(),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    upstream_id: Mapped[str]
    version: Mapped[int]
    status: Mapped[str]
    content_hash: Mapped[str]
    document_type: Mapped[str]
    publisher: Mapped[str]
    license: Mapped[str]
    extraction_method: Mapped[str]
    title: Mapped[str | None]
    canonical_url: Mapped[str | None]
    snapshot_uri: Mapped[str | None]
    event_time: Mapped[datetime | None]


class QuarantinedItemRow(Base):
    """``quarantined_items``: items ingestion refused (append-only, trigger in migration 0002).

    The same refusal is stored once: (source, reference, reason, raw content hash) is unique,
    and a missing hash counts as equal to another missing hash (``NULLS NOT DISTINCT``).
    """

    __tablename__ = "quarantined_items"
    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "reference",
            "reason",
            "raw_content_hash",
            name="uq_quarantined_items_refusal",
            postgresql_nulls_not_distinct=True,
        ),
        Index(None, "source_id", "quarantined_at"),
        _check(_one_of("reason", QuarantineReason), "reason_values"),
        _check(_matches("raw_content_hash", SHA256_HEX_PATTERN), "raw_content_hash_format"),
        _check(f"char_length(detail) <= {MAX_DETAIL_LENGTH}", "detail_length"),
        *_not_blank_checks("reference", "detail"),
        *_finite_checks("quarantined_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    reference: Mapped[str]
    reason: Mapped[str]
    detail: Mapped[str]
    raw_content_hash: Mapped[str | None]
    quarantined_at: Mapped[datetime]


class JobRunRow(Base):
    """``job_runs``: the durable job queue and ledger (ADR-0003). Mutable as jobs progress.

    The checks keep each status consistent with its lease and timestamps. Claiming, leases,
    retries and dead letters are implemented by the job system (S09).
    """

    __tablename__ = "job_runs"
    __table_args__ = (
        UniqueConstraint("idempotency_key"),
        Index(
            "ix_job_runs_claimable",
            "priority",
            "run_after",
            postgresql_where=text("status = 'queued'"),
        ),
        Index(
            "ix_job_runs_lease_expires_at",
            "lease_expires_at",
            postgresql_where=text("status = 'running'"),
        ),
        _check(_one_of("status", JOB_STATUSES), "status_values"),
        _check("jsonb_typeof(payload) = 'object'", "payload_is_object"),
        _check(_matches("payload_hash", SHA256_HEX_PATTERN), "payload_hash_format"),
        _check("attempts >= 0", "attempts_not_negative"),
        _check("max_attempts >= 1", "max_attempts_positive"),
        _check("attempts <= max_attempts", "attempts_within_max"),
        _check("(status = 'running') = (lease_expires_at IS NOT NULL)", "lease_iff_running"),
        _check("status = 'queued' OR started_at IS NOT NULL", "started_unless_queued"),
        _check(
            "(status IN ('succeeded', 'dead_letter')) = (finished_at IS NOT NULL)",
            "finished_iff_terminal",
        ),
        _check("finished_at >= started_at", "finished_after_started"),
        *_not_blank_checks("job_type", "idempotency_key"),
        *_finite_checks(
            "run_after", "lease_expires_at", "enqueued_at", "started_at", "finished_at"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    job_type: Mapped[str]
    idempotency_key: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    payload_hash: Mapped[str]
    status: Mapped[str]
    priority: Mapped[int] = mapped_column(SmallInteger)
    attempts: Mapped[int]
    max_attempts: Mapped[int]
    run_after: Mapped[datetime]
    lease_expires_at: Mapped[datetime | None]
    enqueued_at: Mapped[datetime]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    last_error: Mapped[str | None]


class AuditEventRow(Base):
    """``audit_events``: append-only audit trail (trigger in migration 0001)."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index(None, "object_type", "object_id", "occurred_at"),
        *_not_blank_checks("actor", "action", "object_type"),
        *_finite_checks("occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime]
    actor: Mapped[str]
    action: Mapped[str]
    object_type: Mapped[str]
    object_id: Mapped[UUID]
    before_version_id: Mapped[UUID | None]
    after_version_id: Mapped[UUID | None]
