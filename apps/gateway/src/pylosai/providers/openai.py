"""OpenAI provider adapter."""

from collections.abc import AsyncIterator

import httpx

from pylosai.core.errors import ProviderError
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    EmbeddingRequest,
    EmbeddingResponse,
    ModelInfo,
)

_OPENAI_PREFIXES = ("gpt-", "o1", "o3", "o4", "chatgpt-", "openai/")


class OpenAIProvider(BaseProvider):
    """Adapter for OpenAI's Chat Completions and Models APIs."""

    name = "openai"

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        timeout: float = 60.0,
    ) -> None:
        super().__init__(client, timeout=timeout)
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    def supports_model(self, model: str) -> bool:
        """Return True for OpenAI model IDs or explicit `openai/` prefix."""
        return model.startswith(_OPENAI_PREFIXES)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    @staticmethod
    def _normalize_model(model: str) -> str:
        return model.removeprefix("openai/")

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
    ) -> ChatCompletionResponse:
        """Execute a non-streaming OpenAI chat completion."""
        payload = request.model_dump(exclude_none=True)
        payload["model"] = self._normalize_model(request.model)
        payload["stream"] = False
        try:
            response = await self._client.post(
                f"{self._base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "OpenAI request timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"OpenAI connection error: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"OpenAI returned HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
            )
        return ChatCompletionResponse.model_validate(response.json())

    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest,
    ) -> AsyncIterator[str]:
        """Stream OpenAI SSE chunks verbatim."""
        payload = request.model_dump(exclude_none=True)
        payload["model"] = self._normalize_model(request.model)
        payload["stream"] = True

        try:
            async with self._client.stream(
                "POST",
                f"{self._base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
                timeout=self._timeout,
            ) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode(errors="replace")
                    raise ProviderError(
                        f"OpenAI returned HTTP {response.status_code}: {body}",
                        status_code=response.status_code,
                    )
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    if line.startswith("data:"):
                        yield f"{line}\n\n"
                        if line.strip() == "data: [DONE]":
                            return
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "OpenAI stream timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"OpenAI stream connection error: {exc}") from exc

    async def list_models(self) -> list[ModelInfo]:
        """Fetch available models from OpenAI."""
        try:
            response = await self._client.get(
                f"{self._base_url}/models",
                headers=self._headers(),
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"OpenAI list_models failed: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"OpenAI returned HTTP {response.status_code}",
                status_code=response.status_code,
            )
        raw_models = response.json().get("data", [])
        return [ModelInfo.model_validate(item) for item in raw_models]

    async def health_check(self) -> bool:
        """Check whether OpenAI API responds to /models."""
        try:
            response = await self._client.get(
                f"{self._base_url}/models",
                headers=self._headers(),
                timeout=5.0,
            )
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def create_embeddings(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Call OpenAI /embeddings endpoint."""
        payload = request.model_dump(exclude_none=True)
        payload["model"] = self._normalize_model(request.model)
        try:
            response = await self._client.post(
                f"{self._base_url}/embeddings",
                headers=self._headers(),
                json=payload,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "OpenAI embeddings timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"OpenAI embeddings error: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"OpenAI returned HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
            )
        return EmbeddingResponse.model_validate(response.json())
