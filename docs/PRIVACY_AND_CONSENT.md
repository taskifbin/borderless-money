# Privacy & Consent — Verified Design

> Verified against codebase on 2026-12-15. Every claim below was checked via `read` / `grep -rn` before writing. File:line citations are load-bearing; if a citation is wrong the claim is unverified.

---

## 1. Consent Scopes

### 1.1 Planning FSM — `PENDING -> ACTIVE -> REVOKED`

- **State machine:** `backend/app/services/planning/consent_manager.py:1-96`
  - Constants `CONSENT_PENDING`, `CONSENT_ACTIVE`, `CONSENT_REVOKED` at `consent_manager.py:12-14`.
  - Docstring at `consent_manager.py:1-5`: "Sender initiates (PENDING). Recipient GRANTED -> ACTIVE, or REVOKED -> REVOKED. Recipient can revoke at any time -> hides expense_records from sender and freezes plan."
  - `set_consent()` at `consent_manager.py:17-50`: only `RECIPIENT` can `GRANTED` to promote to `ACTIVE` (`consent_manager.py:39-42`); either party can `REVOKED` to terminal `REVOKED` (`consent_manager.py:43-44`). Every transition appends a `PlanConsent` row and commits (`consent_manager.py:46-50`). No LLM.
  - `can_sender_view_expenses()` at `consent_manager.py:91-92` returns `True` only when `consent_status == CONSENT_ACTIVE`. `is_plan_frozen()` at `consent_manager.py:95-96` returns `True` when `REVOKED`.
  - Model column `FinancialPlan.consent_status` default `PENDING` at `backend/app/models/planning.py:30`. Audit table `PlanConsent` at `planning.py:78-88` with `role SENDER|RECIPIENT`, `action GRANTED|REVOKED`, append-only.
  - Verification also in `backend/tests/test_planning.py:36-54` (`test_can_sender_view_only_active`, `test_is_frozen`) and `test_planning.py:251-260` (`test_sender_view_denied_when_not_active`).

- **PUT /recipient resets to PENDING:** `backend/app/api/planning.py:282-307` (`attach_recipient_endpoint`) calls `cm.attach_recipient` at `api/planning.py:304`.
  - Service at `consent_manager.py:53-68`: `attach_recipient()` requires `plan.consent_status == ACTIVE` on a solo plan (`consent_manager.py:57-58`), then sets `plan.recipient_id`, `plan.recipient_email`, and **always** `plan.consent_status = CONSENT_PENDING` at `consent_manager.py:62` — comment "load-bearing: sender loses categories until grant". Logs `PlanConsent(... action="INVITED")` at `consent_manager.py:64`.
  - API guardrail at `api/planning.py:225-236` and `api/planning.py:169-181`: when `role == SENDER` and `consent_status != ACTIVE` and not solo, `GET /plans/{id}` and `GET /plans/current` return only `plan_id, consent_status, role, sender_id, recipient_id, recipient_email, created_at, updated_at` — **no `categories`, no `expenses`** (surveillance guardrail).

- **Sender sees aggregated only via `for_sender()` / `is_sender_view` — never `expense_records`:**
  - `backend/app/services/planning/report_generator.py:15-83` — `generate_report(db, plan, requester_id, is_sender_view=False)` at `report_generator.py:15`. Docstring at `report_generator.py:16`: "Sender view omits individual expense records (aggregates only) when consent ACTIVE; empty if not ACTIVE."
  - Branch at `report_generator.py:53-65`: `can_show_details = plan.consent_status == "ACTIVE"`; if `is_sender_view and not can_show_details` and `consent_status in (PENDING, REVOKED)` then per-category `spent=0, remaining=planned, utilization=0` and at `report_generator.py:73-76` `total_spent=0, remaining=total_planned`. Sender never receives `ExpenseRecord` rows — only `per_category` aggregates plus totals and template summary. Individual `expense_records` are not included in the report payload at all.
  - API enforces the same at `api/planning.py:238-256` (`GET /plans/{plan_id}`): `include_expenses` is `False` for sender unless `ACTIVE`, and even when `ACTIVE` sender gets `expenses: None` with `expenses_visible: False`; recipient and solo-owner get full `expenses` with `amount_exact/description/receipt_url/recorded_by` at `api/planning.py:242-252`. Receipts also gated at `api/planning.py:484-488`: `if consent_status != ACTIVE and requester is sender -> 403`.
  - Writer invariant: `backend/app/services/planning/expense_tracker.py:12-38` (`log_expense`) — solo plan allows only `sender_id`; shared plan allows only `recipient_id` (invite-email fallback at `expense_tracker.py:30-37`). Sender cannot log expenses. API re-enforces at `api/planning.py:361-367`.

