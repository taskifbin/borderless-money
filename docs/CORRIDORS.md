# Corridors — Config Reference

> Source of truth is `backend/config/corridors/*.json`. Every corridor is a single JSON file; adding a corridor is adding a file — no code change (see `backend/app/services/corridor.py:10-32`).

## 1. Corridor config format (`backend/config/corridors/*.json`)

Verified by reading `backend/config/corridors/uae_bd.json` (417 lines, 7 rails) and `backend/config/corridors/ksa_bd.json` / `backend/config/corridors/my_bd.json` (each 163/162 lines, 3 rails). The two non-UAE files share the same top-level shape; field values differ per corridor (currency, mid rate, demo persona).

### Top-level fields

| Field | Type | Purpose | Example (`uae_bd.json:2-12`) |
|---|---|---|---|
| `code` | string | File stem and lookup key (`load_corridor(code)` at `backend/app/services/corridor.py:20-24`) | `"uae_bd"` |
| `label` | string | Human-readable pair label | `"AED_TO_BDT"` |
| `source_currency` | string (ISO 4217) | Sender currency; drives `currency_source` in routing and money quantisation | `"AED"` (`uae_bd.json:4`), `"SAR"` (`ksa_bd.json:4`), `"MYR"` (`my_bd.json:4`) |
| `dest_currency` | string | Recipient currency (always `BDT` in this repo) | `"BDT"` |
| `source_country` / `dest_country` | string (ISO 3166-1 alpha-2) | Country codes | `"AE"` / `"BD"` (`uae_bd.json:6-7`) |
| `geo_code` | string | Display arrow code | `"AE->BD"` (`uae_bd.json:8`) |
| `mid_market_rate` | number | Mid-market FX snapshot (source units → BDT). All rails must satisfy `fx <= mid` (see §4) | `33.15` (`uae_bd.json:9`), `8.83` (`ksa_bd.json:9`), `27.5` (`my_bd.json:9`) |
| `fx_source` | string | Provenance string for the snapshot | `"Demo snapshot (production: Chainlink FX feed)"` (`uae_bd.json:10`) |
| `sourced_at` | string \| null | ISO-8601 snapshot time | `"2026-10-24T00:00:00Z"` (`uae_bd.json:11`), `null` in `my_bd.json:11` |
| `platform_fee_source` | number | xPay flat sender fee in source currency (product decision, `docs/unit-economics.md`). Added once per route in `routing_scorer.py:56` / `96-102` | `2.0` |
| `platform_fee_note` | string | Human note tying the fee to `docs/unit-economics.md` | `uae_bd.json:13` |
| `_sources` | object | Per-field provenance block — every economic field is `UNVERIFIED` / `POLICY-CITED` / `PRODUCT-DECISION` until replaced via `data/sources.md` workflow | `uae_bd.json:14-57` |
| `govt_incentive_rate` | number | Bangladesh Bank 2.5% cash incentive on formal remittance | `0.025` (`uae_bd.json:58`) |
| `govt_incentive_note` | string | Policy citation | `uae_bd.json:59` |
| `rails` | array | Priced corridor options (see below) | `uae_bd.json:60-127` |
| `payout_methods` | string[] | Enumerated last-mile options the corridor supports | `["BKASH","NAGAD","BANK","UPAY","DEBIT_CARD","CREDIT_CARD","VISA_CARD"]` (`uae_bd.json:128-136`); KSA/MY expose only `["BKASH","NAGAD","BANK"]` (`ksa_bd.json:85-89`) |
| `default_payout` | string | Fallback when the user does not specify a payout | `"BKASH"` (`uae_bd.json:137`) |
| `quote_ttl_minutes` | number | Quote lifetime | `60` (`uae_bd.json:138`) |
| `last_mile` | object | `last_mile[payout][rail] = [fee, extra_hours, success_factor]` — fee in source currency, hours added to rail `hours`, success multiplied into rail `success_rate` (`routing_scorer.py:64`) | `uae_bd.json:139-399` |
| `default_amount` | number | Demo/landing default send amount in source currency | `1000.0` (`uae_bd.json:400`) |
| `default_recipient` | string | Key into `demo_recipients` | `"Ayesha Begum"` (`uae_bd.json:401`) |
| `sanctions_list` | string | Filename under `backend/data/` | `"ofac_sample.json"` (`uae_bd.json:402`) |
| `demo_sender` | object | Seeded sender persona for deterministic demos | `uae_bd.json:403-409` (fields below) |
| `demo_recipients` | object | Map `name -> {id, relationship, handle}` | `uae_bd.json:410-416` |
| `_note` | string | Present only on stub corridors KSA/MY — labels them config-only stubs | `ksa_bd.json:162`, `my_bd.json:15` |

