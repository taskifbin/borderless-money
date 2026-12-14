# xPay — API Contracts

Base URL (dev): `http://localhost:8000` · Interactive docs: `/docs`
These contracts are the team-wide interface — frontend and B2B RaaS consumers build
against them.

## Cross-cutting

- **Request tracing:** every response carries `X-Request-ID` (client-supplied
  echoed if sane, else generated).
- **Rate limiting:** per-IP fixed window on `/api/*` except `/api/health`,
  `/api/ready` (default 240/minute, env `XPAY_RATE_LIMIT`).
  Exceeded → `429` with `{"error": {"code": "rate_limited", ...}}`.
- **Optional API key:** set `XPAY_API_KEY` to require `X-API-Key`
  on the private endpoints (`/api/agent/*`, `/api/transactions/*`,
  `/api/quotes/*`); unset = demo-open. Health, route comparison, metrics, and
  read-only public analytics endpoints stay open (no user-private data behind them).
- **Idempotency:** `POST /api/agent/execute` honors the `Idempotency-Key`
  header — retries return the ORIGINAL response with `idempotent_replay: true`.

---

## `GET /api/fx/rates`

Returns the current FX reference rate and per-channel pricing provenance.
The API refreshes public mid-market reference rates for configured corridors
at startup and every 15 minutes. `refresh=true` forces a fetch; `live=false`
disables the request-time public fetch.

The latest successful public rate is persisted at the path configured by
`XPAY_FX_CACHE_PATH` (default: `backend/data/fx_rates_live.json`). If the public
source is unavailable, the response labels a persisted last-known rate as
`public_api_stale_cache`; when no saved rate exists it uses the corridor
snapshot. `channel_fees` still come from corridor fixtures unless a partner
feed is connected—the scheduled public feed does not update provider prices.

---

## Data-platform analytics

- `GET /api/analytics/data-platform` — status of Neo4j, Qdrant, and DuckDB/Parquet
  connectors plus source and orchestration descriptions.
- `GET /api/analytics/fx-history?corridor=uae_bd&limit=100` — persisted FX
  observations and the primary-source MAD anomaly summary. `source` optionally
  filters the observations.
- `GET /api/analytics/graph?limit=100` — bounded Neo4j node/relationship view;
  returns `503` if Neo4j is not configured.

The analytics feed contains public reference data and corpus relationships only;
it does not expose customer transfer records.

---

## `GET /api/health` — liveness (see below)

## `GET /api/ready`

Readiness with component checks:

```json
{"status": "ready", "checks": {"corridor_config": "ok", "store": "ok"}}
```

---

## `GET /api/health`

```json
{
  "status": "ok",
  "corridor": {"source": "AED", "dest": "BDT", "source_country": "UAE", "dest_country": "BD"},
  "settlement": {"mode": "simulated", "provider_connected": false, "real_transfers_enabled": false},
  "engines": {"langgraph": false, "torch_geometric": false}
}
```

`engines` reports which optional libraries are active — the API behaves identically
either way (fallbacks kick in); this is for ops/debugging.

---

## `POST /api/agent/parse-intent`

Voice transcript or typed text → structured intent.

**Request**
```json
{"text": "Send 1,000 dirhams to my mother's bKash in Dhaka", "default_corridor": "AED_TO_BDT"}
```

**Response** — `ParsedIntent`
```json
{
  "raw_text": "Send 1,000 dirhams to my mother's bKash in Dhaka",
  "amount": 1000.0,
  "source_currency": "AED",
  "dest_currency": "BDT",
  "recipient": "Mother",
  "payout_method": "BKASH",
  "corridor": "AED_TO_BDT",
  "language_detected": "en",
  "confidence": 0.9,
  "defaults_applied": []
}
```

`payout_method` ∈ `BKASH | NAGAD | BANK`. If the amount can’t be extracted, `amount`
is `null` and `defaults_applied` contains `"amount"` (the UI then asks for it).

---

## `POST /api/agent/quote`

Full orchestrated quote: intent → ranked routes → compliance preview → reasoning log.
No money moves.

**Request** (any subset; `text` is parsed if given, explicit fields override)
```json
{"text": "Send 1000 dirhams to my mother's bKash", "amount": 1000, "payout_method": "BKASH"}
```

