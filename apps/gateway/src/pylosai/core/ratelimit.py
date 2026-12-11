"""Atomic Redis Lua token-bucket rate limiter (RPM and TPM per key, team, model)."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError

from pylosai.core.errors import GatewayError

# Atomic token-bucket Lua script.
# KEYS[1] = bucket key
# ARGV[1] = capacity (max burst, equal to per-minute limit)
# ARGV[2] = refill_rate (tokens per second = limit / 60.0)
# ARGV[3] = requested_tokens (1 for RPM, token count for TPM)
# ARGV[4] = now_seconds (float)
# ARGV[5] = ttl_seconds (int)
# Returns: {allowed (1 or 0), remaining_tokens (int), retry_after_seconds (string/float)}
_TOKEN_BUCKET_LUA = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local requested = tonumber(ARGV[3])
local now = tonumber(ARGV[4])
local ttl = tonumber(ARGV[5])

local data = redis.call("HMGET", key, "tokens", "last_refill")
local tokens = tonumber(data[1])
local last_refill = tonumber(data[2])

if tokens == nil then
    tokens = capacity
    last_refill = now
else
    local elapsed = math.max(0, now - last_refill)
    tokens = math.min(capacity, tokens + (elapsed * rate))
    last_refill = now
end

if tokens >= requested then
    tokens = tokens - requested
    redis.call("HSET", key, "tokens", tokens, "last_refill", last_refill)
    redis.call("EXPIRE", key, ttl)
    return {1, math.floor(tokens), "0"}
else
    local deficit = requested - tokens
    local retry_after = deficit / rate
    redis.call("HSET", key, "tokens", tokens, "last_refill", last_refill)
    redis.call("EXPIRE", key, ttl)
    return {0, math.floor(tokens), tostring(retry_after)}
end
"""


class RateLimitError(GatewayError):
    """Raised when an RPM or TPM token bucket is exhausted."""

    def __init__(self, message: str, *, retry_after: float) -> None:
        super().__init__(
            message,
            status_code=429,
            error_type="rate_limit_error",
            code="rate_limit_exceeded",
        )
        self.retry_after = max(1, int(retry_after) + 1)


@dataclass(frozen=True, slots=True)
class RateLimitRule:
    """Rate limit configuration for a single scope."""

    scope_type: str  # "key" | "team" | "model"
    scope_id: str
    rpm_limit: int
    tpm_limit: int


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    """Outcome of a rate limit check."""

    allowed: bool
    remaining_rpm: int
    remaining_tpm: int


class RateLimiter:
    """Redis-backed atomic token-bucket rate limiter."""

    def __init__(
        self,
        redis_client: Redis,
        *,
        fail_open: bool = True,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._redis = redis_client
        self._fail_open = fail_open
        self._clock = clock
        self._script = self._redis.register_script(_TOKEN_BUCKET_LUA)

    async def _consume(
        self,
        bucket_key: str,
        *,
        limit_per_minute: int,
        cost: int,
    ) -> tuple[bool, int, float]:
        if limit_per_minute <= 0:
            return False, 0, 60.0
        rate = limit_per_minute / 60.0
        now = self._clock()
        result = await self._script(
            keys=[bucket_key],
            args=[limit_per_minute, rate, cost, now, 120],
        )
        allowed = int(result[0]) == 1
        remaining = int(result[1])
        retry_after = float(result[2])
        return allowed, remaining, retry_after

    async def check_and_consume(
        self,
        rules: list[RateLimitRule],
        *,
        estimated_tokens: int = 1,
    ) -> RateLimitResult:
        """Enforce RPM and TPM across all matching scopes (key, team, model)."""
        min_rpm = 999_999_999
        min_tpm = 999_999_999
        safe_tokens = max(1, estimated_tokens)

        try:
            for rule in rules:
                rpm_key = f"pylosai:rl:rpm:{rule.scope_type}:{rule.scope_id}"
                ok_rpm, rem_rpm, retry_rpm = await self._consume(
                    rpm_key, limit_per_minute=rule.rpm_limit, cost=1
                )
                if not ok_rpm:
                    raise RateLimitError(
                        f"RPM limit exceeded for {rule.scope_type} '{rule.scope_id}'.",
                        retry_after=retry_rpm,
                    )
                min_rpm = min(min_rpm, rem_rpm)

                tpm_key = f"pylosai:rl:tpm:{rule.scope_type}:{rule.scope_id}"
                ok_tpm, rem_tpm, retry_tpm = await self._consume(
                    tpm_key, limit_per_minute=rule.tpm_limit, cost=safe_tokens
                )
                if not ok_tpm:
                    raise RateLimitError(
                        f"TPM limit exceeded for {rule.scope_type} '{rule.scope_id}'.",
                        retry_after=retry_tpm,
                    )
                min_tpm = min(min_tpm, rem_tpm)
        except RedisError as exc:
            if self._fail_open:
                return RateLimitResult(allowed=True, remaining_rpm=-1, remaining_tpm=-1)
            raise GatewayError(
                f"Rate limiter backend unavailable: {exc}",
                status_code=503,
                error_type="service_unavailable",
                code="rate_limiter_unavailable",
            ) from exc

        return RateLimitResult(allowed=True, remaining_rpm=min_rpm, remaining_tpm=min_tpm)
