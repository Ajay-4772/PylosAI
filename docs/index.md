# PylosAI

**Open-source AI gateway** — one FastAPI server sitting between your applications and any LLM provider (OpenAI, Anthropic, Google Gemini, Groq, Ollama, and any OpenAI-compatible server).

Adopt PylosAI with **one line** (`base_url`):
- **Reliability:** Model aliases, weighted load balancing, exponential backoff retries, circuit breakers, and pre-stream fallback.
- **Cost Control:** Per-request `Decimal` pricing, monthly budgets with soft alerts and hard stops, and usage rollups.
- **Speed & Savings:** Two-tier exact (Redis) + semantic (`pgvector`) caching.
- **Security:** Hashed API keys, AES-256-GCM encrypted provider credentials, PostgreSQL `FORCE ROW LEVEL SECURITY`, PII masking, prompt-injection checks, and append-only audit logs.
- **Observability:** Non-blocking async batched logs, OpenTelemetry traces, Prometheus `/metrics`, Grafana dashboard, and request replay.
