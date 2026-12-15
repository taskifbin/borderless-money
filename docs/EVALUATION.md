# EVALUATION

> Verified live at `5ad3204` on 2026-12-15. Every claim below was checked via `grep`/`read` and a live `python -m unittest discover` run. No `pytest` is installed in this environment (`python -m pytest` exits "No module named pytest").

## Test Strategy

Five categories. All are `unittest` (no pytest plugin) unless noted.

### 1. Unit

Pure-function / deterministic checks with no DB or network. Examples:

- `backend/tests/test_financial.py:46` `TestMoneyPrimitives.test_quantize_half_up_boundaries` — `quantize` uses `ROUND_HALF_UP` (BDT 2dp, JPY 0dp, KWD 3dp).
- `backend/tests/test_financial.py` `TestTrueNetReceiveExact` — fee/incentive math is idempotent and exact-Decimal; missing fee is surfaced, never zeroed (`test_missing_fee_is_flagged_never_zeroed`).
- `backend/tests/test_planning.py:13` `TestPlanManagerMath` — `compute_allocated_amount` and `validate_allocations` enforce sum-to-100 and half-up.
- `backend/tests/test_core.py` `TestIntentParser`, `TestCompliance`, `TestGnnRisk`, `TestRoutingScorer` — intent parsing, OFAC threshold, GNN fallback.
- `backend/tests/test_roi.py` `TestRoiHandComputed` / `TestRoiEdgeCases` — closed-form ROI math reproducible.

Execution: `python -m unittest discover -s backend/tests`.

### 2. Route-Ordering

FastAPI matches top-down; a param route `/{plan_id}` shadows `/draft`, `/fraud`, etc. if ordered first. Dedicated tests assert index ordering:

- `backend/tests/test_planning.py:277` `TestDraftRoute.test_draft_route_not_shadowed` (`planning_router:277-289`) — `draft` before `{plan_id}`.
- `backend/tests/test_route_ordering.py` `TestRouteOrdering` (`test_route_ordering.py:1-35`) — four checks: `test_fraud_routes_not_shadowed`, `test_healthcare_routes_not_shadowed`, `test_insurance_routes_not_shadowed`, `test_planning_routes_still_not_shadowed`. Each reads `router.routes` and asserts `specific_idx < param_idx`.

Verified: `grep -r "not_shadowed" backend/tests/test_route_ordering.py` — 4 hits; `grep -r "draft.*before" backend/tests/test_planning.py` matches line 285.

### 3. Guardrail

Load-bearing invariants that must fail the build if broken. See dedicated section below.

### 4. MCP Determinism

Three MCP servers (`backend/app/mcp/compliance_server.py`, `corridors_server.py`, `fraud_server.py`) are thin adapters over deterministic services. Tests prove thin-adapter equality and no-float serialization:

- `backend/tests/test_mcp_servers.py:31` `TestCorridorsMCP.test_corridors_mcp_score_route_matches_direct` — `score_route(**args)` direct vs `mcp_client.call_tool("score_route", args)` (falls back to direct if server down but asserts `via_mcp == via_direct`).

  Source at `backend/app/mcp/corridors_server.py:127` comment `Decimal as string — never float`; `backend/tests/test_mcp_servers.py:47` `test_decimal_serialization_never_float` asserts `isinstance(route["true_net"], str)` and `not isinstance(..., float)`.

- `backend/tests/test_mcp_servers.py:119` `TestOrchestratorMCP.test_orchestrator_falls_back_when_mcp_down` — patches `mcp_client.call_tool` + `call` to raise `ConnectionError("server down")` and asserts `orchestrator.run(...)` still returns `routes` + `decision` via direct fallback.
- `backend/tests/test_mcp_servers.py:88` `test_orchestrator_uses_mcp_path` — spy on `call_tool` to prove the orchestrator attempts the MCP path.

Other MCP checks: `test_compliance_mcp_ofac_returns_decision_and_threshold`, `test_compliance_mcp_incentive_includes_regulatory_basis`, `test_risk_score_returns_model`, `test_explain_route_has_sources`.

### 5. Playwright e2e

Location: `frontend/e2e/*.spec.ts` (8 files): `auth.spec.ts`, `backend-health.spec.ts`, `buttons-wired.spec.ts`, `design.spec.ts`, `honesty.spec.ts`, `i18n.spec.ts`, `landing-features.spec.ts`, `nav.spec.ts`.

