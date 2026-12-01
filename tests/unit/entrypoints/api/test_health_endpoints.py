"""GET /health/live and /health/ready (spec 11): unauthenticated, minimal, no internals."""

from dataclasses import dataclass

from fastapi.testclient import TestClient

from foresight_engine.core.health import DependencyCheck
from foresight_engine.entrypoints.api.app import create_app


@dataclass
class _StubCheck:
    name: str
    available: bool

    def is_available(self) -> bool:
        return self.available


def _client(*checks: DependencyCheck) -> TestClient:
    return TestClient(create_app(readiness_checks=checks))


def test_liveness_needs_no_dependency() -> None:
    response = _client(_StubCheck("database", available=False)).get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "live"}


def test_ready_when_the_database_is_available() -> None:
    response = _client(_StubCheck("database", available=True)).get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "dependencies": {"database": "available"}}


def test_not_ready_with_503_when_the_database_is_unavailable() -> None:
    response = _client(_StubCheck("database", available=False)).get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "dependencies": {"database": "unavailable"}}


def test_readiness_is_rechecked_on_every_request() -> None:
    check = _StubCheck("database", available=False)
    client = _client(check)
    assert client.get("/health/ready").status_code == 503

    check.available = True

    assert client.get("/health/ready").status_code == 200


def test_health_responses_are_never_cached() -> None:
    client = _client(_StubCheck("database", available=True))

    for path in ("/health/live", "/health/ready"):
        assert client.get(path).headers["cache-control"] == "no-store"


def test_interactive_docs_that_load_third_party_scripts_are_disabled() -> None:
    client = _client()

    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
