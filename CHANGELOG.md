# CHANGELOG — xPay (Borderless Money)

> Reconstructed from `git log --oneline --all --graph` at HEAD `5ad3204` on 2026-12-15.
> All hashes verified via `git show --oneline --no-patch <hash>`. Code wins over prompt labels.

## How to verify

```bash
git log --oneline --all --graph | head -n 100
git log --oneline 56afa27e..HEAD | head -n 100
git log --oneline --all --grep="planning\|mcp\|healthcare\|landing\|routes\|protection" | head -n 100
git log --oneline --all | grep -i protection
for h in 5e2645f d85514b d38e425 067eb63 1f5310a c2802a4 b13831d c0bd258 ded2709 ef8e6fa 87d7c2b 5ad3204 a77a84c eca1c13; do git show --oneline --no-patch $h; done
```

HEAD: `5ad3204 fix(tests): update route count for Visa/Mastercard, revert non-UAE corridors` (`git rev-parse HEAD` = `5ad3204455315c0b65c2396b74abc8aa3769ce1c`).

---

## 1. Planning module

Prompt lists: `5e2645f → d85514b → d38e425 → 067eb63`. **All four exist** — verified. Actual history is longer (branch `feat/planning` merged via `6e53405` and `9b2de53`). Full chain found:

| Hash | Message |
|------|---------|
| `b27a5bc` | `feat(planning): implement family financial planning & remittance allocation microservice` |
| `d476b0f` | `fix(planning): make family member optional and add interactive graphical plan` |
| `5e2645f` | `fix(planning): kill Not Found toast and add AI-first draft flow` |
| `7f31b9e` | `fix(planning): enforce household floor, close consent hole, harden AI boundary` |
| `d85514b` | `fix(planning): ruff triage, both-cues floor, auto-add missing categories, full -v proof` |
| `a4d2b1d` | `fix(planning): ruff 31→0, proportional floor, full -v 21, add DELETE pending` |
| `d38e425` | `fix(planning): add DELETE pending invite to prevent typo lockout (Item 2)` |
| `067eb63` | `fix(planning): diagnose dead button, fix 3 failure modes + impossible budget` |
| `86e0541` | `fix(planning): infeasible tradeoffs distinct drafts` |
| `6ccc257` | `fix(planning): cue-aware infeasibility, extract_fixed multi-amount, distinct tradeoff UX` |

`6ccc257` (latest planning fix) details: `_detect_cues`/`_min_required` (Household 30+Emergency 5 always, +20 children, +10 construction, +5 debt, negation-aware), `_extract_fixed` iterates all amounts per sentence, `AiPlanPrompt` tradeoff cards use per-option `tradeoff_draft`. Tests: 28 total OK, ruff 0, frontend 14.6 kB.

**Discrepancy note:** Prompt listed only 4 hashes; code shows 10 planning commits on this branch. The 4 prompted hashes are a subset (they do exist). No missing hashes.

---

## 2. MCP servers

| Hash | Message | Verified |
|------|---------|----------|
| `1f5310a` | `feat(mcp): add corridors + compliance MCP servers, wire orchestrator, external hosts` | `git show` OK |

Additional MCP commits found via `--grep=mcp`:

- `e970117 feat(mcp): integrate MCP Architecture B — separate FastMCP server (8001) + client + LangGraph adapter`
- `2e91340 fix(mcp,db): pin mcp<2 and handle FastMCP 2.x, ensure alembic uses DATABASE_URL`
- `0124cd6 fix(mcp,docs): reliable MCP health probe + Docker networking + UI fallback`
- `17e8ced fix(mcp): ensure FastMCP binds to 0.0.0.0:8001 and stays running (streamable-http)`

Live verification (per `TODO.md`): `http://localhost:8001/health` 200, backend `GET /api/docs/live-data` probes `MCP_SERVER_URL` via `httpx` 1s, frontend shows Active/Inactive.

---

