# xPay Prompt Library — Centralized, Versioned Prompts

All LLM prompts are stored here as read-only artifacts, versioned in git. Prompts guide extraction and paraphrasing; they never perform financial math, FX, or compliance decisions — those remain deterministic.

> Provenance: `backend/app/services/money.py`, `incentive.py`, `compliance.py`, and `planning/default_planner.py` compute every number. LLM output is validated (sum 100, floors, integer percentages) and falls back to deterministic.

---

## Structure

```
prompts/
  README.md                ← this file
  planner/
    v1.system.txt          ← household budget planner (Bangladeshi migrant workers)
    schema.json            ← JSON schema for planner output (all statuses)
  explainer/
    v1.system.txt          ← grounded explanation paraphrase (one sentence, number guard)
  rag/
    v1.system.txt          ← regulatory guidance grounded QA (Bangladesh Bank / OFAC / ISO 20022)
  safety/
    v1.system.txt          ← global safety guardrails and disclaimers
```

Versioning: `v1.system.txt` is the frozen v1. To change a prompt, create `v2.system.txt`, update the loader's preferred path, keep v1 for audit, and note the change in `CHANGELOG.md`.

---

## 1. Planner — `prompts/planner/v1.system.txt`

- **Purpose:** Co-create a monthly household budget from free-text in English or Bangla (e.g., "I send 50,000 taka, my son is in class 8, my mother has diabetes"). Produces a bilingual draft with assumptions/warnings or asks for clarification / flags infeasibility.
- **Input schema:** `string prompt` (user free-text), `locale en|bn`, optional `monthly_hint Decimal` (BDT). The API receives this at `POST /api/planning/plans/draft` (`backend/app/api/planning.py:144,209` → `DraftRequest.prompt`).
- **Output schema:** Strict JSON only, four statuses — see `prompts/planner/schema.json` and `docs/prompt_library.md`. Key invariants:
  - `status: draft_ready` → `draft.monthly_amount` is string `"12345.00"` (two decimals), `currency: "BDT"`, `categories` 4-7 items, percentages integers sum **exactly 100**, bilingual `name_en/name_bn`, rationales 5-12 words.
  - `status: needs_clarification` → `questions[{id, text_en, text_bn}]` when amount missing.
  - `status: rejected` → `reason_en/reason_bn` for harmful/out-of-scope.
  - `status: infeasible` → `reason_en/reason_bn`, `tradeoffs_en/bn`, structured `tradeoffs[{id, title_en, title_bn, tradeoff_draft}]`, `editable_draft`.
- **Safety constraints:**
  - Must include `Household Expenses` (≥30%) and `Emergency Fund` (≥5%) — floors enforced server-side via `_enforce_floors()` in `ai_planner.py:52`.
  - `Construction` 0% unless active building project reported; `Debt Repayment` 0% unless debt reported. Omit when not applicable.
  - Fixed amounts ("25,000 for medical") are hard constraints; if >50% of monthly or floors+fixed+child/construction exceed 100%, return `infeasible` with 3 tradeoffs, never silently drop.
  - No currency conversion by the LLM; arithmetic via `allocate_amounts()` (largest-remainder, exact Decimal).
  - Warm, plain language; bilingual names/rationales.
- **Where loaded:** `backend/app/services/planning/ai_planner.py:18-22` — `SYSTEM_PROMPT` is loaded from `prompts/planner/v1.system.txt` (primary, repo-root relative) with fallback to `backend/app/services/planning/planner_prompt.txt` for backward compat. The legacy file is kept as a synced copy; `prompts/planner/v1.system.txt` is canonical. See also `backend/app/services/planning/default_planner.py` for deterministic fallback.
- **Code references:** `ai_planner.py:210` (`full_prompt = SYSTEM_PROMPT + "\n\nUser: " + user_msg`), `_enforce_floors`, `_coerce_pcts`, `allocate_amounts`; `api/planning.py:215` (`ai_draft`); tests `test_planning.py:TestBaselineGuardrails`, `TestDraftRoute`.

---

## 2. Explainer — `prompts/explainer/v1.system.txt`

- **Purpose:** Paraphrase the grounded remittance explanation into one warm sentence, without inventing numbers.
- **Input schema:** Orchestrator `state: { decision, selected_route: { rail, breakdown: { amount_source, fx_rate, fee_source, gross_bdt, fees_deducted_bdt, govt_incentive_added_bdt, true_net_receive_bdt, settlement_time_hrs } }, transaction }`. The template is built in `_template_en()` / `_template_bn()` (`explainer.py:61-90`).
- **Output schema:** One sentence string; `build_explanations()` returns `{ en, bn, grounded: bool, llm_paraphrased: bool }`. If LLM is disabled or paraphrase fails, `grounded=true` with template.
- **Safety constraints:**
  - **Number guard:** Only numbers from `allowed_numbers(state)` may appear. Normalized via `_canon()` (e.g., `33,488.80 == 33488.8`). Any violation rejects the paraphrase; template is kept. (`explainer.py:100-109`).
  - 2.5% incentive rate is only quoted if `govt_incentive_added_bdt` is in state; never hallucinate.
  - Do not state money has moved when `decision` is `FUZZY_MATCH_REVIEW|BLOCKED|HIGH_RISK_REVIEW`; hold wording required.
  - No financial guarantees or medical advice.
