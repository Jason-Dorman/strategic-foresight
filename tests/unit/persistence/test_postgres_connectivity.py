"""The PostgreSQL readiness probe: connection parameters, success and failure (no network).

The probe against a real database is covered by the S03 integration harness (ADR-0004).
"""

import logging
from collections.abc import Mapping
from types import TracebackType
from typing import Self

import psycopg
import pytest
from pydantic import SecretStr

from foresight_engine.core.settings import Settings
from foresight_engine.persistence.connectivity import PostgresConnectivityCheck


class _FakeConnection:
    def __init__(self) -> None:
        self.statements: list[str] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    def execute(self, query: str) -> None:
        self.statements.append(query)


class _RecordingConnect:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[Mapping[str, object]] = []
        self.connection = _FakeConnection()

    def __call__(self, **kwargs: object) -> _FakeConnection:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.connection


def _settings(password: str | None = "probe-pass") -> Settings:  # noqa: S107 - test fixture
    return Settings(
        database_host="db.internal",
        database_port=6543,
        database_name="research",
        database_user="operator",
        database_password=None if password is None else SecretStr(password),
    )


def test_available_when_a_trivial_query_succeeds() -> None:
    connect = _RecordingConnect()

    assert PostgresConnectivityCheck(_settings(), connect=connect).is_available() is True
    assert connect.connection.statements == ["SELECT 1"]


def test_connects_with_configured_parameters_and_a_short_timeout() -> None:
    connect = _RecordingConnect()

    PostgresConnectivityCheck(_settings(), connect=connect).is_available()

    assert connect.calls == [
        {
            "host": "db.internal",
            "port": 6543,
            "dbname": "research",
            "user": "operator",
            "password": "probe-pass",
            "connect_timeout": 2,
            "application_name": "foresight-readiness",
            "autocommit": True,
        }
    ]


@pytest.mark.parametrize("password", [None, ""])
def test_unset_password_is_unavailable_without_connecting(
    caplog: pytest.LogCaptureFixture, password: str | None
) -> None:
    # Connecting without a password would let libpq use PGPASSWORD or ~/.pgpass instead.
    connect = _RecordingConnect()

    with caplog.at_level(logging.WARNING):
        check = PostgresConnectivityCheck(_settings(password=password), connect=connect)
        available = check.is_available()

    assert available is False
    assert connect.calls == []
    assert caplog.records[0].__dict__["error_type"] == "PasswordNotConfigured"


def test_unavailable_when_the_connection_fails_and_the_failure_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    connect = _RecordingConnect(error=psycopg.OperationalError("connection refused"))

    with caplog.at_level(logging.WARNING):
        available = PostgresConnectivityCheck(_settings(), connect=connect).is_available()

    assert available is False
    assert caplog.records[0].getMessage() == "database readiness check failed"
    assert caplog.records[0].__dict__["error_type"] == "OperationalError"


def test_programming_errors_are_not_mistaken_for_an_unavailable_database() -> None:
    connect = _RecordingConnect(error=TypeError("bug in wiring"))

    with pytest.raises(TypeError):
        PostgresConnectivityCheck(_settings(), connect=connect).is_available()


def test_dependency_is_named_database() -> None:
    assert PostgresConnectivityCheck(_settings(), connect=_RecordingConnect()).name == "database"