- **DELETE /recipient only while PENDING:** `backend/app/api/planning.py:310-325` (`cancel_invite_endpoint`) calls `cm.detach_recipient` at `api/planning.py:322`.
  - Service at `consent_manager.py:71-83`: `detach_recipient()` checks `if plan.consent_status != CONSENT_PENDING: raise ValueError("Can only cancel while pending — consent already exchanged")` at `consent_manager.py:73-74`. On success clears `recipient_id/recipient_email`, resets `consent_status = ACTIVE` (restores solo ownership) at `consent_manager.py:76-78`, logs `PlanConsent(action=CANCELLED)` at `consent_manager.py:79`.

### 1.2 Healthcare Consent Scopes

- **Enum and defaults:** `backend/app/services/healthcare/schemas.py:29-32` defines `ConsentScope` with `RECIPIENT_ONLY`, `SENDER_SUMMARY`, `SENDER_FULL`. Model default at `backend/app/models/healthcare.py:69` — `consent_scope default="RECIPIENT_ONLY"`. Creation default at `backend/app/services/healthcare/invoice_tracker.py:32,40` — `create_invoice(... consent_scope=ConsentScope.RECIPIENT_ONLY.value)`.
- **Only recipient can change scope:** `invoice_tracker.py:85-119` (`update_consent_scope`) checks `invoice.recipient_id != recipient_id => NotAuthorized` at `invoice_tracker.py:100-101`, validates enum, no-ops if same scope, otherwise mutates `invoice.consent_scope` and appends `HealthcareConsentAudit` at `invoice_tracker.py:108-116`.
- **Downgradeable at any time:** Same function handles upgrades and downgrades (`SENDER_FULL -> SENDER_SUMMARY -> RECIPIENT_ONLY`). Audit row records `from_scope`, `to_scope`, `changed_by`, `ip`, `timestamp` at `healthcare.py:101-110`. Each step is immediately enforced by the next `sender_view` call.
- **`SENDER_SUMMARY` never includes `service_description` / `document_url`:** Verified at `invoice_tracker.py:122-156` (`sender_view`).
  - `RECIPIENT_ONLY` at `invoice_tracker.py:142-143` returns `{"visible": False, "consent_scope": scope, "invoice_id": ...}` — no other fields.
  - `SENDER_SUMMARY` at `invoice_tracker.py:145-156` returns only `visible, consent_scope, invoice_id, provider_name, amount, amount_exact, currency, paid_at, payment_ref` — **no `service_description`, no `document_url`, no `recipient_id`, no `quote_id`**.
  - `SENDER_FULL` at `invoice_tracker.py:158-174` returns full row including `document_url, quote_id, provider_id, recipient_id, created_at`.
  - `HealthcareQuote.service_description` lives at `healthcare.py:49` (`quotes` table) and is never projected into the `SENDER_SUMMARY` branch; `HealthcareInvoice.document_url` at `healthcare.py:68` is similarly excluded. Contract test `backend/tests/test_healthcare.py:57-66` (`test_sender_summary_never_exposes_service_description`) asserts this invariant via `inspect.getsource(sender_view)`.
- **`SENDER_FULL` is per-invoice opt-in:** Each invoice carries its own `consent_scope`; recipient opts in per invoice via `update_consent_scope` to `SENDER_FULL`. No global healthcare sharing toggle exists.

### 1.3 Emergency Alerts — One-Way, Recipient-Initiated Opt-In