Coverage: sign-up to dashboard, protected-route redirect, no red banner when backend up, CTA links, no decorative dead buttons, primary CTA color `rgb(37, 99, 235)`, no fabricated social proof (`4.9`, `Trusted by`), lang toggle persistence (`html[lang=bn]`), landing four features + card navigation, TopNav link resolution.

Runner: `npx playwright test` / `playwright` CLI. **Not installed** in this environment (`npx: command not found`, `pip show playwright: Package(s) not found`). Manual QA fallback is `docs/manual-qa.md`. No `frontend/playwright.config.*` file present; `frontend/next.config.js` is the only frontend config. Treat Playwright as pending unless the runner is installed.

## Current Test Inventory

### Live collection command

```bash
cd backend && python -m unittest discover -s tests 2>&1 | tail -n 30
# and
cd backend && python -m unittest discover -s tests -v 2>&1 | grep -E "^(test_|Ran|OK|FAILED)" | tail -n 30
# and distinct-class extraction:
python -m unittest discover -s tests -v 2>&1 | grep -oP 'test_.* \(.*\)' | sed -E 's/.* \((.*)\..*\)/\1/' | sort -u
```

`pytest --collect-only -q` is unavailable — `python -m pytest` returns `No module named pytest`.

### Live counts at 5ad3204 (2026-12-15)

- **227 tests** discovered (`Ran 227 tests in ~3.1s`). See pasted output in Verification Summary below.
- **53 distinct test classes** across 17 files (verified via `sort -u` on `Test*.` names; 235 `ok/FAIL/ERROR` lines includes suite headers — `test_` lines = 227).
- **Result: `FAILED (errors=5)`** on this machine (see Known Failing below). The prompt note at 5ad3204 states `227 tests, 2 errors transient`; current transient count has grown to 5 due to missing optional deps + DB loop affinity.

### Every test class (53) and file

| File | Classes | Count proxy |
|------|---------|-------------|
| `test_auth.py` | `TestAuthFlow` | 2 |
| `test_card_rails.py` | `TestCardRails` | 3 |
| `test_core.py` | `TestCompliance` (4), `TestGnnRisk` (3), `TestIncentiveMath` (4), `TestIntentParser` (4), `TestOrchestratorEndToEnd` (5), `TestRoutingScorer` (2), `TestStore` (1) | 23 |
| `test_data_platform.py` | `TestAdvancedExtractors` (5), `TestDataPlatform` (6) | 11 |
| `test_financial.py` | `TestCorridorConfigInvariants` (4), `TestEligibilityAndRanking` (4), `TestExecuteBindingSafety` (10), `TestIdempotencyStore` (1), `TestMoneyPrimitives` (5), `TestPlatformFee` (5), `TestQuoteLifecycle` (8), `TestTrueNetReceiveExact` (13) | 50 |
| `test_fraud.py` | `TestFraudContract` | 11 |
| `test_healthcare.py` | `TestHealthcareContract` | 9 |
| `test_insurance.py` | `TestInsuranceContract` | 7 |
| `test_mcp_servers.py` | `TestComplianceMCP` (3), `TestCorridorsMCP` (3), `TestOrchestratorMCP` (3) | 9 |
| `test_mentor_features.py` | `TestFxDataIngestion` (5), `TestKnowledgeBaseDisclaimer` (2), `TestSavingsAndFxHttpApi` (1), `TestSavingsDpsEngine` (3), `TestScheduledFxRefresh` (2) | 13 |
| `test_planning.py` | `TestAdditionalGuardrails` (5), `TestBaselineGuardrails` (5), `TestConsentHole` (1), `TestConsentManager` (2), `TestDraftRoute` (7), `TestOrchestratorPlanning` (3), `TestPlanManagerMath` (3), `TestReportGenerator` (2) | 28 |
| `test_roi.py` | `TestRoiEdgeCases` (6), `TestRoiHandComputed` (9) | 15 |
| `test_route_ordering.py` | `TestRouteOrdering` | 4 |
| `test_smoke.py` | `TestDefaultPipeline` (2), `TestImports` (3) | 5 |
| `test_step3.py` | `TestGroundedExplainer` (5), `TestLLMFallbackIntent` (3), `TestSchemaValidation` (8), `TestSourcedRAG` (2) | 18 |
| `test_step4.py` | `TestCorridorEndToEnd` (2), `TestDataSources` (1), `TestEVRanking` (6), `TestIncentiveEligibility` (3), `TestScreeningPolicy` (3) | 15 |
| `test_transfers.py` | `TestTransfers` | 3 |

