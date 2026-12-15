# Tunneling — publish local environment for demo

**Status:** Implemented (Dec 2026) — local stack `:3000` frontend + `:8000` backend exposed via `cloudflared` (or `ngrok`) for review without Render deploy.

## Why

Reviewers need to hit a live local stack without deploying to Render. Tunneling exposes the same `docker compose up -d --build` stack that CI runs.

## Quickstart

```bash
# 1. Start local stack
docker compose up -d --build
open http://localhost:3000
curl -s http://localhost:8000/api/health | jq

# 2. Expose via cloudflared (preferred, no account) or ngrok
./scripts/tunnel.sh
# or: ngrok http 3000 --host-header=rewrite
# or: cloudflared tunnel --url http://localhost:3000
```

`scripts/tunnel.sh` tries `cloudflared` first, falls back to `ngrok`, prints the public URL and health checks.

## Makefile

```bash
make up      # docker compose up -d --build
make test    # cd backend && python -m unittest discover -s tests -v
make seed    # docker compose exec backend python scripts/seed_db.py
make tunnel  # ./scripts/tunnel.sh
```

## Env vars

No extra env required for tunneling. Existing `.env.example` covers:
- `DATABASE_URL` (Neon pooled, fallback `postgres:5432/xpay`)
- `DATABASE_URL_UNPOOLED` (direct, Alembic)
- `XPAY_JWT_SECRET`, `MCP_SERVER_URL`, `CORS_ORIGINS`

Tunneling does not add secrets. If you publish a webhook (e.g., for n8n or partner push), set `N8N_WEBHOOK_URL` or `PARTNER_WEBHOOK_URL` in `.env` and document it in `.env.example`.

## Verify

```bash
docker compose config >/dev/null && echo compose-ok
curl -s http://localhost:3000/ | grep -q "xPay" && echo frontend-ok
curl -s http://localhost:8000/api/health | grep -q '"status":"ok"' && echo backend-ok
```
