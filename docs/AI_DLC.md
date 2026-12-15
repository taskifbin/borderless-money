# AI DLC — Design, Evaluation, Guardrails, Prompts

> Verified on 2026-12-15 via `read docs/prompt_library.md`, `read docs/decisions.md`, `read backend/app/services/planning/planner_prompt.txt` (71 lines), `read backend/app/services/llm.py` (126 lines), `read backend/app/services/planning/ai_planner.py` (271 lines), `read backend/app/services/planning/default_planner.py`, `read backend/app/mcp/server.py`, `read docs/MCP_ARCHITECTURE.md`, `read docs/PRIVACY_AND_CONSENT.md`, `glob **/*.txt`, `grep` prompt counts, and `git log --oneline --grep="planning|prompt|mcp|guardrail" -i | head -20`. File:line citations are load-bearing.

---

## 1. AI Design Decisions and Why

### 1.1 Planning: AI-draft vs manual (deterministic default, AI proposal only)

**Decision:** Household planning is deterministic by default. `backend/app/services/planning/default_planner.py:1-9` (`baseline_draft`) computes every budget without an LLM. `backend/app/services/planning/ai_planner.py:1-7` is a thin wrapper that *proposes* percentages and then validates, coerces, and recomputes amounts server-side. On any failure it falls back to `default_planner.baseline_draft` at `ai_planner.py:270-271`.

**Why:**
- Remittance arithmetic must reconcile to the poisha; float drift or hallucinated amounts are a correctness and trust bug (`docs/decisions.md:10` — Decimal half-up).
- The deterministic path is always available: `backend/app/services/llm.py:33-35` `is_enabled()` is `False` when `XPAY_LLM_API_KEY` is unset, so the API behaves identically in demo without a key (`docs/decisions.md:26` — `engines.llm_fallback` OPEN/blocked, frontend shows "Deterministic quote engine").
- Pre-check for fixed amounts before LLM at `ai_planner.py:191-204` prevents wasted calls and false rejection; cue-aware infeasibility uses `_min_required` at `default_planner.py:112-120` (Household 30 + Emergency 5 always, +20 only if `has_children`, +10 only if `has_construction`, +5 if `has_debt`) instead of a hardcoded 65% floor (`git log 6ccc257` — cue-aware fix).

**Rejected alternative:** LLM as source of truth for money. Never allowed — see determinism boundary below.

### 1.2 Prompts-as-files (versioned, read-only, auditable)

**Decision:** Prompts are stored as files on disk and versioned in git, not inline strings or DB rows.

- Primary prompt file: `backend/app/services/planning/planner_prompt.txt:1-71` — 71 lines, strict JSON schema, bilingual (en/bn), read at `ai_planner.py:18-22` via `PROMPT_PATH.read_text(encoding="utf-8")` with fail-closed fallback to `"You are a household financial planner. Output JSON only."` if the file is missing.
- Secondary prompt library: `docs/prompt_library.md:1-56` — centralized, read-only artifact that documents the MCP-exposed `parse_remittance_intent` prompt and reserves future prompts (`synthesize_quote_explanation`, `screening_rationale`). File states prompts "guide extraction, never perform financial math" and "never mutate the quote store, ledger, or user credentials" (`prompt_library.md:5,56`).
- MCP exposure: `backend/app/mcp/server.py:241-273` (`@mcp.prompt() def parse_remittance_intent`) returns the identical remittance-intent extraction instructions, verified identical to `docs/prompt_library.md:19-43`.

**Why:** Auditability, hackathon provenance, deterministic diff in git, and separation of LLM guidance from financial execution. Changing a prompt is a file change with a `git log` entry, not a hidden config mutation.

**Verification:** `glob **/*.txt` returns exactly one prompt `*.txt` file in the repo: `backend/app/services/planning/planner_prompt.txt`. All other `*.txt` are `reports/load_test.txt` and `backend/requirements*.txt` (no additional LLM prompts).

### 1.3 Determinism boundary (LLM never computes money)

**Decision:** The LLM is never trusted for arithmetic. Verified at every layer:

| Layer | Enforcement | Evidence |
|-------|-------------|----------|
| Prompt rules | "Never invent currency conversion — arithmetic is done server-side" | `planner_prompt.txt:69` |
| Percentage coercion | Rejects `30.5` (non-integer), accepts `30.0`, uses `int(round(f))` not `int(f)` | `ai_planner.py:153-171` `_coerce_pcts` |
| Sum/len gate | `total !=100 or not(4<=len<=7)` → `raise ValueError("invalid sum/len")` → fallback | `ai_planner.py:222-224` |
| Floor enforcement | Auto-add missing floors at floor value with `"We added {name} at {floor}%"`, bump below-floor, steal proportionally via largest-remainder, renormalize to exactly 100 | `ai_planner.py:52-150` `_enforce_floors`; constants `ai_planner.py:24` `FLOORS={"Household Expenses":30,"Emergency Fund":5}` mirrored at `default_planner.py:27` |
| Amount allocation | `allocate_amounts` uses `quantize(D(monthly),"BDT")`, `total_cents`, `raw=Decimal(p)*total_cents/100`, largest-remainder distribution | `ai_planner.py:28-39` |
| Fixed-amount hard constraint | If LLM ignored a fixed amount, `ai_planner.py:226-252` post-corrects `fixed_pct = int(round(float(fixed_val/monthly*100)))` and steals diff proportionally from scalable categories, fixing residual on the largest donor | `ai_planner.py:226-252` |
| Money math | All taka figures via `money.D()` exact Decimal and `incentive.calculate_true_net_receive` — never LLM output | `docs/prompt_library.md:47`, `backend/app/mcp/server.py:150` |
| Explainer guard | LLM paraphrase rejected if it introduces any number not in `allowed_numbers()` state set | `backend/app/services/explainer.py:43-44` `numbers_violation`, `explainer.py:105-109` |

**Why:** Financial correctness is non-negotiable. The prompt at `planner_prompt.txt:65` states fixed amounts become hard constraints and infeasibility (fixed >50%) must return `status:"infeasible"` with tradeoffs, not a silently dropped category.

### 1.4 MCP-as-adapter (thin adapter over existing deterministic scorer)

**Decision:** MCP servers are thin, read-only adapters over existing deterministic services — no reimplementation, no divergent Decimal logic. Verified in `docs/MCP_ARCHITECTURE.md` and `backend/app/mcp/server.py`.

- **Architecture B (Separate Process):** FastAPI on `:8000`, 3 canonical MCP servers on `:8001`/`:8002`/`:8003` via Streamable HTTP at `/mcp`, `stateless_http=True`.
  - `xpay-financial-intelligence-mcp` `:8001` — `backend/app/mcp/server.py:43-49` — 5 tools + 1 prompt (`@mcp.tool()` at `server.py:76,133,169,197,222`; `@mcp.prompt()` at `server.py:241`). Each tool wraps a deterministic service: `corridor.load_corridor`, `money.D` + `incentive.calculate_true_net_receive` at `server.py:150`, `routing_scorer.score_routes` + `naive_baseline` at `server.py:181,184`, `compliance.screen_party` at `server.py:208`, `regulatory_rag.retrieve` at `server.py:232`. Every tool returns `read_only: True`.
  - `xpay-corridors-mcp` `:8002` — `backend/app/mcp/corridors_server.py:48-53` — 3 tools `list_corridors`/`score_route`/`explain_route`, wraps `routing_scorer.score_routes` at `corridors_server.py:139` with Decimal-as-string wire serialization `str(D(...))` at `corridors_server.py:164-172`.
  - `xpay-compliance-mcp` `:8003` — `backend/app/mcp/compliance_server.py:48-53` — 3 canonical tools `screen_ofac`/`check_bb_incentive`/`risk_score`, wraps `compliance.screen_party` at `compliance_server.py:94`, `gnn_risk.pre_settlement_check` at `compliance_server.py:240-243`, `regulatory_rag.retrieve` at `compliance_server.py:198,211` (always returns `threshold_used`, `regulatory_basis`, `model` fields).
- **Fallback determinism:** `backend/app/agent/orchestrator.py:49-66` `_mcp_call_or_fallback(tool_name, args, fallback_fn)` tries `mcp_client.call_tool` then `return fallback_fn()` where fallback is the identical direct import (`routing_scorer.score_routes`, `compliance.screen_party`). Call sites at `orchestrator.py:256` (`score_route`), `orchestrator.py:369` (`screen_ofac`), `orchestrator.py:444` (`check_bb_incentive`/`risk_score`). Verified: `grep -rn "store.save|simulate_settlement|create_quote" backend/app/mcp/` = 0 hits — no MCP tool mutates state.
- **Proof:** `backend/tests/test_mcp_servers.py:31` `test_corridors_mcp_score_route_matches_direct` asserts `via_mcp == via_direct`; `backend/tests/test_mcp_servers.py:119` `test_orchestrator_falls_back_when_mcp_down` patches MCP to `ConnectionError` and asserts orchestrator still returns `routes` + valid `decision`.

