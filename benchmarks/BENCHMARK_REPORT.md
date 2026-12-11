# PylosAI Gateway Benchmark Report (`v0.1.0`)

Measured using [run_bench.py](run_bench.py) on Windows 11 (Python 3.13, single-process sequential ASGI `ASGITransport`, mock instant upstream provider, live Docker Redis 7 container, 200 iterations per scenario).

## Measured Overhead Latency & Throughput

| Scenario | p50 (ms) | p95 (ms) | p99 (ms) | Sequential RPS | Upstream Cost |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `GET /health` | 3.47 | 10.87 | 19.51 | 206.6 | — |
| `POST /v1/chat/completions` (Bypass / Mock Upstream) | 7.20 | 9.20 | 12.48 | 133.0 | 100% |
| `POST /v1/chat/completions` (Redis `HIT-EXACT`) | 6.52 | 19.94 | 26.21 | 118.0 | **0% ($0.00)** |

## Key Takeaways

- **Low Gateway Overhead:** Median request-path overhead (Pydantic validation, `X-Request-ID` middleware, `ModelRouter`, and response serialization) is **~7.2 ms** p50.
- **Cache Savings:** Exact cache hits in Redis (`HIT-EXACT`) return in **6.52 ms** p50 and eliminate 100% of upstream LLM latency (typically 300–3,000 ms) and 100% of token spend.
- **Production Load Testing:** Use `k6 run benchmarks/k6_gateway.js` against a multi-worker `uvicorn` deployment for concurrent load testing.
