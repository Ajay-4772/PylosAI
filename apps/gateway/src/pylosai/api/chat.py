"""OpenAI-compatible /v1/chat/completions endpoint with full gateway pipeline."""

import time
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, BackgroundTasks, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pylosai.auth.dependencies import AuthContext, PermissionDeniedError, require_api_key
from pylosai.core.budget import check_budget, record_spend
from pylosai.core.cache import ResponseCache
from pylosai.core.cost import calculate_cost_usd, estimate_tokens, record_usage, resolve_rate
from pylosai.core.errors import GatewayError
from pylosai.core.guardrails import GuardrailPipeline, PIIMaskingSession
from pylosai.core.middleware import get_request_id
from pylosai.core.ratelimit import RateLimiter, RateLimitRule
from pylosai.core.router import ModelRouter
from pylosai.db.models import RateLimitPolicy
from pylosai.db.session import set_tenant_context
from pylosai.observability.logging import AsyncBatchLogger, LogEvent
from pylosai.observability.metrics import record_request_metrics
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


def _provider_name_for_model(request: Request, model: str) -> str:
    providers: list[BaseProvider] = getattr(request.app.state, "providers", [])
    for p in providers:
        if p.supports_model(model):
            return p.name
    return "unknown"


async def _authenticate_and_authorize(
    request: Request,
    payload: ChatCompletionRequest,
    response: Response,
) -> AuthContext | None:
    """Run auth, scope check, Redis rate limit, and Postgres budget check when enabled."""
    settings = request.app.state.settings
    if not getattr(settings, "require_auth", False):
        return None

    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with factory() as session:
        ctx = await require_api_key(
            session=session,
            authorization=request.headers.get("Authorization"),
        )
        if "chat:write" not in ctx.scopes and "*" not in ctx.scopes:
            raise PermissionDeniedError("Missing required scope 'chat:write'.")

        rate_limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        if rate_limiter is not None:
            await set_tenant_context(session, ctx.org_id)
            policies = (
                (
                    await session.execute(
                        select(RateLimitPolicy).where(RateLimitPolicy.org_id == ctx.org_id)
                    )
                )
                .scalars()
                .all()
            )
            matching_rules = [
                RateLimitRule(
                    scope_type=pol.scope_type,
                    scope_id=pol.scope_id,
                    rpm_limit=pol.rpm_limit,
                    tpm_limit=pol.tpm_limit,
                )
                for pol in policies
                if (
                    (pol.scope_type == "key" and pol.scope_id == str(ctx.key_id))
                    or (
                        pol.scope_type == "team"
                        and ctx.team_id
                        and pol.scope_id == str(ctx.team_id)
                    )
                    or (pol.scope_type == "model" and pol.scope_id == payload.model)
                )
            ]
            if matching_rules:
                prompt_text = " ".join(
                    m.content for m in payload.messages if isinstance(m.content, str)
                )
                await rate_limiter.check_and_consume(
                    matching_rules,
                    estimated_tokens=max(1, estimate_tokens(prompt_text)),
                )

        budget_status = await check_budget(
            session,
            org_id=ctx.org_id,
            scope_type="org",
            scope_id=str(ctx.org_id),
        )
        if budget_status.soft_alert:
            response.headers["X-Budget-Warning"] = "true"
        return ctx


async def _apply_input_guardrails(
    guardrails: GuardrailPipeline | None,
    payload: ChatCompletionRequest,
) -> tuple[ChatCompletionRequest, PIIMaskingSession | None]:
    if guardrails is None:
        return payload, None

    pii_session = PIIMaskingSession()
    updated_messages = []
    for msg in payload.messages:
        if isinstance(msg.content, str):
            masked_text, msg_pii = await guardrails.process_input(
                msg.content, max_tokens=payload.max_tokens
            )
            pii_session.placeholders.update(msg_pii.placeholders)
            updated_messages.append(msg.model_copy(update={"content": masked_text}))
        else:
            updated_messages.append(msg)
    return payload.model_copy(update={"messages": updated_messages}), pii_session


async def _apply_output_guardrails(
    guardrails: GuardrailPipeline | None,
    pii_session: PIIMaskingSession | None,
    result: ChatCompletionResponse,
) -> ChatCompletionResponse:
    if guardrails is None or pii_session is None:
        return result
    updated_choices = []
    for choice in result.choices:
        if isinstance(choice.message.content, str):
            restored = await guardrails.process_output(choice.message.content, pii_session)
            updated_msg = choice.message.model_copy(update={"content": restored})
            updated_choices.append(choice.model_copy(update={"message": updated_msg}))
        else:
            updated_choices.append(choice)
    return result.model_copy(update={"choices": updated_choices})


