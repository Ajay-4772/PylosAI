"""Tests for Prometheus metrics, OpenTelemetry tracing, async batch logger, and replay."""

import uuid

import httpx
from httpx import ASGITransport
from sqlalchemy import text

from pylosai.config import Settings
from pylosai.db.session import create_engine_and_sessionmaker, set_tenant_context
from pylosai.main import create_app
from pylosai.observability.logging import AsyncBatchLogger, LogEvent
from pylosai.observability.metrics import record_request_metrics
from pylosai.observability.tracing import configure_tracing
from pylosai.providers.ollama import OllamaProvider


async def test_prometheus_metrics_and_otel_tracing() -> None:
    """/metrics should expose Prometheus counters and OTel tracer should create spans."""
    record_request_metrics(
        provider="ollama",
        model="llama3.2",
        status_code=200,
        latency_seconds=0.125,
        prompt_tokens=10,
        completion_tokens=20,
        cache_status="MISS",
    )
    tracer = configure_tracing("pylosai-test")
    with tracer.start_as_current_span("test-span") as span:
        assert span.is_recording()

    app = create_app(Settings(_env_file=None), providers=[])
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        res = await client.get("/metrics")

    assert res.status_code == 200
    assert "pylosai_requests_total" in res.text
    assert "pylosai_tokens_total" in res.text


async def test_async_batch_logger_and_replay_endpoint() -> None:
    """AsyncBatchLogger should flush logs to Postgres and /admin/logs/{id}/replay should work."""
    settings = Settings(_env_file=None, secret_key="obs-test-secret")
    engine, session_factory = create_engine_and_sessionmaker(settings.database_url)

    def ollama_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "Replayed!"}})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(ollama_handler))
    app = create_app(
        settings,
        providers=[OllamaProvider(mock_client, base_url="http://ollama.local")],
    )
    app.state.db_engine = engine
    app.state.session_factory = session_factory

    org_id: uuid.UUID | None = None
    try:
        async with (
            mock_client,
            httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
        ):
            boot = await client.post(
                "/admin/orgs",
                headers={"X-Bootstrap-Secret": "obs-test-secret"},
                json={
                    "org_name": "Obs Org",
                    "org_slug": f"obs-{uuid.uuid4().hex[:8]}",
                    "admin_email": f"obs-{uuid.uuid4().hex[:8]}@test.local",
                },
            )
            org_id = uuid.UUID(boot.json()["org_id"])
            api_key = boot.json()["api_key"]

            # Test bounded queue overflow behavior
            tiny_logger = AsyncBatchLogger(session_factory, max_queue_size=1)
            event = LogEvent(
                org_id=org_id,
                request_id="req_fail_1",
                model="llama3.2",
                provider_name="ollama",
                status_code=503,
                latency_ms=42.5,
                cache_status="MISS",
                request_payload={
                    "model": "llama3.2",
                    "messages": [{"role": "user", "content": "Retry me"}],
                },
                error_message="upstream 503",
            )
            assert tiny_logger.enqueue(event) is True
            assert tiny_logger.enqueue(event) is False  # queue full -> non-blocking drop

            flushed = await tiny_logger.flush_once()
            assert flushed == 1

            logs_res = await client.get(
                "/admin/logs",
                headers={"Authorization": f"Bearer {api_key}"},
            )
            assert logs_res.status_code == 200
            logs = logs_res.json()
            assert len(logs) == 1
            log_id = logs[0]["id"]
            assert logs[0]["status_code"] == 503

            replay_res = await client.post(
                f"/admin/logs/{log_id}/replay",
                headers={"Authorization": f"Bearer {api_key}"},
            )
            assert replay_res.status_code == 200
            assert replay_res.json()["choices"][0]["message"]["content"] == "Replayed!"
    finally:
        async with session_factory() as s:
            if org_id is not None:
                await set_tenant_context(s, org_id)
                await s.execute(
                    text("DELETE FROM request_logs WHERE org_id = :id"), {"id": str(org_id)}
                )
                await s.execute(
                    text("DELETE FROM api_keys WHERE org_id = :id"), {"id": str(org_id)}
                )
            await s.commit()
        await engine.dispose()
