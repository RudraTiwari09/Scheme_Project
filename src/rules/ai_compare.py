"""Deterministic code-based comparator & verdict engine for two independent rule sets (Steps 3-4)."""

from __future__ import annotations

import json
from typing import Any


def _canon_val(v: Any) -> Any:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(float(v), 4)
    if isinstance(v, list):
        return tuple(sorted(str(x) for x in v))
    return v


def _flatten(rules: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Flatten rule tree into canonical condition records carrying their grouping type."""
    if not rules:
        return []
    out: list[dict[str, Any]] = []
    for node in rules.get("include") or []:
        if node.get("type") == "any":
            for item in node.get("items") or []:
                out.append({
                    "group": "include",
                    "grouping": "or",
                    "var": item["var"],
                    "op": item["op"],
                    "value": _canon_val(item.get("value")),
                    "raw": dict(item),
                })
        else:
            out.append({
                "group": "include",
                "grouping": "and",
                "var": node["var"],
                "op": node["op"],
                "value": _canon_val(node.get("value")),
                "raw": dict(node),
            })
    for g in rules.get("exclude") or []:
        items = g.get("items") if g.get("type") == "all" else [g]
        g_type = "and_group" if len(items or []) > 1 else "singleton"
        for item in items or []:
            out.append({
                "group": "exclude",
                "grouping": g_type,
                "var": item["var"],
                "op": item["op"],
                "value": _canon_val(item.get("value")),
                "raw": dict(item),
            })
    return out


def _sig(c: dict[str, Any]) -> tuple:
    return (c["group"], c["grouping"], c["var"], c["op"], c["value"])


def compare_rule_sets(
    set_a: dict[str, Any] | None,
    set_b: dict[str, Any] | None,
    open_items_a: list[dict[str, Any]] | None = None,
    open_items_b: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compare two validated rule sets strictly in code.

    Returns:
      - verdict: 'ai_approved' | 'ai_partial' | 'ai_rejected'
      - merged_rules: rule tree containing agreed + weak (one-sided) conditions
      - open_items: union of open items + any detected conflicts
      - reason: short summary
    """
    flat_a = _flatten(set_a)
    flat_b = _flatten(set_b)
    map_a = {_sig(c): c for c in flat_a}
    map_b = {_sig(c): c for c in flat_b}

    agreed_keys = set(map_a.keys()) & set(map_b.keys())
    only_a = {k: v for k, v in map_a.items() if k not in agreed_keys}
    only_b = {k: v for k, v in map_b.items() if k not in agreed_keys}

    # Open items from both sides
    open_items: list[dict[str, str]] = []
    seen_oi: set[str] = set()
    for oi in (*(open_items_a or []), *(open_items_b or [])):
        if isinstance(oi, dict):
            s = str(oi.get("sentence") or "").strip()
            r = str(oi.get("reason") or "open")
            if s and f"{s}|{r}" not in seen_oi:
                seen_oi.add(f"{s}|{r}")
                open_items.append({"sentence": s, "reason": r})

    # Detect conflicts on same var (different op, value, group, or grouping)
    vars_only_a = {c["var"] for c in only_a.values()}
    vars_only_b = {c["var"] for c in only_b.values()}
    conflict_vars = vars_only_a & vars_only_b
    for cv in sorted(conflict_vars):
        open_items.append({"sentence": f"Conflicting rule on variable '{cv}'", "reason": "reviewer_conflict"})

    agreed_conds = [map_a[k] for k in sorted(agreed_keys, key=lambda x: str(x))]
    weak_conds: list[dict[str, Any]] = []
    for c in (*only_a.values(), *only_b.values()):
        if c["var"] in conflict_vars:
            continue
        wc = dict(c)
        wc["raw"] = dict(c["raw"])
        wc["raw"]["strength"] = "weak"
        weak_conds.append(wc)

    all_kept = agreed_conds + weak_conds

    # Rebuild merged rule tree
    inc_and: list[dict[str, Any]] = []
    inc_or: list[dict[str, Any]] = []
    exc_single: list[dict[str, Any]] = []
    exc_and: list[dict[str, Any]] = []
    for c in all_kept:
        if c["group"] == "include":
            if c["grouping"] == "or":
                inc_or.append(c["raw"])
            else:
                inc_and.append(c["raw"])
        else:
            if c["grouping"] == "and_group":
                exc_and.append(c["raw"])
            else:
                exc_single.append(c["raw"])

    include_tree: list[Any] = list(inc_and)
    if inc_or:
        include_tree.append({"type": "any", "items": inc_or})
    exclude_tree: list[dict[str, Any]] = [{"type": "all", "items": [x]} for x in exc_single]
    if exc_and:
        exclude_tree.append({"type": "all", "items": exc_and})

    merged = {
        "version": 1,
        "include": include_tree,
        "exclude": exclude_tree,
        "preferences": list((set_a or {}).get("preferences") or []),
    }

    blocking_open = any(oi.get("reason") != "document_requirement" for oi in open_items)
    if not all_kept:
        return {
            "verdict": "ai_rejected",
            "merged_rules": merged,
            "open_items": open_items,
            "reason": "no_valid_rules",
        }
    if not blocking_open and not weak_conds and not conflict_vars:
        return {
            "verdict": "ai_approved",
            "merged_rules": merged,
            "open_items": open_items,
            "reason": "all_rules_agreed_no_open_items",
        }
    return {
        "verdict": "ai_partial",
        "merged_rules": merged,
        "open_items": open_items,
        "reason": f"agreed={len(agreed_conds)},weak={len(weak_conds)},conflicts={len(conflict_vars)},open={len(open_items)}",
    }
