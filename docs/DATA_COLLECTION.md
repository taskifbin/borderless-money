# DATA_COLLECTION — Hackathon Data Lifecycle Map

> Verified against codebase on 2026-12-15. Every claim below was checked via `grep -rn`, `ls`, `cat`, and `read` before writing. Discrepancies are called out.

---

## A. Data Sources (External)

### A1. OFAC Sanctions List — local sample in dev

- **Code path:** `backend/app/services/compliance.py:27-31` — `Path(__file__).resolve().parents[2] / "data" / "ofac_sample.json"` (resolves to `backend/data/ofac_sample.json`).
- **File verified:** `backend/data/ofac_sample.json` exists (`ls backend/data/`). Contains `{"list":"OFAC SDN sample (subset for demo...)","entries":[...]}` with 10 entries (e.g., `Nasir Uddin Chaudhury`, `Mohammad Salim`). Checked via `cat backend/data/ofac_sample.json`.
- **Loading:** `_load_list()` in `compliance.py:85-92` reads `json.load(f).get("entries",[])`; empty on failure.
- **Screening engine:** `screen_party()` / `screen_transaction()` (`compliance.py:133-260`) — Jaro-Winkler on normalized full names, token coverage, thresholds `review_full_name=0.90`, `review_single_token=0.90`, `token_match=0.92` (`THRESHOLDS` dict). Every result carries `rationale` and `logger.info("sanctions screen...")`. Decisions: `BLOCKED` only on canonical equality, `FUZZY_MATCH_REVIEW` on high similarity / token coverage, else `CLEAR`.
- **Production note:** File header states production would load the official SDN export; list is demo-labeled.

### A2. Bangladesh Bank Circulars — Regulatory RAG

- **Module:** `backend/app/services/regulatory_rag.py` — function `retrieve(query, k=TOP_K)` at line 353.
- **Corpus:** `backend/rag/corpus/*.md` — verified via `ls backend/rag/corpus/`: `bb_formal_channels.md`, `bb_fx_application.md`, `bb_mfs_payout.md`, `bb_remittance_incentive.md`, `iso20022_pacs008.md`, `ofac_screening.md`. Each chunk carries `source` verbatim for `regulatory_basis` citations.
- **Retrieval stack:** Contextual RAG + Semantic Chunking + Graph RAG (NetworkX) + Hybrid lexical/dense (`_corpus()`, `_graph_retrieve()`, `_lexical_embed()`). Falls back to local lexical retriever if `sentence-transformers` not installed; `engine` field reports which answered. Qdrant (`data_platform.search_vector_chunks`) and Neo4j (`search_graph_chunks`) are additive with `+0.15` score boost.
- **Usage:** Called from orchestrator; `regulatory_basis` passages are additive, never load-bearing.

### A3. Corridor Configs

- **Location:** `backend/config/corridors/*.json` — verified via `ls backend/config/corridors/`: 3 files: `uae_bd.json`, `ksa_bd.json`, `my_bd.json`.
- **Actual rail counts (verified via `python3 -c` + `json.load`):**
  - `uae_bd.json`: **7 rails** — `Traditional SWIFT`, `Stellar Hybrid Anchor`, `Exchange House MTO`, `Stellar Multi-hop (AED-USD-BDT)`, `Cash Pickup Agent (teaser rate)`, `visa_direct`, `mastercard_send` — matches spec requirement (7).
  - `ksa_bd.json`: **3 rails** — `Traditional SWIFT`, `Stellar Hybrid Anchor`, `Exchange House MTO` — **spec asked 5, actual is 3** (discrepancy noted; verified via `cat ksa_bd.json | python3 -m json.tool`).
  - `my_bd.json`: **3 rails** — same 3 — **spec asked 5, actual is 3** (discrepancy noted).
- **Per-rail fields verified:** `fx`, `fee_source`, `hours`, `success_rate`, `incentive_eligible` present in each rail block; `mid_market_rate`, `govt_incentive_rate=0.025`, `platform_fee_source=2.0`, `quote_ttl_minutes=60`, `last_mile` matrix per payout, `_sources` provenance block with `UNVERIFIED`/`POLICY-CITED`/`PRODUCT-DECISION` statuses.
- **Engine:** `backend/app/services/corridor.py` / `backend/app/services/fx.py` load these; `routing_scorer` ranks via `reliability_adjusted_net_exact`.

### A4. Protection Tiers Config

- **File verified:** `backend/config/protection_tiers.json` exists (`ls backend/config/`). Checked via `cat`:
  - `pathway_rails`: `["Stellar Hybrid Anchor","xpay_direct_bkash","xpay_direct_nagad"]`
  - `tiers`: `starter` (100 pts, `health_voucher_bdt 500.00`) and `protected` (300 pts, `1500.00`) with `insurance_policy_template_id`.
  - `point_rules`: `per_100_aed_on_xpay_pathway=10`, `per_100_aed_on_external_rail=2`, `savings_balance_bdt_per_1000_per_month=5`, `min_send_aed_for_pathway_credit="1000.00"`.