### `rails[]` entry

Each rail (`uae_bd.json:61-126`, `ksa_bd.json:60-83`) has:

| Field | Type | Required | Notes |
|---|---|---|---|
| `name` | string | yes | Internal id. Card rails use snake_case ids `visa_direct` / `mastercard_send`; display names are mapped in `routing_scorer.py:77` (`"Visa Direct"`, `"Mastercard Send"`). Other rails: `Traditional SWIFT`, `Stellar Hybrid Anchor`, `Exchange House MTO`, `Stellar Multi-hop (AED-USD-BDT)`, `Cash Pickup Agent (teaser rate)`. |
| `fx` | number | yes | Customer FX for this rail. Must satisfy `fx <= mid_market_rate` and `fx > 0` — enforced by `backend/tests/test_financial.py:445-454`. |
| `fee_source` | number \| null | yes (null = incomplete pricing) | Rail fee in source currency. `null` triggers `eligibility.eligible=false, reason="missing_fee_data"` in `routing_scorer.py:65-85` — route is displayed but can never win or settle (`test_financial.py:133-144`). |
| `hours` | number | yes | Base settlement time before last-mile extra. Sane: `>0` (`test_financial.py:456-462`). |
| `success_rate` | number | yes | Base success in `(0, 1]`. Final success = `rail.success_rate * last_mile_success_factor` (`routing_scorer.py:75`). |
| `incentive_eligible` | boolean | yes | Whether the 2.5% govt incentive applies. The scorer passes `govt_incentive_rate` only when `true` (`routing_scorer.py:63,82-83`). The `Cash Pickup Agent (teaser rate)` is `false` (`uae_bd.json:108`) — intentional to show eligibility flipping the winner. |
| `hops` | string[] | no | Only on `Stellar Multi-hop (AED-USD-BDT)` (`uae_bd.json:94-98`): `["AED","USD","BDT"]`. |
| `source_class` / `source_note` | string | no | Only on Stellar rails (`uae_bd.json:76-77,99-100`): `"scenario assumption"` + note that anchor pricing is not yet sourced (`docs/stellar-sensitivity.md`). |
| `note` | string | no | Only on the teaser rail (`uae_bd.json:109`) — documents the promotional near-mid FX. |

### `last_mile[payout][rail]`

Triple `[fee, extra_hours, success_factor]` per payout/rail pair. Example `uae_bd.json:141-145`:

```json
"BKASH": {
  "Traditional SWIFT": [9.0, 4.0, 1.0],
  "Stellar Hybrid Anchor": [1.0, 0.0, 1.0],
  "visa_direct": [2.5, 0.0, 1.0],
  "mastercard_send": [3.0, 0.5, 1.0]
}
```

Consumed at `backend/app/services/routing_scorer.py:64` (`lm_fee, extra_h, succ = corridor["last_mile"][payout_method][rail_name]`). A rail absent from a payout's map is skipped (`routing_scorer.py:61-62`).

### `demo_sender` / `demo_recipients`

`uae_bd.json:403-409`:
```json
"demo_sender": {
  "id": "usr_uae_001",
  "name": "Mohammed Rafiq",
  "device_fingerprint": "fp_ae_9f2c",
  "account_age_days": 430,
  "avg_send_aed": 850.0
}
```

