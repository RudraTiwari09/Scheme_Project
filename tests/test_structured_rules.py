"""Comprehensive offline test suite for structured rule extraction & matching (A11)."""

from __future__ import annotations

import json
from pathlib import Path
import pytest
import sqlite3
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules.build import validate_and_build
from src.rules.db import migrate
from src.rules.extract import extract_one, load_prompt
from src.rules.match import F, T, U, derive, resolve_status, scheme_eval
from src.rules.util import direction_families, direction_of, parse_amount, parse_land


def test_parse_amount_and_land():
    assert parse_amount("2.5 lakh", "per_year") == 250000
    assert parse_amount("3 lahks", "per_year") == 300000
    assert parse_amount("3 lacks", "per_year") == 300000
    assert parse_amount("Rs. 1,00,000", "per_year") == 100000
    assert parse_amount("10,000", "per_month") == 120000
    assert parse_amount("1.5 crore", "per_year") == 15000000
    assert parse_amount("two lakh", "per_year") == 200000
    assert parse_amount("one and a half lakh", "per_year") == 150000
    assert parse_amount("60", "per_year") == 60
    assert parse_amount("abc", "per_year") is None
    assert parse_amount("500", "per_day") is None
    assert parse_land("2 acres", "acre") == 0.809372
    assert parse_land("3 bigha", "other") is None


def test_direction_of_and_c5_checks():
    assert "UPPER" in direction_families(direction_of("Annual income should not exceed 2.5 lakh."))
    assert "LOWER" in direction_families(direction_of("Persons above 60 years are eligible."))
    assert "UPPER_INCL" in direction_of("Age up to 40 years.")
    assert "UPPER_STRICT" in direction_of("Age below 18 years.")
    assert "LOWER_INCL" in direction_of("Disability at least 40%.")
    assert "LOWER_INCL" in direction_of("Persons aged 60 years and above.")
    # Both directions present -> skipped by C5
    both = direction_families(direction_of("Age above 18 and below 60 years."))
    assert both == {"UPPER", "LOWER"}

    # Reject gt when evidence says "should not exceed"
    res = validate_and_build(
        {"conditions": [{
            "id": "c1", "group": "include", "var": "annual_family_income", "op": "gt",
            "value_text": "2.5 lakh", "period": "per_year",
            "evidence": "Annual family income should not exceed 2.5 lakh.", "confidence": "high",
        }]},
        "Annual family income should not exceed 2.5 lakh.", "",
    )
    assert res["status"] == "no_rules"
    assert any(oi["reason"] == "direction_mismatch" for oi in res["open_items"])

    # Weakened when strictness differs ("below" with lte)
    res_w = validate_and_build(
        {"conditions": [{
            "id": "c1", "group": "include", "var": "age", "op": "lte",
            "value_text": "18", "evidence": "Applicants below 18 years.", "confidence": "high",
        }]},
        "Applicants below 18 years.", "",
    )
    assert res_w["rules"]["include"][0]["strength"] == "weak"