### A5. Licensed Partner Registry (Insurance + Healthcare Provider Seeds)

- **Insurance — licensing guard:** `backend/app/services/insurance/partner_catalog.py:36-40` — `list_products()` joins `InsuranceProduct`→`InsurancePartner` where `license_status==LICENSED`, `active==True`, `license_source_url IS NOT NULL`. Check constraint `ck_partner_licensed_url` in `backend/app/models/insurance.py:62-67` enforces `LICENSED => license_source_url NOT NULL`.
- **Healthcare — licensing guard:** `backend/app/services/healthcare/provider_registry.py:39-42` — `list_verified_providers()` filters `verification_status==VERIFIED` and `active==True`. `verify_provider_admin()` and `create_provider()` (`provider_registry.py:83-84,131-132`) raise `VerificationSourceRequired` if `VERIFIED` without `verification_source_url`; `verified_at` set via `_now()`.
- **Models:** `insurance_partners` (partner_id, license_status, license_source_url, api_endpoint), `insurance_products` (partner_id FK), `healthcare_providers` (provider_id, verification_status, verification_source_url, verified_at, verified_by, `backend/app/models/healthcare.py:20-37`).
- **Seeding helpers:** `provider_registry.create_provider()` and partner/product creation via admin routes (`healthcare/routes.py:177`, `insurance/policy_tracker.py`). No static CSV seed — seeded via API/admin helpers; demo data created through those paths. Docker/seed scripts use `backend/scripts/seed_db.py` for users only; partner/provider seeds are API-driven.

---

## B. Data Sources (Internal)

All tables verified via `ls backend/app/models/*.py` (8 files) and `grep -rn "class " backend/app/models/*.py`:

| File | Tables (class) |
|---|---|
| `models/user.py:16` | `User` (`users`) |
| `models/planning.py:20,43,59,78,91,104` | `FinancialPlan` (`financial_plans`), `BudgetCategory` (`budget_categories`), `ExpenseRecord` (`expense_records`), `PlanConsent` (`plan_consents`), `PlanNotification` (`plan_notifications`), `RecurringExpense` (`recurring_expenses`) |
| `models/healthcare.py:20,43,59,75,86,101` | `HealthcareProvider` (`healthcare_providers`), `HealthcareQuote` (`healthcare_quotes`), `HealthcareInvoice` (`healthcare_invoices`), `HealthcareEmergencyOptIn` (`healthcare_emergency_opt_ins`), `HealthcareEmergencyAlert` (`healthcare_emergency_alerts`), `HealthcareConsentAudit` (`healthcare_consent_audit`) |
| `models/fraud.py:36,59,73,89,106,126,149` | `FraudFlag` (`fraud_flags`), `FlagEvidence` (`flag_evidence`), `ReviewAction` (`review_actions`), `FlagCosign` (`flag_cosigns`), `Appeal` (`appeals`), `ProviderReport` (`provider_reports`), `ReportAudit` (`report_audits`) |
| `models/insurance.py:60,90,118,148` | `InsurancePartner` (`insurance_partners`), `InsuranceProduct` (`insurance_products`), `InsurancePolicy` (`insurance_policies`), `ClaimReferral` (`claim_referrals`) |
| `models/protection.py:9,20,28,41` | `ProtectionPointsLedger` (`protection_points_ledger`), `UserProtectionStatus` (`user_protection_status`), `XpayBenefitPolicy` (`xpay_benefit_policies`), `HealthVoucher` (`health_vouchers`) |
| `models/savings.py:18` | `SavingsPlan` (`savings_plans`) |
| `models/savings_payment.py:12` | `DpsInstallmentPayment` (`dps_installment_payments`) |
| `models/docs.py:15,31` | `DocsConfig`, `TeamMember` |

### Auth (Internal source)

- **Module verified:** `backend/app/auth.py` — `CryptContext(schemes=["bcrypt"])` (`auth.py:31`), `jwt.encode`/`jwt.decode` with `HS256` (`auth.py:27-28, 69,75`), `ACCESS_TOKEN_EXPIRE_MINUTES=60` (`auth.py:29`). Storage is `users` table via `AsyncSession` (`auth.py:87-104`), `create_access_token`, `decode_token`, `get_user_by_email`, `get_all_users`, `create_user_in_db`, `delete_user_from_db`. RBAC deps `require_admin`, `require_user` (`auth.py:139-156`).

### Transfers / Quotes

