"""Migrations apply to an empty database, reverse cleanly, and match the models (no drift)."""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine, inspect, text

from foresight_engine.persistence.database import create_database_engine
from foresight_engine.persistence.migration_config import migration_config
from foresight_engine.persistence.schema import metadata
from tests.integration._postgres import PostgresServer, ScratchDatabases, scratch_database

_TABLES = {
    "sources",
    "source_cursors",
    "series",
    "observations",
    "evidence",
    "job_runs",
    "audit_events",
    "quarantined_items",
}
_APPEND_ONLY_TABLES = {"observations", "evidence", "audit_events", "quarantined_items"}

# The schema's constraints and indexes, as PostgreSQL itself describes them.
_CONSTRAINTS = text(
    """
    SELECT rel.relname, con.conname, con.contype, pg_get_constraintdef(con.oid)
    FROM pg_constraint con JOIN pg_class rel ON rel.oid = con.conrelid
    JOIN pg_namespace ns ON ns.oid = rel.relnamespace
    WHERE ns.nspname = 'public' AND rel.relname <> 'alembic_version'
    """
)
_INDEXES = text(
    """
    SELECT tablename, indexname, indexdef FROM pg_indexes
    WHERE schemaname = 'public' AND tablename <> 'alembic_version'
    """
)


def _upgrade(engine: Engine, revision: str = "head") -> None:
    with engine.begin() as connection:
        command.upgrade(migration_config(connection), revision)


def _rows(connection: Connection, query: object) -> set[tuple[object, ...]]:
    return {tuple(row) for row in connection.execute(query)}  # type: ignore[call-overload]


@pytest.fixture
def models_engine(
    postgres_server: PostgresServer, scratch_databases: ScratchDatabases
) -> Iterator[Engine]:
    """A second empty database whose schema is built from the models, as the drift oracle."""
    with scratch_database(scratch_databases) as name:
        engine = create_database_engine(postgres_server.url(name), "foresight-drift-oracle")
        yield engine
        engine.dispose()


def test_migrations_apply_to_an_empty_database(empty_engine: Engine) -> None:
    _upgrade(empty_engine)

    with empty_engine.connect() as connection:
        tables = set(inspect(connection).get_table_names())
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    with empty_engine.begin() as connection:
        head = ScriptDirectory.from_config(migration_config(connection)).get_current_head()
    assert tables == _TABLES | {"alembic_version"}
    assert version == head


def test_migration_history_is_linear() -> None:
    script = ScriptDirectory.from_config(migration_config(connection=None))  # type: ignore[arg-type]

    assert len(script.get_heads()) == 1
    assert len(script.get_bases()) == 1


def test_downgrade_to_base_removes_everything_and_upgrade_restores_it(
    empty_engine: Engine,
) -> None:
    _upgrade(empty_engine)
    with empty_engine.begin() as connection:
        command.downgrade(migration_config(connection), "base")
    with empty_engine.connect() as connection:
        assert set(inspect(connection).get_table_names()) == {"alembic_version"}
        assert (
            connection.execute(
                text("SELECT count(*) FROM pg_proc WHERE proname = 'refuse_append_only_change'")
            ).scalar()
            == 0
        )

    _upgrade(empty_engine)

    with empty_engine.connect() as connection:
        assert set(inspect(connection).get_table_names()) == _TABLES | {"alembic_version"}


def test_models_and_migrations_have_no_drift(empty_engine: Engine) -> None:
    _upgrade(empty_engine)

    with empty_engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"compare_type": True, "compare_server_default": True}
        )
        differences = compare_metadata(context, metadata)

    assert differences == []


def test_constraints_and_indexes_match_the_models_exactly(
    empty_engine: Engine, models_engine: Engine
) -> None:
    # Autogenerate cannot compare check constraints or partial-index predicates, so compare
    # PostgreSQL's own definitions against a database built from the models. create_all is
    # used only to build this comparison oracle, never to create a real schema.
    _upgrade(empty_engine)
    metadata.create_all(models_engine)

    with empty_engine.connect() as migrated, models_engine.connect() as modelled:
        assert _rows(migrated, _CONSTRAINTS) == _rows(modelled, _CONSTRAINTS)
        assert _rows(migrated, _INDEXES) == _rows(modelled, _INDEXES)


def test_append_only_triggers_guard_exactly_the_append_only_tables(
    migrated_engine: Engine,
) -> None:
    with migrated_engine.connect() as connection:
        guarded = connection.execute(
            text(
                """
                SELECT rel.relname FROM pg_trigger trg
                JOIN pg_class rel ON rel.oid = trg.tgrelid
                JOIN pg_proc proc ON proc.oid = trg.tgfoid
                WHERE proc.proname = 'refuse_append_only_change' AND trg.tgenabled = 'O'
                """
            )
        ).scalars()
        assert set(guarded) == _APPEND_ONLY_TABLES


_REWRITING_CONVENTION = {
    kind: f"later_{kind}_%(table_name)s_%(constraint_name)s"
    for kind in ("pk", "fk", "uq", "ix", "ck")
}
"""A convention that would rename every constraint and index, explicitly named or not."""


def test_migration_names_do_not_follow_later_model_conventions(
    empty_engine: Engine, models_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A revision is a snapshot. If schema.py's naming convention changed later, databases
    # migrated afterwards must still get the names this revision has always created.
    monkeypatch.setattr(metadata, "naming_convention", _REWRITING_CONVENTION)
    _upgrade(empty_engine)
    monkeypatch.undo()
    metadata.create_all(models_engine)

    with empty_engine.connect() as migrated, models_engine.connect() as modelled:
        assert _rows(migrated, _CONSTRAINTS) == _rows(modelled, _CONSTRAINTS)
        assert _rows(migrated, _INDEXES) == _rows(modelled, _INDEXES)
