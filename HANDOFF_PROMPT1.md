# HANDOFF_PROMPT1 — Deterministic Pilot Eligibility Engine

## 1. Exact File Paths Created / Updated

- **Pilot Selection:** `/Users/rudratiwari/Downloads/scheme_project/scheme_db/pilot_schemes.json`
- **Canonical Variable Registry:** `/Users/rudratiwari/Downloads/scheme_project/scheme_db/variables.json`
- **Idempotent v2 Schema Migration:** `/Users/rudratiwari/Downloads/scheme_project/scheme_db/migrate_v2.py`
- **Pilot Rule Compiler & Audit Generator:** `/Users/rudratiwari/Downloads/scheme_project/scheme_db/compile_rules.py`
- **Rule Validator:** `/Users/rudratiwari/Downloads/scheme_project/scheme_db/validate_rules.py`
- **Human Rule Audit Report:** `/Users/rudratiwari/Downloads/scheme_project/scheme_db/rule_audit_report.md`
- **Deterministic 3-Outcome Engine:** `/Users/rudratiwari/Downloads/scheme_project/scheme_db/engine.py`
- **SQLite Database:** `/Users/rudratiwari/Downloads/scheme_project/scheme_db/data/schemes.db` (174 `schemes`, 18 `variables`, 10 `scheme_rule_sets`; `eligibility_rules`, `scheme_db/src/init_db.py`, and `scheme_db/src/dashboard.py` remain untouched and compatible)
- **Golden Test Cases:** `/Users/rudratiwari/Downloads/scheme_project/tests/golden_profiles.json`
- **Pytest Suite:** `/Users/rudratiwari/Downloads/scheme_project/tests/test_eligibility.py`

---

## 2. Pilot `scheme_id`s (10 Schemes: 3 Central + 7 Meghalaya State)

| `scheme_id` | Level | State | Scheme Name | Key Rule Features |
|---:|---|---|---|---|
| `48` | Central | `NULL` | Janani Suraksha Yojana (JSY) - Financial Assistance for Institutional Delivery (Low Performing States (LPS)) | Gender (`female`), LPS tier, `any_of` facility (`government_facility` OR `private_accredited_facility`) |
| `49` | Central | `NULL` | Janani Suraksha Yojana (JSY) - Financial Assistance for Institutional Delivery (High Performing States (HPS)) | Gender (`female`), HPS tier, `any_of` (`is_bpl == true` OR `social_category in ["SC", "ST"]`), `any_of` facility |
| `50` | Central | `NULL` | Janani Suraksha Yojana (JSY) - Financial Assistance for Home Delivery (Low Performing States (LPS)) | Gender (`female`), BPL (`is_bpl == true`), `delivery_preference == "home"`, LPS tier |
| `3` | State | `Meghalaya` (`ML`) | Supply of Power Tillers Pumps etc | `occupation == "farmer"`, `any_of` land tenure (`owned` OR `leased`), `land_holding_hectares >= 1.0` |
| `5` | State | `Meghalaya` (`ML`) | Special Development Programme for Areas Bordering Assam | `occupation == "farmer"`, `lives_near_assam_border == true`, `any_of` (`small` OR `marginal`), `any_of` tenure, `land_holding_hectares >= 0.025` |
| `12` | State | `Meghalaya` (`ML`) | Organic Manures including Vermicompost and Compost Pit | `occupation == "farmer"`, `land_holding_hectares >= 1.0`, `trained_in_compost_production == true` |
| `21` | State | `Meghalaya` (`ML`) | Land Reclamation | `occupation == "farmer"`, strict `land_tenure == "owned"` |
| `22` | State | `Meghalaya` (`ML`) | Basic Agriculture Training Centre | `employment_status == "unemployed"`, `residence_area == "rural"`, `interested_in_farm_activities == true`, `any_of` tenure, `vague_authority` (`Educated ... youths`) |
| `39` | State | `Meghalaya` (`ML`) | Indigenous Crops Development | `occupation == "farmer"`, `vague_authority` (`sufficient land to cultivate`), `none_of` exclusion (`intends_to_resell_subsidy_inputs == true`) |
| `41` | State | `Meghalaya` (`ML`) | Vegetable Development Scheme | `occupation == "farmer"`, top-level `any_of` (`farmer_category == "small"` OR `"marginal"`) |

---

## 3. `variables.json` Summary (`18` Canonical Variables)

- **`core` tier (Stage 1 — `6` fields, `show_if: null`):**
  - `state` (`enum`, `allow_prefer_not_to_say: false`) — used for early state filtering and `ML` state schemes
  - `age` (`integer`, unit `years`, `allow_prefer_not_to_say: true`) — Stage-1 core slot (ready for age-gated schemes; JSY states "regardless of age")
  - `gender` (`enum`: `female | male | other`, `allow_prefer_not_to_say: true`) — used by `48, 49, 50`
  - `social_category` (`enum`: `General | OBC | SC | ST`, `allow_prefer_not_to_say: true`) — used by `49`
  - `annual_family_income` (`integer`, unit `INR/year`, `allow_prefer_not_to_say: true`) — Stage-1 core slot (stored pilot schemes use `is_bpl` rather than a numeric INR threshold)
  - `occupation` (`enum`: `farmer | student | salaried | self_employed | unemployed | homemaker | other`, `allow_prefer_not_to_say: true`) — used by `3, 5, 12, 21, 39, 41`