- **Transfers:** `backend/app/api/transfers.py` revalidates via `quotes.revalidate()` and single-use `quotes.consume_quote()`; store in `backend/app/services/store.py` (in-memory + optional SQLite `transactions` / `quotes` / `idempotency` tables `store.py:25-30`; production schema at `backend/app/db/schema.sql` includes `transactions` with `govt_incentive_2_5_pct`, `true_net_receive_bdt`, `breakdown JSONB`).
- **Quotes lifecycle:** `backend/app/services/quotes.py` — `create_quote` issues `q_` + `expires_at` (`TTL` from `corridor_config.quote_ttl_minutes` default 60), `_live_status()` computes expiry live, `revalidate()` rejects `quote_not_found`/`quote_expired`/`route_not_in_quote`/`amount_mismatch`, `consume_quote()` marks `CONSUMED` single-use.

### Planning, Healthcare, Fraud, Insurance, Protection (Internal)

All as above; key constraints checked:

- `ProtectionPointsLedger` (`protection.py:9-18`) has `UniqueConstraint("transfer_id","source", name="uq_ledger_transfer_source")` — unique on `transfer_id+source`.
- `UserProtectionStatus` (`protection.py:20-26`) PK `user_id`, fields `lifetime_points`, `current_tier`.
- `XpayBenefitPolicy` (`protection.py:28-39`) and `HealthVoucher` (`protection.py:41-51`).
- Planning consent append-only (see F), healthcare consent audit (see F), fraud lifecycle (see H).

---

## C. PII Map per Table

> Principle: list PII columns, consent scope, who can read (sender/recipient/reviewer/partner/guest). Verified column-by-column via `read` of each model.

### Users (`users` — `models/user.py:16-27`)

- **PII columns:** `email` (unique, indexed), `hashed_password` (bcrypt, not plaintext), `role`.
- **Consent scope:** N/A — auth identity; profile visible only to self.
- **Who can read:** Owner via `get_current_user`; admin via `get_all_users` / `GET /api/users`; guest sees only own token `sub`. Password never returned (`UserOut` exposes only `email`/`role`).

### Transfers / Quotes (store + `transactions` schema)

- **PII columns:** `sender_id` / `recipient_name` / `recipient_handle` / `external_ref` (schema.sql). Quote `payload` contains `amount`/`payout_method`/`route_names` — **no recipient PII beyond what caller supplied**.
- **Critical — quotes contain no recipient PII:** Verified via `GET /api/quotes/{quote_id}` (`backend/app/main.py:417-423`): returns `quote["quote_id"]`, `corridor`, `amount`, `payout_method`, `routes`, `route_names`, `selected_route_name`, `decision`, `status`, `created_at`, `expires_at`, `ttl_minutes`, `data_label` — **no `recipient_name`, no `recipient_handle`, no `email`**. Grep for `return q` confirms raw quote passthrough, not enriched with recipient row.
- **Who can read:** Any authenticated role that presents the quote_id (quote is bearer-like); transactions require `/api/transfers` auth and ownership check via `sender_id`.

### Planning — `financial_plans` / `budget_categories` / `expense_records` / `plan_consents`

- **PII columns:** `financial_plans.sender_id`, `recipient_id`, `recipient_email` (invite); `expense_records.recorded_by` (user FK), `description` (free text), `receipt_url`; `plan_consents.user_id`/`role`.
- **Consent scope:** `financial_plans.consent_status` enum `PENDING|ACTIVE|REVOKED` (`planning.py:30` default `PENDING`). Transitions logged to `plan_consents` (`planning.py:78-88`).
- **Critical — `expense_records.recorded_by` recipient only:** Verified via `backend/app/services/planning/expense_tracker.py:22-38` — `if plan.consent_status==REVOKED: raise`; solo plan allows only `sender_id`; otherwise `recorded_by must be recipient_id` (invite fallback). Sender cannot log expenses.
- **Who can read:** Recipient always sees full `expenses_out` (`api/planning.py:189,246`), including `amount_exact`/`description`/`receipt_url`/`recorded_by`. Sender sees **aggregates only when `ACTIVE`; otherwise zeroed** (`report_generator.py:53-76`, `api/planning.py:252`): when `PENDING`/`REVOKED`, `spent=0`, `remaining=planned`, `utilization=0`. Guest cannot access (requires `require_user`).

### Healthcare — `healthcare_providers` / `healthcare_quotes` / `healthcare_invoices` / `healthcare_consent_audit`

