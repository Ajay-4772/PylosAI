"""OpenTelemetry tracer configuration."""

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider


def configure_tracing(service_name: str = "pylosai-gateway") -> trace.Tracer:
    """Configure an OpenTelemetry TracerProvider and return the gateway tracer."""
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    trace.set_tracer_provider(provider)
    return trace.get_tracer(service_name)


def get_tracer() -> trace.Tracer:
    """Return the active PylosAI OpenTelemetry tracer."""
    return trace.get_tracer("pylosai-gateway")
