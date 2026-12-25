"""Evaluate extracted rules against hand-labelled gold set (supports v3 common/tracks/exclusions + legacy)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sqlite3
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules.match import F, T, U, derive, scheme_eval  # noqa: E402

DB_PATH = PROJECT_ROOT / "scheme_db" / "data" / "schemes.db"
GOLD_DIR = PROJECT_ROOT / "gold"
EVAL_DIR = PROJECT_ROOT / "eval"
FROZEN_PATH = PROJECT_ROOT / "prompts" / "FROZEN.txt"


def _canon_val(v: Any) -> Any:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(float(v), 4)
    if isinstance(v, list):
        return tuple(sorted(str(x) for x in v))
    return v


def canon_cond(group: str, cond: dict[str, Any]) -> tuple[str, str, str, Any, str]:
    subj = str(cond.get("subject") or "applicant")
    return (group, cond["var"], cond["op"], _canon_val(cond.get("value")), subj)


def flatten_conditions(rules: dict[str, Any] | None) -> list[tuple[tuple, str]]:
    """Flatten both v3 (common/tracks/exclusions) and legacy (include/exclude) rules."""
    if not rules:
        return []
    out: list[tuple[tuple, str]] = []
    for node in (rules.get("common") or rules.get("include") or []):
        if node.get("type") == "any":
            for item in node.get("items") or []:
                out.append((canon_cond("include_or", item), item.get("strength", "strong")))
        elif "var" in node:
            out.append((canon_cond("include", node), node.get("strength", "strong")))
    for tr in (rules.get("tracks") or []):
        for node in (tr.get("conditions") or []):
            if node.get("type") == "any":
                for item in node.get("items") or []:
                    out.append((canon_cond("track_or", item), item.get("strength", "strong")))
            elif "var" in node:
                out.append((canon_cond("track", node), node.get("strength", "strong")))
    for g in (rules.get("exclusions") or rules.get("exclude") or []):
        items = g.get("items") if g.get("type") == "all" else [g]
        for item in items or []:
            if "var" in item:
                out.append((canon_cond("exclude", item), item.get("strength", "strong")))
    return out


def score_predictions(gold_rows: list[dict[str, Any]], preds_by_slug: dict[str, dict[str, Any]]) -> dict[str, Any]:
    tp = fp = fn = s_tp = s_fp = missing_preds = 0
    for g in gold_rows:
        slug = g["slug"]
        if slug not in preds_by_slug:
            missing_preds += 1
            continue
        gc = {c for c, _ in flatten_conditions(g.get("rules"))}
        pr = preds_by_slug[slug]
        p_rules = pr.get("rules") if "rules" in pr else (json.loads(pr["rules_json"]) if pr.get("rules_json") else None)
        pf = flatten_conditions(p_rules)
        pc = {c for c, _ in pf}
        tp += len(gc & pc)
        fp += len(pc - gc)
        fn += len(gc - pc)
        for c, st in pf:
            if st == "strong":
                if c in gc:
                    s_tp += 1
                else:
                    s_fp += 1

    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    prec_strong = s_tp / (s_tp + s_fp) if (s_tp + s_fp) else 0.0

    # End-to-end 300 seeded profiles (seed 123) covering all key variables
    rng = random.Random(123)
    profiles = [derive({
        "age": None if rng.random() < 0.15 else rng.randint(1, 90),
        "gender": None if rng.random() < 0.15 else rng.choice(["male", "female", "transgender"]),
        "social_category": None if rng.random() < 0.15 else rng.choice(["SC", "ST", "OBC", "General"]),
        "ews": None if rng.random() < 0.15 else rng.choice([True, False]),
        "annual_family_income": None if rng.random() < 0.15 else round(10 ** rng.uniform(4.301, 6.301)),
        "has_disability": None if rng.random() < 0.15 else rng.choice([True, False]),
        "disability_percent": None if rng.random() < 0.15 else rng.choice([0, rng.randint(40, 100)]),
        "bpl_status": None if rng.random() < 0.15 else rng.choice([True, False]),
        "area_type": None if rng.random() < 0.15 else rng.choice(["rural", "urban"]),
        "occupation": None if rng.random() < 0.15 else rng.choice(["farmer", "student", "government_employee", "construction_or_unorganised_worker", "unemployed", "other"]),
        "is_student": None if rng.random() < 0.15 else rng.choice([True, False]),
        "current_education_level": None if rng.random() < 0.15 else rng.choice(["class_1_8", "class_9_10", "class_11_12", "undergraduate", "postgraduate"]),
        "highest_education_completed": None if rng.random() < 0.15 else rng.choice(["class_10", "class_12", "graduate", "postgraduate"]),
        "land_hectares": None if rng.random() < 0.15 else round(rng.uniform(0, 10), 2),
    }) for _ in range(300)]

    fe = fi = total_pairs = agree = 0
    for g in gold_rows:
        slug = g["slug"]
        if slug not in preds_by_slug:
            continue
        gr = g.get("rules") or {"include": [], "exclude": []}
        pr = preds_by_slug[slug]
        p_rules = pr.get("rules") if "rules" in pr else (json.loads(pr["rules_json"]) if pr.get("rules_json") else None)
        for prof in profiles:
            gt = scheme_eval(gr, prof, apply_strength=False)["result"]
            pv = U if p_rules is None else scheme_eval(p_rules, prof, apply_strength=True)["result"]
            total_pairs += 1
            if gt == pv:
                agree += 1
            if gt == T and pv == F:
                fe += 1
            if gt == F and pv == T:
                fi += 1

    return {
        "tp": tp, "fp": fp, "fn": fn,
        "s_tp": s_tp, "s_fp": s_fp,
        "missing_preds": missing_preds,
        "precision": round(prec, 3),
        "recall": round(rec, 3),
        "precision_strong": round(prec_strong, 3),
        "false_exclusion_rate": round(fe / total_pairs if total_pairs else 0.0, 4),
        "false_inclusion_rate": round(fi / total_pairs if total_pairs else 0.0, 4),
        "agreement": round(agree / total_pairs if total_pairs else 0.0, 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    args = parser.parse_args()

    split_path = GOLD_DIR / "split_v3.json"
    if not split_path.exists():
        split_path = GOLD_DIR / "split.json"
    labels_path = GOLD_DIR / "labels.jsonl"
    if not labels_path.exists() or not split_path.exists():
        print("ERROR: gold labels or split file missing.")
        return 1

    if args.split == "test" and not FROZEN_PATH.exists():
        print("ERROR: prompts/FROZEN.txt missing.")
        return 1

    split_data = json.loads(split_path.read_text(encoding="utf-8"))
    target_slugs = set(split_data[args.split])
    gold_rows = [
        json.loads(ln) for ln in labels_path.read_text(encoding="utf-8").splitlines()
        if ln.strip() and json.loads(ln).get("slug") in target_slugs
    ]

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        preds = {r["slug"]: dict(r) for r in conn.execute("SELECT * FROM scheme_rules").fetchall()}
    finally:
        conn.close()

    metrics = score_predictions(gold_rows, preds)
    print(json.dumps({"split": args.split, **metrics}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
