"""S05 ingestion framework: the quarantine of refused items.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02

Creates ``quarantined_items`` (DATA-MODEL.md, ADR-0007) and makes it append-only with the
trigger function migration ``0001`` created.

Like ``0001``, this revision is a snapshot: the reason values, patterns and naming convention
are copied here, not imported, and the table is built on this revision's own ``MetaData``.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copy of persistence.schema.NAMING_CONVENTION as of this revision.
_NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}
_REASONS = (
    "'fetch_refused', 'normalization_failed', 'invalid_envelope', 'invalid_timestamp', "
    "'ambiguous_timestamp', 'unknown_series', 'unit_mismatch'"
)


def upgrade() -> None:
    metadata = sa.MetaData(naming_convention=_NAMING_CONVENTION)
    sa.Table("sources", metadata, sa.Column("id", sa.Uuid(), primary_key=True))
    sa.Table(
        "quarantined_items",
        metadata,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("raw_content_hash", sa.Text(), nullable=True),
        sa.Column("quarantined_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.UniqueConstraint(
            "source_id",
            "reference",
            "reason",
            "raw_content_hash",
            name="uq_quarantined_items_refusal",
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint(f"reason IN ({_REASONS})", name="reason_values"),
        sa.CheckConstraint("raw_content_hash ~ '^[0-9a-f]{64}$'", name="raw_content_hash_format"),
        sa.CheckConstraint("char_length(detail) <= 2000", name="detail_length"),
        sa.CheckConstraint(r"reference ~ '\S'", name="reference_not_blank"),
        sa.CheckConstraint(r"detail ~ '\S'", name="detail_not_blank"),
        sa.CheckConstraint("isfinite(quarantined_at)", name="quarantined_at_finite"),
        sa.Index("ix_quarantined_items_source_id_quarantined_at", "source_id", "quarantined_at"),
    ).create(op.get_bind())
    op.execute(
        "CREATE TRIGGER quarantined_items_append_only "
        "BEFORE UPDATE OR DELETE OR TRUNCATE ON quarantined_items "
        "FOR EACH STATEMENT EXECUTE FUNCTION refuse_append_only_change()"
    )


def downgrade() -> None:
    # Dropping the table drops its trigger and every quarantine record: development only.
    op.drop_table("quarantined_items")