**Response** — orchestrator state (trimmed to the important fields):
```json
{
  "mode": "quote",
  "parsed_intent": { "...": "ParsedIntent as above" },
  "amount": 1000.0,
  "payout_method": "BKASH",
  "routes": [
    {
      "name": "Stellar Hybrid Anchor → BKASH",
      "rail": "Stellar Hybrid Anchor",
      "payout_method": "BKASH",
      "fx_rate": 32.8,
      "mid_market_rate": 33.15,
      "spread_per_source_unit": 0.35,
      "fee_total_source": 6.0,
      "settlement_time_hrs": 2.0,
      "success_rate": 0.98,
      "is_best": true,
      "advantage_bdt_vs_best": 0.0,
      "breakdown": {
        "amount_source": 1000.0,
        "currency_source": "AED",
        "fx_rate": 32.8,
        "fee_source": 4.0,
        "platform_fee_source": 2.0,
        "gross_bdt": 32800.0,
        "fees_deducted_bdt": 196.8,
        "govt_incentive_rate": 0.025,
        "govt_incentive_added_bdt": 820.0,
        "true_net_receive_bdt": 33423.2,
        "route": "Stellar Hybrid Anchor → BKASH",
        "settlement_time_hrs": 2.0
      }
    }
  ],
  "risk": {
    "gnn_risk_score": 0.07,
    "risk_band": "LOW",
    "graph_nodes_evaluated": ["sender:usr_uae_001", "recipient:rcp_001", "device:fp_ae_9f2c", "geo:AE->BD"],
    "requires_manual_review": false,
    "engine": "heuristic-stand-in",
    "ai_explanation": "GNN subgraph analysis (4 nodes / 3 edges): trusted device fingerprint, 430-day account history, amount within 1.2× historical mean, long-standing recipient relationship. Behavior consistent with normal remittance pattern."
  },
  "compliance": {
    "ofac_match_status": "CLEAR",
    "screened_parties": [
      {"role": "sender", "name": "Mohammed Rafiq", "status": "CLEAR", "best_match": null},
      {"role": "recipient", "name": "Ayesha Begum", "status": "CLEAR", "best_match": null}
    ]
  },
  "decision": "CLEAR",
  "execution": null,
  "transaction": null,
  "explanation_log": [
    "Intent parsed: send AED 1,000 → BDT via BKASH to 'Mother' (confidence 0.90)",
    "Scored 3 viable corridor paths; best = Stellar Hybrid Anchor → BKASH: True Net Receive 33,423.20 BDT ..."
  ]
}
```

`routes` is sorted best-first by `reliability_adjusted_net` (`true_net × success_rate`) — the net the recipient expects on average across identical transfers. Failures are modeled as total loss (no refund/retry in this demo); the name says reliability-adjusted, not expected value, on purpose.
`advantage_bdt_vs_best` is how many BDT *less* this route delivers than the winner
(0 for the winner; `null` for routes flagged ineligible).

**Pricing completeness & eligibility (every route):**

```json
{
  "incentive_eligible": true,
  "reliability_adjusted_net": 32819.02,
  "reliability_adjusted_net_exact": "32819.02",
  "eligibility": {"eligible": true, "reason": null, "note": null},
  "pricing_completeness": "complete",
  "missing_fields": []
}
```

A route with missing fee data returns `eligibility.eligible: false, reason:
"missing_fee_data"`, `fee_total_source/reliability_adjusted_net/breakdown.true_net_receive_bdt`
all `null` (never silently zero), is ranked last and can never be `is_best`.

**Quote artifact (quote + execute responses):**

```json
{"quote_id": "q_c1dec8380bcd", "quote_expires_at": "2026-10-24T21:07:43Z"}
```

Every quote is persisted with its TTL (corridor `quote_ttl_minutes`, default 60)
and the exact route set it contained.

---

## `POST /api/agent/execute`

Compliance gate → (if CLEAR) execution → stored receipt. **Safe repetition:**
send an `Idempotency-Key` header — retries return the original response instead
of settling twice. **Quote binding:** pass `quote_id` + `confirmed: true` to
settle the exact quoted numbers; expired/mismatched/unconfirmed quotes are
refused with a structured error.

**Request**
```json
{
  "text": "Send 1000 dirhams to my mother's bKash",
  "amount": 1000,
  "payout_method": "BKASH",
  "selected_route_name": "Stellar Hybrid Anchor → BKASH",
  "recipient_name": "Ayesha Begum",
  "demo_scenario": "default",
  "quote_id": "q_c1dec8380bcd",
  "confirmed": true
}
```