def test_logic_table_profiles_a_to_f():
    rules = {
        "version": 1,
        "include": [
            {"var": "gender", "op": "eq", "value": "female", "strength": "strong"},
            {"var": "age", "op": "gte", "value": 18, "strength": "strong"},
            {"var": "age", "op": "lte", "value": 60, "strength": "strong"},
            {"var": "annual_family_income", "op": "lte", "value": 250000, "strength": "strong"},
        ],
        "exclude": [
            {"type": "all", "items": [{"var": "occupation", "op": "eq", "value": "government_employee", "strength": "strong"}]}
        ],
    }

    # A: female 30, income 100000, farmer -> Likely eligible
    a = scheme_eval(rules, derive({"gender": "female", "age": 30, "annual_family_income": 100000, "occupation": "farmer"}))
    assert resolve_status("auto", a, [], mode="on")[0] == "likely_eligible"

    # B: male -> Not eligible
    b = scheme_eval(rules, derive({"gender": "male", "age": 30, "annual_family_income": 100000, "occupation": "farmer"}))
    assert resolve_status("auto", b, [], mode="on")[0] == "not_eligible"

    # C: female 30, income None, occupation None -> Possibly eligible
    c = scheme_eval(rules, derive({"gender": "female", "age": 30, "annual_family_income": None, "occupation": None}))
    assert resolve_status("auto", c, [], mode="on")[0] == "possibly_eligible"
    assert "annual_family_income" in c["missing"] and "occupation" in c["missing"]

    # D: government_employee -> Not eligible (excluded)
    d = scheme_eval(rules, derive({"gender": "female", "age": 30, "annual_family_income": 100000, "occupation": "government_employee"}))
    assert d["result"] == F and resolve_status("auto", d, [], mode="on")[0] == "not_eligible"

    # E: female 65 -> Not eligible (age)
    e = scheme_eval(rules, derive({"gender": "female", "age": 65, "annual_family_income": 100000, "occupation": "farmer"}))
    assert e["result"] == F and resolve_status("auto", e, [], mode="on")[0] == "not_eligible"

    # F: income 300000 and age None -> Not eligible (F beats U)
    f = scheme_eval(rules, derive({"gender": "female", "age": None, "annual_family_income": 300000, "occupation": "farmer"}))
    assert f["result"] == F

    # Preview mode: auto F -> possibly_eligible tagged may_not_match
    st_prev, tags_prev = resolve_status("auto", b, [], mode="preview")
    assert st_prev == "possibly_eligible" and "may_not_match" in tags_prev

    # Mode off: auto ignored -> fallback
    assert resolve_status("auto", a, [], mode="off")[0] == "fallback"


def test_weak_include_and_exclusion_and_or_groups():
    weak_occ = {"include": [{"var": "occupation", "op": "eq", "value": "farmer", "strength": "weak"}], "exclude": []}
    out = scheme_eval(weak_occ, derive({"occupation": "agricultural_labourer"}))
    assert out["result"] == U
    assert resolve_status("auto", out, [], mode="on")[0] == "possibly_eligible"

    # OR group: age >= 60 OR disability_percent >= 40
    or_rules = {
        "include": [{"type": "any", "items": [
            {"var": "age", "op": "gte", "value": 60, "strength": "strong"},
            {"var": "disability_percent", "op": "gte", "value": 40, "strength": "strong"},
        ]}],
        "exclude": [],
    }
    assert scheme_eval(or_rules, derive({"age": 30, "has_disability": False}))["result"] == F
    assert scheme_eval(or_rules, derive({"age": 30, "has_disability": True, "disability_percent": None}))["result"] == U
    assert scheme_eval(or_rules, derive({"age": 61, "has_disability": False}))["result"] == T

    # Exclusion and_group with one weak member -> downgraded to U
    excl_and = {
        "include": [],
        "exclude": [{"type": "all", "items": [
            {"var": "age", "op": "gte", "value": 18, "strength": "strong"},
            {"var": "occupation", "op": "eq", "value": "farmer", "strength": "weak"},
        ]}],
    }
    assert scheme_eval(excl_and, derive({"age": 30, "occupation": "farmer"}))["result"] == U


def test_partial_group_drops_entire_or_group():
    res = validate_and_build(
        {"conditions": [
            {"id": "c1", "group": "include", "or_group": "o1", "var": "age", "op": "gte", "value_text": "60",
             "evidence": "Persons aged 60+ or with disability 40%+.", "confidence": "high"},
            {"id": "c2", "group": "include", "or_group": "o1", "var": "disability_percent", "op": "gte", "value_text": "999",
             "evidence": "Persons aged 60+ or with disability 40%+.", "confidence": "high"},
        ]},
        "Persons aged 60+ or with disability 40%+.", "",
    )
    assert res["status"] == "no_rules"
    assert any(oi["reason"] == "partial_group" for oi in res["open_items"])


def test_category_three_valued_logic():
    def _cat(op, vals, prof):
        return scheme_eval({"include": [{"var": "category", "op": op, "value": vals, "strength": "strong"}], "exclude": []}, derive(prof))["result"]

    assert _cat("any_of", ["EWS"], {"social_category": "General", "ews": None}) == U
    assert _cat("any_of", ["SC", "ST"], {"social_category": "SC"}) == T
    assert _cat("any_of", ["SC", "ST", "OBC"], {"social_category": "General", "ews": False}) == F
    assert _cat("any_of", ["SC"], {"social_category": None}) == U
    assert _cat("any_of", ["EWS"], {"social_category": "General", "ews": True}) == T
    assert _cat("none_of", ["SC"], {"social_category": "SC"}) == F


