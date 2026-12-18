# Pilot Rule Audit Report

Human audit table for all 10 compiled pilot schemes (`rule_version = 1`, `is_verified = 0` until human sign-off).

## Scheme 48: Janani Suraksha Yojana (JSY) - Financial Assistance for Institutional Delivery (Low Performing States (LPS)) (Central / All India)

| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |
|---|---|---|---|---|---|
| `R1` | `all_of` | Available to all women regardless of age and number of children | `gender == "female"` | Requires gender == "female" | PASS (exact ==) |
| `R2` | `all_of` | Low Performing States (LPS) | `jsy_state_tier == "LPS"` | Requires jsy_state_tier == "LPS" | PASS (exact ==) |
| `R3a` | `all_of.any_of` | for delivery in government / private accredited health facilities. | `delivery_preference == "government_facility"` | Requires delivery_preference == "government_facility" | PASS (exact ==) |
| `R3b` | `all_of.any_of` | for delivery in government / private accredited health facilities. | `delivery_preference == "private_accredited_facility"` | Requires delivery_preference == "private_accredited_facility" | PASS (exact ==) |

## Scheme 49: Janani Suraksha Yojana (JSY) - Financial Assistance for Institutional Delivery (High Performing States (HPS)) (Central / All India)

| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |
|---|---|---|---|---|---|
| `R1` | `all_of` | Available only to BPL/SC/ST women regardless of age and number of children | `gender == "female"` | Requires gender == "female" | PASS (exact ==) |
| `R2` | `all_of` | High Performing States (HPS) | `jsy_state_tier == "HPS"` | Requires jsy_state_tier == "HPS" | PASS (exact ==) |
| `R3a` | `all_of.any_of` | Available only to BPL/SC/ST women | `is_bpl == true` | Requires is_bpl == true | PASS (exact ==) |
| `R3b` | `all_of.any_of` | Available only to BPL/SC/ST women | `social_category in ["SC", "ST"]` | Requires social_category in ["SC", "ST"] | PASS (exact in) |
| `R4a` | `all_of.any_of` | for delivery in government / private accredited health facilities. | `delivery_preference == "government_facility"` | Requires delivery_preference == "government_facility" | PASS (exact ==) |
| `R4b` | `all_of.any_of` | for delivery in government / private accredited health facilities. | `delivery_preference == "private_accredited_facility"` | Requires delivery_preference == "private_accredited_facility" | PASS (exact ==) |

## Scheme 50: Janani Suraksha Yojana (JSY) - Financial Assistance for Home Delivery (Low Performing States (LPS)) (Central / All India)

| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |
|---|---|---|---|---|---|
| `R1` | `all_of` | Available only to BPL women (regardless of age and number of children) | `gender == "female"` | Requires gender == "female" | PASS (exact ==) |
| `R2` | `all_of` | Available only to BPL women (regardless of age and number of children) | `is_bpl == true` | Requires is_bpl == true | PASS (exact ==) |
| `R3` | `all_of` | who prefer to deliver at home. | `delivery_preference == "home"` | Requires delivery_preference == "home" | PASS (exact ==) |
| `R4` | `all_of` | Low Performing States (LPS) | `jsy_state_tier == "LPS"` | Requires jsy_state_tier == "LPS" | PASS (exact ==) |

## Scheme 3: Supply of Power Tillers Pumps etc (State / Meghalaya)

| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |
|---|---|---|---|---|---|
| `R1` | `all_of` | State Plan | `state == "ML"` | Requires state == "ML" | PASS (exact ==) |
| `R2` | `all_of` | Bonafide farmers engaged in Agriculture, | `occupation == "farmer"` | Requires occupation == "farmer" | PASS (exact ==) |
| `R3a` | `all_of.any_of` | possesing own or leased land | `land_tenure == "owned"` | Requires land_tenure == "owned" | PASS (exact ==) |
| `R3b` | `all_of.any_of` | possesing own or leased land | `land_tenure == "leased"` | Requires land_tenure == "leased" | PASS (exact ==) |
| `R4` | `all_of` | of at least 1(hectares) or more | `land_holding_hectares >= 1.0` | Requires land_holding_hectares >= 1.0 | PASS ('at least / or more' -> >=) |

## Scheme 5: Special Development Programme for Areas Bordering Assam (State / Meghalaya)

| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |
|---|---|---|---|---|---|
| `R1` | `all_of` | State Plan | `state == "ML"` | Requires state == "ML" | PASS (exact ==) |
| `R2` | `all_of` | Bonafide farmers engaged in Agriculture, | `occupation == "farmer"` | Requires occupation == "farmer" | PASS (exact ==) |
| `R3` | `all_of` | residing in areas bodering Assam | `lives_near_assam_border == true` | Requires lives_near_assam_border == true | PASS (exact ==) |
| `R4a` | `all_of.any_of` | To uplift small and marginal farmers residing in areas bodering Assam | `farmer_category == "small"` | Requires farmer_category == "small" | PASS (exact ==) |
| `R4b` | `all_of.any_of` | To uplift small and marginal farmers residing in areas bodering Assam | `farmer_category == "marginal"` | Requires farmer_category == "marginal" | PASS (exact ==) |
| `R5a` | `all_of.any_of` | possesing own or leased land | `land_tenure == "owned"` | Requires land_tenure == "owned" | PASS (exact ==) |
| `R5b` | `all_of.any_of` | possesing own or leased land | `land_tenure == "leased"` | Requires land_tenure == "leased" | PASS (exact ==) |
| `R6` | `all_of` | of at least 0.025 (hectares) or more | `land_holding_hectares >= 0.025` | Requires land_holding_hectares >= 0.025 | PASS ('at least / or more' -> >=) |

