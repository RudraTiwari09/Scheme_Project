"""Offline tests for ML + deterministic hybrid eligibility extraction (M10)."""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import app.matcher as matcher
from src.rules_ml.binder import bind_clause_attribute
from src.rules_ml.build_rules import assemble_scheme_rules
from src.rules_ml.guards import classify_non_blocking_reason, strip_comparator_negations
from src.rules_ml.labeling import label_clause_attributes, lf_exclude
from src.rules_ml.splitter import split_clauses


def _bind_all(text: str, section_hint: str = "eligibility"):
    cl = {"clean_text": text, "section_hint": section_hint}
    al = label_clause_attributes(cl)
    pol = "exclude" if lf_exclude(cl) == 1 else "include"
    conds, ois = [], []
    for a, v in al.items():
        if v == 1:
            c, o = bind_clause_attribute(cl, a, pol, prob=0.95, tau_attr=0.90, polarity_prob=0.95)
            conds.extend(c)
            ois.extend(o)
    return conds, ois


def test_splitter_cleaning_and_exception_split():
    cls = split_clauses(
        "Applicant&#39;s [income](https://example.com) must not exceed Rs. 2.5 lakh per annum. "
        "All citizens are eligible except government employees in central departments.",
        "",
        slug="demo",
    )
    joined = " | ".join(c["clean_text"] for c in cls)
    assert "&#39;" not in joined
    assert "https://" not in joined
    assert "Rs. 2.5 lakh" in joined
    assert any(c["section_hint"] == "exception" and "except government employees" in c["clean_text"].lower() for c in cls)


def test_binder_t1_to_t15():
    # T1
    c1, _ = _bind_all("The applicant must be a woman aged between 18 and 60 years belonging to SC or ST category.")
    s1 = {(c["var"], c["op"], str(c["value"]), c["strength"]) for c in c1}
    assert ("gender", "eq", "female", "strong") in s1
    assert ("age", "gte", "18", "strong") in s1
    assert ("age", "lte", "60", "strong") in s1
    assert ("category", "any_of", "['SC', 'ST']", "strong") in s1

    # T2
    c2, _ = _bind_all("Annual family income should not exceed Rs. 2.5 lakh.")
    assert len(c2) == 1 and c2[0]["group"] == "include" and c2[0]["op"] == "lte" and c2[0]["value"] == 250000 and c2[0]["strength"] == "strong"

    # T3 (benefit guard)
    c3, _ = _bind_all("Financial assistance of Rs. 2,00,000 will be provided to beneficiaries.")
    assert not any(c["var"] == "annual_family_income" for c in c3)

    # T4 (govt employee exclusion)
    c4, _ = _bind_all("Applicant should not be a government employee.")
    assert any(c["group"] == "exclude" and c["var"] == "occupation" and "government_employee" in c["value"] and c["strength"] == "strong" for c in c4)

    # T5 (include occupation ALWAYS weak)
    c5, _ = _bind_all("The applicant must be a construction worker.")
    assert any(c["group"] == "include" and c["var"] == "occupation" and "construction_or_unorganised_worker" in c["value"] and c["strength"] == "weak" for c in c5)

    # T6 (dependent subject blocks age/gender)
    c6, o6 = bind_clause_attribute({"clean_text": "Girl child must be below 10 years of age.", "section_hint": "eligibility"}, "age", "include")
    assert c6 == [] and any(o["reason"] == "subject_mismatch" and o["blocking"] for o in o6)
    c6g, o6g = bind_clause_attribute({"clean_text": "Girl child must be below 10 years of age.", "section_hint": "eligibility"}, "gender", "include")
    assert c6g == [] and any(o["reason"] == "subject_mismatch" and o["blocking"] for o in o6g)

    # T7 (parents' annual income ALLOWED)
    c7, _ = _bind_all("Parents' annual income must be below Rs. 1,00,000.")
    assert any(c["var"] == "annual_family_income" and c["op"] == "lt" and c["value"] == 100000 for c in c7)

    # T8 (complex conditional relaxation)
    c8, o8 = _bind_all("Age should be 18 to 40 years (relaxed up to 45 years for SC/ST candidates).")
    assert not any(c["var"] == "age" for c in c8)
    assert any(o["reason"] == "complex_conditional" and o["blocking"] for o in o8)

    # T9 (universal non-restrictive)
    c9, _ = _bind_all("Open to all categories irrespective of gender or caste.")
    assert c9 == []

    # T10 (monthly income * 12)
    c10, _ = _bind_all("Monthly family income up to Rs. 10,000.")
    assert any(c["var"] == "annual_family_income" and c["op"] == "lte" and c["value"] == 120000 for c in c10)

    # T11 (no period & < 1L -> income_period_ambiguous)
    c11, o11 = _bind_all("Income below Rs. 15,000.")
    assert c11 == [] and any(o["reason"] == "income_period_ambiguous" and o["blocking"] for o in o11)

    # T12 (plain state residence -> non-blocking)
    assert classify_non_blocking_reason("Applicant must be a permanent resident of Madhya Pradesh.") == "plain_state_residence"

    # T13 (continuing condition -> weak)
    c13, _ = _bind_all("Should remain unmarried until age 18.")
    assert c13 and all(c["strength"] == "weak" for c in c13)

    # T14 (disability + 40%)
    c14, _ = _bind_all("Person with benchmark disability of 40% or more.")
    assert any(c["var"] == "has_disability" and c["value"] is True for c in c14)
    assert any(c["var"] == "disability_percent" and c["op"] == "gte" and c["value"] == 40 for c in c14)

    # T15 (years of experience NOT age)
    c15, _ = _bind_all("Applicant must have at least 5 years of experience in handloom weaving.")
    assert not any(c["var"] == "age" for c in c15)