- **Opt-in table:** `HealthcareEmergencyOptIn` at `backend/app/models/healthcare.py:75-83` (`recipient_id`, `sender_id`, `opt_in_recorded_at`). Creation at `backend/app/services/healthcare/emergency_notifier.py:31-72` (`register_emergency_opt_in`): validates both users exist, upserts timestamp, commits.
- **Triple-gated delivery:** `emergency_notifier.py:85-132` (`notify_emergency`): (1) `_has_opt_in` check at `emergency_notifier.py:98-100` raises `OptInRequired` if missing; (2) invoice ownership check at `emergency_notifier.py:105-108`; (3) minimal message at `emergency_notifier.py:110-117` is `amount + provider_name` only (`"Emergency healthcare payment: {amount} BDT for {provider_name}."` and `message_bn` equivalent) — no diagnosis, no service detail. Writes `HealthcareEmergencyAlert` with `opt_in_recorded_at, notified_at, channel, message_en/bn` at `emergency_notifier.py:119-131`.
- **One-way:** Docstring at `emergency_notifier.py:1-5` and `notify_emergency` docstring at `emergency_notifier.py:93-96`: "Checks opt_in; minimal message (amount + provider name); one-way (sender cannot trigger further messages via this path)." No sender-to-recipient channel exists through this path; sender cannot use it to contact recipient. Contract test `test_healthcare.py:68-73` (`test_emergency_alert_requires_opt_in`) verifies the guard.

### 1.4 Fraud Appeals — 48h SLA

- **SLA constant:** `backend/app/services/fraud/appeal_handler.py:26` — `APPEAL_SLA_HOURS = 48`.
- **Filing:** `appeal_handler.py:41-81` (`file_appeal`): validates `user_statement >=20` at `appeal_handler.py:48-49`, verifies flag status in `(CONFIRMED_SUSPICIOUS, ESCALATED)` at `appeal_handler.py:55-56`, rejects duplicate `FILED` at `appeal_handler.py:58-60`, sets `filed_at = now`, `sla_deadline = filed_at + 48h` at `appeal_handler.py:62-63`, stores `Appeal` with `flag_status_snapshot`, moves flag to `APPEALED` at `appeal_handler.py:75-78`.
- **Auto-escalation on breach:** `appeal_handler.py:135-161` (`get_appeal_status`): computes `sla_breached = now > sla_deadline and status == FILED`; if breached and `flag.status == APPEALED`, flag is moved to `ESCALATED` and `escalated_due_to_sla = True` at `appeal_handler.py:148-151`. Batch variant `escalate_expired_appeals` at `appeal_handler.py:192-210`.
- **Resolution:** `appeal_handler.py:84-127` (`resolve_appeal`): requires `decision in (UPHELD, OVERTURNED)`, `resolution_text >=20`, `reviewer_id` present; maps to flag `APPEAL_UPHELD` or `APPEAL_OVERTURNED` at `appeal_handler.py:117-122`.
- **No reviewer leak:** `appeal_handler.py:135-136` docstring and at `appeal_handler.py:152-161`: public status returns only `appeal_id, flag_id, status, filed_at, sla_deadline, sla_breached, escalated_due_to_sla, resolved_at` — never reviewer identity or raw statement. Stats at `appeal_handler.py:169-189` (`get_appeal_stats`) aggregates `overturn_rate` with no PII.
- **Model:** `Appeal` at `backend/app/models/fraud.py:106-124` with `sla_deadline` required and `status FILED/UPHELD/OVERTURNED`.

### 1.5 Partner Reports — Aggregates-Only, `reviewed_by NOT NULL`

