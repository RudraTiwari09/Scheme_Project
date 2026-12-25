"""Pure deterministic 3-valued (T/F/U) rule matching engine with derive() (A7)."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import Any

T = "T"
F = "F"
U = "U"

VARIABLES_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "variables.json"
_VARS_DATA = json.loads(VARIABLES_PATH.read_text(encoding="utf-8"))
_ORDINAL_INDEX: dict[str, dict[str, int]] = {
    v["name"]: {val: idx for idx, val in enumerate(v["allowed_values"] or [])}
    for v in _VARS_DATA["variables"]
    if v["type"] == "ordinal"
}

_MISSING = (None, "", "prefer_not_to_say")


def and3(xs: list[str]) -> str:
    if not xs:
        return T
    if F in xs:
        return F
    if U in xs:
        return U
    return T


def or3(xs: list[str]) -> str:
    if not xs:
        return F
    if T in xs:
        return T
    if U in xs:
        return U
    return F


def not3(x: str) -> str:
    if x == T:
        return F
    if x == F:
        return T
    return U


def derive(raw_profile: dict[str, Any]) -> dict[str, Any]:
    """Normalize form field values and apply deterministic derivations."""
    p: dict[str, Any] = {}
    for k, v in raw_profile.items():
        if v in _MISSING or (isinstance(v, str) and v.strip() in _MISSING):
            p[k] = None
        else:
            p[k] = v

    # Map existing app form aliases cleanly
    alias_pairs = [
        ("disability", "has_disability"),
        ("is_bpl", "bpl_status"),
        ("residence_area", "area_type"),
        ("student_status", "is_student"),
    ]
    for src, dst in alias_pairs:
        if dst not in p and src in p:
            p[dst] = p[src]

    if p.get("has_disability") is False:
        p["disability_percent"] = 0
    if p.get("is_student") is None and p.get("occupation") == "student":
        p["is_student"] = True
    if p.get("is_student") is False:
        p["current_education_level"] = "NOT_STUDYING"
    if p.get("gender") == "male":
        p["is_pregnant_or_lactating"] = False
    return p


def _eval_category(op: str, targets: list[str], profile: dict[str, Any]) -> str:
    sc = profile.get("social_category")
    ews = profile.get("ews")
    minority = profile.get("minority")
    if minority is None and "minority_status" in profile:
        minority = profile.get("minority_status")

    known: set[str] = set()
    unknown: set[str] = set()

    if sc is not None:
        known.add(str(sc))
    else:
        unknown.update(["SC", "ST", "OBC", "General"])

    if ews is True:
        known.add("EWS")
    elif ews is None:
        # Preserve unknown EWS status independently of social_category (audit fix)
        unknown.add("EWS")

    if minority is True:
        known.add("Minority")
    elif minority is None:
        unknown.add("Minority")

    tset = set(targets)
    if known & tset:
        base = T
    elif not ((known | unknown) & tset):
        base = F
    else:
        base = U

    return not3(base) if op == "none_of" else base


def cond_eval(
    cond: dict[str, Any],
    profile: dict[str, Any],
    apply_strength: bool = True,
) -> tuple[str, dict[str, Any]]:
    """Evaluate one condition against a derived profile -> (T|F|U, detail)."""
    var = cond["var"]
    op = cond["op"]
    expected = cond.get("value")
    strength = cond.get("strength", "strong")

    # Never compare a family_member attribute against the applicant's own profile
    if str(cond.get("subject") or "applicant").lower() == "family_member" and var != "annual_family_income":
        return U, {"var": var, "op": op, "expected": expected, "reason": "subject_family_member", "evidence": cond.get("evidence", "")}

    if var == "category":
        res = _eval_category(op, list(expected or []), profile)
        detail = {"var": var, "op": op, "expected": expected, "evidence": cond.get("evidence", ""), "strength": strength}
    else:
        actual = profile.get(var)
        if actual is None:
            return U, {"var": var, "op": op, "expected": expected, "reason": "missing", "evidence": cond.get("evidence", "")}

        detail = {"var": var, "op": op, "expected": expected, "actual": actual, "evidence": cond.get("evidence", ""), "strength": strength}

        if var in _ORDINAL_INDEX:
            if actual == "NOT_STUDYING":
                res = T if op in ("neq", "not_in") else F
            else:
                oidx = _ORDINAL_INDEX[var]
                a_idx = oidx.get(actual)
                if a_idx is None:
                    res = U
                elif op == "eq":
                    res = T if actual == expected else F
                elif op == "in":
                    res = T if actual in expected else F
                elif op == "gte":
                    e_idx = oidx.get(expected)
                    res = (T if a_idx >= e_idx else F) if e_idx is not None else U
                elif op == "lte":
                    e_idx = oidx.get(expected)
                    res = (T if a_idx <= e_idx else F) if e_idx is not None else U
                else:
                    res = U
        elif op == "is_true":
            res = T if actual is True else F
        elif op == "is_false":
            res = T if actual is False else F
        elif op == "eq":
            res = T if actual == expected else F
        elif op == "neq":
            res = T if actual != expected else F
        elif op == "in":
            res = T if actual in expected else F
        elif op == "not_in":
            res = T if actual not in expected else F
        elif op == "gte":
            res = T if float(actual) >= float(expected) else F
        elif op == "lte":
            res = T if float(actual) <= float(expected) else F
        elif op == "gt":
            res = T if float(actual) > float(expected) else F
        elif op == "lt":
            res = T if float(actual) < float(expected) else F
        else:
            res = U

    if apply_strength and strength == "weak":
        if res == F:
            detail["reason"] = "weak_mismatch"
            return U, detail
    return res, detail


def scheme_eval(
    rules: dict[str, Any],
    profile: dict[str, Any],
    apply_strength: bool = True,
) -> dict[str, Any]:
    """Evaluate a rule tree -> {result: T|F|U, matched, failed, missing, weak, excluded}."""
    matched: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    missing: list[str] = []
    weak: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    # v3 format support: applicant_type + common AND (any track) AND NOT(exclusions)
    if rules.get("version") == 3 or "tracks" in rules or "common" in rules:
        if rules.get("applicant_type") == "organisation":
            return {"result": U, "matched": [], "failed": [], "missing": [], "weak": [], "excluded": [], "organisation_only": True}

        def _eval_nodes(nodes: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
            n_res: list[str] = []
            n_fail: list[dict[str, Any]] = []
            for node in nodes:
                if node.get("type") == "any":
                    sub_res: list[str] = []
                    for item in node.get("items") or []:
                        r, det = cond_eval(item, profile, apply_strength=apply_strength)
                        sub_res.append(r)
                        if r == T:
                            matched.append(det)
                        elif r == U:
                            if det.get("reason") == "missing":
                                missing.append(det["var"])
                            elif det.get("reason") == "weak_mismatch":
                                weak.append(det)
                    gr = or3(sub_res)
                    n_res.append(gr)
                    if gr == F:
                        n_fail.append({"type": "any", "items": node.get("items") or []})
                else:
                    r, det = cond_eval(node, profile, apply_strength=apply_strength)
                    n_res.append(r)
                    if r == T:
                        matched.append(det)
                    elif r == F:
                        n_fail.append(det)
                    else:
                        if det.get("reason") == "missing":
                            missing.append(det["var"])
                        elif det.get("reason") == "weak_mismatch":
                            weak.append(det)
            return and3(n_res), n_fail

        inc, c_fails = _eval_nodes(rules.get("common") or [])
        failed.extend(c_fails)

        tracks = rules.get("tracks") or []
        if tracks:
            t_results: list[str] = []
            for tr in tracks:
                tr_r, _ = _eval_nodes(tr.get("conditions") or [])
                t_results.append(tr_r)
            tracks_res = or3(t_results)
            if tracks_res == F:
                failed.append({"type": "tracks", "items": [t.get("name", "track") for t in tracks]})
            inc = and3([inc, tracks_res])

        exc_group_results: list[str] = []
        for g in rules.get("exclusions") or []:
            items = g.get("items") if g.get("type") == "all" else [g]
            g_res: list[str] = []
            g_dets: list[dict[str, Any]] = []
            for item in items or []:
                r, det = cond_eval(item, profile, apply_strength=False)
                if apply_strength and item.get("strength", "strong") == "weak" and r == T:
                    r = U
                    det["reason"] = "weak_exclusion"
                    weak.append(det)
                g_res.append(r)
                g_dets.append(det)
                if r == U and det.get("reason") == "missing":
                    missing.append(det["var"])
            gr = and3(g_res)
            exc_group_results.append(gr)
            if gr == T:
                excluded.extend(g_dets)
        exc = or3(exc_group_results)
        return {
            "result": and3([inc, not3(exc)]),
            "matched": matched,
            "failed": failed,
            "missing": sorted(set(missing)),
            "weak": weak,
            "excluded": excluded,
        }

    inc_results: list[str] = []
    for node in rules.get("include") or []:
        if node.get("type") == "any":
            sub_res: list[str] = []
            for item in node.get("items") or []:
                r, det = cond_eval(item, profile, apply_strength=apply_strength)
                sub_res.append(r)
                if r == T:
                    matched.append(det)
                elif r == U:
                    if det.get("reason") == "missing":
                        missing.append(det["var"])
                    elif det.get("reason") == "weak_mismatch":
                        weak.append(det)
            gr = or3(sub_res)
            inc_results.append(gr)
            if gr == F:
                failed.append({"type": "any", "items": node.get("items") or []})
        else:
            r, det = cond_eval(node, profile, apply_strength=apply_strength)
            inc_results.append(r)
            if r == T:
                matched.append(det)
            elif r == F:
                failed.append(det)
            else:
                if det.get("reason") == "missing":
                    missing.append(det["var"])
                elif det.get("reason") == "weak_mismatch":
                    weak.append(det)

    inc = and3(inc_results)

    exc_group_results: list[str] = []
    for g in rules.get("exclude") or []:
        items = g.get("items") if g.get("type") == "all" else [g]
        g_res: list[str] = []
        g_dets: list[dict[str, Any]] = []
        for item in items or []:
            r, det = cond_eval(item, profile, apply_strength=False)
            if apply_strength and item.get("strength", "strong") == "weak" and r == T:
                r = U
                det["reason"] = "weak_exclusion"
                weak.append(det)
            g_res.append(r)
            g_dets.append(det)
            if r == U and det.get("reason") == "missing":
                missing.append(det["var"])
        gr = and3(g_res)
        exc_group_results.append(gr)
        if gr == T:
            excluded.extend(g_dets)

    exc = or3(exc_group_results)
    res = and3([inc, not3(exc)])
    return {
        "result": res,
        "matched": matched,
        "failed": failed,
        "missing": sorted(set(missing)),
        "weak": weak,
        "excluded": excluded,
    }


_NON_BLOCKING_STATUS_REASONS = {
    "document_requirement",
    "conduct_rule",
    "operational_constraint",
    "application_deadline",
    "application_timeline",
    "registration_process",
    "course_list_reference",
    "state_residence",
    "state_residence_plain",
}


def resolve_status(
    rules_status: str | None,
    eval_out: dict[str, Any] | None,
    open_items: list[dict[str, Any]],
    mode: str = "preview",
) -> tuple[str, list[str]]:
    """Map rule status + T/F/U + open items + mode -> (ui_status, tags)."""
    if rules_status in (None, "pending", "no_rules", "needs_review", "failed", "rejected") or (
        rules_status == "auto" and mode == "off"
    ):
        return "fallback", []
    if not eval_out:
        return "fallback", []

    res = eval_out["result"]
    # Honor explicit blocking flag when present, else classify via _NON_BLOCKING_STATUS_REASONS
    has_open = any(
        bool(oi["blocking"]) if "blocking" in oi else (str(oi.get("reason") or "") not in _NON_BLOCKING_STATUS_REASONS)
        for oi in (open_items or [])
    )

    if res == F:
        # Audit fix: never return a decisive not_eligible when blocking open items remain
        if has_open:
            return "possibly_eligible", ["open_items", "may_not_match"]
        if rules_status == "auto" and mode == "preview":
            return "possibly_eligible", ["may_not_match"]
        return "not_eligible", []
    if res == T and has_open:
        return "possibly_eligible", ["open_items"]
    if res == T:
        return ("eligible", []) if rules_status == "verified" else ("likely_eligible", [])
    return "possibly_eligible", []


def compute_adaptive_prompts(possibly_items: list[dict[str, Any]], top_k: int = 3) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter()
    for item in possibly_items:
        for var in set(item.get("missing") or []):
            counts[var] += 1
    return [{"var": v, "count": c} for v, c in counts.most_common(top_k)]