def test_verifier_contradiction_and_reconciliation():
    res = assemble_scheme_rules(
        [
            {"group": "include", "var": "age", "op": "gte", "value": 60, "evidence": "Age 60+", "strength": "strong"},
            {"group": "include", "var": "age", "op": "lte", "value": 30, "evidence": "Age up to 30", "strength": "strong"},
        ],
        [
            {"sentence": "Age 60+", "reason": "bespoke_condition", "blocking": True},
        ],
        has_text=True,
    )
    assert res["status"] == "needs_review"
    assert any(oi["reason"] == "symbolic_contradiction" for oi in res["open_items"])
    # Reconciled duplicate open item dropped
    assert not any(oi["sentence"] == "Age 60+" for oi in res["open_items"])


def test_matcher_preview_nonblocking_and_latency(caplog):
    from src.rules.match import derive, resolve_status, scheme_eval

    # Non-blocking allows likely_eligible; blocking caps at possibly_eligible
    ev_t = scheme_eval({"include": [{"var": "age", "op": "gte", "value": 18, "strength": "strong"}], "exclude": []}, derive({"age": 25}))
    st_nb, _ = resolve_status("auto", ev_t, [{"sentence": "Resident of MP", "reason": "plain_state_residence", "blocking": False}], mode="preview")
    assert st_nb == "likely_eligible"
    st_b, _ = resolve_status("auto", ev_t, [{"sentence": "Custom clause", "reason": "bespoke_condition", "blocking": True}], mode="preview")
    assert st_b == "possibly_eligible"

    # Preview mode turns F into possibly_eligible (may_not_match)
    ev_f = scheme_eval({"include": [{"var": "age", "op": "gte", "value": 60, "strength": "strong"}], "exclude": []}, derive({"age": 25}))
    st_prev, tags = resolve_status("auto", ev_f, [], mode="preview")
    assert st_prev == "possibly_eligible" and "may_not_match" in tags

    # Warm cache + measure latency over full 5,263 schemes (target p95 < 150 ms)
    prof = {"state": "Madhya Pradesh", "age": 65, "gender": "female", "occupation": "farmer"}
    matcher.evaluate_myscheme_profile(prof)
    times = []
    caplog.clear()
    with caplog.at_level(logging.INFO):
        for _ in range(10):
            t0 = time.perf_counter()
            matcher.evaluate_myscheme_profile(prof)
            times.append((time.perf_counter() - t0) * 1000)
    assert "Madhya Pradesh" not in " ".join(r.getMessage() for r in caplog.records)
    times.sort()
    p95 = times[int(0.95 * (len(times) - 1))]
    assert p95 < 150, f"Latency p95 too slow: {p95:.1f} ms"


