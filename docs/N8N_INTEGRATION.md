# n8n integration for xPay

This integration makes self-hosted n8n the scheduler for xPay's existing multi-source FX ingestion pipeline. It does **not** reimplement FX fetching, financial math, or persistence inside n8n.

## What the workflow does

`Schedule Trigger (every 15 minutes) / Manual Trigger`
→ `HTTP Request`
→ `POST /api/automation/fx-ingestion`
→ xPay refreshes public FX references, extracts secondary FX and Bangladesh Bank reference data, then persists observations through the existing DuckDB/Parquet and Neo4j writers.

The workflow's 15-minute interval matches xPay's current `fx.CACHE_TTL_SECONDS` value (900 seconds). n8n records each execution and the API response reports attempted corridors, successful primary FX fetches, collected observations, source errors, and storage outcomes.

The endpoint only triggers data ingestion. It cannot initiate a remittance, execute a transfer, move funds, or settle a payment.

## 1. Configure the backend secret

Generate a random token on your Mac:

```bash
openssl rand -hex 32
```

Copy the generated value. Never commit it to Git or put it in the workflow export.

### If xPay backend runs through Docker Compose

Copy the template once:

```bash
cp .env.n8n.example .env
```

Edit `.env` and replace `XPAY_N8N_TOKEN` with the generated value. Keep:

```dotenv
XPAY_FX_SCHEDULER_ENABLED=false
```

This disables the backend's built-in periodic FX scheduler so that n8n is the single FX scheduler. The backend still performs its one-time regulatory corpus indexing at startup. The authenticated n8n trigger runs the same `data_platform.ingest_fx_once()` code path as the built-in FX scheduler.

Restart the backend:

```bash
docker compose up -d --build backend
```

### If xPay backend runs directly on macOS

Export both values in the same terminal session used to launch FastAPI:

```bash
export XPAY_N8N_TOKEN='PASTE_THE_GENERATED_TOKEN_HERE'
export XPAY_FX_SCHEDULER_ENABLED=false
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Do not disable the built-in scheduler unless you are going to activate the n8n schedule.

## 2. Import the workflow into your existing n8n

1. Open your local n8n editor (normally `http://localhost:5678`).
2. Choose **Workflows → Import from File**.
3. Import `automation/n8n/workflows/xpay-fx-ingestion.json`.
4. Open **Trigger xPay FX ingestion**.
5. Confirm the URL is `http://localhost:8000/api/automation/fx-ingestion` when n8n runs directly on your Mac and xPay exposes port 8000 on the Mac.
6. Replace `REPLACE_WITH_XPAY_N8N_TOKEN` with the same token configured in the backend.

For better secret handling, create an n8n **Header Auth** credential with:
- Header name: `X-XPay-Automation-Token`
- Header value: your generated token

Then select that credential in the HTTP Request node and remove the placeholder header field. Do not export or commit a workflow containing a real token.

If n8n itself runs in Docker while xPay publishes port 8000 on the Mac host, change the URL to:

```text
http://host.docker.internal:8000/api/automation/fx-ingestion
```

If both n8n and xPay are in the same Docker Compose network, use the backend service name:

```text
http://backend:8000/api/automation/fx-ingestion
```

## 3. Test the integration

First check that the backend is running:

```bash
curl -sS http://localhost:8000/api/analytics/data-platform
```

Test the protected trigger from a terminal (replace the token):

```bash
curl -sS -X POST \
  http://localhost:8000/api/automation/fx-ingestion \
  -H 'X-XPay-Automation-Token: PASTE_THE_GENERATED_TOKEN_HERE'
```

A successful response has `status: "completed"` or `status: "completed_with_warnings"`. Inspect `source_errors` and `stores` rather than assuming every external connector succeeded.

Expected protection behavior:
- Missing/incorrect token: HTTP 401.
- Backend automation token not configured: HTTP 503 (fail-closed).
- Another FX ingestion cycle already running: HTTP 409.
- Connector/source failures: a completed-with-warnings response with per-source/per-store results, where possible.

Then return to n8n and click **Execute Workflow** to test the Manual Trigger. Confirm that the HTTP Request node returns the xPay JSON response.

## 4. Activate the schedule

After the manual execution succeeds:
1. Save the workflow.
2. Set the workflow timezone to `Asia/Dhaka` if it isn't already.
3. Publish/activate the workflow.
4. Confirm that executions occur every 15 minutes.

The Schedule Trigger only runs automatically when the workflow is published/active.

## 5. Avoid duplicate schedulers

xPay's backend already has a built-in scheduler. When n8n is responsible for periodic FX ingestion, set `XPAY_FX_SCHEDULER_ENABLED=false` on the backend and restart it.

If you do not activate n8n, leave `XPAY_FX_SCHEDULER_ENABLED=true` (the default) so xPay continues its existing internal schedule.

## Security notes

- The automation endpoint is protected by a separate `XPAY_N8N_TOKEN` and fails closed when it is not configured.
- Keep n8n bound to localhost for local development. Do not expose the n8n editor or this trigger publicly without appropriate authentication and TLS.
- Never expose PostgreSQL, Neo4j, Qdrant, or DuckDB files through a public tunnel.
- Do not put real secrets in the exported workflow JSON, Git, screenshots, or judge-facing documentation.
- n8n controls when the ingestion code runs; xPay remains responsible for fetching, validating, and persisting the financial data.

## Files added for this integration

- `backend/app/api/automation.py` — token-protected automation API.
- `backend/app/services/data_platform.py` — shared one-shot FX ingestion entry point.
- `automation/n8n/workflows/xpay-fx-ingestion.json` — importable n8n workflow.
- `.env.n8n.example` — local environment template.
- `backend/tests/test_n8n_automation.py` — API authorization and trigger tests.