## 3. Healthcare / fraud / insurance

Prompt labels `c2802a4` as healthcare/fraud/insurance. **Discrepancy — code wins:**

- `c2802a4` actually is `feat(landing): premium trust landing — Deep Trust Blue + Emerald, live estimate, compare, savings, security` (landing, not healthcare). Verified via `git show --stat c2802a4`.
- Actual healthcare/fraud/insurance feature commit is **`56afa27 feat: healthcare + fraud + insurance — deterministic, consent, human-review`** (verified, `56afa27e` == `56afa27` abbreviated). Stat shows:
  - Healthcare: `healthcare_providers`/`healthcare_quotes` 24h TTL, `healthcare_invoices` consent_scope `RECIPIENT_ONLY`, emergency opt-in, routes `/api/healthcare/*`.
  - Fraud: `fraud_flags`, `flag_evidence`, `review_actions` rationale>=20, `flag_cosigns` 2-reviewer, appeals SLA 48h, pure `anomaly_rules` functions, `sanctions_adapter`.
  - Insurance: `insurance_partners/products/policies/claim_referrals`, `LICENSED` requires `license_source_url`, `QUOTED->PENDING_PAYMENT->ACTIVE`, routes `/api/insurance/*`.

Range `56afa27e..HEAD` (17 commits) starts after `56afa27`, so `56afa27` itself is the base of the later landing/protection stack.

---

## 4. Landing rewrite + auth + i18n

Prompt chain `b13831d → c0bd258 → ded2709 → ef8e6fa` — **all four verified, order matches `git log 56afa27e..HEAD`**.

| Hash | Message |
|------|---------|
| `b13831d` | `fix(landing-integration): unify tokens, nav, i18n, auth, dashboard, honesty` |
| `c0bd258` | `test: e2e nav/i18n/auth/design/honesty + unit LanguageProvider/TopNav + backend auth contract` |
| `ded2709` | `fix(frontend): auth signin suspense + healthcare/insurance/fraud TopNav + blue primary` |
| `ef8e6fa` | `fix(landing): feature suite + buttons + backend health + i18n pill + chrome` |

Two additional commits continue this track immediately after:

| `bdffebd` | `fix(auth/dashboard/landing): post-login redirect, dashboard DPS, hero dashboard CTA, TopNav Savings` |
| `cc0d7ae` | `fix(landing/healthcare/insurance): data-backed pages + live estimate + voice` |

E2E coverage added in `c0bd258` lives in `frontend/e2e/` (8 specs): `auth.spec.ts`, `backend-health.spec.ts`, `buttons-wired.spec.ts`, `design.spec.ts`, `honesty.spec.ts`, `i18n.spec.ts`, `landing-features.spec.ts`, `nav.spec.ts`.

---

## 5. Routes split + receipt print

Prompt `87d7c2b → 5ad3204` — **both verified**. Full sub-chain via `git log 56afa27e..HEAD`:

| Hash | Message |
|------|---------|
| `a644bdb` | `fix(transfers): select→confirm→send→receipt with auth gate + dashboard persistence` |
| `3aa97e9` | `fix(backend): deadline filtering + test_transfers idempotency` |
| `f2d1b27` | `fix(backend): idempotent transfers execute returns same receipt on retry` |
| `eca1c13` | `feat(protection): xPay Pathway & Earned Protection deterministic` (interleaves) |
| `a12a861` | `feat(routes): add Visa/Mastercard rails, landing→routes flow, receipt print` |
| `87d7c2b` | `fix(routes): guest fallback and suspense` |
| `f3588fa` | `fix(concerns): guest gate, expired quote, pathway comment, print footer, session cleanup, card rails tests` |
| `5ad3204` | `fix(tests): update route count for Visa/Mastercard, revert non-UAE corridors` |

