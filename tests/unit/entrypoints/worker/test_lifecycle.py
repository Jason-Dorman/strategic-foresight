"""The worker stub starts, logs, and shuts down gracefully on SIGINT or SIGTERM."""

import logging
import os
import signal
import threading
from collections.abc import Iterator

import pytest

from foresight_engine.entrypoints.worker.lifecycle import (
    POLL_SECONDS,
    StopRequest,
    install_stop_handlers,
    run_until_stopped,
)


@pytest.fixture
def _restore_signal_handlers() -> Iterator[None]:
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    yield
    for sig, handler in previous.items():
        signal.signal(sig, handler)


class _StopAfter:
    """A fake sleep that requests a stop after ``naps`` naps, recording each duration."""

    def __init__(self, stop: StopRequest, naps: int) -> None:
        self._stop = stop
        self._naps = naps
        self.durations: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.durations.append(seconds)
        if len(self.durations) == self._naps:
            self._stop.receive(signal.SIGTERM)


def test_run_idles_until_stop_is_requested_and_logs_both_transitions(
    caplog: pytest.LogCaptureFixture,
) -> None:
    stop = StopRequest()
    sleep = _StopAfter(stop, naps=3)

    with caplog.at_level(logging.INFO):
        run_until_stopped(stop, sleep, kill_switch=False)

    assert sleep.durations == [POLL_SECONDS] * 3
    assert [record.getMessage() for record in caplog.records] == [
        "worker started",
        "worker stopped",
    ]
    assert caplog.records[1].__dict__["signal"] == "SIGTERM"


def test_start_log_reports_the_kill_switch(caplog: pytest.LogCaptureFixture) -> None:
    stop = StopRequest()
    stop.receive(signal.SIGINT)

    with caplog.at_level(logging.INFO):
        run_until_stopped(stop, _StopAfter(stop, naps=1), kill_switch=True)

    assert caplog.records[0].__dict__["kill_switch"] is True


def test_a_stop_requested_before_start_returns_without_sleeping() -> None:
    stop = StopRequest()
    stop.receive(signal.SIGINT)
    sleep = _StopAfter(stop, naps=1)

    run_until_stopped(stop, sleep, kill_switch=False)

    assert sleep.durations == []


def test_only_the_first_stop_signal_is_kept() -> None:
    stop = StopRequest()

    stop.receive(signal.SIGTERM)
    stop.receive(signal.SIGINT)

    assert stop.signal is signal.SIGTERM


@pytest.mark.usefixtures("_restore_signal_handlers")
@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_signal_requests_a_graceful_stop(sig: signal.Signals) -> None:
    stop = StopRequest()
    install_stop_handlers(stop)

    os.kill(os.getpid(), sig)

    assert stop.signal is sig


@pytest.mark.usefixtures("_restore_signal_handlers")
def test_the_signal_handler_itself_never_logs(caplog: pytest.LogCaptureFixture) -> None:
    # Logging takes locks; a handler can interrupt the main thread while it holds them.
    install_stop_handlers(StopRequest())

    with caplog.at_level(logging.DEBUG):
        os.kill(os.getpid(), signal.SIGTERM)
        os.kill(os.getpid(), signal.SIGTERM)

    assert caplog.records == []


def test_a_stop_requested_from_another_thread_ends_a_real_wait() -> None:
    stop = StopRequest()
    worker = threading.Thread(
        target=run_until_stopped,
        args=(stop, threading.Event().wait),  # a real, bounded wait standing in for sleep
        kwargs={"kill_switch": False},
    )
    worker.start()
    worker.join(timeout=0.05)
    assert worker.is_alive()

    stop.receive(signal.SIGTERM)
    worker.join(timeout=5)

    assert not worker.is_alive()
