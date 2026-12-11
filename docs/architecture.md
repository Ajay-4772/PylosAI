# Architecture

## Request Lifecycle

```text
App / SDK / CLI
  -> 1. Request ID (X-Request-ID ContextVar)
  -> 2. Auth & Multi-Tenancy (SHA-256 API key -> SET LOCAL ROLE app_user + RLS org_id)
  -> 3. Rate Limit & Budget (Redis Lua token bucket + Postgres monthly budget)
  -> 4. Input Guardrails (PII mask, injection heuristics, blocklists, plugin hooks)
  -> 5. Cache Lookup (Redis exact hash -> pgvector semantic cosine similarity)
  -> 6. Model Router (aliases, weighted LB, circuit breaker, retries, fallback)
  -> 7. Provider Adapter (OpenAI, Anthropic, Gemini, Groq, Ollama, Generic)
  -> 8. Output Guardrails (PII unmask + output plugins)
  -> 9. Async Observability (non-blocking asyncio.Queue batch logger, OTel, Prometheus)
```
