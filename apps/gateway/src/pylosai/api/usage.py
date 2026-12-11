"""Admin endpoints for model pricing management and usage/cost rollups."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from pylosai.auth.dependencies import AuthContext, get_db_session, require_role
from pylosai.db.models import AuditLog, ModelPricing, UsageRecord
from pylosai.db.session import set_tenant_context

router = APIRouter(prefix="/admin", tags=["usage"])


class UpsertPricingRequest(BaseModel):
    """Create or update per-model token pricing (USD per 1M tokens)."""

    provider_name: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=128)
    input_per_1m_usd: float = Field(ge=0.0)
    output_per_1m_usd: float = Field(ge=0.0)


class PricingResponse(BaseModel):
    """Model pricing entry."""

    id: uuid.UUID
    provider_name: str
    model: str
    input_per_1m_usd: float
    output_per_1m_usd: float


class UsageRollupItem(BaseModel):
    """Aggregated usage and cost bucket."""

    group_key: str
    requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    total_cost_usd: float


@router.put("/pricing", response_model=PricingResponse)
async def upsert_pricing(
    payload: UpsertPricingRequest,
    ctx: Annotated[AuthContext, Depends(require_role("admin"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PricingResponse:
    """Create or update pricing for a (provider, model) pair in the caller's org."""
    await set_tenant_context(session, ctx.org_id)
    stmt = select(ModelPricing).where(
        ModelPricing.org_id == ctx.org_id,
        ModelPricing.provider_name == payload.provider_name,
        ModelPricing.model == payload.model,
    )
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is None:
        existing = ModelPricing(
            org_id=ctx.org_id,
            provider_name=payload.provider_name,
            model=payload.model,
            input_per_1m_usd=payload.input_per_1m_usd,
            output_per_1m_usd=payload.output_per_1m_usd,
        )
        session.add(existing)
        await session.flush()
    else:
        existing.input_per_1m_usd = payload.input_per_1m_usd
        existing.output_per_1m_usd = payload.output_per_1m_usd

    session.add(
        AuditLog(
            org_id=ctx.org_id,
            actor_user_id=ctx.user_id,
            action="pricing.upsert",
            target_type="model_pricing",
            target_id=str(existing.id),
            metadata_={
                "provider_name": payload.provider_name,
                "model": payload.model,
                "input_per_1m_usd": payload.input_per_1m_usd,
                "output_per_1m_usd": payload.output_per_1m_usd,
            },
        )
    )
    await session.commit()
    return PricingResponse(
        id=existing.id,
        provider_name=existing.provider_name,
        model=existing.model,
        input_per_1m_usd=float(existing.input_per_1m_usd),
        output_per_1m_usd=float(existing.output_per_1m_usd),
    )


@router.get("/pricing", response_model=list[PricingResponse])
async def list_pricing(
    ctx: Annotated[AuthContext, Depends(require_role("admin", "member", "viewer"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[PricingResponse]:
    """List configured model pricing entries for the caller's org."""
    await set_tenant_context(session, ctx.org_id)
    rows = (
        (await session.execute(select(ModelPricing).where(ModelPricing.org_id == ctx.org_id)))
        .scalars()
        .all()
    )
    return [
        PricingResponse(
            id=r.id,
            provider_name=r.provider_name,
            model=r.model,
            input_per_1m_usd=float(r.input_per_1m_usd),
            output_per_1m_usd=float(r.output_per_1m_usd),
        )
        for r in rows
    ]


@router.get("/usage", response_model=list[UsageRollupItem])
async def query_usage(
    ctx: Annotated[AuthContext, Depends(require_role("admin", "member", "viewer"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    group_by: Annotated[
        Literal["day", "key", "team", "model", "provider"],
        Query(),
    ] = "model",
) -> list[UsageRollupItem]:
    """Aggregate token usage and USD cost by day, key, team, model, or provider."""
    await set_tenant_context(session, ctx.org_id)

    group_col: Any
    if group_by == "day":
        group_col = func.to_char(func.date_trunc("day", UsageRecord.created_at), "YYYY-MM-DD")
    elif group_by == "key":
        group_col = func.coalesce(func.cast(UsageRecord.api_key_id, UsageRecord.model.type), "none")
    elif group_by == "team":
        group_col = func.coalesce(func.cast(UsageRecord.team_id, UsageRecord.model.type), "none")
    elif group_by == "provider":
        group_col = UsageRecord.provider_name
    else:
        group_col = UsageRecord.model

    stmt = (
        select(
            group_col.label("group_key"),
            func.count(UsageRecord.id).label("requests"),
            func.coalesce(func.sum(UsageRecord.prompt_tokens), 0).label("prompt_tokens"),
            func.coalesce(func.sum(UsageRecord.completion_tokens), 0).label("completion_tokens"),
            func.coalesce(func.sum(UsageRecord.total_tokens), 0).label("total_tokens"),
            func.coalesce(func.sum(UsageRecord.cost_usd), 0).label("total_cost_usd"),
        )
        .where(UsageRecord.org_id == ctx.org_id)
        .group_by(group_col)
        .order_by(group_col)
    )
    rows = (await session.execute(stmt)).all()
    return [
        UsageRollupItem(
            group_key=str(r.group_key),
            requests=int(r.requests),
            prompt_tokens=int(r.prompt_tokens),
            completion_tokens=int(r.completion_tokens),
            total_tokens=int(r.total_tokens),
            total_cost_usd=float(r.total_cost_usd),
        )
        for r in rows
    ]
