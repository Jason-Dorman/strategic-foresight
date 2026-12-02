"""compose.yaml: PostgreSQL is pinned, loopback-only and has no default password (S02)."""

import json
from pathlib import Path
from typing import Any

import pytest

from foresight_engine.core.settings import Settings
from tests.integration._postgres import POSTGRES_IMAGE
from tests.tooling._tools import run_compose_config

pytestmark = pytest.mark.tooling

_PASSWORD = {"FORESIGHT_DATABASE_PASSWORD": "compose-test-only"}


def _database_service(project_dir: Path, settings: dict[str, str]) -> dict[str, Any]:
    result = run_compose_config(project_dir, settings)
    assert result.returncode == 0, result.stderr
    service: dict[str, Any] = json.loads(result.stdout)["services"]["db"]
    return service


def test_database_port_is_published_on_loopback_only(tmp_path: Path) -> None:
    ports = _database_service(tmp_path, _PASSWORD)["ports"]

    assert [(p["host_ip"], p["published"], p["target"]) for p in ports] == [
        ("127.0.0.1", "55432", 5432)
    ]


def test_database_settings_drive_the_container(tmp_path: Path) -> None:
    settings = {
        **_PASSWORD,
        "FORESIGHT_DATABASE_PORT": "56000",
        "FORESIGHT_DATABASE_NAME": "research",
        "FORESIGHT_DATABASE_USER": "operator",
    }

    service = _database_service(tmp_path, settings)

    assert service["ports"][0]["published"] == "56000"
    assert service["environment"]["POSTGRES_DB"] == "research"
    assert service["environment"]["POSTGRES_USER"] == "operator"
    assert service["environment"]["POSTGRES_PASSWORD"] == "compose-test-only"  # noqa: S105


@pytest.mark.parametrize("settings", [{}, {"FORESIGHT_DATABASE_PASSWORD": ""}])
def test_compose_refuses_to_start_without_a_database_password(
    tmp_path: Path, settings: dict[str, str]
) -> None:
    result = run_compose_config(tmp_path, settings)

    assert result.returncode != 0
    assert "FORESIGHT_DATABASE_PASSWORD" in result.stderr


def test_postgres_image_is_major_17_pinned_by_digest(tmp_path: Path) -> None:
    image: str = _database_service(tmp_path, _PASSWORD)["image"]

    assert image.startswith("postgres:17.")
    assert "@sha256:" in image


def test_database_has_a_healthcheck_so_make_dev_can_wait_for_it(tmp_path: Path) -> None:
    healthcheck = _database_service(tmp_path, _PASSWORD)["healthcheck"]

    assert "pg_isready" in " ".join(healthcheck["test"])


def test_healthcheck_probes_over_tcp_not_the_init_time_unix_socket(tmp_path: Path) -> None:
    # During first-time initdb the image runs a temporary server on the Unix socket only; a
    # socket probe would report healthy before the real server listens on TCP.
    healthcheck = _database_service(tmp_path, _PASSWORD)["healthcheck"]

    assert "--host 127.0.0.1" in " ".join(healthcheck["test"])


def _default(setting: str) -> object:
    """The declared default, independent of any FORESIGHT_* variable the developer exported."""
    return Settings.model_fields[setting].default


def test_compose_fallbacks_equal_the_settings_defaults(tmp_path: Path) -> None:
    service = _database_service(tmp_path, _PASSWORD)

    assert service["environment"]["POSTGRES_DB"] == _default("database_name")
    assert service["environment"]["POSTGRES_USER"] == _default("database_user")
    assert service["ports"][0]["published"] == str(_default("database_port"))
    assert service["ports"][0]["host_ip"] == _default("database_host")


def test_integration_tests_run_the_same_postgres_image_as_make_dev(tmp_path: Path) -> None:
    # The harness pins its own copy (tests/integration/_postgres.py); when compose.yaml's
    # image is upgraded, this fails until the harness follows.
    image = _database_service(tmp_path, _PASSWORD)["image"]

    assert image == POSTGRES_IMAGE
