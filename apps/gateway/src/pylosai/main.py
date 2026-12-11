"""FastAPI application entrypoint for PylosAI Gateway."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from pylosai import __version__
from pylosai.api.admin import router as admin_router
from pylosai.api.auth import router as auth_router
from pylosai.api.chat import router as chat_router
from pylosai.api.embeddings import router as embeddings_router
from pylosai.api.health import router as health_router
from pylosai.api.models import router as models_router
from pylosai.api.observability import router as observability_router
from pylosai.api.usage import router as usage_router
from pylosai.config import Settings, get_settings
from pylosai.core.cache import ResponseCache
from pylosai.core.errors import register_exception_handlers
from pylosai.core.guardrails import GuardrailPipeline
from pylosai.core.middleware import RequestIDMiddleware
from pylosai.core.ratelimit import RateLimiter
from pylosai.core.router import ModelRouter
from pylosai.db.session import create_engine_and_sessionmaker
from pylosai.observability.logging import AsyncBatchLogger
from pylosai.providers.anthropic import AnthropicProvider
from pylosai.providers.base import BaseProvider
from pylosai.providers.gemini import GeminiProvider
from pylosai.providers.generic import GenericOpenAIProvider
from pylosai.providers.groq import GroqProvider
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
    if settings.anthropic_api_key is not None:
        providers.append(
            AnthropicProvider(
                client,
                api_key=settings.anthropic_api_key.get_secret_value(),
                base_url=settings.anthropic_base_url,
                timeout=settings.request_timeout_seconds,
            )
        )
    if settings.gemini_api_key is not None:
        providers.append(
            GeminiProvider(
                client,
                api_key=settings.gemini_api_key.get_secret_value(),
                base_url=settings.gemini_base_url,
                timeout=settings.request_timeout_seconds,
            )
        )
    if settings.groq_api_key is not None:
        providers.append(
            GroqProvider(
                client,
                api_key=settings.groq_api_key.get_secret_value(),
                base_url=settings.groq_base_url,
                timeout=settings.request_timeout_seconds,
            )
        )
    if settings.generic_base_url is not None:
        providers.append(
            GenericOpenAIProvider(
                client,
                base_url=settings.generic_base_url,
                api_key=(
                    settings.generic_api_key.get_secret_value()
                    if settings.generic_api_key is not None
                    else None
                ),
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
    router: ModelRouter | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if providers is not None:
            app.state.providers = providers
            app.state.router = router or ModelRouter(providers)
            yield
            return

        engine, session_factory = create_engine_and_sessionmaker(resolved_settings.database_url)
        redis_client = Redis.from_url(resolved_settings.redis_url, decode_responses=False)
        batch_logger = AsyncBatchLogger(session_factory)
        batch_logger.start()

        app.state.db_engine = engine
        app.state.session_factory = session_factory
        app.state.redis = redis_client
        app.state.rate_limiter = RateLimiter(redis_client)
        app.state.cache = (
            ResponseCache(redis_client=redis_client) if resolved_settings.enable_cache else None
        )
        app.state.guardrails = GuardrailPipeline() if resolved_settings.enable_guardrails else None
        app.state.batch_logger = batch_logger

        async with httpx.AsyncClient() as client:
            app.state.http_client = client
            built_providers = _build_default_providers(resolved_settings, client)
            app.state.providers = built_providers
            app.state.router = router or ModelRouter(built_providers)
            yield

        await batch_logger.stop()
        await redis_client.aclose()
        await engine.dispose()

    application = FastAPI(
        title="PylosAI Gateway",
        version=__version__,
        debug=resolved_settings.env == "development",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.providers = providers or []
    application.state.router = router or ModelRouter(application.state.providers)

    application.add_middleware(RequestIDMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(application)

    application.include_router(health_router)
    application.include_router(models_router)
    application.include_router(chat_router)
    application.include_router(embeddings_router)
    application.include_router(auth_router)
    application.include_router(admin_router)
    application.include_router(usage_router)
    application.include_router(observability_router)
    return application


app = create_app()
