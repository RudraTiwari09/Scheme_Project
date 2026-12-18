"""Deterministic 3-outcome (Kleene logic) scheme eligibility evaluation engine."""

import json
from pathlib import Path
import sqlite3
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = str(ROOT_DIR / "data" / "schemes.db")

import sys
sys.path.insert(0, str(ROOT_DIR / "src"))
from doc_loader import get_scheme_doc_summary_map  # noqa: E402

PRELIMINARY_NOTICE = (
    "Preliminary eligibility check based on recorded scheme rules. "
    "Final eligibility and disbursement rest with the concerned government department."
)

STATE_ALIASES = {
    "meghalaya": "ML",
    "assam": "AS",
    "delhi": "DL",
    "karnataka": "KA",
    "maharashtra": "MH",
    "uttar pradesh": "UP",
}

PASS = "PASS"
FAIL = "FAIL"
UNKNOWN = "UNKNOWN"
MISSING_SENTINELS = (None, "", "prefer_not_to_say")


def _normalize_state(val: Any) -> str | None:
    if val in MISSING_SENTINELS:
        return None
    text = str(val).strip()
    if not text or text.lower() == "prefer_not_to_say":
        return None
    return STATE_ALIASES.get(text.lower(), text.upper() if len(text) <= 5 else text)


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str) and val.strip() in ("", "prefer_not_to_say"):
        return True
    return False


def _eval_op(actual: Any, op: str, expected: Any) -> str:
    try:
        if op == "==":
            return PASS if actual == expected else FAIL
        if op == "!=":
            return PASS if actual != expected else FAIL
        if op == "<":
            return PASS if actual < expected else FAIL
        if op == "<=":
            return PASS if actual <= expected else FAIL
        if op == ">":
            return PASS if actual > expected else FAIL
        if op == ">=":
            return PASS if actual >= expected else FAIL
        if op == "in":
            return PASS if actual in expected else FAIL
        if op == "not_in":
            return PASS if actual not in expected else FAIL
    except TypeError:
        return UNKNOWN
    return UNKNOWN


def _eval_leaf(
    leaf: dict[str, Any], profile: dict[str, Any]
) -> tuple[str, list[str], list[str], list[str], list[str]]:
    """Evaluate a single leaf condition -> (state, passed, unknown, failed, unknown_fields)."""
    lid = leaf["id"]
    if leaf["kind"] == "vague_authority":
        return (UNKNOWN, [], [f"[{lid}] {leaf['unknown_reason_plain']}"], [], [])

    field = leaf["field"]
    actual = profile.get(field)
    if _is_missing(actual):
        return (UNKNOWN, [], [f"[{lid}] {leaf['unknown_reason_plain']}"], [], [field])

    res = _eval_op(actual, leaf["op"], leaf["value"])
    if res == PASS:
        return (
            PASS,
            [f"[{lid}] {leaf['source_quote']} ({field} {leaf['op']} {leaf['value']})"],
            [],
            [],
            [],
        )
    if res == FAIL:
        return (FAIL, [], [], [f"[{lid}] {leaf['fail_reason_plain']}"], [])
    return (UNKNOWN, [], [f"[{lid}] {leaf['unknown_reason_plain']}"], [], [field])


def _eval_all_of(
    items: list[Any], profile: dict[str, Any]
) -> tuple[str, list[str], list[str], list[str], list[str]]:
    if not items:
        return (PASS, [], [], [], [])
    passed_all: list[str] = []
    unknown_all: list[str] = []
    failed_all: list[str] = []
    ufields_all: list[str] = []
    for item in items:
        st, p, u, f, uf = _eval_node(item, profile)
        passed_all.extend(p)
        unknown_all.extend(u)
        failed_all.extend(f)
        ufields_all.extend(uf)
    if failed_all:
        return (FAIL, passed_all, unknown_all, failed_all, ufields_all)
    if unknown_all:
        return (UNKNOWN, passed_all, unknown_all, [], ufields_all)
    return (PASS, passed_all, [], [], [])