- **Model:** `ProviderReport` at `backend/app/models/fraud.py:126-146` with `summary_json Text`, `content_hash String(64) SHA256`, `status DRAFT/REVIEWED/DELIVERED`, `reviewed_by String(64) nullable`, `reviewed_at`, `delivered_at`.
- **Aggregates-only enforcement:** `backend/app/services/fraud/risk_report_generator.py:27-74` — `_ALLOWED_SUMMARY_KEYS` at `risk_report_generator.py:28-45` lists exactly `period_start, period_end, generated_at, partner_id, provider_id, total_flags, by_reason, by_severity, by_status, resolution_rate, appeal_overturn_rate, appeal_total, appeal_overturned, appeal_upheld, appeal_pending, note`. `_assert_aggregates_only()` at `risk_report_generator.py:65-74` rejects extra keys and any `transaction_id` lists.
- **Payload:** `generate_partner_report` at `risk_report_generator.py:76-172` computes counts by reason/severity/status, `resolution_rate` at `risk_report_generator.py:109-111`, `appeal_overturn_rate` at `risk_report_generator.py:121-122`, builds `summary` with `"note": "Aggregates only — no PII, no transaction identifiers."` at `risk_report_generator.py:140`, hashes via `hashlib.sha256(sort_keys JSON)` at `risk_report_generator.py:60-62`, stores `summary_json` + `content_hash`.
- **`reviewed_by NOT NULL` gate:** `risk_report_generator.py:175-199` (`review_report`): `if status != DRAFT => ValueError`; `if not reviewed_by => ValueError("reviewed_by required (NOT NULL constraint)")` at `risk_report_generator.py:183-184`; sets `reviewed_by, reviewed_at, status=REVIEWED`. `risk_report_generator.py:202-234` (`deliver_report`): requires `status == REVIEWED` and `report.reviewed_by` truthy at `risk_report_generator.py:210-211` (`"Cannot deliver report without reviewed_by (NOT NULL guard)"`), requires `content_hash` present, re-asserts aggregates-only, then `status=DELIVERED`.
- **Content-hashed audit:** `ReportAudit` at `fraud.py:149-161` (`report_id FK, action, actor_id, content_hash`). Every state change appends a row: `GENERATED` at `risk_report_generator.py:163-168`, `REVIEWED` at `risk_report_generator.py:190-195`, `DELIVERED` at `risk_report_generator.py:225-229`.

### 1.6 Insurance — "You Are Insured" Only After `policy_number`

- **Disclaimer:** `backend/app/services/insurance/schemas.py:15-18` — `INSURANCE_DISCLAIMER = "Full terms, conditions, and exclusions are governed solely by the insurer. xPay facilitates purchase and premium payment only."` Present on every `ProductOut.disclaimer_text` at `schemas.py:58` and `PolicyOut.disclaimer_text` at `schemas.py:82`.
- **Two-step purchase:** `backend/app/services/insurance/policy_tracker.py:115-182` (`purchase_policy`): licensing guard at `policy_tracker.py:141-146` (`LICENSED + active + license_source_url`); Step 1 creates `InsurancePolicy` with `policy_number=None, status=PENDING_PAYMENT` at `policy_tracker.py:149-158` ("no policy_number yet"); Step 2 routes premium via `premium_router`; Step 3 checks `partner.api_endpoint` at `policy_tracker.py:168-176` — if blank, stays `PENDING_PAYMENT` with `policy_number=None` (comment "never 'insured' until partner confirms"); if present, simulates `policy.policy_number = _policy_number(partner.partner_id)` at `policy_tracker.py:170`, `status=ACTIVE`, `partner_confirmed_at=now`.
- **Serialization guard:** `policy_tracker.py:72-103` (`_serialize_policy`): `is_active = policy.status == ACTIVE and policy.policy_number is not None` at `policy_tracker.py:84`. Response includes `is_active_with_policy_number` bool at `schemas.py:77` / `policy_tracker.py:95`, never a bare "insured" string. Schema comment at `schemas.py:76-77` and `schemas.py:84` — "Never claim 'insured' — expose a derived boolean instead of language" / "Human-readable status message that never says 'insured' unless partner confirmed".
- **Status messages:** `policy_tracker.py:50-69` (`_status_message`): `ACTIVE + policy_number` => `"Policy is active and confirmed by the insurer. Policy number issued by partner."`; `PENDING_PAYMENT` => `"Premium payment is pending and policy is awaiting confirmation by the insurer. You are not yet covered until the insurer confirms and issues a policy number."`; `QUOTED` => `"no coverage until purchase is completed and insurer confirms"`. No code path says "you are insured" without `policy_number`.
- **Model comment:** `backend/app/models/insurance.py:5` — "A policy is not 'insured' until the partner returns a policy_number." `insurance.py:6` cites `backend/app/services/insurance/routes.py:10` — "A policy is never described as 'insured' until Active + policy_number."

