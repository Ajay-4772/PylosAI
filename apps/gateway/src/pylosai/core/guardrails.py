"""Input/output guardrails: PII masking, injection heuristics, blocklists, and plugins."""

import re
from dataclasses import dataclass, field

from pylosai.core.errors import GatewayError
from pylosai.plugins.base import GuardrailPlugin

_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("CARD", re.compile(r"\b(?:\d[ -]*?){13,16}\b")),
    ("AADHAAR", re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("PHONE", re.compile(r"(?<!\w)(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")),
)

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?prior\s+rules", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(?:DAN|jailbroken)", re.IGNORECASE),
)


class GuardrailBlockedError(GatewayError):
    """Raised when a request or response violates a guardrail policy."""

    def __init__(self, message: str, *, rule: str) -> None:
        super().__init__(
            message,
            status_code=400,
            error_type="invalid_request_error",
            code=f"guardrail_{rule}",
        )
        self.rule = rule


@dataclass(slots=True)
class PIIMaskingSession:
    """Holds reversible placeholder-to-original PII mappings for one request."""

    placeholders: dict[str, str] = field(default_factory=dict)
    _counters: dict[str, int] = field(default_factory=dict)

    def mask(self, text: str) -> str:
        """Replace detected PII with deterministic placeholders like <EMAIL_1>."""
        masked = text
        for label, pattern in _PII_PATTERNS:

            def _replace(match: re.Match[str], tag: str = label) -> str:
                original = match.group(0)
                idx = self._counters.get(tag, 0) + 1
                self._counters[tag] = idx
                token = f"<{tag}_{idx}>"
                self.placeholders[token] = original
                return token

            masked = pattern.sub(_replace, masked)
        return masked

    def unmask(self, text: str) -> str:
        """Restore placeholders in model output back to original values."""
        restored = text
        for token, original in self.placeholders.items():
            restored = restored.replace(token, original)
        return restored


@dataclass(frozen=True, slots=True)
class GuardrailConfig:
    """Configuration for built-in guardrail checks."""

    mask_pii: bool = True
    restore_pii_in_output: bool = True
    block_prompt_injection: bool = True
    blocked_terms: tuple[str, ...] = ()
    max_input_chars: int = 100_000
    max_output_tokens: int = 16_384


class GuardrailPipeline:
    """Runs built-in safety checks and custom GuardrailPlugin hooks."""

    def __init__(
        self,
        config: GuardrailConfig | None = None,
        *,
        plugins: list[GuardrailPlugin] | None = None,
    ) -> None:
        self._config = config or GuardrailConfig()
        self._plugins = plugins or []

    async def process_input(
        self,
        text: str,
        *,
        max_tokens: int | None = None,
    ) -> tuple[str, PIIMaskingSession]:
        """Validate and optionally mask input text; raises GuardrailBlockedError if blocked."""
        if len(text) > self._config.max_input_chars:
            raise GuardrailBlockedError(
                f"Input exceeds max_input_chars ({self._config.max_input_chars}).",
                rule="max_input_chars",
            )
        if max_tokens is not None and max_tokens > self._config.max_output_tokens:
            raise GuardrailBlockedError(
                f"max_tokens ({max_tokens}) exceeds limit ({self._config.max_output_tokens}).",
                rule="max_output_tokens",
            )

        lowered = text.lower()
        for term in self._config.blocked_terms:
            if term.lower() in lowered:
                raise GuardrailBlockedError(
                    "Input contains a blocked term.",
                    rule="blocked_term",
                )

        if self._config.block_prompt_injection:
            for pattern in _INJECTION_PATTERNS:
                if pattern.search(text):
                    raise GuardrailBlockedError(
                        "Potential prompt-injection pattern detected.",
                        rule="prompt_injection",
                    )

        pii_session = PIIMaskingSession()
        current = pii_session.mask(text) if self._config.mask_pii else text

        for plugin in self._plugins:
            result = await plugin.check_input(current)
            if not result.allowed:
                raise GuardrailBlockedError(
                    result.reason or f"Blocked by plugin '{plugin.name}'.",
                    rule=plugin.name,
                )
            if result.modified_text is not None:
                current = result.modified_text

        return current, pii_session

    async def process_output(self, text: str, pii_session: PIIMaskingSession) -> str:
        """Run output plugins and optionally restore masked PII placeholders."""
        current = text
        for plugin in self._plugins:
            result = await plugin.check_output(current)
            if not result.allowed:
                raise GuardrailBlockedError(
                    result.reason or f"Output blocked by plugin '{plugin.name}'.",
                    rule=plugin.name,
                )
            if result.modified_text is not None:
                current = result.modified_text

        if self._config.restore_pii_in_output:
            current = pii_session.unmask(current)
        return current