def test_rule_assembly_regressions_from_50_scheme_audit():
    from src.rules_ml.build_rules import _REAL_EXCL_RE
    from src.rules_ml.guards import is_non_requirement_clause

    # 1. wpup & bsccs: "not less/more than" is an INCLUDE bound (never EXCLUDE)
    for txt in (
        "The age of the applicant should not be less than 18 years.",
        "The applicant must be a resident of Bihar and must not be more than 25 years of age on the date of application",
    ):
        assert not _REAL_EXCL_RE.search(strip_comparator_negations(txt)), f"False excl match on: {txt}"

    # 2. aipbo-faascdmf: "Fishermen Co-operative Society" must NOT bind fisherman
    c_aipbo, _ = bind_clause_attribute(
        {"clean_text": "The applicant should not be employed in Government/ Government Undertakings/Fishermen Co-operative Society.", "section_hint": "eligibility"},
        "occupation", "exclude",
    )
    assert all("fisherman" not in (c.get("value") or []) for c in c_aipbo)

    # 3. sys: "students are excluded" -> exclude is_student is_true (NOT is_false!)
    c_sys, _ = bind_clause_attribute(
        {"clean_text": "Students are not eligible under this scheme.", "section_hint": "exclusion"},
        "is_student", "exclude",
    )
    assert len(c_sys) == 1 and c_sys[0]["op"] == "is_true" and c_sys[0]["value"] is True

    # 4. uyegp / icar-srf-pgs / marry / jbmpvy / vls-nmdfc non-requirements
    assert is_non_requirement_clause("for Special category (SC/ ST/MBC/ BC): maximum of 45 years of age.")[0] == "relaxation"
    assert is_non_requirement_clause("For SC/ST and Physically Handicapped candidates, the minimum percentage of marks will be relaxed by 5 percent")[0] == "relaxation"
    assert is_non_requirement_clause("NOTE 1: Reservation of various categories such as SC/ST/OBC and PH etc. will be given.")[0] == "note_or_example"
    assert is_non_requirement_clause("Preference shall be given to women artisans and occupational clusters.")[0] == "preference"
    assert is_non_requirement_clause("The applicant should not be a beneficiary of any other similar artisan financing scheme at the time of application.")[0] == "other_scheme_exclusion"
    assert is_non_requirement_clause("In the event of any student remaining absent for more than 15 days, the benefits shall be stopped.")[0] == "stop_payment_or_continuation"

    # 5. srspy & sys: class numbers and payment periods NEVER become ages
    c_srspy, _ = bind_clause_attribute(
        {"clean_text": "Class 1 and 2: Maximum age 6 to 8 years", "section_hint": "eligibility"},
        "age", "include",
    )
    assert c_srspy == []
    c_sys_dur, _ = bind_clause_attribute(
        {"clean_text": "Financial assistance will be paid for a payment period of 3 years.", "section_hint": "eligibility"},
        "age", "include",
    )
    assert c_sys_dur == []

    # 6. hpsjmmssgs: studying in Class 5 -> current_education_level (NOT highest_education_completed!)
    c_hp, _ = bind_clause_attribute(
        {"clean_text": "The applicant must be studying in Class 5.", "section_hint": "eligibility"},
        "education", "include",
    )
    assert len(c_hp) == 1 and c_hp[0]["var"] == "current_education_level" and c_hp[0]["value"] == "class_1_8"

    # 7. ira-wrflsncs & gimdap: heir/bride/groom trigger dependent-subject guard
    c_heir, o_heir = bind_clause_attribute(
        {"clean_text": "The legal heir of the deceased fisherman may apply.", "section_hint": "eligibility"},
        "occupation", "include",
    )
    assert c_heir == [] and any(o["reason"] == "subject_mismatch" for o in o_heir)
    c_bride, o_bride = bind_clause_attribute(
        {"clean_text": "The bride must be above 18 years of age.", "section_hint": "eligibility"},
        "age", "include",
    )
    assert c_bride == [] and any(o["reason"] == "subject_mismatch" for o in o_bride)

    # 8. mtdy & vls-nmdfc & ssspy alternative routes / contradictions -> needs_review
    res_mtdy = assemble_scheme_rules(
        [
            {"group": "include", "var": "gender", "op": "eq", "value": "male", "evidence": "male 60+", "strength": "strong"},
            {"group": "include", "var": "gender", "op": "eq", "value": "female", "evidence": "female 58+", "strength": "strong"},
        ],
        [], has_text=True,
    )
    assert res_mtdy["status"] == "needs_review"

    res_vls = assemble_scheme_rules(
        [
            {"group": "include", "var": "category", "op": "any_of", "value": ["Minority"], "evidence": "minority", "strength": "strong"},
            {"group": "include", "var": "category", "op": "none_of", "value": ["Minority"], "evidence": "other than minority", "strength": "strong"},
        ],
        [], has_text=True,
    )
    assert res_vls["status"] == "needs_review"

    res_ssspy = assemble_scheme_rules(
        [
            {"group": "include", "var": "age", "op": "gt", "value": 60, "evidence": "Destitute-aged people above 60 years. (or)", "strength": "strong"},
        ],
        [], has_text=True,
    )
    assert res_ssspy["status"] == "needs_review"


