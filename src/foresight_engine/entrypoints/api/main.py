"""API process entrypoint (``foresight-api``): composes the app and serves it with uvicorn.

uvicorn is started with ``log_config=None`` so it installs no handlers of its own: its server
and access logs propagate to the root logger, which :func:`configure_logging` points at the
redacting JSON handler. With ``--reload``, uvicorn imports :func:`compose_app` in a child
process, so composition must happen there, through the factory, not here.
"""

import argparse
from collections.abc import Sequence

import uvicorn
from fastapi import FastAPI

from foresight_engine.core.settings import load_settings
from foresight_engine.core.structured_logging import configure_logging
from foresight_engine.entrypoints.api.app import create_app
from foresight_engine.persistence.connectivity import PostgresConnectivityCheck

_APP_FACTORY = f"{__name__}:compose_app"


def compose_app() -> FastAPI:
    """Load settings, configure logging and wire concrete dependencies into the app."""
    settings = load_settings()
    configure_logging(settings.log_level, settings.secret_values())
    return create_app(readiness_checks=[PostgresConnectivityCheck(settings)])


def _parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="foresight-api", description=__doc__)
    parser.add_argument(
        "--reload", action="store_true", help="restart on source changes (development only)"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Serve the API on ``FORESIGHT_API_HOST``:``FORESIGHT_API_PORT``."""
    arguments = _parse_arguments(argv)
    settings = load_settings()
    configure_logging(settings.log_level, settings.secret_values())
    uvicorn.run(
        _APP_FACTORY,
        factory=True,
        host=settings.api_host,
        port=settings.api_port,
        reload=arguments.reload,
        reload_dirs=["src"] if arguments.reload else None,
        log_config=None,
        server_header=False,
        proxy_headers=False,
    )
