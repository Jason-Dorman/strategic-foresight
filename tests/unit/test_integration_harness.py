"""The integration harness reads ``TEST_DATABASE_URL`` without ever echoing its password."""

import pytest

from tests.integration._postgres import scratch_database, scratch_database_name, server_from_url


def test_a_full_url_describes_the_server_and_its_maintenance_database() -> None:
    server = server_from_url("postgresql://ci:syn-secret@db.ci:6000/postgres")

    assert (server.host, server.port, server.user, server.maintenance_database) == (
        "db.ci",
        6000,
        "ci",
        "postgres",
    )
    assert server.password == "syn-secret"  # noqa: S105 - synthetic
    assert "syn-secret" not in repr(server)


def test_host_and_port_default_to_local_postgres() -> None:
    server = server_from_url("postgresql://ci:syn-secret@/postgres")

    assert (server.host, server.port) == ("127.0.0.1", 5432)


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://ci@db.ci/postgres",
        "postgresql://db.ci/postgres",
        "postgresql://ci:syn-secret@db.ci",
    ],
)
def test_a_url_without_user_password_or_database_is_refused_without_echoing_it(url: str) -> None:
    with pytest.raises(ValueError, match="TEST_DATABASE_URL must include") as refused:
        server_from_url(url)

    assert "syn-secret" not in str(refused.value)


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://ci:syn-secret@/postgres?host=/var/run/postgresql",
        "postgresql://ci:syn-secret@db.ci/postgres?sslmode=require",
    ],
)
def test_query_parameters_are_refused_rather_than_silently_dropped(url: str) -> None:
    with pytest.raises(ValueError, match="must not have query parameters") as refused:
        server_from_url(url)

    assert "syn-secret" not in str(refused.value)


class _RecordingDatabases:
    def __init__(self) -> None:
        self.dropped: list[str] = []

    def create(self) -> str:
        return "foresight_test_syn_1"

    def drop(self, name: str) -> None:
        self.dropped.append(name)


def test_a_scratch_database_is_dropped_even_when_setup_fails() -> None:
    databases = _RecordingDatabases()

    with pytest.raises(RuntimeError, match="migration failed"), scratch_database(databases):
        raise RuntimeError("migration failed")

    assert databases.dropped == ["foresight_test_syn_1"]


def test_a_scratch_database_is_dropped_after_normal_use() -> None:
    databases = _RecordingDatabases()

    with scratch_database(databases) as name:
        assert name == "foresight_test_syn_1"

    assert databases.dropped == ["foresight_test_syn_1"]


def test_scratch_names_carry_the_run_id_so_runs_sharing_a_pid_never_collide() -> None:
    # Two CI containers can both run pytest as PID 7; their random run ids still differ.
    assert scratch_database_name("a1b2c3d4", 1) == "foresight_test_a1b2c3d4_1"
    assert scratch_database_name("a1b2c3d4", 1) != scratch_database_name("e5f6a7b8", 1)