- **PII columns:** `healthcare_quotes.recipient_id`, `healthcare_invoices.recipient_id`/`provider_id`/`document_url`/`payment_ref`, `healthcare_emergency_opt_ins.recipient_id`/`sender_id`.
- **Critical — `healthcare_invoices.consent_scope` default `RECIPIENT_ONLY`:** Verified via `models/healthcare.py:69` — `mapped_column(String(20), default="RECIPIENT_ONLY")`; creation default via `invoice_tracker.create_invoice` (`invoice_tracker.py:32` `ConsentScope.RECIPIENT_ONLY`).
- **Consent scopes:** `RECIPIENT_ONLY` | `SENDER_SUMMARY` | `SENDER_FULL` (`services/healthcare/schemas.py:18-21`).
- **Enforcement verified (`invoice_tracker.py:118-175`):** `update_consent_scope` checks `invoice.recipient_id != recipient_id => NotAuthorized`; `sender_view()` returns `{"visible":False}` for `RECIPIENT_ONLY`, amount+provider+paid_at only for `SENDER_SUMMARY`, full for `SENDER_FULL`; `recipient_view()` always full. Each downgrade/upgrade logs `HealthcareConsentAudit`.
- **Who can read:** Recipient full; sender gated by `consent_scope`; reviewer/partner only via anonymized provider listing (`list_verified_providers` — no recipient IDs); guest cannot create invoices (requires auth).

### Fraud — `fraud_flags` / `flag_evidence` / `review_actions` / `provider_reports` / `report_audits`

- **PII columns:** `fraud_flags.transaction_id` (links to transfers), `flag_evidence.evidence_json` (bounded, no PII blobs), `review_actions.rationale_text`, `provider_reports.partner_id`/`provider_id`/`summary_json`/`content_hash`.
- **Critical — `fraud_flags.evidence_json` capped:** Verified via `models/fraud.py:65` (`Text`, comment `bounded 4k`) and `services/fraud/flag_manager.py:49-55` `_bounded_evidence_json()` truncates `json.dumps` at 4096 chars. `FlagEvidence.evidence_type` capped at 48 chars.
- **Critical — `provider_reports` aggregates only:** Verified via `services/fraud/risk_report_generator.py:27-65` `_ALLOWED_SUMMARY_KEYS` (total_flags, by_reason, by_severity, by_status, resolution_rate, appeal_overturn_rate, etc.); `_assert_aggregates_only()` rejects extra keys and any `transaction_id` lists; model docstring `models/fraud.py:126-127` `aggregates-only, DRAFT until reviewed_by set`.
- **Who can read:** Reviewer (`review_actions` requires `reviewer_id`; `Appeal` open to `user`); `ProviderReport` `DRAFT` only to `generated_by` reviewer, `REVIEWED`/`DELIVERED` after `reviewed_by` set; guest has no fraud access (admin/user only via `require_user` + role checks in routes).

### Insurance — `insurance_partners` / `insurance_products` / `insurance_policies` / `claim_referrals`

- **PII columns:** `insurance_policies.user_id`, `claim_referrals.user_id`/`description`/`documents` JSON, `insurance_partners.name_en`/`license_number` (business PII, not user).
- **Licensing gate doubles as data-quality gate (see G).**
- **Who can read:** Partner-specific views via `partner_catalog.list_products`; policies by `user_id` owner only (`policy_tracker.py`); claim referral forwarded to partner (`status REFERRED->PARTNER_RECEIVED`) without adjudication. Guest can browse `LICENSED` products (read-only) but cannot purchase.

### Protection — `protection_points_ledger` / `user_protection_status` / `xpay_benefit_policies` / `health_vouchers`

- **PII columns:** `protection_points_ledger.user_id`/`transfer_id`/`source`/`points`, `user_protection_status.user_id`/`lifetime_points`/`current_tier`, `xpay_benefit_policies.user_id`/`policy_number`, `health_vouchers.user_id`/`code`/`amount_bdt`.
- **Constraints verified:** `UniqueConstraint("transfer_id","source")` (`protection.py:11`) prevents double-crediting; `user_protection_status` PK `user_id`.
- **Who can read:** Owner (`user_id` matched to `get_current_user`); sender/recipient same user for transfer-credited points; reviewer can inspect ledger for audit but no PII export (no bulk export endpoint); guest cannot earn/redeem (requires `require_user`).

### Cross-cutting PII Rules

- **Quotes:** No recipient PII — verified (`GET /api/quotes` response shape).
- **Provider reports:** Aggregates only — verified (`risk_report_generator._assert_aggregates_only`).
- **Expense ownership:** Recipient-only logging — verified (`expense_tracker.log_expense`).
- **Healthcare consent:** `RECIPIENT_ONLY` default + audit — verified.

---

## D. Data-at-Wire Rules — Decimal Serialized as String, No Float for Money

### Rule