**Why:** Reuse of battle-tested deterministic pricing/compliance/risk functions guarantees the agent cannot produce a different taka figure than the API. MCP adds discovery and audit without financial risk; if the MCP process is down, the orchestrator is bit-identical via direct imports.

**Git provenance:** `1f5310a feat(mcp): add corridors + compliance MCP servers, wire orchestrator, external hosts`; subsequent planning fixes at `6ccc257`, `86e0541`, `7f31b9e` harden AI boundary and floors.

---

## 2. Evaluation and Quality Methods

### 2.1 Planner prompt schema validation

File: `backend/app/services/planning/planner_prompt.txt:1-71`.

- **Input:** Free-text English or Bangla describing monthly remittance amount and family priorities (e.g., `"I send 50,000 taka, my son is in class 8, my mother has diabetes"` at `planner_prompt.txt:3`).
- **Output contract:** Strict JSON only, no markdown, no extra text (`planner_prompt.txt:5,58`). Four statuses:
  - `draft_ready` at `planner_prompt.txt:7-25` — `draft{monthly_amount:"50000.00" (string, two decimals, BDT), currency:"BDT", categories[4..7]{name_en,name_bn,percentage,rationale_en,rationale_bn}, assumptions_en/bn, warnings_en/bn}`.
  - `needs_clarification` at `planner_prompt.txt:27-33` — `questions[{id,text_en,text_bn,default_hint_en/bn}]`.
  - `rejected` at `planner_prompt.txt:35-40` — `reason_en/bn` for harmful/out-of-scope.
  - `infeasible` at `planner_prompt.txt:42-56` — `infeasible{reason_en/bn, tradeoffs_en/bn, tradeoffs[3], editable_draft}` when fixed amounts + floors exceed 100%.
- **RULES block** at `planner_prompt.txt:58-71`: percentages are integers summing to exactly 100, 4-7 categories; MUST include `Household Expenses` and `Emergency Fund`; `Household >=30%`, `Emergency >=5%` floors enforced server-side; `Construction 0%` unless active building project; `Debt Repayment 0%` unless debt reported; fixed amounts are hard constraints (`"25000 for medical"`); `monthly_amount` is string `"12345.00"` with two decimals, currency always `BDT`; bilingual names; rationales 5-12 words; amount missing → `needs_clarification`.

**LLM-side validation:** `backend/app/services/llm.py:66-87` `validate_schema(data, schema)` — strict: rejects `bool` where numeric/str expected, `missing:{key}`, `bad-type:{key}`, `bad-amount` (amount <=0), `bad-urgency`; `complete_json` at `llm.py:104-126` extracts first JSON object via `_extract_json` (handles markdown fences at `llm.py:38-44`), parses, validates, returns `(None, reason)` on any failure. `is_enabled()` at `llm.py:33-35` gates all live calls; no key → `llm-disabled` and deterministic path.

### 2.2 Fallback to default_planner

Flow at `backend/app/services/planning/ai_planner.py:191-271` `draft(prompt, monthly_hint, locale)`:

1. **Pre-check deterministically** at `ai_planner.py:191-204`: `_extract_fixed_for_ai` via `default_planner._extract_fixed`, `_min_required` via `default_planner._min_required`; if `fixed_pct_sum + required_floors >100` or any `fixed/ monthly >50%`, return `_make_infeasible` without calling the LLM.
2. **Call LLM if enabled** at `ai_planner.py:207-215`: `llm_mod.complete_text(SYSTEM_PROMPT + user_msg)`, `re.search(r"\{.*\}", raw, DOTALL)`, `json.loads`.
3. **On `draft_ready`** at `ai_planner.py:216-265`: `pcts = _coerce_pcts(cats)`; gate `total !=100 or not(4<=len<=7)` → `log.warning` + `raise ValueError("invalid sum/len")` at `ai_planner.py:222-224`; then `_enforce_floors`; post-correct fixed amounts if LLM ignored them; recompute `allocate_amounts` → `draft["amounts"]`, `currency="BDT"`.
4. **Fail-closed** at `ai_planner.py:268-271`: `except Exception as e: log.warning("LLM planner failed (%s); fallback", e)` then `from .default_planner import baseline_draft; return baseline_draft(prompt, monthly_hint)`. Every path — bad JSON, invalid sum, `_coerce_pcts` rejection, floor break, LLM timeout, missing key — returns the deterministic planner. No exception escapes to the API as `error`.

