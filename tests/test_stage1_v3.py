"""Offline unit tests covering Stage 1 v3 design and every mistake caught in review."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules.ai_compare_v3 import compare_v3
from src.rules.build_v3 import validate_v3
from src.rules.match import F, T, U, derive, scheme_eval


def test_age_guard_rejects_investment_and_residence_years():
    # dot-pli-scheme bug: "in less than 4 years" (investment tenure) is NOT age
    res = validate_v3(
        {
            "applicant_type": "individual",
            "requirements": [{"id": "r1", "text": "investment in less than 4 years", "kind": "condition"}],
            "common": [{"id": "c1", "req_id": "r1", "var": "age", "op": "lt", "value_text": "4",
                        "evidence": "Even if the entire committed investment is made by the Applicant in less than 4 years.", "confidence": "high"}],
            "tracks": [], "exclusions": [], "preferences": [], "open_items": [],
        },
        "PLI Scheme",
        "Even if the entire committed investment is made by the Applicant in less than 4 years.",
        "",
    )
    assert res["rules"]["common"] == []
    assert any(oi["reason"] == "not_person_age" for oi in res["open_items"])

    # Residence years is NOT age
    res2 = validate_v3(
        {
            "applicant_type": "individual",
            "requirements": [{"id": "r1", "text": "resident for 5 years", "kind": "condition"}],
            "common": [{"id": "c1", "req_id": "r1", "var": "age", "op": "gte", "value_text": "5",
                        "evidence": "Applicant must be a resident of the state for at least 5 years.", "confidence": "high"}],
            "tracks": [], "exclusions": [], "preferences": [], "open_items": [],
        },
        "State Grant",
        "Applicant must be a resident of the state for at least 5 years.",
        "",
    )
    assert res2["rules"]["common"] == []
    assert any(oi["reason"] == "not_person_age" for oi in res2["open_items"])


def test_govt_employee_exclusion_judged_by_meaning():
    # rf bug: "permanent position" without govt context MUST be rejected
    rf = validate_v3(
        {
            "applicant_type": "individual",
            "requirements": [{"id": "r1", "text": "permanent position", "kind": "condition"}],
            "common": [], "tracks": [],
            "exclusions": [{"id": "e1", "req_id": "r1", "var": "occupation", "op": "eq", "values": ["government_employee"],
                            "evidence": "Candidates who have accepted a permanent position at a host institute are excluded.", "confidence": "high"}],
            "preferences": [], "open_items": [],
        },
        "Research Fellowship", "",
        "Candidates who have accepted a permanent position at a host institute are excluded.",
    )
    assert rf["rules"]["exclusions"] == []
    assert any(oi["reason"] == "non_govt_employment" for oi in rf["open_items"])

    # mmlby valid case: "working in a government department" MUST be accepted
    mmlby = validate_v3(
        {
            "applicant_type": "individual",
            "requirements": [{"id": "r1", "text": "working in a government department", "kind": "condition"}],
            "common": [], "tracks": [],
            "exclusions": [{"id": "e1", "req_id": "r1", "var": "occupation", "op": "eq", "values": ["government_employee"],
                            "evidence": "Persons working in a government department are not eligible.", "confidence": "high"}],
            "preferences": [], "open_items": [],
        },
        "State Benefit", "",
        "Persons working in a government department are not eligible.",
    )
    assert len(mmlby["rules"]["exclusions"]) == 1


def test_tracks_matching_degree_vs_polytechnic_and_loan_tiers():
    # bsccs-style tracks: Polytechnic (Class 10, age <= 21) vs Degree (Class 12, age <= 25)
    rules = {
        "version": 3,
        "applicant_type": "individual",
        "common": [{"var": "is_student", "op": "is_true", "value": True, "strength": "strong"}],
        "tracks": [
            {"name": "Polytechnic", "conditions": [
                {"var": "highest_education_completed", "op": "gte", "value": "class_10", "strength": "strong"},
                {"var": "age", "op": "lte", "value": 21, "strength": "strong"},
            ]},
            {"name": "Degree", "conditions": [
                {"var": "highest_education_completed", "op": "gte", "value": "class_12", "strength": "strong"},
                {"var": "age", "op": "lte", "value": 25, "strength": "strong"},
            ]},
        ],
        "exclusions": [],
    }
    # Class 10, age 19 -> passes Polytechnic track!
    assert scheme_eval(rules, derive({"is_student": True, "highest_education_completed": "class_10", "age": 19}))["result"] == T
    # Class 12, age 24 -> passes Degree track!
    assert scheme_eval(rules, derive({"is_student": True, "highest_education_completed": "class_12", "age": 24}))["result"] == T
    # Class 12, age 28 -> fails both tracks!
    assert scheme_eval(rules, derive({"is_student": True, "highest_education_completed": "class_12", "age": 28}))["result"] == F

    # els-nmdfc-style loan tiers (₹3L or ₹8L)
    loan_rules = {
        "version": 3,
        "applicant_type": "individual",
        "common": [],
        "tracks": [
            {"name": "CL1", "conditions": [{"var": "annual_family_income", "op": "lte", "value": 300000, "strength": "strong"}]},
            {"name": "CL2", "conditions": [{"var": "annual_family_income", "op": "lte", "value": 800000, "strength": "strong"}]},
        ],
        "exclusions": [],
    }
    assert scheme_eval(loan_rules, derive({"annual_family_income": 600000}))["result"] == T
    assert scheme_eval(loan_rules, derive({"annual_family_income": 900000}))["result"] == F


def test_tby_or_group_healthy_65_passes():
    rules = {
        "version": 3,
        "applicant_type": "individual",
        "common": [{"type": "any", "items": [
            {"var": "age", "op": "gte", "value": 65, "strength": "strong"},
            {"var": "disability_percent", "op": "gte", "value": 40, "strength": "strong"},
        ]}],
        "tracks": [], "exclusions": [],
    }
    assert scheme_eval(rules, derive({"age": 65, "has_disability": False}))["result"] == T
    assert scheme_eval(rules, derive({"age": 30, "has_disability": False}))["result"] == F


def test_scheme_name_implies_sc_creates_open_item():
    res = validate_v3(
        {
            "applicant_type": "individual",
            "requirements": [{"id": "r1", "text": "age below 30", "kind": "condition"}],
            "common": [{"id": "c1", "req_id": "r1", "var": "age", "op": "lt", "value_text": "30",
                        "evidence": "Applicant must be below 30 years of age.", "confidence": "high"}],
            "tracks": [], "exclusions": [], "preferences": [], "open_items": [],
        },
        "Financial Assistance to SC Students",
        "Applicant must be below 30 years of age.", "",
    )
    assert any(oi["reason"] == "name_implies_missing_condition" for oi in res["open_items"])


def test_dropped_track_drops_all_tracks_and_empty_nonempty_fails():
    # Dropping one condition in Track 2 must drop ALL tracks
    res = validate_v3(
        {
            "applicant_type": "individual",
            "requirements": [],
            "common": [],
            "tracks": [
                {"name": "T1", "conditions": [{"id": "c1", "var": "age", "op": "lte", "value_text": "25", "evidence": "Age up to 25 years.", "confidence": "high"}]},
                {"name": "T2", "conditions": [{"id": "c2", "var": "age", "op": "lte", "value_text": "999", "evidence": "Age up to 25 years.", "confidence": "high"}]},
            ],
            "exclusions": [], "preferences": [], "open_items": [],
        },
        "Two Tracks", "Age up to 25 years.", "",
    )
    assert res["rules"]["tracks"] == []
    assert any(oi["reason"] == "partial_tracks_dropped" for oi in res["open_items"])

    # Non-empty text with 0 rules AND 0 open items -> failed!
    empty_res = validate_v3(
        {"applicant_type": "individual", "requirements": [], "common": [], "tracks": [], "exclusions": [], "preferences": [], "open_items": []},
        "Some Scheme", "Applicants must meet criteria.", "",
    )
    assert empty_res["status"] == "failed"


def test_compare_v3_and_organisation_only():
    org_a = {"status": "ok", "rules": {"version": 3, "applicant_type": "organisation", "common": [], "tracks": [], "exclusions": [], "preferences": []}, "open_items": []}
    assert compare_v3(org_a, org_a)["verdict"] == "ai_approved"

    # Disagreeing passes -> ai_partial, never ai_approved
    p_a = {"status": "ok", "rules": {"version": 3, "applicant_type": "individual", "common": [{"var": "gender", "op": "eq", "value": "female", "strength": "strong"}], "tracks": [], "exclusions": []}, "open_items": []}
    p_b = {"status": "ok", "rules": {"version": 3, "applicant_type": "individual", "common": [{"var": "gender", "op": "eq", "value": "female", "strength": "strong"}, {"var": "age", "op": "gte", "value": 18, "strength": "strong"}], "tracks": [], "exclusions": []}, "open_items": []}
    cmp = compare_v3(p_a, p_b)
    assert cmp["verdict"] == "ai_partial"
    assert any(oi["reason"] == "pass_disagreement" for oi in cmp["open_items"])


def test_direction_negation_with_intervening_words():
    from src.rules.util import direction_families, direction_of

    assert "UPPER" in direction_families(direction_of("Age must not be more than 25 years."))
    assert "LOWER" in direction_families(direction_of("Age should not be less than 18 years."))
    assert "UPPER" in direction_families(direction_of("Annual income shall not exceed ₹3 lakh."))
    assert "UPPER" in direction_families(direction_of("Applicant age is not to be above 30 years."))


def test_failed_common_age_does_not_drop_unrelated_tracks():
    res = validate_v3(
        {
            "applicant_type": "individual",
            "requirements": [],
            "common": [{"id": "c1", "var": "age", "op": "lte", "value_text": "5",
                        "evidence": "Resident for at least 5 years.", "confidence": "high"}],
            "tracks": [
                {"name": "CL1", "conditions": [{"id": "t1", "var": "annual_family_income", "op": "lte", "value_text": "3 lakh", "period": "per_year", "evidence": "CL1 up to 3 lakh.", "confidence": "high"}]},
                {"name": "CL2", "conditions": [{"id": "t2", "var": "annual_family_income", "op": "lte", "value_text": "8 lakh", "period": "per_year", "evidence": "CL2 up to 8 lakh.", "confidence": "high"}]},
            ],
            "exclusions": [], "preferences": [], "open_items": [],
        },
        "Loan Scheme",
        "Resident for at least 5 years. CL1 up to 3 lakh. CL2 up to 8 lakh.", "",
    )
    assert res["rules"]["common"] == []
    assert len(res["rules"]["tracks"]) == 2
    assert any(oi["reason"] == "not_person_age" for oi in res["open_items"])


def test_subject_family_member_and_non_blocking_reasons():
    from src.rules.build_v3 import is_non_blocking_open_item

    # Builder must drop subject="family_member" (except annual_family_income) safely to open_items
    res = validate_v3(
        {
            "applicant_type": "individual",
            "requirements": [{"id": "r1", "text": "Parent must be a farmer", "kind": "condition"}],
            "common": [
                {"id": "c1", "req_id": "r1", "subject": "family_member", "var": "occupation", "op": "eq", "values": ["farmer"],
                 "evidence": "The parent must be a farmer.", "confidence": "high"},
                {"id": "c2", "subject": "family_member", "var": "annual_family_income", "op": "lte", "value_text": "2 lakh", "period": "per_year",
                 "evidence": "Annual family income must not exceed 2 lakh.", "confidence": "high"},
            ],
            "tracks": [], "exclusions": [], "preferences": [], "open_items": [],
        },
        "Child Scholarship",
        "The parent must be a farmer. Annual family income must not exceed 2 lakh.", "",
    )
    # occupation on family_member MUST be dropped; annual_family_income MUST be kept
    assert [c["var"] for c in res["rules"]["common"]] == ["annual_family_income"]
    assert any(oi["reason"] == "subject_family_member" for oi in res["open_items"])

    # Defense-in-depth in matcher: family_member condition never evaluates against applicant
    ev = scheme_eval(
        {"version": 3, "applicant_type": "individual", "common": [{"var": "occupation", "op": "eq", "value": "farmer", "subject": "family_member", "strength": "strong"}], "tracks": [], "exclusions": []},
        derive({"occupation": "salaried"}),
    )
    assert ev["result"] == U

    # Non-blocking reasons check
    assert is_non_blocking_open_item("Resident of Kerala.", "state_residence") is True
    assert is_non_blocking_open_item("Attach caste certificate.", "document_requirement") is True
    assert is_non_blocking_open_item("Submit yearly report.", "conduct_rule") is True
    assert is_non_blocking_open_item("Must have diabetes.", "no_form_field") is False




def test_copilot_audit_fixes():
    from src.rules.match import resolve_status
    from src.rules.util import parse_amount

    # 1. resolve_status never returns not_eligible when blocking open items exist
    st, tags = resolve_status("auto", {"result": F}, [{"sentence": "Missing rule", "reason": "partial_or", "blocking": True}], mode="on")
    assert st == "possibly_eligible" and "open_items" in tags
    # Non-blocking open item does NOT prevent resolution
    st_nb, _ = resolve_status("verified", {"result": T}, [{"sentence": "Resident of Kerala", "reason": "state_residence", "blocking": False}], mode="on")
    assert st_nb == "eligible"

    # 2. compare_v3 downgrades strength to weak when passes disagree on strength
    pa = {"status": "ok", "rules": {"version": 3, "applicant_type": "individual", "common": [{"var": "age", "op": "gte", "value": 18, "strength": "strong"}], "tracks": [], "exclusions": []}, "open_items": []}
    pb = {"status": "ok", "rules": {"version": 3, "applicant_type": "individual", "common": [{"var": "age", "op": "gte", "value": 18, "strength": "weak"}], "tracks": [], "exclusions": []}, "open_items": []}
    cmp = compare_v3(pa, pb)
    assert cmp["rules"]["common"][0]["strength"] == "weak"
    assert cmp["verdict"] != "ai_approved"

    # 3. build_v3 rejects contradictory direction wording (both UPPER and LOWER)
    res_dir = validate_v3(
        {"applicant_type": "individual", "requirements": [], "common": [
            {"id": "c1", "var": "age", "op": "lte", "value_text": "30", "evidence": "Age above 18 and below 30 years.", "confidence": "high"}
        ], "tracks": [], "exclusions": [], "preferences": [], "open_items": []},
        "Test Scheme", "Age above 18 and below 30 years.", "",
    )
    assert res_dir["rules"]["common"] == []
    assert any(oi["reason"] == "ambiguous_direction" for oi in res_dir["open_items"])

    # 4. _eval_category preserves unknown EWS even when social_category is OBC
    ev = scheme_eval(
        {"version": 3, "applicant_type": "individual", "common": [{"var": "category", "op": "any_of", "value": ["EWS"], "strength": "strong"}], "tracks": [], "exclusions": []},
        derive({"social_category": "OBC", "ews": None}),
    )
    assert ev["result"] == U

    # 5. parse_amount rejects compound amounts safely
    assert parse_amount("₹1 lakh 50 thousand", "per_year") is None


def test_deterministic_v3_conservative_guards():
    from src.rules.deterministic_extract import extract_scheme_deterministic

    # 1. Organisation-only scheme -> no personal rules
    org = extract_scheme_deterministic({
        "name": "Grant for Cultural Organizations and Troupes",
        "target_beneficiaries": ["Organisation"],
        "eligibility": "Applicant must be a registered NGO. Members must be aged 18 to 60 years.",
        "exclusions": "",
    })
    assert org["rules"]["applicant_type"] == "organisation"
    assert org["rules"]["common"] == []
    assert org["rules"]["exclusions"] == []

    # 2. Non-age years (residence, investment tenure, entity existence) -> no age rule
    non_age = extract_scheme_deterministic({
        "name": "Startup Support Scheme",
        "target_beneficiaries": ["Individual"],
        "eligibility": (
            "Applicant must be a resident of the state for at least 5 years. "
            "Investment must be completed in less than 4 years. "
            "Startup age should be not more than 3 years from registration."
        ),
        "exclusions": "",
    })
    assert non_age["rules"]["common"] == []

    # 3. Multi-limit income & hostel/property amounts -> abstained
    multi_inc = extract_scheme_deterministic({
        "name": "Housing Subsidy",
        "target_beneficiaries": ["Individual"],
        "eligibility": (
            "Annual family income must not exceed Rs. 2 lakh for rural areas and Rs. 3 lakh for urban areas. "
            "Family income for Tier 1 is up to Rs. 5 lakh and Tier 2 is up to Rs. 3 lakh. "
            "Hostel living expenses of Rs. 1,00,000 per year should not exceed Rs. 1,20,000."
        ),
        "exclusions": "",
    })
    assert multi_inc["rules"]["common"] == []

    # 4. Family-member subject -> abstained
    fam = extract_scheme_deterministic({
        "name": "Deceased Worker Family Benefit",
        "target_beneficiaries": ["Family"],
        "eligibility": (
            "The parent must belong to SC category. "
            "The deceased worker must be aged 18 to 60 years. "
            "Applicant must be the daughter of a pensioner aged above 60."
        ),
        "exclusions": "",
    })
    assert fam["rules"]["common"] == []

    # 5. Unmapped categories (BC/MBC/DNC/SBC/EBC/Sahariya) -> abstained
    unmapped = extract_scheme_deterministic({
        "name": "Backward Class Aid",
        "target_beneficiaries": ["Individual"],
        "eligibility": (
            "The applicant must belong to BC, MBC or DNC category. "
            "The applicant must belong to the Sahariya community under the ST category. "
            "The applicant should belong to EBC or SBC category."
        ),
        "exclusions": "",
    })
    assert unmapped["rules"]["common"] == []

    # 6. Double negation and mixed OR -> abstained
    abstain_logic = extract_scheme_deterministic({
        "name": "Youth Aid",
        "target_beneficiaries": ["Individual"],
        "eligibility": (
            "The candidate must not be not working in any private or government job. "
            "Applicant must be aged 60 years and above or have 40% disability. "
            "Applicant must be a woman or belong to BPL family."
        ),
        "exclusions": "",
    })
    assert abstain_logic["rules"]["common"] == []

    # 7. Clean high-precision rules still extracted accurately
    clean = extract_scheme_deterministic({
        "name": "Clean Individual Scheme",
        "target_beneficiaries": ["Individual"],
        "eligibility": (
            "The applicant must be aged 21 to 35 years. "
            "Total annual family income must not exceed Rs. 3 lakh. "
            "The applicant must be a woman."
        ),
        "exclusions": "Government employees are not eligible.",
    })
    assert clean["rules"]["applicant_type"] == "individual"
    vars_common = {(c["var"], c["op"], c["value"]) for c in clean["rules"]["common"]}
    assert ("age", "gte", 21) in vars_common
    assert ("age", "lte", 35) in vars_common
    assert ("annual_family_income", "lte", 300000.0) in vars_common
    assert ("gender", "eq", "female") in vars_common
    excl_items = [
        item
        for g in clean["rules"]["exclusions"]
        for item in (g.get("items") if g.get("type") == "all" else [g])
    ]
    assert any(c.get("var") == "occupation" and c.get("value") == "government_employee" for c in excl_items)

    # 8. General precision fixes: multi-tier age, sub-year months, gte 0, B.Sc., negated SC, bare "government"
    multi_age = extract_scheme_deterministic({
        "name": "Multi Bracket Scholarship",
        "target_beneficiaries": ["Individual"],
        "eligibility": (
            "Class 1 and 2: age 6 to 8 years. "
            "Class 3 to 5: age 8 to 11 years. "
            "Graduate: age 18 to 25 years."
        ),
        "exclusions": "",
    })
    assert [c for c in multi_age["rules"]["common"] if c["var"] == "age"] == []
    assert any(oi["reason"] == "multi_tier_age" for oi in multi_age["open_items"])

    sub_year = extract_scheme_deterministic({
        "name": "Newborn Care",
        "target_beneficiaries": ["Individual"],
        "eligibility": "Newborns aged 0 to 6 months old are eligible.",
        "exclusions": "",
    })
    assert sub_year["rules"]["common"] == []

    zero_lower = extract_scheme_deterministic({
        "name": "Child Aid",
        "target_beneficiaries": ["Individual"],
        "eligibility": "A person in the age group between 0-18 years.",
        "exclusions": "",
    })
    assert [(c["var"], c["op"], c["value"]) for c in zero_lower["rules"]["common"]] == [("age", "lte", 18.0)]

    deg_abbrev = extract_scheme_deterministic({
        "name": "Degree Grant",
        "target_beneficiaries": ["Individual"],
        "eligibility": "Applicant must belong to the category of students studying B.A., B.Sc., B.Com.",
        "exclusions": "",
    })
    assert deg_abbrev["rules"]["common"] == []

    neg_cat = extract_scheme_deterministic({
        "name": "Special Aid",
        "target_beneficiaries": ["Individual"],
        "eligibility": "The applicant should not belong to any of the scheduled castes and tribes.",
        "exclusions": "",
    })
    assert neg_cat["rules"]["common"] == []

    bare_govt = extract_scheme_deterministic({
        "name": "Allowance Scheme",
        "target_beneficiaries": ["Individual"],
        "eligibility": "",
        "exclusions": "Beneficiaries of any other similar scheme of the Government shall not be eligible.",
    })
    assert bare_govt["rules"]["exclusions"] == []
