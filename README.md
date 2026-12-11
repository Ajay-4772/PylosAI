# PylosAI

**Open-source AI gateway** — one server between your applications and any LLM provider (OpenAI, Anthropic, Google Gemini, Groq, Ollama, and any OpenAI-compatible endpoint).

Change one line (`base_url`) to get provider fallback, rate limiting, budgets, exact & semantic caching, PII guardrails, cost tracking, and OpenTelemetry observability.

## Project Status

PylosAI is being built in phases. See [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) for current progress.

- **Current Release:** `v0.1.0` — All 13 phases (0–12) complete. See [benchmarks/BENCHMARK_REPORT.md](benchmarks/BENCHMARK_REPORT.md) and [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md).

## 5-Minute Quickstart (Local Dev)

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Docker Desktop

### 1. Configure environment

```bash
cp .env.example .env
```

### 2. Start PostgreSQL (pgvector) & Redis

```bash
docker compose up -d
```

### 3. Install dependencies & run checks

```bash
cd apps/gateway
uv sync
uv run pytest
uv run ruff check .
uv run mypy src
```

## Monorepo Layout

```text
pylosai/
├── apps/
│   ├── gateway/        # FastAPI gateway server (`pylosai`)
│   └── dashboard/      # Next.js admin UI (coming in Phase 9)
├── packages/
│   ├── cli/            # Typer CLI (`pylosai`) (coming in Phase 10)
│   ├── sdk-python/     # Python SDK (`pylosai`) (coming in Phase 10)
│   ├── sdk-js/         # JS/TS SDK (`@pylosai/sdk`) (coming in Phase 10)
│   ├── langchain-callback/
│   └── vscode-extension/
├── deploy/             # Docker, Helm, Grafana, Caddy
├── docs/               # Documentation & project status
└── benchmarks/         # Load tests & benchmark reports
```

## License

Apache-2.0 — see [LICENSE](LICENSE).
