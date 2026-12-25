"""Regression tests for Conservative Mode on all 15+4 schemes from the third audit."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules_ml.conservative import extract_conservative_scheme

DB_PATH = PROJECT_ROOT / "scheme_db" / "data" / "schemes.db"

ZERO_HARD_RULE_SLUGS = [
    "dapjsss",
    "sas",
    "damcyscs",
    "agsg",
    "shrestha-m1-ssbcprs",
    "adc",
    "psmts",
    "gusgbl",
    "ssvy",
    "piaibft",
    "v-vhcs",
    "idsdco",
    "mta",
    "gspsg",
    "sgpbj",
    # 4 extra reviewed schemes
    "gfsdapomv",
    "srbp",
    "mkku",
    "ypidnabftcw",
]


def test_15_plus_4_reported_schemes_emit_no_wrong_hard_rules():
    conn = sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        for slug in ZERO_HARD_RULE_SLUGS:
            row = conn.execute(
                "SELECT slug, name, target_beneficiaries, eligibility, exclusions FROM myscheme_schemes WHERE slug=?",
                (slug,),
            ).fetchone()
            assert row is not None, f"Missing scheme in DB: {slug}"
            res = extract_conservative_scheme(dict(row))
            assert res["hard_rules"] == [], f"{slug} unexpectedly emitted hard rules: {res}"
    finally:
        conn.close()


def test_clean_full_sentence_hard_rules_accepted():
    # Clean standalone scheme with NO veto triggers
    res = extract_conservative_scheme({
        "slug": "clean_demo",
        "name": "Clean State Scheme",
        "target_beneficiaries": ["Individual"],
        "eligibility": (
            "The applicant must be aged between 18 and 40 years.\n"
            "The applicant must be a woman.\n"
            "The applicant must belong to the Scheduled Caste category.\n"
            "The annual family income must not exceed Rs. 2,50,000 per annum."
        ),
        "exclusions": "",
    })
    assert res["status"] == "hard_rules"
    sigs = {(r["var"], r["op"], str(r["value"])) for r in res["hard_rules"]}
    assert ("age", "gte", "18") in sigs
    assert ("age", "lte", "40") in sigs
    assert ("gender", "eq", "female") in sigs
    assert ("category", "any_of", "['SC']") in sigs
    assert ("annual_family_income", "lte", "250000") in sigs


def test_scheme_level_veto_blocks_all_hard_rules():
    # Same clean sentences + ONE exception/waiver/rural-urban/relative sentence -> ALL hard rules vetoed!
    for extra in (
        "Age is relaxed by 5 years for special categories.",
        "In case of incapacitated applicants, age limit is waived.",
        "Income limit is Rs. 1 lakh in rural areas and Rs. 1.2 lakh in urban areas.",
        "The parent of the student must be registered.",
        "Except government employees.",
    ):
        res = extract_conservative_scheme({
            "slug": "veto_demo",
            "name": "Demo",
            "target_beneficiaries": ["Individual"],
            "eligibility": f"The applicant must be aged between 18 and 40 years.\n{extra}",
            "exclusions": "",
        })
        assert res["hard_rules"] == [], f"Veto failed for: {extra} -> {res}"


def test_ml_hints_never_reject_and_personal_income_never_binds():
    res = extract_conservative_scheme({
        "slug": "personal_inc",
        "name": "Demo",
        "target_beneficiaries": ["Individual"],
        "eligibility": "The annual income of the applicant must not exceed Rs. 75,000 per annum.",
        "exclusions": "",
    })
    assert res["hard_rules"] == []


def test_gsis_icfsfpu_mixed_entity_has_no_age_hard_rule():
    conn = sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT slug, name, target_beneficiaries, eligibility, exclusions FROM myscheme_schemes WHERE slug='gsis-icfsfpu'"
        ).fetchone()
    finally:
        conn.close()
    res = extract_conservative_scheme(dict(row))
    assert not any(r["var"] == "age" for r in res["hard_rules"])


def test_matcher_conservative_preview_warnings_hints_and_blanks():
    import app.matcher as matcher

    orig_cons_mode = matcher._load_conservative_rules_mode
    orig_ml_mode = matcher._load_ml_rules_mode
    orig_get = matcher._get_cached_data
    try:
        rows, _, _, _ = orig_get(DB_PATH)
        base_a = dict(rows[0])
        base_a.update({"slug": "cons_a", "name": "Scheme A", "is_org_only": False, "is_central": True, "deduped_age_ranges": []})
        base_b = dict(rows[0])
        base_b.update({"slug": "cons_b", "name": "Scheme B", "is_org_only": False, "is_central": True, "deduped_age_ranges": []})

        matcher._load_ml_rules_mode = lambda: "off"
        matcher._load_conservative_rules_mode = lambda: "preview"

        # (1) ML hints ONLY -> NEVER change status, match_score, or rank!
        cons_no_hints = {}
        cons_with_hints = {
            "cons_a": {
                "status": "hints_only",
                "hard_rules": [],
                "hints": [{"attr": "gender", "sentence": "Women only", "prob": 0.99, "verified": False}],
            }
        }
        matcher._get_cached_data = lambda _p: ([base_a, base_b], {}, {}, cons_no_hints)
        r_plain = matcher.evaluate_myscheme_profile({"state": "Delhi", "age": 30, "gender": "male"})
        matcher._get_cached_data = lambda _p: ([base_a, base_b], {}, {}, cons_with_hints)
        r_hint = matcher.evaluate_myscheme_profile({"state": "Delhi", "age": 30, "gender": "male"})

        pa = {x["slug"]: (x["status"], x["match_score"], x["rank"]) for x in r_plain["possibly_eligible"]}
        hb = {x["slug"]: (x["status"], x["match_score"], x["rank"]) for x in r_hint["possibly_eligible"]}
        assert pa == hb
        hint_item = next(x for x in r_hint["possibly_eligible"] if x["slug"] == "cons_a")
        assert hint_item["unverified_hints"][0]["verified"] is False
        assert "may_not_match" not in (hint_item.get("rule_tags") or [])

        # (2) Missing profile field -> NEVER triggers a warning!
        cons_hard = {
            "cons_a": {
                "status": "hard_rules",
                "hard_rules": [
                    {"var": "gender", "op": "eq", "value": "female", "evidence": "The applicant must be a woman."},
                    {"var": "annual_family_income", "op": "lte", "value": 200000, "evidence": "Annual family income must not exceed Rs. 2,00,000."},
                    {"var": "category", "op": "any_of", "value": ["SC"], "evidence": "The applicant must belong to SC category."},
                ],
                "hints": [],
            }
        }
        matcher._get_cached_data = lambda _p: ([base_a], {}, {}, cons_hard)
        r_blank = matcher.evaluate_myscheme_profile({"state": "Delhi", "age": 30})
        blank_item = next(x for x in r_blank["possibly_eligible"] if x["slug"] == "cons_a")
        assert not blank_item.get("conservative_warnings")
        assert "may_not_match" not in (blank_item.get("rule_tags") or [])

        # (3) Violated conservative hard rule -> adds may_not_match warning + evidence sentence, NEVER hides scheme or ranks down!
        r_warn = matcher.evaluate_myscheme_profile({"state": "Delhi", "age": 30, "gender": "male", "annual_family_income": 500000})
        assert r_warn["not_eligible"] == []
        warn_item = next(x for x in r_warn["possibly_eligible"] if x["slug"] == "cons_a")
        assert "may_not_match" in warn_item["rule_tags"]
        evs = {w["evidence"] for w in warn_item["conservative_warnings"]}
        assert "The applicant must be a woman." in evs
        assert "Annual family income must not exceed Rs. 2,00,000." in evs
        # Category was blank -> must NOT appear in warnings!
        assert not any(w["var"] == "category" for w in warn_item["conservative_warnings"])
    finally:
        matcher._load_conservative_rules_mode = orig_cons_mode
        matcher._load_ml_rules_mode = orig_ml_mode
        matcher._get_cached_data = orig_get


def test_py_jbocwwb_and_sbstspddsy_emit_no_age_rule():
    """Schemes with multiple age conditions (pension/claim age or group-specific age) emit NO age hard rule."""
    conn = sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        for slug in ("py-jbocwwb", "sbstspddsy"):
            row = conn.execute(
                "SELECT slug, name, target_beneficiaries, eligibility, exclusions FROM myscheme_schemes WHERE slug=?",
                (slug,),
            ).fetchone()
            assert row is not None, f"Missing {slug}"
            res = extract_conservative_scheme(dict(row))
            assert not any(r["var"] == "age" for r in res["hard_rules"]), f"{slug} still emitted age rule: {res}"
    finally:
        conn.close()


def test_matcher_exact_age_and_income_boundaries():
    """Verify exact boundary behavior (min-1, min, max, max+1; limit-1, limit, limit+1) for lte and lt."""
    import app.matcher as matcher

    orig_cons_mode = matcher._load_conservative_rules_mode
    orig_ml_mode = matcher._load_ml_rules_mode
    orig_get = matcher._get_cached_data
    try:
        rows, _, _, _ = orig_get(DB_PATH)
        base = dict(rows[0])
        base.update({"slug": "bnd_1", "name": "Boundary Scheme", "is_org_only": False, "is_central": True, "deduped_age_ranges": []})
        matcher._load_ml_rules_mode = lambda: "off"
        matcher._load_conservative_rules_mode = lambda: "preview"

        cons_lte = {
            "bnd_1": {
                "status": "hard_rules",
                "hard_rules": [
                    {"var": "age", "op": "gte", "value": 18, "evidence": "Age 18 to 40 years."},
                    {"var": "age", "op": "lte", "value": 40, "evidence": "Age 18 to 40 years."},
                    {"var": "annual_family_income", "op": "lte", "value": 200000, "evidence": "Family income must not exceed Rs. 2,00,000."},
                ],
                "hints": [],
            }
        }
        matcher._get_cached_data = lambda _p: ([base], {}, {}, cons_lte)

        def _warned(prof):
            res = matcher.evaluate_myscheme_profile(prof)
            assert res["not_eligible"] == []
            item = res["possibly_eligible"][0]
            return bool(item.get("conservative_warnings"))

        # Age boundaries (18..40 inclusive)
        assert _warned({"state": "Delhi", "age": 17, "annual_family_income": 200000}) is True
        assert _warned({"state": "Delhi", "age": 18, "annual_family_income": 200000}) is False
        assert _warned({"state": "Delhi", "age": 40, "annual_family_income": 200000}) is False
        assert _warned({"state": "Delhi", "age": 41, "annual_family_income": 200000}) is True

        # Income lte boundaries (200000 inclusive)
        assert _warned({"state": "Delhi", "age": 25, "annual_family_income": 199999}) is False
        assert _warned({"state": "Delhi", "age": 25, "annual_family_income": 200000}) is False
        assert _warned({"state": "Delhi", "age": 25, "annual_family_income": 200001}) is True

        # Income strict lt boundaries (200000 exclusive)
        cons_lt = {
            "bnd_1": {
                "status": "hard_rules",
                "hard_rules": [
                    {"var": "annual_family_income", "op": "lt", "value": 200000, "evidence": "Family income must be below Rs. 2,00,000."},
                ],
                "hints": [],
            }
        }
        matcher._get_cached_data = lambda _p: ([base], {}, {}, cons_lt)
        assert _warned({"state": "Delhi", "age": 25, "annual_family_income": 199999}) is False
        assert _warned({"state": "Delhi", "age": 25, "annual_family_income": 200000}) is True
        assert _warned({"state": "Delhi", "age": 25, "annual_family_income": 200001}) is True
    finally:
        matcher._load_conservative_rules_mode = orig_cons_mode
        matcher._load_ml_rules_mode = orig_ml_mode
        matcher._get_cached_data = orig_get
