"""Ephemeral PostgreSQL servers and scratch databases for integration tests (ADR-0004).

By default a disposable container is started with ``testcontainers``, from the same pinned
image as ``compose.yaml`` (``tests/tooling/test_compose.py`` checks that they match). If
``TEST_DATABASE_URL`` is set, that server is used instead, e.g. a CI service container.

Either way, tests never use the server's own database: every test database is created here
under a unique ``foresight_test_<run id>_<n>`` name and dropped afterwards. The account in
``TEST_DATABASE_URL`` therefore needs the ``CREATEDB`` privilege.

Assumptions and limitations:

* testcontainers publishes the container port on every host interface. The container lives
  only for the test session, holds synthetic data only, and gets a random password.
* testcontainers' reaper container (Ryuk) removes the PostgreSQL container even if pytest is
  killed. It needs access to the Docker socket.
"""

import itertools
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Protocol

import psycopg
from psycopg import sql
from pydantic import SecretStr
from sqlalchemy import URL, make_url
from testcontainers.community.postgres import PostgresContainer

from foresight_engine.core.settings import Settings
from tests.integration._tokens import random_hex

_DIGEST = "sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7"
POSTGRES_IMAGE = f"postgres:17.12-bookworm@{_DIGEST}"
"""Must equal the ``db`` image in compose.yaml (checked by a tooling test)."""

TEST_DATABASE_URL = "TEST_DATABASE_URL"
_CONTAINER_USER = "foresight_test"
_POSTGRES_PORT = 5432


@dataclass(frozen=True)
class PostgresServer:
    """Where the test server listens, and an account that may create databases."""

    host: str
    port: int
    user: str
    password: str = field(repr=False)
    maintenance_database: str

    def url(self, database: str) -> URL:
        """SQLAlchemy URL for ``database`` on this server."""
        return URL.create(
            "postgresql+psycopg",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=database,
        )

    def settings(self, database: str) -> Settings:
        """Application settings that point at ``database`` on this server."""
        return Settings(
            database_host=self.host,
            database_port=self.port,
            database_name=database,
            database_user=self.user,
            database_password=SecretStr(self.password),
        )

    def maintenance_connection(self) -> psycopg.Connection[tuple[object, ...]]:
        """An autocommit connection to the server's own database, for CREATE/DROP DATABASE."""
        return psycopg.connect(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password,
            dbname=self.maintenance_database,
            autocommit=True,
        )


def server_from_url(raw_url: str) -> PostgresServer:
    """Describe the server in ``raw_url`` (a ``postgresql://`` URL with user and password).

    Raises:
        ValueError: the URL lacks a user, a password or a database, or has query parameters
            (e.g. ``?host=/socket/dir`` or ``sslmode``), which the harness can't honour and
            would otherwise silently drop. The message never includes the URL, which contains
            the password.
    """
    url = make_url(raw_url)
    if not (url.username and url.password and url.database):
        raise ValueError(f"{TEST_DATABASE_URL} must include a user, a password and a database")
    if url.query:
        raise ValueError(
            f"{TEST_DATABASE_URL} must not have query parameters ({', '.join(sorted(url.query))}); "
            "use a TCP host and port"
        )
    return PostgresServer(
        host=url.host or "127.0.0.1",
        port=url.port or _POSTGRES_PORT,
        user=url.username,
        password=str(url.password),
        maintenance_database=url.database,
    )


@contextmanager
def container_server() -> Iterator[PostgresServer]:
    """Start a throwaway PostgreSQL container for the duration of the block."""
    password = random_hex(16)
    container = PostgresContainer(
        POSTGRES_IMAGE,
        username=_CONTAINER_USER,
        password=password,
        dbname="postgres",
        driver="psycopg",
    )
    with container:
        yield PostgresServer(
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(_POSTGRES_PORT)),
            user=_CONTAINER_USER,
            password=password,
            maintenance_database="postgres",
        )


class _DatabaseLifecycle(Protocol):
    def create(self) -> str: ...
    def drop(self, name: str) -> None: ...


@contextmanager
def scratch_database(databases: _DatabaseLifecycle) -> Iterator[str]:
    """A new scratch database for the block, dropped afterwards even if the block fails."""
    name = databases.create()
    try:
        yield name
    finally:
        databases.drop(name)


def scratch_database_name(run_id: str, number: int) -> str:
    """The name of a run's ``number``-th scratch database."""
    return f"foresight_test_{run_id}_{number}"


class ScratchDatabases:
    """Creates and drops uniquely named databases on one server.

    Names combine a random run id and a counter. A process id alone is not enough: CI jobs in
    separate containers that share a server through ``TEST_DATABASE_URL`` often run pytest
    under the same small PID. A run killed before teardown leaves its databases behind on a
    shared server; they are named ``foresight_test_*`` so they are easy to find and drop.
    """

    def __init__(self, server: PostgresServer, run_id: str | None = None) -> None:
        self._server = server
        self._run_id = random_hex(4) if run_id is None else run_id
        self._counter = itertools.count(1)

    def create(self) -> str:
        name = scratch_database_name(self._run_id, next(self._counter))
        with self._server.maintenance_connection() as connection:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        return name

    def drop(self, name: str) -> None:
        with self._server.maintenance_connection() as connection:
            connection.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )
