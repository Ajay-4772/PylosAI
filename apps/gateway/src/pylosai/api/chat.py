"""OpenAI-compatible /v1/chat/completions endpoint."""

import uuid

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse

from pylosai.core.cache import ResponseCache
from pylosai.core.router import ModelRouter
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import ChatCompletionRequest, ChatCompletionResponse

router = APIRouter(prefix="/v1", tags=["chat"])

_DEFAULT_PUBLIC_ORG = uuid.UUID("00000000-0000-0000-0000-000000000000")


def _get_router(request: Request) -> ModelRouter:
    configured: ModelRouter | None = getattr(request.app.state, "router", None)
    if configured is not None:
        return configured
    providers: list[BaseProvider] = getattr(request.app.state, "providers", [])
    return ModelRouter(providers)


@router.post("/chat/completions", response_model=None)
async def chat_completions(
    request: Request,
    response: Response,
    payload: ChatCompletionRequest,
) -> ChatCompletionResponse | StreamingResponse:
    """Handle non-streaming (with optional cache) and streaming SSE chat completions."""
    model_router = _get_router(request)

    if payload.stream:
        return StreamingResponse(
            model_router.chat_completion_stream(payload),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    cache: ResponseCache | None = getattr(request.app.state, "cache", None)
    if cache is not None:
        lookup = await cache.lookup(
            org_id=_DEFAULT_PUBLIC_ORG,
            request=payload,
            headers=request.headers,
        )
        response.headers["X-Cache"] = lookup.status
        if lookup.response is not None:
            return lookup.response

    result = await model_router.chat_completion(payload)
    if cache is not None:
        await cache.store(org_id=_DEFAULT_PUBLIC_ORG, request=payload, response=result)
    return result
