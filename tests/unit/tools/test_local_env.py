"""make dev bootstraps .env with a generated local database password, never overwriting one."""

import re
import stat
from pathlib import Path

import pytest
from tools.local_env import EnvChange, ensure_database_password, generate_password

_EXAMPLE = "# template\nFORESIGHT_LOG_LEVEL=INFO\nFORESIGHT_DATABASE_PASSWORD=\n"


@pytest.fixture
def example(tmp_path: Path) -> Path:
    path = tmp_path / ".env.example"
    path.write_text(_EXAMPLE)
    return path


def _fixed() -> str:
    return "generated-for-test"


def test_missing_env_is_created_from_the_example_with_a_generated_password(
    tmp_path: Path, example: Path
) -> None:
    env = tmp_path / ".env"

    change = ensure_database_password(env, example, _fixed)

    assert change is EnvChange.CREATED
    assert env.read_text() == _EXAMPLE.replace(
        "FORESIGHT_DATABASE_PASSWORD=\n", "FORESIGHT_DATABASE_PASSWORD=generated-for-test\n"
    )


def test_created_env_is_readable_by_the_owner_only(tmp_path: Path, example: Path) -> None:
    env = tmp_path / ".env"

    ensure_database_password(env, example, _fixed)

    assert stat.S_IMODE(env.stat().st_mode) == 0o600


@pytest.mark.parametrize("empty", ["", '""', "''", "   ", " # fill in", '"" # todo', "'' #"])
def test_empty_password_in_existing_env_is_filled(
    tmp_path: Path, example: Path, empty: str
) -> None:
    env = tmp_path / ".env"
    env.write_text(f"FORESIGHT_KILL_SWITCH=true\nFORESIGHT_DATABASE_PASSWORD={empty}\n")

    change = ensure_database_password(env, example, _fixed)

    assert change is EnvChange.FILLED
    assert env.read_text() == (
        "FORESIGHT_KILL_SWITCH=true\nFORESIGHT_DATABASE_PASSWORD=generated-for-test\n"
    )


@pytest.mark.parametrize("existing", ["FORESIGHT_KILL_SWITCH=true\n", "FORESIGHT_KILL_SWITCH=true"])
def test_absent_password_is_appended_on_its_own_line(
    tmp_path: Path, example: Path, existing: str
) -> None:
    env = tmp_path / ".env"
    env.write_text(existing)

    change = ensure_database_password(env, example, _fixed)

    assert change is EnvChange.FILLED
    assert env.read_text() == (
        "FORESIGHT_KILL_SWITCH=true\nFORESIGHT_DATABASE_PASSWORD=generated-for-test\n"
    )


@pytest.mark.parametrize(
    "line",
    [
        "FORESIGHT_DATABASE_PASSWORD=chosen-by-operator",
        'FORESIGHT_DATABASE_PASSWORD="quoted value"',
        "export FORESIGHT_DATABASE_PASSWORD=exported",
        "  FORESIGHT_DATABASE_PASSWORD = spaced",
        "FORESIGHT_DATABASE_PASSWORD=value # with a trailing comment",
        'FORESIGHT_DATABASE_PASSWORD="# quoted hash is a value"',
        "FORESIGHT_DATABASE_PASSWORD=pass#word",
        "FORESIGHT_DATABASE_PASSWORD=#starts-with-a-hash",
        "FORESIGHT_DATABASE_PASSWORD='single quoted' # comment",
    ],
)
def test_existing_password_is_never_overwritten(tmp_path: Path, example: Path, line: str) -> None:
    env = tmp_path / ".env"
    env.write_text(f"{line}\n")

    change = ensure_database_password(env, example, _fixed)

    assert change is EnvChange.UNCHANGED
    assert env.read_text() == f"{line}\n"


def test_commented_out_password_does_not_count_as_set(tmp_path: Path, example: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("# FORESIGHT_DATABASE_PASSWORD=old\n")

    assert ensure_database_password(env, example, _fixed) is EnvChange.FILLED


def test_generated_password_is_the_hex_of_24_random_bytes() -> None:
    requested: list[int] = []

    def fixed_bytes(count: int) -> bytes:
        requested.append(count)
        return bytes(range(count))

    password = generate_password(fixed_bytes)

    assert requested == [24]
    assert password == bytes(range(24)).hex()
    assert re.fullmatch(r"[0-9a-f]{48}", password)


def test_a_later_empty_assignment_wins_like_in_dotenv(tmp_path: Path, example: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("FORESIGHT_DATABASE_PASSWORD=earlier\nFORESIGHT_DATABASE_PASSWORD=\n")

    change = ensure_database_password(env, example, _fixed)

    assert change is EnvChange.FILLED
    assert env.read_text() == (
        "FORESIGHT_DATABASE_PASSWORD=generated-for-test\n"
        "FORESIGHT_DATABASE_PASSWORD=generated-for-test\n"
    )


def test_filling_a_password_makes_an_existing_env_owner_only(tmp_path: Path, example: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("FORESIGHT_KILL_SWITCH=true\n")
    env.chmod(0o644)  # e.g. created earlier with `cp .env.example .env`

    ensure_database_password(env, example, _fixed)

    assert stat.S_IMODE(env.stat().st_mode) == 0o600


def test_an_env_with_a_password_keeps_its_mode(tmp_path: Path, example: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("FORESIGHT_DATABASE_PASSWORD=chosen\n")
    env.chmod(0o640)

    ensure_database_password(env, example, _fixed)

    assert stat.S_IMODE(env.stat().st_mode) == 0o640