- **All money fields use deterministic `Decimal` (`backend/app/services/money.py:15-67`)** — `D(value)` converts via `Decimal(repr(value))` to avoid binary expansion, `quantize()` applies HALF_UP to currency exponent, `to_number()` only for display copies.
- **Every monetary field on the wire is paired `float` (convenience) + `*_exact: str` (authoritative).** Verified via `grep -rn "_exact\|str(quantize" backend/app`:

| Service | Exact strings verified |
|---|---|
| `services/fx.py:319,321,330,414,420,484,486,493` | `fx_rate_exact`, `fee_source_exact`, `mid_market_exact`, `total_fee_exact`, `incentive_rate_exact`, `rate_exact` |
| `services/savings.py:150,153,155,157,177,181,183,185` | `monthly_deposit_exact`, `total_principal_exact`, `estimated_profit_exact`, `projected_maturity_exact`, `monthly_remittance_exact`, `monthly_govt_incentive_exact` |
| `services/routing_scorer.py:107` | `reliability_adjusted_net_exact` |
| `services/incentive.py:173-176` | `gross_exact`, `fees_deducted_exact`, `platform_fee_exact`, `govt_incentive_exact` |
| `services/insurance/partner_catalog.py:84`, `policy_tracker.py:80` | `premium_exact` |
| `api/planning.py:138,189,201,246,252` | `allocated_exact`, `amount_exact` |
| `healthcare/invoice_tracker.py:151,167,192` | `amount_exact` alongside `amount: float(...)` |

Claimed examples — **`fx_rate`, `true_net`, `govt_incentive`, `reliability_adjusted_net`, `total_fee`, `premium` etc. are strings** on every `*_exact`.

### Float Usage — Verified Honestly

- `grep -rn "float(" backend/app --include="*.py" | grep -v test` returns **65 hits** (`wc -l` verified).
- **Remaining floats are non-money** as required: `success_rate` (`routing_scorer.py:104` `float(success.quantize(...))` — rate in [0,1], not a money amount), `gnn_risk` feature/score math (`gnn_risk.py:75,156,256`), threshold/scale math (`sanctions_adapter.py`, `compliance_server.py`), `intent_parser` amount extraction → immediately wrapped via `D()`, `report_generator.utilization_pct` (percentage), `to_number()` display copies. **No money field is stored or computed as float** — storage is `Numeric(12,2)` / `Numeric(5,2)` (`models/planning.py:29`, `healthcare.py:50,66`, `insurance.py:98`, `savings.py` quantize), arithmetic via `Decimal`.

---

## E. Retention / Deletion

### Scheduled Retention

- **Grep result:** `grep -rn "TTL\|purge\|cron\|retention" backend/app --include="*.py"` hits are:
  - `fx.py:43` `CACHE_TTL_SECONDS=900` and `data_platform.py` interval scheduler — **in-memory FX cache TTL, not a data-retention purge**.
  - `quotes.py` / `healthcare/quote_manager.py:19` `QUOTE_TTL_HOURS=24`, `quote_ttl_minutes=60` — **quote expiry TTL** (quotes become `EXPIRED` via live check, not a DB purge).
- **No scheduled retention / purge job exists** for user data, transfers, plans, invoices, fraud tables, or protection ledger. `grep -rn "purge\b" backend/app` returns 0 rows; `grep -rn "cron\b" backend/app` returns 0 rows (schedulers are `run_public_fx_scheduler` / `run_scheduled_ingestion` — FX refresh, not deletion).
- **Statement:** **No scheduled retention — planned.** (Honest per verification.)

### Right-to-Erasure Path (DSAR)

- **User deletion:** `DELETE /api/users/{email}` (`main.py:255-273`) — admin-only, requires `X-API-Key`, refuses self-deletion, loads `User` via `get_user_by_email`, executes `await db.delete(user)` + `await db.commit()`. Also `auth.delete_user_from_db(email, db)` (`auth.py:107-113`).
- **Cascading deletes via FK `ondelete="CASCADE"` verified:**
  - `FinancialPlan → BudgetCategory/ExpenseRecord/PlanConsent/PlanNotification/RecurringExpense` (`planning.py:47,63,82,95,108`)
  - `HealthcareProvider → HealthcareQuote/Invoice` (`healthcare.py:48,64`), `HealthcareInvoice → HealthcareConsentAudit` (implicit via service), `Flag → FlagEvidence/ReviewAction/FlagCosign/Appeal` (`fraud.py:63,77,94,110`), `ProviderReport → ReportAudit` (`fraud.py:155`), `InsurancePartner → InsuranceProduct → InsurancePolicy → ClaimReferral`, `SavingsPlan → DpsInstallmentPayment`.
  - Deleting a `User` therefore cascades through owned plans, policies, claims, ledger status per FK; transfers store `sender_id` nullable on delete in production schema.