KSA/MY mirror the shape with corridor-native average fields: `avg_send_sar: 1200.0` (`ksa_bd.json:153`) and `avg_send_myr: 900.0` (`my_bd.json:153`), plus distinct ids (`usr_ksa_001` / `usr_mys_001`). `demo_recipients` is a single entry `Ayesha Begum -> {id:"rcp_001", relationship:"Mother", handle:"01712-345678 (bKash)"}` in all three files.

### Loader contract

`backend/app/services/corridor.py:20-48`:
- `load_corridor(code)` reads `backend/config/corridors/{code}.json`, validates required keys `("code","label","source_currency","dest_currency","mid_market_rate","govt_incentive_rate","rails","last_mile","payout_methods")` (`corridor.py:27-31`), and caches with `lru_cache(8)`.
- `available_corridors()` glob-lists `CORRIDOR_DIR/*.json` stems (`corridor.py:47-48`).
- `DEFAULT_CORRIDOR = "uae_bd"` (`corridor.py:17`).

## 2. Current corridors (verified at HEAD)

Counts verified with:

```bash
python3 -c "import json; print(len(json.load(open('backend/config/corridors/uae_bd.json'))['rails']))"  # 7
python3 -c "import json; print(len(json.load(open('backend/config/corridors/ksa_bd.json'))['rails']))"  # 3
python3 -c "import json; print(len(json.load(open('backend/config/corridors/my_bd.json'))['rails']))"  # 3
```

| Code | Label | Source → Dest | Mid | Rails (verified) | Payout methods | Default amount / payout | Demo sender |
|---|---|---|---|---|---|---|---|
| `uae_bd` | `AED_TO_BDT` | AED → BDT (`AE->BD`) | `33.15` | **7** — `Traditional SWIFT`, `Stellar Hybrid Anchor`, `Exchange House MTO`, `Stellar Multi-hop (AED-USD-BDT)`, `Cash Pickup Agent (teaser rate)`, `visa_direct`, `mastercard_send` | 7: `BKASH, NAGAD, BANK, UPAY, DEBIT_CARD, CREDIT_CARD, VISA_CARD` | `1000.0` AED / `BKASH` | `Mohammed Rafiq` (`usr_uae_001`, `avg_send_aed 850`) |
| `ksa_bd` | `SAR_TO_BDT` | SAR → BDT (`SA->BD`) | `8.83` | **3** — `Traditional SWIFT`, `Stellar Hybrid Anchor`, `Exchange House MTO` | 3: `BKASH, NAGAD, BANK` | `1000.0` SAR / `BKASH` | `Demo Sender KSA` (`usr_ksa_001`, `avg_send_sar 1200`) |
| `my_bd` | `MYR_TO_BDT` | MYR → BDT (`MY->BD`) | `27.5` | **3** — `Traditional SWIFT`, `Stellar Hybrid Anchor`, `Exchange House MTO` | 3: `BKASH, NAGAD, BANK` | `1000.0` MYR / `BKASH` | `Mohammed Rafiq` (`usr_mys_001`, `avg_send_myr 900`) |

All rails per corridor are listed verbatim from the JSON `rails[].name` arrays (see `uae_bd.json:60-127`, `ksa_bd.json:59-84`, `my_bd.json:59-84`). Every rail reports `fx <= mid` (max FX `33.1` vs mid `33.15` in UAE; `8.74` vs `8.83` in KSA; `27.2` vs `27.5` in MY).

> **Note on the "5 rails" expectation.** The prompt for this doc lists `ksa_bd (5 rails)` and `my_bd (5 rails)`. At HEAD (commit `5ad3204` onward) both files verified at **3 rails**, not 5. The discrepancy is historical — see §3.

## 3. Why KSA/MY have fewer rails than UAE

### History (verified via `git log` and `git show`)

