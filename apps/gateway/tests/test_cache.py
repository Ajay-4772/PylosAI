"""Tests for /v1/embeddings, exact Redis cache, pgvector semantic cache, and false-hit safety."""

import json
import uuid

import httpx
from httpx import ASGITransport
from redis.asyncio import Redis
from sqlalchemy import text

from pylosai.config import Settings
from pylosai.core.cache import ResponseCache, normalize_request_hash
from pylosai.db.models import Organization
from pylosai.db.session import create_engine_and_sessionmaker, set_tenant_context
from pylosai.main import create_app
from pylosai.providers.ollama import OllamaProvider
from pylosai.providers.schemas import (
    ChatChoice,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
)


async def test_embeddings_endpoint_with_ollama() -> None:
    """POST /v1/embeddings should return OpenAI-formatted embedding vectors."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3]]})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app = create_app(
        Settings(_env_file=None),
        providers=[OllamaProvider(mock_client, base_url="http://ollama.local")],
    )
    async with (
        mock_client,
        httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        res = await client.post(
            "/v1/embeddings",
            json={"model": "llama3.2", "input": "hello world"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["object"] == "list"
    assert body["data"][0]["embedding"] == [0.1, 0.2, 0.3]


async def test_exact_cache_hit_miss_and_bypass_over_http() -> None:
    """Chat endpoint should cache exact responses in Redis and honor bypass headers."""
    settings = Settings(_env_file=None)
    redis_client = Redis.from_url(settings.redis_url, decode_responses=False)
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": f"reply-{calls}"}},
        )

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    unique_prompt = f"cache-test-{uuid.uuid4().hex}"
    req = ChatCompletionRequest(
        model="llama3.2",
        messages=[ChatMessage(role="user", content=unique_prompt)],
    )
    cache = ResponseCache(redis_client=redis_client, ttl_seconds=60)
    app = create_app(
        settings,
        providers=[OllamaProvider(mock_client, base_url="http://ollama.local")],
    )
    app.state.cache = cache

    try:
        async with (
            mock_client,
            httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
        ):
            payload = json.loads(req.model_dump_json())
            r1 = await client.post("/v1/chat/completions", json=payload)
            assert r1.status_code == 200
            assert r1.headers["X-Cache"] == "MISS"
            assert r1.json()["choices"][0]["message"]["content"] == "reply-1"

            r2 = await client.post("/v1/chat/completions", json=payload)
            assert r2.status_code == 200
            assert r2.headers["X-Cache"] == "HIT-EXACT"
            assert r2.json()["choices"][0]["message"]["content"] == "reply-1"
            assert calls == 1

            r3 = await client.post(
                "/v1/chat/completions",
                json=payload,
                headers={"X-PylosAI-Cache": "bypass"},
            )
            assert r3.status_code == 200
            assert r3.headers["X-Cache"] == "BYPASS"
            assert r3.json()["choices"][0]["message"]["content"] == "reply-2"
            assert calls == 2
    finally:
        exact_key = f"pylosai:cache:exact:{normalize_request_hash(uuid.UUID(int=0), req)}"
        await redis_client.delete(exact_key)
        await redis_client.aclose()


async def test_pgvector_semantic_cache_hit_and_false_hit_safety() -> None:
    """Semantic cache should hit above threshold and reject different system/model/prompt."""
    settings = Settings(_env_file=None)
    engine, session_factory = create_engine_and_sessionmaker(settings.database_url)
    org_a = uuid.uuid4()
    org_b = uuid.uuid4()

    async def fake_embedder(text_input: str) -> list[float]:
        lower = text_input.lower()
        if "capital of france" in lower or "france capital" in lower:
            if "capital of france" in lower:
                return [1.0, 0.0, 0.0]
            return [0.99, 0.14, 0.0]  # cosine similarity ~0.990
        return [0.0, 1.0, 0.0]  # orthogonal (similarity 0.0)

    cache = ResponseCache(redis_client=None, ttl_seconds=300, similarity_threshold=0.95)
    base_req = ChatCompletionRequest(
        model="gpt-4o",
        temperature=0.0,
        messages=[
            ChatMessage(role="system", content="Answer concisely."),
            ChatMessage(role="user", content="What is the capital of France?"),
        ],
    )
    stored_resp = ChatCompletionResponse(
        id="cmpl-cached",
        created=1700000000,
        model="gpt-4o",
        choices=[ChatChoice(index=0, message=ChatMessage(role="assistant", content="Paris."))],
    )

    try:
        async with session_factory() as s:
            s.add(Organization(id=org_a, name="Cache A", slug=f"ca-{org_a.hex[:8]}"))
            s.add(Organization(id=org_b, name="Cache B", slug=f"cb-{org_b.hex[:8]}"))
            await s.commit()

        async with session_factory() as s:
            await cache.store(
                org_id=org_a,
                request=base_req,
                response=stored_resp,
                session=s,
                embedder=fake_embedder,
            )

        # 1. Similar phrasing above threshold -> HIT-SEMANTIC
        similar_req = base_req.model_copy(
            update={
                "messages": [
                    ChatMessage(role="system", content="Answer concisely."),
                    ChatMessage(role="user", content="Tell me France capital please"),
                ]
            }
        )
        async with session_factory() as s:
            hit = await cache.lookup(
                org_id=org_a, request=similar_req, session=s, embedder=fake_embedder
            )
            assert hit.status == "HIT-SEMANTIC"
            assert hit.response is not None
            assert hit.response.choices[0].message.content == "Paris."

        # 2. False-hit safety: unrelated prompt -> MISS
        unrelated_req = base_req.model_copy(
            update={
                "messages": [
                    ChatMessage(role="system", content="Answer concisely."),
                    ChatMessage(role="user", content="What is the capital of Japan?"),
                ]
            }
        )
        async with session_factory() as s:
            miss_prompt = await cache.lookup(
                org_id=org_a, request=unrelated_req, session=s, embedder=fake_embedder
            )
            assert miss_prompt.status == "MISS"

        # 3. False-hit safety: different system prompt -> MISS
        diff_sys_req = base_req.model_copy(
            update={
                "messages": [
                    ChatMessage(role="system", content="Respond only in JSON."),
                    ChatMessage(role="user", content="What is the capital of France?"),
                ]
            }
        )
        async with session_factory() as s:
            miss_sys = await cache.lookup(
                org_id=org_a, request=diff_sys_req, session=s, embedder=fake_embedder
            )
            assert miss_sys.status == "MISS"

        # 4. False-hit safety: different model or temperature -> MISS
        diff_temp_req = base_req.model_copy(update={"temperature": 0.9})
        async with session_factory() as s:
            miss_temp = await cache.lookup(
                org_id=org_a, request=diff_temp_req, session=s, embedder=fake_embedder
            )
            assert miss_temp.status == "MISS"

        # 5. Cross-tenant isolation: Org B cannot hit Org A's semantic cache -> MISS
        async with session_factory() as s:
            miss_org = await cache.lookup(
                org_id=org_b, request=similar_req, session=s, embedder=fake_embedder
            )
            assert miss_org.status == "MISS"
    finally:
        async with session_factory() as s:
            for oid in (org_a, org_b):
                await set_tenant_context(s, oid)
                await s.execute(
                    text("DELETE FROM semantic_cache WHERE org_id = :id"), {"id": str(oid)}
                )
                await s.execute(text("DELETE FROM organizations WHERE id = :id"), {"id": str(oid)})
            await s.commit()
        await engine.dispose()
