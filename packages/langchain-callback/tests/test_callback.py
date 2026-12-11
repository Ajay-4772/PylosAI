"""Tests for PylosAICostCallback."""

import pytest

from pylosai_langchain import PylosAICostCallback


def test_callback_accumulates_tokens_cost_and_errors() -> None:
    """Callback should accumulate token counts, USD cost, and error counts."""
    cb = PylosAICostCallback(input_per_1m_usd=2.0, output_per_1m_usd=6.0)
    cb.on_llm_end(
        {
            "llm_output": {
                "token_usage": {"prompt_tokens": 500_000, "completion_tokens": 500_000}
            }
        }
    )
    assert cb.total_calls == 1
    assert cb.prompt_tokens == 500_000
    assert cb.completion_tokens == 500_000
    assert cb.total_cost_usd == pytest.approx(4.0)

    cb.on_llm_error(RuntimeError("upstream failure"))
    assert cb.total_errors == 1
