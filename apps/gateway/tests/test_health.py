"""Tests for /health and /ready endpoints and X-Request-ID middleware."""

import httpx
from httpx import ASGITransport

from pylosai import __version__
from pylosai.config import Settings
from pylosai.main import create_app
from pylosai.providers.ollama import OllamaProvider


async def test_health_returns_ok_and_request_id() -> None:
    """GET /health should return 200 and attach an X-Request-ID header."""
    app = create_app(Settings(_env_file=None), providers=[])
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}
    assert response.headers["X-Request-ID"].startswith("req_")


async def test_health_preserves_incoming_request_id() -> None:
    """Incoming X-Request-ID header should be echoed back."""
    app = create_app(Settings(_env_file=None), providers=[])
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health", headers={"X-Request-ID": "trace-123"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "trace-123"


async def test_ready_reports_provider_health() -> None:
    """GET /ready should report health status of each registered provider."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": []})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    ollama = OllamaProvider(mock_client, base_url="http://ollama.local")
    app = create_app(Settings(_env_file=None), providers=[ollama])

    async with (
        mock_client,
        httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "providers": {"ollama": True}}


async def test_ready_degraded_without_providers() -> None:
    """GET /ready should return degraded when no providers are configured."""
    app = create_app(Settings(_env_file=None), providers=[])
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "degraded", "providers": {}}