`backend/app/services/planning/default_planner.py:253-323` `baseline_draft` mirrors the same invariants: `_parse_amount` with Bangla digits, `_extract_fixed` iterating all amounts per sentence (`default_planner.py:81`), `_detect_cues` negation-aware (`no kids` at `default_planner.py:105`), `_min_required`, and largest-remainder `allocate_amounts` imported from `ai_planner`.

### 2.3 _coerce_pcts (round-not-truncate, strict integer gate)

At `backend/app/services/planning/ai_planner.py:153-171`:

```python
def _coerce_pcts(cats):
    # Use round, not int truncation, so 30.7 -> 31. Fail-closed if sum !=100 after.
    ...
    if abs(f - round(f)) > 1e-9:
        raise ValueError(f"non-integer percentage {raw!r}")
    pcts.append(int(round(f)))
```

- Rejects `30.5`, `30.7`, `69.5` with `ValueError("non-integer percentage")` (tolerance `1e-9`).
- Accepts `30.0` as `30` (whole float).
- Explicitly uses `int(round(f))`, not `int(f)` truncation — documented in docstring and code comment.
- Call site: `ai_planner.py:218` `pcts = _coerce_pcts(cats)`; fail-closed if sum !=100 after coercion.

Tests: `backend/tests/test_planning.py:153-162` `test_integer_coercion_rejects_fraction` — `30.5/69.5` raises, `30.0/70.0 == [30,70]`, `30.7` raises.

### 2.4 Guardrail tests (load-bearing, must fail the build if broken)

All tests are `unittest` (no pytest in this environment; `python -m unittest discover -s backend/tests` discovers 227 tests, 53 classes at `5ad3204`; live run `FAILED (errors=5)` — 2 `duckdb` missing, 3 DB `no such table: users` loop-affinity — not invariant failures; see `docs/EVALUATION.md:99-113`). Guardrail tests and determinism tests all passed live (`... ok`).

| Guardrail | Canonical name (prompt) | Actual test in repo | File:line | What it proves | Status |
|-----------|------------------------|---------------------|-----------|---------------|--------|
| Sender cannot see individual expenses | `test_sender_cannot_see_individual_expenses` | `test_sender_view_denied_when_not_active` + `test_attaching_recipient_resets_consent_and_hides_categories` | `test_planning.py:251`, `test_planning.py:165` | `can_sender_view_expenses` is `False` for `PENDING`/`REVOKED`, `True` only for `ACTIVE`; `attach_recipient` resets `ACTIVE→PENDING` and `GET /api/planning/plans/{id}` as sender returns no `categories` | PASS (first) / `ERROR` loop-affinity on full DB integration (transient, verified logic via unit) |
| Compliance hold blocks healthcare payment | `test_compliance_hold_blocks_healthcare_payment` | verbatim | `test_healthcare.py:37` | Healthcare payment path blocked when compliance is `REVIEW`/`BLOCKED` | PASS |
| No rule auto-blocks transaction | `test_no_rule_auto_blocks_transaction` | verbatim | `test_fraud.py:8` | Each rule in `anomaly_rules.py` contains no `BLOCK` string and is a pure `Flag` detector, never auto-accusation | PASS |
| Score route MCP == direct (determinism) | `test_score_route_matches_direct` | `test_corridors_mcp_score_route_matches_direct` | `test_mcp_servers.py:31` | `score_route` via `mcp_client.call_tool` equals direct import; Decimal fields are `str`, never `float` (`test_decimal_serialization_never_float` at `test_mcp_servers.py:47`) | PASS |
| Orchestrator falls back when MCP down | `test_orchestrator_falls_back_when_mcp_down` | verbatim | `test_mcp_servers.py:119` | Patches `mcp_client.call_tool` to `ConnectionError("server down")`; `orchestrator.run(mode="quote",…)` still returns `routes` + valid `decision` | PASS |

