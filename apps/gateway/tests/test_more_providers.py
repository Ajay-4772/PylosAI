"""Contract tests for Anthropic, Gemini, Groq, and Generic OpenAI-compatible adapters."""

import json

import httpx
import pytest

from pylosai.core.errors import ProviderError
from pylosai.providers.anthropic import AnthropicProvider
from pylosai.providers.gemini import GeminiProvider
from pylosai.providers.generic import GenericOpenAIProvider
from pylosai.providers.groq import GroqProvider
from pylosai.providers.schemas import ChatCompletionRequest, ChatMessage


async def test_anthropic_chat_and_stream_translation() -> None:
    """AnthropicProvider should translate /v1/messages JSON and SSE to OpenAI format."""
    captured_headers: dict[str, str] = {}
    captured_payload: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        body = json.loads(request.content.decode())
        captured_payload.update(body)
        if body.get("stream"):
            sse = (
                "event: content_block_delta\n"
                'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Hi"}}\n\n'
                "event: message_stop\n"
                'data: {"type":"message_stop"}\n\n'
            )
            return httpx.Response(200, content=sse.encode())
        return httpx.Response(
            200,
            json={
                "id": "msg_123",
                "content": [{"type": "text", "text": "Claude reply"}],
                "usage": {"input_tokens": 10, "output_tokens": 3},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AnthropicProvider(
            client, api_key="ant-key", base_url="https://mock.anthropic/v1"
        )
        assert provider.supports_model("claude-3-7-sonnet")
        assert provider.supports_model("anthropic/claude-4")
        assert not provider.supports_model("gpt-4o")

        req = ChatCompletionRequest(
            model="anthropic/claude-3-7-sonnet",
            messages=[
                ChatMessage(role="system", content="Be brief."),
                ChatMessage(role="user", content="Hello"),
            ],
        )
        res = await provider.chat_completion(req)

        assert captured_headers["x-api-key"] == "ant-key"
        assert captured_headers["anthropic-version"] == "2023-06-01"
        assert captured_payload["model"] == "claude-3-7-sonnet"
        assert captured_payload["system"] == "Be brief."
        assert res.choices[0].message.content == "Claude reply"
        assert res.usage is not None and res.usage.total_tokens == 13

        chunks = [
            c
            async for c in provider.chat_completion_stream(req.model_copy(update={"stream": True}))
        ]

    assert len(chunks) == 3
    first = json.loads(chunks[0].removeprefix("data: ").strip())
    assert first["choices"][0]["delta"]["role"] == "assistant"
    assert first["choices"][0]["delta"]["content"] == "Hi"
    assert chunks[-1] == "data: [DONE]\n\n"


async def test_gemini_chat_and_stream_translation() -> None:
    """GeminiProvider should translate generateContent JSON and SSE to OpenAI format."""
    captured_headers: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        if "streamGenerateContent" in str(request.url):
            chunk_2 = json.dumps(
                {"candidates": [{"content": {"parts": [{"text": "ini"}]}, "finishReason": "STOP"}]}
            )
            sse = (
                'data: {"candidates":[{"content":{"parts":[{"text":"Gem"}]}}]}\n\n'
                f"data: {chunk_2}\n\n"
            )
            return httpx.Response(200, content=sse.encode())
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "Gemini reply"}]}}],
                "usageMetadata": {
                    "promptTokenCount": 6,
                    "candidatesTokenCount": 2,
                    "totalTokenCount": 8,
                },
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = GeminiProvider(client, api_key="gem-key", base_url="https://mock.gemini/v1beta")
        assert provider.supports_model("gemini-2.5-flash")
        assert provider.supports_model("gemini/gemini-2.5-pro")
        assert not provider.supports_model("claude-3-7-sonnet")

        req = ChatCompletionRequest(
            model="gemini/gemini-2.5-flash",
            messages=[
                ChatMessage(role="system", content="System note"),
                ChatMessage(role="user", content="Hi"),
            ],
        )
        res = await provider.chat_completion(req)
        assert captured_headers["x-goog-api-key"] == "gem-key"
        assert res.choices[0].message.content == "Gemini reply"
        assert res.usage is not None and res.usage.total_tokens == 8

        chunks = [
            c
            async for c in provider.chat_completion_stream(req.model_copy(update={"stream": True}))
        ]

    assert len(chunks) == 3
    assert chunks[-1] == "data: [DONE]\n\n"


async def test_groq_and_generic_providers() -> None:
    """GroqProvider and GenericOpenAIProvider should forward OpenAI-compatible payloads."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-g1",
                "object": "chat.completion",
                "created": 1700000000,
                "model": body["model"],
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": f"From {body['model']}"},
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        groq = GroqProvider(client, api_key="gsk-test")
        assert groq.supports_model("groq/llama-3.3-70b-versatile")
        assert groq.supports_model("mixtral-8x7b-32768")

        groq_res = await groq.chat_completion(
            ChatCompletionRequest(
                model="groq/llama-3.3-70b-versatile",
                messages=[ChatMessage(role="user", content="Hi")],
            )
        )
        assert groq_res.choices[0].message.content == "From llama-3.3-70b-versatile"

        generic = GenericOpenAIProvider(client, base_url="http://vllm.local/v1")
        assert generic.supports_model("generic/my-model")
        gen_res = await generic.chat_completion(
            ChatCompletionRequest(
                model="generic/my-model",
                messages=[ChatMessage(role="user", content="Hi")],
            )
        )
        assert gen_res.choices[0].message.content == "From my-model"


async def test_anthropic_http_error_maps_to_provider_error() -> None:
    """Upstream 401 from Anthropic should raise ProviderError with status_code 401."""

    def err(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="invalid api key")

    async with httpx.AsyncClient(transport=httpx.MockTransport(err)) as client:
        provider = AnthropicProvider(client, api_key="bad-key")
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat_completion(
                ChatCompletionRequest(
                    model="claude-3-7-sonnet",
                    messages=[ChatMessage(role="user", content="Hi")],
                )
            )
        assert exc_info.value.status_code == 401
