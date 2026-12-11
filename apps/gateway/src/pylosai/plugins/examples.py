"""Two example guardrail plugins demonstrating the GuardrailPlugin hook interface."""

import re

from pylosai.plugins.base import GuardrailPlugin, GuardrailResult

_SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
)


class SecretLeakGuardrail(GuardrailPlugin):
    """Redacts accidental API keys or cloud credentials in prompts and outputs."""

    name = "secret_leak_guardrail"

    def _redact(self, text: str) -> tuple[str, int]:
        count = 0
        updated = text
        for pattern in _SECRET_PATTERNS:
            updated, n = pattern.subn("<REDACTED_SECRET>", updated)
            count += n
        return updated, count

    async def check_input(self, text: str) -> GuardrailResult:
        updated, count = self._redact(text)
        if count > 0:
            return GuardrailResult(
                allowed=True,
                modified_text=updated,
                rule_name=self.name,
                metadata={"redacted_count": str(count)},
            )
        return GuardrailResult(allowed=True, rule_name=self.name)

    async def check_output(self, text: str) -> GuardrailResult:
        return await self.check_input(text)


class WordCountLimitPlugin(GuardrailPlugin):
    """Blocks prompts that exceed a configurable maximum word count."""

    name = "word_count_limit"

    def __init__(self, *, max_words: int = 2000) -> None:
        self._max_words = max_words

    async def check_input(self, text: str) -> GuardrailResult:
        word_count = len(text.split())
        if word_count > self._max_words:
            return GuardrailResult(
                allowed=False,
                reason=f"Input exceeds maximum of {self._max_words} words (got {word_count}).",
                rule_name=self.name,
            )
        return GuardrailResult(allowed=True, rule_name=self.name)
