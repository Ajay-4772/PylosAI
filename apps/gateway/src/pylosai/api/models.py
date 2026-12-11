"""OpenAI-compatible /v1/models endpoint."""

from fastapi import APIRouter, Request

from pylosai.core.errors import ProviderError
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import ModelInfo, ModelListResponse

router = APIRouter(prefix="/v1", tags=["models"])


@router.get("/models", response_model=ModelListResponse)
async def list_models(request: Request) -> ModelListResponse:
    """Aggregate available models across all configured providers."""
    providers: list[BaseProvider] = getattr(request.app.state, "providers", [])
    collected: list[ModelInfo] = []
    for provider in providers:
        try:
            collected.extend(await provider.list_models())
        except ProviderError:
            # Skip temporarily unreachable providers so /v1/models still succeeds
            continue
    return ModelListResponse(data=collected)
