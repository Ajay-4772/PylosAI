"""Chaos tests for ModelRouter, CircuitBreaker, retries, weighted balancing, and streaming."""

from collections.abc import AsyncIterator

import httpx
import pytest

from pylosai.core.circuit_breaker import CircuitBreaker, CircuitState
from pylosai.core.errors import ProviderError
from pylosai.core.router import ModelRouter, RouteTarget
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import (
    ChatChoice,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    ModelInfo,
)


class _FakeProvider(BaseProvider):
    """Programmable fake provider for deterministic chaos testing."""

    def __init__(
        self,
        name: str,
        prefix: str,
        *,
        fail_times: int = 0,
        fail_status: int = 503,
        mid_stream_fail: bool = False,
    ) -> None:
        super().__init__(httpx.AsyncClient())
        self.name = name
        self._prefix = prefix
        self._fail_times = fail_times
        self._fail_status = fail_status
        self._mid_stream_fail = mid_stream_fail
        self.calls = 0

    def supports_model(self, model: str) -> bool:
        return model.startswith(self._prefix)

    async def chat_completion(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        self.calls += 1
        if self.calls <= self._fail_times:
            raise ProviderError(f"{self.name} failed", status_code=self._fail_status)
        return ChatCompletionResponse(
            id=f"cmpl-{self.name}",
            created=1700000000,
            model=request.model,
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatMessage(
                        role="assistant", content=f"ok:{self.name}:{request.model}"
                    ),
                )
            ],
        )

    async def chat_completion_stream(self, request: ChatCompletionRequest) -> AsyncIterator[str]:
        self.calls += 1
        if self.calls <= self._fail_times:
            raise ProviderError(f"{self.name} pre-stream fail", status_code=self._fail_status)
        yield f'data: {{"chunk":"1:{self.name}:{request.model}"}}\n\n'
        if self._mid_stream_fail:
            raise ProviderError("connection dropped mid-stream", status_code=502)
        yield "data: [DONE]\n\n"

    async def list_models(self) -> list[ModelInfo]:
        return []

    async def health_check(self) -> bool:
        return self._fail_times == 0


async def _noop_sleep(_seconds: float) -> None:
    return None


def _req(model: str, *, stream: bool = False) -> ChatCompletionRequest:
    return ChatCompletionRequest(
        model=model,
        messages=[ChatMessage(role="user", content="hello")],
        stream=stream,
    )


async def test_alias_fallback_when_primary_is_down() -> None:
    """Router should retry primary and fall back to secondary when primary stays down."""
    primary = _FakeProvider("openai", "gpt-", fail_times=99, fail_status=503)
    secondary = _FakeProvider("anthropic", "claude-", fail_times=0)
    router = ModelRouter(
        [primary, secondary],
        aliases={"smart": [RouteTarget("gpt-4.1", 10.0), RouteTarget("claude-3-7", 1.0)]},
        max_retries=1,
        sleep_fn=_noop_sleep,
    )
    # Force deterministic alias order for fallback test
    router._aliases["smart"] = [RouteTarget("gpt-4.1", 1000.0), RouteTarget("claude-3-7", 0.001)]

    res = await router.chat_completion(_req("smart"))
    assert res.choices[0].message.content == "ok:anthropic:claude-3-7"
    assert primary.calls == 2  # 1 initial + 1 retry
    assert secondary.calls == 1


async def test_retry_recovers_from_transient_429() -> None:
    """Router should retry 429 and succeed without hitting fallback."""
    primary = _FakeProvider("openai", "gpt-", fail_times=2, fail_status=429)
    router = ModelRouter([primary], max_retries=2, sleep_fn=_noop_sleep)

    res = await router.chat_completion(_req("gpt-4o"))
    assert res.choices[0].message.content == "ok:openai:gpt-4o"
    assert primary.calls == 3


async def test_non_retryable_401_does_not_retry() -> None:
    """Client/auth errors like 401 should not be retried."""
    primary = _FakeProvider("openai", "gpt-", fail_times=5, fail_status=401)
    router = ModelRouter([primary], max_retries=3, sleep_fn=_noop_sleep)

    with pytest.raises(ProviderError) as exc_info:
        await router.chat_completion(_req("gpt-4o"))
    assert exc_info.value.status_code == 401
    assert primary.calls == 1


async def test_circuit_breaker_opens_short_circuits_and_recovers() -> None:
    """CircuitBreaker should open after threshold, skip calls, then half-open after cooldown."""
    now = 100.0
    cb = CircuitBreaker(failure_threshold=2, recovery_timeout_seconds=10.0, clock=lambda: now)
    flaky = _FakeProvider("openai", "gpt-", fail_times=2, fail_status=503)
    router = ModelRouter([flaky], circuit_breaker=cb, max_retries=0, sleep_fn=_noop_sleep)

    for _ in range(2):
        with pytest.raises(ProviderError):
            await router.chat_completion(_req("gpt-4o"))

    assert cb.state_of("openai") is CircuitState.OPEN
    # Next call should short-circuit with 503 circuit_open without calling provider
    with pytest.raises(ProviderError) as exc_info:
        await router.chat_completion(_req("gpt-4o"))
    assert exc_info.value.code == "circuit_open"
    assert flaky.calls == 2

    # Advance clock past recovery timeout -> HALF_OPEN -> succeeds -> CLOSED
    now = 115.0
    assert cb.state_of("openai") is CircuitState.HALF_OPEN
    res = await router.chat_completion(_req("gpt-4o"))
    assert res.choices[0].message.content == "ok:openai:gpt-4o"
    assert cb.state_of("openai") is CircuitState.CLOSED


async def test_weighted_load_balancing_favors_higher_weight() -> None:
    """Weighted selection should send most traffic to the higher-weight target."""
    p_heavy = _FakeProvider("openai", "gpt-")
    p_light = _FakeProvider("anthropic", "claude-")
    router = ModelRouter(
        [p_heavy, p_light],
        aliases={"balanced": [RouteTarget("gpt-4o", 9.0), RouteTarget("claude-3-7", 1.0)]},
    )

    for _ in range(50):
        await router.chat_completion(_req("balanced"))

    assert p_heavy.calls > p_light.calls
    assert p_heavy.calls + p_light.calls == 50


async def test_streaming_pre_stream_fallback_and_mid_stream_error() -> None:
    """Pre-stream failures should fall back; mid-stream failures should emit SSE error."""
    broken = _FakeProvider("openai", "gpt-", fail_times=1, fail_status=503)
    healthy = _FakeProvider("anthropic", "claude-", fail_times=0)
    router = ModelRouter(
        [broken, healthy],
        aliases={"stream-alias": [RouteTarget("gpt-4o", 1000.0), RouteTarget("claude-3-7", 0.001)]},
    )

    chunks = [c async for c in router.chat_completion_stream(_req("stream-alias", stream=True))]
    assert "anthropic" in chunks[0]
    assert chunks[-1] == "data: [DONE]\n\n"

    mid_fail = _FakeProvider("ollama", "llama", mid_stream_fail=True)
    router2 = ModelRouter([mid_fail])
    err_chunks = [c async for c in router2.chat_completion_stream(_req("llama3.2", stream=True))]
    assert "ollama" in err_chunks[0]
    assert "connection dropped mid-stream" in err_chunks[1]
    assert err_chunks[-1] == "data: [DONE]\n\n"
