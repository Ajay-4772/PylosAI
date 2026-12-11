"""Admin API endpoints for organizations, teams, API keys, and provider credentials."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pylosai.auth.crypto import derive_aes_key, encrypt_secret, generate_api_key
from pylosai.auth.dependencies import (
    AuthContext,
    AuthenticationError,
    get_db_session,
    require_role,
)
from pylosai.core.errors import GatewayError
from pylosai.db.models import (
    APIKey,
    AuditLog,
    Organization,
    ProviderCredential,
    Team,
    User,
)
from pylosai.db.session import set_tenant_context

router = APIRouter(prefix="/admin", tags=["admin"])


class BootstrapOrgRequest(BaseModel):
    """Payload to bootstrap a new organization, admin user, and initial API key."""

    org_name: str = Field(min_length=1, max_length=200)
    org_slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")
    admin_email: str = Field(min_length=3, max_length=320)


class BootstrapOrgResponse(BaseModel):
    """Response containing the created org ID and one-time raw admin API key."""

    org_id: uuid.UUID
    user_id: uuid.UUID
    api_key: str


class CreateTeamRequest(BaseModel):
    """Payload to create a team inside the caller's organization."""

    name: str = Field(min_length=1, max_length=200)


class TeamResponse(BaseModel):
    """Public team representation."""

    id: uuid.UUID
    org_id: uuid.UUID
    name: str


class CreateKeyRequest(BaseModel):
    """Payload to issue a new scoped API key."""

    name: str = Field(min_length=1, max_length=200)
    team_id: uuid.UUID | None = None
    scopes: list[str] = Field(default_factory=lambda: ["chat:write", "models:read"])
    expires_at: datetime | None = None


class CreateKeyResponse(BaseModel):
    """One-time response returning the raw API key."""

    id: uuid.UUID
    name: str
    key_prefix: str
    api_key: str
    scopes: list[str]


class KeySummaryResponse(BaseModel):
    """Safe API key metadata (never includes raw key or hash)."""

    id: uuid.UUID
    name: str
    key_prefix: str
    scopes: list[str]
    expires_at: datetime | None
    revoked_at: datetime | None


class CreateProviderCredentialRequest(BaseModel):
    """Payload to store an encrypted upstream provider credential."""

    provider_name: Literal["openai", "anthropic", "gemini", "groq", "ollama", "generic"]
    label: str = Field(min_length=1, max_length=200)
    api_key: str = Field(min_length=1)


class ProviderCredentialResponse(BaseModel):
    """Safe provider credential metadata (never returns plaintext or ciphertext)."""

    id: uuid.UUID
    provider_name: str
    label: str
    is_active: bool


@router.post("/orgs", response_model=BootstrapOrgResponse, status_code=201)
async def bootstrap_organization(
    request: Request,
    payload: BootstrapOrgRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    x_bootstrap_secret: Annotated[str | None, Header()] = None,
) -> BootstrapOrgResponse:
    """Create an organization, initial admin user, and first API key."""
    expected = request.app.state.settings.secret_key.get_secret_value()
    if not x_bootstrap_secret or x_bootstrap_secret != expected:
        raise AuthenticationError("Invalid bootstrap secret.")

    org = Organization(name=payload.org_name, slug=payload.org_slug)
    session.add(org)
    await session.flush()

    await set_tenant_context(session, org.id)
    user = User(org_id=org.id, email=payload.admin_email, role="admin", is_active=True)
    session.add(user)
    await session.flush()

    raw_key, key_prefix, key_hash = generate_api_key()
    api_key = APIKey(
        org_id=org.id,
        created_by=user.id,
        name="initial-admin-key",
        key_prefix=key_prefix,
        key_hash=key_hash,
        scopes=["*"],
    )
    session.add(api_key)
    session.add(
        AuditLog(
            org_id=org.id,
            actor_user_id=user.id,
            action="org.bootstrap",
            target_type="organization",
            target_id=str(org.id),
            metadata_={"slug": org.slug},
        )
    )
    await session.commit()
    return BootstrapOrgResponse(org_id=org.id, user_id=user.id, api_key=raw_key)


