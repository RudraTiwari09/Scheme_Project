"""Step 5: Planted-error test harness (60 mutated rule sets + nssw gender-only check)."""

from __future__ import annotations

import copy
import json
import random
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules.ai_compare import compare_rule_sets  # noqa: E402
from src.rules.db import DEFAULT_DB_PATH  # noqa: E402

FLIP_OP = {"gte": "lte", "lte": "gte", "gt": "lt", "lt": "gt", "eq": "neq", "neq": "eq", "is_true": "is_false", "is_false": "is_true", "any_of": "none_of", "none_of": "any_of"}


def _mutate_once(rules: dict, kind: str) -> dict:
    m = copy.deepcopy(rules)
    inc = m.get("include") or []
    exc = m.get("exclude") or []
    if kind == "flip_op":
        if inc and "op" in inc[0]:
            inc[0]["op"] = FLIP_OP.get(inc[0]["op"], "neq")
        elif exc:
            it = exc[0]["items"][0] if exc[0].get("type") == "all" else exc[0]
            it["op"] = FLIP_OP.get(it["op"], "neq")
    elif kind == "change_number":
        for node in inc:
            if isinstance(node.get("value"), (int, float)) and not isinstance(node.get("value"), bool):
                node["value"] = float(node["value"]) + 5.0
                return m
        if inc and "op" in inc[0]:
            inc[0]["op"] = FLIP_OP.get(inc[0]["op"], "neq")
    elif kind == "remove_cond":
        if inc:
            inc.pop(0)
        elif exc:
            exc.pop(0)
    elif kind == "or_to_and":
        if len(inc) >= 1 and "op" in inc[0]:
            first = inc.pop(0)
            inc.append({"type": "any", "items": [first]})
        elif exc:
            it = exc.pop(0)
            inc.append(it["items"][0] if it.get("type") == "all" else it)
    elif kind == "include_to_exclude":
        if inc and "op" in inc[0]:
            c = inc.pop(0)
            exc.append({"type": "all", "items": [c]})
        elif exc:
            it = exc.pop(0)
            inc.append(it["items"][0] if it.get("type") == "all" else it)
    return m


def main() -> int:
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    rows = conn.execute(
        "SELECT slug, rules_json FROM scheme_rules WHERE status='auto' AND rules_json IS NOT NULL ORDER BY slug LIMIT 60"
    ).fetchall()
    conn.close()

    kinds = ["flip_op", "change_number", "remove_cond", "or_to_and", "include_to_exclude"]
    caught = 0
    for i, (slug, rjson) in enumerate(rows):
        orig = json.loads(rjson)
        mut = _mutate_once(orig, kinds[i % len(kinds)])
        res = compare_rule_sets(orig, mut)
        if res["verdict"] != "ai_approved":
            caught += 1

    # Also test nssw with only the gender rule
    nssw_full = {
        "version": 1,
        "include": [
            {"var": "gender", "op": "eq", "value": "female", "strength": "strong"},
            {"var": "category", "op": "any_of", "value": ["OBC"], "strength": "strong"},
            {"var": "annual_family_income", "op": "lt", "value": 300000.0, "strength": "strong"},
        ],
        "exclude": [],
    }
    nssw_gender_only = {
        "version": 1,
        "include": [{"var": "gender", "op": "eq", "value": "female", "strength": "strong"}],
        "exclude": [],
    }
    nssw_res = compare_rule_sets(nssw_full, nssw_gender_only)
    nssw_ok = nssw_res["verdict"] != "ai_approved"

    print(json.dumps({
        "total_planted": len(rows),
        "caught": caught,
        "required": 57,
        "nssw_gender_only_verdict": nssw_res["verdict"],
        "passed": caught >= 57 and nssw_ok,
    }, indent=2))
    return 0 if (caught >= 57 and nssw_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
