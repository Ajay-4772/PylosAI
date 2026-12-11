"""Typed sync and async Python clients for the PylosAI Gateway."""

import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
from pydantic import BaseModel, Field


class PylosAISDKError(Exception):
    """Raised when PylosAI returns an HTTP error."""

    def __init__(self, message: str, *, status_code: int, request_id: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.request_id = request_id


class ChatCompletionResult(BaseModel):
    """Typed chat completion response enriched with gateway trace/cache headers."""

    id: str
    model: str
    choices: list[dict[str, Any]]
    usage: dict[str, int] = Field(default_factory=dict)
    request_id: str | None = None
    cache_status: str | None = None

    @property
    def content(self) -> str:
        """Return the first choice's assistant message content."""
        if not self.choices:
            return ""
        return str(self.choices[0].get("message", {}).get("content", ""))


class _SyncCompletions:
    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def create(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        stream: bool = False,
        **kwargs: Any,
    ) -> ChatCompletionResult | Iterator[dict[str, Any]]:
        """Create a chat completion (blocking or SSE streaming)."""
        payload = {"model": model, "messages": messages, "stream": stream, **kwargs}
        if not stream:
            res = self._client.post("/v1/chat/completions", json=payload)
            if res.status_code >= 400:
                raise PylosAISDKError(
                    res.text,
                    status_code=res.status_code,
                    request_id=res.headers.get("X-Request-ID"),
                )
            data = res.json()
            return ChatCompletionResult(
                id=data["id"],
                model=data["model"],
                choices=data["choices"],
                usage=data.get("usage") or {},
                request_id=res.headers.get("X-Request-ID"),
                cache_status=res.headers.get("X-Cache"),
            )

        def _iter() -> Iterator[dict[str, Any]]:
            with self._client.stream("POST", "/v1/chat/completions", json=payload) as res:
                if res.status_code >= 400:
                    raise PylosAISDKError(
                        res.read().decode(errors="replace"),
                        status_code=res.status_code,
                        request_id=res.headers.get("X-Request-ID"),
                    )
                for line in res.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line.removeprefix("data:").strip()
                    if raw == "[DONE]":
                        return
                    yield json.loads(raw)

        return _iter()


class _AsyncCompletions:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def create(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        stream: bool = False,
        **kwargs: Any,
    ) -> ChatCompletionResult | AsyncIterator[dict[str, Any]]:
        """Create an async chat completion (non-streaming or SSE streaming)."""
        payload = {"model": model, "messages": messages, "stream": stream, **kwargs}
        if not stream:
            res = await self._client.post("/v1/chat/completions", json=payload)
            if res.status_code >= 400:
                raise PylosAISDKError(
                    res.text,
                    status_code=res.status_code,
                    request_id=res.headers.get("X-Request-ID"),
                )
            data = res.json()
            return ChatCompletionResult(
                id=data["id"],
                model=data["model"],
                choices=data["choices"],
                usage=data.get("usage") or {},
                request_id=res.headers.get("X-Request-ID"),
                cache_status=res.headers.get("X-Cache"),
            )

        async def _aiter() -> AsyncIterator[dict[str, Any]]:
            async with self._client.stream("POST", "/v1/chat/completions", json=payload) as res:
                if res.status_code >= 400:
                    raise PylosAISDKError(
                        (await res.aread()).decode(errors="replace"),
                        status_code=res.status_code,
                        request_id=res.headers.get("X-Request-ID"),
                    )
                async for line in res.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line.removeprefix("data:").strip()
                    if raw == "[DONE]":
                        return
                    yield json.loads(raw)

        return _aiter()


class _SyncChatNamespace:
    def __init__(self, client: httpx.Client) -> None:
        self.completions = _SyncCompletions(client)


class _AsyncChatNamespace:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.completions = _AsyncCompletions(client)


class PylosAIClient:
    """Synchronous PylosAI client."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "http://localhost:8000",
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            transport=transport,
        )
        self.chat = _SyncChatNamespace(self._client)

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()


class AsyncPylosAIClient:
    """Asynchronous PylosAI client."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "http://localhost:8000",
        timeout: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            transport=transport,
        )
        self.chat = _AsyncChatNamespace(self._client)

    async def aclose(self) -> None:
        """Close the underlying async HTTP client."""
        await self._client.aclose()
