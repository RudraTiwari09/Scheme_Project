"""Stage 1.6-1.7: Code comparator for two independent v3 rule sets (different strong models)."""

from __future__ import annotations

import json
from typing import Any


from src.rules.build_v3 import is_non_blocking_open_item, is_noise_open_item
from src.rules.util import norm_text


def _canon_val(v: Any) -> Any:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(float(v), 4)
    if isinstance(v, list):
        return tuple(sorted(str(x) for x in v))
    return v


def _strict_key(node: dict[str, Any]) -> str | None:
    """Return direction-normalized key for numeric include/exclude conditions (F6)."""
    if node.get("type") in ("any", "all"):
        return None
    op = node.get("op")
    if op in ("lt", "lte"):
        fam = "UPPER"
    elif op in ("gt", "gte"):
        fam = "LOWER"
    else:
        return None
    return json.dumps(["num_dir", node["var"], fam, _canon_val(node.get("value"))], sort_keys=True)


def _looser_op(op_a: str, op_b: str) -> str:
    if op_a in ("lte", "gte"):
        return op_a
    if op_b in ("lte", "gte"):
        return op_b
    return op_a


def _canon_node(node: dict[str, Any]) -> str:
    if node.get("type") in ("any", "all"):
        inner = sorted(
            (x["var"], x["op"], _canon_val(x.get("value")))
            for x in (node.get("items") or [])
        )
        return json.dumps([node["type"], inner], sort_keys=True)
    return json.dumps(["cond", node["var"], node["op"], _canon_val(node.get("value"))], sort_keys=True)


def _canon_track(tr: dict[str, Any]) -> str:
    conds = sorted(_canon_node(n) for n in (tr.get("conditions") or []))
    return json.dumps(conds, sort_keys=True)