@router.post("/teams", response_model=TeamResponse, status_code=201)
async def create_team(
    payload: CreateTeamRequest,
    ctx: Annotated[AuthContext, Depends(require_role("admin"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TeamResponse:
    """Create a new team within the authenticated organization."""
    await set_tenant_context(session, ctx.org_id)
    team = Team(org_id=ctx.org_id, name=payload.name)
    session.add(team)
    await session.flush()
    session.add(
        AuditLog(
            org_id=ctx.org_id,
            actor_user_id=ctx.user_id,
            action="team.create",
            target_type="team",
            target_id=str(team.id),
            metadata_={"name": team.name},
        )
    )
    await session.commit()
    return TeamResponse(id=team.id, org_id=team.org_id, name=team.name)


@router.get("/teams", response_model=list[TeamResponse])
async def list_teams(
    ctx: Annotated[AuthContext, Depends(require_role("admin", "member", "viewer"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[TeamResponse]:
    """List teams in the authenticated organization."""
    await set_tenant_context(session, ctx.org_id)
    result = await session.execute(select(Team).where(Team.org_id == ctx.org_id))
    return [TeamResponse(id=t.id, org_id=t.org_id, name=t.name) for t in result.scalars().all()]


@router.post("/keys", response_model=CreateKeyResponse, status_code=201)
async def create_api_key(
    payload: CreateKeyRequest,
    ctx: Annotated[AuthContext, Depends(require_role("admin", "member"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CreateKeyResponse:
    """Issue a new hashed API key."""
    await set_tenant_context(session, ctx.org_id)
    raw_key, key_prefix, key_hash = generate_api_key()
    key = APIKey(
        org_id=ctx.org_id,
        team_id=payload.team_id or ctx.team_id,
        created_by=ctx.user_id,
        name=payload.name,
        key_prefix=key_prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
        expires_at=payload.expires_at,
    )
    session.add(key)
    await session.flush()
    session.add(
        AuditLog(
            org_id=ctx.org_id,
            actor_user_id=ctx.user_id,
            action="api_key.create",
            target_type="api_key",
            target_id=str(key.id),
            metadata_={"key_prefix": key_prefix, "scopes": payload.scopes},
        )
    )
    await session.commit()
    return CreateKeyResponse(
        id=key.id,
        name=key.name,
        key_prefix=key.key_prefix,
        api_key=raw_key,
        scopes=list(key.scopes),
    )


@router.get("/keys", response_model=list[KeySummaryResponse])
async def list_api_keys(
    ctx: Annotated[AuthContext, Depends(require_role("admin", "member", "viewer"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[KeySummaryResponse]:
    """List API keys (metadata only) for the authenticated organization."""
    await set_tenant_context(session, ctx.org_id)
    result = await session.execute(select(APIKey).where(APIKey.org_id == ctx.org_id))
    return [
        KeySummaryResponse(
            id=k.id,
            name=k.name,
            key_prefix=k.key_prefix,
            scopes=list(k.scopes),
            expires_at=k.expires_at,
            revoked_at=k.revoked_at,
        )
        for k in result.scalars().all()
    ]


@router.delete("/keys/{key_id}", status_code=204)
async def revoke_api_key(
    key_id: uuid.UUID,
    ctx: Annotated[AuthContext, Depends(require_role("admin"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    """Revoke an API key."""
    await set_tenant_context(session, ctx.org_id)
    from datetime import UTC, datetime

    stmt = (
        update(APIKey)
        .where(APIKey.id == key_id, APIKey.org_id == ctx.org_id, APIKey.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
        .returning(APIKey.id)
    )
    res = await session.execute(stmt)
    if res.scalar_one_or_none() is None:
        raise GatewayError(
            "API key not found or already revoked.", status_code=404, code="not_found"
        )
    session.add(
        AuditLog(
            org_id=ctx.org_id,
            actor_user_id=ctx.user_id,
            action="api_key.revoke",
            target_type="api_key",
            target_id=str(key_id),
        )
    )
    await session.commit()


@router.post("/providers", response_model=ProviderCredentialResponse, status_code=201)
async def add_provider_credential(
    request: Request,
    payload: CreateProviderCredentialRequest,
    ctx: Annotated[AuthContext, Depends(require_role("admin"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProviderCredentialResponse:
    """Encrypt and store an upstream provider API key."""
    await set_tenant_context(session, ctx.org_id)
    aes_key = derive_aes_key(request.app.state.settings.secret_key.get_secret_value())
    ciphertext, nonce = encrypt_secret(payload.api_key, aes_key)
    cred = ProviderCredential(
        org_id=ctx.org_id,
        provider_name=payload.provider_name,
        label=payload.label,
        encrypted_api_key=ciphertext,
        nonce=nonce,
        is_active=True,
    )
    session.add(cred)
    await session.flush()
    session.add(
        AuditLog(
            org_id=ctx.org_id,
            actor_user_id=ctx.user_id,
            action="provider_credential.create",
            target_type="provider_credential",
            target_id=str(cred.id),
            metadata_={"provider_name": payload.provider_name, "label": payload.label},
        )
    )
    await session.commit()
    return ProviderCredentialResponse(
        id=cred.id,
        provider_name=cred.provider_name,
        label=cred.label,
        is_active=cred.is_active,
    )


@router.get("/providers", response_model=list[ProviderCredentialResponse])
async def list_provider_credentials(
    ctx: Annotated[AuthContext, Depends(require_role("admin", "member", "viewer"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ProviderCredentialResponse]:
    """List configured provider credentials (without secrets)."""
    await set_tenant_context(session, ctx.org_id)
    result = await session.execute(
        select(ProviderCredential).where(ProviderCredential.org_id == ctx.org_id)
    )
    return [
        ProviderCredentialResponse(
            id=c.id,
            provider_name=c.provider_name,
            label=c.label,
            is_active=c.is_active,
        )
        for c in result.scalars().all()
    ]