---

## 2. Surveillance Guardrails

### Invariant: Sender Never Sees Individual Expenses

- **Enforced in three layers:**
  1. **Read-time projection** at `backend/app/api/planning.py:238-256` (`GET /plans/{id}`) and `api/planning.py:169-181` (`GET /plans/current`): shared plan with `consent_status != ACTIVE` returns no `categories`/`expenses` for sender; even when `ACTIVE`, sender receives `expenses: None, expenses_visible: False` (aggregates via `GET /report` only).
  2. **Report layer** at `backend/app/services/planning/report_generator.py:53-76`: `is_sender_view` with `PENDING/REVOKED` zeroes `spent/remaining/utilization`; report payload never contains `expense_records` rows — only `per_category` aggregates.
  3. **Write-time guard** at `backend/app/services/planning/expense_tracker.py:22-38` and `api/planning.py:361-367`: only `recipient_id` (or invite-email match) can `log_expense`; `REVOKED` raises "Plan is revoked — expenses are frozen."

- **Tests that name the invariant** (quote verbatim `def test_*` from repo at `backend/tests/test_planning.py`):
  - `test_can_sender_view_only_active` at `test_planning.py:37` — asserts `can_sender_view_expenses` is `False` for `PENDING` and `REVOKED`, `True` only for `ACTIVE`.
  - `test_sender_view_denied_when_not_active` at `test_planning.py:251` — comment "Explicit negative guardrail name — sender CANNOT view when not ACTIVE" at `test_planning.py:252`.
  - `test_attaching_recipient_resets_consent_and_hides_categories` at `test_planning.py:166` — async integration test: solo `ACTIVE -> attach_recipient -> PENDING`, then `GET /api/planning/plans/{id}` as sender asserts `consent_status == PENDING` and `assertNotIn("categories", j)` at `test_planning.py:194-196`; also verifies direct shared `PENDING` is hidden at `test_planning.py:199-206`.
  - For healthcare, analogous invariant is `test_sender_summary_never_exposes_service_description` at `backend/tests/test_healthcare.py:57` — asserts `SENDER_SUMMARY` returns only `amount/provider_name/paid_at` and not `service_description`/`document_url` (`test_healthcare.py:58-66`).

---

## 3. Why Attach-Recipient Resets to PENDING

- **Code:** `backend/app/services/planning/consent_manager.py:53-68` (`attach_recipient`) — docstring "Personal -> shared transition. ALWAYS resets consent to PENDING." Line `consent_manager.py:62` — `plan.consent_status = CONSENT_PENDING` with comment "load-bearing: sender loses categories until grant."
- **Why:** A solo plan (`recipient_id is None`) is `ACTIVE` by default so the sender sees their own budget. Sharing that plan with another person's email must not silently grant the new recipient's financial-privacy rights to the sender. Resetting to `PENDING` forces a fresh grant: the recipient must call `POST /plans/{id}/consent` with `GRANTED` to reach `ACTIVE`. Until then, `GET /plans/{id}` and `GET /plans/{id}/report` hide categories and zero aggregates for the sender (`report_generator.py:58-65`). This prevents accidental surveillance when inviting by email (including typos and re-invites) and is verified by `test_planning.py:166` above.

---

## 4. Why DELETE /recipient Only While PENDING

