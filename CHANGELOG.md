# Changelog

All notable changes to **PylosAI** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Phase 1: Core proxy endpoints (`/health`, `/ready`, `/v1/models`, `/v1/chat/completions` with SSE streaming), `BaseProvider`, adapters for OpenAI, Ollama, Anthropic, Gemini, Groq, and Generic OpenAI-compatible servers, `X-Request-ID` middleware, unified OpenAI-compatible error handling, and `MockTransport` contract tests.
- Phase 0: Repository foundation, Apache-2.0 license, monorepo layout, `pylosai` gateway package with typed `Settings` configuration, `docker-compose.yml` (PostgreSQL 16 + pgvector, Redis 7), pre-commit hooks, and GitHub Actions CI.
