"""Liveness and readiness probe endpoints."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from pylosai import __version__
from pylosai.providers.base import BaseProvider

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Liveness response payload."""

    status: str
    version: str


class ReadyResponse(BaseModel):
    """Readiness response payload."""

    status: str
    providers: dict[str, bool]


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Return basic liveness status."""
    return HealthResponse(status="ok", version=__version__)


@router.get("/ready", response_model=ReadyResponse)
async def ready(request: Request) -> ReadyResponse:
    """Check readiness of registered upstream providers."""
    providers: list[BaseProvider] = getattr(request.app.state, "providers", [])
    provider_status: dict[str, bool] = {}
    for provider in providers:
        provider_status[provider.name] = await provider.health_check()

    overall = "ready" if providers else "degraded"
    return ReadyResponse(status=overall, providers=provider_status)
