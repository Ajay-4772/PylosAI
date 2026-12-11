"""User signup, login, session token rotation, and logout endpoints."""

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pylosai.auth.crypto import generate_api_key, hash_api_key
from pylosai.auth.dependencies import AuthenticationError, get_db_session
from pylosai.auth.passwords import hash_password, verify_password
from pylosai.core.errors import GatewayError
from pylosai.db.models import APIKey, AuditLog, Organization, User, UserSession
from pylosai.db.session import set_tenant_context

router = APIRouter(prefix="/auth", tags=["auth"])


class SignupRequest(BaseModel):
    """Self-serve organization and admin user registration."""

    org_name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Email + password login request."""

    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """Session refresh token rotation payload."""

    refresh_token: str = Field(min_length=16)


class AuthSessionResponse(BaseModel):
    """Authenticated session response with API key and rotatable refresh token."""

    org_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    role: str
    api_key: str | None = None
    refresh_token: str
    expires_at: datetime


@router.post("/signup", response_model=AuthSessionResponse, status_code=201)
async def signup(
    payload: SignupRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AuthSessionResponse:
    """Register a new organization, admin user, initial API key, and session."""
    existing = (
        await session.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if existing is not None:
        raise GatewayError(
            "An account with this email already exists.",
            status_code=409,
            error_type="invalid_request_error",
            code="email_already_exists",
        )

    slug = f"{payload.org_name.lower().replace(' ', '-')[:40]}-{uuid.uuid4().hex[:6]}"
    org = Organization(name=payload.org_name, slug=slug)
    session.add(org)
    await session.flush()

    await set_tenant_context(session, org.id)
    user = User(
        org_id=org.id,
        email=payload.email.lower(),
        role="admin",
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    session.add(user)
    await session.flush()

    raw_key, key_prefix, key_hash = generate_api_key()
    session.add(
        APIKey(
            org_id=org.id,
            created_by=user.id,
            name="dashboard-session-key",
            key_prefix=key_prefix,
            key_hash=key_hash,
            scopes=["*"],
        )
    )

    refresh_raw = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(days=7)
    session.add(
        UserSession(
            org_id=org.id,
            user_id=user.id,
            refresh_token_hash=hash_api_key(refresh_raw),
            expires_at=expires_at,
        )
    )
    session.add(
        AuditLog(
            org_id=org.id,
            actor_user_id=user.id,
            action="auth.signup",
            target_type="user",
            target_id=str(user.id),
            metadata_={"email": user.email},
        )
    )
    await session.commit()
    return AuthSessionResponse(
        org_id=org.id,
        user_id=user.id,
        email=user.email,
        role=user.role,
        api_key=raw_key,
        refresh_token=refresh_raw,
        expires_at=expires_at,
    )


@router.post("/login", response_model=AuthSessionResponse)
async def login(
    payload: LoginRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AuthSessionResponse:
    """Verify email/password and issue a fresh session key and refresh token."""
    user = (
        await session.execute(
            select(User).where(
                User.email == payload.email.lower(),
                User.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if (
        user is None
        or not user.is_active
        or user.password_hash is None
        or not verify_password(payload.password, user.password_hash)
    ):
        raise AuthenticationError("Invalid email or password.")

    await set_tenant_context(session, user.org_id)
    raw_key, key_prefix, key_hash = generate_api_key()
    session.add(
        APIKey(
            org_id=user.org_id,
            created_by=user.id,
            name="dashboard-login-key",
            key_prefix=key_prefix,
            key_hash=key_hash,
            scopes=["*"],
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )

    refresh_raw = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(days=7)
    session.add(
        UserSession(
            org_id=user.org_id,
            user_id=user.id,
            refresh_token_hash=hash_api_key(refresh_raw),
            expires_at=expires_at,
        )
    )
    session.add(
        AuditLog(
            org_id=user.org_id,
            actor_user_id=user.id,
            action="auth.login",
            target_type="user",
            target_id=str(user.id),
        )
    )
    await session.commit()
    return AuthSessionResponse(
        org_id=user.org_id,
        user_id=user.id,
        email=user.email,
        role=user.role,
        api_key=raw_key,
        refresh_token=refresh_raw,
        expires_at=expires_at,
    )


@router.post("/refresh", response_model=AuthSessionResponse)
async def refresh_session(
    payload: RefreshRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AuthSessionResponse:
    """Rotate a refresh token, revoking the old one and issuing a new session."""
    digest = hash_api_key(payload.refresh_token)
    existing = (
        await session.execute(select(UserSession).where(UserSession.refresh_token_hash == digest))
    ).scalar_one_or_none()

    if (
        existing is None
        or existing.revoked_at is not None
        or existing.expires_at <= datetime.now(UTC)
    ):
        raise AuthenticationError("Refresh token is invalid or expired.")

    user = (
        await session.execute(select(User).where(User.id == existing.user_id))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AuthenticationError("User account is inactive.")

    await set_tenant_context(session, user.org_id)
    existing.revoked_at = datetime.now(UTC)

    raw_key, key_prefix, key_hash = generate_api_key()
    session.add(
        APIKey(
            org_id=user.org_id,
            created_by=user.id,
            name="dashboard-refreshed-key",
            key_prefix=key_prefix,
            key_hash=key_hash,
            scopes=["*"],
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )

    new_refresh = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(days=7)
    session.add(
        UserSession(
            org_id=user.org_id,
            user_id=user.id,
            refresh_token_hash=hash_api_key(new_refresh),
            expires_at=expires_at,
        )
    )
    await session.commit()
    return AuthSessionResponse(
        org_id=user.org_id,
        user_id=user.id,
        email=user.email,
        role=user.role,
        api_key=raw_key,
        refresh_token=new_refresh,
        expires_at=expires_at,
    )