1. **Before `a12a861`:** UAE had 5 rails, KSA and MY had 3 rails each:
   ```bash
   git show a12a861^:backend/config/corridors/uae_bd.json | python3 -c "import json,sys; print(len(json.load(sys.stdin)['rails']))"  # 5
   git show a12a861^:backend/config/corridors/ksa_bd.json | python3 -c "import json,sys; print(len(json.load(sys.stdin)['rails']))"  # 3
   ```
2. **`a12a861 feat(routes): add Visa/Mastercard rails`** (2026-12-15 22:16) added `visa_direct` / `mastercard_send` to **all three** corridors. After it, KSA/MY each had **5 rails** (`3 + 2`), UAE had **7 rails** (`5 + 2`):
   ```bash
   git show a12a861:backend/config/corridors/ksa_bd.json | python3 -c "import json,sys; print(len(json.load(sys.stdin)['rails']))"  # 5
   git show a12a861:backend/config/corridors/uae_bd.json | python3 -c "import json,sys; print([r['name'] for r in json.load(sys.stdin)['rails']])"
   # ['Traditional SWIFT', 'Stellar Hybrid Anchor', 'Exchange House MTO', 'Stellar Multi-hop...', 'Cash Pickup Agent...', 'visa_direct', 'mastercard_send']
   ```
   The added rails carried AED-denominated FX (`fx 32.5` / `32.45`) — correct for `uae_bd` (mid `33.15`) but not for the other corridors.

3. **`5ad3204 fix(tests): update route count for Visa/Mastercard, revert non-UAE corridors`** (2026-12-15 22:24) reverted KSA/MY:
   ```bash
   git show 5ad3204 --stat
   #  backend/config/corridors/ksa_bd.json | 46 ------------------------------------
   #  backend/config/corridors/my_bd.json  | 46 ------------------------------------
   #  backend/tests/test_core.py           |  6 ++---
   git show 5ad3204
   # -      "name": "visa_direct", "fx": 32.5, ...
   # -      "name": "mastercard_send", "fx": 32.45, ...
   # (and their last_mile entries)
   ```
   Commit body (verified `git log --format=%B -n 1 5ad3204`):
   ```
   - test_core expects 7 routes for uae_bd (was 5) after adding visa_direct/mastercard_send
   - ksa_bd/my_bd reverted to 5 rails (FX 32.5 not valid for non-AED mid 8.83)
   ```
   The message says "reverted to 5 rails" but the diff actually reverts to **3 rails** (removing both card rails, leaving the original 3). The intent is unambiguous: **FX `32.5` violates `FX <= mid` for KSA (`mid 8.83`) and MY (`mid 27.5` — note `32.5 > 27.5` as well), so the rails were scoped to UAE-only for now.**

4. **`f3588fa` and later (HEAD):** The revert persists. Verified at HEAD both KSA and MY report 3 rails (see §2). `backend/tests/test_core.py:51,62,154` now asserts `len(routes)==7` for `uae_bd` (not 5).

### Current status

- **Intentional scoping.** Visa Direct and Mastercard Send are live only on `uae_bd` (7 rails). KSA/MY intentionally have 3 rails until per-corridor card-rail FX is sourced and audited. This is also noted in `docs/decisions.md` and `AGENT.md:132` ("Visa/Mastercard FX only valid for `uae_bd` mid 33.15, not ksa_bd/my_bd 8.83 — if re-applying, re-scope rails per-corridor and re-run `test_core`").
- **Open issue if cross-corridor card rails are desired.** To re-enable them, add `visa_direct` / `mastercard_send` entries to `ksa_bd.json` / `my_bd.json` with FX values `<=` the corridor's `mid_market_rate` (e.g., `fx ~8.6` for KSA, `~27.x` for MY), add matching `last_mile` triples for each payout, and update `backend/tests/test_core.py` route-count assertions per corridor. The FX must be re-sourced — do not copy AED values.

## 4. FX invariant `FX <= mid`

### Statement

