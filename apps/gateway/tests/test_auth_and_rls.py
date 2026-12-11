"""Tests for API key hashing, AES-256-GCM encryption, /admin API, RLS isolation, and audit logs."""

import uuid

import httpx
import pytest
from cryptography.exceptions import InvalidTag
from httpx import ASGITransport
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from pylosai.auth.crypto import (
    decrypt_secret,
    derive_aes_key,
    encrypt_secret,
    generate_api_key,
    hash_api_key,
)
from pylosai.config import Settings
from pylosai.db.models import APIKey, AuditLog, Organization, ProviderCredential, Team, User
from pylosai.db.session import create_engine_and_sessionmaker, set_tenant_context
from pylosai.main import create_app


def test_api_key_generation_and_hashing() -> None:
    """Generated keys should have pyl_live_ prefix and deterministic SHA-256 hash."""
    raw, prefix, digest = generate_api_key()
    assert raw.startswith("pyl_live_")
    assert prefix == raw[:16]
    assert len(digest) == 64
    assert hash_api_key(raw) == digest


def test_aes_gcm_roundtrip_and_tamper_detection() -> None:
    """AES-256-GCM should decrypt valid ciphertext and reject tampered bytes."""
    key = derive_aes_key("test-secret-key")
    ciphertext, nonce = encrypt_secret("sk-real-provider-secret", key)
    assert ciphertext != b"sk-real-provider-secret"
    assert decrypt_secret(ciphertext, nonce, key) == "sk-real-provider-secret"

    tampered = bytes([ciphertext[0] ^ 0xFF]) + ciphertext[1:]
    with pytest.raises(InvalidTag):
        decrypt_secret(tampered, nonce, key)


