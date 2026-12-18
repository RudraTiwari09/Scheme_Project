"""Offline tests for raw_pastes.txt ingestion, document extraction, rule conversion, and state separation."""

from pathlib import Path
import shutil
import sqlite3
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scheme_db" / "src"))
sys.path.insert(0, str(ROOT / "scheme_db"))

import engine  # noqa: E402
import import_raw_pastes  # noqa: E402
import validate_rules  # noqa: E402


SAMPLE_PASTES = """=====URL: https://www.myscheme.gov.in/schemes/central-test-scheme =====
Central Farmer Support Test Scheme
Ministry: Ministry of Agriculture
Category: Agriculture

Details
Support for small farmers across India.

Benefits
Financial assistance of Rs. 6000 per year.

Eligibility
The applicant must be a farmer.
The applicant must be aged 18 years or above.
Selection as decided by the authority.
Applicant must not be a government employee with widow pension.

Application Process
Apply online on the official portal.

Documents Required
- Aadhaar Card
- Land Ownership Records (if applicable)
- Application Form A
- Bank Account Number

FAQs
Q: Who can apply?
A: Eligible farmers.

=====URL: https://www.myscheme.gov.in/schemes/mh-state-test-scheme =====
Maharashtra Women Welfare Test Scheme
State: Maharashtra
Category: Women Empowerment

Details
State-level support for women in Maharashtra.

Benefits
Monthly grant of Rs. 1500.

Eligibility
Applicant must be a resident of Maharashtra.
Applicant must be a woman with annual family income below Rs. 250000.

Application Process
Apply at local Tehsil office.
"""


def _setup_temp_dbs(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    schemes_db = tmp_path / "schemes.db"
    docs_db = tmp_path / "scheme.db"
    shutil.copy2(ROOT / "scheme_db" / "data" / "schemes.db", schemes_db)
    shutil.copy2(ROOT / "docs_pipeline" / "scheme.db", docs_db)
    paste_file = tmp_path / "raw_pastes.txt"
    paste_file.write_text(SAMPLE_PASTES, encoding="utf-8")
    new_vars_md = tmp_path / "new_variables.md"
    return paste_file, schemes_db, docs_db, new_vars_md


def test_duplicate_url_skipped_and_legacy_untouched(tmp_path: Path) -> None:
    paste_file, schemes_db, docs_db, new_vars_md = _setup_temp_dbs(tmp_path)

    first = import_raw_pastes.run_import(
        paste_path=paste_file,
        schemes_db_path=schemes_db,
        docs_db_path=docs_db,
        new_vars_md_path=new_vars_md,
    )
    assert first["imported"] == 2
    assert first["skipped_urls"] == []

    second = import_raw_pastes.run_import(
        paste_path=paste_file,
        schemes_db_path=schemes_db,
        docs_db_path=docs_db,
        new_vars_md_path=new_vars_md,
    )
    assert second["imported"] == 0
    assert len(second["skipped_urls"]) == 2

    conn = sqlite3.connect(schemes_db)
    try:
        legacy_count = conn.execute("SELECT COUNT(*) FROM schemes WHERE id <= 175").fetchone()[0]
        new_rows = conn.execute(
            "SELECT id, source_id FROM schemes WHERE id > 175 ORDER BY id"
        ).fetchall()
        assert legacy_count == 174
        assert [r[0] for r in new_rows] == [176, 177]
    finally:
        conn.close()


def test_empty_documents_marks_not_published(tmp_path: Path) -> None:
    paste_file, schemes_db, docs_db, new_vars_md = _setup_temp_dbs(tmp_path)
    summary = import_raw_pastes.run_import(
        paste_path=paste_file,
        schemes_db_path=schemes_db,
        docs_db_path=docs_db,
        new_vars_md_path=new_vars_md,
    )
    assert summary["docs_found"] == 1
    assert summary["not_published"] == 1

    conn = sqlite3.connect(docs_db)
    conn.row_factory = sqlite3.Row
    try:
        s176 = conn.execute(
            "SELECT status, needs_review FROM scheme_doc_status WHERE scheme_id = 176"
        ).fetchone()
        s177 = conn.execute(
            "SELECT status, needs_review FROM scheme_doc_status WHERE scheme_id = 177"
        ).fetchone()
        assert s176["status"] == "documents_found"
        assert s177["status"] == "not_published"
        assert s177["needs_review"] == 1

        docs_176 = conn.execute(
            "SELECT item_type, requirement_type, evidence_snippet FROM scheme_documents WHERE scheme_id = 176"
        ).fetchall()
        assert len(docs_176) == 4
        assert any(r["item_type"] == "form" for r in docs_176)
        assert any(r["item_type"] == "identifier" for r in docs_176)
        assert any(r["requirement_type"] == "conditional" for r in docs_176)
        for r in docs_176:
            if r["evidence_snippet"]:
                assert len(r["evidence_snippet"].split()) < 25
    finally:
        conn.close()


def test_vague_rule_flagged_and_rules_validate(tmp_path: Path) -> None:
    paste_file, schemes_db, docs_db, new_vars_md = _setup_temp_dbs(tmp_path)
    summary = import_raw_pastes.run_import(
        paste_path=paste_file,
        schemes_db_path=schemes_db,
        docs_db_path=docs_db,
        new_vars_md_path=new_vars_md,
    )
    assert summary["rules_created"] == 2
    assert len(summary["needs_human_check"]) >= 1
    assert any(
        "Selection as decided by the authority." in item
        for hc in summary["needs_human_check"]
        for item in hc["items"]
    )
    assert new_vars_md.exists()
    assert "marital_status" in new_vars_md.read_text(encoding="utf-8")

    ok, errors, count = validate_rules.validate_all(db_path=schemes_db)
    assert ok is True, f"Validation errors: {errors}"
    assert count == 12  # 10 existing + 2 new


def test_state_separation_central_vs_state(tmp_path: Path) -> None:
    paste_file, schemes_db, docs_db, new_vars_md = _setup_temp_dbs(tmp_path)
    import_raw_pastes.run_import(
        paste_path=paste_file,
        schemes_db_path=schemes_db,
        docs_db_path=docs_db,
        new_vars_md_path=new_vars_md,
    )

    conn = sqlite3.connect(schemes_db)
    conn.row_factory = sqlite3.Row
    try:
        c_row = conn.execute("SELECT level, state, state_code, verified FROM schemes WHERE id = 176").fetchone()
        s_row = conn.execute("SELECT level, state, state_code, verified FROM schemes WHERE id = 177").fetchone()
        assert (c_row["level"], c_row["state"], c_row["state_code"], c_row["verified"]) == ("Central", "national", None, 0)
        assert (s_row["level"], s_row["state"], s_row["state_code"], s_row["verified"]) == ("State", "Maharashtra", "MH", 0)
    finally:
        conn.close()

    res_ml = engine.evaluate_profile({"state": "ML", "occupation": "farmer", "age": 30}, db_path=str(schemes_db))
    ids_ml = {
        s["scheme_id"]
        for b in ("eligible", "possibly_eligible", "not_eligible")
        for s in res_ml[b]
    }
    assert 176 in ids_ml      # Central scheme included for ML
    assert 177 not in ids_ml  # Maharashtra scheme excluded for ML
