"""Health endpoints (spec 11): ``GET /health/live`` and ``GET /health/ready``.

They are unversioned and unauthenticated, and expose only a status and dependency names: no
versions, hosts or error details (spec 11, "minimal health checks"). Responses are
``Cache-Control: no-store`` so no proxy or browser serves a stale answer.
"""

from collections.abc import Sequence
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from foresight_engine.core.health import DependencyCheck, ReadinessReport, assess_readiness

_NO_STORE = {"Cache-Control": "no-store"}

Availability = Literal["available", "unavailable"]


class LivenessResponse(BaseModel):
    """The process is running and serving HTTP."""

    status: Literal["live"] = "live"


class ReadinessResponse(BaseModel):
    """Whether every dependency is available, and each one's availability by name."""

    status: Literal["ready", "not_ready"]
    dependencies: dict[str, Availability]

    @classmethod
    def from_report(cls, report: ReadinessReport) -> "ReadinessResponse":
        return cls(
            status="ready" if report.ready else "not_ready",
            dependencies={
                dependency.name: "available" if dependency.available else "unavailable"
                for dependency in report.dependencies
            },
        )


def build_health_router(readiness_checks: Sequence[DependencyCheck]) -> APIRouter:
    """Health routes bound to the given readiness checks."""
    router = APIRouter(prefix="/health", tags=["health"])

    @router.get("/live")
    def live(response: Response) -> LivenessResponse:
        response.headers.update(_NO_STORE)
        return LivenessResponse()

    # A sync handler: FastAPI runs it in a worker thread, so a slow probe never blocks the
    # event loop.
    @router.get(
        "/ready",
        responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
    )
    def ready(response: Response) -> ReadinessResponse:
        report = assess_readiness(readiness_checks)
        response.headers.update(_NO_STORE)
        if not report.ready:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse.from_report(report)

    return router