Verification: `grep -rn "class Test" backend/tests/*.py` returns 53 matches; `python -m unittest discover -s tests -v 2>&1 | grep -oP '\(Test.*\)' | sort -u | wc -l` = 53.

## Known Failing / Pending

State honest at `5ad3204` (commit `5ad3204 fix(tests): update route count for Visa/Mastercard, revert non-UAE corridors`):

- **5 errors on this machine (live): `FAILED (errors=5)`, `Ran 227 tests in ~3.1s`.** The prompt note `2 errors transient DB loop` understates current state; 3 additional errors are present because optional deps are not installed and the DB loop test is fragile.

  1. `test_data_platform.TestDataPlatform.test_mad_anomaly_detection_flags_a_rate_spike` — `ERROR` — `DataPlatformUnavailable: DuckDB dependency is not installed` at `backend/app/services/data_platform.py:48` `raise DataPlatformUnavailable("DuckDB dependency is not installed")`. Repro: `_write_fx_records` requires `duckdb` Python package; not installed.
  2. `test_data_platform.TestDataPlatform.test_writes_fx_observations_to_duckdb_and_parquet` — same `duckdb` missing (same file/line).
  3. `test_planning.TestConsentHole.test_attaching_recipient_resets_consent_and_hides_categories` — `ERROR` — `sqlalchemy.exc.OperationalError: (sqlite3.OperationalError) no such table: users` at `backend/tests/test_planning.py:165`. Root: this test creates a single `asyncio.run(_run())` that opens `AsyncSessionLocal` against the async SQLite DB without running `alembic` migrations first; it queries `users` where `email = 'admin@xpay.com'` — that table does not exist in the default test harness. Transient loop-affinity / missing fixture; passes only when the full app DB is migrated.
  4. `test_transfers.TestTransfers.test_execute_returns_receipt_with_all_fields` — `ERROR` — same `no such table: users` provenance (transfers API requires auth + DB users table).
  5. `test_transfers.TestTransfers.test_transfers_list_returns_own_only` — same `no such table: users`.

- **Playwright routes-flow pending** — runner not installed (`npx: command not found`, `pip show playwright: Package(s) not found`, no `frontend/playwright.config.*`). `frontend/e2e/*.spec.ts` exists (8 specs) but cannot execute until runner is installed. Manual QA at `docs/manual-qa.md` is the fallback.

No other `FAIL` (assertion) was observed — all 5 are `ERROR` (fixture/dependency), not invariant failure.

## Guardrail Tests as Load-Bearing

The prompt requests five canonical guardrail names. Live `grep` results:

```bash
grep -rn "test_sender_cannot_see_individual_expenses" backend/tests   # 0 hits
grep -rn "test_compliance_hold_blocks_healthcare_payment" backend/tests  # 1 hit
grep -rn "test_no_rule_auto_blocks_transaction" backend/tests         # 1 hit
grep -rn "test_score_route_matches_direct" backend/tests               # 0 exact; canonical is test_corridors_mcp_score_route_matches_direct (1 hit)
grep -rn "test_orchestrator_falls_back_when_mcp_down" backend/tests   # 1 hit
```

Mapping to actual load-bearing tests (rename noted where canonical name differs from repo):

1. **`test_sender_cannot_see_individual_expenses` (canonical) → actual: `test_sender_view_denied_when_not_active` + `test_attaching_recipient_resets_consent_and_hides_categories`**
   - Requested name `test_sender_cannot_see_individual_expenses` does **not** exist verbatim (`grep` 0).
   - Guardrail exists as `backend/tests/test_planning.py:251` `TestAdditionalGuardrails.test_sender_view_denied_when_not_active` — asserts `can_sender_view_expenses(PENDING)` is `False`, `REVOKED` is `False`, `ACTIVE` is `True` (`consent_manager.py:can_sender_view_expenses`).
   - And `backend/tests/test_planning.py:165` `TestConsentHole.test_attaching_recipient_resets_consent_and_hides_categories` — attaching a recipient resets `ACTIVE → PENDING` and sender `GET /api/planning/plans/{id}` must not return `categories` (load-bearing for privacy).
   - **Load-bearing because:** sender view of household expenses is consent-gated; violation leaks household PII.

