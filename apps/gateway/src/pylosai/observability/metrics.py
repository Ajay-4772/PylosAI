"""Prometheus metrics registry for PylosAI Gateway."""

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUEST_COUNT = Counter(
    "pylosai_requests_total",
    "Total LLM gateway requests",
    ["provider", "model", "status_code"],
)

REQUEST_LATENCY = Histogram(
    "pylosai_request_duration_seconds",
    "Gateway request latency in seconds",
    ["provider", "model"],
)

TOKEN_COUNT = Counter(
    "pylosai_tokens_total",
    "Total tokens processed by PylosAI",
    ["provider", "model", "token_type"],
)

CACHE_EVENTS = Counter(
    "pylosai_cache_events_total",
    "Cache lookup outcomes",
    ["status"],
)


def record_request_metrics(
    *,
    provider: str,
    model: str,
    status_code: int,
    latency_seconds: float,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    cache_status: str = "MISS",
) -> None:
    """Update Prometheus counters and histograms for a completed request."""
    REQUEST_COUNT.labels(provider=provider, model=model, status_code=str(status_code)).inc()
    REQUEST_LATENCY.labels(provider=provider, model=model).observe(max(0.0, latency_seconds))
    if prompt_tokens > 0:
        TOKEN_COUNT.labels(provider=provider, model=model, token_type="prompt").inc(prompt_tokens)
    if completion_tokens > 0:
        TOKEN_COUNT.labels(provider=provider, model=model, token_type="completion").inc(
            completion_tokens
        )
    CACHE_EVENTS.labels(status=cache_status).inc()


def render_prometheus_metrics() -> tuple[bytes, str]:
    """Return Prometheus exposition payload and content type."""
    return generate_latest(), CONTENT_TYPE_LATEST
