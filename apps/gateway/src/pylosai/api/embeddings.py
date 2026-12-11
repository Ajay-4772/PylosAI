"""OpenAI-compatible /v1/embeddings endpoint."""

from fastapi import APIRouter, Request

from pylosai.core.errors import ModelNotFoundError
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import EmbeddingRequest, EmbeddingResponse

router = APIRouter(prefix="/v1", tags=["embeddings"])


@router.post("/embeddings", response_model=EmbeddingResponse)
async def create_embeddings(
    request: Request,
    payload: EmbeddingRequest,
) -> EmbeddingResponse:
    """Generate vector embeddings via the matching provider."""
    providers: list[BaseProvider] = getattr(request.app.state, "providers", [])
    for provider in providers:
        if provider.supports_model(payload.model):
            return await provider.create_embeddings(payload)
    raise ModelNotFoundError(payload.model)
