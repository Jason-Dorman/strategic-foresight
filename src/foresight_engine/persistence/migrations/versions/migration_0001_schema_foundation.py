"""S03 schema foundation: sources, series, observations, evidence, job ledger and audit trail.

Revision ID: 0001
Revises:
Create Date: 2026-12-01

Creates the tables of spec 10.2 needed by P0 (DATA-MODEL.md) and makes ``observations``,
``evidence`` and ``audit_events`` append-only with a trigger that refuses UPDATE, DELETE and
TRUNCATE.

This revision is a snapshot: it deliberately repeats the enumerated values, the patterns and
the constraint naming convention instead of importing them, so later code changes cannot alter
what it creates. (Alembic's ``op.create_table`` and ``op.create_index`` would take the naming
convention from the live models, so tables and their indexes are built on this revision's own
``MetaData`` instead.) The drift check and
the constraint tests keep it in step with ``persistence/schema.py``.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APPEND_ONLY_TABLES = ("observations", "evidence", "audit_events")

_REFUSE_CHANGE_FUNCTION = """
CREATE FUNCTION refuse_append_only_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% on table % is refused: the table is append-only', TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'restrict_violation',
              HINT = 'Record a correction as a new version or event instead.';
END;
$$
"""

# Frozen copy of persistence.schema.NAMING_CONVENTION as of this revision.
_NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}

_SHA256_HEX = "'^[0-9a-f]{64}$'"
_WEB_URL = r"'^https?://\S+$'"
_CADENCES = (
    "'intraday', 'daily', 'weekly', 'biweekly', 'monthly', 'quarterly', 'semiannual', "
    "'annual', 'irregular'"
)


def _timestamp(name: str, *, nullable: bool) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _text(name: str, *, nullable: bool = False) -> sa.Column[str]:
    return sa.Column(name, sa.Text(), nullable=nullable)


def _create(metadata: sa.MetaData, name: str, *elements: Any) -> None:
    sa.Table(name, metadata, *elements).create(op.get_bind())


def _finite(*columns: str) -> list[sa.CheckConstraint]:
    """No 'infinity' or '-infinity': '-infinity' would pass every ``<= cutoff`` test."""
    return [
        sa.CheckConstraint(f"isfinite({column})", name=f"{column}_finite") for column in columns
    ]


def _not_blank(*columns: str) -> list[sa.CheckConstraint]:
    return [
        sa.CheckConstraint(rf"{column} ~ '\S'", name=f"{column}_not_blank") for column in columns
    ]


def _time_provenance_columns() -> list[sa.Column[Any]]:
    return [
        _timestamp("ingested_at", nullable=False),
        _timestamp("available_at", nullable=True),
        _text("availability_confidence", nullable=True),
        _timestamp("published_at", nullable=True),
        _timestamp("vintage_at", nullable=True),
        _text("original_timestamp_text", nullable=True),
        _text("time_precision", nullable=True),
        _text("source_timezone", nullable=True),
    ]


def _time_provenance_checks() -> list[sa.CheckConstraint]:
    return [
        sa.CheckConstraint(
            "(available_at IS NULL) = (availability_confidence IS NULL)",
            name="confidence_iff_available_at",
        ),
        sa.CheckConstraint(
            "(original_timestamp_text IS NULL) = (time_precision IS NULL)",
            name="precision_iff_timestamp_text",
        ),
        sa.CheckConstraint(
            "availability_confidence IN ('verified', 'publisher_stated', 'conservative_estimate')",
            name="availability_confidence_values",
        ),
        sa.CheckConstraint(
            "time_precision IN ('second', 'minute', 'hour', 'day', 'month', 'quarter', 'year')",
            name="time_precision_values",
        ),
        *_not_blank("original_timestamp_text", "source_timezone"),
        *_finite("ingested_at", "available_at", "published_at", "vintage_at"),
    ]


def _create_sources(metadata: sa.MetaData) -> None:
    _create(
        metadata,
        "sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        _text("key"),
        _text("name"),
        _text("publisher"),
        _text("domain"),
        _text("content_kind"),
        _text("retrieval_method"),
        _text("canonical_url", nullable=True),
        _text("trust_tier"),
        _text("cadence"),
        sa.Column("rate_limit_per_minute", sa.Integer(), nullable=False),
        _text("timezone"),
        _text("license"),
        _text("retention_policy"),
        sa.Column("export_allowed", sa.Boolean(), nullable=False),
        sa.Column("provider_transmission_allowed", sa.Boolean(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key"),
        sa.CheckConstraint("key ~ '^[a-z0-9][a-z0-9_.-]*$'", name="key_format"),
        sa.CheckConstraint("domain ~ '^[a-z][a-z0-9_]*$'", name="domain_format"),
        sa.CheckConstraint(f"canonical_url ~ {_WEB_URL}", name="canonical_url_format"),
        sa.CheckConstraint(
            "content_kind IN ('time_series', 'document')", name="content_kind_values"
        ),
        sa.CheckConstraint(
            "retrieval_method IN ('api', 'feed', 'manual')", name="retrieval_method_values"
        ),
        sa.CheckConstraint(
            "trust_tier IN ('primary', 'secondary', 'tertiary')", name="trust_tier_values"
        ),
        sa.CheckConstraint(f"cadence IN ({_CADENCES})", name="cadence_values"),
        sa.CheckConstraint(
            "retention_policy IN ('metadata_only', 'excerpts', 'full_content')",
            name="retention_policy_values",
        ),
        sa.CheckConstraint("rate_limit_per_minute >= 1", name="rate_limit_positive"),
        *_not_blank("name", "publisher", "timezone", "license"),
    )


def _create_source_cursors(metadata: sa.MetaData) -> None:
    _create(
        metadata,
        "source_cursors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        _text("stream"),
        _text("cursor"),
        _timestamp("last_success_at", nullable=True),
        _timestamp("updated_at", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.UniqueConstraint("source_id", "stream"),
        *_not_blank("stream"),
        *_finite("last_success_at", "updated_at"),
    )


def _create_series(metadata: sa.MetaData) -> None:
    _create(
        metadata,
        "series",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        _text("upstream_key"),
        _text("title"),
        _text("frequency"),
        _text("unit"),
        _text("geography"),
        sa.Column("allowed_transforms", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.UniqueConstraint("source_id", "upstream_key"),
        sa.CheckConstraint(f"frequency IN ({_CADENCES})", name="frequency_values"),
        sa.CheckConstraint(
            "allowed_transforms <@ ARRAY['difference', 'percent_change', 'log_change']::text[]",
            name="allowed_transforms_values",
        ),
        *_not_blank("upstream_key", "title", "unit", "geography"),
    )


def _create_observations(metadata: sa.MetaData) -> None:
    _create(
        metadata,
        "observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("series_id", sa.Uuid(), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        _text("status"),
        sa.Column("value", sa.Numeric(), nullable=True),
        _text("unit"),
        *_time_provenance_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["series_id"], ["series.id"]),
        sa.UniqueConstraint("series_id", "period_start", "period_end", "version"),
        sa.CheckConstraint("period_start <= period_end", name="period_ordered"),
        sa.CheckConstraint("version >= 1", name="version_positive"),
        sa.CheckConstraint("status IN ('valid', 'missing', 'withdrawn')", name="status_values"),
        sa.CheckConstraint("(status = 'valid') = (value IS NOT NULL)", name="value_iff_valid"),
        sa.CheckConstraint(
            "value NOT IN ('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric)",
            name="value_finite",
        ),
        *_not_blank("unit"),
        *_time_provenance_checks(),
    )


def _create_evidence(metadata: sa.MetaData) -> None:
    _create(
        metadata,
        "evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        _text("upstream_id"),
        sa.Column("version", sa.Integer(), nullable=False),
        _text("status"),
        _text("content_hash"),
        _text("document_type"),
        _text("publisher"),
        _text("license"),
        _text("extraction_method"),
        _text("title", nullable=True),
        _text("canonical_url", nullable=True),
        _text("snapshot_uri", nullable=True),
        _timestamp("event_time", nullable=True),
        *_time_provenance_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.UniqueConstraint("source_id", "upstream_id", "version"),
        sa.CheckConstraint("version >= 1", name="version_positive"),
        sa.CheckConstraint("status IN ('valid', 'withdrawn')", name="status_values"),
        sa.CheckConstraint(f"content_hash ~ {_SHA256_HEX}", name="content_hash_format"),
        sa.CheckConstraint(f"canonical_url ~ {_WEB_URL}", name="canonical_url_format"),
        *_not_blank(
            "upstream_id",
            "document_type",
            "publisher",
            "license",
            "extraction_method",
            "title",
            "snapshot_uri",
        ),
        *_finite("event_time"),
        *_time_provenance_checks(),
        sa.Index("ix_evidence_available_at", "available_at"),
        sa.Index("ix_evidence_ingested_at", "ingested_at"),
    )


def _create_job_runs(metadata: sa.MetaData) -> None:
    _create(
        metadata,
        "job_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        _text("job_type"),
        _text("idempotency_key"),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        _text("payload_hash"),
        _text("status"),
        sa.Column("priority", sa.SmallInteger(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        _timestamp("run_after", nullable=False),
        _timestamp("lease_expires_at", nullable=True),
        _timestamp("enqueued_at", nullable=False),
        _timestamp("started_at", nullable=True),
        _timestamp("finished_at", nullable=True),
        _text("last_error", nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'dead_letter')", name="status_values"
        ),
        sa.CheckConstraint("jsonb_typeof(payload) = 'object'", name="payload_is_object"),
        sa.CheckConstraint(f"payload_hash ~ {_SHA256_HEX}", name="payload_hash_format"),
        sa.CheckConstraint("attempts >= 0", name="attempts_not_negative"),
        sa.CheckConstraint("max_attempts >= 1", name="max_attempts_positive"),
        sa.CheckConstraint("attempts <= max_attempts", name="attempts_within_max"),
        sa.CheckConstraint(
            "(status = 'running') = (lease_expires_at IS NOT NULL)", name="lease_iff_running"
        ),
        sa.CheckConstraint(
            "status = 'queued' OR started_at IS NOT NULL", name="started_unless_queued"
        ),
        sa.CheckConstraint(
            "(status IN ('succeeded', 'dead_letter')) = (finished_at IS NOT NULL)",
            name="finished_iff_terminal",
        ),
        sa.CheckConstraint("finished_at >= started_at", name="finished_after_started"),
        *_not_blank("job_type", "idempotency_key"),
        *_finite("run_after", "lease_expires_at", "enqueued_at", "started_at", "finished_at"),
        sa.Index(
            "ix_job_runs_claimable",
            "priority",
            "run_after",
            postgresql_where=sa.text("status = 'queued'"),
        ),
        sa.Index(
            "ix_job_runs_lease_expires_at",
            "lease_expires_at",
            postgresql_where=sa.text("status = 'running'"),
        ),
    )


def _create_audit_events(metadata: sa.MetaData) -> None:
    _create(
        metadata,
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        _timestamp("occurred_at", nullable=False),
        _text("actor"),
        _text("action"),
        _text("object_type"),
        sa.Column("object_id", sa.Uuid(), nullable=False),
        sa.Column("before_version_id", sa.Uuid(), nullable=True),
        sa.Column("after_version_id", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        *_not_blank("actor", "action", "object_type"),
        *_finite("occurred_at"),
        sa.Index(
            "ix_audit_events_object_type_object_id_occurred_at",
            "object_type",
            "object_id",
            "occurred_at",
        ),
    )


def _make_append_only() -> None:
    op.execute(_REFUSE_CHANGE_FUNCTION)
    for table in APPEND_ONLY_TABLES:
        op.execute(
            f"CREATE TRIGGER {table}_append_only "
            f"BEFORE UPDATE OR DELETE OR TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION refuse_append_only_change()"
        )


def upgrade() -> None:
    # A fresh MetaData per run: an upgrade, downgrade, upgrade in one process must not find the
    # tables already defined.
    metadata = sa.MetaData(naming_convention=_NAMING_CONVENTION)
    for create in (
        _create_sources,
        _create_source_cursors,
        _create_series,
        _create_observations,
        _create_evidence,
        _create_job_runs,
        _create_audit_events,
    ):
        create(metadata)
    _make_append_only()


def downgrade() -> None:
    # Dropping a table drops its triggers. This discards every stored record: only for
    # development databases.
    for table in (
        "audit_events",
        "job_runs",
        "evidence",
        "observations",
        "series",
        "source_cursors",
        "sources",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION refuse_append_only_change()")
