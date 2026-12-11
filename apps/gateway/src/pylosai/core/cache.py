"""Two-tier response caching: exact match (Redis) and semantic similarity (pgvector)."""

import contextlib
import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pylosai.db.models import SemanticCacheEntry
from pylosai.db.session import set_tenant_context
from pylosai.providers.schemas import ChatCompletionRequest, ChatCompletionResponse

CacheStatus = Literal["HIT-EXACT", "HIT-SEMANTIC", "MISS", "BYPASS"]
EmbedderFn = Callable[[str], Awaitable[list[float]]]


@dataclass(frozen=True, slots=True)
class CacheLookupResult:
    """Result of a cache lookup."""

    status: CacheStatus
    response: ChatCompletionResponse | None = None


def should_bypass_cache(headers: Mapping[str, str]) -> bool:
    """Return True if request headers instruct the gateway to skip cache lookup."""
    lowered = {k.lower(): v.lower() for k, v in headers.items()}
    if lowered.get("x-pylosai-cache") == "bypass":
        return True
    cache_control = lowered.get("cache-control", "")
    return "no-cache" in cache_control or "no-store" in cache_control


def normalize_request_hash(org_id: uuid.UUID, request: ChatCompletionRequest) -> str:
    """Compute a deterministic SHA-256 hash of all response-affecting request fields."""
    canonical = {
        "org_id": str(org_id),
        "model": request.model,
        "messages": [m.model_dump(exclude_none=True) for m in request.messages],
        "temperature": request.temperature,
        "top_p": request.top_p,
        "max_tokens": request.max_tokens,
        "stop": request.stop,
        "tools": request.tools,
        "tool_choice": request.tool_choice,
        "response_format": request.response_format,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _system_prompt_hash(request: ChatCompletionRequest) -> str:
    system_msgs = [
        m.model_dump(exclude_none=True)
        for m in request.messages
        if m.role in ("system", "developer")
    ]
    encoded = json.dumps(system_msgs, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _user_prompt_text(request: ChatCompletionRequest) -> str:
    parts: list[str] = []
    for msg in request.messages:
        if msg.role not in ("system", "developer") and isinstance(msg.content, str):
            parts.append(f"{msg.role}: {msg.content}")
    return "\n".join(parts)


class ResponseCache:
    """Two-tier exact (Redis) + semantic (pgvector) cache with false-hit guards."""

    def __init__(
        self,
        *,
        redis_client: Redis | None = None,
        ttl_seconds: int = 3600,
        similarity_threshold: float = 0.95,
    ) -> None:
        self._redis = redis_client
        self._ttl = ttl_seconds
        self._threshold = similarity_threshold

    async def lookup(
        self,
        *,
        org_id: uuid.UUID,
        request: ChatCompletionRequest,
        headers: Mapping[str, str] | None = None,
        session: AsyncSession | None = None,
        embedder: EmbedderFn | None = None,
    ) -> CacheLookupResult:
        """Check exact Redis cache first, then pgvector semantic cache."""
        if headers and should_bypass_cache(headers):
            return CacheLookupResult(status="BYPASS")

        req_hash = normalize_request_hash(org_id, request)

        # 1. Exact cache lookup in Redis
        if self._redis is not None:
            try:
                cached_raw = await self._redis.get(f"pylosai:cache:exact:{req_hash}")
                if cached_raw is not None:
                    decoded = (
                        cached_raw.decode("utf-8")
                        if isinstance(cached_raw, (bytes, bytearray))
                        else str(cached_raw)
                    )
                    return CacheLookupResult(
                        status="HIT-EXACT",
                        response=ChatCompletionResponse.model_validate_json(decoded),
                    )
            except RedisError:
                pass

        # 2. Semantic cache lookup in pgvector (only for non-tool, text prompts)
        if session is not None and embedder is not None and request.tools is None:
            prompt_text = _user_prompt_text(request)
            if prompt_text:
                query_vec = await embedder(prompt_text)
                await set_tenant_context(session, org_id)
                temp_bucket = round(request.temperature or 0.0, 2)
                sys_hash = _system_prompt_hash(request)
                now = datetime.now(UTC)
                distance_expr = SemanticCacheEntry.embedding.cosine_distance(query_vec)

                stmt = (
                    select(SemanticCacheEntry, distance_expr.label("distance"))
                    .where(
                        SemanticCacheEntry.org_id == org_id,
                        SemanticCacheEntry.model == request.model,
                        SemanticCacheEntry.temperature_bucket == temp_bucket,
                        SemanticCacheEntry.system_hash == sys_hash,
                        SemanticCacheEntry.expires_at > now,
                    )
                    .order_by(distance_expr)
                    .limit(1)
                )
                row = (await session.execute(stmt)).first()
                if row is not None:
                    entry, distance = row
                    similarity = 1.0 - float(distance)
                    if similarity >= self._threshold:
                        return CacheLookupResult(
                            status="HIT-SEMANTIC",
                            response=ChatCompletionResponse.model_validate(entry.response_json),
                        )

        return CacheLookupResult(status="MISS")

    async def store(
        self,
        *,
        org_id: uuid.UUID,
        request: ChatCompletionRequest,
        response: ChatCompletionResponse,
        session: AsyncSession | None = None,
        embedder: EmbedderFn | None = None,
    ) -> None:
        """Store response in exact Redis cache and optionally semantic pgvector cache."""
        req_hash = normalize_request_hash(org_id, request)

        if self._redis is not None:
            with contextlib.suppress(RedisError):
                await self._redis.set(
                    f"pylosai:cache:exact:{req_hash}",
                    response.model_dump_json(),
                    ex=self._ttl,
                )

        if session is not None and embedder is not None and request.tools is None:
            prompt_text = _user_prompt_text(request)
            if prompt_text:
                vec = await embedder(prompt_text)
                await set_tenant_context(session, org_id)
                entry = SemanticCacheEntry(
                    org_id=org_id,
                    model=request.model,
                    temperature_bucket=round(request.temperature or 0.0, 2),
                    system_hash=_system_prompt_hash(request),
                    prompt_hash=req_hash,
                    embedding=vec,
                    response_json=response.model_dump(mode="json"),
                    expires_at=datetime.now(UTC) + timedelta(seconds=self._ttl),
                )
                session.add(entry)
                await session.commit()