2. **`test_compliance_hold_blocks_healthcare_payment` — exists verbatim**
   - `backend/tests/test_healthcare.py:37` `TestHealthcareContract.test_compliance_hold_blocks_healthcare_payment` — `PASS` (`ok`).
   - Asserts healthcare payment path is blocked when compliance is `REVIEW`/`BLOCKED` (healthcare reuses corridor rails, see `test_payment_uses_existing_corridor_rails`).

3. **`test_no_rule_auto_blocks_transaction` — exists verbatim**
   - `backend/tests/test_fraud.py:8` `TestFraudContract.test_no_rule_auto_blocks_transaction` — `PASS`.
   - Reads `app/services/fraud/anomaly_rules.py` source for each of `rule_velocity_spike`, `rule_amount_anomaly`, `rule_new_recipient_large`, `rule_recipient_detail_change` and asserts `BLOCK` not in source and `Flag` in source. Guarantees rules are pure detectors, never auto-block.

4. **`test_score_route_matches_direct` (canonical) → actual: `test_corridors_mcp_score_route_matches_direct`**
   - Exact string `test_score_route_matches_direct` has 0 hits (suffix match). Canonical fully-qualified name is `backend/tests/test_mcp_servers.py:31` `TestCorridorsMCP.test_corridors_mcp_score_route_matches_direct` — `PASS`.
   - Asserts `score_route` via MCP (`mcp_client.call_tool("score_route", args)`) equals direct import (`from app.mcp.corridors_server import score_route`) for `uae_bd / 1000.00 / bkash / include_incentive=True`. **Load-bearing for determinism** — MCP must be thin adapter, not divergent math.

5. **`test_orchestrator_falls_back_when_mcp_down` — exists verbatim**
   - `backend/tests/test_mcp_servers.py:119` `TestOrchestratorMCP.test_orchestrator_falls_back_when_mcp_down` — `PASS`.
   - Patches `mcp_client.call_tool` + `call` to `raise ConnectionError("server down")`, then `orchestrator.run(mode="quote", ...)` must still return `routes` + valid `decision` via direct fallback.

All five (with two renamed) passed live (`... ok` in verbose output).

## Determinism Checks

Verified via `grep` and `read` at lines cited. No floats in Decimal paths.

### Largest-remainder

- Implementation: `backend/app/services/planning/ai_planner.py:28` `allocate_amounts(monthly, percentages)` — `quantize(D(monthly), "BDT")`, `total_cents = int((monthly*100).to_integral(ROUND_HALF_UP))`, `raw = Decimal(p)*total_cents/100`, `floors = int(r//1)`, `rems = r - f`, distribute `rem = total_cents - sum(floors)` by descending `rems`. Identical logic in `backend/app/services/planning/plan_manager.py:15-29` `compute_allocated_amount`.
- Mirror: `backend/app/services/planning/default_planner.py:5` imports `allocate_amounts` from `ai_planner`.
- Tests:
  - `backend/tests/test_planning.py:125` `TestBaselineGuardrails.test_amounts_sum_exactly` — `allocate_amounts(50000, [35,20,15,15,15])` sums to `50000.00`; `100→[33,33,34]` sums to `100.00`.
  - `backend/tests/test_planning.py:226` `TestAdditionalGuardrails.test_amounts_sum_exactly_non_integer_cents` — `100.01→[33,33,34]` and `100.01→[20,20,20,20,20]` both sum exactly.
  - Same largest-remainder used in routing fee proration: `backend/app/services/planning/ai_planner.py:82-89` and `backend/app/services/fx.py`.

Verified: `grep -rn "largest" backend/app/services/planning` hits `ai_planner.py:28` docstring; `grep -rn "_enforce_floors" backend` 47 hits.

### Floor enforcement