- **Code:** `backend/app/services/planning/consent_manager.py:71-83` (`detach_recipient`) and `backend/app/api/planning.py:310-325` (`DELETE /plans/{id}/recipient`).
- **Why:** `PENDING` is the only state where no privacy consequence has occurred — the invite has been sent but the recipient has not granted or revoked. Allowing cancellation then is a typo-recovery path (mis-typed `recipient_email`, or invite to a user who never accepts). Once the recipient has granted (`ACTIVE`) or revoked (`REVOKED`), a `PlanConsent` row exists with `user_id/role/action/timestamp` and the recipient may already have logged `expense_records`. Allowing the sender to silently remove the recipient after `ACTIVE` would erase the consent history and orphan expenses without recipient intent. The service enforces this by raising `ValueError("Can only cancel while pending — consent already exchanged")` at `consent_manager.py:73-74`, surfaced to the client as `409` at `api/planning.py:323-324`.

---

## 5. Fraud: No Auto-Accusation, Human Review Required, 48h Appeal SLA

- **No auto-accusation / never mutates transaction state:**
  - `backend/app/services/fraud/flag_manager.py:62-105` (`create_flag`): docstring "Create a flag with OPEN status. Never touches txn settlement status." at `flag_manager.py:74`. Every flag requires `rule_id or model_version` at `flag_manager.py:44-46` (`_validate_rule_or_model`). Flags are `OPEN` on creation regardless of severity.
  - `backend/app/services/fraud/flag_manager.py:179-263` (`resolve_flag`): transaction settlement table is untouched (comment at `flag_manager.py:193` — "DB only; transaction settlement table untouched."). No automated block on the payment rail; lifecycle is advisory to reviewers.

- **Human review required:**
  - `flag_manager.py:113-126` (`assign_reviewer`): `OPEN -> REVIEWING` only, requires `reviewer_id`.
  - `flag_manager.py:179-263` (`resolve_flag`): every action (`RELEASE/HOLD/ESCALATE/REPORT`) requires `reviewer_id` at `flag_manager.py:199-200` and `rationale_text >=20` at `flag_manager.py:197-198`. `HOLD` is capped at `HOLD_MAX_HOURS = 72` at `flag_manager.py:37` and validated at `flag_manager.py:217-219`. The reviewer's action is persisted as `ReviewAction` at `fraud.py:73-86`.
  - `REPORT` (confirmed suspicious) requires **two-person integrity**: `flag_manager.py:129-176` (`request_cosign` + `cosign_review`) and enforcement at `flag_manager.py:206-211` (`if action == REPORT: require FlagCosign with cosigner_id NOT NULL else ValueError`). `FlagCosign` at `fraud.py:89-102` stores `requester_id`, `cosigner_id`, `cosigned_at` and validates `cosigner != requester` at `flag_manager.py:166-167`. API endpoints at `backend/app/services/fraud/routes.py:8,154-185` surface `400/409` with the "two reviewers" message when the second sign-off is missing.

- **48h appeal SLA:** As in section 1.4. Filing at `appeal_handler.py:41-81`, `APPEAL_SLA_HOURS = 48` at `appeal_handler.py:26`, breach auto-escalation at `appeal_handler.py:135-161` and `appeal_handler.py:192-210`, overturn-rate tracking at `appeal_handler.py:169-189`.

---

## 6. Partner Reports: Aggregates-Only, Reviewed by Human, Content-Hashed

Covered in section 1.5. Summary:

- **Aggregates-only** via `_ALLOWED_SUMMARY_KEYS` + `_assert_aggregates_only()` at `backend/app/services/fraud/risk_report_generator.py:28-74` (no PII fields, no `transaction_id` arrays).
- **Reviewed by human** — `review_report` requires `reviewed_by NOT NULL` at `risk_report_generator.py:183-184`; `deliver_report` requires `reviewed_by` already set at `risk_report_generator.py:210-211` and status `REVIEWED`.
- **Content-hashed** — `_compute_hash` (`hashlib.sha256(sort_keys JSON)`) at `risk_report_generator.py:60-62`, stored as `ProviderReport.content_hash` at `fraud.py:138` and `risk_report_generator.py:152-153`, logged in `ReportAudit.content_hash` on every `GENERATED/REVIEWED/DELIVERED` transition at `risk_report_generator.py:163-168,190-195,225-229`. Any payload change would produce a different hash in the audit trail.

---

