"""Abstract plugin hook interface for custom input/output guardrails."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class GuardrailResult:
    """Outcome of a single guardrail check."""

    allowed: bool = True
    reason: str | None = None
    modified_text: str | None = None
    rule_name: str = ""
    metadata: dict[str, str] = field(default_factory=dict)


class GuardrailPlugin(ABC):
    """Base class for user-defined input and output guardrail plugins."""

    name: str

    @abstractmethod
    async def check_input(self, text: str) -> GuardrailResult:
        """Inspect or transform user input before it reaches the LLM."""

    async def check_output(self, text: str) -> GuardrailResult:
        """Inspect or transform model output before returning to the caller."""
        return GuardrailResult(allowed=True, rule_name=self.name)