async def _persist_usage_and_spend(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    ctx: AuthContext,
    provider_name: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    cache_status: str,
) -> None:
    async with session_factory() as session:
        await record_usage(
            session,
            org_id=ctx.org_id,
            team_id=ctx.team_id,
            api_key_id=ctx.key_id,
            provider_name=provider_name,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cache_status=cache_status,
        )
        rate = await resolve_rate(
            session, org_id=ctx.org_id, provider_name=provider_name, model=model
        )
        cost = calculate_cost_usd(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            rate=rate,
            cache_hit=cache_status.startswith("HIT"),
        )
        await record_spend(
            session,
            org_id=ctx.org_id,
            scope_type="org",
            scope_id=str(ctx.org_id),
            cost_usd=cost,
        )


def _record_observability(
    request: Request,
    *,
    org_id: uuid.UUID,
    payload: ChatCompletionRequest,
    provider_name: str,
    status_code: int,
    latency_s: float,
    cache_status: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
) -> None:
    record_request_metrics(
        provider=provider_name,
        model=payload.model,
        status_code=status_code,
        latency_seconds=latency_s,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cache_status=cache_status,
    )
    batch_logger: AsyncBatchLogger | None = getattr(request.app.state, "batch_logger", None)
    if batch_logger is not None:
        batch_logger.enqueue(
            LogEvent(
                org_id=org_id,
                request_id=get_request_id() or f"req_{uuid.uuid4().hex}",
                model=payload.model,
                provider_name=provider_name,
                status_code=status_code,
                latency_ms=latency_s * 1000.0,
                cache_status=cache_status,
                request_payload=payload.model_dump(mode="json", exclude_none=True),
            )
        )


@router.post("/chat/completions", response_model=None)
async def chat_completions(
    request: Request,
    response: Response,
    payload: ChatCompletionRequest,
    background_tasks: BackgroundTasks,
) -> ChatCompletionResponse | StreamingResponse:
    """Execute full gateway pipeline for non-streaming and streaming chat completions."""
    if getattr(request.app.state.settings, "kill_switch_ai", False):
        raise GatewayError(
            "AI processing is temporarily disabled by an operator kill switch.",
            status_code=503,
            error_type="service_unavailable",
            code="ai_kill_switch_active",
        )
    t0 = time.perf_counter()
    ctx = await _authenticate_and_authorize(request, payload, response)
    org_id = ctx.org_id if ctx is not None else _DEFAULT_PUBLIC_ORG
    provider_name = _provider_name_for_model(request, payload.model)
    model_router = _get_router(request)

    guardrails: GuardrailPipeline | None = getattr(request.app.state, "guardrails", None)
    effective_payload, pii_session = await _apply_input_guardrails(guardrails, payload)

    if payload.stream:

        async def _stream_with_obs() -> AsyncIterator[str]:
            try:
                async for chunk in model_router.chat_completion_stream(effective_payload):
                    yield chunk
            finally:
                _record_observability(
                    request,
                    org_id=org_id,
                    payload=effective_payload,
                    provider_name=provider_name,
                    status_code=200,
                    latency_s=time.perf_counter() - t0,
                    cache_status="MISS",
                )

        return StreamingResponse(
            _stream_with_obs(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    cache: ResponseCache | None = getattr(request.app.state, "cache", None)
    cache_status = "MISS"
    if cache is not None:
        lookup = await cache.lookup(
            org_id=org_id,
            request=effective_payload,
            headers=request.headers,
        )
        cache_status = lookup.status
        response.headers["X-Cache"] = cache_status
        if lookup.response is not None:
            restored = await _apply_output_guardrails(guardrails, pii_session, lookup.response)
            _record_observability(
                request,
                org_id=org_id,
                payload=effective_payload,
                provider_name=provider_name,
                status_code=200,
                latency_s=time.perf_counter() - t0,
                cache_status=cache_status,
            )
            return restored

    raw_result = await model_router.chat_completion(effective_payload)
    if cache is not None:
        await cache.store(org_id=org_id, request=effective_payload, response=raw_result)

    final_result = await _apply_output_guardrails(guardrails, pii_session, raw_result)
    prompt_tok = final_result.usage.prompt_tokens if final_result.usage else 0
    comp_tok = final_result.usage.completion_tokens if final_result.usage else 0

    _record_observability(
        request,
        org_id=org_id,
        payload=effective_payload,
        provider_name=provider_name,
        status_code=200,
        latency_s=time.perf_counter() - t0,
        cache_status=cache_status,
        prompt_tokens=prompt_tok,
        completion_tokens=comp_tok,
    )

    session_factory: async_sessionmaker[AsyncSession] | None = getattr(
        request.app.state, "session_factory", None
    )
    if ctx is not None and session_factory is not None:
        background_tasks.add_task(
            _persist_usage_and_spend,
            session_factory,
            ctx=ctx,
            provider_name=provider_name,
            model=payload.model,
            prompt_tokens=prompt_tok,
            completion_tokens=comp_tok,
            cache_status=cache_status,
        )

    return final_result