`a12a861` introduces `visa_direct` + `mastercard_send` rails, `landing→routes` flow, receipt print. `87d7c2b` adds guest fallback + Suspense. `f3588fa` hardens guest gate, expired quote, pathway comment, print footer. `5ad3204` is HEAD.

---

## 6. Protection pathway

Prompt `a77a84c` and later `eca1c13` etc — **verified. `git log --all --oneline | grep -i protection` returns 2 hits; `a77a84c` is related by content but does not contain the word "protection" in its subject.**

| Hash | Subject | `grep -i protection`? | Notes |
|------|---------|------------------------|-------|
| `eca1c13` | `feat(protection): xPay Pathway & Earned Protection deterministic` | yes | Config `protection_tiers.json`, `routing_scorer` `is_xpay_pathway`/`protection_points_if_sent`, `protection` service (tiers/ledger/eligibility/benefit_issuer), Alembic `008_protection`, transfers `points_earned`/`tier`/`benefit_unlocked`, insurance/healthcare/landing/dashboard/savings integrations |
| `bbb68c1` | `fix(backend): persist protection points to DB and fix syntax` | no (body mentions protection) but `grep -i protection` **does** match per earlier run | Actually matched as `bbb68c1 fix(backend): persist protection points to DB and fix syntax` — yes it contains "protection" |
| `a77a84c` | `fix(backend): voucher/policy codes consistent between receipt and DB` | no | Part of pathway: uses DB issuer's `XPV`/`XPY-BEN` codes for receipt so `/api/protection/benefits` matches receipt |

Correct chronological order: `eca1c13` → `bbb68c1` → `a77a84c` (all three verified via `git show`). Re-running `git log --oneline --all | grep -i protection` now returns `bbb68c1` + `eca1c13`; `a77a84c` requires `--grep` or stat inspection.

---

## 7. Pending

### 7.1 Backend errors (2)

Verified via `python3 backend/tests/test_transfers.py` (stdlib unittest, no `pytest` installed at system level):

```
sqlalchemy.exc.OperationalError: (sqlite3.OperationalError) no such table: users
[SQL: SELECT users.id ... WHERE users.email = ?]  [parameters: ('admin@xpay.com',)]
Ran 3 tests in 0.587s — FAILED (errors=2)
```

Root cause: `xpay.db` exists (`0 bytes` at repo root) but `users` table not migrated. `backend/.venv` also has no `pytest`; `python -m pytest` fails (`No module named pytest`). `test_core.py` (23 tests) passes when run directly (`python3 backend/tests/test_core.py — OK`), confirming the 2 errors are DB-setup not logic. Fix: `alembic upgrade head && python backend/scripts/seed_db.py` (or `make setup`/`make smoke`).

Total backend tests discovered: 227 `def test_` across `backend/tests/*.py`.

### 7.2 Playwright runner

`frontend/e2e/` exists with 8 specs (87 lines sampled). `frontend/package.json` `devDependencies` lists `next`, `typescript`, `tailwindcss` but **not** `@playwright/test` directly; `frontend/package-lock.json` and `frontend/node_modules` do contain `@playwright/test ^1.41.2` (transitive via `preact`/`next` experimental testmode). No `playwright.config.*` at repo root or `frontend/` (checked `cat frontend/playwright.config.*` + `cat playwright.config.*` — both missing). `npm run` scripts expose `dev`/`build`/`start`/`lint` only. Pending: add `playwright.config.ts` and `test` script to run `frontend/e2e`.

### 7.3 KSA/MY card rails

Current `backend/tests/test_card_rails.py` (3 tests) covers `visa_direct` + `mastercard_send` determinism only for `corridor_code="uae_bd"`:

- `test_card_rails_present_in_quote` asserts both rails present.
- `test_card_rails_ranked_deterministically` asserts stable ordering + `true_net_receive_bdt` strings.
- `test_is_xpay_pathway_false_for_card_rails` asserts `is_xpay_pathway=False`, `protection_points_if_sent` 100 vs Stellar 500.