`demo_scenario` ∈ `default | fuzzy_review | high_risk` (see README). All fields
optional except `selected_route_name` — without `text`/`amount`, the demo corridor
default (1,000 AED → bKash) applies. `settlement_outcome`
(`COMPLETED | TIMEOUT | FAILED`) is a labeled demo hook for the reconciliation
path; production callers leave it at `COMPLETED`.

Settlement is simulated by default (`XPAY_SETTLEMENT_MODE=simulated`). Setting
`XPAY_SETTLEMENT_MODE=provider` fails closed with
`settlement_provider_not_configured` until a licensed provider adapter is
implemented and configured. It does not silently substitute a simulated
success in provider mode.

**Quote-binding errors (HTTP 400, `detail` = code):**
`quote_not_found` · `quote_expired` · `quote_already_used` · `route_not_in_quote`
· `amount_mismatch` · `payout_method_mismatch` · `confirmation_required` ·
`incomplete_pricing`.

**Response** — orchestrator state; the new parts:

```json
{
  "mode": "execute",
  "selected_route": { "...": "RouteOption as in /quote" },
  "decision": "CLEAR",
  "execution": {
    "status": "COMPLETED",
    "stellar_hash": "9f2c6e…64-hex…",
    "network": "SIMULATED",
    "simulated": true,
    "memo": "BM-3F9A1C2B",
    "settlement_seconds": 7200
  },
  "transaction": {
    "transaction_id": "0b9f…-uuid",
    "sender_id": "usr_uae_001",
    "sender_name": "Mohammed Rafiq",
    "recipient_name": "Ayesha Begum",
    "recipient_handle": "01712-345678 (bKash)",
    "amount_source": 1000.0,
    "currency_source": "AED",
    "fx_rate_applied": 32.8,
    "fee_deducted_aed": 6.0,
    "govt_incentive_2_5_pct": 820.0,
    "true_net_receive_bdt": 33423.2,
    "route_selected": "Stellar Hybrid Anchor → BKASH",
    "stellar_hash": "9f2c6e…",
    "status": "COMPLETED",
    "created_at": "2026-10-24T14:30:05Z",
    "breakdown": { "...": "same breakdown object as the route" },
    "iso_20022": { "MsgId": "XP3F9A1C2B", "CreDtTm": "…", "Dbtr": "Mohammed Rafiq", "Cdtr": "Ayesha Begum", "IntrBkSttlmAmt": {"Ccy": "BDT", "Value": "32603.20"} }
  }
}
```

**Held transaction (fuzzy_review / high_risk):** `decision` is `FUZZY_MATCH_REVIEW`
(or the GNN hold), `execution` is `null`, and `transaction.status` is
`COMPLIANCE_REVIEW` — with a plain-language `explanation_log` entry for the analyst.
A hard OFAC block returns `decision: "BLOCKED"`, `transaction.status: "BLOCKED"`.

---

## `GET /api/transactions/{transaction_id}` → stored `transaction` (404 if unknown)

## `GET /api/quotes/{quote_id}` → stored quote with LIVE status

```json
{"quote_id": "q_20d1c332ffde", "status": "ACTIVE", "created_at": "…",
 "expires_at": "2026-10-24T21:07:43Z", "ttl_minutes": 60,
 "amount": 1000.0, "payout_method": "BKASH", "route_names": ["…"],
 "selected_route_name": "Stellar Hybrid Anchor → BKASH", "routes": [RouteOption, …]}
```

`status` is computed live: `ACTIVE` → `EXPIRED` (past `expires_at`) →
`CONSUMED` (used by an execution; single use). 404 if unknown.

## `GET /api/routes/compare?amount=1000&payout_method=BKASH&corridor=uae_bd&deadline_hours=3`

Direct Layer A access (no agent): `{"routes": [RouteOption, …], "baseline": {…},
"data_sources": {…}}` — same route shape as `/api/agent/quote`, plus the naive
cheapest-fee baseline and FX/horizon data-source labels.

## `GET /metrics` — measured KPIs (never invented; see docs/kpis.md)

---

## Error shape (all endpoints)

```json
{"detail": "Could not parse any amount from the provided text"}
```

Structured machine codes: quote-binding errors (list above) surface verbatim in
`detail`; rate limiting returns `{"error": {"code": "rate_limited", …}}`.