A customer-facing FX quote must never exceed the corridor's `mid_market_rate`. A rail quoting `fx > mid` would imply the provider pays the customer to trade — an illegal quote. Documented in `backend/tests/test_financial.py:440-453` header: "A customer FX rate above mid-market is not a legal quote (the provider would be paying the customer to trade); the scorer must never see one." The teaser rail's prior `fx 33.6 > mid 33.15` was fixed to `33.1` in `5033752 fix(corridor): teaser rail FX 33.6 -> 33.1; hard no-FX-above-mid-market invariant`.

### Where it is enforced

The invariant is enforced as a **hard test invariant**, not as a runtime guard in the scorer:

- **`backend/tests/test_financial.py:445-454` (`TestCorridorConfigInvariants.test_every_rail_fx_is_at_or_below_mid_market`)** — iterates every corridor from `corridor.available_corridors()` and asserts:
  ```python
  mid = D(cfg["mid_market_rate"])
  for rail in cfg["rails"]:
      assertLessEqual(D(rail["fx"]), mid,
          f"{code}/{rail['name']}: rail FX {rail['fx']} exceeds mid-market {cfg['mid_market_rate']} — not a legal quote")
      assertGreater(D(rail["fx"]), 0)
  ```
  This is the sole enforcement gate. `backend/app/services/routing_scorer.py` itself does **not** clamp or reject high FX — it prices whatever the config contains (`routing_scorer.py:52-94`). A violating config would surface as a failed build, not a runtime error.

- **Companion invariant** at `test_financial.py:456-462` asserts `fee_source >= 0`, `0 < success_rate <= 1.0`, `hours > 0` for every rail.

### What breaks it

- **Any `rails[].fx > mid_market_rate`** in any `backend/config/corridors/*.json` — past example: teaser rail `33.6 > 33.15` (fixed in `5033752`); cross-corridor copy-paste `32.5 > 8.83` (fixed in `5ad3204` by removing the rails instead of re-pricing).
- **Editing `mid_market_rate` downward** without adjusting rails (e.g., re-baselining AED mid from `33.15` to a lower live value while leaving `fx 33.1` in place would break it).
- **Adding a new corridor** with fixture FX above its mid (the `_sources` blocks for KSA/MY explicitly mark `rails[].fx` as `UNVERIFIED` for this reason).

### How to verify locally

```bash
python3 backend/tests/test_financial.py TestCorridorConfigInvariants.test_every_rail_fx_is_at_or_below_mid_market -v
# or the full invariant suite:
python3 -m unittest backend.tests.test_financial.TestCorridorConfigInvariants -v
```

If the test fails, the offending `code/rail` and values are printed in the assertion message.

## 5. How to add a new corridor (config-first, no code)

Verified by `backend/app/services/corridor.py:1-8` ("Adding a corridor is adding a file; no code changes") and by `my_bd.json:15` ("Third corridor added to prove config-only extensibility (no code change)") and `test_financial.py:464-477` (`test_third_corridor_loads_from_config_alone`).

### Steps

1. **Create `backend/config/corridors/<code>.json`** where `<code>` is the new lookup key (e.g., `us_bd`, `gb_bd`). Copy an existing file (e.g., `ksa_bd.json`) as a template.