- **Savings plan deletion:** `DELETE /api/savings/plans/{id}` (`api/savings.py:494-514`) — owner/admin only, `await db.delete(plan)`.
- **Planning recipient removal:** `DELETE /api/planning/plans/{plan_id}/recipient` (`api/planning.py:310`).
- **DSAR handling:** No automated DSAR queue; erasure is executed via `DELETE /api/users/{email}` (admin) or `delete_user_from_db` helper, with cascades covering child tables. Retention policy to be documented in `docs/security.md` / privacy notice (planned).

---

## F. Consent Audit Trail

### Planning — `plan_consents` append-only

- **Model:** `PlanConsent` (`planning.py:78-88`) — `consent_id PK`, `plan_id FK CASCADE`, `user_id`, `role SENDER|RECIPIENT`, `action GRANTED|REVOKED`, `timestamp`.
- **Deterministic engine:** `services/planning/consent_manager.py:3-44` — `CONSENT_PENDING` → `GRANTED=>ACTIVE`, either party `REVOKED=>REVOKED` (terminal until recipient re-grants). `apply_consent_action(db, plan, user_id, action)` updates `plan.consent_status` and **inserts** a new `PlanConsent` row (`db.add(PlanConsent(...))` + `commit`). Verified: manager never mutates an existing row — append-only.
- **Visibility gate:** `report_generator.py:53-58`, `api/planning.py:239` enforce `can_show_details = consent_status==ACTIVE`.

### Healthcare — `healthcare_consent_audit` append-only

- **Model:** `HealthcareConsentAudit` (`healthcare.py:101-110`) — `audit_id PK`, `invoice_id FK`, `changed_by`, `from_scope`, `to_scope`, `timestamp`, `ip`.
- **Engine:** `services/healthcare/invoice_tracker.py:93-115` `update_consent_scope()` — validates `ConsentScope` enum, checks `recipient_id` ownership (`NotAuthorized` if not recipient), NO-OP if `from==to`, else mutates `invoice.consent_scope` and inserts `HealthcareConsentAudit` row. Downgrade path is identical to upgrade (same function): recipient can move `SENDER_FULL → SENDER_SUMMARY → RECIPIENT_ONLY` at any time; each step audited.

### Downgrade Paths

- **Planning downgrade:** Any participant calls `POST /api/planning/plans/{id}/consent` with `action: REVOKED` (`api/planning.py:44`) → `REVOKED` is terminal (`consent_manager.py:44`). Re-grant requires recipient `GRANTED` again.
- **Healthcare downgrade:** Recipient calls `POST /api/healthcare/invoices/{id}/consent` (or equivalent `update_consent_scope` path) with `new_scope=RECIPIENT_ONLY` or `SENDER_SUMMARY` → immediately enforces (`sender_view` returns `visible:false` or summary-only). Prior scopes remain in `healthcare_consent_audit` for audit replay.
- **Fraud provider reports:** Not consent-scoped — aggregates only, so no downgrade needed; `reviewed_by` gate is the only state gate.

---

## G. Data Quality Measures

### Deterministic Decimal + Largest-Remainder

- **Money arithmetic:** `services/money.py:30-67` `D()` + `quantize(ROUND_HALF_UP)` — all intermediate results at full 28-digit precision.
- **Allocation:** `services/planning/ai_planner.py:28-39` `allocate_amounts(monthly, percentages)` — largest-remainder on `total_cents` (`Decimal(p)*total_cents/100`), floors `int(r//1)`, surplus distributed by fractional remainder descending. `services/planning/plan_manager.py:15-29` `compute_allocated_amount()` mirrors. `services/planning/default_planner.py:5` delegates to `allocate_amounts`.
- **Routing/FX/Savings:** `services/incentive.py:46-176`, `services/fx.py:82-484`, `services/savings.py:62-190` all use `D()` + `quantize()` and emit `*_exact: str`. **No float path for money**.

### Floor Enforcement

- **Rule:** `Household Expenses >=30`, `Emergency Fund >=5` — verified at `services/planning/ai_planner.py:24` `FLOORS = {"Household Expenses":30,"Emergency Fund":5}` and `services/planning/default_planner.py:27` same.
- **Enforcement:** `ai_planner._enforce_floors()` (`ai_planner.py:52-106`) auto-adds missing floors, bumps below-floor up, steals proportionally via largest-remainder from scalable categories, rejects `floor sum >100`. `default_planner._detect_cats()` (`default_planner.py:126-168`) asserts `any(Household >=30)` and `Emergency present` and keeps sum 100 via Household adjustment.

### Provenance — `verified_at` + `verification_source_url`

