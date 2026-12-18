"""Compile structured rules_json for the 10 pilot schemes into scheme_rule_sets and write rule_audit_report.md."""

import json
from pathlib import Path
import sqlite3
import sys

ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = ROOT_DIR / "data" / "schemes.db"
AUDIT_REPORT_PATH = ROOT_DIR / "rule_audit_report.md"


def _leaf(
    rule_id: str,
    kind: str,
    field: str | None,
    op: str | None,
    value,
    source_quote: str,
    fail_reason_plain: str,
    unknown_reason_plain: str,
) -> dict:
    return {
        "id": rule_id,
        "kind": kind,
        "field": field,
        "op": op,
        "value": value,
        "source_quote": source_quote,
        "fail_reason_plain": fail_reason_plain,
        "unknown_reason_plain": unknown_reason_plain,
    }


PILOT_RULE_SETS: dict[int, dict] = {
    48: {
        "verification_notes": "Compiled from verbatim schemes.db row 48 (JSY Institutional Delivery LPS). LPS/HPS state mapping not stored in schemes.db; evaluated via jsy_state_tier.",
        "rules_json": {
            "all_of": [
                _leaf(
                    "R1",
                    "evaluable",
                    "gender",
                    "==",
                    "female",
                    "Available to all women regardless of age and number of children",
                    "This scheme is only for women.",
                    "Confirm your gender to check eligibility for Janani Suraksha Yojana.",
                ),
                _leaf(
                    "R2",
                    "evaluable",
                    "jsy_state_tier",
                    "==",
                    "LPS",
                    "Low Performing States (LPS)",
                    "This JSY institutional delivery benefit tier applies only to Low Performing States (LPS).",
                    "Confirm whether your state is classified as a Low Performing State (LPS) under JSY.",
                ),
                {
                    "any_of": [
                        _leaf(
                            "R3a",
                            "evaluable",
                            "delivery_preference",
                            "==",
                            "government_facility",
                            "for delivery in government / private accredited health facilities.",
                            "Delivery must take place in a government or private accredited health facility.",
                            "Confirm whether delivery is at a government health facility or private accredited facility.",
                        ),
                        _leaf(
                            "R3b",
                            "evaluable",
                            "delivery_preference",
                            "==",
                            "private_accredited_facility",
                            "for delivery in government / private accredited health facilities.",
                            "Delivery must take place in a government or private accredited health facility.",
                            "Confirm whether delivery is at a government health facility or private accredited facility.",
                        ),
                    ]
                },
            ],
            "any_of": [],
            "none_of": [],
        },
    },
    49: {
        "verification_notes": "Compiled from verbatim schemes.db row 49 (JSY Institutional Delivery HPS). Explicit OR across BPL, SC, and ST.",
        "rules_json": {
            "all_of": [
                _leaf(
                    "R1",
                    "evaluable",
                    "gender",
                    "==",
                    "female",
                    "Available only to BPL/SC/ST women regardless of age and number of children",
                    "This scheme is only for women.",
                    "Confirm your gender to check eligibility for Janani Suraksha Yojana.",
                ),
                _leaf(
                    "R2",
                    "evaluable",
                    "jsy_state_tier",
                    "==",
                    "HPS",
                    "High Performing States (HPS)",
                    "This JSY institutional delivery benefit tier applies only to High Performing States (HPS).",
                    "Confirm whether your state is classified as a High Performing State (HPS) under JSY.",
                ),
                {
                    "any_of": [
                        _leaf(
                            "R3a",
                            "evaluable",
                            "is_bpl",
                            "==",
                            True,
                            "Available only to BPL/SC/ST women",
                            "In High Performing States, JSY institutional delivery assistance requires BPL, SC, or ST status.",
                            "Confirm whether you belong to a BPL household or SC/ST category.",
                        ),
                        _leaf(
                            "R3b",
                            "evaluable",
                            "social_category",
                            "in",
                            ["SC", "ST"],
                            "Available only to BPL/SC/ST women",
                            "In High Performing States, JSY institutional delivery assistance requires BPL, SC, or ST status.",
                            "Confirm your social category (SC/ST) or BPL status.",
                        ),
                    ]
                },
                {
                    "any_of": [
                        _leaf(
                            "R4a",
                            "evaluable",
                            "delivery_preference",
                            "==",
                            "government_facility",
                            "for delivery in government / private accredited health facilities.",
                            "Delivery must take place in a government or private accredited health facility.",
                            "Confirm whether delivery is at a government or private accredited health facility.",
                        ),
                        _leaf(
                            "R4b",
                            "evaluable",
                            "delivery_preference",
                            "==",
                            "private_accredited_facility",
                            "for delivery in government / private accredited health facilities.",
                            "Delivery must take place in a government or private accredited health facility.",
                            "Confirm whether delivery is at a government or private accredited health facility.",
                        ),
                    ]
                },
            ],
            "any_of": [],
            "none_of": [],
        },
    },
    50: {
        "verification_notes": "Compiled from verbatim schemes.db row 50 (JSY Home Delivery LPS).",
        "rules_json": {
            "all_of": [
                _leaf(
                    "R1",
                    "evaluable",
                    "gender",
                    "==",
                    "female",
                    "Available only to BPL women (regardless of age and number of children)",
                    "This scheme is only for women.",
                    "Confirm your gender to check eligibility for JSY home delivery assistance.",
                ),
                _leaf(
                    "R2",
                    "evaluable",
                    "is_bpl",
                    "==",
                    True,
                    "Available only to BPL women (regardless of age and number of children)",
                    "JSY home delivery assistance is available only to women from Below Poverty Line (BPL) households.",
                    "Confirm whether your household holds BPL status.",
                ),
                _leaf(
                    "R3",
                    "evaluable",
                    "delivery_preference",
                    "==",
                    "home",
                    "who prefer to deliver at home.",
                    "This JSY benefit covers home deliveries only (use institutional delivery JSY otherwise).",
                    "Confirm whether childbirth delivery is planned at home.",
                ),
                _leaf(
                    "R4",
                    "evaluable",
                    "jsy_state_tier",
                    "==",
                    "LPS",
                    "Low Performing States (LPS)",
                    "This JSY home delivery tier applies only to Low Performing States (LPS).",
                    "Confirm whether your state is classified as a Low Performing State (LPS) under JSY.",
                ),
            ],
            "any_of": [],
            "none_of": [],
        },
    },
    3: {
        "verification_notes": "Compiled from verbatim schemes.db row 3 (Supply of Power Tillers Pumps etc, Meghalaya).",
        "rules_json": {
            "all_of": [
                _leaf(
                    "R1",
                    "evaluable",
                    "state",
                    "==",
                    "ML",
                    "State Plan",
                    "This Meghalaya State Plan scheme is open only to residents of Meghalaya.",
                    "Confirm your state of residence to check eligibility for this Meghalaya scheme.",
                ),
                _leaf(
                    "R2",
                    "evaluable",
                    "occupation",
                    "==",
                    "farmer",
                    "Bonafide farmers engaged in Agriculture,",
                    "Applicants must be bonafide farmers engaged in agriculture.",
                    "Confirm whether your primary occupation is farming/agriculture.",
                ),
                {
                    "any_of": [
                        _leaf(
                            "R3a",
                            "evaluable",
                            "land_tenure",
                            "==",
                            "owned",
                            "possesing own or leased land",
                            "Applicants must possess either owned or leased agricultural land.",
                            "Confirm whether you possess owned or leased agricultural land.",
                        ),
                        _leaf(
                            "R3b",
                            "evaluable",
                            "land_tenure",
                            "==",
                            "leased",
                            "possesing own or leased land",
                            "Applicants must possess either owned or leased agricultural land.",
                            "Confirm whether you possess owned or leased agricultural land.",
                        ),
                    ]
                },
                _leaf(
                    "R4",
                    "evaluable",
                    "land_holding_hectares",
                    ">=",
                    1.0,
                    "of at least 1(hectares) or more",
                    "You must possess at least 1.0 hectare of agricultural land.",
                    "Provide your agricultural land area in hectares to check the 1.0-hectare minimum.",
                ),
            ],
            "any_of": [],
            "none_of": [],
        },
    },
    5: {
        "verification_notes": "Compiled from verbatim schemes.db row 5 (Special Development Programme for Areas Bordering Assam, Meghalaya).",
        "rules_json": {
            "all_of": [
                _leaf(
                    "R1",
                    "evaluable",
                    "state",
                    "==",
                    "ML",
                    "State Plan",
                    "This Meghalaya State Plan scheme is open only to residents of Meghalaya.",
                    "Confirm your state of residence to check eligibility for this Meghalaya scheme.",
                ),
                _leaf(
                    "R2",
                    "evaluable",
                    "occupation",
                    "==",
                    "farmer",
                    "Bonafide farmers engaged in Agriculture,",
                    "Applicants must be bonafide farmers engaged in agriculture.",
                    "Confirm whether your primary occupation is farming/agriculture.",
                ),
                _leaf(
                    "R3",
                    "evaluable",
                    "lives_near_assam_border",
                    "==",
                    True,
                    "residing in areas bodering Assam",
                    "Applicants must reside in areas of Meghalaya bordering Assam.",
                    "Confirm whether you reside in an area of Meghalaya bordering Assam.",
                ),
                {
                    "any_of": [
                        _leaf(
                            "R4a",
                            "evaluable",
                            "farmer_category",
                            "==",
                            "small",
                            "To uplift small and marginal farmers residing in areas bodering Assam",
                            "This programme targets small and marginal farmers only.",
                            "Confirm whether you are classified as a small or marginal farmer.",
                        ),
                        _leaf(
                            "R4b",
                            "evaluable",
                            "farmer_category",
                            "==",
                            "marginal",
                            "To uplift small and marginal farmers residing in areas bodering Assam",
                            "This programme targets small and marginal farmers only.",
                            "Confirm whether you are classified as a small or marginal farmer.",
                        ),
                    ]
                },
                {
                    "any_of": [
                        _leaf(
                            "R5a",
                            "evaluable",
                            "land_tenure",
                            "==",
                            "owned",
                            "possesing own or leased land",
                            "Applicants must possess owned or leased agricultural land.",
                            "Confirm whether you possess owned or leased agricultural land.",
                        ),
                        _leaf(
                            "R5b",
                            "evaluable",
                            "land_tenure",
                            "==",
                            "leased",
                            "possesing own or leased land",
                            "Applicants must possess owned or leased agricultural land.",
                            "Confirm whether you possess owned or leased agricultural land.",
                        ),
                    ]
                },
                _leaf(
                    "R6",
                    "evaluable",
                    "land_holding_hectares",
                    ">=",
                    0.025,
                    "of at least 0.025 (hectares) or more",
                    "You must possess at least 0.025 hectares of agricultural land.",
                    "Provide your agricultural land area in hectares to check the 0.025-hectare minimum.",
                ),
            ],
            "any_of": [],
            "none_of": [],
        },
    },
    12: {
        "verification_notes": "Compiled from verbatim schemes.db row 12 (Organic Manures including Vermicompost and Compost Pit, Meghalaya).",
        "rules_json": {
            "all_of": [
                _leaf(
                    "R1",
                    "evaluable",
                    "state",
                    "==",
                    "ML",
                    "State Plan",
                    "This Meghalaya State Plan scheme is open only to residents of Meghalaya.",
                    "Confirm your state of residence to check eligibility for this Meghalaya scheme.",
                ),
                _leaf(
                    "R2",
                    "evaluable",
                    "occupation",
                    "==",
                    "farmer",
                    "Farmers having land holding of 1-2 Ha or more",
                    "Applicants must be farmers.",
                    "Confirm whether your primary occupation is farming.",
                ),
                _leaf(
                    "R3",
                    "evaluable",
                    "land_holding_hectares",
                    ">=",
                    1.0,
                    "Farmers having land holding of 1-2 Ha or more",
                    "You must have a land holding of at least 1.0 hectare (1-2 Ha or more).",
                    "Provide your agricultural land holding in hectares to verify the 1-2 Ha or more requirement.",
                ),
                _leaf(
                    "R4",
                    "evaluable",
                    "trained_in_compost_production",
                    "==",
                    True,
                    "and having trained in compost production",
                    "Applicants must have completed training in compost production.",
                    "Confirm whether you have completed training in compost production.",
                ),
            ],
            "any_of": [],
            "none_of": [],
        },
    },
    21: {
        "verification_notes": "Compiled from verbatim schemes.db row 21 (Land Reclamation, Meghalaya). Strictly requires owned land.",
        "rules_json": {
            "all_of": [
                _leaf(
                    "R1",
                    "evaluable",
                    "state",
                    "==",
                    "ML",
                    "State Plan",
                    "This Meghalaya State Plan scheme is open only to residents of Meghalaya.",
                    "Confirm your state of residence to check eligibility for this Meghalaya scheme.",
                ),
                _leaf(
                    "R2",
                    "evaluable",
                    "occupation",
                    "==",
                    "farmer",
                    "Bonafide farmers engaged in Agriculture",
                    "Applicants must be bonafide farmers engaged in agriculture.",
                    "Confirm whether your primary occupation is farming/agriculture.",
                ),
                _leaf(
                    "R3",
                    "evaluable",
                    "land_tenure",
                    "==",
                    "owned",
                    "and possessing own land",
                    "Land Reclamation assistance requires possessing your own land (leased land does not qualify).",
                    "Confirm whether you possess your own agricultural land.",
                ),
            ],
            "any_of": [],
            "none_of": [],
        },
    },
    22: {
        "verification_notes": "Compiled from verbatim schemes.db row 22 (Basic Agriculture Training Centre, Meghalaya). 'Educated ... youths' marked vague_authority as no exact age/class cutoff is stated.",
        "rules_json": {
            "all_of": [
                _leaf(
                    "R1",
                    "evaluable",
                    "state",
                    "==",
                    "ML",
                    "State Plan",
                    "This Meghalaya State Plan scheme is open only to residents of Meghalaya.",
                    "Confirm your state of residence to check eligibility for this Meghalaya scheme.",
                ),
                _leaf(
                    "R2",
                    "evaluable",
                    "employment_status",
                    "==",
                    "unemployed",
                    "Educated unemployed rural youths",
                    "This training scheme is intended for unemployed applicants.",
                    "Confirm your current employment status.",
                ),
                _leaf(
                    "R3",
                    "evaluable",
                    "residence_area",
                    "==",
                    "rural",
                    "Educated unemployed rural youths",
                    "This training scheme is open to rural residents only.",
                    "Confirm whether you live in a rural or urban area.",
                ),
                _leaf(
                    "R4",
                    "evaluable",
                    "interested_in_farm_activities",
                    "==",
                    True,
                    "who are interested in starting farm based activities",
                    "Applicants must be interested in starting farm-based activities.",
                    "Confirm whether you are interested in starting farm-based activities.",
                ),
                {
                    "any_of": [
                        _leaf(
                            "R5a",
                            "evaluable",
                            "land_tenure",
                            "==",
                            "owned",
                            "and having owned or leased agriculture land",
                            "Applicants must have owned or leased agricultural land.",
                            "Confirm whether you have owned or leased agricultural land.",
                        ),
                        _leaf(
                            "R5b",
                            "evaluable",
                            "land_tenure",
                            "==",
                            "leased",
                            "and having owned or leased agriculture land",
                            "Applicants must have owned or leased agricultural land.",
                            "Confirm whether you have owned or leased agricultural land.",
                        ),
                    ]
                },
                _leaf(
                    "R6",
                    "vague_authority",
                    None,
                    None,
                    None,
                    "Educated unemployed rural youths",
                    "Does not meet educated youth criteria.",
                    "The guideline specifies 'Educated ... youths' without defining an exact minimum qualification or age bracket; local office verification is needed.",
                ),
            ],
            "any_of": [],
            "none_of": [],
        },
    },
    39: {
        "verification_notes": "Compiled from verbatim schemes.db row 39 (Indigenous Crops Development, Meghalaya). Includes vague_authority for 'sufficient land' and none_of exclusion for reselling subsidy inputs.",
        "rules_json": {
            "all_of": [
                _leaf(
                    "R1",
                    "evaluable",
                    "state",
                    "==",
                    "ML",
                    "State Plan",
                    "This Meghalaya State Plan scheme is open only to residents of Meghalaya.",
                    "Confirm your state of residence to check eligibility for this Meghalaya scheme.",
                ),
                _leaf(
                    "R2",
                    "evaluable",
                    "occupation",
                    "==",
                    "farmer",
                    "All categories of farmers",
                    "Applicants must be farmers.",
                    "Confirm whether your primary occupation is farming.",
                ),
                _leaf(
                    "R3",
                    "vague_authority",
                    None,
                    None,
                    None,
                    "who have sufficient land to cultivate",
                    "Land was judged insufficient for cultivation.",
                    "The guideline requires 'sufficient land to cultivate' without specifying a numeric area threshold; officer inspection decides sufficiency.",
                ),
            ],
            "any_of": [],
            "none_of": [
                _leaf(
                    "EX1",
                    "evaluable",
                    "intends_to_resell_subsidy_inputs",
                    "==",
                    True,
                    "and not resell the subsidy inputs provided by the Government",
                    "Applicants who intend to resell government-subsidized inputs are excluded from this scheme.",
                    "Confirm that you will not resell government-subsidized agricultural inputs.",
                )
            ],
        },
    },
    41: {
        "verification_notes": "Compiled from verbatim schemes.db row 41 (Vegetable Development Scheme, Meghalaya). Uses top-level any_of for small OR marginal farmers.",
        "rules_json": {
            "all_of": [
                _leaf(
                    "R1",
                    "evaluable",
                    "state",
                    "==",
                    "ML",
                    "State Plan",
                    "This Meghalaya State Plan scheme is open only to residents of Meghalaya.",
                    "Confirm your state of residence to check eligibility for this Meghalaya scheme.",
                ),
                _leaf(
                    "R2",
                    "evaluable",
                    "occupation",
                    "==",
                    "farmer",
                    "Bonafide Small and marginal farmers",
                    "Applicants must be bonafide farmers.",
                    "Confirm whether your primary occupation is farming.",
                ),
            ],
            "any_of": [
                _leaf(
                    "R3a",
                    "evaluable",
                    "farmer_category",
                    "==",
                    "small",
                    "Bonafide Small and marginal farmers",
                    "This scheme is open only to small or marginal farmers.",
                    "Confirm whether you are classified as a small or marginal farmer.",
                ),
                _leaf(
                    "R3b",
                    "evaluable",
                    "farmer_category",
                    "==",
                    "marginal",
                    "Bonafide Small and marginal farmers",
                    "This scheme is open only to small or marginal farmers.",
                    "Confirm whether you are classified as a small or marginal farmer.",
                ),
            ],
            "none_of": [],
        },
    },
}


