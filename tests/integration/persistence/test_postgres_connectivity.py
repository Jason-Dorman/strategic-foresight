"""The readiness probe against a real PostgreSQL server (S02 follow-up; unit tests use a fake)."""

from dataclasses import replace

import pytest
from pydantic import SecretStr

from foresight_engine.persistence.connectivity import PostgresConnectivityCheck
from tests.integration._postgres import PostgresServer


def test_reports_a_reachable_database_with_valid_credentials_available(
    postgres_server: PostgresServer, empty_database: str
) -> None:
    check = PostgresConnectivityCheck(postgres_server.settings(empty_database))

    assert check.is_available() is True


def test_reports_wrong_credentials_unavailable(
    postgres_server: PostgresServer, empty_database: str, caplog: pytest.LogCaptureFixture
) -> None:
    settings = postgres_server.settings(empty_database).model_copy(
        update={"database_password": SecretStr("not-the-password")}
    )

    assert PostgresConnectivityCheck(settings).is_available() is False
    causes = [getattr(record, "error", "") for record in caplog.records]
    assert any("password authentication failed" in cause for cause in causes)


def test_reports_a_missing_database_unavailable(postgres_server: PostgresServer) -> None:
    check = PostgresConnectivityCheck(postgres_server.settings("foresight_no_such_database"))

    assert check.is_available() is False


def test_reports_a_closed_port_unavailable(postgres_server: PostgresServer) -> None:
    # Port 1 (tcpmux) is reserved and not served, so the connection is refused.
    closed = replace(postgres_server, port=1)

    assert PostgresConnectivityCheck(closed.settings("postgres")).is_available() is False
