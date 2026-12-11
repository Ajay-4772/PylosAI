"""Generic OpenAI-compatible provider adapter (vLLM, LM Studio, Together, etc.)."""

from collections.abc import AsyncIterator

import httpx

from pylosai.core.errors import ProviderError
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ModelInfo,
)


class GenericOpenAIProvider(BaseProvider):
    """Adapter for any server exposing OpenAI-compatible /v1 endpoints."""

    name = "generic"

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        base_url: str,
        api_key: str | None = None,
        model_prefixes: tuple[str, ...] = ("generic/",),
        provider_name: str = "generic",
        timeout: float = 60.0,
    ) -> None:
        super().__init__(client, timeout=timeout)
        self.name = provider_name
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model_prefixes = model_prefixes

    def supports_model(self, model: str) -> bool:
        """Return True if the model matches any configured prefix."""
        return model.startswith(self._model_prefixes)

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _normalize_model(self, model: str) -> str:
        prefix = f"{self.name}/"
        return model.removeprefix(prefix)

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
    ) -> ChatCompletionResponse:
        """Execute a non-streaming OpenAI-compatible chat completion."""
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
                f"{self.name} request timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} connection error: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"{self.name} returned HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
            )
        return ChatCompletionResponse.model_validate(response.json())

    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest,
    ) -> AsyncIterator[str]:
        """Stream OpenAI-compatible SSE chunks verbatim."""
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
                        f"{self.name} returned HTTP {response.status_code}: {body}",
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
                f"{self.name} stream timed out.", status_code=504, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} stream connection error: {exc}") from exc

    async def list_models(self) -> list[ModelInfo]:
        """Fetch available models from /models."""
        try:
            response = await self._client.get(
                f"{self._base_url}/models",
                headers=self._headers(),
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} list_models failed: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"{self.name} returned HTTP {response.status_code}",
                status_code=response.status_code,
            )
        raw_models = response.json().get("data", [])
        return [ModelInfo.model_validate(item) for item in raw_models]

    async def health_check(self) -> bool:
        """Check whether the upstream /models endpoint responds."""
        try:
            response = await self._client.get(
                f"{self._base_url}/models",
                headers=self._headers(),
                timeout=5.0,
            )
            return response.status_code == 200
        except httpx.HTTPError:
            return False
