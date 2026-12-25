"""Validate extracted JSON conditions (C1-C8, group integrity, coverage, S1-S4) (A6)."""

from __future__ import annotations

import difflib
import json
from pathlib import Path
import re
from typing import Any

from src.rules.util import (
    accounted,
    direction_families,
    direction_of,
    is_relevant,
    norm_text,
    parse_age,
    parse_amount,
    parse_land,
    parse_percent,
    split_sentences,
)

VARIABLES_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "variables.json"

EXCL_MARKERS = re.compile(
    r"\b(not eligible|ineligible|excluded|not entitled|will not be considered|shall not be eligible)\b",
    re.I,
)
SOFT_MARKERS = re.compile(r"\b(preference|priority|preferably|encouraged|may be given)\b", re.I)
HARD_MARKERS = re.compile(r"\b(must|shall|should|only|required)\b", re.I)

DERIVED_DEFAULTS: dict[str, tuple[str, str, float]] = {
    "senior_citizen": ("age", "gte", 60.0),
    "marginal_farmer": ("land_hectares", "lt", 1.0),
    "small_marginal_farmer": ("land_hectares", "lte", 2.0),
}

SANITY_BOUNDS: dict[str, tuple[float, float]] = {
    "age": (0.0, 120.0),
    "annual_family_income": (0.0, 1e9),
    "annual_individual_income": (0.0, 1e9),
    "disability_percent": (0.0, 100.0),
    "land_hectares": (0.0, 10_000.0),
    "years_of_residence_in_state": (0.0, 120.0),
    "number_of_children": (0.0, 20.0),
}


def load_variables() -> tuple[dict[str, dict[str, Any]], dict[str, list[str]]]:
    data = json.loads(VARIABLES_PATH.read_text(encoding="utf-8"))
    vmap = {v["name"]: v for v in data["variables"]}
    return vmap, data["allowed_ops"]


def _evidence_in_source(evidence: str, elig_text: str, excl_text: str) -> bool:
    ne = norm_text(evidence)
    if not ne:
        return False
    combined = norm_text(f"{elig_text or ''}\n{excl_text or ''}")
    if ne in combined:
        return True
    sents = split_sentences(elig_text) + split_sentences(excl_text)
    for s in sents:
        ns = norm_text(s)
        if ns and difflib.SequenceMatcher(None, ne, ns).ratio() >= 0.92:
            return True
    return False


def _parse_numeric_for_var(var: str, value_text: Any, period: str, land_unit: str) -> float | None:
    if var in ("annual_family_income", "annual_individual_income"):
        return parse_amount(value_text, period if period != "none" else "per_year")
    if var == "land_hectares":
        return parse_land(value_text, land_unit if land_unit != "none" else "hectare")
    if var == "age":
        return parse_age(value_text)
    if var == "disability_percent":
        return parse_percent(value_text)
    if value_text is None:
        return None
    m = re.search(r"\d+(?:\.\d+)?", str(value_text).replace(",", ""))
    return float(m.group(0)) if m else None


def _nums_in_text(text: str) -> set[str]:
    return {m.replace(",", "") for m in re.findall(r"\d[\d,]*(?:\.\d+)?", str(text or ""))}


def _global_age_range_from_list(age_ranges_raw: Any) -> tuple[float | None, float | None] | None:
    if not age_ranges_raw:
        return None
    data = json.loads(age_ranges_raw) if isinstance(age_ranges_raw, str) else age_ranges_raw
    if not isinstance(data, dict) or not data:
        return None
    uniq = set()
    for spec in data.values():
        if isinstance(spec, dict):
            uniq.add((spec.get("gte"), spec.get("lte")))
    if len(uniq) != 1:
        return None
    lo, hi = next(iter(uniq))
    return (float(lo) if lo is not None else None, float(hi) if hi is not None else None)


def _check_contradictions(include_standalone: list[dict[str, Any]]) -> str | None:
    # Check numeric empty intervals
    by_var: dict[str, list[dict[str, Any]]] = {}
    for c in include_standalone:
        by_var.setdefault(c["var"], []).append(c)

    vmap, _ = load_variables()
    for var, conds in by_var.items():
        vtype = vmap[var]["type"]
        if vtype == "num":
            lo = -1e18
            hi = 1e18
            for c in conds:
                val = float(c["value"])
                op = c["op"]
                if op in ("gte", "gt", "eq"):
                    lo = max(lo, val)
                if op in ("lte", "lt", "eq"):
                    hi = min(hi, val)
            if lo > hi:
                return f"contradiction_numeric_{var}"
            # Strict bound equal
            has_gt = any(c["op"] == "gt" and float(c["value"]) == lo for c in conds)
            has_lt = any(c["op"] == "lt" and float(c["value"]) == hi for c in conds)
            if lo == hi and (has_gt or has_lt):
                return f"contradiction_strict_bound_{var}"
        elif vtype == "enum":
            eq_vals = {c["value"] for c in conds if c["op"] == "eq"}
            if len(eq_vals) > 1:
                return f"contradiction_eq_{var}"
            neq_vals = {c["value"] for c in conds if c["op"] == "neq"}
            if eq_vals & neq_vals:
                return f"contradiction_eq_neq_{var}"
        elif vtype == "set":
            any_sets = [set(c["value"]) for c in conds if c["op"] == "any_of"]
            none_union: set[str] = set()
            for c in conds:
                if c["op"] == "none_of":
                    none_union.update(c["value"])
            for aset in any_sets:
                if aset and not (aset - none_union):
                    return f"contradiction_set_{var}"
    return None