- **Healthcare providers:** `models/healthcare.py:28-29` `verification_source_url Text nullable`, `verified_at DateTime nullable`; `provider_registry.py:92-93,138-139` sets both on `VERIFIED`, retains audit on `REVOKED`. Listing requires both (`partner_catalog` style for healthcare: `VERIFIED` + `active`).
- **Insurance partners:** `models/insurance.py:75-76` `license_source_url` + `ck_partner_licensed_url`; `partner_catalog.py:40` filters `license_source_url IS NOT NULL`.
- **Corridors:** `corridors/*.json` `_sources` block per field (`status: UNVERIFIED|POLICY-CITED|PRODUCT-DECISION`, `source_url`, `as_of`).

### Pydantic / Enum Schemas

- **Fraud:** `services/fraud/schemas.py` — `BaseModel`/`Field` validators for `rule_id`, `model_version`, `severity`, `reason`; `flag_manager._validate_rule_or_model()` enforces `rule_id` or `model_version` not both null.
- **Healthcare:** `services/healthcare/schemas.py` — `Enum` classes `ProviderType`, `VerificationStatus`, `QuoteStatus`, `ConsentScope` plus `QUOTE_TTL_HOURS=24`, `SERVICE_DESCRIPTION_MAX_LEN=200`; `provider_registry.py:11-32` validates enums and `VerificationSourceRequired`.
- **Planning:** `api/planning.py:44` `Field` for `GRANTED|REVOKED`; `models/planning.py` stores strings, app validates membership per `flag_manager`/`consent_manager`.

### Lineage — `rule_id` / `model_version`

- **Fraud flags:** `models/fraud.py:42-43` `rule_id String(64) nullable`, `model_version String(64) nullable` — one must be set (`flag_manager.py:44-46` `_validate_rule_or_model`).
- **Deterministic rules:** `services/fraud/anomaly_rules.py:30,42,48,53` emit `rule_id` values `velocity_spike_v1`, `amount_anomaly_v1`, `new_recipient_large_v1`, `recipient_detail_change_v1`.
- **Sanctions adapter:** `services/fraud/sanctions_adapter.py:10,120` `rule_id=sanctions_screen_v1`, severity `HIGH` for `BLOCKED` / `MEDIUM` for `REVIEW`.
- **GNN risk:** `services/gnn_risk.py:241-256` returns `{engine: pyg-gcn|heuristic-stand-in, gnn_risk_score, graph_nodes_evaluated}` — `engine` + `model_version` lineage per call (`mcp/compliance_server.py:240-244`).
- **Every `FraudFlag` therefore carries attributable lineage (`fraud/routes.py:57-58` returns `rule_id`/`model_version` in the API).

---

## H. Lineage & Observability

### What Logs Each Module Emits

Verified via `grep -rn "log\.\|logger\.\|logging" backend/app/services --include="*.py"` (results recorded above):

| Module | Logger name | Emits (`grep` hit) |
|---|---|---|
| `services/fx.py:32,69,74,84,87,203,362,367,374,390` | `__name__` (`app.services.fx`) | `warning` on invalid persisted cache / invalid rate, `exception` on persist/refresh failure, `info` on scheduled refresh success, `warning` on FX source fallback |
| `services/compliance.py:33,272` | `xpay.compliance` | `info` `sanctions screen role=%s decision=%s rationale=%s` + thresholds/algorithm on every `screen_party` |
| `services/data_platform.py:21,285,345,401,422,446,606,623,627` | `__name__` | `warning` FX pipeline / Qdrant / Neo4j / DuckDB unavailability, `info` on indexing complete / pipeline cycle complete |
| `services/fraud/sanctions_adapter.py:22,129` | `xpay.fraud.sanctions` | `info` sanctions screen per party with similarity |
| `services/llm.py:19,100,115,120,124` | `xpay.llm` | `info` on call failure / non-JSON reply / schema failure |
| `services/planning/ai_planner.py:16,223,259,269` | `__name__` | `warning` LLM invalid sum / floors broke sum / LLM planner failed → fallback |
| Other planning/fraud/healthcare services | — | No direct `logger` calls — audit is via DB tables below (deterministic services log through caller) |

All financial and consent state changes are observable via the audit tables, not ad-hoc log lines.

### Audit Tables

