# Multi-stage production Dockerfile for PylosAI Gateway (`pylosai`)
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.6 /uv /usr/local/bin/uv

WORKDIR /app
COPY apps/gateway/pyproject.toml apps/gateway/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY apps/gateway/src ./src
COPY apps/gateway/alembic.ini ./alembic.ini
RUN uv sync --frozen --no-dev

FROM python:3.12-slim AS runtime

RUN groupadd --system pylosai && useradd --system --gid pylosai --create-home pylosai

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src
COPY --from=builder /app/alembic.ini /app/alembic.ini

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYLOSAI_HOST=0.0.0.0 \
    PYLOSAI_PORT=8000

USER pylosai
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

CMD ["uvicorn", "pylosai.main:app", "--host", "0.0.0.0", "--port", "8000"]