def validate_and_build(
    extracted: dict[str, Any] | None,
    eligibility_text: str,
    exclusions_text: str,
    age_ranges_raw: Any = None,
) -> dict[str, Any]:
    """Run C1-C8, group integrity, coverage, strength, and S1-S4 blockers.

    Returns dict with keys: status, rules, open_items, preferences, audit_events.
    """
    elig_s = (eligibility_text or "").strip()
    excl_s = (exclusions_text or "").strip()
    audit_events: list[dict[str, Any]] = []

    if not elig_s and not excl_s:
        return {
            "status": "no_rules",
            "rules": None,
            "open_items": [],
            "preferences": [],
            "audit_events": [{"event": "no_source_text"}],
        }

    if extracted is None or not isinstance(extracted, dict):
        return {
            "status": "failed",
            "rules": None,
            "open_items": [],
            "preferences": [],
            "audit_events": [{"event": "invalid_json"}],
        }

    vmap, allowed_ops = load_variables()
    raw_conds = extracted.get("conditions") or []
    preferences = [str(p).strip() for p in (extracted.get("preferences") or []) if str(p).strip()]
    open_items: list[dict[str, str]] = []
    for u in (extracted.get("unevaluable") or []):
        if isinstance(u, dict) and str(u.get("sentence") or "").strip():
            open_items.append({
                "sentence": str(u["sentence"]).strip(),
                "reason": str(u.get("reason") or "unevaluable"),
            })

    surviving: list[dict[str, Any]] = []
    failed_or_groups: set[str] = set()
    failed_and_groups: set[str] = set()

    for idx, rc in enumerate(raw_conds):
        if not isinstance(rc, dict):
            continue
        cid = str(rc.get("id") or f"c{idx+1}")
        group = rc.get("group") or "include"
        or_group = rc.get("or_group") or None
        and_group = rc.get("and_group") or None
        var = rc.get("var")
        op = rc.get("op")
        value_text = rc.get("value_text")
        period = rc.get("period") or "none"
        land_unit = rc.get("land_unit") or "none"
        values = rc.get("values")
        evidence = str(rc.get("evidence") or "").strip()
        ambiguous = bool(rc.get("ambiguous", False))
        derived_term = rc.get("derived_term") or None
        confidence = str(rc.get("confidence") or "medium").lower()

        def _drop(reason: str) -> None:
            open_items.append({"sentence": evidence or cid, "reason": reason})
            audit_events.append({"event": "condition_dropped", "id": cid, "var": var, "reason": reason})
            if or_group:
                failed_or_groups.add(or_group)
            if and_group:
                failed_and_groups.add(and_group)

        # C7 soft preference check
        if evidence and SOFT_MARKERS.search(evidence) and not HARD_MARKERS.search(evidence):
            preferences.append(evidence)
            audit_events.append({"event": "moved_to_preferences", "id": cid})
            continue

        # C1 schema check
        if group not in ("include", "exclude"):
            _drop("invalid_group")
            continue
        if var not in vmap:
            _drop("unknown_var")
            continue
        vspec = vmap[var]
        vtype = vspec["type"]
        if op not in allowed_ops.get(vtype, []):
            _drop("invalid_op")
            continue

        canon_value: Any = None
        if vtype == "num":
            if derived_term:
                if derived_term not in DERIVED_DEFAULTS:
                    _drop("unknown_derived_term")
                    continue
                d_var, d_op, d_val = DERIVED_DEFAULTS[derived_term]
                var, op, canon_value = d_var, d_op, d_val
            else:
                if period == "per_day":
                    _drop("income_period_unclear")
                    continue
                canon_value = _parse_numeric_for_var(var, value_text, period, land_unit)
                if canon_value is None:
                    _drop("unparseable_number")
                    continue
        elif vtype in ("enum", "ordinal"):
            allowed_vals = set(vspec["allowed_values"] or [])
            vlist = values if isinstance(values, list) else ([value_text] if value_text is not None else [])
            vlist = [str(x).strip() for x in vlist if x is not None and str(x).strip()]
            if not vlist or any(x not in allowed_vals for x in vlist):
                _drop("invalid_enum_value")
                continue
            canon_value = vlist[0] if op in ("eq", "neq", "gte", "lte") else sorted(set(vlist))
        elif vtype == "set":
            allowed_vals = set(vspec["allowed_values"] or [])
            vlist = values if isinstance(values, list) else ([value_text] if value_text is not None else [])
            vlist = sorted({str(x).strip() for x in vlist if x is not None and str(x).strip()})
            if not vlist or any(x not in allowed_vals for x in vlist):
                _drop("invalid_set_value")
                continue
            canon_value = vlist
        elif vtype == "bool":
            canon_value = True if op == "is_true" else False

        # C2 evidence check
        if not _evidence_in_source(evidence, elig_s, excl_s):
            _drop("evidence_not_found")
            continue

        # C3 numbers in value_text must occur in evidence (skip when derived_term set)
        if vtype == "num" and not derived_term and value_text is not None:
            v_nums = _nums_in_text(str(value_text))
            e_nums = _nums_in_text(evidence)
            if v_nums and not v_nums.issubset(e_nums):
                _drop("number_not_in_evidence")
                continue

        # C4 sanity bounds
        if vtype == "num" and var in SANITY_BOUNDS:
            lo_b, hi_b = SANITY_BOUNDS[var]
            if not (lo_b <= float(canon_value) <= hi_b):
                _drop("out_of_bounds")
                continue

        # C5 direction check for numeric conditions
        weakened_c5 = False
        if vtype == "num" and not derived_term:
            d_tags = direction_of(evidence)
            fams = direction_families(d_tags)
            if len(fams) == 1:
                fam = next(iter(fams))
                op_fam = "UPPER" if op in ("lt", "lte") else "LOWER" if op in ("gt", "gte") else None
                if op_fam and op_fam != fam:
                    _drop("direction_mismatch")
                    continue
                if op_fam == fam:
                    if fam == "UPPER":
                        if ("UPPER_STRICT" in d_tags and op == "lte") or ("UPPER_INCL" in d_tags and op == "lt"):
                            weakened_c5 = True
                    elif fam == "LOWER":
                        if ("LOWER_STRICT" in d_tags and op == "gte") or ("LOWER_INCL" in d_tags and op == "gt"):
                            weakened_c5 = True

        # C6 group mismatch
        if group == "include" and EXCL_MARKERS.search(evidence):
            _drop("group_mismatch")
            continue

        # C8 low confidence
        if confidence == "low":
            _drop("low_confidence")
            continue

        # Strength calculation
        is_derived_smf = derived_term in ("marginal_farmer", "small_marginal_farmer")
        is_strong = (
            confidence == "high"
            and not ambiguous
            and not weakened_c5
            and not is_derived_smf
            and (group == "exclude" or var != "occupation")
        )
        strength = "strong" if is_strong else "weak"

        surviving.append({
            "id": cid,
            "group": group,
            "or_group": or_group if group == "include" else None,
            "and_group": and_group if group == "exclude" else None,
            "var": var,
            "op": op,
            "value": canon_value,
            "evidence": evidence,
            "strength": strength,
        })

    # GROUP INTEGRITY: if any member of an or_group or and_group failed, drop ALL members
    final_conds: list[dict[str, Any]] = []
    seen_dedupe: set[str] = set()
    for c in surviving:
        if (c["or_group"] and c["or_group"] in failed_or_groups) or (
            c["and_group"] and c["and_group"] in failed_and_groups
        ):
            open_items.append({"sentence": c["evidence"], "reason": "partial_group"})
            audit_events.append({"event": "partial_group_drop", "id": c["id"]})
            continue
        sig = json.dumps([c["group"], c["or_group"], c["and_group"], c["var"], c["op"], c["value"]], sort_keys=True)
        if sig in seen_dedupe:
            continue
        seen_dedupe.add(sig)
        final_conds.append(c)

    # COVERAGE: every relevant sentence must be accounted for
    accounted_texts = (
        [c["evidence"] for c in final_conds]
        + preferences
        + [oi["sentence"] for oi in open_items]
    )
    for sent in split_sentences(elig_s) + split_sentences(excl_s):
        if is_relevant(sent) and not accounted(sent, accounted_texts):
            open_items.append({"sentence": sent, "reason": "not_accounted"})
            audit_events.append({"event": "not_accounted", "sentence": sent[:120]})

    # STRICT PARTIAL-SENTENCE COVERAGE: if a sentence produced a rule but still contains
    # uncovered qualifying requirements (e.g. "belonging to a Backward Class" with only gender rule),
    # add an open item so the scheme cannot be "Likely eligible".
    _QUAL_MARKERS: list[tuple[re.Pattern[str], set[str]]] = [
        (re.compile(r"\b(?:backward class|sebc|obc|scheduled caste|\bsc\b|scheduled tribe|\bst\b|\bews\b|minority)\b", re.I), {"category"}),
        (re.compile(r"\b(?:belonging to|registered\b|working\b|studying\b|enrolled\b|entrepreneur|experience\b|domicile|permanent resident)\b", re.I), set()),
        (re.compile(r"\b(?:bpl|below poverty line)\b", re.I), {"bpl_status"}),
        (re.compile(r"\b(?:widow|widowed|unmarried)\b", re.I), {"marital_status"}),
        (re.compile(r"\b(?:rural area|urban area)\b", re.I), {"area_type"}),
        (re.compile(r"\b(?:disabilit|disabled|divyang|\bpwd\b)\b", re.I), {"has_disability", "disability_percent"}),
        (re.compile(r"\b(?:income)\b", re.I), {"annual_family_income", "annual_individual_income"}),
    ]
    vars_by_ev: dict[str, set[str]] = {}
    for c in final_conds:
        vars_by_ev.setdefault(norm_text(c["evidence"]), set()).add(c["var"])
    already_open = {norm_text(oi["sentence"]) for oi in open_items}
    for c in final_conds:
        ev = c["evidence"]
        nev = norm_text(ev)
        if nev in already_open:
            continue
        covered_vars = vars_by_ev.get(nev, set())
        for pat, req_vars in _QUAL_MARKERS:
            if pat.search(ev):
                if not req_vars or not (covered_vars & req_vars):
                    open_items.append({"sentence": ev, "reason": "partial_sentence_coverage"})
                    audit_events.append({"event": "partial_sentence_coverage", "sentence": ev[:120]})
                    already_open.add(nev)
                    break

    # Build rule tree
    standalone_inc: list[dict[str, Any]] = []
    or_groups: dict[str, list[dict[str, Any]]] = {}
    and_excl_groups: dict[str, list[dict[str, Any]]] = {}
    singleton_excls: list[dict[str, Any]] = []

    def _strip(c: dict[str, Any]) -> dict[str, Any]:
        return {
            "var": c["var"],
            "op": c["op"],
            "value": c["value"],
            "evidence": c["evidence"],
            "strength": c["strength"],
        }

    for c in final_conds:
        if c["group"] == "include":
            if c["or_group"]:
                or_groups.setdefault(c["or_group"], []).append(_strip(c))
            else:
                standalone_inc.append(_strip(c))
        else:
            if c["and_group"]:
                and_excl_groups.setdefault(c["and_group"], []).append(_strip(c))
            else:
                singleton_excls.append(_strip(c))

    include_tree: list[Any] = list(standalone_inc)
    for members in or_groups.values():
        include_tree.append({"type": "any", "items": members})
    exclude_tree: list[dict[str, Any]] = [{"type": "all", "items": [c]} for c in singleton_excls]
    for members in and_excl_groups.values():
        exclude_tree.append({"type": "all", "items": members})

    rules_obj = {
        "version": 1,
        "include": include_tree,
        "exclude": exclude_tree,
        "preferences": preferences,
    }

    # S4: more than 25 conditions
    if len(final_conds) > 25:
        audit_events.append({"event": "blocker", "reason": "too_many_conditions"})
        return {
            "status": "needs_review",
            "rules": rules_obj,
            "open_items": open_items,
            "preferences": preferences,
            "audit_events": audit_events,
        }

    # S2: contradiction check among standalone include conditions
    contra = _check_contradictions(standalone_inc)
    if contra:
        audit_events.append({"event": "blocker", "reason": contra})
        return {
            "status": "needs_review",
            "rules": rules_obj,
            "open_items": open_items,
            "preferences": preferences,
            "audit_events": audit_events,
        }

    # S3: list age range cross-check (global identical range across groups)
    list_age = _global_age_range_from_list(age_ranges_raw)
    if list_age is not None:
        l_lo, l_hi = list_age
        ext_lo = [float(c["value"]) for c in standalone_inc if c["var"] == "age" and c["op"] in ("gte", "gt")]
        ext_hi = [float(c["value"]) for c in standalone_inc if c["var"] == "age" and c["op"] in ("lte", "lt")]
        conflict = False
        if ext_lo and l_lo is not None and max(ext_lo) != l_lo:
            conflict = True
        if ext_hi and l_hi is not None and min(ext_hi) != l_hi:
            conflict = True
        if conflict:
            audit_events.append({"event": "blocker", "reason": "list_age_conflict"})
            return {
                "status": "needs_review",
                "rules": rules_obj,
                "open_items": open_items,
                "preferences": preferences,
                "audit_events": audit_events,
            }

    status = "no_rules" if not final_conds else "auto"
    return {
        "status": status,
        "rules": rules_obj,
        "open_items": open_items,
        "preferences": preferences,
        "audit_events": audit_events,
    }
