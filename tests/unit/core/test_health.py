"""Readiness is the conjunction of every dependency check, reported per dependency."""

from dataclasses import dataclass

from foresight_engine.core.health import DependencyStatus, assess_readiness


@dataclass
class _StubCheck:
    name: str
    available: bool
    calls: int = 0

    def is_available(self) -> bool:
        self.calls += 1
        return self.available


def test_ready_when_every_dependency_is_available() -> None:
    report = assess_readiness([_StubCheck("database", True), _StubCheck("cache", True)])

    assert report.ready is True
    assert report.dependencies == (
        DependencyStatus("database", available=True),
        DependencyStatus("cache", available=True),
    )


def test_not_ready_when_any_dependency_is_unavailable() -> None:
    report = assess_readiness([_StubCheck("database", False), _StubCheck("cache", True)])

    assert report.ready is False
    assert report.dependencies[0] == DependencyStatus("database", available=False)


def test_every_check_runs_even_after_a_failure() -> None:
    # The report must say which dependencies are down, not just the first one.
    later = _StubCheck("cache", False)

    assess_readiness([_StubCheck("database", False), later])

    assert later.calls == 1


def test_no_dependencies_means_ready() -> None:
    assert assess_readiness([]).ready is True