def test_urgent_check_first_and_general_fixes():
    # 1. Qualified student exclusion (spytis-ii / ss-west-bengal / sys) must NEVER exclude all students
    for excl_txt in (
        "Proposals from students enrolled in professional courses will not be considered under SPYTiS-II",
        "Applicant should not be a regular student under a full-time course.",
        "In case of detained students, the applicant shall not be eligible for the same class twice.",
    ):
        c_st, o_st = bind_clause_attribute({"clean_text": excl_txt, "section_hint": "exclusion"}, "is_student", "exclude")
        assert c_st == [] and any(o["reason"] in ("qualified_student_exclusion", "narrowed_group_exclusion", "conditional_or_or_route") for o in o_st)
    c_sp_redir, _ = bind_clause_attribute(
        {"clean_text": "They shall apply under the Student Project scheme for financial assistance.", "section_hint": "exclusion"},
        "is_student", "exclude",
    )
    assert c_sp_redir == []

    # 2. sys: "03 years (36 months) or 35 years of age" never emits age <= 3
    c_sys3, _ = bind_clause_attribute(
        {"clean_text": "The honorarium shall be paid for a maximum period of 03 years (36 months) or 35 years of age, whichever is earlier", "section_hint": "eligibility"},
        "age", "include",
    )
    assert c_sys3 == []

    # 3. pmkmdy: never exclude all pensioners/retired from govt-employee exclusion; respect Group D exception
    c_pmk, o_pmk = bind_clause_attribute(
        {"clean_text": "All serving or retired officers and employees of Central/ State Government Ministries except Group D employees.", "section_hint": "exclusion"},
        "occupation", "exclude",
    )
    assert all("retired_or_pensioner" not in (c.get("value") or []) for c in c_pmk)
    assert any(o["reason"] == "exception_inside_exclusion" for o in o_pmk)

    # 4. wfafcp: cluster land never required of an individual
    c_wf, o_wf = bind_clause_attribute(
        {"clean_text": "The applicant must have a minimum of 2 hectares (ha) of land in a cluster.", "section_hint": "eligibility"},
        "land_hectares", "include",
    )
    assert c_wf == [] and any(o["reason"] == "group_or_cluster_land" for o in o_wf)

    # 5. pm-gkay: "single women or single men" never emits gender in [female, male]
    c_gk, _ = bind_clause_attribute(
        {"clean_text": "Widows or disabled persons or single women or single men with no family support.", "section_hint": "eligibility"},
        "gender", "include",
    )
    assert c_gk == []

    # 6. aipbo-faascdmf: "above 23 and below 60" emits strict gt 23 / lt 60
    c_ai, _ = bind_clause_attribute(
        {"clean_text": "The age of the applicant should be above 23 and below 60 years.", "section_hint": "eligibility"},
        "age", "include",
    )
    assert {(c["op"], c["value"]) for c in c_ai} == {("gt", 23), ("lt", 60)}

    # 7. ss-dadra: parenthetical 11-14 for adolescent girls only
    c_dd, o_dd = bind_clause_attribute(
        {"clean_text": "All the Pregnant Women, Lactating Mothers, and Adolescent Girls (11-14 years) are eligible.", "section_hint": "eligibility"},
        "age", "include",
    )
    assert c_dd == [] and any(o["reason"] == "complex_conditional" for o in o_dd)

    # 8. icar-srf-pgs / mmcpy / sheambgoc education guards
    c_phd, _ = bind_clause_attribute(
        {"clean_text": "Candidate gets admitted and pursues a Ph.D. degree in an Agricultural University.", "section_hint": "eligibility"},
        "education", "include",
    )
    assert len(c_phd) == 1 and c_phd[0]["var"] == "current_education_level" and c_phd[0]["value"] == "doctoral"
    c_mm, _ = bind_clause_attribute(
        {"clean_text": "Students who have appeared in improvement examinations in graduation or post-graduation are excluded.", "section_hint": "exclusion"},
        "education", "exclude",
    )
    assert c_mm == []
    c_sh, _ = bind_clause_attribute(
        {"clean_text": "No. Branch/Course Post Graduate Degree and Post Graduate Diploma Doctorate Total 1Art0101022", "section_hint": "eligibility"},
        "education", "include",
    )
    assert c_sh == []

    # 9. Splitter keeps M.Phil., Ph.D., Govt., viz. intact & sets preference section hint (marry)
    sp = split_clauses(
        "The candidate must hold M.Phil. or Ph.D. degree from a Govt. university viz. recognized by UGC.\n"
        "Preferences:\nReside in a rural area\nAged between 18 to 35 years",
        "", slug="sp_test",
    )
    assert any("M.Phil. or Ph.D. degree from a Govt. university viz. recognized" in c["clean_text"] for c in sp)
    assert all(c["section_hint"] == "preference" for c in sp if "Reside in a rural area" in c["clean_text"] or "18 to 35" in c["clean_text"])

    # 10. jnpedak: hostel residence is NOT plain_state_residence
    assert classify_non_blocking_reason("The applicant must be residing in a recognized hostel in Kerala.") is None


