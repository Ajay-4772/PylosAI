"""Reproducible async benchmark harness for PylosAI Gateway overhead latency and RPS."""

import asyncio
import statistics
import time

import httpx
from httpx import ASGITransport
from redis.asyncio import Redis

from pylosai.config import Settings
from pylosai.core.cache import ResponseCache
from pylosai.main import create_app
from pylosai.providers.ollama import OllamaProvider


async def _measure_endpoint(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    json_body: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
    iterations: int = 200,
) -> tuple[float, float, float, float]:
    latencies_ms: list[float] = []
    t_start = time.perf_counter()
    for _ in range(iterations):
        t0 = time.perf_counter()
        if method == "GET":
            res = await client.get(path, headers=headers)
        else:
            res = await client.post(path, json=json_body, headers=headers)
        res.raise_for_status()
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    total_s = time.perf_counter() - t_start
    latencies_ms.sort()
    p50 = statistics.median(latencies_ms)
    p95 = latencies_ms[int(len(latencies_ms) * 0.95) - 1]
    p99 = latencies_ms[int(len(latencies_ms) * 0.99) - 1]
    rps = iterations / total_s
    return p50, p95, p99, rps


async def main() -> None:
    """Run in-process ASGI benchmarks with mock upstream and live Redis cache."""
    settings = Settings(_env_file=None)
    redis_client = Redis.from_url(settings.redis_url, decode_responses=False)

    def instant_ollama(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "ok"}},
        )

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(instant_ollama))
    cache = ResponseCache(redis_client=redis_client, ttl_seconds=60)
    app = create_app(
        settings,
        providers=[OllamaProvider(mock_client, base_url="http://ollama.local")],
    )
    app.state.cache = cache

    chat_body: dict[str, object] = {
        "model": "llama3.2",
        "messages": [{"role": "user", "content": "benchmark-ping"}],
    }

    try:
        async with (
            mock_client,
            httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://bench") as client,
        ):
            # Warmup + populate exact cache
            await client.post("/v1/chat/completions", json=chat_body)

            h_p50, h_p95, h_p99, h_rps = await _measure_endpoint(
                client, "GET", "/health", iterations=200
            )
            m_p50, m_p95, m_p99, m_rps = await _measure_endpoint(
                client,
                "POST",
                "/v1/chat/completions",
                json_body=chat_body,
                headers={"X-PylosAI-Cache": "bypass"},
                iterations=200,
            )
            c_p50, c_p95, c_p99, c_rps = await _measure_endpoint(
                client,
                "POST",
                "/v1/chat/completions",
                json_body=chat_body,
                iterations=200,
            )

        print(f"HEALTH|p50={h_p50:.2f}|p95={h_p95:.2f}|p99={h_p99:.2f}|rps={h_rps:.1f}")
        print(f"CHAT_MISS|p50={m_p50:.2f}|p95={m_p95:.2f}|p99={m_p99:.2f}|rps={m_rps:.1f}")
        print(f"CHAT_CACHE_HIT|p50={c_p50:.2f}|p95={c_p95:.2f}|p99={c_p99:.2f}|rps={c_rps:.1f}")
    finally:
        await redis_client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