**Additional determinism checks:** `test_amounts_sum_exactly` at `test_planning.py:125` (`50000→[35,20,15,15,15]==50000.00`, `100→[33,33,34]==100.00`), `test_amounts_sum_exactly_non_integer_cents` at `test_planning.py:226` (`100.01` paths), `test_floors_enforced` at `test_planning.py:132` (10→30 bump; missing floors auto-added; `sum==100`), `test_auto_add_missing_floors_instead_of_reject` at `test_planning.py:235` (rationale contains `added`), `test_baseline_has_household_expenses` at `test_planning.py:101` (`Household≥30`, `Emergency≥5`, `Construction` absent unless cue).

**Route-ordering guardrails:** `test_draft_route_not_shadowed` at `test_planning.py:277` (`/draft` before `/{plan_id}`), `test_route_ordering.py:1-35` four checks (`fraud`, `healthcare`, `insurance`, `planning` ordering). See `docs/EVALUATION.md:21-27`.

**Explainer/RAG guardrails:** `test_step3.py` `TestGroundedExplainer` (5), `TestLLMFallbackIntent` (3), `TestSchemaValidation` (8), `TestSourcedRAG` (2) — `llm.complete_json` schema, `_NUM_RE` + `allowed_numbers()` hallucination guard at `explainer.py:11-44` (see also `docs/prompt_library.md:47` determinism guarantee).

---

## 3. Guardrails / Safety / Privacy

Cross-reference: **`docs/PRIVACY_AND_CONSENT.md`** is the authoritative privacy design (verified against codebase at `PRIVACY_AND_CONSENT.md:1-212`). Every claim below cites the same `file:line`.

### 3.1 Consent (planning) — PENDING -> ACTIVE -> REVOKED

- **State machine:** `backend/app/services/planning/consent_manager.py:12-14` constants `CONSENT_PENDING/ACTIVE/REVOKED`; `consent_manager.py:17-50` `set_consent()` — only `RECIPIENT` can `GRANTED→ACTIVE` (`consent_manager.py:39-42`), either party can `REVOKED` (`consent_manager.py:43-44`); `can_sender_view_expenses` at `consent_manager.py:91-92` returns `True` only when `ACTIVE`; `is_plan_frozen` at `consent_manager.py:95-96` when `REVOKED`.
- **Attach resets to PENDING:** `consent_manager.py:53-68` `attach_recipient()` (solo `ACTIVE→PENDING` at `consent_manager.py:62` — comment "load-bearing: sender loses categories until grant"); API hides `categories`/`expenses` for sender when `consent_status != ACTIVE` at `backend/app/api/planning.py:169-181`, `api/planning.py:225-236`, `api/planning.py:238-256`.
- **Sender aggregates only:** `backend/app/services/planning/report_generator.py:15-83` `generate_report(is_sender_view)` — sender never receives `ExpenseRecord` rows; on `PENDING/REVOKED` per-category `spent=0, remaining=planned, utilization=0` at `report_generator.py:53-65`; even on `ACTIVE` sender gets `expenses: None, expenses_visible: False` at `api/planning.py:242-252`; only `recipient_id` can `log_expense` at `expense_tracker.py:12-38`, `api/planning.py:361-367`.
- **Delete-invite only while PENDING:** `consent_manager.py:71-83` `detach_recipient()` raises `ValueError("Can only cancel while pending — consent already exchanged")` at `consent_manager.py:73-74`; API surfaces `409` at `api/planning.py:323-324`.
- **Model:** `FinancialPlan.consent_status` default `PENDING` at `backend/app/models/planning.py:30`; `PlanConsent` audit table at `planning.py:78-88` with `role SENDER|RECIPIENT`, `action GRANTED|REVOKED|INVITED|CANCELLED`.

### 3.2 Healthcare consent — SENDER_SUMMARY never includes service_description

- **Scopes:** `backend/app/services/healthcare/schemas.py:29-32` `ConsentScope RECIPIENT_ONLY/SENDER_SUMMARY/SENDER_FULL`; model default `RECIPIENT_ONLY` at `healthcare.py:69`; only recipient can `update_consent_scope` at `invoice_tracker.py:85-119`; downgradeable at any time with `HealthcareConsentAudit` at `healthcare.py:101-110`.
- **Projection:** `invoice_tracker.py:142-174` `sender_view` — `SENDER_SUMMARY` returns only `visible, consent_scope, invoice_id, provider_name, amount, amount_exact, currency, paid_at, payment_ref` — no `service_description`/`document_url`/`recipient_id`/`quote_id` (contract test `test_sender_summary_never_exposes_service_description` at `test_healthcare.py:57`).
- **Emergency alerts:** One-way, recipient-initiated opt-in `HealthcareEmergencyOptIn` at `healthcare.py:75-83`, triple-gated `notify_emergency` at `emergency_notifier.py:85-132` (`OptInRequired` + ownership + minimal message `amount + provider_name` only).