2. **Fill required keys** (see `corridor.py:27-31`):
   ```json
   {
     "code": "us_bd",
     "label": "USD_TO_BDT",
     "source_currency": "USD",
     "dest_currency": "BDT",
     "source_country": "US",
     "dest_country": "BD",
     "geo_code": "US->BD",
     "mid_market_rate": 120.0,
     "fx_source": "Fixture stub — # SOURCE NEEDED: ...",
     "sourced_at": null,
     "platform_fee_source": 2.0,
     "platform_fee_note": "xPay flat sender fee ...",
     "_sources": { "...": {"status": "UNVERIFIED", "source_needed": "..."} },
     "govt_incentive_rate": 0.025,
     "govt_incentive_note": "Same Bangladesh Bank incentive ...",
     "rails": [ {"name": "...", "fx": 118.5, "fee_source": 5.0, "hours": 6.0, "success_rate": 0.97, "incentive_eligible": true} ],
     "payout_methods": ["BKASH", "NAGAD", "BANK"],
     "default_payout": "BKASH",
     "quote_ttl_minutes": 60,
     "last_mile": {
       "BKASH": { "Traditional SWIFT": [9.0, 4.0, 1.0] },
       "NAGAD": { "Traditional SWIFT": [9.0, 4.0, 1.0] },
       "BANK": { "Traditional SWIFT": [5.0, 0.0, 1.0] }
     },
     "default_amount": 500.0,
     "default_recipient": "Ayesha Begum",
     "sanctions_list": "ofac_sample.json",
     "demo_sender": {"id": "usr_us_001", "name": "Demo Sender US", "device_fingerprint": "fp_us_demo", "account_age_days": 300, "avg_send_usd": 400.0},
     "demo_recipients": {"Ayesha Begum": {"id": "rcp_001", "relationship": "Mother", "handle": "01712-345678 (bKash)"}}
   }
   ```

3. **Ensure `last_mile` covers every `payout_methods × rails` pair you want to expose.** A rail missing from a payout's map is silently skipped for that payout (`routing_scorer.py:61-62`) — no error, just fewer route options.

4. **Respect the FX invariant:** every `rails[].fx <= mid_market_rate` or `test_every_rail_fx_is_at_or_below_mid_market` will fail the build.

5. **No code edits needed.** On next import, `corridor.available_corridors()` will include the new code (glob `CORRIDOR_DIR/*.json`), `corridor.load_corridor("<code>")` will load it, and the routing scorer, health endpoint, FX overview, quote/execute flow, and invariant tests will handle it automatically. Verify:
   ```bash
   python3 -c "from backend.app.services import corridor; print(corridor.available_corridors())"
   python3 -c "from backend.app.services import corridor, routing_scorer; print(routing_scorer.score_routes(1000, 'BKASH', corridor_code='us_bd')[:1])"
   python3 backend/tests/test_financial.py -v  # must still pass
   ```

6. **Replace fixture data via the `data/sources.md` workflow** before quoting publicly — the `_sources` block tracks provenance and required citations.

## 6. Pathway rails (`pathway_rails` in `protection_tiers.json`)

Verified by reading `backend/config/protection_tiers.json:1-36`.

### Raw config (`protection_tiers.json:2-3`)

```json
"_comment_pathway": "Option A — pathway = xPay rails only (Stellar Hybrid Anchor, xpay_direct_*). Visa/Mastercard are card networks, not xPay rails, so they are NOT pathway and earn external rail points (2 per 100 AED). To make them pathway, add 'visa_direct' and 'mastercard_send' here and they would earn 10 per 100 AED.",
"pathway_rails": ["Stellar Hybrid Anchor", "xpay_direct_bkash", "xpay_direct_nagad"],
```

### What earns what (Option A)

| Rail pattern | Pathway? | Points (`protection_tiers.json:30-32`) | How it is flagged per route |
|---|---|---|---|
| `Stellar Hybrid Anchor` | **Yes** — exact match in `pathway_rails` | `10` per `100` AED (`per_100_aed_on_xpay_pathway`) | `is_xpay_pathway=true`, `pathway_label_en="xPay Pathway · Earns Health & Insurance Benefit"` (`routing_scorer.py:131-134`), `protection_points_if_sent` computed via `protection.tiers.points_for_transfer` (`routing_scorer.py:137-138`) |
| `xpay_direct_bkash` / `xpay_direct_nagad` | **Yes** | `10` per `100` AED | Same as above (these ids are not in current corridor configs — reserved for future direct payout rails) |
| `visa_direct` / `mastercard_send` | **No** — card networks are external rails by design | `2` per `100` AED (`per_100_aed_on_external_rail`) | `is_xpay_pathway=false`, no pathway label, 2 pts (`routing_scorer.py:132,136`) |
| `Traditional SWIFT`, `Exchange House MTO`, `Stellar Multi-hop`, `Cash Pickup Agent` | **No** | `2` per `100` AED | Same as external |

