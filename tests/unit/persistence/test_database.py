"""Database URLs come from the typed settings; no password means no engine."""

import pytest
from pydantic import SecretStr

from foresight_engine.core.settings import Settings
from foresight_engine.persistence.database import (
    DatabasePasswordNotConfiguredError,
    configured_password,
    database_url,
)


def _settings(password: str | None) -> Settings:
    return Settings(
        database_host="db.internal",
        database_port=6543,
        database_name="research",
        database_user="operator",
        database_password=None if password is None else SecretStr(password),
    )


def test_url_points_at_the_configured_database_with_psycopg() -> None:
    url = database_url(_settings("syn-pass"))

    assert (url.drivername, url.host, url.port, url.database, url.username) == (
        "postgresql+psycopg",
        "db.internal",
        6543,
        "research",
        "operator",
    )
    assert url.password == "syn-pass"  # noqa: S105 - synthetic


def test_special_characters_in_the_password_are_escaped_not_interpreted() -> None:
    url = database_url(_settings("p@ss:w/rd?#%"))

    assert url.password == "p@ss:w/rd?#%"  # noqa: S105 - synthetic
    assert url.host == "db.internal"


def test_the_password_is_hidden_when_the_url_is_shown() -> None:
    url = database_url(_settings("syn-visible-secret"))

    assert "syn-visible-secret" not in repr(url)
    assert "syn-visible-secret" not in str(url)


@pytest.mark.parametrize("password", [None, ""])
def test_no_password_is_refused_instead_of_falling_back_to_libpq_defaults(
    password: str | None,
) -> None:
    with pytest.raises(DatabasePasswordNotConfiguredError, match="FORESIGHT_DATABASE_PASSWORD"):
        database_url(_settings(password))


@pytest.mark.parametrize(
    ("password", "expected"), [(None, None), ("", None), ("syn-pass", "syn-pass")]
)
def test_configured_password_treats_empty_as_unset(
    password: str | None, expected: str | None
) -> None:
    assert configured_password(_settings(password)) == expected