def test_strict_rules_1_to_5_second_audit():
    # Rule (1): needs_review NEVER rejects anyone in matcher even if ml_rules_mode='on'
    orig_ml = matcher._load_ml_rules_mode
    orig_get = matcher._get_cached_data
    try:
        rows, rmap, _, _ = orig_get(matcher.DEFAULT_DB_PATH)
        fake_row = dict(rows[0])
        fake_row["slug"] = "nr_fake"
        fake_row["is_org_only"] = False
        fake_row["is_central"] = True
        fake_ml = {"nr_fake": {"status": "needs_review", "rules": {"include": [{"var": "age", "op": "gte", "value": 99, "strength": "strong"}], "exclude": []}, "open_items": [], "blocking_open_count": 0, "non_blocking_open_count": 0}}
        matcher._load_ml_rules_mode = lambda: "on"
        matcher._get_cached_data = lambda _p: ([fake_row], {}, fake_ml, {})
        out = matcher.evaluate_myscheme_profile({"state": "Delhi", "age": 25, "gender": "male"})
        assert all(x["slug"] != "nr_fake" for x in out["not_eligible"])
    finally:
        matcher._load_ml_rules_mode = orig_ml
        matcher._get_cached_data = orig_get

    # Rule (3): narrowed group exclusions NEVER emit exclude rules ("students who failed", "women under 27")
    c_wf, o_wf = bind_clause_attribute({"clean_text": "Women under 27 years of age are not eligible.", "section_hint": "exclusion"}, "gender", "exclude")
    assert c_wf == [] and any(o["reason"] == "narrowed_group_exclusion" for o in o_wf)
    c_sf, o_sf = bind_clause_attribute({"clean_text": "Students who failed the previous examination are excluded.", "section_hint": "exclusion"}, "is_student", "exclude")
    assert c_sf == [] and any(o["reason"] == "narrowed_group_exclusion" for o in o_sf)

    # Rule (4): OR-list items, conditional routes, personal income, death+disability, land definitions, and relatives
    c_ol, o_ol = bind_clause_attribute({"clean_text": "Annual family income below ₹2 lakh.", "section_hint": "eligibility", "in_or_list": True}, "annual_family_income", "include")
    assert c_ol == [] and any(o["reason"] == "or_list_item" for o in o_ol)

    c_pi, o_pi = bind_clause_attribute({"clean_text": "Personal monthly income must not exceed Rs. 15,000.", "section_hint": "eligibility"}, "annual_family_income", "include")
    assert c_pi == [] and any(o["reason"] == "individual_not_family_income" for o in o_pi)

    c_dd, o_dd = bind_clause_attribute({"clean_text": "Financial aid in case of accidental death or permanent disability.", "section_hint": "eligibility"}, "has_disability", "include")
    assert c_dd == [] and any(o["reason"] in ("death_or_disability_route", "conditional_or_or_route") for o in o_dd)

    c_ld, o_ld = bind_clause_attribute({"clean_text": "Marginal farmer means a farmer holding up to 1 hectare of land.", "section_hint": "eligibility"}, "land_hectares", "include")
    assert c_ld == [] and any(o["reason"] == "land_definition_or_ambiguous" for o in o_ld)

    # aks: residence + ST sentence is NOT plain_state_residence
    assert classify_non_blocking_reason("The applicant must be a resident of Arunachal Pradesh and belong to Scheduled Tribe.") is None

    # mnssy: daughter of construction worker -> relative blocks occupation/age on applicant
    c_mn, o_mn = bind_clause_attribute({"clean_text": "Unmarried daughter of a registered construction worker aged 18 to 21 years.", "section_hint": "eligibility"}, "occupation", "include")
    assert c_mn == [] and any(o["reason"] == "subject_mismatch" for o in o_mn)

    # Splitter marks list items under "Any of the following:" with in_or_list=True
    sp_or = split_clauses("Any of the following:\nBelong to BPL\nScheduled Caste applicant\nMinority community applicant", "", slug="or_test")
    assert len(sp_or) == 3 and all(c["in_or_list"] for c in sp_or)
