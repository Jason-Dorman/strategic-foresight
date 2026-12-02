"""SQLAlchemy engine construction from the typed settings.

Assumptions and limitations:

* Every connection sets the session ``TimeZone`` to UTC, so timestamps in raw SQL and logs are
  UTC too. Mapped columns are normalised to UTC regardless (:class:`UtcTimestamp`).
* An engine is refused when no password is configured, for the same reason as the readiness
  probe: libpq would otherwise authenticate with ``PGPASSWORD`` or ``~/.pgpass``, credentials
  the application was never given.
* The URL contains the password. SQLAlchemy masks it in ``repr``; never log
  ``url.render_as_string(hide_password=False)``.
"""

from sqlalchemy import URL, Engine, create_engine

from foresight_engine.core.settings import Settings

CONNECT_TIMEOUT_SECONDS = 10
_DRIVER = "postgresql+psycopg"


class DatabasePasswordNotConfiguredError(ValueError):
    """``FORESIGHT_DATABASE_PASSWORD`` is unset or empty."""

    def __init__(self) -> None:
        super().__init__("FORESIGHT_DATABASE_PASSWORD is not set; `make dev` generates one in .env")


def configured_password(settings: Settings) -> str | None:
    """The configured database password, or ``None`` when it is unset or empty.

    Never connect without one. Given no password, libpq falls back to ``PGPASSWORD`` or
    ``~/.pgpass``: credentials the application was never given.
    """
    password = settings.database_password
    secret = "" if password is None else password.get_secret_value()
    return secret or None


def database_url(settings: Settings) -> URL:
    """The SQLAlchemy URL for the configured database. Special characters are escaped.

    Raises:
        DatabasePasswordNotConfiguredError: no password, or an empty one, is configured.
    """
    secret = configured_password(settings)
    if secret is None:
        raise DatabasePasswordNotConfiguredError
    return URL.create(
        _DRIVER,
        username=settings.database_user,
        password=secret,
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_name,
    )


def create_database_engine(url: URL, application_name: str) -> Engine:
    """An engine whose connections use UTC and identify themselves as ``application_name``."""
    return create_engine(
        url,
        connect_args={
            "options": "-c TimeZone=UTC",
            "application_name": application_name,
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
        },
    )