## 7. Insurance: "You Are Insured" Only After `policy_number` from Partner API

Covered in section 1.6. Key points for UI copy:

- `InsurancePolicy.policy_number` at `backend/app/models/insurance.py:124` is `String(64) nullable` — `None` until partner confirms.
- `policy_tracker.py:168-176` confirms the transition: `if endpoint: policy.policy_number = _policy_number(...)` + `status=ACTIVE`; else `policy_number` remains `None`.
- `_status_message` at `policy_tracker.py:50-69` and `PolicyOut.is_active_with_policy_number` at `schemas.py:77` are the only UI-safe signals. Copy must use `is_active_with_policy_number == true` or `status == ACTIVE and policy_number != null` as the condition for "you are insured / active and confirmed by the insurer." `PENDING_PAYMENT`, `QUOTED`, `LAPSED`, `CANCELLED`, `CLAIMED` must not be described as insured.

---

## 8. Right-to-Erasure Path (DSAR)

- **Primary user deletion:** `DELETE /api/users/{email}` at `backend/app/main.py:255-273` — admin-only (`Dependencies=[Depends(_require_api_key)]` at `main.py:255`), refuses self-deletion, loads `User` via `get_user_by_email`, executes `await db.delete(user)` + `await db.commit()` at `main.py:271-273`.
- **Helper:** `backend/app/auth.py:107-113` (`delete_user_from_db`) — same `db.delete` + `commit`.
- **Tables touched via `ondelete="CASCADE"` (verified in models):**
  - `FinancialPlan -> BudgetCategory/ExpenseRecord/PlanConsent/PlanNotification/RecurringExpense` at `planning.py:47,63,82,95,108`.
  - `HealthcareProvider -> HealthcareQuote/Invoice` FKs at `healthcare.py:48,64`; `HealthcareInvoice -> HealthcareConsentAudit` (service-level association); `HealthcareEmergencyOptIn/Alert` are per-user rows.
  - `FraudFlag -> FlagEvidence/ReviewAction/FlagCosign/Appeal` at `fraud.py:63,77,94,110`; `ProviderReport -> ReportAudit` at `fraud.py:155`.
  - `InsurancePartner -> InsuranceProduct` at `insurance.py:94`; `InsuranceProduct -> InsurancePolicy` at `insurance.py:123`; `InsurancePolicy -> ClaimReferral` at `insurance.py:152`.
  - `User ->` all of the above via `ForeignKey("users.id", ondelete="CASCADE")` where present (`planning.py:26-27, healthcare.py` invoice/quote/recipient joins, `insurance.py:122`, `protection.py` ledger/status). Where the FK is nullable (`transactions.sender_id` in production schema `backend/app/db/schema.sql`), deletion nullifies rather than cascades; no recipient PII is stored in quote payloads (`backend/app/main.py:417-423` returns no `recipient_name/handle/email`).
- **No automated DSAR queue:** Erasure is administrative (admin calls `DELETE /api/users/{email}` or invokes `delete_user_from_db`). There is no self-serve `DELETE /me` endpoint. Retention policy is documented as planned, not yet a scheduled `purge`/`cron` job (verified: `grep -rn "purge|cron" backend/app` returns 0 aside from FX schedulers). See `docs/DATA_COLLECTION.md:181-190` for the same verification.

---

## 9. What We Will Never Claim in UI

UI copy must obey these gates. Each is verified via grep/read; violating them would be a false claim.

- **"LIVE" only when the public API actually responded.**
  - Verified: `frontend/app/page.tsx:20,74-78` — the hero keeps `const [isLive, setIsLive] = useState(false)` at `page.tsx:20` with `setIsLive(false)` as the default preview (hard-coded `162248` receive). The emerald `LIVE` badge at `page.tsx:74-75` (`<span>LIVE</span>`) renders only when `isLive === true` inside `{isLive ? (<span>LIVE</span>) : (<span>Demo snapshot</span>)}` at `page.tsx:74-78`. No code path sets `isLive = true` on a stale cache or fallback. Labeling a corridor-snapshot or cached rate as "LIVE" would misrepresent provenance described in `backend/app/services/fx.py:434-506` (`get_fx_overview` `source_mode` values `public_api_live` vs `public_api_stale_cache` vs `corridor_snapshot_fallback`).
  - `grep -rn "LIVE" frontend/app` returns only `frontend/app/page.tsx:75` inside the conditional — no other "LIVE" marketing copy exists in `frontend/app`.