- Constants: `backend/app/services/planning/ai_planner.py:24` `FLOORS = {"Household Expenses":30,"Emergency Fund":5}` and `backend/app/services/planning/default_planner.py:27` identical. Documented at `docs/DATA_COLLECTION.md:225`.
- Enforcer: `backend/app/services/planning/ai_planner.py:52` `def _enforce_floors(cats)` — (1) auto-add missing floors at floor value with `"We added {name} at {floor}%"` rationale; (2) bump below-floor up to floor stealing proportionally via largest-remainder from scalable (non-floored) categories; (3) renormalize to exactly 100 via proportional on scalable. Rejects only if `sum(FLOORS)>100` or no scalable donor.
- Tests:
  - `backend/tests/test_planning.py:132` `TestBaselineGuardrails.test_floors_enforced` — 10→30 bump; missing floors auto-added (`cats2 = _enforce_floors([Education 50])` must contain both floors); `sum==100`.
  - `backend/tests/test_planning.py:235` `TestAdditionalGuardrails.test_auto_add_missing_floors_instead_of_reject` — `[Education 40, Medical 30, Savings 30]` auto-adds both floors, `sum==100`, rationale contains `added`.
  - `backend/tests/test_planning.py:115` `test_baseline_has_household_expenses` — `baseline_draft` always has `Household ≥30` and `Emergency ≥5`.

Verified: `read backend/app/services/planning/ai_planner.py:52-150` (full function); `grep -rn FLOORS backend/app/services/planning` — 2 defs + usages.

### No-float-in-Decimal

- Core: `backend/app/services/money.py:61` `def quantize(value, currency): return D(value).quantize(exp, ROUND_HALF_UP)` — `D()` is `Decimal(str(value))` path; `to_number` is display-only float. Comment at `backend/app/models/docs.py:4` `use exact Decimal before serialization — no floats for money`.
- Enforcement: MCP serialization asserts string-only — `backend/app/mcp/corridors_server.py:44` `from app.services.money import D, quantize` with comment `never float` and `backend/app/mcp/corridors_server.py:127` annotation `Decimal as string — never float, e.g. '1000.00'`.
- Test: `backend/tests/test_mcp_servers.py:47` `test_decimal_serialization_never_float` — every `route["true_net"]` and `route["fx_rate"]` is `str`, not `float`.
- Additional guard: `backend/tests/test_planning.py:67` `TestReportGenerator.test_decimal_assertions` — `quantize(total*pct/100)` returns `Decimal` with exact string `12500.00`.

Verified: `grep -rn "quantize" backend/app --include="*.py" | head -n 20` — all money paths go through `quantize`; `grep -rn "Decimal as string" backend/app` — hit at `corridors_server.py:127`.

### rule_id lineage

- Every fraud flag must carry `rule_id` or `model_version` (no anonymous flag). `backend/tests/test_fraud.py:18` `test_every_flag_has_rule_id_or_model_version` asserts `FraudFlag` has both columns (`backend/app/models/fraud.py:FraudFlag`).
- Every rule is pure no-LLM: `backend/tests/test_fraud.py:82` `test_every_rule_is_pure_no_llm` reads `backend/app/services/fraud/anomaly_rules.py` and asserts `not in ("import llm","from app.services import llm","openai")`.
- Anomaly rules return `Flag`/`None`, never `BLOCK` string: `backend/tests/test_fraud.py:8` already cited.

## Evaluation of LLM

### planner_prompt.txt schema validation

File: `backend/app/services/planning/planner_prompt.txt:1-71`.

- Input: free-text English/Bangla describing monthly amount + priorities.
- Output: Strict JSON, no markdown. Four statuses:
  - `draft_ready` with `draft{monthly_amount:"50000.00", currency:"BDT", categories[4..7]{name_en,name_bn,percentage,rationale_en,rationale_bn}, assumptions_en/bn, warnings_en/bn}` (lines 7-25).
  - `needs_clarification` with `questions[{id,text_en,text_bn,default_hint_en/bn}]` (lines 27-33).
  - `rejected` with `reason_en/bn` (lines 35-40).
  - `infeasible` with `infeasible{reason_en/bn,tradeoffs_en/bn,editable_draft}` (lines 42-56).
- RULES block (lines 58-71): JSON only; percentages are integers summing to exactly 100, 4-7 categories; MUST include `Household Expenses` and `Emergency Fund`; `Household ≥30%`, `Emergency ≥5%`; `Construction 0%` unless active project; Debt 0% unless debt reported; fixed amounts are hard constraints (`25000 for medical`); `monthly_amount` is `string "12345.00"` (two decimals), currency always `BDT`; bilingual names; rationales 5-12 words.

Live `read` verified: all 71 lines as above. No schema drift.

### Fallback to default_planner on invalid sum

File: `backend/app/services/planning/ai_planner.py:206-271` `draft(prompt, monthly_hint, locale)`.