def _eval_any_of(
    items: list[Any], profile: dict[str, Any]
) -> tuple[str, list[str], list[str], list[str], list[str]]:
    if not items:
        return (PASS, [], [], [], [])
    results = [_eval_node(item, profile) for item in items]
    pass_branches = [r for r in results if r[0] == PASS]
    if pass_branches:
        passed = [msg for r in pass_branches for msg in r[1]]
        return (PASS, passed, [], [], [])

    unknown_branches = [r for r in results if r[0] == UNKNOWN]
    if unknown_branches:
        unknowns = [msg for r in unknown_branches for msg in r[2]]
        ufields = [fld for r in unknown_branches for fld in r[4]]
        return (UNKNOWN, [], unknowns, [], ufields)

    failed = [msg for r in results for msg in r[3]]
    return (FAIL, [], [], failed, [])


def _eval_none_of(
    items: list[dict[str, Any]], profile: dict[str, Any]
) -> tuple[str, list[str], list[str], list[str], list[str]]:
    """Evaluate positive-polarity disqualifiers under none_of.

    Leaf PASS => disqualifier MATCH => group FAIL.
    Leaf FAIL => disqualifier CLEAR => group PASS if all CLEAR.
    Leaf UNKNOWN => group UNKNOWN unless another disqualifier MATCHed.
    """
    if not items:
        return (PASS, [], [], [], [])

    passed: list[str] = []
    unknowns: list[str] = []
    failed: list[str] = []
    ufields: list[str] = []
    for item in items:
        if "kind" in item:
            lid = item["id"]
            if item["kind"] == "vague_authority":
                unknowns.append(f"[{lid}] {item['unknown_reason_plain']}")
                continue
            field = item["field"]
            actual = profile.get(field)
            if _is_missing(actual):
                unknowns.append(f"[{lid}] {item['unknown_reason_plain']}")
                ufields.append(field)
                continue
            match_res = _eval_op(actual, item["op"], item["value"])
            if match_res == PASS:
                failed.append(f"[{lid}] {item['fail_reason_plain']}")
            elif match_res == FAIL:
                passed.append(f"[{lid}] Not disqualified ({item['source_quote']})")
            else:
                unknowns.append(f"[{lid}] {item['unknown_reason_plain']}")
                ufields.append(field)
        else:
            st, p, u, f, uf = _eval_node(item, profile)
            if st == PASS:
                failed.extend(f or p)
            elif st == FAIL:
                passed.extend(p or ["Cleared nested exclusion"])
            else:
                unknowns.extend(u)
                ufields.extend(uf)

    if failed:
        return (FAIL, passed, unknowns, failed, ufields)
    if unknowns:
        return (UNKNOWN, passed, unknowns, [], ufields)
    return (PASS, passed, [], [], [])


def _eval_node(
    node: dict[str, Any], profile: dict[str, Any]
) -> tuple[str, list[str], list[str], list[str], list[str]]:
    if "kind" in node:
        return _eval_leaf(node, profile)

    sub_results: list[tuple[str, list[str], list[str], list[str], list[str]]] = []
    if node.get("all_of"):
        sub_results.append(_eval_all_of(node["all_of"], profile))
    if node.get("any_of"):
        sub_results.append(_eval_any_of(node["any_of"], profile))
    if node.get("none_of"):
        sub_results.append(_eval_none_of(node["none_of"], profile))

    if not sub_results:
        return (PASS, [], [], [], [])

    passed_all = [m for r in sub_results for m in r[1]]
    unknown_all = [m for r in sub_results for m in r[2]]
    failed_all = [m for r in sub_results for m in r[3]]
    ufields_all = [fld for r in sub_results for fld in r[4]]
    if any(r[0] == FAIL for r in sub_results):
        return (FAIL, passed_all, unknown_all, failed_all, ufields_all)
    if any(r[0] == UNKNOWN for r in sub_results):
        return (UNKNOWN, passed_all, unknown_all, [], ufields_all)
    return (PASS, passed_all, [], [], [])