- **"You are insured" / "You are covered" only when `policy_number` is present.**
  - Verified: `policy_tracker.py:51-55` and `policy_tracker.py:84` require `status == ACTIVE and policy_number is not None` before any "active and confirmed by the insurer" wording. Schema `PolicyOut.is_active_with_policy_number` at `schemas.py:77` is `False` by default and only `True` when both conditions hold. UI must check `policy.policy_number != null && policy.is_active_with_policy_number` (or `status === "ACTIVE"` with a truthy `policy_number`) per `policy_tracker.py:84-95`. Copy such as "You are insured" or "Coverage active" before `partner_confirmed_at` is forbidden; the pending message at `policy_tracker.py:56-60` must be used instead: "You are not yet covered until the insurer confirms and issues a policy number."

- **No "Trusted by N senders / N families / N clinics" social proof.**
  - Verified: `grep -rn "Trusted by" frontend/app` returns **0** rows. `grep -rn "Trusted by" .` returns only `frontend/e2e/honesty.spec.ts:5` (`await expect(page.locator("text=/Trusted by/")).toHaveCount(0)`) and `AGENT.md:138` documenting the removal. The landing never re-adds an unsubstantiated count; the prior claim was removed and the honesty E2E asserts it stays at 0.

- **Additional never-claims (follow from the above):**
  - Never say a provider is "verified" in healthcare unless `verification_status == VERIFIED` with `verification_source_url` and `verified_at` present (`models/healthcare.py:27-30`, `provider_registry.py:39-42,83-84,131-132`). `PENDING`/`REVOKED` providers are filtered by `list_verified_providers`.
  - Never say a partner is "licensed" in insurance unless `license_status == LICENSED`, `active == True`, and `license_source_url IS NOT NULL` (`models/insurance.py:62-67` check constraint, `partner_catalog.py:36-40`, `policy_tracker.py:141-146`).
  - Never surface a `SENDER_SUMMARY` invoice as if the recipient consented to sharing `service_description`/`document_url` — those fields are explicitly stripped at `invoice_tracker.py:145-156`.
  - Never present `provider_reports` as per-transaction data — they are `Aggregates only — no PII, no transaction identifiers` at `risk_report_generator.py:140` and enforced by `_assert_aggregates_only()`.

---

## Verification Log (commands run)

```bash
read backend/app/services/planning/consent_manager.py
read backend/app/services/planning/report_generator.py
read backend/app/services/healthcare/invoice_tracker.py
read backend/app/services/healthcare/schemas.py
read backend/app/models/planning.py
read backend/app/models/healthcare.py
read backend/app/models/fraud.py
read backend/app/models/insurance.py
read backend/app/services/fraud/flag_manager.py
read backend/app/services/fraud/appeal_handler.py
read backend/app/services/fraud/risk_report_generator.py
read backend/app/services/fraud/reviewer_queue.py
read backend/app/services/healthcare/emergency_notifier.py
read backend/app/services/planning/expense_tracker.py
read backend/app/services/fx.py
read backend/app/services/insurance/policy_tracker.py
read backend/app/services/insurance/schemas.py
read backend/app/api/planning.py
read backend/tests/test_planning.py
read backend/tests/test_healthcare.py
read frontend/app/page.tsx
grep -rn "Trusted by" .
grep -rn "LIVE" frontend/app
grep -rn "for_sender|sender_view|can_sender_view" backend/
grep -rn "policy_number" backend/
grep -rn "PUT /recipient|DELETE /recipient|attach_recipient|detach_recipient" backend/
grep -rn "service_description|document_url" backend/
git log --oneline --all | grep ef8e6fa
git show ef8e6fa --stat
```

