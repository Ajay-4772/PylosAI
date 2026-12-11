# Changelog

All notable changes to **PylosAI** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Wired full end-to-end `/v1/chat/completions` pipeline (`PYLOSAI_REQUIRE_AUTH`, scope check, Redis Lua rate limiter, Postgres budget check, input/output PII guardrails, Redis cache, background usage/spend persistence, Prometheus metrics, and `AsyncBatchLogger`), verified by `tests/test_full_pipeline.py`.

## [0.1.0] - 2026-12-11

### Added
- Phase 12: Benchmark harness (`benchmarks/run_bench.py`, `benchmarks/k6_gateway.js`, `benchmarks/BENCHMARK_REPORT.md`), `docs/SECURITY_AUDIT.md`, MkDocs Material site (`mkdocs.yml`, `docs/index.md`, `docs/quickstart.md`, `docs/architecture.md`), and `v0.1.0` release.
- Phase 11: Multi-stage non-root Dockerfiles (`deploy/docker/gateway.Dockerfile`, `dashboard.Dockerfile`), `deploy/caddy/Caddyfile`, `deploy/docker/docker-compose.prod.yml`, and Kubernetes Helm chart (`deploy/helm/pylosai`).
- Phase 10: `packages/cli` (`pylosai` Typer + Rich CLI), `packages/sdk-python` (`PylosAIClient` / `AsyncPylosAIClient`), `packages/sdk-js` (`@pylosai/sdk`), `packages/langchain-callback` (`PylosAICostCallback`), and `packages/vscode-extension` (`pylosai-vscode`).
- Phase 9: Next.js 15 App Router admin dashboard (`apps/dashboard`) with `/login`, `/` overview, `/logs` + replay, `/usage` + pricing editor, `/keys` management, and `/teams` + provider health/credentials, plus gateway `CORSMiddleware`.
- Phase 8: `AsyncBatchLogger` (`asyncio.Queue` non-blocking batched Postgres logger), Alembic migration `0005_request_logs` (`FORCE ROW LEVEL SECURITY`), Prometheus `/metrics`, OpenTelemetry tracing, `/admin/logs` & `/admin/logs/{id}/replay`, and `deploy/grafana/pylosai-dashboard.json`.
- Phase 7: `core/guardrails.py` (reversible PII masking/unmasking, prompt-injection heuristics, blocklists, size/token limits), `plugins/base.py` (`GuardrailPlugin` hook interface), `plugins/examples.py` (`SecretLeakGuardrail`, `WordCountLimitPlugin`), and guardrail tests.
- Phase 6: `core/cost.py` (`Decimal` cost calculation, token fallback estimator), Alembic migration `0004_usage_records` (`model_pricing`, `usage_records` with `FORCE ROW LEVEL SECURITY`), `/admin/pricing` and `/admin/usage` rollup API, and live Postgres rollup tests.
- Phase 5: `/v1/embeddings` endpoint (OpenAI + Ollama), two-tier `ResponseCache` (exact Redis cache + `pgvector` semantic similarity cache with false-hit safety guards, TTL, `X-PylosAI-Cache: bypass`, `X-Cache` headers), Alembic migration `0003_semantic_cache`, and live Redis/pgvector tests.
- Phase 4: Atomic Redis Lua token-bucket rate limiter (`RPM` and `TPM` per key/team/model with `fail_open`/`fail_closed` Redis resilience), Postgres monthly `Budget` enforcer (soft alerts and hard stops), Alembic migration `0002_rate_limits_budgets` with `FORCE ROW LEVEL SECURITY`, and live Redis/Postgres tests.
- Phase 3: `CircuitBreaker` (`CLOSED`/`OPEN`/`HALF_OPEN`), `ModelRouter` (model aliases, weighted load balancing, exponential backoff + jitter retries, pre-stream fallback, safe mid-stream SSE error handling), and chaos test suite.
- Phase 2: Multi-tenant PostgreSQL schema & Alembic migration (`0001_initial_auth_rls`) with `FORCE ROW LEVEL SECURITY`, unprivileged `app_user` role, append-only `audit_logs` trigger, SHA-256 API key hashing, AES-256-GCM provider credential encryption, `/admin` API, and live Postgres RLS tests.
- Phase 1: Core proxy endpoints (`/health`, `/ready`, `/v1/models`, `/v1/chat/completions` with SSE streaming), `BaseProvider`, adapters for OpenAI, Ollama, Anthropic, Gemini, Groq, and Generic OpenAI-compatible servers, `X-Request-ID` middleware, unified OpenAI-compatible error handling, and `MockTransport` contract tests.
- Phase 0: Repository foundation, MIT license, monorepo layout, `pylosai` gateway package with typed `Settings` configuration, `docker-compose.yml` (PostgreSQL 16 + pgvector, Redis 7), pre-commit hooks, and GitHub Actions CI.
