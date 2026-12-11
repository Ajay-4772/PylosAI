"""Framework-agnostic LangChain & LlamaIndex token/cost callback handler."""

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class PylosAICostCallback:
    """Tracks prompt/completion tokens and estimated USD cost across LLM calls."""

    input_per_1m_usd: float = 0.0
    output_per_1m_usd: float = 0.0
    total_calls: int = 0
    total_errors: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_cost_usd: float = 0.0

    def on_llm_end(self, response: Any, **_kwargs: Any) -> None:
        """Record token usage from a LangChain LLMResult or dict response."""
        self.total_calls += 1
        llm_output: dict[str, Any] = {}
        if isinstance(response, dict):
            llm_output = response.get("llm_output") or response
        elif hasattr(response, "llm_output"):
            llm_output = response.llm_output or {}

        usage = llm_output.get("token_usage") or llm_output.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens", 0))
        out_tok = int(usage.get("completion_tokens", 0))
        self.record_tokens(prompt_tokens=in_tok, completion_tokens=out_tok)

    def on_llm_error(self, _error: BaseException, **_kwargs: Any) -> None:
        """Increment error counter when an LLM call fails."""
        self.total_errors += 1

    def record_tokens(self, *, prompt_tokens: int, completion_tokens: int) -> None:
        """Accumulate tokens and compute cost (also usable from LlamaIndex hooks)."""
        self.prompt_tokens += max(0, prompt_tokens)
        self.completion_tokens += max(0, completion_tokens)
        cost = (
            max(0, prompt_tokens) * self.input_per_1m_usd
            + max(0, completion_tokens) * self.output_per_1m_usd
        ) / 1_000_000.0
        self.total_cost_usd += cost