## Scheme 12: Organic Manures including Vermicompost and Compost Pit (State / Meghalaya)

| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |
|---|---|---|---|---|---|
| `R1` | `all_of` | State Plan | `state == "ML"` | Requires state == "ML" | PASS (exact ==) |
| `R2` | `all_of` | Farmers having land holding of 1-2 Ha or more | `occupation == "farmer"` | Requires occupation == "farmer" | PASS (exact ==) |
| `R3` | `all_of` | Farmers having land holding of 1-2 Ha or more | `land_holding_hectares >= 1.0` | Requires land_holding_hectares >= 1.0 | PASS ('at least / or more' -> >=) |
| `R4` | `all_of` | and having trained in compost production | `trained_in_compost_production == true` | Requires trained_in_compost_production == true | PASS (exact ==) |

## Scheme 21: Land Reclamation (State / Meghalaya)

| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |
|---|---|---|---|---|---|
| `R1` | `all_of` | State Plan | `state == "ML"` | Requires state == "ML" | PASS (exact ==) |
| `R2` | `all_of` | Bonafide farmers engaged in Agriculture | `occupation == "farmer"` | Requires occupation == "farmer" | PASS (exact ==) |
| `R3` | `all_of` | and possessing own land | `land_tenure == "owned"` | Requires land_tenure == "owned" | PASS (exact ==) |

## Scheme 22: Basic Agriculture Training Centre (State / Meghalaya)

| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |
|---|---|---|---|---|---|
| `R1` | `all_of` | State Plan | `state == "ML"` | Requires state == "ML" | PASS (exact ==) |
| `R2` | `all_of` | Educated unemployed rural youths | `employment_status == "unemployed"` | Requires employment_status == "unemployed" | PASS (exact ==) |
| `R3` | `all_of` | Educated unemployed rural youths | `residence_area == "rural"` | Requires residence_area == "rural" | PASS (exact ==) |
| `R4` | `all_of` | who are interested in starting farm based activities | `interested_in_farm_activities == true` | Requires interested_in_farm_activities == true | PASS (exact ==) |
| `R5a` | `all_of.any_of` | and having owned or leased agriculture land | `land_tenure == "owned"` | Requires land_tenure == "owned" | PASS (exact ==) |
| `R5b` | `all_of.any_of` | and having owned or leased agriculture land | `land_tenure == "leased"` | Requires land_tenure == "leased" | PASS (exact ==) |
| `R6` | `all_of` | Educated unemployed rural youths | `vague_authority` (always `UNKNOWN`) | The guideline specifies 'Educated ... youths' without defining an exact minimum qualification or age bracket; local office verification is needed. | N/A (vague_authority -> UNKNOWN) |

## Scheme 39: Indigenous Crops Development (State / Meghalaya)

| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |
|---|---|---|---|---|---|
| `R1` | `all_of` | State Plan | `state == "ML"` | Requires state == "ML" | PASS (exact ==) |
| `R2` | `all_of` | All categories of farmers | `occupation == "farmer"` | Requires occupation == "farmer" | PASS (exact ==) |
| `R3` | `all_of` | who have sufficient land to cultivate | `vague_authority` (always `UNKNOWN`) | The guideline requires 'sufficient land to cultivate' without specifying a numeric area threshold; officer inspection decides sufficiency. | N/A (vague_authority -> UNKNOWN) |
| `EX1` | `none_of` | and not resell the subsidy inputs provided by the Government | `intends_to_resell_subsidy_inputs == true` | Disqualifies if intends_to_resell_subsidy_inputs == true (Applicants who intend to resell government-subsidized inputs are excluded from this scheme.) | PASS (positive polarity inside none_of) |

## Scheme 41: Vegetable Development Scheme (State / Meghalaya)

| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |
|---|---|---|---|---|---|
| `R1` | `all_of` | State Plan | `state == "ML"` | Requires state == "ML" | PASS (exact ==) |
| `R2` | `all_of` | Bonafide Small and marginal farmers | `occupation == "farmer"` | Requires occupation == "farmer" | PASS (exact ==) |
| `R3a` | `any_of` | Bonafide Small and marginal farmers | `farmer_category == "small"` | Requires farmer_category == "small" | PASS (exact ==) |
| `R3b` | `any_of` | Bonafide Small and marginal farmers | `farmer_category == "marginal"` | Requires farmer_category == "marginal" | PASS (exact ==) |

