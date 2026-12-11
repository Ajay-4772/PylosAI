"""Google Gemini provider adapter."""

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

_GEMINI_PREFIXES = ("gemini-", "gemini/")


class GeminiProvider(BaseProvider):
    """Adapter for Google Gemini's generateContent API translated to OpenAI format."""

    name = "gemini"

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        api_key: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout: float = 60.0,
    ) -> None:
        super().__init__(client, timeout=timeout)
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    def supports_model(self, model: str) -> bool:
        """Return True for `gemini-*` or `gemini/` prefixed models."""
        return model.startswith(_GEMINI_PREFIXES)

    def _headers(self) -> dict[str, str]:
        return {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }

    @staticmethod
    def _normalize_model(model: str) -> str:
        return model.removeprefix("gemini/")

    def _build_payload(self, request: ChatCompletionRequest) -> dict[str, Any]:
        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []
        for msg in request.messages:
            text = msg.content if isinstance(msg.content, str) else ""
            if msg.role in ("system", "developer"):
                if text:
                    system_parts.append(text)
            else:
                role = "model" if msg.role == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": text}]})

        payload: dict[str, Any] = {"contents": contents}
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

        gen_config: dict[str, Any] = {}
        if request.temperature is not None:
            gen_config["temperature"] = request.temperature
        if request.top_p is not None:
            gen_config["topP"] = request.top_p
        if request.max_tokens is not None:
            gen_config["maxOutputTokens"] = request.max_tokens
        if request.stop is not None:
            gen_config["stopSequences"] = (
                [request.stop] if isinstance(request.stop, str) else request.stop
            )
        if gen_config:
            payload["generationConfig"] = gen_config
        return payload

    @staticmethod
    def _extract_text(candidate: dict[str, Any]) -> str:
        parts = candidate.get("content", {}).get("parts", [])
        return "".join(str(part.get("text", "")) for part in parts)

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
    ) -> ChatCompletionResponse:
        """Execute a non-streaming Gemini generateContent request."""
        model_id = self._normalize_model(request.model)
        payload = self._build_payload(request)
        try:
            response = await self._client.post(
                f"{self._base_url}/models/{model_id}:generateContent",
                headers=self._headers(),
                json=payload,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Gemini request timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Gemini connection error: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Gemini returned HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
            )

        data = response.json()
        candidates = data.get("candidates", [])
        text = self._extract_text(candidates[0]) if candidates else ""
        usage = data.get("usageMetadata", {})
        prompt_tokens = int(usage.get("promptTokenCount", 0))
        completion_tokens = int(usage.get("candidatesTokenCount", 0))
        total_tokens = int(usage.get("totalTokenCount", prompt_tokens + completion_tokens))

        return ChatCompletionResponse(
            id=f"chatcmpl-{uuid4().hex}",
            created=int(time.time()),
            model=request.model,
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatMessage(role="assistant", content=text),
                    finish_reason="stop",
                )
            ],
            usage=UsageInfo(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
            ),
        )

    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest,
    ) -> AsyncIterator[str]:
        """Stream Gemini SSE events and translate to OpenAI SSE chunks."""
        model_id = self._normalize_model(request.model)
        payload = self._build_payload(request)
        completion_id = f"chatcmpl-{uuid4().hex}"
        created = int(time.time())
        sent_role = False

        try:
            async with self._client.stream(
                "POST",
                f"{self._base_url}/models/{model_id}:streamGenerateContent",
                params={"alt": "sse"},
                headers=self._headers(),
                json=payload,
                timeout=self._timeout,
            ) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode(errors="replace")
                    raise ProviderError(
                        f"Gemini returned HTTP {response.status_code}: {body}",
                        status_code=response.status_code,
                    )
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line.removeprefix("data:").strip()
                    if not raw:
                        continue
                    event = json.loads(raw)
                    candidates = event.get("candidates", [])
                    if not candidates:
                        continue
                    text = self._extract_text(candidates[0])
                    finish = candidates[0].get("finishReason")
                    delta = DeltaMessage(
                        role="assistant" if not sent_role else None,
                        content=text if text else None,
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
                                finish_reason="stop" if finish else None,
                            )
                        ],
                    )
                    yield f"data: {chunk.model_dump_json(exclude_none=True)}\n\n"
            yield "data: [DONE]\n\n"
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Gemini stream timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Gemini stream connection error: {exc}") from exc

    async def list_models(self) -> list[ModelInfo]:
        """Fetch available Gemini models."""
        try:
            response = await self._client.get(
                f"{self._base_url}/models",
                headers=self._headers(),
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Gemini list_models failed: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Gemini returned HTTP {response.status_code}",
                status_code=response.status_code,
            )
        return [
            ModelInfo(id=str(item["name"]).removeprefix("models/"), owned_by="google")
            for item in response.json().get("models", [])
            if "name" in item
        ]

    async def health_check(self) -> bool:
        """Check whether Gemini models endpoint responds."""
        try:
            response = await self._client.get(
                f"{self._base_url}/models",
                headers=self._headers(),
                timeout=5.0,
            )
            return response.status_code == 200
        except httpx.HTTPError:
            return False
