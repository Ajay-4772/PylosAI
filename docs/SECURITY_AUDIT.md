# PylosAI Security Audit (`v0.1.0`)

## 1. Secrets & Credentials
- **Environment-only secrets:** All runtime secrets (`PYLOSAI_SECRET_KEY`, `PYLOSAI_DATABASE_URL`, provider keys) are loaded via Pydantic `BaseSettings` (`SecretStr`) in `apps/gateway/src/pylosai/config.py`. Zero secrets are hardcoded or committed (`.env` is in `.gitignore`).
- **API keys:** Generated with `secrets.token_urlsafe(32)`, stored as SHA-256 hex digests (`api_keys.key_hash`), never returned after initial issuance, and support `expires_at` + `revoked_at`.
- **Provider credentials:** Encrypted at rest using **AES-256-GCM** (`auth/crypto.py`) with per-record random 12-byte nonces.

## 2. Multi-Tenant Isolation & Auditability
- **PostgreSQL Row-Level Security (RLS):** `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` are enabled on all tenant tables (`organizations`, `teams`, `users`, `api_keys`, `provider_credentials`, `audit_logs`, `rate_limit_policies`, `budgets`, `semantic_cache`, `model_pricing`, `usage_records`, `request_logs`).
- **Connection-pool safety:** All policies use `NULLIF(current_setting('app.current_org_id', true), '')::uuid` and `set_config(..., is_local => true)`, executed under the unprivileged `app_user` role.
- **Tamper-evident audit log:** `audit_logs` has a `BEFORE UPDATE OR DELETE` PostgreSQL trigger (`prevent_audit_log_mutation()`) verified by automated tests.

## 3. Container & Runtime Hardening
- **Non-root containers:** `deploy/docker/gateway.Dockerfile` runs as `uid=999(pylosai)` and `dashboard.Dockerfile` runs as `nextjs`.
- **Kubernetes:** `deploy/helm/pylosai/templates/deployment.yaml` enforces `runAsNonRoot: true`.
- **Admin route protection:** All `/admin/*` endpoints require valid Bearer API key + RBAC role checks (`admin` / `member` / `viewer`).
- **CORS:** Restricted to explicit `PYLOSAI_CORS_ORIGINS` (defaults to `["http://localhost:3000"]`).

## 4. Recommended Production Hardening
- Rotate `PYLOSAI_SECRET_KEY` and terminate TLS via Caddy (`deploy/caddy/Caddyfile`) or Kubernetes Ingress.
- Apply an IP-based rate limit on `/admin/*` at the reverse proxy (Caddy/Ingress) in addition to per-key Redis token buckets.