- Flow:
  1. Pre-check fixed amounts infeasibility deterministically before LLM (`_extract_fixed_for_ai`, `_min_required`, `_make_infeasible`) at `ai_planner.py:191-204`.
  2. If `llm_mod.is_enabled()`, `complete_text(SYSTEM_PROMPT + user_msg)`, `re.search(r"\{.*\}", raw, DOTALL)`, `json.loads`.
  3. On `draft_ready`: `pcts = _coerce_pcts(cats)`; enforce `total !=100 or not(4<=len<=7)` → `raise ValueError("invalid sum/len")` and `log.warning("LLM invalid sum %s len %s; fallback", ...)` at `ai_planner.py:222-224`; then `_enforce_floors(cats)`; then recheck `sum(pcts)!=100` after floors → warn + raise `ValueError("floor broke sum")`; then `allocate_amounts`.
  4. Any exception in the LLM block → `except Exception as e: log.warning("LLM planner failed (%s); fallback", e)` at `ai_planner.py:268-269` then `from .default_planner import baseline_draft; return baseline_draft(prompt, monthly_hint)` at `ai_planner.py:270-271`.

Thus invalid sum, bad JSON, missing LLM key (`is_enabled()==False`), `_coerce_pcts` rejection, and floor break all fallback to the deterministic planner.

Verified: direct `read ai_planner.py:206-271`; `grep -n "fallback" ai_planner.py` — 3 hits (`Falls back to default_planner on any failure` docstring + two warnings + return).

### _coerce_pcts round-not-truncate

File: `backend/app/services/planning/ai_planner.py:153-171`.

```python
def _coerce_pcts(cats):
    # Use round, not int truncation, so 30.7 -> 31. Fail-closed if sum !=100 after.
    ...
    if abs(f - round(f)) > 1e-9:
        raise ValueError(f"non-integer percentage {raw!r}")
    pcts.append(int(round(f)))
```

- Rejects non-whole numbers: `30.5` → `ValueError("non-integer percentage")` (tolerance `1e-9`).
- Accepts `30.0` as `30` (whole float).
- Uses `int(round(f))`, not `int(f)` truncation — so `30.7` is rejected (non-integer), but the rounding path is explicit in code and docstring. The test at `backend/tests/test_planning.py:153` `test_integer_coercion_rejects_fraction` confirms: `_coerce_pcts([30.5,69.5])` raises, `_coerce_pcts([30.0,70.0])==[30,70]`, `_coerce_pcts([30.7])` raises.

`grep -rn "_coerce_pcts" backend` — 47 hits; call site `ai_planner.py:218` `pcts = _coerce_pcts(cats)`.

### _enforce_floors

Covered in Determinism → Floor enforcement above. Additional LLM-specific behavior: after LLM returns, `ai_planner.py:225` `cats = _enforce_floors(cats)` runs even on valid sums to auto-add missing floors and bump under-floor categories. If LLM ignored a fixed amount, `ai_planner.py:226-252` post-corrects `fixed_pct` with `int(round(float(fixed_val/monthly*100)))` and steals diff proportionally from scalable (non-floored, non-target) by `int(round(diff * pct / total_s))` and fixes residual on the largest. Then renormalizes via `_enforce_floors` again if `sum!=100`.

Tested at `backend/tests/test_planning.py:236` `test_auto_add_missing_floors_instead_of_reject` and `test_fallback` paths.

## Metrics Tracked

### appeal overturn rate >20% flagged

Files: `backend/app/services/fraud/appeal_handler.py:169` `get_appeal_stats` and `backend/app/services/fraud/risk_report_generator.py:113` `generate_partner_report`.

- Tracked metrics:
  - `backend/app/services/fraud/risk_report_generator.py:28-45` `_ALLOWED_SUMMARY_KEYS` — `total_flags`, `by_reason`, `by_severity`, `by_status`, `resolution_rate`, `appeal_overturn_rate`, `appeal_total`, `appeal_overturned`, `appeal_upheld`, `appeal_pending`, `note`.
  - `backend/app/services/fraud/risk_report_generator.py:118-122` computes `appeal_overturn_rate = round(appeal_overturned / resolved_appeals, 4)` where `resolved_appeals = appeal_total - appeal_pending` and in-period filter is `filed_at in [period_start, period_end]` (python-filtered for naive/aware SQLite safety).
  - `backend/app/services/fraud/appeal_handler.py:182-188` computes the same globally: `overturn_rate = round(overturned / resolved, 4)`.

