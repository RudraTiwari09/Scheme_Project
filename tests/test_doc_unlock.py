"""Offline tests for Part A: Document parser (T1-T17), readiness engine, performance, and API."""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.api import app
from scripts.build_doc_requirements import build_doc_requirements
from src.docs.engine import evaluate_doc_unlock
from src.docs.parse import load_doc_master, parse_documents, validate_doc_master

MASTER = load_doc_master()
CLIENT = TestClient(app)


def test_doc_master_valid():
    validate_doc_master(MASTER)
    ids = [e["id"] for e in MASTER]
    assert len(ids) == len(set(ids))
    assert "aadhaar" in ids and "identity_proof" in ids


def test_parser_t1_to_t17():
    # T1
    r1 = parse_documents(
        "1) Aadhaar card and aadhar linked bank account.\n"
        "2) EWS Certificate for non-minority candidates.\n"
        "3) Educational Qualification in line with the training programme being applied for. \n<br>",
        MASTER,
    )
    assert r1["status"] == "parsed_clean"
    assert [n["label_doc"] for n in r1["nodes"]] == ["aadhaar", "bank_account", "ews_certificate", "education_certificates"]
    assert r1["nodes"][2]["condition"] == {"var": "minority", "op": "is_false", "value": False}

    # T2
    r2 = parse_documents("Any one of the following: Aadhaar Card / Voter ID / Ration Card", MASTER)
    assert len(r2["nodes"]) == 1
    assert r2["nodes"][0]["type"] == "any_of"
    assert set(r2["nodes"][0]["docs"]) == {"aadhaar", "voter_id", "ration_card"}

    # T3
    r3 = parse_documents("Income certificate, caste certificate (for SC/ST applicants) and bank passbook", MASTER)
    assert [n["label_doc"] for n in r3["nodes"]] == ["income_certificate", "caste_certificate", "bank_account"]
    assert r3["nodes"][1]["condition"] == {"var": "category", "op": "any_of", "value": ["SC", "ST"]}

    # T4
    r4 = parse_documents("Ration card for BPL families", MASTER)
    assert [n["label_doc"] for n in r4["nodes"]] == ["ration_card"]
    assert r4["nodes"][0]["condition"] == {"var": "bpl_status", "op": "is_true", "value": True}

    # T5
    r5 = parse_documents("Photograph, signature, mobile number", MASTER)
    assert r5["nodes"] == []
    assert set(r5["trivial"]) == {"photo", "signature", "mobile_number"}
    assert r5["status"] == "trivial_only"

    # T6
    r6 = parse_documents("Applicant should submit original documents for verification.", MASTER)
    assert r6["status"] == "unparsed"
    assert r6["nodes"] == []

    # T7
    r7 = parse_documents("Aadhaar card, PAN card, and other relevant documents", MASTER)
    assert [n["label_doc"] for n in r7["nodes"]] == ["aadhaar", "pan"]
    assert r7["vague_tail"] is True
    assert r7["status"] == "parsed_with_gaps"

    # T8
    r8 = parse_documents("Aadhaar card or voter ID and ration card", MASTER)
    assert r8["nodes"] == []
    assert len(r8["ambiguous"]) >= 1
    assert r8["status"] == "parsed_with_gaps"

    # T9
    r9 = parse_documents("No documents required", MASTER)
    assert r9["status"] == "none_required"

    # T10
    r10 = parse_documents("Identity proof, address proof and age proof", MASTER)
    assert len(r10["nodes"]) == 3
    assert all(n["type"] == "any_of" for n in r10["nodes"])
    ev10 = evaluate_doc_unlock(
        [{"slug": "s10", "name": "S10", "status": "possibly_eligible"}],
        {"s10": r10},
        held={"aadhaar"},
        master=MASTER,
    )
    assert ev10["counts"]["ready"] == 1

    # T11
    r11 = parse_documents("Birth certificate or school leaving certificate", MASTER)
    assert len(r11["nodes"]) == 1
    assert r11["nodes"][0]["type"] == "any_of"
    assert set(r11["nodes"][0]["docs"]) == {"birth_certificate", "education_certificates"}

    # T12
    r12 = parse_documents("Land ownership documents (Khasra/Khatauni), for farmers", MASTER)
    assert len(r12["nodes"]) == 1
    assert r12["nodes"][0]["label_doc"] == "land_records"
    assert r12["nodes"][0]["condition"] == {"var": "occupation", "op": "eq", "value": "farmer"}

    # T13
    r13 = parse_documents("Disability certificate (if applicable)", MASTER)
    assert len(r13["nodes"]) == 1
    assert r13["nodes"][0]["optional"] is True

    # T14
    r14 = parse_documents("Aadhaar card, PAN card or Voter ID", MASTER)
    assert len(r14["nodes"]) == 1
    assert r14["nodes"][0]["type"] == "any_of"
    assert set(r14["nodes"][0]["docs"]) == {"aadhaar", "pan", "voter_id"}

    # T15
    r15 = parse_documents("Income certificate for the last financial year", MASTER)
    assert len(r15["nodes"]) == 1
    assert r15["nodes"][0]["label_doc"] == "income_certificate"
    assert r15["nodes"][0]["condition"] is None

    # T16
    assert [n["label_doc"] for n in parse_documents("Udyog Aadhaar registration", MASTER)["nodes"]] == ["business_registration"]
    assert [n["label_doc"] for n in parse_documents("Jan Aadhaar card", MASTER)["nodes"]] == ["state_family_id"]
    p_photo = parse_documents("Passport size photograph", MASTER)
    assert p_photo["nodes"] == [] and "photo" in p_photo["trivial"]
    assert [n["label_doc"] for n in parse_documents("Voter ID card", MASTER)["nodes"]] == ["voter_id"]
    assert parse_documents("pan details", MASTER)["nodes"] == []
    p_ic = parse_documents("Income/caste certificate", MASTER)
    assert len(p_ic["nodes"]) == 1 and p_ic["nodes"][0]["type"] == "any_of"
    assert set(p_ic["nodes"][0]["docs"]) == {"income_certificate", "caste_certificate"}

    # T17
    r17 = parse_documents("Applicant&#39;s [Aadhaar card](https://example.com/aadhaar)", MASTER)
    assert r17["nodes"][0]["label_doc"] == "aadhaar"
    assert "&#39;" not in r17["nodes"][0]["evidence_line"]
    assert "https://" not in r17["nodes"][0]["evidence_line"]