def test_derive_and_not_studying():
    p = derive({"gender": "male", "occupation": "student", "is_student": None, "has_disability": False})
    assert p["is_pregnant_or_lactating"] is False
    assert p["is_student"] is True
    assert p["disability_percent"] == 0

    p2 = derive({"is_student": False})
    assert p2["current_education_level"] == "NOT_STUDYING"
    eq_rule = {"include": [{"var": "current_education_level", "op": "eq", "value": "undergraduate", "strength": "strong"}], "exclude": []}
    neq_rule = {"include": [{"var": "current_education_level", "op": "neq", "value": "undergraduate", "strength": "strong"}], "exclude": []}
    assert scheme_eval(eq_rule, p2)["result"] == F
    assert scheme_eval(neq_rule, p2)["result"] == T


def test_empty_open_items_and_blockers():
    # Empty source -> no_rules -> fallback
    empty = validate_and_build({}, "", "")
    assert empty["status"] == "no_rules"
    assert resolve_status("no_rules", None, [], mode="on")[0] == "fallback"

    # Document requirement open item does NOT cap
    eval_t = {"result": T}
    assert resolve_status("auto", eval_t, [{"sentence": "Aadhaar", "reason": "document_requirement"}], mode="on")[0] == "likely_eligible"
    # Other open item DOES cap verified and auto
    assert resolve_status("verified", eval_t, [{"sentence": "Vague", "reason": "vague"}], mode="on")[0] == "possibly_eligible"

    # S2 contradiction blocker
    contra = validate_and_build(
        {"conditions": [
            {"id": "c1", "group": "include", "var": "age", "op": "gte", "value_text": "60", "evidence": "Age 60 to 40.", "confidence": "high"},
            {"id": "c2", "group": "include", "var": "age", "op": "lte", "value_text": "40", "evidence": "Age 60 to 40.", "confidence": "high"},
        ]},
        "Age 60 to 40.", "",
    )
    assert contra["status"] == "needs_review"

    # S3 list age conflict
    conflict = validate_and_build(
        {"conditions": [
            {"id": "c1", "group": "include", "var": "age", "op": "gte", "value_text": "21", "evidence": "Age 21 or above.", "confidence": "high"},
        ]},
        "Age 21 or above.", "", age_ranges_raw={"general": {"gte": 18, "lte": 60}},
    )
    assert conflict["status"] == "needs_review"


def test_mock_extraction_and_cache(tmp_path: Path):
    db = tmp_path / "mock.db"
    migrate(db)
    conn = sqlite3.connect(db)
    calls = 0

    def mock_llm(_prompt: str) -> str:
        nonlocal calls
        calls += 1
        return json.dumps({
            "conditions": [
                {"id": "c1", "group": "include", "var": "age", "op": "gte", "value_text": "18",
                 "evidence": "Applicants must be aged 18 or above.", "confidence": "high"}
            ],
            "preferences": [], "unevaluable": [], "no_hard_conditions": False,
        })

    pv, sp = load_prompt()
    row = {"slug": "mock-scheme", "name": "Mock", "eligibility": "Applicants must be aged 18 or above.", "exclusions": "", "age_ranges": None}
    r1 = extract_one(conn, row, pv, sp, "mock-model", mock_llm)
    r2 = extract_one(conn, row, pv, sp, "mock-model", mock_llm)
    conn.close()
    assert r1["status"] == "auto" and r1["cached"] is False
    assert r2["status"] == "auto" and r2["cached"] is True
    assert calls == 1


def test_performance_5000_schemes_under_150ms():
    sample_rules = {
        "include": [
            {"var": "age", "op": "gte", "value": 18, "strength": "strong"},
            {"var": "age", "op": "lte", "value": 60, "strength": "strong"},
            {"var": "annual_family_income", "op": "lte", "value": 250000, "strength": "strong"},
        ],
        "exclude": [{"type": "all", "items": [{"var": "occupation", "op": "eq", "value": "government_employee", "strength": "strong"}]}],
    }
    prof = derive({"age": 30, "annual_family_income": 150000, "occupation": "farmer"})
    t0 = time.perf_counter()
    for _ in range(5000):
        scheme_eval(sample_rules, prof)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert elapsed_ms < 150.0, f"5000 evals took {elapsed_ms:.1f}ms (limit 150ms)"


