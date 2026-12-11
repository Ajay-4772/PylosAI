"""OpenAI-compatible /v1/chat/completions endpoint."""

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from pylosai.core.router import ModelRouter
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import ChatCompletionRequest, ChatCompletionResponse

router = APIRouter(prefix="/v1", tags=["chat"])


def _get_router(request: Request) -> ModelRouter:
    configured: ModelRouter | None = getattr(request.app.state, "router", None)
    if configured is not None:
        return configured
    providers: list[BaseProvider] = getattr(request.app.state, "providers", [])
    return ModelRouter(providers)


@router.post("/chat/completions", response_model=None)
async def chat_completions(
    request: Request,
    payload: ChatCompletionRequest,
) -> ChatCompletionResponse | StreamingResponse:
    """Handle non-streaming and streaming SSE chat completions via ModelRouter."""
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

    return await model_router.chat_completion(payload)
