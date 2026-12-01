"""Typed settings loaded from FORESIGHT_* environment variables and an optional .env file."""

import os
from pathlib import Path

import pytest
from pydantic import BaseModel, Field, SecretBytes, SecretStr, ValidationError

from foresight_engine.core.settings import LogLevel, Settings, UnknownSettingError, load_settings


@pytest.fixture(autouse=True)
def _isolated_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the developer's real FORESIGHT_* variables out of these tests."""
    for name in [n for n in os.environ if n.startswith("FORESIGHT_")]:
        monkeypatch.delenv(name)


def test_defaults_are_safe() -> None:
    settings = load_settings(env_file=None)

    assert settings.kill_switch is False
    assert settings.log_level is LogLevel.INFO


def test_environment_variables_override_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORESIGHT_KILL_SWITCH", "true")
    monkeypatch.setenv("FORESIGHT_LOG_LEVEL", "DEBUG")

    settings = load_settings(env_file=None)

    assert settings.kill_switch is True
    assert settings.log_level is LogLevel.DEBUG


def test_env_file_is_read(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("FORESIGHT_KILL_SWITCH=true\n")

    assert load_settings(env_file=env_file).kill_switch is True


def test_environment_variable_takes_precedence_over_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("FORESIGHT_LOG_LEVEL=ERROR\n")
    monkeypatch.setenv("FORESIGHT_LOG_LEVEL", "WARNING")

    assert load_settings(env_file=env_file).log_level is LogLevel.WARNING


def test_missing_env_file_is_not_an_error(tmp_path: Path) -> None:
    assert load_settings(env_file=tmp_path / "absent.env").kill_switch is False


def test_invalid_log_level_is_rejected_without_echoing_the_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FORESIGHT_LOG_LEVEL", "LOUD-VALUE")

    with pytest.raises(ValidationError, match="log_level") as error:
        load_settings(env_file=None)

    assert "LOUD-VALUE" not in str(error.value)


def test_log_level_is_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORESIGHT_LOG_LEVEL", "debug")

    assert load_settings(env_file=None).log_level is LogLevel.DEBUG


def test_empty_environment_value_falls_back_to_default(monkeypatch: pytest.MonkeyPatch) -> None:
    # Docker Compose passes an empty string for ${VAR} when VAR is unset.
    monkeypatch.setenv("FORESIGHT_KILL_SWITCH", "")

    assert load_settings(env_file=None).kill_switch is False


def test_invalid_boolean_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORESIGHT_KILL_SWITCH", "maybe")

    with pytest.raises(ValidationError, match="kill_switch"):
        load_settings(env_file=None)


def test_unknown_setting_in_env_file_is_rejected_without_echoing_the_value(
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("FORESIGHT_KILL_SWITHC=typo-value\n")  # typo must not be ignored

    with pytest.raises(ValidationError, match="kill_swithc") as error:
        load_settings(env_file=env_file)

    assert "typo-value" not in str(error.value)


def test_unknown_setting_in_environment_is_rejected_by_name_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FORESIGHT_KILL_SWITHC", "typo-value")

    with pytest.raises(UnknownSettingError, match="FORESIGHT_KILL_SWITHC") as error:
        load_settings(env_file=None)

    assert "typo-value" not in str(error.value)


def test_empty_unknown_setting_is_treated_as_unset_in_both_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Empty means unset everywhere: compose may pass an empty ${VAR} for an unused name.
    env_file = tmp_path / ".env"
    env_file.write_text("FORESIGHT_UNUSED_IN_FILE=\n")
    monkeypatch.setenv("FORESIGHT_UNUSED_IN_ENV", "")

    assert load_settings(env_file=env_file).kill_switch is False


def test_keys_without_the_prefix_in_env_file_are_ignored(tmp_path: Path) -> None:
    # The same .env can hold settings for other tools, e.g. docker compose (S02).
    env_file = tmp_path / ".env"
    env_file.write_text("POSTGRES_PASSWORD=other-tools-secret\nFORESIGHT_KILL_SWITCH=true\n")

    assert load_settings(env_file=env_file).kill_switch is True


def test_settings_are_immutable() -> None:
    settings = load_settings(env_file=None)

    with pytest.raises(ValidationError, match="frozen"):
        settings.kill_switch = True  # type: ignore[misc]


class _ProviderSettings(BaseModel):
    api_key: SecretStr = SecretStr("nested-value")
    fallback_keys: list[SecretStr] = Field(default_factory=lambda: [SecretStr("list-value")])


class _SettingsWithSecrets(Settings):
    api_token: SecretStr = SecretStr("token-value")
    signing_key: SecretBytes = SecretBytes(b"bytes-value")
    provider: _ProviderSettings = _ProviderSettings()
    headers: dict[str, SecretStr] = Field(
        default_factory=lambda: {"authorization": SecretStr("dict-value")}
    )


def test_secret_values_finds_secrets_at_any_depth() -> None:
    settings = _SettingsWithSecrets()

    assert set(settings.secret_values()) == {
        "token-value",
        "bytes-value",
        "nested-value",
        "list-value",
        "dict-value",
    }


class _SettingsWithNonUtf8Secret(Settings):
    raw_key: SecretBytes = SecretBytes(b"p\xc3\xa4ss-\xff-1234")


def test_secret_bytes_are_registered_in_the_form_bytes_are_logged() -> None:
    raw = b"p\xc3\xa4ss-\xff-1234"
    forms = _SettingsWithNonUtf8Secret().secret_values()

    assert repr(raw)[2:-1] in forms  # how a bytes value appears in a formatted message


def test_secret_values_is_empty_without_secret_fields() -> None:
    assert load_settings(env_file=None).secret_values() == []


def test_runtime_defaults_bind_to_loopback_and_leave_the_password_unset() -> None:
    settings = load_settings(env_file=None)

    assert (settings.api_host, settings.api_port) == ("127.0.0.1", 8000)
    assert (settings.database_host, settings.database_port) == ("127.0.0.1", 55432)
    assert (settings.database_name, settings.database_user) == ("foresight", "foresight")
    assert settings.database_password is None


def test_database_password_is_a_secret_registered_for_redaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FORESIGHT_DATABASE_PASSWORD", "local-db-pass")

    settings = load_settings(env_file=None)

    assert "local-db-pass" not in repr(settings)
    assert settings.secret_values() == ["local-db-pass"]


@pytest.mark.parametrize("name", ["FORESIGHT_API_PORT", "FORESIGHT_DATABASE_PORT"])
@pytest.mark.parametrize("value", ["0", "65536", "-1"])
def test_ports_outside_the_tcp_range_are_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError, match=name.removeprefix("FORESIGHT_").lower()):
        load_settings(env_file=None)


@pytest.mark.parametrize(
    "name", ["FORESIGHT_API_HOST", "FORESIGHT_DATABASE_HOST", "FORESIGHT_DATABASE_NAME"]
)
def test_blank_names_are_rejected(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(name, "   ")

    with pytest.raises(ValidationError, match=name.removeprefix("FORESIGHT_").lower()):
        load_settings(env_file=None)


def test_env_example_lists_exactly_the_known_settings() -> None:
    # Lockstep (CLAUDE.md): every setting is documented in .env.example, and nothing else is.
    example = Path(__file__).resolve().parents[3] / ".env.example"
    documented = {
        line.split("=", 1)[0]
        for line in example.read_text().splitlines()
        if line.startswith("FORESIGHT_")
    }

    assert documented == {f"FORESIGHT_{name.upper()}" for name in Settings.model_fields}
