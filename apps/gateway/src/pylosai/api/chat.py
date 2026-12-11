"""OpenAI-compatible /v1/chat/completions endpoint."""

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from pylosai.core.errors import ModelNotFoundError, ProviderError
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import ChatCompletionRequest, ChatCompletionResponse

router = APIRouter(prefix="/v1", tags=["chat"])


def _resolve_provider(providers: list[BaseProvider], model: str) -> BaseProvider:
    for provider in providers:
        if provider.supports_model(model):
            return provider
    raise ModelNotFoundError(model)


async def _safe_sse_stream(
    provider: BaseProvider,
    payload: ChatCompletionRequest,
) -> AsyncIterator[str]:
    """Wrap provider stream so mid-stream errors emit a structured SSE error event."""
    try:
        async for chunk in provider.chat_completion_stream(payload):
            yield chunk
    except ProviderError as exc:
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


@router.post("/chat/completions", response_model=None)
async def chat_completions(
    request: Request,
    payload: ChatCompletionRequest,
) -> ChatCompletionResponse | StreamingResponse:
    """Handle non-streaming and streaming SSE chat completions."""
    providers: list[BaseProvider] = getattr(request.app.state, "providers", [])
    provider = _resolve_provider(providers, payload.model)

    if payload.stream:
        return StreamingResponse(
            _safe_sse_stream(provider, payload),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return await provider.chat_completion(payload)
