"""5-profile before/after benchmark + p95 latency check for ML hybrid rules (M11)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import app.matcher as matcher  # noqa: E402

PROFILES = [
    ("65F farmer MP", {"state": "Madhya Pradesh", "age": 65, "gender": "female", "occupation": "farmer"}),
    ("20M student Bihar", {"state": "Bihar", "age": 20, "gender": "male", "occupation": "student", "student_status": True}),
    ("35M worker Delhi", {"state": "Delhi", "age": 35, "gender": "male", "occupation": "salaried"}),
    ("40F UP", {"state": "Uttar Pradesh", "age": 40, "gender": "female"}),
    ("28M Gen 12L MH", {"state": "Maharashtra", "age": 28, "gender": "male", "social_category": "General", "occupation": "salaried", "annual_family_income": 1200000}),
]


def run_benchmark() -> dict:
    # Warm cache once
    matcher.evaluate_myscheme_profile(PROFILES[0][1])

    orig_loader = matcher._load_ml_rules_mode
    rows = []
    latencies_ms = []
    try:
        for label, prof in PROFILES:
            matcher._load_ml_rules_mode = lambda: "off"
            before = matcher.evaluate_myscheme_profile(prof)
            b_cnt = before["meta"]["possibly_eligible_count"] + before["meta"]["likely_eligible_count"] + before["meta"]["eligible_count"]

            matcher._load_ml_rules_mode = orig_loader
            t0 = time.perf_counter()
            after = matcher.evaluate_myscheme_profile(prof)
            latencies_ms.append((time.perf_counter() - t0) * 1000)

            may_not = sum(1 for x in after["possibly_eligible"] if "may_not_match" in (x.get("rule_tags") or []))
            rows.append({
                "profile": label,
                "before_actionable": b_cnt,
                "after_eligible": after["meta"]["eligible_count"],
                "after_likely": after["meta"]["likely_eligible_count"],
                "after_possibly": after["meta"]["possibly_eligible_count"],
                "after_may_not_match": may_not,
                "after_not_eligible": after["meta"]["not_eligible_count"],
            })
    finally:
        matcher._load_ml_rules_mode = orig_loader

    lat_sorted = sorted(latencies_ms)
    p95 = round(lat_sorted[min(len(lat_sorted) - 1, int(0.95 * len(lat_sorted)))], 1)
    return {"profiles": rows, "p95_ms": p95}


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2))
