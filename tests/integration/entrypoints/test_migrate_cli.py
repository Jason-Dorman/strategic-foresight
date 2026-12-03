"""``foresight-migrate`` (``make migrate``) migrates the configured database and checks drift."""

from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text

from foresight_engine.entrypoints.cli.migrate import migrate
from foresight_engine.persistence.migration_config import migration_config
from tests.integration._postgres import PostgresServer


def test_upgrade_head_migrates_the_configured_database(
    postgres_server: PostgresServer, empty_database: str, empty_engine: Engine
) -> None:
    migrate(["upgrade", "head"], postgres_server.settings(empty_database))

    with empty_engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        head = ScriptDirectory.from_config(migration_config(connection)).get_current_head()
    assert version == head


def test_upgrade_is_idempotent_and_check_finds_no_drift(
    postgres_server: PostgresServer, empty_database: str
) -> None:
    settings = postgres_server.settings(empty_database)
    migrate(["upgrade", "head"], settings)

    migrate(["upgrade", "head"], settings)
    migrate(["check"], settings)  # exits non-zero if the models and the database differ