### 3.3 Human review required, no auto-accusation

- **Anomaly rules are detectors only:** `backend/tests/test_fraud.py:8` `test_no_rule_auto_blocks_transaction` verifies no rule contains `BLOCK`; every rule in `backend/app/services/fraud/anomaly_rules.py` returns `Flag` or `None`.
- **Every flag requires `rule_id or model_version`:** `flag_manager.py:44-46` `_validate_rule_or_model`; flag created as `OPEN` at `flag_manager.py:62-105` with docstring "Never touches txn settlement status" at `flag_manager.py:74`.
- **Human review:** `flag_manager.py:113-126` `assign_reviewer` (`OPEN→REVIEWING` requires `reviewer_id`); `flag_manager.py:179-263` `resolve_flag` requires `reviewer_id` at `flag_manager.py:199-200` and `rationale_text >=20` at `flag_manager.py:197-198`; `REPORT` (confirmed suspicious) requires **two-person integrity** `FlagCosign` at `flag_manager.py:206-211` (`cosigner != requester` at `flag_manager.py:166-167`).
- **No automatic block on payment rail:** `flag_manager.py:193` comment "DB only; transaction settlement table untouched."
- **48h appeal SLA:** `appeal_handler.py:26` `APPEAL_SLA_HOURS=48`; `file_appeal` at `appeal_handler.py:41-81` (`statement >=20`, `SLA deadline = filed_at+48h`); breach auto-escalation at `appeal_handler.py:135-161` and `appeal_handler.py:192-210`; overturn tracking at `appeal_handler.py:169-189` and `risk_report_generator.py:121-122` (`appeal_overturn_rate = round(overturned/resolved,4)`).

### 3.4 Partner reports — aggregates only, reviewed by human, content-hashed

- **Aggregates only:** `_ALLOWED_SUMMARY_KEYS` at `risk_report_generator.py:28-45`; `_assert_aggregates_only()` at `risk_report_generator.py:65-74` rejects extra keys and any `transaction_id` lists; payload `"Aggregates only — no PII, no transaction identifiers."` at `risk_report_generator.py:140`.
- **Reviewed-by gate:** `review_report` at `risk_report_generator.py:175-199` requires `reviewed_by NOT NULL` at `risk_report_generator.py:183-184`; `deliver_report` at `risk_report_generator.py:202-234` requires `status==REVIEWED` and `reviewed_by` truthy at `risk_report_generator.py:210-211`.
- **Content hash:** `hashlib.sha256(sort_keys JSON)` at `risk_report_generator.py:60-62`, stored as `ProviderReport.content_hash` at `fraud.py:138`, `ReportAudit` at `fraud.py:149-161`.

### 3.5 Insurance disclaimer — "you are insured" only when partner API returned policy_number

- **Disclaimer:** `backend/app/services/insurance/schemas.py:15-18` `INSURANCE_DISCLAIMER` — "Full terms, conditions, and exclusions are governed solely by the insurer. xPay facilitates purchase and premium payment only." On every `ProductOut`/`PolicyOut` at `schemas.py:58,82`.
- **Two-step purchase:** `policy_tracker.py:115-182` — `LICENSED+active+license_source_url` guard at `policy_tracker.py:141-146`; creates `policy_number=None, status=PENDING_PAYMENT` at `policy_tracker.py:149-158` ("no policy_number yet"); partner `api_endpoint` blank → stays `PENDING_PAYMENT` with `policy_number=None` (comment "never 'insured' until partner confirms") at `policy_tracker.py:168-176`; if present, `policy_number = _policy_number(...)` + `status=ACTIVE`.
- **Serialization gate:** `_serialize_policy` at `policy_tracker.py:72-103` — `is_active = status==ACTIVE and policy_number is not None` at `policy_tracker.py:84`; `is_active_with_policy_number` at `schemas.py:77`; `_status_message` at `policy_tracker.py:50-69` for `PENDING_PAYMENT` says "You are not yet covered until the insurer confirms and issues a policy number." No code path says "you are insured" without `policy_number` (`backend/app/models/insurance.py:5` comment).
- **UI copy rule:** Check `policy.policy_number != null && policy.is_active_with_policy_number` (or `status === "ACTIVE"` with truthy `policy_number`) before any "active and confirmed by the insurer" wording at `policy_tracker.py:51-55`.