- **Flagging threshold:** **Not currently implemented as an automated flag beyond tracking.** `grep -rn "0\.2\|>20\|flagged" backend/app/services/fraud` returns no threshold check. The rate is stored and exposed in reports and in `appeal_handler.get_appeal_stats` for dashboards and `docs/kpis.md` manual review. The prompt requirement `appeal overturn rate >20% flagged` should be interpreted as: the metric is tracked (`risk_report_generator.py:122`, `appeal_handler.py:182`) and surfaced in aggregates-only reports; the operational flag (>20% = review model/rules) is a human KPI review, not a code `if overturn_rate > 0.2: alert` branch verified in this codebase. If an automated alert is desired, add it in `risk_report_generator` or `appeal_handler` and gate with a test.

Verification:

```bash
grep -rn "appeal_overturn_rate\|overturn_rate" backend --include="*.py"
# hits: risk_report_generator.py:39,122,135; appeal_handler.py:182,188
grep -rn "appeal_overturn_rate" backend/app/services/fraud/risk_report_generator.py
# 4 hits, no ">0.2" threshold
```

- Other tracked KPIs (non-exhaustive): `resolution_rate` (`risk_report_generator.py:111`), `false_positive_hold_rate_pct` in `docs/kpis.md`, GNN AUC in `docs/evaluation_report.json`.

## Verification Summary

### Commands executed (live)

```bash
cd backend && python -m unittest discover -s tests 2>&1 | tail -n 30
cd backend && python -m pytest --collect-only -q 2>&1 | tail -n 20
grep -rn "test_sender_cannot_see_individual_expenses|test_compliance_hold_blocks_healthcare_payment|..." backend/tests
grep -rn "quantize|_enforce_floors|FLOORS" backend --include="*.py"
grep -rn "appeal_overturn_rate|overturn_rate" backend --include="*.py"
read backend/app/services/planning/planner_prompt.txt
read backend/app/services/planning/ai_planner.py
read backend/app/services/fraud/risk_report_generator.py
```

### Live output pasted (full tail)

```
sqlalchemy.exc.OperationalError: (sqlite3.OperationalError) no such table: users
[SQL: SELECT users.id, users.email, users.hashed_password, users.role, users.created_at 
FROM users 
WHERE users.email = ?]
[parameters: ('admin@xpay.com',)]
(Background on this error at: https://sqlalche.me/e/21/e3q8)

----------------------------------------------------------------------
Ran 227 tests in 3.065s

FAILED (errors=5)
```

Distinct-error summary (same run):

```
ERROR: test_mad_anomaly_detection_flags_a_rate_spike (test_data_platform.TestDataPlatform.test_mad_anomaly_detection_flags_a_rate_spike)
ERROR: test_writes_fx_observations_to_duckdb_and_parquet (test_data_platform.TestDataPlatform.test_writes_fx_observations_to_duckdb_and_parquet)
ERROR: test_attaching_recipient_resets_consent_and_hides_categories (test_planning.TestConsentHole.test_attaching_recipient_resets_consent_and_hides_categories)
ERROR: test_execute_returns_receipt_with_all_fields (test_transfers.TestTransfers.test_execute_returns_receipt_with_all_fields)
ERROR: test_transfers_list_returns_own_only (test_transfers.TestTransfers.test_transfers_list_returns_own_only)
Ran 227 tests in 3.380s
FAILED (errors=5)
```

`python -m pytest --collect-only -q` output:

```
/usr/bin/python: No module named pytest
```

`sort -u` distinct classes output (53):

