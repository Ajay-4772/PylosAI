"""Observability endpoints: /metrics, /admin/logs, and /admin/logs/{log_id}/replay."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pylosai.auth.dependencies import AuthContext, get_db_session, require_role
from pylosai.core.errors import GatewayError
from pylosai.core.router import ModelRouter
from pylosai.db.models import AuditLog, RequestLog
from pylosai.db.session import set_tenant_context
from pylosai.observability.metrics import render_prometheus_metrics
from pylosai.providers.base import BaseProvider
from pylosai.providers.schemas import ChatCompletionRequest, ChatCompletionResponse

router = APIRouter(tags=["observability"])


class RequestLogSummary(BaseModel):
    """Public request log entry."""

    id: uuid.UUID
    request_id: str
    model: str
    provider_name: str
    status_code: int
    latency_ms: float
    cache_status: str
    error_message: str | None
    created_at: datetime


@router.get("/metrics")
async def prometheus_metrics() -> Response:
    """Expose Prometheus metrics in text exposition format."""
    payload, content_type = render_prometheus_metrics()
    return Response(content=payload, media_type=content_type)


@router.get("/admin/logs", response_model=list[RequestLogSummary])
async def list_request_logs(
    ctx: Annotated[AuthContext, Depends(require_role("admin", "member", "viewer"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[RequestLogSummary]:
    """List paginated request logs for the authenticated organization."""
    await set_tenant_context(session, ctx.org_id)
    stmt = (
        select(RequestLog)
        .where(RequestLog.org_id == ctx.org_id)
        .order_by(RequestLog.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        RequestLogSummary(
            id=r.id,
            request_id=r.request_id,
            model=r.model,
            provider_name=r.provider_name,
            status_code=r.status_code,
            latency_ms=r.latency_ms,
            cache_status=r.cache_status,
            error_message=r.error_message,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/admin/logs/{log_id}/replay", response_model=ChatCompletionResponse)
async def replay_request_log(
    log_id: uuid.UUID,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_role("admin", "member"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ChatCompletionResponse:
    """Replay a logged request payload through the active ModelRouter."""
    await set_tenant_context(session, ctx.org_id)
    stmt = select(RequestLog).where(RequestLog.id == log_id, RequestLog.org_id == ctx.org_id)
    log_row = (await session.execute(stmt)).scalar_one_or_none()
    if log_row is None:
        raise GatewayError("Request log not found.", status_code=404, code="not_found")

    replay_req = ChatCompletionRequest.model_validate(log_row.request_payload)
    replay_req = replay_req.model_copy(update={"stream": False})

    configured_router: ModelRouter | None = getattr(request.app.state, "router", None)
    if configured_router is None:
        providers: list[BaseProvider] = getattr(request.app.state, "providers", [])
        configured_router = ModelRouter(providers)

    result = await configured_router.chat_completion(replay_req)
    session.add(
        AuditLog(
            org_id=ctx.org_id,
            actor_user_id=ctx.user_id,
            action="request_log.replay",
            target_type="request_log",
            target_id=str(log_id),
            metadata_={"model": replay_req.model},
        )
    )
    await session.commit()
    return result