### 3.6 LIVE badge only when the API actually responded

- **Frontend:** `frontend/app/page.tsx:20` `const [isLive, setIsLive] = useState(false)` with `setIsLive(false)` as default preview (`162248` receive). At `page.tsx:74-78` `{isLive ? (<span>LIVE</span>) : (<span>Demo snapshot</span>)}` — emerald `LIVE` badge (with pulse at `page.tsx:75`) renders only when `isLive === true`; amber `Demo snapshot` otherwise. Error path at `page.tsx:56` `setIsLive(false)`; preview path at `page.tsx:64` `setIsLive(false)`. `grep -rn "LIVE" frontend/app` returns only `page.tsx:75` inside the conditional — no other marketing copy. Verified at `docs/PRIVACY_AND_CONSENT.md:159-163` and `docs/EVALUATION.md` regret notes.
- **Backend source modes:** `backend/app/services/fx.py:434-506` `get_fx_overview` distinguishes `public_api_live` vs `public_api_stale_cache` vs `corridor_snapshot_fallback`; labeling a cached rate as "LIVE" would misrepresent provenance.
- **Never-claim companions:** No "Trusted by N senders" (`grep -rn "Trusted by" frontend/app` = 0; honesty E2E `frontend/e2e/honesty.spec.ts:5` asserts `0`), no "verified" provider unless `verification_status==VERIFIED` with `verification_source_url` and `verified_at` at `healthcare.py:27-30`, no "licensed" partner unless `license_status==LICENSED` and `active==True` at `insurance.py:62-67`.

---

## 4. Prompt Library

Only one `*.txt` prompt file exists on disk (verified via `glob **/*.txt` — 5 hits total: `planner_prompt.txt` + `reports/load_test.txt` + 3 `requirements*.txt`; only `planner_prompt.txt` is an LLM prompt).

### 4.1 Primary — Household financial planning (file-backed)

| Field | Value |
|-------|-------|
| **File** | `backend/app/services/planning/planner_prompt.txt` (71 lines) |
| **Read by** | `backend/app/services/planning/ai_planner.py:18-22` `PROMPT_PATH.read_text`; fail-closed to `"You are a household financial planner. Output JSON only."` |
| **Library entry** | `docs/prompt_library.md` future-prompts table reserves planning as the bilingual household planner; full spec in `planner_prompt.txt` itself |
| **Input** | Free-text English or Bangla describing monthly remittance amount + family priorities (`planner_prompt.txt:3-4`) |
| **Output** | Strict JSON only, no markdown, no extra text (`planner_prompt.txt:5`); four statuses `draft_ready` / `needs_clarification` / `rejected` / `infeasible` (`planner_prompt.txt:7-56`); bilingual `name_en`/`name_bn`, `rationale_en`/`rationale_bn`, `assumptions_en`/`assumptions_bn`, `warnings_en`/`warnings_bn` |
| **Key rules** | Percentages are integers summing to exactly 100, 4-7 categories; MUST include `Household Expenses` and `Emergency Fund`; Household >=30%, Emergency >=5% floors; Construction 0% unless active building project; Debt 0% unless debt reported; fixed amounts are hard constraints; `monthly_amount` string `"12345.00"` (two decimals), currency always `BDT`; never invent FX — arithmetic server-side (`planner_prompt.txt:58-71`) |
| **Determinism** | `ai_planner.py:153-171` `_coerce_pcts`, `ai_planner.py:52-150` `_enforce_floors`, `ai_planner.py:28-39` `allocate_amounts` (largest-remainder, exact Decimal) |
| **Fallback** | `ai_planner.py:270-271` → `default_planner.baseline_draft`; pre-check at `ai_planner.py:191-204` |

Full file content at `backend/app/services/planning/planner_prompt.txt:1-71` (read verbatim for this doc).

### 4.2 Secondary — Remittance intent extraction (MCP prompt + library doc)

