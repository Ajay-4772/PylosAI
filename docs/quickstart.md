# 5-Minute Quickstart

## 1. Clone & Configure

```bash
git clone https://github.com/Ajay-4772/PylosAI.git
cd PylosAI
cp .env.example .env
```

## 2. Start PostgreSQL (`pgvector`) & Redis

```bash
docker compose up -d
```

## 3. Run Database Migrations & Start Gateway

```bash
cd apps/gateway
uv sync
uv run alembic upgrade head
uv run uvicorn pylosai.main:app --reload
```

## 4. Call PylosAI (OpenAI-Compatible)

```python
from pylosai_sdk import PylosAIClient

client = PylosAIClient(api_key="pyl_live_...", base_url="http://localhost:8000")
res = client.chat.completions.create(
    model="llama3.2",
    messages=[{"role": "user", "content": "Hello PylosAI!"}],
)
print(res.content)
```
