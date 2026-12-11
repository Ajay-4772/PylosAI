"""Groq provider adapter (built on GenericOpenAIProvider)."""

import httpx

from pylosai.providers.generic import GenericOpenAIProvider

_GROQ_PREFIXES = ("groq/", "mixtral-", "llama-3.3-", "llama-3.1-")


class GroqProvider(GenericOpenAIProvider):
    """Adapter for Groq's OpenAI-compatible inference API."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        api_key: str,
        base_url: str = "https://api.groq.com/openai/v1",
        timeout: float = 60.0,
    ) -> None:
        super().__init__(
            client,
            base_url=base_url,
            api_key=api_key,
            model_prefixes=_GROQ_PREFIXES,
            provider_name="groq",
            timeout=timeout,
        )
