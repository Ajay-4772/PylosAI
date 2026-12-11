"""FastAPI authentication, role, and tenant-isolation dependencies."""

import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Header, Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pylosai.auth.crypto import hash_api_key
from pylosai.core.errors import GatewayError
from pylosai.db.models import APIKey, User
from pylosai.db.session import set_tenant_context


class AuthenticationError(GatewayError):
    """Raised when an API key or admin credential is missing or invalid."""

    def __init__(self, message: str = "Invalid or missing API key.") -> None:
        super().__init__(
            message,
            status_code=401,
            error_type="authentication_error",
            code="invalid_api_key",
        )


class PermissionDeniedError(GatewayError):
    """Raised when the caller lacks the required role or scope."""

    def __init__(self, message: str = "Insufficient permissions.") -> None:
        super().__init__(
            message,
            status_code=403,
            error_type="permission_error",
            code="insufficient_permissions",
        )


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Authenticated caller identity and tenant context."""

    org_id: uuid.UUID
    team_id: uuid.UUID | None
    user_id: uuid.UUID | None
    key_id: uuid.UUID
    role: str
    scopes: tuple[str, ...]


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield an async database session from app.state.session_factory."""
    factory: async_sessionmaker[AsyncSession] | None = getattr(
        request.app.state, "session_factory", None
    )
    if factory is None:
        raise GatewayError(
            "Database session factory is not configured.",
            status_code=503,
            error_type="service_unavailable",
            code="db_unavailable",
        )
    async with factory() as session:
        yield session


async def require_api_key(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    authorization: Annotated[str | None, Header()] = None,
) -> AuthContext:
    """Validate Bearer API key, enforce expiry/revocation, and bind RLS tenant context."""
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthenticationError("Missing Bearer API key.")

    raw_key = authorization.removeprefix("Bearer ").strip()
    if not raw_key:
        raise AuthenticationError("Empty Bearer API key.")

    digest = hash_api_key(raw_key)
    stmt = select(APIKey).where(APIKey.key_hash == digest)
    result = await session.execute(stmt)
    api_key = result.scalar_one_or_none()

    if api_key is None or api_key.revoked_at is not None:
        raise AuthenticationError("API key is invalid or revoked.")

    if api_key.expires_at is not None and api_key.expires_at <= datetime.now(UTC):
        raise AuthenticationError("API key has expired.")

    role = "member"
    if api_key.created_by is not None:
        user_res = await session.execute(select(User).where(User.id == api_key.created_by))
        user = user_res.scalar_one_or_none()
        if user is None or not user.is_active:
            raise AuthenticationError("API key owner is inactive.")
        role = user.role

    await session.execute(text("SET LOCAL ROLE app_user"))
    await set_tenant_context(session, api_key.org_id)

    return AuthContext(
        org_id=api_key.org_id,
        team_id=api_key.team_id,
        user_id=api_key.created_by,
        key_id=api_key.id,
        role=role,
        scopes=tuple(api_key.scopes),
    )


def require_role(
    *allowed_roles: str,
) -> Callable[[AuthContext], Coroutine[Any, Any, AuthContext]]:
    """Dependency factory enforcing that the caller holds one of the allowed roles."""

    async def _check(ctx: Annotated[AuthContext, Depends(require_api_key)]) -> AuthContext:
        if ctx.role not in allowed_roles:
            raise PermissionDeniedError(
                f"Role '{ctx.role}' is not permitted; requires one of {allowed_roles}."
            )
        return ctx

    return _check


def require_scope(
    scope: str,
) -> Callable[[AuthContext], Coroutine[Any, Any, AuthContext]]:
    """Dependency factory enforcing that the API key includes a required scope."""

    async def _check(ctx: Annotated[AuthContext, Depends(require_api_key)]) -> AuthContext:
        if scope not in ctx.scopes and "*" not in ctx.scopes:
            raise PermissionDeniedError(f"Missing required scope '{scope}'.")
        return ctx

    return _check
