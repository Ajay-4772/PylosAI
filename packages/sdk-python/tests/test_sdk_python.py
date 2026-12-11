"""Tests for PylosAIClient and AsyncPylosAIClient."""

import json

import httpx

from pylosai_sdk import AsyncPylosAIClient, ChatCompletionResult, PylosAIClient


def test_sync_client_completion_and_trace_headers() -> None:
    """PylosAIClient should parse completions and surface X-Request-ID / X-Cache."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"X-Request-ID": "req_abc", "X-Cache": "HIT-EXACT"},
            json={
                "id": "cmpl-1",
                "model": "gpt-4o",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Hi!"}}],
                "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
            },
        )

    client = PylosAIClient(api_key="pyl_live_test", transport=httpx.MockTransport(handler))
    res = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": "Hello"}],
    )
    assert isinstance(res, ChatCompletionResult)
    assert res.content == "Hi!"
    assert res.request_id == "req_abc"
    assert res.cache_status == "HIT-EXACT"
    client.close()


async def test_async_client_streaming() -> None:
    """AsyncPylosAIClient should yield parsed SSE chunks until [DONE]."""
    sse = (
        f"data: {json.dumps({'id': '1', 'choices': [{'delta': {'content': 'Hello'}}]})}\n\n"
        "data: [DONE]\n\n"
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=sse.encode())

    client = AsyncPylosAIClient(api_key="pyl_live_test", transport=httpx.MockTransport(handler))
    stream = await client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": "Hi"}],
        stream=True,
    )
    assert not isinstance(stream, ChatCompletionResult)
    chunks = [chunk async for chunk in stream]
    assert len(chunks) == 1
    assert chunks[0]["choices"][0]["delta"]["content"] == "Hello"
    await client.aclose()
