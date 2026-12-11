"""Abstract base class for all upstream LLM provider adapters."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

import httpx

from pylosai.core.errors import ProviderError
from pylosai.providers.schemas import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    EmbeddingRequest,
    EmbeddingResponse,
    ModelInfo,
)


class BaseProvider(ABC):
    """Contract that every LLM provider adapter must implement."""

    name: str

    def __init__(self, client: httpx.AsyncClient, *, timeout: float = 60.0) -> None:
        self._client = client
        self._timeout = timeout

    @abstractmethod
    def supports_model(self, model: str) -> bool:
        """Return True if this provider can handle the given model identifier."""

    @abstractmethod
    async def chat_completion(
        self,
        request: ChatCompletionRequest,
    ) -> ChatCompletionResponse:
        """Execute a non-streaming chat completion request."""

    @abstractmethod
    def chat_completion_stream(
        self,
        request: ChatCompletionRequest,
    ) -> AsyncIterator[str]:
        """Yield OpenAI-formatted SSE lines (`data: {...}\\n\\n`, ending with `[DONE]`)."""

    @abstractmethod
    async def list_models(self) -> list[ModelInfo]:
        """Return available models from this provider."""

    @abstractmethod
    async def health_check(self) -> bool:
        """Return True if the provider is reachable and configured."""

    async def create_embeddings(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Generate embeddings; providers without an embeddings API raise 501."""
        raise ProviderError(
            f"Provider '{self.name}' does not support /v1/embeddings.",
            status_code=501,
            code="not_implemented",
        )
