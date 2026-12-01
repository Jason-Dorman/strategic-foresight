"""Worker process lifecycle: start, wait for a stop request, stop gracefully.

S02 stub. The durable job loop (ADR-0003) arrives in S09 and will replace the idle wait with
claiming and running jobs, checking :attr:`StopRequest.signal` between bounded steps.

Signal handling is deliberately minimal. A handler only stores the signal in a plain attribute:
it takes no lock and does no logging. Python runs handlers between bytecodes of the main thread,
so a handler can interrupt anything there, including another handler (a process-group stop
delivers SIGTERM twice under ``uv run``) or a ``threading.Event`` holding its non-reentrant lock.
The main loop notices the request within :data:`POLL_SECONDS` and does the logging itself.
"""

import logging
import signal
from collections.abc import Callable
from types import FrameType

_logger = logging.getLogger(__name__)

_STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM)

POLL_SECONDS = 0.25
"""Longest delay between a stop signal and the worker acting on it."""

Sleep = Callable[[float], None]


class StopRequest:
    """The first stop signal received, if any. Safe to update from a signal handler."""

    def __init__(self) -> None:
        self._signal: signal.Signals | None = None

    @property
    def signal(self) -> signal.Signals | None:
        """The first stop signal received, or ``None`` while the worker should keep running."""
        return self._signal

    def receive(self, signum: int, _frame: FrameType | None = None) -> None:
        """Signal-handler entry point: remember the first signal, ignore the rest."""
        if self._signal is None:
            self._signal = signal.Signals(signum)


def install_stop_handlers(stop: StopRequest) -> None:
    """Make SIGINT and SIGTERM request a graceful stop instead of killing the process.

    Must be called from the main thread (a Python signal-handling rule).
    """
    for stop_signal in _STOP_SIGNALS:
        signal.signal(stop_signal, stop.receive)


def run_until_stopped(stop: StopRequest, sleep: Sleep, *, kill_switch: bool) -> None:
    """Log start-up, idle until a stop is requested, then log shutdown."""
    _logger.info("worker started", extra={"component": "worker", "kill_switch": kill_switch})
    while (received := stop.signal) is None:
        sleep(POLL_SECONDS)
    _logger.info("worker stopped", extra={"component": "worker", "signal": received.name})