async def test_admin_lifecycle_rls_isolation_and_audit_immutability() -> None:
    """End-to-end test against live Postgres verifying /admin, RLS isolation, and audit log."""
    settings = Settings(_env_file=None, secret_key="unit-test-secret")
    engine, session_factory = create_engine_and_sessionmaker(settings.database_url)
    app = create_app(settings, providers=[])
    app.state.db_engine = engine
    app.state.session_factory = session_factory

    slug_a = f"org-a-{uuid.uuid4().hex[:8]}"
    slug_b = f"org-b-{uuid.uuid4().hex[:8]}"
    email_a = f"admin-{uuid.uuid4().hex[:8]}@orga.test"
    email_b = f"admin-{uuid.uuid4().hex[:8]}@orgb.test"
    member_email = f"member-{uuid.uuid4().hex[:8]}@orga.test"

    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            # 1. Invalid bootstrap secret rejected
            bad_boot = await client.post(
                "/admin/orgs",
                headers={"X-Bootstrap-Secret": "wrong"},
                json={"org_name": "Bad", "org_slug": "bad-org", "admin_email": "x@y.com"},
            )
            assert bad_boot.status_code == 401

            # 2. Bootstrap Org A and Org B
            res_a = await client.post(
                "/admin/orgs",
                headers={"X-Bootstrap-Secret": "unit-test-secret"},
                json={"org_name": "Org A", "org_slug": slug_a, "admin_email": email_a},
            )
            assert res_a.status_code == 201
            org_a_id = uuid.UUID(res_a.json()["org_id"])
            key_a = res_a.json()["api_key"]

            res_b = await client.post(
                "/admin/orgs",
                headers={"X-Bootstrap-Secret": "unit-test-secret"},
                json={"org_name": "Org B", "org_slug": slug_b, "admin_email": email_b},
            )
            assert res_b.status_code == 201
            org_b_id = uuid.UUID(res_b.json()["org_id"])
            key_b = res_b.json()["api_key"]

            # 3. Org A creates a team, a scoped key, and an encrypted provider credential
            team_res = await client.post(
                "/admin/teams",
                headers={"Authorization": f"Bearer {key_a}"},
                json={"name": "Platform"},
            )
            assert team_res.status_code == 201

            cred_res = await client.post(
                "/admin/providers",
                headers={"Authorization": f"Bearer {key_a}"},
                json={
                    "provider_name": "openai",
                    "label": "prod-openai",
                    "api_key": "sk-super-secret",
                },
            )
            assert cred_res.status_code == 201
            assert "sk-super-secret" not in cred_res.text

            # 4. Cross-tenant isolation: Org B cannot see Org A's teams or providers
            teams_b = await client.get("/admin/teams", headers={"Authorization": f"Bearer {key_b}"})
            assert teams_b.status_code == 200
            assert teams_b.json() == []

            creds_b = await client.get(
                "/admin/providers", headers={"Authorization": f"Bearer {key_b}"}
            )
            assert creds_b.status_code == 200
            assert creds_b.json() == []

            # 5. Create a non-admin member user + key in Org A and verify 403 on admin-only route
            member_raw, member_prefix, member_hash = generate_api_key()
            async with session_factory() as s:
                await set_tenant_context(s, org_a_id)
                member_user = User(org_id=org_a_id, email=member_email, role="member")
                s.add(member_user)
                await s.flush()
                member_key = APIKey(
                    org_id=org_a_id,
                    created_by=member_user.id,
                    name="member-key",
                    key_prefix=member_prefix,
                    key_hash=member_hash,
                    scopes=["chat:write"],
                )
                s.add(member_key)
                await s.commit()
                member_key_id = member_key.id

            forbidden = await client.post(
                "/admin/teams",
                headers={"Authorization": f"Bearer {member_raw}"},
                json={"name": "Unauthorized Team"},
            )
            assert forbidden.status_code == 403

            # 6. Admin revokes the member key -> subsequent use returns 401
            revoke = await client.delete(
                f"/admin/keys/{member_key_id}",
                headers={"Authorization": f"Bearer {key_a}"},
            )
            assert revoke.status_code == 204

            revoked_call = await client.get(
                "/admin/teams",
                headers={"Authorization": f"Bearer {member_raw}"},
            )
            assert revoked_call.status_code == 401

        # 7. Direct Postgres RLS check as unprivileged `app_user`
        async with session_factory() as s:
            await s.execute(text("SET LOCAL ROLE app_user"))
            await set_tenant_context(s, org_b_id)
            rows = (await s.execute(text("SELECT id FROM teams"))).fetchall()
            assert rows == []

        # 8. Append-only audit_logs immutability check (UPDATE and DELETE must fail)
        async with session_factory() as s:
            await set_tenant_context(s, org_a_id)
            with pytest.raises(DBAPIError, match="append-only"):
                await s.execute(
                    text("UPDATE audit_logs SET action = 'tampered' WHERE org_id = :org_id"),
                    {"org_id": str(org_a_id)},
                )
            await s.rollback()

        async with session_factory() as s:
            await set_tenant_context(s, org_a_id)
            with pytest.raises(DBAPIError, match="append-only"):
                await s.execute(
                    text("DELETE FROM audit_logs WHERE org_id = :org_id"),
                    {"org_id": str(org_a_id)},
                )
            await s.rollback()
    finally:
        # Clean up test orgs (disable trigger temporarily? No, CASCADE from organizations
        # would trigger DELETE on audit_logs, so clean non-audit tables only).
        async with session_factory() as s:
            for org_id in (locals().get("org_a_id"), locals().get("org_b_id")):
                if org_id is not None:
                    await set_tenant_context(s, org_id)
                    await s.execute(
                        text("DELETE FROM provider_credentials WHERE org_id = :id"),
                        {"id": str(org_id)},
                    )
                    await s.execute(
                        text("DELETE FROM api_keys WHERE org_id = :id"),
                        {"id": str(org_id)},
                    )
                    await s.execute(
                        text("DELETE FROM teams WHERE org_id = :id"),
                        {"id": str(org_id)},
                    )
            await s.commit()
        await engine.dispose()
        # Keep imports used for type-checking clarity
        assert AuditLog.__tablename__ == "audit_logs"
        assert Organization.__tablename__ == "organizations"
        assert ProviderCredential.__tablename__ == "provider_credentials"
        assert Team.__tablename__ == "teams"
