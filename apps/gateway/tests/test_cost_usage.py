"""Tests for token estimation, cost calculation, /admin/pricing, and /admin/usage rollups."""

import uuid

import httpx
import pytest
from httpx import ASGITransport
from sqlalchemy import text

from pylosai.config import Settings
from pylosai.core.cost import TokenRate, calculate_cost_usd, estimate_tokens, record_usage
from pylosai.db.session import create_engine_and_sessionmaker, set_tenant_context
from pylosai.main import create_app


def test_token_estimation_and_decimal_cost_calculation() -> None:
    """calculate_cost_usd should compute exact 6-decimal USD and $0 on cache hits."""
    assert estimate_tokens("") == 0
    assert estimate_tokens("hello world!") == 3

    rate = TokenRate(input_per_1m_usd=2.50, output_per_1m_usd=10.00)
    cost = calculate_cost_usd(prompt_tokens=1000, completion_tokens=500, rate=rate)
    # 1000 * 2.50 / 1M + 500 * 10.00 / 1M = 0.0025 + 0.0050 = 0.0075
    assert cost == pytest.approx(0.0075)
    assert (
        calculate_cost_usd(prompt_tokens=1000, completion_tokens=500, rate=rate, cache_hit=True)
        == 0.0
    )


async def test_pricing_and_usage_rollups_with_tenant_isolation() -> None:
    """/admin/pricing and /admin/usage should aggregate per org and isolate tenants."""
    settings = Settings(_env_file=None, secret_key="cost-test-secret")
    engine, session_factory = create_engine_and_sessionmaker(settings.database_url)
    app = create_app(settings, providers=[])
    app.state.db_engine = engine
    app.state.session_factory = session_factory

    org_a_id: uuid.UUID | None = None
    org_b_id: uuid.UUID | None = None

    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            res_a = await client.post(
                "/admin/orgs",
                headers={"X-Bootstrap-Secret": "cost-test-secret"},
                json={
                    "org_name": "Cost A",
                    "org_slug": f"cost-a-{uuid.uuid4().hex[:8]}",
                    "admin_email": f"ca-{uuid.uuid4().hex[:8]}@test.local",
                },
            )
            org_a_id = uuid.UUID(res_a.json()["org_id"])
            key_a = res_a.json()["api_key"]

            res_b = await client.post(
                "/admin/orgs",
                headers={"X-Bootstrap-Secret": "cost-test-secret"},
                json={
                    "org_name": "Cost B",
                    "org_slug": f"cost-b-{uuid.uuid4().hex[:8]}",
                    "admin_email": f"cb-{uuid.uuid4().hex[:8]}@test.local",
                },
            )
            org_b_id = uuid.UUID(res_b.json()["org_id"])
            key_b = res_b.json()["api_key"]

            # Upsert pricing for gpt-4o
            put_res = await client.put(
                "/admin/pricing",
                headers={"Authorization": f"Bearer {key_a}"},
                json={
                    "provider_name": "openai",
                    "model": "gpt-4o",
                    "input_per_1m_usd": 2.5,
                    "output_per_1m_usd": 10.0,
                },
            )
            assert put_res.status_code == 200

            list_res = await client.get(
                "/admin/pricing",
                headers={"Authorization": f"Bearer {key_a}"},
            )
            assert len(list_res.json()) == 1

            # Record 2 usage events (1 miss, 1 cache hit)
            async with session_factory() as s:
                await record_usage(
                    s,
                    org_id=org_a_id,
                    team_id=None,
                    api_key_id=None,
                    provider_name="openai",
                    model="gpt-4o",
                    prompt_tokens=1000,
                    completion_tokens=500,
                    cache_status="MISS",
                )
                await record_usage(
                    s,
                    org_id=org_a_id,
                    team_id=None,
                    api_key_id=None,
                    provider_name="openai",
                    model="gpt-4o",
                    prompt_tokens=1000,
                    completion_tokens=500,
                    cache_status="HIT-EXACT",
                )

            usage_model = await client.get(
                "/admin/usage?group_by=model",
                headers={"Authorization": f"Bearer {key_a}"},
            )
            assert usage_model.status_code == 200
            rows = usage_model.json()
            assert len(rows) == 1
            assert rows[0]["group_key"] == "gpt-4o"
            assert rows[0]["requests"] == 2
            assert rows[0]["total_tokens"] == 3000
            assert rows[0]["total_cost_usd"] == pytest.approx(0.0075)

            usage_day = await client.get(
                "/admin/usage?group_by=day",
                headers={"Authorization": f"Bearer {key_a}"},
            )
            assert usage_day.status_code == 200
            assert len(usage_day.json()) == 1

            # Cross-tenant isolation: Org B sees 0 usage & 0 pricing
            usage_b = await client.get(
                "/admin/usage?group_by=provider",
                headers={"Authorization": f"Bearer {key_b}"},
            )
            assert usage_b.status_code == 200
            assert usage_b.json() == []
    finally:
        async with session_factory() as s:
            for oid in (org_a_id, org_b_id):
                if oid is not None:
                    await set_tenant_context(s, oid)
                    await s.execute(
                        text("DELETE FROM usage_records WHERE org_id = :id"), {"id": str(oid)}
                    )
                    await s.execute(
                        text("DELETE FROM model_pricing WHERE org_id = :id"), {"id": str(oid)}
                    )
                    await s.execute(
                        text("DELETE FROM api_keys WHERE org_id = :id"), {"id": str(oid)}
                    )
            await s.commit()
        await engine.dispose()
