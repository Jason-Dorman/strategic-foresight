"""Database fixtures: a real PostgreSQL server, migrated by Alembic (ADR-0004).

A pytest plugin, registered by ``tests/conftest.py``, so that integration and acceptance tests
share one server and one migrated database per session.

* ``postgres_server`` (session): a throwaway container, or the server in ``TEST_DATABASE_URL``.
* ``empty_database`` (per test): a new empty database, dropped afterwards. For migration tests.
* ``migrated_engine`` (session): one database migrated to head with the real migrations.
* ``connection`` / ``session`` (per test): work inside a transaction that is always rolled
  back, so tests never see each other's rows. Repositories write through savepoints, so a
  test can provoke a refused write and keep using the session.

Every test that uses ``postgres_server``, directly or through another fixture, is marked
``integration`` by ``tests/conftest.py``, wherever it lives.
"""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import Connection, Engine
from sqlalchemy.orm import Session

from foresight_engine.persistence.database import create_database_engine
from foresight_engine.persistence.migration_config import migration_config
from tests.integration._postgres import (
    TEST_DATABASE_URL,
    PostgresServer,
    ScratchDatabases,
    container_server,
    scratch_database,
    server_from_url,
)

_APPLICATION_NAME = "foresight-integration-tests"


@pytest.fixture(scope="session")
def postgres_server() -> Iterator[PostgresServer]:
    raw_url = os.environ.get(TEST_DATABASE_URL)
    if raw_url:
        yield server_from_url(raw_url)
        return
    with container_server() as server:
        yield server


@pytest.fixture(scope="session")
def scratch_databases(postgres_server: PostgresServer) -> ScratchDatabases:
    return ScratchDatabases(postgres_server)


@pytest.fixture
def empty_database(scratch_databases: ScratchDatabases) -> Iterator[str]:
    with scratch_database(scratch_databases) as name:
        yield name


@pytest.fixture
def empty_engine(postgres_server: PostgresServer, empty_database: str) -> Iterator[Engine]:
    engine = create_database_engine(postgres_server.url(empty_database), _APPLICATION_NAME)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def migrated_engine(
    postgres_server: PostgresServer, scratch_databases: ScratchDatabases
) -> Iterator[Engine]:
    with scratch_database(scratch_databases) as name:
        engine = create_database_engine(postgres_server.url(name), _APPLICATION_NAME)
        try:
            with engine.begin() as connection:
                command.upgrade(migration_config(connection), "head")
            yield engine
        finally:
            engine.dispose()


@pytest.fixture
def connection(migrated_engine: Engine) -> Iterator[Connection]:
    with migrated_engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()


@pytest.fixture
def session(connection: Connection) -> Iterator[Session]:
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        yield session
