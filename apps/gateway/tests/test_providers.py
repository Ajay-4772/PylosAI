"""Contract tests for OpenAI and Ollama provider adapters using MockTransport."""

import json

import httpx
import pytest

from pylosai.core.errors import ProviderError
from pylosai.providers.ollama import OllamaProvider
from pylosai.providers.openai import OpenAIProvider
from pylosai.providers.schemas import ChatCompletionRequest, ChatMessage


async def test_openai_chat_completion_and_prefix_stripping() -> None:
    """OpenAIProvider should strip `openai/` prefix and parse OpenAI responses."""
    captured_auth: list[str] = []
    captured_model: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_auth.append(request.headers.get("Authorization", ""))
        body = json.loads(request.content.decode())
        captured_model.append(body["model"])
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-123",
                "object": "chat.completion",
                "created": 1700000000,
                "model": body["model"],
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "Hello!"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAIProvider(client, api_key="sk-test", base_url="https://mock.openai/v1")
        assert provider.supports_model("gpt-4o")
        assert provider.supports_model("openai/gpt-4.1")
        assert not provider.supports_model("llama3.2")

        req = ChatCompletionRequest(
            model="openai/gpt-4.1",
            messages=[ChatMessage(role="user", content="Hi")],
        )
        res = await provider.chat_completion(req)

    assert captured_auth == ["Bearer sk-test"]
    assert captured_model == ["gpt-4.1"]
    assert res.choices[0].message.content == "Hello!"
    assert res.usage is not None and res.usage.total_tokens == 7


async def test_openai_streaming_and_errors() -> None:
    """OpenAIProvider should forward SSE lines and raise ProviderError on HTTP errors."""
    sse_body = (
        'data: {"id":"1","object":"chat.completion.chunk","created":1,'
        '"model":"gpt-4o","choices":[{"index":0,"delta":{"content":"Hi"}}]}\n\n'
        "data: [DONE]\n\n"
    )

    def stream_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=sse_body.encode(),
            headers={"content-type": "text/event-stream"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(stream_handler)) as client:
        provider = OpenAIProvider(client, api_key="sk-test", base_url="https://mock.openai/v1")
        req = ChatCompletionRequest(
            model="gpt-4o",
            messages=[ChatMessage(role="user", content="Hi")],
            stream=True,
        )
        chunks = [c async for c in provider.chat_completion_stream(req)]

    assert len(chunks) == 2
    assert chunks[-1] == "data: [DONE]\n\n"

    def error_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="rate limited")

    async with httpx.AsyncClient(transport=httpx.MockTransport(error_handler)) as client:
        provider = OpenAIProvider(client, api_key="sk-test", base_url="https://mock.openai/v1")
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat_completion(req)
        assert exc_info.value.status_code == 429


async def test_ollama_chat_completion_and_stream_translation() -> None:
    """OllamaProvider should translate /api/chat JSON and NDJSON streams to OpenAI format."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        if body.get("stream"):
            ndjson = (
                json.dumps({"message": {"role": "assistant", "content": "Hel"}, "done": False})
                + "\n"
                + json.dumps({"message": {"role": "assistant", "content": "lo"}, "done": True})
                + "\n"
            )
            return httpx.Response(200, content=ndjson.encode())
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": "Pong"},
                "prompt_eval_count": 4,
                "eval_count": 1,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OllamaProvider(client, base_url="http://ollama.local")
        assert provider.supports_model("llama3.2")
        assert provider.supports_model("ollama/qwen2.5")
        assert not provider.supports_model("gpt-4o")

        req = ChatCompletionRequest(
            model="ollama/llama3.2",
            messages=[ChatMessage(role="user", content="Ping")],
        )
        res = await provider.chat_completion(req)
        assert res.choices[0].message.content == "Pong"
        assert res.usage is not None and res.usage.total_tokens == 5

        stream_req = req.model_copy(update={"stream": True})
        chunks = [c async for c in provider.chat_completion_stream(stream_req)]

    assert len(chunks) == 3
    first_chunk = json.loads(chunks[0].removeprefix("data: ").strip())
    assert first_chunk["object"] == "chat.completion.chunk"
    assert first_chunk["choices"][0]["delta"]["role"] == "assistant"
    assert first_chunk["choices"][0]["delta"]["content"] == "Hel"
    assert chunks[-1] == "data: [DONE]\n\n"


async def test_ollama_timeout_raises_504_provider_error() -> None:
    """Timeouts should map to ProviderError with status_code 504."""

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as client:
        provider = OllamaProvider(client, base_url="http://ollama.local")
        req = ChatCompletionRequest(
            model="llama3.2",
            messages=[ChatMessage(role="user", content="Hi")],
        )
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat_completion(req)
        assert exc_info.value.status_code == 504
        assert exc_info.value.code == "timeout"
