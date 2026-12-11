# PylosAI Project Status

Living document tracking phase progress, architectural decisions, assumptions, and open questions.

## Phase Checklist

- [x] **Phase 0: Foundation** — Repo, Apache-2.0 license, monorepo layout, `uv` + `ruff` + `mypy` + `pytest`, `docker-compose.yml` (Postgres pgvector + Redis), GitHub Actions CI, typed env config
- [x] **Phase 1: Core proxy** — `/health`, `/ready`, `/v1/models`, `/v1/chat/completions` (stream & non-stream SSE), `BaseProvider`, OpenAI, Ollama, Anthropic, Gemini, Groq, and Generic OpenAI-compatible adapters, `X-Request-ID` middleware, unified error handling, contract tests
- [x] **Phase 2: Auth and multi-tenancy** — Alembic migrations, orgs/teams/users/roles, hashed API keys, AES-256-GCM encrypted provider credentials, `FORCE ROW LEVEL SECURITY` with `app_user`, append-only `audit_logs`, `/admin` API
- [x] **Phase 3: Routing and reliability** — Model aliases, fallback chains, weighted load balancing, exponential backoff retries with jitter, per-provider `CircuitBreaker`, pre-stream fallback, and chaos tests
- [x] **Phase 4: Rate limits and budgets** — Redis Lua token bucket (RPM/TPM), per key/team/model limits, monthly budgets with soft alerts and hard stops, Alembic migration `0002` with `FORCE ROW LEVEL SECURITY`
- [x] **Phase 5: Caching** — Exact cache (Redis) + semantic cache (pgvector), `/v1/embeddings`, TTL, bypass headers, `X-Cache` headers, false-hit safety tests
- [x] **Phase 6: Cost and usage** — Updatable pricing table (`/admin/pricing`), `Decimal` cost calculation, token fallback estimator, `usage_records` with `FORCE ROW LEVEL SECURITY`, `/admin/usage` rollups by day/key/team/model/provider
- [x] **Phase 7: Guardrails** — Reversible PII masking/unmasking (email, phone, card, Aadhaar, PAN), prompt-injection heuristics, blocklists, size/token limits, `GuardrailPlugin` hook interface, and example plugins (`SecretLeakGuardrail`, `WordCountLimitPlugin`)
- [x] **Phase 8: Observability** — Async batched `request_logs` (`asyncio.Queue`), OpenTelemetry tracing, Prometheus `/metrics`, Grafana dashboard JSON (`deploy/grafana/pylosai-dashboard.json`), `/admin/logs` & `/admin/logs/{id}/replay`
- [x] **Phase 9: Dashboard** — Next.js App Router + TypeScript + Tailwind + Recharts UI (`/login`, `/`, `/logs` with replay, `/usage` & pricing, `/keys`, `/teams` & providers) talking exclusively to `/admin` + `/ready`
- [x] **Phase 10: CLI, SDKs, plugins** — Typer + Rich CLI (`pylosai`), Python SDK (`pylosai-sdk`), JS/TS SDK (`@pylosai/sdk`), LangChain/LlamaIndex callback (`pylosai-langchain`), and VS Code extension (`pylosai-vscode`)
- [x] **Phase 11: Deployment** — Multi-stage non-root Dockerfiles (`gateway.Dockerfile`, `dashboard.Dockerfile`), Caddy HTTPS reverse proxy, `docker-compose.prod.yml`, and Kubernetes Helm chart (`deploy/helm/pylosai`)
- [x] **Phase 12: Quality and launch** — Benchmark harness & `BENCHMARK_REPORT.md`, `SECURITY_AUDIT.md`, MkDocs Material docs (`mkdocs.yml`), full verification suite, and `v0.1.0` release tag

## Architectural Decisions

1. **Naming:** Project name `PylosAI`, repo `pylosai`, Python package & CLI `pylosai`, npm SDK `@pylosai/sdk`, Docker image `pylosai`.
2. **Configuration:** Typed `pydantic-settings` (`Settings`) with `PYLOSAI_` prefix, `SecretStr` for secrets, zero hardcoded credentials.
3. **Database & Cache:** PostgreSQL 16 with `pgvector` (`pgvector/pgvector:pg16`) and Redis 7 (`redis:7-alpine`).
4. **Quality Gates:** `ruff` (lint + format), `mypy` (strict mode on `src/pylosai`), `pytest` + `pytest-asyncio` enforced in pre-commit and GitHub Actions CI.

## Assumptions & Open Questions

- *Assumption (Phase 0):* Local Python environment uses Python 3.12+ (`requires-python = ">=3.12"`). CI targets Python 3.12.
- *Open (Phase 1):* Confirm which upstream providers to prioritize alongside OpenAI and Ollama (Gemini, Groq, Anthropic).