- **`conditional` tier (Stage 2 follow-up — `12` fields, all `allow_prefer_not_to_say: true`):**
  - Triggered when `gender == "female"`: `is_bpl` (`boolean`), `jsy_state_tier` (`enum`: `LPS | HPS`), `delivery_preference` (`enum`: `government_facility | private_accredited_facility | home | other`)
  - Triggered when `occupation == "farmer"`: `land_holding_hectares` (`number`, unit `hectares`), `farmer_category` (`enum`: `marginal | small | medium_or_large`), `trained_in_compost_production` (`boolean`), `intends_to_resell_subsidy_inputs` (`boolean`)
  - Triggered when `state == "ML"`: `land_tenure` (`enum`: `owned | leased | none`), `lives_near_assam_border` (`boolean`), `residence_area` (`enum`: `rural | urban`), `employment_status` (`enum`: `unemployed | employed | self_employed`), `interested_in_farm_activities` (`boolean`)

---

## 4. `evaluate_profile()` Signature & Return Schema

Located in `/Users/rudratiwari/Downloads/scheme_project/scheme_db/engine.py`:

```python
def evaluate_profile(
    user_profile: dict[str, Any],
    db_path: str = DEFAULT_DB_PATH,
    require_verified_for_confident_eligible: bool = False,
) -> dict[str, Any]
```

- Opens `schemes.db` in SQLite **read-only URI mode (`?mode=ro`)** and never writes or logs `user_profile`.
- Performs **early state filtering** when `user_profile["state"]` is supplied (normalizes `"Meghalaya"` -> `"ML"`), loading only `LOWER(level) = 'central'` OR matching `state_code`.
- Evaluates `all_of`, `any_of`, `none_of`, and `vague_authority` using exact 3-valued Kleene logic (`PASS`, `FAIL`, `UNKNOWN`).
- Returns:

```json
{
  "eligible": [ "<SchemeCard>" ],
  "possibly_eligible": [ "<SchemeCard>" ],
  "not_eligible": [ "<SchemeCard>" ],
  "meta": {
    "total_pilot_schemes": 10,
    "evaluated_schemes": 10,
    "excluded_by_state": 0,
    "state_filter": "ML",
    "counts": {"eligible": 0, "possibly_eligible": 0, "not_eligible": 0}
  }
}
```

Each `<SchemeCard>` contains:
`scheme_id`, `scheme_name`, `level`, `state_code`, `status`, `passed_reasons`, `unknown_reasons`, `failed_reasons`, `official_apply_url`, `source_url`, `last_verified_at`, `is_verified`, `unverified_warning`, `preliminary_notice`.

---

## 5. Verification & `pytest` Results

- `scheme_db/.venv/bin/python scheme_db/validate_rules.py` -> `VALIDATION_OK: 10 scheme_rule_sets validated with 0 errors.`
- `scheme_db/.venv/bin/pytest -v` -> **`55 passed in 0.18s`** (1 rule validation test, 1 idempotent migration test, 51 golden profile cases across all 10 pilot schemes, 1 `require_verified_for_confident_eligible` test, 1 zero-write privacy test on `schemes.db` + `-wal`).
- `scheme_db/.venv/bin/python scheme_db/src/dashboard.py --check` -> `{"total_schemes": 174, "farmer_hits": 57, "detail_ok": true}`

---

## 6. `NEEDS_USER_INPUT` & Follow-Up Items

1. **`official_apply_url` (`NEEDS_USER_INPUT`):** All 174 rows in `schemes.db` have `official_url IS NULL`, so `official_apply_url` is set to `"NEEDS_USER_INPUT"`. Supply official portal URLs (e.g., Meghalaya Agriculture Dept / NHM JSY application links) when ready.
2. **Human Rule Verification (`is_verified = 0`):** All 10 `scheme_rule_sets` rows have `is_verified = 0` and emit `"unverified_warning": true` until reviewed against [rule_audit_report.md](file:///Users/rudratiwari/Downloads/scheme_project/scheme_db/rule_audit_report.md) and signed off (`is_verified = 1`).
3. **JSY LPS/HPS State Mapping:** `schemes.db` does not store the list of JSY Low Performing vs High Performing States, so JSY rules evaluate `jsy_state_tier` (`LPS`/`HPS`, with `prefer_not_to_say` supported). If desired in the next step, provide an official LPS/HPS state list to auto-derive `jsy_state_tier` from `state`.
