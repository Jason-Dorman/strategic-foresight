"""Worker process entrypoint (``foresight-worker``)."""

import time

from foresight_engine.core.settings import load_settings
from foresight_engine.core.structured_logging import configure_logging
from foresight_engine.entrypoints.worker.lifecycle import (
    StopRequest,
    install_stop_handlers,
    run_until_stopped,
)


def main() -> None:
    """Run the worker until SIGINT or SIGTERM."""
    settings = load_settings()
    configure_logging(settings.log_level, settings.secret_values())
    stop = StopRequest()
    install_stop_handlers(stop)
    run_until_stopped(stop, time.sleep, kill_switch=settings.kill_switch)
