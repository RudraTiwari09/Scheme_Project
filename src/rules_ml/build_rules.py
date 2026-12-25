"""Symbolic verifier & SQLite builder for ml_scheme_rules (M7)."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any

import joblib
from scipy.sparse import hstack

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import re
from src.rules.util import norm_text  # noqa: E402
from src.rules_ml.binder import bind_clause_attribute  # noqa: E402
from src.rules_ml.guards import classify_non_blocking_reason, is_non_requirement_clause, strip_comparator_negations  # noqa: E402

_REAL_EXCL_RE = re.compile(
    r"\b(?:not\s+eligible|ineligible|disqualified|barred\s+from|excluded|not\s+entitled|"
    r"will\s+not\s+be\s+considered|not\s+applicable\s+to|cannot\s+apply|must\s+not\s+be\s+a|"
    r"should\s+not\s+be\s+a|shall\s+not\s+be\s+a|not\s+be\s+employed|not\s+hold\s+any)\b",
    re.I,
)
_ALT_ROUTE_RE = re.compile(
    r"\(\s*or\s*\)\s*$|\b(?:either\s+of\s+the\s+following|credit\s+line\s*[-–]?\s*[12]|category\s*\((?:i|ii|iii|iv)\)|route\s*[12])\b",
    re.I,
)
from src.rules_ml.labeling import ATTR_LABELS, label_clause_attributes, lf_exclude, lf_non_blocking  # noqa: E402
from src.rules_ml.splitter import split_clauses  # noqa: E402
from src.rules_ml.train import DEFAULT_DB_PATH, DEFAULT_THRESHOLDS, MODEL_PATH, THRESHOLDS_PATH, build_feature_text  # noqa: E402

CONFIG_PATH = PROJECT_ROOT / "scheme_db" / "config.json"


def ensure_ml_config_defaults() -> None:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else {}
    changed = False
    for k, v in (
        ("ml_rules_mode", "preview"),
        ("ml_gate_precision_strong", 0.90),
        ("ml_gate_false_exclusion", 0.02),
    ):
        if k not in cfg:
            cfg[k] = v
            changed = True
    if changed:
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


def _verify_symbolic_contradictions(common: list[dict[str, Any]], age_ranges_raw: Any) -> list[str]:
    """Return list of contradiction reasons (triggers status='needs_review')."""
    issues: list[str] = []
    # 1. Empty numeric interval on standalone includes
    num_bounds: dict[str, list[tuple[str, float]]] = {}
    eq_vals: dict[str, set[str]] = {}
    for c in common:
        var = c["var"]
        op = c["op"]
        val = c.get("value")
        if op in ("gte", "gt", "lte", "lt") and isinstance(val, (int, float)) and not isinstance(val, bool):
            num_bounds.setdefault(var, []).append((op, float(val)))
        elif op == "eq" and isinstance(val, str):
            eq_vals.setdefault(var, set()).add(val)

    for var, bounds in num_bounds.items():
        los = [(v, op == "gte") for op, v in bounds if op in ("gte", "gt")]
        his = [(v, op == "lte") for op, v in bounds if op in ("lte", "lt")]
        if los and his:
            max_lo, lo_inc = max(los, key=lambda x: (x[0], not x[1]))
            min_hi, hi_inc = min(his, key=lambda x: (x[0], x[1]))
            if max_lo > min_hi or (max_lo == min_hi and not (lo_inc and hi_inc)):
                issues.append(f"contradictory_interval:{var}")

    for var, vals in eq_vals.items():
        if len(vals) > 1:
            issues.append(f"contradictory_eq:{var}")

    # Alternative-route / multi-bound checks (send to needs_review until OR/tracks are represented)
    for var, bounds in num_bounds.items():
        hi_vals = {v for op, v in bounds if op in ("lte", "lt")}
        lo_vals = {v for op, v in bounds if op in ("gte", "gt")}
        if len(hi_vals) > 1 or len(lo_vals) > 1:
            issues.append(f"multiple_routes:{var}")

    # Overlapping category any_of and none_of
    cat_any: set[str] = set()
    cat_none: set[str] = set()
    for c in common:
        if c["var"] == "category":
            if c["op"] == "any_of":
                cat_any.update(c.get("value") or [])
            elif c["op"] == "none_of":
                cat_none.update(c.get("value") or [])
    if cat_any & cat_none:
        issues.append("contradictory_category")

    # Explicit (or) alternative-route markers in rule evidence
    for c in common:
        if _ALT_ROUTE_RE.search(c.get("evidence") or ""):
            issues.append("alternative_route_or")
            break

    # 2. Check against single global age_ranges entry if available
    if age_ranges_raw and "age" in num_bounds:
        try:
            ar = json.loads(age_ranges_raw) if isinstance(age_ranges_raw, str) else age_ranges_raw
        except Exception:
            ar = None
        if isinstance(ar, dict) and len(ar) == 1:
            spec = next(iter(ar.values()))
            if isinstance(spec, dict):
                ar_lo = spec.get("gte") if spec.get("gte") is not None else spec.get("gt")
                ar_hi = spec.get("lte") if spec.get("lte") is not None else spec.get("lt")
                for op, val in num_bounds["age"]:
                    if ar_hi is not None and op in ("gte", "gt") and val > float(ar_hi):
                        issues.append("contradicts_age_ranges")
                    if ar_lo is not None and op in ("lte", "lt") and val < float(ar_lo):
                        issues.append("contradicts_age_ranges")
    return issues


def assemble_scheme_rules(
    raw_conds: list[dict[str, Any]],
    raw_open_items: list[dict[str, Any]],
    *,
    has_text: bool,
    age_ranges_raw: Any = None,
) -> dict[str, Any]:
    """Deduplicate, reconcile (F3), split blocking/non-blocking (F4), and run symbolic checks."""
    seen: set[tuple] = set()
    common: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    ev_norms: list[str] = []

    for c in raw_conds:
        val = c.get("value")
        vkey = tuple(sorted(str(x) for x in val)) if isinstance(val, list) else val
        key = (c["group"], c["var"], c["op"], vkey)
        if key in seen:
            continue
        seen.add(key)
        ev_norms.append(norm_text(c.get("evidence", "")))
        if c["group"] == "exclude":
            exclusions.append(c)
        else:
            common.append(c)

    # F3 Reconcile: drop any open item whose normalised text is already covered by a kept rule's evidence
    reconciled_open: list[dict[str, Any]] = []
    seen_oi: set[tuple[str, str]] = set()
    for oi in raw_open_items:
        nt = norm_text(oi.get("sentence", ""))
        if not nt:
            continue
        reason = oi.get("reason") or "bespoke_condition"
        if reason in ("bespoke_condition", "low_confidence") and any(nt == ev or nt in ev for ev in ev_norms if ev):
            continue
        okey = (nt, reason)
        if okey in seen_oi:
            continue
        seen_oi.add(okey)
        reconciled_open.append({
            "sentence": oi["sentence"],
            "reason": reason,
            "blocking": bool(oi.get("blocking", True)),
        })

    contradictions = _verify_symbolic_contradictions(common, age_ranges_raw)
    # Also flag any include/exclude overlap on same var & value
    for ic in common:
        for ec in exclusions:
            if ic["var"] == ec["var"] and str(ic.get("value")) == str(ec.get("value")):
                contradictions.append(f"include_exclude_conflict:{ic['var']}")
                break
    # Also flag male+female gender routes
    g_vals = {c.get("value") for c in common if c["var"] == "gender" and c["op"] == "eq"}
    if "male" in g_vals and "female" in g_vals:
        contradictions.append("alternative_route_gender")

    contradictions = list(dict.fromkeys(contradictions))
    if contradictions:
        for iss in contradictions:
            reconciled_open.append({"sentence": iss, "reason": "symbolic_contradiction", "blocking": True})

    blocking_cnt = sum(1 for oi in reconciled_open if oi["blocking"])
    non_blocking_cnt = len(reconciled_open) - blocking_cnt

    if not has_text or (not common and not exclusions):
        status = "no_rules"
    elif contradictions:
        status = "needs_review"
    else:
        status = "auto"

    return {
        "rules": {"include": common, "exclude": exclusions},
        "open_items": reconciled_open,
        "status": status,
        "blocking_open_count": blocking_cnt,
        "non_blocking_open_count": non_blocking_cnt,
    }


def build_all_ml_rules(
    db_path: Path = DEFAULT_DB_PATH,
    model_path: Path = MODEL_PATH,
    thresholds_path: Path = THRESHOLDS_PATH,
) -> dict[str, Any]:
    ensure_ml_config_defaults()
    artifact = joblib.load(model_path)
    thresholds = json.loads(thresholds_path.read_text(encoding="utf-8")) if thresholds_path.exists() else DEFAULT_THRESHOLDS
    tau_attr_map = thresholds.get("attr") or {a: 0.90 for a in ATTR_LABELS}
    tau_excl = float(thresholds.get("exclude", 0.85))
    tau_nb = float(thresholds.get("non_blocking", 0.90))

    word_vec = artifact["word_vec"]
    char_vec = artifact["char_vec"]
    attr_models = artifact["attr_models"]
    attr_modes = artifact["attr_modes"]
    excl_clf = artifact["exclude_clf"]
    nb_clf = artifact["nonblock_clf"]
    model_ver = artifact.get("version", "ml_v0_phase_a")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS ml_scheme_rules (
                slug TEXT PRIMARY KEY,
                rules_json TEXT NOT NULL,
                open_items_json TEXT NOT NULL,
                status TEXT NOT NULL,
                blocking_open_count INTEGER NOT NULL,
                non_blocking_open_count INTEGER NOT NULL,
                model_version TEXT NOT NULL,
                extracted_at TEXT NOT NULL
            )"""
        )
        rows = conn.execute(
            "SELECT slug, name, target_beneficiaries, eligibility, exclusions, age_ranges FROM myscheme_schemes WHERE source='myscheme_api'"
        ).fetchall()

        _ORG_T = {"organisation", "organization", "government organisation", "institution", "ngo", "company", "society", "trust", "corporate", "enterprise", "msme"}
        _INDIV_T = {"individual", "family", "student", "farmer", "woman", "women", "senior citizen", "youth", "child"}

        # Batch-split all clauses for blazing-fast vectorized inference
        all_clauses: list[dict[str, Any]] = []
        scheme_slices: list[tuple[str, str, bool, bool, Any, int, int]] = []
        for r in rows:
            elig = r["eligibility"] or ""
            excl = r["exclusions"] or ""
            has_text = bool(elig.strip() or excl.strip())
            try:
                tb = json.loads(r["target_beneficiaries"]) if r["target_beneficiaries"] else []
            except Exception:
                tb = []
            tl = {str(t).strip().lower() for t in tb if t}
            is_org_only = bool(tl) and bool(tl & _ORG_T) and not bool(tl & _INDIV_T)
            start = len(all_clauses)
            cls = [] if is_org_only else split_clauses(elig, excl, slug=r["slug"])
            all_clauses.extend(cls)
            scheme_slices.append((r["slug"], r["name"] or "", has_text, is_org_only, r["age_ranges"], start, len(all_clauses)))

        w_txt, c_txt = build_feature_text(all_clauses)
        X = hstack([word_vec.transform(w_txt), char_vec.transform(c_txt)]).tocsr()

        # Vectorized predictions across ALL clauses in seconds
        excl_probs = excl_clf.predict_proba(X)[:, 1]
        nb_probs = nb_clf.predict_proba(X)[:, 1]
        attr_probs: dict[str, Any] = {}
        for a in ATTR_LABELS:
            if attr_modes.get(a) == "ml" and attr_models.get(a) is not None:
                attr_probs[a] = attr_models[a].predict_proba(X)[:, 1]
            else:
                attr_probs[a] = None

        now = datetime.now(timezone.utc).isoformat()
        status_counts: Counter[str] = Counter()
        total_rules = 0
        total_block = 0
        total_nonblock = 0
        db_records = []

        for slug, s_name, has_text, is_org_only, age_ranges_raw, st, en in scheme_slices:
            if is_org_only:
                status_counts["no_rules"] += 1
                db_records.append((
                    slug,
                    json.dumps({"include": [], "exclude": []}, ensure_ascii=False),
                    json.dumps([{"sentence": "Organisation / institutional scheme — no personal or land-based rules.", "reason": "organisation_only", "blocking": True}], ensure_ascii=False),
                    "no_rules",
                    1,
                    0,
                    model_ver,
                    now,
                ))
                continue

            raw_conds: list[dict[str, Any]] = []
            raw_open: list[dict[str, Any]] = []
            scheme_needs_review = False
            s_name_low = s_name.lower()
            is_women_scheme = bool(re.search(r"\b(?:women|woman|mahila|girl|girls|widow|widows|maternity|beti|stree|nari)\b", s_name_low))
            is_student_scheme = bool(re.search(r"\b(?:scholarship|fellowship|student|vidyarthi|shiksha|matric|merit)\b", s_name_low))

            # Detect scheme-level age relaxation / higher upper age limit so base caps never falsely reject reserved/PG groups!
            scheme_has_age_relax = any(
                re.search(r"\b(?:relaxation|relaxed|relaxable|special\s+category|postgraduate.*age\s+limit|maximum\s+age\s+limit\s+is\s+(?:30|35|40|45|50))\b", all_clauses[i]["clean_text"], re.I)
                for i in range(st, en)
            )
            scheme_has_or_list = any(all_clauses[i].get("in_or_list") for i in range(st, en))
            if scheme_has_or_list:
                scheme_needs_review = True

            for idx in range(st, en):
                cl = all_clauses[idx]
                txt = cl["clean_text"]

                # Rule assembly fix (3): preferences, relaxations, notes, stop-payment create NO requirements
                non_req_reason, non_req_blocking = is_non_requirement_clause(txt, cl.get("section_hint", "eligibility"))
                if non_req_reason is not None:
                    raw_open.append({"sentence": txt, "reason": non_req_reason, "blocking": non_req_blocking})
                    continue

                p_excl = float(excl_probs[idx])
                p_nb = float(nb_probs[idx])
                # Rule assembly fix (1): "not less/more than" / "not exceed" is an INCLUDE bound
                stripped_cmp = strip_comparator_negations(txt)
                if cl["section_hint"] in ("exclusion", "exception"):
                    pol = "exclude"
                elif _REAL_EXCL_RE.search(stripped_cmp):
                    pol = "exclude"
                else:
                    pol = "include"
                pol_prob = p_excl if pol == "exclude" else (1.0 - p_excl)

                al_lf = label_clause_attributes(cl)
                fired_any = False
                emitted_from_clause = 0
                clause_ois = 0
                # Rule (4): detect multi-attribute OR in one clause (e.g. "income ... OR BPL", "fisherman OR entrepreneur")
                hits_for_clause = []
                for a in ATTR_LABELS:
                    tau_a = float(tau_attr_map.get(a, 0.90))
                    if attr_probs[a] is not None:
                        p_a = float(attr_probs[a][idx])
                        if p_a < tau_a:
                            continue
                    else:
                        if al_lf[a] != 1:
                            continue
                        p_a = 0.95
                    hits_for_clause.append((a, p_a, tau_a))

                if len(hits_for_clause) >= 2 and re.search(r"\bor\b", txt, re.I):
                    raw_open.append({"sentence": txt, "reason": "or_alternative_route", "blocking": True})
                    scheme_needs_review = True
                    continue

                for a, p_a, tau_a in hits_for_clause:
                    fired_any = True
                    conds, ois = bind_clause_attribute(cl, a, pol, prob=p_a, tau_attr=tau_a, polarity_prob=pol_prob)
                    # Rule (3): never exclude women in a women's scheme or students in a student/scholarship scheme!
                    safe_conds = []
                    for c in conds:
                        if c["group"] == "exclude" and c["var"] == "gender" and c.get("value") == "female" and is_women_scheme:
                            raw_open.append({"sentence": txt, "reason": "contradicts_women_scheme", "blocking": True})
                            scheme_needs_review = True
                            continue
                        if c["group"] == "exclude" and c["var"] == "is_student" and is_student_scheme:
                            raw_open.append({"sentence": txt, "reason": "contradicts_student_scheme", "blocking": True})
                            scheme_needs_review = True
                            continue
                        safe_conds.append(c)
                    raw_conds.extend(safe_conds)
                    raw_open.extend(ois)
                    emitted_from_clause += len(safe_conds)
                    clause_ois += len(ois)
                    if any(oi.get("reason") in ("or_list_item", "conditional_or_or_route", "narrowed_group_exclusion", "death_or_disability_route", "subject_mismatch", "complex_conditional", "land_definition_or_ambiguous") for oi in ois):
                        scheme_needs_review = True

                # Rule (5): Every eligibility sentence must end up as a rule or an open item — NEVER silently dropped!
                if emitted_from_clause == 0 and clause_ois == 0:
                    nb_reason = classify_non_blocking_reason(txt)
                    if nb_reason is not None:
                        raw_open.append({"sentence": txt, "reason": nb_reason, "blocking": False})
                    elif p_nb >= tau_nb:
                        raw_open.append({"sentence": txt, "reason": "non_blocking_ml", "blocking": False})
                    else:
                        raw_open.append({"sentence": txt, "reason": "bespoke_condition", "blocking": True})

            assembled = assemble_scheme_rules(raw_conds, raw_open, has_text=has_text, age_ranges_raw=age_ranges_raw)
            if scheme_needs_review and assembled["status"] == "auto":
                assembled["status"] = "needs_review"
            if scheme_has_age_relax and any(c["var"] == "age" and c["op"] in ("lte", "lt") for c in assembled["rules"]["include"]):
                for c in assembled["rules"]["include"]:
                    if c["var"] == "age" and c["op"] in ("lte", "lt"):
                        c["strength"] = "weak"
                if assembled["status"] == "auto":
                    assembled["status"] = "needs_review"
                    assembled["open_items"].append({"sentence": "Scheme mentions higher/relaxed upper age limits for specific groups or courses.", "reason": "conditional_age_limit", "blocking": True})
                    assembled["blocking_open_count"] += 1
            status_counts[assembled["status"]] += 1
            total_rules += len(assembled["rules"]["include"]) + len(assembled["rules"]["exclude"])
            total_block += assembled["blocking_open_count"]
            total_nonblock += assembled["non_blocking_open_count"]

            db_records.append((
                slug,
                json.dumps(assembled["rules"], ensure_ascii=False),
                json.dumps(assembled["open_items"], ensure_ascii=False),
                assembled["status"],
                assembled["blocking_open_count"],
                assembled["non_blocking_open_count"],
                model_ver,
                now,
            ))

        conn.executemany(
            """INSERT OR REPLACE INTO ml_scheme_rules
               (slug, rules_json, open_items_json, status, blocking_open_count, non_blocking_open_count, model_version, extracted_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            db_records,
        )
        conn.commit()
    finally:
        conn.close()

    n_schemes = len(scheme_slices)
    return {
        "model_version": model_ver,
        "total_schemes": n_schemes,
        "status_counts": dict(status_counts),
        "avg_rules_per_scheme": round(total_rules / n_schemes, 2) if n_schemes else 0.0,
        "avg_blocking_open_per_scheme": round(total_block / n_schemes, 2) if n_schemes else 0.0,
        "avg_non_blocking_open_per_scheme": round(total_nonblock / n_schemes, 2) if n_schemes else 0.0,
    }


if __name__ == "__main__":
    print(json.dumps(build_all_ml_rules(), indent=2))