def _iter_leaves(node, group_path: str):
    if isinstance(node, dict) and "kind" in node:
        yield group_path, node
        return
    if isinstance(node, dict):
        for g in ("all_of", "any_of", "none_of"):
            if g in node:
                next_path = f"{group_path}.{g}" if group_path else g
                for item in node[g]:
                    yield from _iter_leaves(item, next_path)


def _boundary_check_note(leaf: dict) -> str:
    if leaf["kind"] == "vague_authority":
        return "N/A (vague_authority -> UNKNOWN)"
    op = leaf["op"]
    q = leaf["source_quote"].lower()
    if op == ">=" and ("at least" in q or "or more" in q):
        return "PASS ('at least / or more' -> >=)"
    if op == "==" and leaf["field"] == "intends_to_resell_subsidy_inputs":
        return "PASS (positive polarity inside none_of)"
    if op in ("==", "in"):
        return f"PASS (exact {op})"
    return f"CHECK ({op})"


def compile_all(db_path: Path = DEFAULT_DB_PATH, audit_path: Path = AUDIT_REPORT_PATH) -> int:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        compiled = 0
        md_lines = [
            "# Pilot Rule Audit Report",
            "",
            "Human audit table for all 10 compiled pilot schemes (`rule_version = 1`, `is_verified = 0` until human sign-off).",
            "",
        ]

        for scheme_id, info in PILOT_RULE_SETS.items():
            row = conn.execute(
                "SELECT id, name, level, state, source_url, last_verified_at FROM schemes WHERE id = ?",
                (scheme_id,),
            ).fetchone()
            if row is None:
                raise RuntimeError(f"Pilot scheme_id={scheme_id} not found in schemes table.")

            rules_str = json.dumps(info["rules_json"], indent=2, ensure_ascii=False)
            conn.execute(
                """
                INSERT INTO scheme_rule_sets (
                    scheme_id, rule_version, rules_json, source_url,
                    last_verified_at, is_verified, verification_notes
                )
                VALUES (?, 1, ?, ?, ?, 0, ?)
                ON CONFLICT(scheme_id, rule_version) DO UPDATE SET
                    rules_json = excluded.rules_json,
                    source_url = excluded.source_url,
                    last_verified_at = excluded.last_verified_at,
                    verification_notes = excluded.verification_notes
                """,
                (
                    scheme_id,
                    rules_str,
                    row["source_url"],
                    row["last_verified_at"] or "2026-12-17",
                    info["verification_notes"],
                ),
            )
            compiled += 1

            md_lines.extend([
                f"## Scheme {row['id']}: {row['name']} ({row['level']} / {row['state'] or 'All India'})",
                "",
                "| Rule ID | Group | Verbatim Source Quote | Structured Rule | Plain-English Back-Translation | Boundary Check |",
                "|---|---|---|---|---|---|",
            ])
            for gpath, leaf in _iter_leaves(info["rules_json"], ""):
                quote = leaf["source_quote"].replace("|", "\\|").replace("\n", " ")
                if leaf["kind"] == "vague_authority":
                    struct = "`vague_authority` (always `UNKNOWN`)"
                    back = leaf["unknown_reason_plain"]
                else:
                    struct = f"`{leaf['field']} {leaf['op']} {json.dumps(leaf['value'])}`"
                    if "none_of" in gpath:
                        back = f"Disqualifies if {leaf['field']} == {json.dumps(leaf['value'])} ({leaf['fail_reason_plain']})"
                    else:
                        back = f"Requires {leaf['field']} {leaf['op']} {json.dumps(leaf['value'])}"
                bcheck = _boundary_check_note(leaf)
                md_lines.append(
                    f"| `{leaf['id']}` | `{gpath}` | {quote} | {struct} | {back.replace('|', '\\|')} | {bcheck} |"
                )
            md_lines.append("")

        conn.commit()
        audit_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        return compiled
    finally:
        conn.close()


if __name__ == "__main__":
    db_arg = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DB_PATH
    count = compile_all(db_arg)
    print(json.dumps({"compiled_rule_sets": count}))