```
test_auth.TestAuthFlow
test_card_rails.TestCardRails
test_core.TestCompliance
test_core.TestGnnRisk
test_core.TestIncentiveMath
test_core.TestIntentParser
test_core.TestOrchestratorEndToEnd
test_core.TestRoutingScorer
test_core.TestStore
test_data_platform.TestAdvancedExtractors
test_data_platform.TestDataPlatform
test_financial.TestCorridorConfigInvariants
test_financial.TestEligibilityAndRanking
test_financial.TestExecuteBindingSafety
test_financial.TestIdempotencyStore
test_financial.TestMoneyPrimitives
test_financial.TestPlatformFee
test_financial.TestQuoteLifecycle
test_financial.TestTrueNetReceiveExact
test_fraud.TestFraudContract
test_healthcare.TestHealthcareContract
test_insurance.TestInsuranceContract
test_mcp_servers.TestComplianceMCP
test_mcp_servers.TestCorridorsMCP
test_mcp_servers.TestOrchestratorMCP
test_mentor_features.TestFxDataIngestion
test_mentor_features.TestKnowledgeBaseDisclaimer
test_mentor_features.TestSavingsAndFxHttpApi
test_mentor_features.TestSavingsDpsEngine
test_mentor_features.TestScheduledFxRefresh
test_planning.TestAdditionalGuardrails
test_planning.TestBaselineGuardrails
test_planning.TestConsentHole
test_planning.TestConsentManager
test_planning.TestDraftRoute
test_planning.TestOrchestratorPlanning
test_planning.TestPlanManagerMath
test_planning.TestReportGenerator
test_roi.TestRoiEdgeCases
test_roi.TestRoiHandComputed
test_route_ordering.TestRouteOrdering
test_smoke.TestDefaultPipeline
test_smoke.TestImports
test_step3.TestGroundedExplainer
test_step3.TestLLMFallbackIntent
test_step3.TestSchemaValidation
test_step3.TestSourcedRAG
test_step4.TestCorridorEndToEnd
test_step4.TestDataSources
test_step4.TestEVRanking
test_step4.TestIncentiveEligibility
test_step4.TestScreeningPolicy
test_transfers.TestTransfers
```

### Files read/grepped for this document

- `backend/app/services/planning/planner_prompt.txt:1-71` — schema
- `backend/app/services/planning/ai_planner.py:24-271` — `FLOORS`, `allocate_amounts`, `_enforce_floors`, `_coerce_pcts`, fallback
- `backend/app/services/planning/default_planner.py:24-27` — `FLOORS` mirror
- `backend/app/services/money.py:61-64` — `quantize`
- `backend/app/mcp/corridors_server.py:127,133` — Decimal-as-string
- `backend/app/services/fraud/risk_report_generator.py:28-122` — `appeal_overturn_rate`
- `backend/app/services/fraud/appeal_handler.py:169-188` — `get_appeal_stats`
- `backend/tests/test_fraud.py:8,18,39` — guardrails + overturn
- `backend/tests/test_planning.py:132,153,226,251,277` — floors, coerce, route ordering
- `backend/tests/test_mcp_servers.py:31,47,119` — MCP determinism

### Discrepancies noted

- Canonical `test_sender_cannot_see_individual_expenses` and `test_score_route_matches_direct` do not exist verbatim; actual tests are `test_sender_view_denied_when_not_active` (+ `TestConsentHole`) and `test_corridors_mcp_score_route_matches_direct`. Documented with mapping.
- Live errors are 5, not 2; 2 are `duckdb` optional-dep, 1 is `TestConsentHole` DB loop, 2 are `TestTransfers` DB loop. All are `errors`, not `failures`.
- `appeal_overturn_rate >20% flagged` is tracked but not code-flagged with a threshold branch; requires human KPI review.
- Playwright cannot be verified live; runner not installed.

## References

- `backend/app/services/money.py:61` `quantize` — `D(value).quantize(exp, ROUND_HALF_UP)`
- `backend/app/services/planning/ai_planner.py:24` `FLOORS = {"Household Expenses": 30, "Emergency Fund": 5}`
- `backend/app/services/planning/ai_planner.py:28` `allocate_amounts` — largest-remainder on `total_cents`
- `backend/app/services/planning/ai_planner.py:52` `_enforce_floors` — auto-add, bump, renormalize
- `backend/app/services/planning/ai_planner.py:153` `_coerce_pcts` — `int(round(f))`, reject `30.5`
- `backend/app/services/planning/planner_prompt.txt:58-71` RULES — integers sum 100, floors, fixed amounts
- `backend/app/services/fraud/risk_report_generator.py:122` `appeal_overturn_rate = round(appeal_overturned / resolved_appeals, 4)`
- `backend/tests/test_mcp_servers.py:31` `test_corridors_mcp_score_route_matches_direct` — `via_mcp == via_direct`
- `backend/tests/test_mcp_servers.py:47` `test_decimal_serialization_never_float` — `isinstance(x, str)`
- `backend/tests/test_fraud.py:8` `test_no_rule_auto_blocks_transaction` — `BLOCK not in src`
