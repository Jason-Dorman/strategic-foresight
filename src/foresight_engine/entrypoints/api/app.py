"""FastAPI application factory. Every dependency is passed in; nothing is global."""

from collections.abc import Sequence

from fastapi import FastAPI

from foresight_engine.core.health import DependencyCheck
from foresight_engine.entrypoints.api.health import build_health_router


def create_app(readiness_checks: Sequence[DependencyCheck]) -> FastAPI:
    """Build the API with the given dependencies wired in.

    The Swagger UI and ReDoc pages are disabled because they load scripts from a third-party
    CDN. The OpenAPI schema is still served; S07 versions it under ``/api/v1``.
    """
    app = FastAPI(title="Foresight Engine API", docs_url=None, redoc_url=None)
    app.include_router(build_health_router(readiness_checks))
    return app
