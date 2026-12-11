"""Per-provider async circuit breaker (CLOSED -> OPEN -> HALF_OPEN)."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum


class CircuitState(StrEnum):
    """Circuit breaker states."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass(slots=True)
class _ProviderCircuit:
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    opened_at: float = 0.0


class CircuitBreaker:
    """Tracks per-provider failures and short-circuits requests when a provider is unhealthy."""

    def __init__(
        self,
        *,
        failure_threshold: int = 5,
        recovery_timeout_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout_seconds
        self._clock = clock
        self._circuits: dict[str, _ProviderCircuit] = {}

    def _get(self, provider_name: str) -> _ProviderCircuit:
        if provider_name not in self._circuits:
            self._circuits[provider_name] = _ProviderCircuit()
        return self._circuits[provider_name]

    def state_of(self, provider_name: str) -> CircuitState:
        """Return the current effective state for a provider."""
        circuit = self._get(provider_name)
        if (
            circuit.state is CircuitState.OPEN
            and (self._clock() - circuit.opened_at) >= self._recovery_timeout
        ):
            circuit.state = CircuitState.HALF_OPEN
        return circuit.state

    def allow_request(self, provider_name: str) -> bool:
        """Return True if a request to this provider is currently permitted."""
        return self.state_of(provider_name) is not CircuitState.OPEN

    def record_success(self, provider_name: str) -> None:
        """Reset failure tracking and close the circuit."""
        circuit = self._get(provider_name)
        circuit.state = CircuitState.CLOSED
        circuit.failure_count = 0
        circuit.opened_at = 0.0

    def record_failure(self, provider_name: str) -> None:
        """Record an upstream failure and open the circuit when threshold is reached."""
        circuit = self._get(provider_name)
        if circuit.state is CircuitState.HALF_OPEN:
            circuit.state = CircuitState.OPEN
            circuit.opened_at = self._clock()
            circuit.failure_count = self._failure_threshold
            return

        circuit.failure_count += 1
        if circuit.failure_count >= self._failure_threshold:
            circuit.state = CircuitState.OPEN
            circuit.opened_at = self._clock()
