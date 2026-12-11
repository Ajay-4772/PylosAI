"""Ollama local LLM provider adapter."""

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
    EmbeddingData,
    EmbeddingRequest,
    EmbeddingResponse,
    ModelInfo,
    UsageInfo,
)

_OLLAMA_PREFIXES = ("ollama/", "llama", "qwen", "mistral", "gemma", "phi", "deepseek", "codellama")


class OllamaProvider(BaseProvider):
    """Adapter for local Ollama (/api/chat and /api/tags) translated to OpenAI format."""

    name = "ollama"

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        base_url: str = "http://localhost:11434",
        timeout: float = 60.0,
    ) -> None:
        super().__init__(client, timeout=timeout)
        self._base_url = base_url.rstrip("/")

    def supports_model(self, model: str) -> bool:
        """Return True for `ollama/` prefixed models or common local model families."""
        return model.startswith(_OLLAMA_PREFIXES)

    @staticmethod
    def _normalize_model(model: str) -> str:
        return model.removeprefix("ollama/")

    def _build_payload(self, request: ChatCompletionRequest, *, stream: bool) -> dict[str, Any]:
        options: dict[str, Any] = {}
        if request.temperature is not None:
            options["temperature"] = request.temperature
        if request.top_p is not None:
            options["top_p"] = request.top_p
        if request.max_tokens is not None:
            options["num_predict"] = request.max_tokens
        if request.stop is not None:
            options["stop"] = [request.stop] if isinstance(request.stop, str) else request.stop

        payload: dict[str, Any] = {
            "model": self._normalize_model(request.model),
            "messages": [m.model_dump(exclude_none=True) for m in request.messages],
            "stream": stream,
        }
        if options:
            payload["options"] = options
        if request.response_format and request.response_format.get("type") == "json_object":
            payload["format"] = "json"
        if request.tools:
            payload["tools"] = request.tools
        return payload

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
    ) -> ChatCompletionResponse:
        """Execute a non-streaming Ollama chat request and return OpenAI format."""
        payload = self._build_payload(request, stream=False)
        try:
            response = await self._client.post(
                f"{self._base_url}/api/chat",
                json=payload,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Ollama request timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama connection error: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Ollama returned HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
            )

        data = response.json()
        msg_data = data.get("message", {})
        prompt_tokens = int(data.get("prompt_eval_count", 0))
        completion_tokens = int(data.get("eval_count", 0))
        return ChatCompletionResponse(
            id=f"chatcmpl-{uuid4().hex}",
            created=int(time.time()),
            model=request.model,
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatMessage(
                        role="assistant",
                        content=msg_data.get("content", ""),
                        tool_calls=msg_data.get("tool_calls"),
                    ),
                    finish_reason="stop",
                )
            ],
            usage=UsageInfo(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
        )

    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest,
    ) -> AsyncIterator[str]:
        """Stream Ollama NDJSON lines and translate each into OpenAI SSE chunks."""
        payload = self._build_payload(request, stream=True)
        completion_id = f"chatcmpl-{uuid4().hex}"
        created = int(time.time())
        sent_role = False

        try:
            async with self._client.stream(
                "POST",
                f"{self._base_url}/api/chat",
                json=payload,
                timeout=self._timeout,
            ) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode(errors="replace")
                    raise ProviderError(
                        f"Ollama returned HTTP {response.status_code}: {body}",
                        status_code=response.status_code,
                    )
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    done = bool(event.get("done", False))
                    content = event.get("message", {}).get("content", "")
                    delta = DeltaMessage(
                        role="assistant" if not sent_role else None,
                        content=content if content else None,
                    )
                    sent_role = True
                    chunk = ChatCompletionChunk(
                        id=completion_id,
                        created=created,
                        model=request.model,
                        choices=[
                            ChatChunkChoice(
                                index=0,
                                delta=delta,
                                finish_reason="stop" if done else None,
                            )
                        ],
                    )
                    yield f"data: {chunk.model_dump_json(exclude_none=True)}\n\n"
                    if done:
                        yield "data: [DONE]\n\n"
                        return
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Ollama stream timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama stream connection error: {exc}") from exc

    async def list_models(self) -> list[ModelInfo]:
        """Fetch locally pulled models from Ollama /api/tags."""
        try:
            response = await self._client.get(
                f"{self._base_url}/api/tags",
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama list_models failed: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Ollama returned HTTP {response.status_code}",
                status_code=response.status_code,
            )
        models = response.json().get("models", [])
        return [
            ModelInfo(id=str(item["name"]), owned_by="ollama") for item in models if "name" in item
        ]

    async def health_check(self) -> bool:
        """Check whether local Ollama server responds to /api/tags."""
        try:
            response = await self._client.get(f"{self._base_url}/api/tags", timeout=3.0)
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def create_embeddings(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Call Ollama /api/embed and translate to OpenAI EmbeddingResponse."""
        inputs = [request.input] if isinstance(request.input, str) else request.input
        try:
            response = await self._client.post(
                f"{self._base_url}/api/embed",
                json={"model": self._normalize_model(request.model), "input": inputs},
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Ollama embeddings timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama embeddings error: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Ollama returned HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
            )
        vectors: list[list[float]] = response.json().get("embeddings", [])
        return EmbeddingResponse(
            data=[EmbeddingData(index=i, embedding=vec) for i, vec in enumerate(vectors)],
            model=request.model,
        )