def test_engine_a5_fixture_both_held_cases():
    cands = [{"slug": f"S{i}", "name": f"Scheme {i}", "status": "possibly_eligible"} for i in range(1, 8)]
    reqs = {
        "S1": parse_documents("Aadhaar card and bank account", MASTER),
        "S2": parse_documents("Aadhaar card and income certificate", MASTER),
        "S3": parse_documents("Aadhaar card, income certificate and caste certificate", MASTER),
        "S4": parse_documents("Voter ID or PAN card", MASTER),
        "S5": parse_documents("", MASTER),
        "S6": parse_documents("Aadhaar card and other relevant documents", MASTER),
        "S7": parse_documents("Land records, for farmers", MASTER),
    }

    # Case 1: held = {aadhaar}
    res1 = evaluate_doc_unlock(cands, reqs, held={"aadhaar"}, profile={"occupation": None}, master=MASTER)
    assert res1["counts"] == {
        "ready": 0,
        "ready_listed": 1,   # S6
        "missing_1": 3,      # S1, S2, S4
        "missing_2": 1,      # S3
        "missing_3plus": 0,
        "check_manually": 2, # S5, S7
    }
    order = [s["doc_id"] for s in res1["suggestions"]]
    assert order[:5] == ["income_certificate", "bank_account", "pan", "voter_id", "caste_certificate"]
    assert [p["doc_id"] for p in res1["plan"]] == ["income_certificate", "bank_account", "caste_certificate", "pan"]

    # Case 2: held = {}
    res0 = evaluate_doc_unlock(cands, reqs, held=set(), profile={"occupation": None}, master=MASTER)
    assert res0["held_empty"] is True
    assert res0["suggestions"][0]["doc_id"] == "aadhaar"
    assert res0["suggestions"][0]["needed_by"] == 4


