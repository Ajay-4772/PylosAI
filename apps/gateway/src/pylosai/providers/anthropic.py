"""Anthropic Messages API provider adapter."""

import json
import time
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import httpx

from pylosai.core.errors import ProviderError
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import (
    ChatChoice,
    ChatChunkChoice,
    ChatCompletionChunk,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    DeltaMessage,
    ModelInfo,
    UsageInfo,
)

_ANTHROPIC_PREFIXES = ("claude-", "anthropic/")
_ANTHROPIC_VERSION = "2023-06-01"


class AnthropicProvider(BaseProvider):
    """Adapter for Anthropic's /v1/messages API translated to OpenAI format."""

    name = "anthropic"

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        api_key: str,
        base_url: str = "https://api.anthropic.com/v1",
        timeout: float = 60.0,
    ) -> None:
        super().__init__(client, timeout=timeout)
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    def supports_model(self, model: str) -> bool:
        """Return True for `claude-*` or `anthropic/` prefixed models."""
        return model.startswith(_ANTHROPIC_PREFIXES)

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self._api_key,
            "anthropic-version": _ANTHROPIC_VERSION,
            "Content-Type": "application/json",
        }

    @staticmethod
    def _normalize_model(model: str) -> str:
        return model.removeprefix("anthropic/")

    def _build_payload(self, request: ChatCompletionRequest, *, stream: bool) -> dict[str, Any]:
        system_parts: list[str] = []
        messages: list[dict[str, Any]] = []
        for msg in request.messages:
            text = msg.content if isinstance(msg.content, str) else ""
            if msg.role in ("system", "developer"):
                if text:
                    system_parts.append(text)
            else:
                role = "assistant" if msg.role == "assistant" else "user"
                messages.append({"role": role, "content": msg.content or ""})

        payload: dict[str, Any] = {
            "model": self._normalize_model(request.model),
            "messages": messages,
            "max_tokens": request.max_tokens or 4096,
            "stream": stream,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.top_p is not None:
            payload["top_p"] = request.top_p
        if request.stop is not None:
            payload["stop_sequences"] = (
                [request.stop] if isinstance(request.stop, str) else request.stop
            )
        return payload

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
    ) -> ChatCompletionResponse:
        """Execute a non-streaming Anthropic messages request."""
        payload = self._build_payload(request, stream=False)
        try:
            response = await self._client.post(
                f"{self._base_url}/messages",
                headers=self._headers(),
                json=payload,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Anthropic request timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Anthropic connection error: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Anthropic returned HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
            )

        data = response.json()
        text_blocks = [
            block.get("text", "")
            for block in data.get("content", [])
            if block.get("type") == "text"
        ]
        usage = data.get("usage", {})
        input_tokens = int(usage.get("input_tokens", 0))
        output_tokens = int(usage.get("output_tokens", 0))
        return ChatCompletionResponse(
            id=str(data.get("id", f"chatcmpl-{uuid4().hex}")),
            created=int(time.time()),
            model=request.model,
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatMessage(role="assistant", content="".join(text_blocks)),
                    finish_reason="stop",
                )
            ],
            usage=UsageInfo(
                prompt_tokens=input_tokens,
                completion_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
            ),
        )

    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest,
    ) -> AsyncIterator[str]:
        """Stream Anthropic SSE events and translate to OpenAI SSE chunks."""
        payload = self._build_payload(request, stream=True)
        completion_id = f"chatcmpl-{uuid4().hex}"
        created = int(time.time())
        sent_role = False

        try:
            async with self._client.stream(
                "POST",
                f"{self._base_url}/messages",
                headers=self._headers(),
                json=payload,
                timeout=self._timeout,
            ) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode(errors="replace")
                    raise ProviderError(
                        f"Anthropic returned HTTP {response.status_code}: {body}",
                        status_code=response.status_code,
                    )
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line.removeprefix("data:").strip()
                    if not raw:
                        continue
                    event = json.loads(raw)
                    event_type = event.get("type")
                    if event_type == "content_block_delta":
                        text = event.get("delta", {}).get("text", "")
                        if not text:
                            continue
                        delta = DeltaMessage(
                            role="assistant" if not sent_role else None,
                            content=text,
                        )
                        sent_role = True
                        chunk = ChatCompletionChunk(
                            id=completion_id,
                            created=created,
                            model=request.model,
                            choices=[ChatChunkChoice(index=0, delta=delta)],
                        )
                        yield f"data: {chunk.model_dump_json(exclude_none=True)}\n\n"
                    elif event_type == "message_stop":
                        stop_chunk = ChatCompletionChunk(
                            id=completion_id,
                            created=created,
                            model=request.model,
                            choices=[
                                ChatChunkChoice(
                                    index=0,
                                    delta=DeltaMessage(),
                                    finish_reason="stop",
                                )
                            ],
                        )
                        yield f"data: {stop_chunk.model_dump_json(exclude_none=True)}\n\n"
                        yield "data: [DONE]\n\n"
                        return
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Anthropic stream timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Anthropic stream connection error: {exc}") from exc

    async def list_models(self) -> list[ModelInfo]:
        """Fetch available models from Anthropic /v1/models."""
        try:
            response = await self._client.get(
                f"{self._base_url}/models",
                headers=self._headers(),
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Anthropic list_models failed: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Anthropic returned HTTP {response.status_code}",
                status_code=response.status_code,
            )
        return [
            ModelInfo(id=str(item["id"]), owned_by="anthropic")
            for item in response.json().get("data", [])
            if "id" in item
        ]

    async def health_check(self) -> bool:
        """Check whether Anthropic /v1/models responds."""
        try:
            response = await self._client.get(
                f"{self._base_url}/models",
                headers=self._headers(),
                timeout=5.0,
            )
            return response.status_code == 200
        except httpx.HTTPError:
            return False