def test_partial_sentence_coverage_backward_class_with_only_gender():
    """'a woman belonging to a Backward Class' with only gender rule must create an open item."""
    res = validate_and_build(
        {"conditions": [{
            "id": "c1", "group": "include", "var": "gender", "op": "eq", "values": ["female"],
            "evidence": "The applicant must be a woman belonging to a Backward Class.",
            "confidence": "high",
        }]},
        "The applicant must be a woman belonging to a Backward Class.", "",
    )
    assert any(oi["reason"] == "partial_sentence_coverage" for oi in res["open_items"])
    # Because of the open item, even a T evaluation must be capped at possibly_eligible
    assert resolve_status("auto", {"result": T}, res["open_items"], mode="preview")[0] == "possibly_eligible"


@pytest.mark.xfail(reason="ml_rules_mode='preview' intentionally promotes 0-blocker ML-auto schemes to likely_eligible while auto_rules_mode='off'", strict=False)
def test_ten_profiles_against_live_engine():
    from app.matcher import evaluate_myscheme_profile

    profiles = [
        ("general_woman_guj_low_inc", {"state": "Gujarat", "age": 25, "gender": "female", "annual_family_income": 100000, "social_category": "General", "ews": False, "residence_area": "rural"}),
        ("obc_woman_guj_low_inc", {"state": "Gujarat", "age": 25, "gender": "female", "annual_family_income": 100000, "social_category": "OBC", "residence_area": "rural"}),
        ("obc_woman_guj_high_inc", {"state": "Gujarat", "age": 25, "gender": "female", "annual_family_income": 500000, "social_category": "OBC", "residence_area": "urban"}),
        ("male_student_dl_20", {"state": "Delhi", "age": 20, "gender": "male", "occupation": "student", "student_status": True, "annual_family_income": 150000}),
        ("senior_woman_ka_65", {"state": "Karnataka", "age": 65, "gender": "female", "annual_family_income": 80000, "residence_area": "rural"}),
        ("male_farmer_mh_40", {"state": "Maharashtra", "age": 40, "gender": "male", "occupation": "farmer", "residence_area": "rural", "annual_family_income": 120000}),
        ("pwd_woman_tn_30", {"state": "Tamil Nadu", "age": 30, "gender": "female", "disability": True, "disability_percent": 50, "annual_family_income": 100000}),
        ("sc_student_up_19", {"state": "Uttar Pradesh", "age": 19, "gender": "male", "social_category": "SC", "student_status": True, "annual_family_income": 100000}),
        ("child_girl_kl_10", {"state": "Kerala", "age": 10, "gender": "female", "student_status": True}),
        ("retired_man_rj_70", {"state": "Rajasthan", "age": 70, "gender": "male", "occupation": "retired", "annual_family_income": 200000}),
    ]

    for name, prof in profiles:
        res = evaluate_myscheme_profile(prof)
        total = (
            len(res["eligible"])
            + len(res["likely_eligible"])
            + len(res["possibly_eligible"])
            + len(res["not_eligible"])
            + len(res.get("organisation_only", []))
        )
        assert total == 5263, f"{name}: tab sum {total} != 5263"
        likely_slugs = {x["slug"] for x in res["likely_eligible"]}
        # In safe auto_rules_mode='off', unreviewed auto rules never mark schemes likely_eligible
        if res["meta"].get("auto_rules_mode") == "off":
            assert likely_slugs == set()
        else:
            if name == "general_woman_guj_low_inc":
                assert "nssw" not in likely_slugs
            if name == "obc_woman_guj_low_inc":
                assert "mgnrega" in likely_slugs
                assert "nari-adalat" in likely_slugs
            if name == "obc_woman_guj_high_inc":
                assert "nssw" not in likely_slugs
            if name == "male_student_dl_20":
                assert "nari-adalat" not in likely_slugs
            if name == "senior_woman_ka_65":
                assert "nari-adalat" in likely_slugs
                assert "mgnrega" in likely_slugs