### Cite note

The comment at `protection_tiers.json:2` (`_comment_pathway`) is the authoritative statement: "Option A — pathway = xPay rails only [...]. Visa/Mastercard are card networks, not xPay rails, so they are NOT pathway and earn external rail points (2 per 100 AED). To make them pathway, add 'visa_direct' and 'mastercard_send' here and they would earn 10 per 100 AED." This is also reiterated in `git show f3588fa` and `AGENT.md:132`.

### Related fields (`protection_tiers.json:30-35`)

```json
"point_rules": {
  "per_100_aed_on_xpay_pathway": 10,
  "per_100_aed_on_external_rail": 2,
  "savings_balance_bdt_per_1000_per_month": 5,
  "min_send_aed_for_pathway_credit": "1000.00"
}
```

A transfer must be `>= min_send_aed_for_pathway_credit` on a pathway rail to earn pathway points; below that threshold it still scores as pathway but yields `0` points (enforced in `backend/app/services/protection/tiers.py` — see `docs/PRIVACY_AND_CONSENT.md` and `backend/tests/test_core.py`).

### If you need Visa/Mastercard to earn pathway points

Add them to the `pathway_rails` array:

```json
"pathway_rails": ["Stellar Hybrid Anchor", "xpay_direct_bkash", "xpay_direct_nagad", "visa_direct", "mastercard_send"]
```

No scorer code change — `is_pathway_rail(name)` at `backend/app/services/protection/tiers.py` checks membership in this list (imported at `routing_scorer.py:33`). Matching is against the **rail id** (e.g., `"visa_direct"`), not the display name; the helper handles both forms (see `backend/tests/test_card_rails.py`).

## 7. Verification checklist (run before submitting)

```bash
# Corridor rail counts
python3 -c "import json; print(len(json.load(open('backend/config/corridors/uae_bd.json'))['rails']))"  # expect 7
python3 -c "import json; print(len(json.load(open('backend/config/corridors/ksa_bd.json'))['rails']))"  # expect 3 (5 at a12a861, reverted in 5ad3204)
python3 -c "import json; print(len(json.load(open('backend/config/corridors/my_bd.json'))['rails']))"   # expect 3

# FX invariant
python3 -m unittest backend.tests.test_financial.TestCorridorConfigInvariants.test_every_rail_fx_is_at_or_below_mid_market -v

# Pathway rails
cat backend/config/protection_tiers.json | python3 -c "import json,sys; print(json.load(sys.stdin)['pathway_rails'])"
# ["Stellar Hybrid Anchor", "xpay_direct_bkash", "xpay_direct_nagad"] — Visa/Mastercard intentionally absent

# Git history for the 5→3 revert
git show 5ad3204 --stat
git log --oneline -- backend/config/corridors/ksa_bd.json
```

## 8. File references

- Corridor configs: `backend/config/corridors/uae_bd.json`, `ksa_bd.json`, `my_bd.json` (verified at HEAD; historical states at `a12a861`, `f3588fa`, `5ad3204`).
- Loader: `backend/app/services/corridor.py:10-48`.
- Scorer: `backend/app/services/routing_scorer.py:44-171` (consumes `rails`, `last_mile`, `platform_fee_source`, `govt_incentive_rate`, `mid_market_rate`).
- FX invariant test: `backend/tests/test_financial.py:440-487`.
- Pathway: `backend/config/protection_tiers.json:1-36`, `backend/app/services/protection/tiers.py`, `backend/app/services/routing_scorer.py:33-38,129-150`.
- Money/quantisation: `backend/app/services/money.py`.
- Git history: `a12a861 feat(routes): add Visa/Mastercard rails`, `5ad3204 fix(tests): update route count for Visa/Mastercard, revert non-UAE corridors`, `5033752 fix(corridor): teaser rail FX 33.6 -> 33.1; hard no-FX-above-mid-market invariant`.