def test_engine_edge_cases_and_determinism():
    cands = [
        {"slug": "a", "name": "A", "status": "possibly_eligible"},
        {"slug": "b", "name": "B", "status": "not_eligible"},
        {"slug": "c", "name": "C", "status": "likely_eligible"},
    ]
    reqs = {
        "a": parse_documents("Caste certificate for SC applicants", MASTER),
        "b": parse_documents("Aadhaar card", MASTER),
        "c": parse_documents("Disability certificate (if applicable)", MASTER),
    }
    # Condition F drops node -> ready_listed (not blocked)
    r = evaluate_doc_unlock(cands, reqs, held={"pan"}, profile={"social_category": "General"}, master=MASTER)
    assert r["counts"]["ready_listed"] == 2  # a (cond F dropped) + c (optional never gates)
    # strong_only keeps only c
    rs = evaluate_doc_unlock(cands, reqs, held={"pan"}, profile={"social_category": "General"}, master=MASTER, strong_only=True)
    assert sum(rs["counts"].values()) == 1
    # Determinism
    r2 = evaluate_doc_unlock(cands, reqs, held={"pan"}, profile={"social_category": "General"}, master=MASTER)
    assert r == r2


def test_engine_performance_5000_schemes():
    cands = [{"slug": f"s{i}", "name": f"Scheme {i}", "status": "possibly_eligible"} for i in range(5000)]
    base_req = parse_documents("Aadhaar card, bank account, income certificate and caste certificate", MASTER)
    reqs = {f"s{i}": base_req for i in range(5000)}
    t0 = time.perf_counter()
    res = evaluate_doc_unlock(cands, reqs, held={"aadhaar"}, profile={}, master=MASTER)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert res["counts"]["missing_3plus"] == 5000
    assert elapsed_ms < 300, f"Too slow: {elapsed_ms:.1f} ms"


def test_doc_api_validation_privacy_and_idempotent_build(caplog):
    # GET /api/doc_master excludes generic and trivial
    gm = CLIENT.get("/api/doc_master")
    assert gm.status_code == 200
    ids = {d["id"] for d in gm.json()["documents"]}
    assert "aadhaar" in ids and "identity_proof" not in ids and "photo" not in ids

    # Bad held id -> 400
    bad = CLIENT.post("/api/doc_unlock", json={"profile": {"state": "Madhya Pradesh", "age": 30, "gender": "female"}, "held": ["identity_proof"]})
    assert bad.status_code == 400
    bad2 = CLIENT.post("/api/doc_unlock", json={"profile": {}, "held": ["not_a_real_doc"]})
    assert bad2.status_code == 400

    # Wrong method rejected
    assert CLIENT.get("/api/doc_unlock").status_code == 405

    # Valid call: no profile echo and no held id in logs
    caplog.clear()
    with caplog.at_level(logging.INFO):
        ok = CLIENT.post("/api/doc_unlock", json={
            "profile": {"state": "Madhya Pradesh", "age": 65, "gender": "female"},
            "held": ["aadhaar", "bank_account"],
            "bucket": "ready",
            "page": 1,
            "lang": "en",
        })
    assert ok.status_code == 200
    body = ok.json()
    assert "profile" not in body
    log_text = " ".join(rec.getMessage() for rec in caplog.records)
    assert "aadhaar" not in log_text and "Madhya Pradesh" not in log_text

    # Build script idempotent on temp check
    s1 = build_doc_requirements(write_report=False)
    s2 = build_doc_requirements(write_report=False)
    assert s1["status_counts"] == s2["status_counts"]
