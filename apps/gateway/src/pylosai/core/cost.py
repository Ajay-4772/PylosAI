"""Token counting fallback and per-request cost calculation."""

import math
import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pylosai.db.models import ModelPricing, UsageRecord
from pylosai.db.session import set_tenant_context


@dataclass(frozen=True, slots=True)
class TokenRate:
    """USD price per 1,000,000 input and output tokens."""

    input_per_1m_usd: float
    output_per_1m_usd: float


# Configurable fallback defaults when no org-specific DB pricing row exists.
# NOTE: Treat these as unverified defaults; operators should set authoritative
# rates via `/admin/pricing`. Local Ollama models default to $0.00.
DEFAULT_PRICING: dict[str, TokenRate] = {
    "ollama": TokenRate(0.0, 0.0),
}


def estimate_tokens(text: str) -> int:
    """Approximate token count (~4 chars/token) when an upstream omits usage metadata."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def calculate_cost_usd(
    *,
    prompt_tokens: int,
    completion_tokens: int,
    rate: TokenRate,
    cache_hit: bool = False,
) -> float:
    """Compute exact USD cost for a request; cache hits cost $0.00 upstream."""
    if cache_hit:
        return 0.0
    in_cost = (Decimal(max(0, prompt_tokens)) * Decimal(str(rate.input_per_1m_usd))) / Decimal(
        1_000_000
    )
    out_cost = (
        Decimal(max(0, completion_tokens)) * Decimal(str(rate.output_per_1m_usd))
    ) / Decimal(1_000_000)
    return float((in_cost + out_cost).quantize(Decimal("0.000001")))


async def resolve_rate(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    provider_name: str,
    model: str,
) -> TokenRate:
    """Look up org-specific pricing in Postgres, falling back to DEFAULT_PRICING."""
    await set_tenant_context(session, org_id)
    stmt = select(ModelPricing).where(
        ModelPricing.org_id == org_id,
        ModelPricing.provider_name == provider_name,
        ModelPricing.model == model,
    )
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is not None:
        return TokenRate(
            input_per_1m_usd=float(row.input_per_1m_usd),
            output_per_1m_usd=float(row.output_per_1m_usd),
        )
    return DEFAULT_PRICING.get(provider_name, TokenRate(0.0, 0.0))


async def record_usage(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    team_id: uuid.UUID | None,
    api_key_id: uuid.UUID | None,
    provider_name: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    cache_status: str = "MISS",
) -> UsageRecord:
    """Calculate cost and persist a UsageRecord in Postgres."""
    rate = await resolve_rate(session, org_id=org_id, provider_name=provider_name, model=model)
    cost = calculate_cost_usd(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        rate=rate,
        cache_hit=cache_status.startswith("HIT"),
    )
    record = UsageRecord(
        org_id=org_id,
        team_id=team_id,
        api_key_id=api_key_id,
        provider_name=provider_name,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        cost_usd=cost,
        cache_status=cache_status,
    )
    session.add(record)
    await session.commit()
    return record