def compare_v3(
    res_a: dict[str, Any],
    res_b: dict[str, Any],
) -> dict[str, Any]:
    """Compare two validated v3 extraction results strictly in code.

    Verdict rules:
      - 'not_run' if either pass failed to execute (API error / invalid JSON).
      - 'ai_approved' ONLY if both passes agree on applicant_type, common, tracks, exclusions,
        there is >= 1 rule, NO weak rules, NO conflicts, and NO open items.
      - 'ai_partial' if valid rules exist with open items, weak rules, or conflicts.
      - 'ai_rejected' if no valid rules remain.
    """
    if res_a.get("status") == "not_run" or res_b.get("status") == "not_run":
        return {"verdict": "not_run", "reason": "one_or_both_passes_not_run", "rules": None, "open_items": []}
    if res_a.get("status") == "failed" or res_b.get("status") == "failed":
        return {"verdict": "ai_rejected", "reason": "validation_failed", "rules": None, "open_items": (res_a.get("open_items") or []) + (res_b.get("open_items") or [])}

    ra = res_a.get("rules") or {}
    rb = res_b.get("rules") or {}

    # Union & deduplicate open items from both passes by normalized sentence (F1, F2, F4)
    open_items: list[dict[str, Any]] = []
    seen_oi: set[str] = set()
    for oi in (*(res_a.get("open_items") or []), *(res_b.get("open_items") or [])):
        if isinstance(oi, dict):
            s = str(oi.get("sentence") or "").strip()
            r = str(oi.get("reason") or "open")
            always_keep = r in ("subject_mismatch", "subject_family_member", "non_govt_employment", "not_person_age", "name_implies_missing_condition", "partial_tracks_dropped", "partial_or_group", "partial_or", "partial_and_exclusion", "boundary_unresolved", "group_specific_limit")
            if not always_keep and is_noise_open_item(s):
                continue
            key = norm_text(s)
            if s and key and key not in seen_oi:
                seen_oi.add(key)
                blocking = oi.get("blocking") if "blocking" in oi else (not is_non_blocking_open_item(s, r))
                open_items.append({"sentence": s, "reason": r, "blocking": bool(blocking)})

    # Applicant type check
    if ra.get("applicant_type") != rb.get("applicant_type"):
        open_items.append({
            "sentence": f"applicant_type conflict: {ra.get('applicant_type')} vs {rb.get('applicant_type')}",
            "reason": "applicant_type_conflict",
            "blocking": True,
        })

    # Common (with F6: strictness disagreement keeps looser bound lte/gte as STRONG + logs boundary_unresolved)
    ca = {_canon_node(n): n for n in (ra.get("common") or [])}
    cb = {_canon_node(n): n for n in (rb.get("common") or [])}
    common_agreed = []
    strength_disagreements = 0
    for k in sorted(set(ca) & set(cb)):
        na, nb = dict(ca[k]), cb[k]
        # Audit fix: never let pass A's "strong" override pass B's "weak"
        if na.get("strength") != nb.get("strength"):
            na["strength"] = "weak"
            strength_disagreements += 1
        common_agreed.append(na)
    rem_a = {k: v for k, v in ca.items() if k not in cb}
    rem_b = {k: v for k, v in cb.items() if k not in ca}

    boundary_notes: list[str] = []
    matched_b_keys: set[str] = set()
    sk_b: dict[str, tuple[str, dict[str, Any]]] = {}
    for kb, nb in rem_b.items():
        sk = _strict_key(nb)
        if sk:
            sk_b[sk] = (kb, nb)

    still_only_a: list[str] = []
    for ka, na in rem_a.items():
        sk = _strict_key(na)
        if sk and sk in sk_b:
            kb, nb = sk_b[sk]
            matched_b_keys.add(kb)
            looser = dict(na)
            looser["op"] = _looser_op(na["op"], nb["op"])
            looser["strength"] = "strong"
            looser["boundary_unresolved"] = True
            common_agreed.append(looser)
            boundary_notes.append(f"{na['var']} {na['op']}/{nb['op']} {na.get('value')} -> kept {looser['op']}")
        else:
            still_only_a.append(ka)
    still_only_b = [kb for kb in rem_b if kb not in matched_b_keys]

    common_only = set(still_only_a) | set(still_only_b)
    for k in sorted(common_only):
        open_items.append({"sentence": f"Passes disagreed on common condition: {k}", "reason": "pass_disagreement", "blocking": True})

    # Tracks
    ta = {_canon_track(t): t for t in (ra.get("tracks") or [])}
    tb = {_canon_track(t): t for t in (rb.get("tracks") or [])}
    tracks_agreed = [ta[k] for k in sorted(set(ta) & set(tb))]
    tracks_only = set(ta) ^ set(tb)
    for k in sorted(tracks_only):
        open_items.append({"sentence": f"Passes disagreed on track: {k}", "reason": "track_disagreement", "blocking": True})

    # Exclusions
    ea = {_canon_node(n): n for n in (ra.get("exclusions") or [])}
    eb = {_canon_node(n): n for n in (rb.get("exclusions") or [])}
    excl_agreed = [ea[k] for k in sorted(set(ea) & set(eb))]
    excl_only = set(ea) ^ set(eb)
    for k in sorted(excl_only):
        open_items.append({"sentence": f"Passes disagreed on exclusion: {k}", "reason": "exclusion_disagreement", "blocking": True})

    # Weak rule check
    has_weak = False
    for node in common_agreed + excl_agreed:
        items = node.get("items") if node.get("type") in ("any", "all") else [node]
        if any(it.get("strength") == "weak" for it in (items or [])):
            has_weak = True
    for tr in tracks_agreed:
        for node in tr.get("conditions") or []:
            items = node.get("items") if node.get("type") in ("any", "all") else [node]
            if any(it.get("strength") == "weak" for it in (items or [])):
                has_weak = True

    merged = {
        "version": 3,
        "applicant_type": ra.get("applicant_type") if ra.get("applicant_type") == rb.get("applicant_type") else "both",
        "common": common_agreed,
        "tracks": tracks_agreed,
        "exclusions": excl_agreed,
        "preferences": sorted(set((ra.get("preferences") or []) + (rb.get("preferences") or []))),
        "boundary_unresolved": boundary_notes,
        "open_items": open_items,
    }
    blocking_open = [oi for oi in open_items if oi.get("blocking", True)]
    agreed_count = len(common_agreed) + len(tracks_agreed) + len(excl_agreed)
    if merged["applicant_type"] == "organisation" and not common_only and not excl_only and not blocking_open:
        return {"verdict": "ai_approved", "reason": "agreed_organisation_only", "rules": merged, "open_items": open_items}
    if agreed_count == 0:
        return {"verdict": "ai_rejected", "reason": "no_agreed_rules", "rules": merged, "open_items": open_items}
    if not blocking_open and not has_weak and not common_only and not tracks_only and not excl_only:
        return {"verdict": "ai_approved", "reason": "all_rules_agreed_no_blocking_open_items", "rules": merged, "open_items": open_items}
    return {
        "verdict": "ai_partial",
        "reason": f"agreed={agreed_count},disagreements={len(common_only)+len(tracks_only)+len(excl_only)},weak={has_weak},blocking_open={len(blocking_open)},non_blocking_open={len(open_items)-len(blocking_open)}",
        "rules": merged,
        "open_items": open_items,
    }