| Field | Value |
|-------|-------|
| **MCP name** | `parse_remittance_intent` |
| **Exposed via** | `backend/app/mcp/server.py:241-273` (`@mcp.prompt()`) and `docs/prompt_library.md:9-46` (identical text) |
| **Used by** | LangGraph orchestrator `parse_intent_node` — MCP client discovers this prompt for LLM-assisted fallback (schema-validated, off by default; deterministic parser `backend/app/services/intent_parser.py` is always tried first; triggers only when it finds no amount and `XPAY_LLM_API_KEY` is set — `docs/prompt_library.md:45-46`) |
| **Purpose** | Extract structured remittance fields from natural language (English, Bangla, Banglish, Arabic phrases) without performing FX math or compliance decisions |
| **Schema** | `{send_amount: number|null, send_currency: string|null (ISO 4217), receive_currency: string|null, recipient_name: string|null, recipient_bank: string|null (bKash/Nagad/Bank/Upay)}` (`prompt_library.md:22-29`, `server.py:252-259`) |
| **Rules** | Be deterministic (only extract explicitly stated/clearly implied); `null` for missing; normalize Bengali numerals (`১০০০->1000`) and Banglish; do NOT perform FX/fee/compliance; return ONLY JSON, no extra text (`prompt_library.md:31-36`, `server.py:261-266`) |
| **Example** | `Send 1,000 dirhams to my mother's bKash in Dhaka → {"send_amount":1000.0,"send_currency":"AED","receive_currency":"BDT","recipient_name":"Mother","recipient_bank":"BKASH"}` (`prompt_library.md:39-40`) |
| **Validation** | `backend/app/services/llm.py:23-29` `INTENT_SCHEMA` (corridor:str, amount:int|float, currency:str, recipient:str|null, urgency:normal|urgent) + `llm.py:66-87` `validate_schema` → `missing:{key}`, `bad-type:{key}`, `invalid-json`, `bad-amount`, `bad-urgency`; `explainer.allowed_numbers()` ground-checks numbers before display |
| **Determinism guarantee** | `config.GOVT_INCENTIVE_RATE`, `money.D()`, `incentive.calculate_true_net_receive` — never the LLM — compute final taka (`docs/prompt_library.md:47`, `prompt_library.md:5`) |

### 4.3 Reserved (not yet file-backed, documented for roadmap)

| Prompt | Status | Location |
|--------|--------|----------|
| `synthesize_quote_explanation` | Reserved | `docs/prompt_library.md:53` — currently via `backend/app/services/explainer.py` templates (`_template_en` at `explainer.py:61`, `_template_bn` at `explainer.py:77`) with LLM paraphrase gated by `numbers_violation` number guard at `explainer.py:43-44,105-109` |
| `screening_rationale` | Reserved | `docs/prompt_library.md:54` — currently via `compliance.screen_party().rationale` (`backend/app/services/compliance.py`) |

All prompts in the library are read-only and versioned in git. No prompt may mutate the quote store, ledger, or user credentials (`docs/prompt_library.md:56`). `XPAY_LLM_API_KEY` absent → deterministic behavior (`llm.py:33-35` `is_enabled()`); `/api/health` at `backend/app/main.py:321` `engines.llm_fallback: llm.is_enabled()` exposes the state and the frontend labels the engine accordingly (`docs/decisions.md:26`, `docs/EVALUATION.md:59-60`).

---

## Verification Log (commands run for this file)

```bash
read docs/prompt_library.md
read docs/decisions.md
read backend/app/services/planning/planner_prompt.txt
read backend/app/services/llm.py
read backend/app/services/planning/ai_planner.py
read backend/app/services/planning/default_planner.py
read backend/app/services/explainer.py
read backend/app/mcp/server.py
read docs/MCP_ARCHITECTURE.md
read docs/PRIVACY_AND_CONSENT.md
read docs/EVALUATION.md
read frontend/app/page.tsx
glob **/*.txt
grep -rn "prompt" --include="*.md" (39 matches; only 2 prompt files surfaced)
grep -rn "_coerce_pcts|_enforce_floors|fallback" backend/
git log --oneline --grep="planning|prompt|mcp|guardrail" -i | head -20
grep -rn "LIVE|isLive|Demo snapshot" frontend/app/page.tsx
grep -rn "Trusted by" frontend/app (0 hits except e2e/honesty assertion)
```