No KSA (`ksa_bd`) or MY (`my_bd`) corridor coverage in tests; `5ad3204` message notes "revert non-UAE corridors" and `f3588fa`/`87d7c2b` touched guest/route logic. Pending: add `ksa_bd`/`my_bd` corridor configs, extend `score_routes` + tests, verify `corridor.py` manifest.

### 7.4 Neon migration

`neon.ts` present (`@neon/config/v1`, `preview.realtime: true`, `auth: true`, `buckets.uploads private`). `.neon` points to `org-little-mountain-56141583` / `young-meadow-64585639` branch `production`. **Not yet wired to backend DB:** `backend/app/core/config.py` `DATABASE_URL` defaults to `sqlite+aiosqlite:///./xpay.db` with Docker override `postgresql+asyncpg://postgres:postgres@db:5432/xpay`; no `neon` connection string in `config.py` or `alembic/env.py` (which sets `sqlalchemy.url` from `settings.DATABASE_URL`). Alembic imports `protection`, `healthcare`, `fraud`, `insurance`, `planning`, `savings`, `user`, `docs` models. Pending: set `DATABASE_URL` to Neon pooled URL (via `neonctl` or env), run `alembic upgrade head`, seed, verify `GET /api/health`.

---

## Appendix — Actual commit list `56afa27e..HEAD` (17 commits)

```
5ad3204 fix(tests): update route count for Visa/Mastercard, revert non-UAE corridors
f3588fa fix(concerns): guest gate, expired quote, pathway comment, print footer, session cleanup, card rails tests
87d7c2b fix(routes): guest fallback and suspense
a12a861 feat(routes): add Visa/Mastercard rails, landing→routes flow, receipt print
a77a84c fix(backend): voucher/policy codes consistent between receipt and DB
bbb68c1 fix(backend): persist protection points to DB and fix syntax
eca1c13 feat(protection): xPay Pathway & Earned Protection deterministic
3aa97e9 fix(backend): deadline filtering + test_transfers idempotency
f2d1b27 fix(backend): idempotent transfers execute returns same receipt on retry
a644bdb fix(transfers): select→confirm→send→receipt with auth gate + dashboard persistence
cc0d7ae fix(landing/healthcare/insurance): data-backed pages + live estimate + voice
bdffebd fix(auth/dashboard/landing): post-login redirect, dashboard DPS, hero dashboard CTA, TopNav Savings
ef8e6fa fix(landing): feature suite + buttons + backend health + i18n pill + chrome
ded2709 fix(frontend): auth signin suspense + healthcare/insurance/fraud TopNav + blue primary
c0bd258 test: e2e nav/i18n/auth/design/honesty + unit LanguageProvider/TopNav + backend auth contract
b13831d fix(landing-integration): unify tokens, nav, i18n, auth, dashboard, honesty
c2802a4 feat(landing): premium trust landing — Deep Trust Blue + Emerald, live estimate, compare, savings, security
```

Base: `56afa27 feat: healthcare + fraud + insurance — deterministic, consent, human-review` (not in range, is the parent). Prior: `1f5310a feat(mcp): add corridors + compliance MCP servers...`.

### All hashes prompted — existence

| Prompt hash | `git show` | Note |
|-------------|------------|------|
| `5e2645f` | found | planning |
| `d85514b` | found | planning |
| `d38e425` | found | planning |
| `067eb63` | found | planning |
| `1f5310a` | found | MCP |
| `c2802a4` | found | but is landing, not healthcare — discrepancy noted, healthcare is `56afa27` |
| `b13831d` | found | landing |
| `c0bd258` | found | landing |
| `ded2709` | found | landing |
| `ef8e6fa` | found | landing |
| `87d7c2b` | found | routes |
| `5ad3204` | found | routes / HEAD |
| `a77a84c` | found | protection pathway (related) |
| `eca1c13` | found | protection |

No prompted hash was missing. Discrepancies are labeling/scope only (code wins).
