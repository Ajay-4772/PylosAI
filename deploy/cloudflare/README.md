# Cloudflare Production Setup for PylosAI

1. **DNS:**
   - `api.yourdomain.com` -> `A` record to your server IP (Proxied / Orange Cloud)
   - `app.yourdomain.com` -> `A` record to your server IP (Proxied / Orange Cloud)
2. **SSL/TLS:**
   - Set Cloudflare SSL mode to **Full (strict)** with Caddy (`deploy/caddy/Caddyfile`) or origin certificates on Nginx (`deploy/nginx/pylosai.conf`).
3. **WAF & Rate Limiting:**
   - Enable Cloudflare Managed Ruleset + Bot Fight Mode.
   - Add a WAF Rate Limiting rule on `/auth/*` and `/admin/*` (e.g. max 20 requests / 10s per IP).
4. **SSE Streaming:**
   - Ensure Response Buffering is disabled for `api.yourdomain.com/v1/*` so `stream=true` chunks arrive in real time.
5. **Caching & CDN:**
   - Cache static Next.js assets (`/_next/static/*`) at the edge; bypass edge caching for `/v1/*`, `/admin/*`, and `/auth/*`.