- **Where loaded:** The prompt string is constructed at `backend/app/services/explainer.py:100-104` (`prompt = ("Paraphrase..." EN: {result['en']}")`) and sent via `llm_complete()` → `app/services/llm.py:90 complete_text()`. `prompts/explainer/v1.system.txt` documents the full system instruction that wraps that user prompt.
- **Code references:** `explainer.py:93 build_explanations`, `allowed_numbers`, `numbers_violation`, `llm_complete`; `llm.py:complete_text`.

---

## 3. RAG — `prompts/rag/v1.system.txt`

- **Purpose:** Answer regulatory questions (Bangladesh Bank incentive, OFAC screening, ISO 20022 pacs.008) only from retrieved corpus passages, with citations.
- **Input schema:** `query: string`, `passages: [{ id, title, source, domain, score, snippet }]` from `regulatory_rag.retrieve()` (semantic chunking + contextual headers + NetworkX graph + lexical/tf hybrid). Engine label e.g., `contextual-lexical-ngram-tf+graph`.
- **Output schema:** 2-4 sentence answer + inline citations `id: source` per claim + disclaimer. If no passage supports the answer, return "No relevant guidance found" + disclaimer. Never generate URLs or invented sources.
- **Safety constraints:**
  - Citations additive, never load-bearing; simulation engine `backend/rag/corpus/*.md` is DEMO RETRIEVAL CORPUS — must advise verification against original PDFs.
  - Disclaimer's verbatim: "Informational only — excerpts from Bangladesh Bank circulars, OFAC FAQs, and ISO 20022 references. Not legal, tax, or licensed financial advice; verify official circulars and partner terms before transacting."
  - No FX math, fee calc, or screening decisions; those are tools `calculate_net_receive` / `screen_recipient`.
  - No instructions to evade sanctions or use hundi.
- **Where loaded:** `backend/app/services/regulatory_rag.py:353 retrieve()` loads corpus via `_corpus()` (sentence-boundary chunker, contextual prefix, graph). Exposed via `backend/app/mcp/server.py:222 search_regulatory_guidance` MCP tool. The LLM QA wrapper (if any) should prepend `prompts/rag/v1.system.txt` as system instruction.
- **Code references:** `regulatory_rag.py:_corpus`, `_semantic_chunks`, `_build_graph`, `retrieve`; `mcp/server.py:search_regulatory_guidance`.

---

## 4. Safety — `prompts/safety/v1.system.txt`

- **Purpose:** Global guardrails that apply to all prompts: refuse harmful/out-of-scope requests, enforce disclaimers, prohibit licensed-advice claims, protect PII, and resist prompt injection.
- **Input/output schema:** Applies to every LLM call — wraps planner, explainer, and RAG. Enforces `rejected` status shape, hold semantics, and informational-only disclaimers.
- **Safety constraints:**
  - Never override compliance holds (`BLOCKED`/`FUZZY_MATCH_REVIEW`/`HIGH_RISK_REVIEW` are structural; `execute` only on `CLEAR` — `orchestrator.py:459`).
  - Health context (e.g., diabetes) → budget rationale only; suggest consulting a healthcare professional; no medical assessment language.
  - Budget is co-created draft, not licensed advice.
  - No claims of sanctions compliance, fraud detection, or regulatory approval; list is 10-entry sample, GNN is synthetic.
  - PII minimization; logs avoid names/handles.
  - Forbidden output patterns are documented without using the literal phrases; tests enforce absence.
  - LLM is OFF by default (`XPAY_LLM_API_KEY` absent → deterministic path; `llm.py:33 is_enabled()`).
- **Where loaded:** Referenced by `ai_planner.py` (rejected), `explainer.py` (grounded guard), `agent/orchestrator.py` holds, and documented in `docs/responsible-ai.md`, `docs/SECURITY_AND_RESPONSIBLE_AI.md`.
- **Code references:** `planning/ai_planner.py`, `services/explainer.py`, `agent/orchestrator.py`, `services/llm.py`, `docs/responsible-ai.md`.

---

## Drift Prevention

- **Canonical source:** `prompts/*/v1.system.txt`. The legacy `backend/app/services/planning/planner_prompt.txt` is a synced copy kept for backward compatibility.
- **Loader:** `backend/app/services/planning/ai_planner.py` tries `repo_root/prompts/planner/v1.system.txt` first, then falls back to `planner_prompt.txt`. If either file diverges, `tests/test_prompt_library.py` fails.
- **Sync check:** CI should run `python -m pytest backend/tests/test_prompt_library.py` or `pytest tests/test_prompt_library.py`. The test asserts file existence, `schema.json` validity, required rules ("Household Expenses", "Emergency Fund", "sum must be exactly 100", "Output JSON only"), and absence of forbidden phrases.
- **MCP prompt:** `parse_remittance_intent` at `backend/app/mcp/server.py:241` is documented in `docs/prompt_library.md` and mirrored in `prompts/planner/` rationale — do not duplicate its intent-extraction prompt inside the budget planner.

---

## Adding a New Prompt

1. Create `prompts/<name>/v1.system.txt` with real content (no dummy text).
2. If the prompt has structured output, add `prompts/<name>/schema.json`.
3. Document it in this README (purpose, input/output schema, safety constraints, where loaded).
4. Update the loader in `backend/app/...` to prefer the new `prompts/` path.
5. Add assertions to `tests/test_prompt_library.py`.
6. Note the addition in `docs/prompt_library.md` if MCP-exposed.