def _dedupe_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def evaluate_profile(
    user_profile: dict[str, Any],
    db_path: str = DEFAULT_DB_PATH,
    require_verified_for_confident_eligible: bool = False,
) -> dict[str, Any]:
    """Evaluate a citizen profile against compiled pilot scheme_rule_sets in read-only SQLite."""
    profile = dict(user_profile or {})
    norm_state = _normalize_state(profile.get("state"))
    if norm_state is not None:
        profile["state"] = norm_state

    resolved = Path(db_path).resolve()
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        total_pilot = conn.execute(
            "SELECT COUNT(*) FROM scheme_rule_sets WHERE rule_version = 1"
        ).fetchone()[0]

        if norm_state is not None:
            rows = conn.execute(
                """
                SELECT s.id AS scheme_id, s.name AS scheme_name, s.level, s.state, s.state_code,
                       s.ministry_department, s.benefits, s.official_apply_url, s.source_url,
                       r.rules_json, r.last_verified_at, r.is_verified, r.source_url AS rule_source_url
                FROM scheme_rule_sets r
                JOIN schemes s ON s.id = r.scheme_id
                WHERE r.rule_version = 1
                  AND (LOWER(s.level) = 'central' OR s.state_code = ?)
                ORDER BY s.id
                """,
                (norm_state,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT s.id AS scheme_id, s.name AS scheme_name, s.level, s.state, s.state_code,
                       s.ministry_department, s.benefits, s.official_apply_url, s.source_url,
                       r.rules_json, r.last_verified_at, r.is_verified, r.source_url AS rule_source_url
                FROM scheme_rule_sets r
                JOIN schemes s ON s.id = r.scheme_id
                WHERE r.rule_version = 1
                ORDER BY s.id
                """
            ).fetchall()

        doc_summary_map = get_scheme_doc_summary_map(conn, [int(r["scheme_id"]) for r in rows])

        excluded_by_state = int(total_pilot) - len(rows)
        buckets: dict[str, list[dict[str, Any]]] = {
            "eligible": [],
            "possibly_eligible": [],
            "not_eligible": [],
        }

        for r in rows:
            rules = json.loads(r["rules_json"])
            tri_state, passed_r, unknown_r, failed_r, ufields_r = _eval_node(rules, profile)
            is_verified = int(r["is_verified"])

            if tri_state == FAIL:
                status = "not_eligible"
            elif tri_state == PASS:
                if require_verified_for_confident_eligible and is_verified == 0:
                    status = "possibly_eligible"
                    unknown_r = [
                        *unknown_r,
                        "Rule set has not yet completed human verification (is_verified=0).",
                    ]
                else:
                    status = "eligible"
            else:
                status = "possibly_eligible"

            doc_meta = doc_summary_map.get(
                int(r["scheme_id"]),
                {"has_document_info": False, "document_count": 0, "doc_data_status": "missing"},
            )
            card = {
                "scheme_id": int(r["scheme_id"]),
                "scheme_name": r["scheme_name"],
                "level": (r["level"] or "").lower(),
                "state": r["state"],
                "state_code": r["state_code"],
                "ministry_department": r["ministry_department"],
                "benefits": r["benefits"],
                "status": status,
                "passed_reasons": passed_r,
                "unknown_reasons": unknown_r,
                "unknown_fields": _dedupe_preserve(ufields_r) if status == "possibly_eligible" else [],
                "failed_reasons": failed_r,
                "official_apply_url": r["official_apply_url"] or "NEEDS_USER_INPUT",
                "source_url": r["rule_source_url"] or r["source_url"],
                "last_verified_at": r["last_verified_at"],
                "is_verified": is_verified,
                "unverified_warning": is_verified == 0,
                "has_document_info": doc_meta["has_document_info"],
                "document_count": doc_meta["document_count"],
                "doc_data_status": doc_meta["doc_data_status"],
                "preliminary_notice": PRELIMINARY_NOTICE,
            }
            buckets[status].append(card)

        return {
            "eligible": buckets["eligible"],
            "possibly_eligible": buckets["possibly_eligible"],
            "not_eligible": buckets["not_eligible"],
            "meta": {
                "total_pilot_schemes": int(total_pilot),
                "evaluated_schemes": len(rows),
                "excluded_by_state": excluded_by_state,
                "state_filter": norm_state,
                "counts": {
                    "eligible": len(buckets["eligible"]),
                    "possibly_eligible": len(buckets["possibly_eligible"]),
                    "not_eligible": len(buckets["not_eligible"]),
                },
            },
        }
    finally:
        conn.close()
