"""Tests for user signup, login, refresh token rotation, and AI kill switch."""

import uuid

import httpx
from httpx import ASGITransport
from sqlalchemy import text

from pylosai.config import Settings
from pylosai.db.session import create_engine_and_sessionmaker, set_tenant_context
from pylosai.main import create_app


async def test_signup_login_and_refresh_token_rotation() -> None:
    """/auth/signup, /auth/login, and /auth/refresh should hash passwords and rotate tokens."""
    settings = Settings(_env_file=None)
    engine, session_factory = create_engine_and_sessionmaker(settings.database_url)
    app = create_app(settings, providers=[])
    app.state.db_engine = engine
    app.state.session_factory = session_factory

    email = f"user-{uuid.uuid4().hex[:8]}@pylosai.test"
    org_id: uuid.UUID | None = None

    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            signup = await client.post(
                "/auth/signup",
                json={
                    "org_name": "Sandal Org",
                    "email": email,
                    "password": "StrongPassword123!",
                },
            )
            assert signup.status_code == 201
            s_data = signup.json()
            org_id = uuid.UUID(s_data["org_id"])
            assert s_data["api_key"].startswith("pyl_live_")
            refresh_1 = s_data["refresh_token"]

            # Duplicate email rejected with 409
            dup = await client.post(
                "/auth/signup",
                json={"org_name": "Dup", "email": email, "password": "StrongPassword123!"},
            )
            assert dup.status_code == 409

            # Wrong password rejected with 401
            bad_login = await client.post(
                "/auth/login",
                json={"email": email, "password": "wrong"},
            )
            assert bad_login.status_code == 401

            # Valid login returns fresh API key
            login = await client.post(
                "/auth/login",
                json={"email": email, "password": "StrongPassword123!"},
            )
            assert login.status_code == 200
            assert login.json()["api_key"].startswith("pyl_live_")

            # Refresh token rotation: refresh_1 works once, then is revoked
            refreshed = await client.post("/auth/refresh", json={"refresh_token": refresh_1})
            assert refreshed.status_code == 200
            assert refreshed.json()["refresh_token"] != refresh_1

            reused = await client.post("/auth/refresh", json={"refresh_token": refresh_1})
            assert reused.status_code == 401
    finally:
        async with session_factory() as s:
            if org_id is not None:
                await set_tenant_context(s, org_id)
                for tbl in ("user_sessions", "api_keys"):
                    await s.execute(
                        text(f"DELETE FROM {tbl} WHERE org_id = :id"), {"id": str(org_id)}
                    )
            await s.commit()
        await engine.dispose()


async def test_kill_switch_blocks_chat_completions() -> None:
    """When kill_switch_ai=True, /v1/chat/completions should return 503 immediately."""
    settings = Settings(_env_file=None, kill_switch_ai=True)
    app = create_app(settings, providers=[])
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        res = await client.post(
            "/v1/chat/completions",
            json={"model": "llama3.2", "messages": [{"role": "user", "content": "Hi"}]},
        )
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "ai_kill_switch_active"
