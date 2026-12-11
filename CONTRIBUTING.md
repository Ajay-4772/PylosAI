# Contributing to PylosAI

Thank you for your interest in contributing to PylosAI!

## Development Setup

1. Install **Python 3.12+**, **uv**, and **Docker Desktop**.
2. Copy `.env.example` to `.env`.
3. Start local dependencies:
   ```bash
   docker compose up -d
   ```
4. Install gateway dependencies and pre-commit hooks:
   ```bash
   cd apps/gateway
   uv sync
   ```

## Engineering Standards

- **Formatting & Linting:** `uv run ruff check .` and `uv run ruff format --check .`
- **Type Checking:** `uv run mypy src` (strict mode enabled)
- **Testing:** `uv run pytest` (minimum 80% coverage on `core/`)
- **Commits:** Use [Conventional Commits](https://www.conventionalcommits.org/) (e.g., `feat:`, `fix:`, `chore:`, `docs:`). Keep commits small and focused.
- **Secrets:** Never commit `.env` files, API keys, or credentials.
