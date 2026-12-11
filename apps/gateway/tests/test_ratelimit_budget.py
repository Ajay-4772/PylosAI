"""Live Redis & Postgres tests for Lua token-bucket rate limiting and monthly budgets."""

import uuid

import pytest
from redis.asyncio import Redis
from sqlalchemy import text

from pylosai.config import Settings
from pylosai.core.budget import (
    BudgetExceededError,
    check_budget,
    current_period_month,
    record_spend,
)
from pylosai.core.errors import GatewayError
from pylosai.core.ratelimit import RateLimiter, RateLimitError, RateLimitRule
from pylosai.db.models import Budget, Organization
from pylosai.db.session import create_engine_and_sessionmaker, set_tenant_context


async def test_redis_lua_rpm_burst_refill_and_tpm() -> None:
    """RateLimiter should enforce RPM/TPM atomically in Redis Lua and refill over time."""
    settings = Settings(_env_file=None)
    redis_client = Redis.from_url(settings.redis_url, decode_responses=False)
    now = 1_700_000_000.0
    limiter = RateLimiter(redis_client, clock=lambda: now)
    scope_id = f"key-{uuid.uuid4().hex[:8]}"

    try:
        rules = [
            RateLimitRule(scope_type="key", scope_id=scope_id, rpm_limit=3, tpm_limit=100),
        ]
        # 3 requests within burst succeed
        r1 = await limiter.check_and_consume(rules, estimated_tokens=30)
        assert r1.allowed and r1.remaining_rpm == 2 and r1.remaining_tpm == 70

        r2 = await limiter.check_and_consume(rules, estimated_tokens=30)
        assert r2.remaining_rpm == 1 and r2.remaining_tpm == 40

        r3 = await limiter.check_and_consume(rules, estimated_tokens=30)
        assert r3.remaining_rpm == 0 and r3.remaining_tpm == 10

        # 4th request exceeds RPM
        with pytest.raises(RateLimitError) as exc_info:
            await limiter.check_and_consume(rules, estimated_tokens=5)
        assert exc_info.value.status_code == 429
        assert exc_info.value.retry_after >= 1

        # Advance clock by 20s -> refills 1 RPM token (3/60 * 20 = 1) and 33.3 TPM tokens
        now += 20.0
        r4 = await limiter.check_and_consume(rules, estimated_tokens=20)
        assert r4.allowed

        # Requesting 50 tokens now exceeds remaining TPM
        now += 20.0
        with pytest.raises(RateLimitError, match="TPM limit exceeded"):
            await limiter.check_and_consume(rules, estimated_tokens=80)
    finally:
        await redis_client.delete(
            f"pylosai:rl:rpm:key:{scope_id}",
            f"pylosai:rl:tpm:key:{scope_id}",
        )
        await redis_client.aclose()


async def test_rate_limiter_redis_unavailable_fail_open_and_closed() -> None:
    """RateLimiter should handle Redis outages gracefully without unhandled crashes."""
    bad_redis = Redis.from_url(
        "redis://127.0.0.1:59999/0",
        socket_connect_timeout=0.2,
        socket_timeout=0.2,
    )
    rules = [RateLimitRule(scope_type="key", scope_id="k1", rpm_limit=10, tpm_limit=1000)]

    try:
        open_limiter = RateLimiter(bad_redis, fail_open=True)
        res = await open_limiter.check_and_consume(rules, estimated_tokens=10)
        assert res.allowed is True

        closed_limiter = RateLimiter(bad_redis, fail_open=False)
        with pytest.raises(GatewayError) as exc_info:
            await closed_limiter.check_and_consume(rules, estimated_tokens=10)
        assert exc_info.value.status_code == 503
    finally:
        await bad_redis.aclose()


async def test_monthly_budget_soft_alert_and_hard_stop() -> None:
    """Budget checks should warn at soft_alert_ratio and block at monthly_limit_usd."""
    settings = Settings(_env_file=None)
    engine, session_factory = create_engine_and_sessionmaker(settings.database_url)
    org_id = uuid.uuid4()
    month = current_period_month()

    try:
        async with session_factory() as s:
            s.add(Organization(id=org_id, name="Budget Org", slug=f"budget-{org_id.hex[:8]}"))
            await s.flush()
            await set_tenant_context(s, org_id)
            s.add(
                Budget(
                    org_id=org_id,
                    scope_type="org",
                    scope_id=str(org_id),
                    monthly_limit_usd=10.0,
                    soft_alert_ratio=0.8,
                    spent_usd=0.0,
                    period_month=month,
                )
            )
            await s.commit()

        async with session_factory() as s:
            status_0 = await check_budget(
                s, org_id=org_id, scope_type="org", scope_id=str(org_id), period_month=month
            )
            assert status_0.allowed is True and status_0.soft_alert is False

            await record_spend(
                s,
                org_id=org_id,
                scope_type="org",
                scope_id=str(org_id),
                cost_usd=8.5,
                period_month=month,
            )
            status_warn = await check_budget(
                s, org_id=org_id, scope_type="org", scope_id=str(org_id), period_month=month
            )
            assert status_warn.allowed is True and status_warn.soft_alert is True
            assert status_warn.spent_usd == pytest.approx(8.5)

            await record_spend(
                s,
                org_id=org_id,
                scope_type="org",
                scope_id=str(org_id),
                cost_usd=2.0,
                period_month=month,
            )
            with pytest.raises(BudgetExceededError) as exc_info:
                await check_budget(
                    s, org_id=org_id, scope_type="org", scope_id=str(org_id), period_month=month
                )
            assert exc_info.value.status_code == 429
            assert exc_info.value.code == "budget_exceeded"
    finally:
        async with session_factory() as s:
            await set_tenant_context(s, org_id)
            await s.execute(text("DELETE FROM budgets WHERE org_id = :id"), {"id": str(org_id)})
            await s.execute(text("DELETE FROM organizations WHERE id = :id"), {"id": str(org_id)})
            await s.commit()
        await engine.dispose()