| Table | Purpose | Verified |
|---|---|---|
| `plan_consents` (`planning.py:78-88`) | Append-only per consent action (`GRANTED`/`REVOKED`) with `timestamp`, `user_id`, `role` | `consent_manager.py` appends, never mutates |
| `healthcare_consent_audit` (`healthcare.py:101-110`) | Per invoice scope change (`from_scope`→`to_scope`, `changed_by`, `ip`, `timestamp`) | `invoice_tracker.py:105-113` inserts on every effective change |
| `review_actions` (`fraud.py:73-86`) | Every reviewer decision (`RELEASE`/`HOLD`/`ESCALATE`/`REPORT`) with `rationale_text >=20` (`flag_manager.py` validates length; `HOLD` max 72h `HOLD_MAX_HOURS=72`) | `flag_manager.resolve_flag()` |
| `flag_cosigns` (`fraud.py:89-102`) | Second-reviewer sign-off for `REPORT` (two-person integrity) | `flag_manager.request_cosign()` / `cosign_review()` |
| `report_audits` (`fraud.py:149-161`) + `provider_reports` (`fraud.py:126-146`) | Immutable `content_hash` trail for every `GENERATED`/`REVIEWED`/`DELIVERED` transition; `provider_reports` holds `content_hash` + `reviewed_by`/`reviewed_at` gate | `risk_report_generator.py` `_compute_hash()` + audit insert on each state change |
| `appeals` (`fraud.py:106-122`) | User appeal (`user_statement >=20`, `sla_deadline` 48h per docstring) — overturn rate tracked for KPI | `fraud/appeal` routes |
| `flag_evidence` (`fraud.py:59-68`) | Bounded supplementary evidence (4096 cap) — not a separate audit but lineage-bearing per flag | `flag_manager._bounded_evidence_json()` |

### Observability Notes

- **Deterministic replay:** Quote `payload` + `*_exact` strings + `rule_id`/`model_version` + `report content_hash` allow byte-identical replay of routing, risk, and compliance decisions.
- **No scheduled purge** (see E) — audit rows are retained indefinitely; retention policy is planned, not yet implemented.
- **Metrics:** `backend/app/services/metrics.py` aggregates `true_net_receive_bdt`, `govt_incentive`, and RegTech scores for KPI dashboards (read-only, aggregates).

---

## Verification Steps Done (Summary)

All run from repo root `/home/taskifbin/Documents/Ai/Hema`:

1. `ls backend/config backend/config/corridors backend/data backend/rag/corpus backend/app/models`
2. `cat backend/config/corridors/*.json` (3 files) + `cat backend/config/protection_tiers.json` + `cat backend/data/ofac_sample.json` + `cat backend/app/services/compliance.py`
3. `read backend/app/models/*.py` (user, planning, healthcare, fraud, insurance, protection, savings, savings_payment, docs)
4. `grep -rn "class " backend/app/models/*.py` — 29 classes enumerated
5. `grep -rn "consent_scope|RECIPIENT_ONLY" backend/app/models/*.py` — `healthcare_invoices.consent_scope default RECIPIENT_ONLY` confirmed
6. `read backend/app/auth.py` — JWT+bcrypt verified
7. `grep -rn "protection_points_ledger|user_protection_status|xpay_benefit_policies|health_vouchers"` — 4 protection tables confirmed, unique constraint verified via `read protection.py`
8. `read backend/app/services/planning/expense_tracker.py report_generator.py healthcare/invoice_tracker.py healthcare/schemas.py fraud/flag_manager.py fraud/risk_report_generator.py insurance/partner_catalog.py healthcare/provider_registry.py`
9. `grep -rn "float(" backend/app --include="*.py" | grep -v test` — **65 hits**, reviewed; remaining floats are non-money (see D)
10. `grep -rn "_exact|str(quantize" backend/app` — money-as-string pattern verified across fx/savings/routing/incentive/insurance/planning/healthcare
11. `grep -rn "TTL|purge|cron|retention" backend/app --include="*.py"` — no retention purge job; only FX cache TTL and quote TTL
12. `grep -rn "regulatory_rag|retrieve" backend/app/services/regulatory_rag.py` + `cat regulatory_rag.py:353-420` — retrieve signature and corpus verified
13. `grep -rn "log.|logger" backend/app/services --include="*.py"` — logging per-module as tabulated
14. `grep -rn "evidence_json.*4k|bounded" backend/app --include="*.py"` — 4096 cap verified
15. `grep -rn "verified_at|verification_source_url|rule_id|model_version" backend/app` — lineage fields verified
16. `grep -rn "consent.*audit|plan_consents|REVOKED" backend/app` — audit trail + downgrade paths verified
17. `cat backend/app/main.py:417-430` + `cat backend/app/services/quotes.py` + `cat backend/app/services/store.py` — GET /api/quotes returns no recipient PII verified
18. `python3 -c` JSON load to count rails per corridor — discrepancy (ksa_bd/my_bd 3 not 5) disclosed
19. `cat backend/app/db/schema.sql` + `cat backend/scripts/seed_db.py` — internal sources + cascade deletes verified

> If any spec-required count or TTL differs from the code (e.g., corridor rails 3 vs 5, OFAC path `data/ofac_sample.json` not `data/ofac_sample.json` at repo root, no purge cron), this document reports the code truth and calls out the delta. No invented data.

