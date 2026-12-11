"""Model router with aliases, weighted load balancing, retries, and fallback chains."""

import asyncio
import json
import random
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

from pylosai.core.circuit_breaker import CircuitBreaker
from pylosai.core.errors import ModelNotFoundError, ProviderError
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import ChatCompletionRequest, ChatCompletionResponse

_RETRYABLE_STATUS_CODES = frozenset({429, 502, 503, 504})


@dataclass(frozen=True, slots=True)
class RouteTarget:
    """A candidate model target with a load-balancing weight."""

    model: str
    weight: float = 1.0


def _weighted_order(targets: list[RouteTarget]) -> list[RouteTarget]:
    """Order targets using weighted random selection without replacement."""
    remaining = list(targets)
    ordered: list[RouteTarget] = []
    while remaining:
        weights = [max(t.weight, 0.001) for t in remaining]
        chosen = random.choices(remaining, weights=weights, k=1)[0]
        ordered.append(chosen)
        remaining.remove(chosen)
    return ordered


class ModelRouter:
    """Routes chat requests across providers with retries, circuit breaking, and fallbacks."""

    def __init__(
        self,
        providers: list[BaseProvider],
        *,
        aliases: dict[str, list[RouteTarget]] | None = None,
        circuit_breaker: CircuitBreaker | None = None,
        max_retries: int = 2,
        base_backoff_seconds: float = 0.25,
        max_backoff_seconds: float = 4.0,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._providers = providers
        self._aliases = aliases or {}
        self._circuit_breaker = circuit_breaker or CircuitBreaker()
        self._max_retries = max_retries
        self._base_backoff = base_backoff_seconds
        self._max_backoff = max_backoff_seconds
        self._sleep = sleep_fn

    def _find_provider(self, model: str) -> BaseProvider | None:
        for provider in self._providers:
            if provider.supports_model(model):
                return provider
        return None

    def _resolve_chain(self, requested_model: str) -> list[tuple[BaseProvider, str]]:
        """Resolve a model or alias into an ordered list of (provider, concrete_model)."""
        if requested_model in self._aliases:
            targets = _weighted_order(self._aliases[requested_model])
            candidate_models = [t.model for t in targets]
        else:
            candidate_models = [requested_model]

        chain: list[tuple[BaseProvider, str]] = []
        for model in candidate_models:
            provider = self._find_provider(model)
            if provider is not None:
                chain.append((provider, model))

        if not chain:
            raise ModelNotFoundError(requested_model)
        return chain

    def _backoff_delay(self, attempt: int) -> float:
        ceiling = min(self._max_backoff, self._base_backoff * (2**attempt))
        return random.uniform(0.0, ceiling)

    @staticmethod
    def _is_retryable(exc: ProviderError) -> bool:
        return exc.status_code in _RETRYABLE_STATUS_CODES

    async def chat_completion(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        """Execute a non-streaming completion with retries, circuit breaking, and fallback."""
        chain = self._resolve_chain(request.model)
        last_error: ProviderError | None = None

        for provider, target_model in chain:
            if not self._circuit_breaker.allow_request(provider.name):
                continue

            routed_req = request.model_copy(update={"model": target_model})
            for attempt in range(self._max_retries + 1):
                try:
                    response = await provider.chat_completion(routed_req)
                    self._circuit_breaker.record_success(provider.name)
                    return response
                except ProviderError as exc:
                    last_error = exc
                    self._circuit_breaker.record_failure(provider.name)
                    if not self._is_retryable(exc) or attempt >= self._max_retries:
                        break
                    await self._sleep(self._backoff_delay(attempt))

        if last_error is not None:
            raise last_error
        raise ProviderError(
            "All candidate providers are currently unavailable (circuit open).",
            status_code=503,
            code="circuit_open",
        )

    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest,
    ) -> AsyncIterator[str]:
        """Stream SSE chunks with pre-stream fallback and safe mid-stream error handling."""
        chain = self._resolve_chain(request.model)
        last_error: ProviderError | None = None

        for provider, target_model in chain:
            if not self._circuit_breaker.allow_request(provider.name):
                continue

            routed_req = request.model_copy(update={"model": target_model})
            stream = provider.chat_completion_stream(routed_req)
            started = False
            try:
                first_chunk = await anext(stream)
                started = True
                yield first_chunk
                async for chunk in stream:
                    yield chunk
                self._circuit_breaker.record_success(provider.name)
                return
            except StopAsyncIteration:
                self._circuit_breaker.record_success(provider.name)
                return
            except ProviderError as exc:
                self._circuit_breaker.record_failure(provider.name)
                if not started:
                    last_error = exc
                    continue
                err_payload = json.dumps(
                    {
                        "error": {
                            "message": exc.message,
                            "type": exc.error_type,
                            "code": exc.code,
                        }
                    }
                )
                yield f"data: {err_payload}\n\n"
                yield "data: [DONE]\n\n"
                return

        if last_error is not None:
            err_payload = json.dumps(
                {
                    "error": {
                        "message": last_error.message,
                        "type": last_error.error_type,
                        "code": last_error.code,
                    }
                }
            )
            yield f"data: {err_payload}\n\n"
            yield "data: [DONE]\n\n"
            return

        err_payload = json.dumps(
            {
                "error": {
                    "message": "All candidate providers are currently unavailable (circuit open).",
                    "type": "upstream_error",
                    "code": "circuit_open",
                }
            }
        )
        yield f"data: {err_payload}\n\n"
        yield "data: [DONE]\n\n"
