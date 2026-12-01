"""PostgreSQL connectivity probe behind ``GET /health/ready`` (spec 11).

Implements :class:`foresight_engine.core.health.DependencyCheck`.

Assumptions and limitations:

* Each probe opens a fresh connection and runs ``SELECT 1``, so it proves that the server
  accepts these credentials *now*. A pool could hand out a connection that is already dead.
* ``connect_timeout`` (libpq's minimum effective value is 2 seconds) bounds connection setup,
  including the start-up handshake. Once connected, a server that freezes mid-query is not
  bounded by this probe; a stopped or unreachable server is.
* Only ``psycopg.Error`` means "unavailable". Other exceptions are programming errors and
  propagate. The cause is logged here, never returned to the unauthenticated caller.
* With no configured password (or an empty one) the probe reports unavailable without
  connecting, so libpq can never authenticate with ``PGPASSWORD`` or ``~/.pgpass`` instead.
  Other ``PG*`` environment variables (e.g. ``PGSSLMODE``) still apply, as they do to any
  libpq client.
"""

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Protocol

import psycopg

from foresight_engine.core.settings import Settings

_logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 2
_APPLICATION_NAME = "foresight-readiness"


class _Connection(Protocol):
    def execute(self, query: str, /) -> object: ...


Connect = Callable[..., AbstractContextManager[_Connection]]
"""Opens a connection from libpq keyword parameters (``psycopg.connect`` in production)."""


class PostgresConnectivityCheck:
    """Readiness check that the configured PostgreSQL database accepts connections."""

    name = "database"

    def __init__(self, settings: Settings, connect: Connect = psycopg.connect) -> None:
        self._settings = settings
        self._connect = connect

    def is_available(self) -> bool:
        password = self._settings.database_password
        secret = "" if password is None else password.get_secret_value()
        if not secret:
            # Never connect without the configured password: given none (or an empty one),
            # libpq falls back to PGPASSWORD or ~/.pgpass, credentials the application was
            # never given.
            _logger.warning(
                "database readiness check failed",
                extra={
                    "error_type": "PasswordNotConfigured",
                    "hint": "set FORESIGHT_DATABASE_PASSWORD; `make dev` generates one in .env",
                },
            )
            return False
        return self._probe(secret)

    def _probe(self, password: str) -> bool:
        try:
            with self._connect(**self._parameters(password)) as connection:
                connection.execute("SELECT 1")
        except psycopg.Error as error:
            _logger.warning(
                "database readiness check failed",
                extra={"error_type": type(error).__name__, "error": str(error)},
            )
            return False
        return True

    def _parameters(self, password: str) -> dict[str, object]:
        settings = self._settings
        return {
            "host": settings.database_host,
            "port": settings.database_port,
            "dbname": settings.database_name,
            "user": settings.database_user,
            "password": password,
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            "application_name": _APPLICATION_NAME,
            "autocommit": True,
        }
