"""Typed application settings (spec 15).

Sources, highest precedence first: ``FORESIGHT_*`` environment variables, then ``FORESIGHT_*``
keys in an optional ``.env`` file, then the defaults below. Every setting is documented in
``.env.example`` (CLAUDE.md "Documentation lockstep").

* An unknown ``FORESIGHT_*`` key, in the environment or in ``.env``, is rejected so a typo (for
  example in the kill switch) cannot silently fall back to a default.
* Keys without the prefix are ignored, so ``.env`` can also hold other tools' settings.
* An empty value means "unset" everywhere, for unknown keys too (Docker Compose passes ``""``
  for an unset ``${VAR}``).
* Error messages name the offending setting but never echo its value, which may be a secret.
* Secrets must be ``SecretStr``/``SecretBytes`` fields, so they are masked in reprs and can be
  redacted from logs (see :meth:`Settings.secret_values`).
"""

import os
from collections.abc import Iterator, Mapping
from contextlib import suppress
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field, SecretBytes, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "FORESIGHT_"
DEFAULT_ENV_FILE = Path(".env")


class LogLevel(StrEnum):
    """Standard logging levels accepted by ``FORESIGHT_LOG_LEVEL`` (case-insensitive)."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


def _upper(value: object) -> object:
    return value.upper() if isinstance(value, str) else value


TcpPort = Annotated[int, Field(ge=1, le=65535)]
"""A TCP port number (1-65535)."""

Name = Annotated[str, Field(min_length=1, pattern=r"\S")]
"""A host, database or user name: non-empty and not only whitespace."""


class UnknownSettingError(ValueError):
    """``FORESIGHT_*`` variables that match no setting. The message lists names only."""


class Settings(BaseSettings):
    """Validated, immutable configuration. Construct with :func:`load_settings`."""

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        extra="forbid",
        dotenv_filtering="match_prefix",
        env_ignore_empty=True,
        hide_input_in_errors=True,
        frozen=True,
    )

    log_level: Annotated[LogLevel, BeforeValidator(_upper)] = Field(
        default=LogLevel.INFO,
        description="Minimum level written to the structured JSON log.",
    )
    kill_switch: bool = Field(
        default=False,
        description=(
            "Global stop for every job that calls the network or a model provider (spec 15). "
            "Enforced by the job runner (S09) and the model gateway (S15)."
        ),
    )
    api_host: Name = Field(
        default="127.0.0.1",
        description="Interface the API binds to. Loopback by default: never expose it unproxied.",
    )
    api_port: TcpPort = Field(default=8000, description="TCP port the API listens on.")
    database_host: Name = Field(default="127.0.0.1", description="PostgreSQL host.")
    database_port: TcpPort = Field(
        default=55432,
        description=(
            "PostgreSQL port. Compose publishes the container here on loopback; the default "
            "avoids clashing with a PostgreSQL already installed on 5432."
        ),
    )
    database_name: Name = Field(default="foresight", description="PostgreSQL database name.")
    database_user: Name = Field(default="foresight", description="PostgreSQL role.")
    database_password: SecretStr | None = Field(
        default=None,
        description=(
            "PostgreSQL password. No default: `make dev` generates a local one into .env. "
            "Without it the readiness check reports the database unavailable."
        ),
    )

    def secret_values(self) -> list[str]:
        """Plain values of every secret setting, at any depth, for log redaction only."""
        return list(_secrets_in(self))


def _secrets_in(value: object) -> Iterator[str]:
    """Yield the plain text of every SecretStr/SecretBytes nested anywhere in ``value``."""
    if isinstance(value, SecretStr):
        yield value.get_secret_value()
    elif isinstance(value, SecretBytes):
        yield from _text_forms_of_bytes(value.get_secret_value())
    elif isinstance(value, BaseModel):
        for name in type(value).model_fields:
            yield from _secrets_in(getattr(value, name))
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _secrets_in(item)
    elif isinstance(value, list | tuple | set | frozenset):
        for item in value:
            yield from _secrets_in(item)


def _text_forms_of_bytes(raw: bytes) -> Iterator[str]:
    """How secret bytes can appear in log text: as a bytes repr, or decoded."""
    yield repr(raw)[2:-1]
    yield raw.decode("latin-1")
    with suppress(UnicodeDecodeError):
        yield raw.decode("utf-8")


def _reject_unknown_environment_settings(environ: Mapping[str, str]) -> None:
    known = {ENV_PREFIX + name.upper() for name in Settings.model_fields}
    unknown = sorted(
        name
        for name, value in environ.items()
        if value and name.upper().startswith(ENV_PREFIX) and name.upper() not in known
    )
    if unknown:
        raise UnknownSettingError(
            f"unknown setting(s) {', '.join(unknown)}; known settings: {', '.join(sorted(known))}"
        )


def load_settings(env_file: Path | None = DEFAULT_ENV_FILE) -> Settings:
    """Load settings from the environment and ``env_file`` (skipped if ``None`` or absent).

    Raises:
        UnknownSettingError: an environment variable has the prefix but matches no setting.
        pydantic.ValidationError: a value is invalid, or ``env_file`` has an unknown
            ``FORESIGHT_*`` key.
    """
    _reject_unknown_environment_settings(os.environ)
    return Settings(_env_file=env_file)
