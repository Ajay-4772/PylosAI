"""End-to-end HTTP contract tests for /v1/models and /v1/chat/completions."""

import json

import httpx
from httpx import ASGITransport

from pylosai.config import Settings
from pylosai.main import create_app
from pylosai.providers.ollama import OllamaProvider
from pylosai.providers.openai import OpenAIProvider


async def test_models_endpoint_aggregates_and_skips_failing_providers() -> None:
    """GET /v1/models should return models from healthy providers and skip failing ones."""

    def ok_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "llama3.2"}]})

    def fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    ok_client = httpx.AsyncClient(transport=httpx.MockTransport(ok_handler))
    fail_client = httpx.AsyncClient(transport=httpx.MockTransport(fail_handler))

    providers = [
        OpenAIProvider(fail_client, api_key="sk-test"),
        OllamaProvider(ok_client, base_url="http://ollama.local"),
    ]
    app = create_app(Settings(_env_file=None), providers=providers)

    async with (
        ok_client,
        fail_client,
        httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/v1/models")

    assert response.status_code == 200
    data = response.json()
    assert data["object"] == "list"
    assert [m["id"] for m in data["data"]] == ["llama3.2"]


async def test_chat_completions_non_streaming_and_streaming() -> None:
    """POST /v1/chat/completions should support both JSON and SSE streaming."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        if body.get("stream"):
            ndjson = (
                json.dumps({"message": {"role": "assistant", "content": "OK"}, "done": True}) + "\n"
            )
            return httpx.Response(200, content=ndjson.encode())
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "Hello from Ollama"}},
        )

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
            "/v1/chat/completions",
            json={
                "model": "llama3.2",
                "messages": [{"role": "user", "content": "Hi"}],
            },
        )
        assert res.status_code == 200
        assert res.json()["choices"][0]["message"]["content"] == "Hello from Ollama"
        assert "X-Request-ID" in res.headers

        stream_res = await client.post(
            "/v1/chat/completions",
            json={
                "model": "llama3.2",
                "messages": [{"role": "user", "content": "Hi"}],
                "stream": True,
            },
        )
        assert stream_res.status_code == 200
        assert stream_res.headers["content-type"].startswith("text/event-stream")
        assert "data: [DONE]" in stream_res.text


async def test_chat_completions_error_formats() -> None:
    """Unknown models and invalid payloads should return OpenAI-formatted error JSON."""
    app = create_app(Settings(_env_file=None), providers=[])

    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        not_found = await client.post(
            "/v1/chat/completions",
            json={"model": "unknown-model", "messages": [{"role": "user", "content": "Hi"}]},
        )
        assert not_found.status_code == 404
        assert not_found.json()["error"]["code"] == "model_not_found"
        assert "X-Request-ID" in not_found.headers

        bad_req = await client.post(
            "/v1/chat/completions",
            json={"model": "gpt-4o", "messages": []},
        )
        assert bad_req.status_code == 400
        assert bad_req.json()["error"]["type"] == "invalid_request_error"
        assert bad_req.json()["error"]["code"] == "validation_error"


async def test_chat_completions_mid_stream_error_emits_sse_error() -> None:
    """Mid-stream upstream failure should emit a structured SSE error and [DONE]."""

    def error_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="service unavailable")

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(error_handler))
    app = create_app(
        Settings(_env_file=None),
        providers=[OllamaProvider(mock_client, base_url="http://ollama.local")],
    )

    async with (
        mock_client,
        httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        res = await client.post(
            "/v1/chat/completions",
            json={
                "model": "llama3.2",
                "messages": [{"role": "user", "content": "Hi"}],
                "stream": True,
            },
        )

    assert res.status_code == 200
    assert '"type": "upstream_error"' in res.text
    assert "data: [DONE]" in res.text
