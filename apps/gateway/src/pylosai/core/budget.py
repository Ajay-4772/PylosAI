"""Monthly budget enforcement with soft alerts and hard stops."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pylosai.core.errors import GatewayError
from pylosai.db.models import Budget
from pylosai.db.session import set_tenant_context


class BudgetExceededError(GatewayError):
    """Raised when a monthly spend budget reaches its hard-stop limit."""

    def __init__(self, scope_type: str, scope_id: str, limit_usd: float) -> None:
        super().__init__(
            f"Monthly budget of ${limit_usd:.2f} exceeded for {scope_type} '{scope_id}'.",
            status_code=429,
            error_type="insufficient_quota",
            code="budget_exceeded",
        )


@dataclass(frozen=True, slots=True)
class BudgetStatus:
    """Result of a pre-request budget check."""

    allowed: bool
    soft_alert: bool
    spent_usd: float
    limit_usd: float


def current_period_month() -> str:
    """Return current UTC month formatted as YYYY-MM."""
    return datetime.now(UTC).strftime("%Y-%m")


async def check_budget(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    scope_type: str,
    scope_id: str,
    period_month: str | None = None,
) -> BudgetStatus:
    """Check whether spend is within monthly limits; raise BudgetExceededError on hard stop."""
    month = period_month or current_period_month()
    await set_tenant_context(session, org_id)

    stmt = select(Budget).where(
        Budget.org_id == org_id,
        Budget.scope_type == scope_type,
        Budget.scope_id == scope_id,
        Budget.period_month == month,
    )
    budget = (await session.execute(stmt)).scalar_one_or_none()
    if budget is None:
        return BudgetStatus(allowed=True, soft_alert=False, spent_usd=0.0, limit_usd=0.0)

    spent = float(budget.spent_usd)
    limit = float(budget.monthly_limit_usd)
    ratio = float(budget.soft_alert_ratio)

    if spent >= limit:
        raise BudgetExceededError(scope_type, scope_id, limit)

    soft_alert = limit > 0 and (spent / limit) >= ratio
    return BudgetStatus(
        allowed=True,
        soft_alert=soft_alert,
        spent_usd=spent,
        limit_usd=limit,
    )


async def record_spend(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    scope_type: str,
    scope_id: str,
    cost_usd: float,
    period_month: str | None = None,
) -> None:
    """Atomically increment spent_usd on a monthly budget."""
    if cost_usd <= 0:
        return
    month = period_month or current_period_month()
    await set_tenant_context(session, org_id)

    stmt = (
        update(Budget)
        .where(
            Budget.org_id == org_id,
            Budget.scope_type == scope_type,
            Budget.scope_id == scope_id,
            Budget.period_month == month,
        )
        .values(spent_usd=Budget.spent_usd + cost_usd)
    )
    await session.execute(stmt)
    await session.commit()
