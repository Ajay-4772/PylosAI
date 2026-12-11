"""FastAPI application entrypoint for PylosAI Gateway."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from pylosai import __version__
from pylosai.api.chat import router as chat_router
from pylosai.api.health import router as health_router
from pylosai.api.models import router as models_router
from pylosai.config import Settings, get_settings
from pylosai.core.errors import register_exception_handlers
from pylosai.core.middleware import RequestIDMiddleware
from pylosai.providers.base import BaseProvider
from pylosai.providers.ollama import OllamaProvider
from pylosai.providers.openai import OpenAIProvider


def _build_default_providers(
    settings: Settings,
    client: httpx.AsyncClient,
) -> list[BaseProvider]:
    """Instantiate configured upstream providers."""
    providers: list[BaseProvider] = []
    if settings.openai_api_key is not None:
        providers.append(
            OpenAIProvider(
                client,
                api_key=settings.openai_api_key.get_secret_value(),
                base_url=settings.openai_base_url,
                timeout=settings.request_timeout_seconds,
            )
        )
    providers.append(
        OllamaProvider(
            client,
            base_url=settings.ollama_base_url,
            timeout=settings.request_timeout_seconds,
        )
    )
    return providers


def create_app(
    settings: Settings | None = None,
    *,
    providers: list[BaseProvider] | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if providers is not None:
            app.state.providers = providers
            yield
            return

        async with httpx.AsyncClient() as client:
            app.state.http_client = client
            app.state.providers = _build_default_providers(resolved_settings, client)
            yield

    application = FastAPI(
        title="PylosAI Gateway",
        version=__version__,
        debug=resolved_settings.env == "development",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.providers = providers or []

    application.add_middleware(RequestIDMiddleware)
    register_exception_handlers(application)

    application.include_router(health_router)
    application.include_router(models_router)
    application.include_router(chat_router)
    return application


app = create_app()
