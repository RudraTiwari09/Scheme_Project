"""Offline unit tests for import_pilot.py, doc_loader.py, and empty-state logic."""

import json
from pathlib import Path
import shutil
import sqlite3
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOCS_PIPELINE_DIR = PROJECT_ROOT / "docs_pipeline"
SCHEME_DB_DIR = PROJECT_ROOT / "scheme_db"
sys.path.insert(0, str(DOCS_PIPELINE_DIR))
sys.path.insert(0, str(SCHEME_DB_DIR / "src"))

import doc_loader  # noqa: E402
import import_pilot  # noqa: E402

SCHEMES_DB_PATH = SCHEME_DB_DIR / "data" / "schemes.db"


def test_conditional_document_split_and_canonical_mapping(tmp_path: Path):
    db = tmp_path / "norm.db"
    jpath = tmp_path / "pilot.json"
    jpath.write_text(
        json.dumps([
            {
                "scheme_id": 49,
                "state": "Goa",
                "required_documents": [],
                "optional_documents": ["Caste certificate (for SC/ST women)"],
                "source_url": "https://www.goa.gov.in/example.pdf",
                "source_type": "guidelines_pdf",
                "evidence_snippet": "Caste certificate",
                "confidence": "high",
                "needs_review": False,
            }
        ]),
        encoding="utf-8",
    )

    import_pilot.main(str(db), str(jpath))
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        row = con.execute(
            """
            SELECT sd.requirement_type, sd.condition_note, d.canonical_name
            FROM scheme_documents sd
            JOIN documents d ON d.doc_id = sd.doc_id
            WHERE sd.scheme_id = 49 AND sd.state = 'Goa'
            """
        ).fetchone()
        assert row is not None
        assert row["requirement_type"] == "conditional"
        assert row["condition_note"] == "for SC/ST women"
        assert row["canonical_name"] == "Caste Certificate (SC/ST/OBC)"
    finally:
        con.close()


def test_empty_list_sets_not_published_and_loader_returns_contact(tmp_path: Path, monkeypatch):
    norm_db = tmp_path / "norm.db"
    schemes_db = tmp_path / "schemes.db"
    shutil.copy2(SCHEMES_DB_PATH, schemes_db)

    jpath = tmp_path / "pilot.json"
    jpath.write_text(
        json.dumps([
            {
                "scheme_id": 3,
                "state": "Meghalaya",
                "required_documents": [],
                "optional_documents": [],
                "source_url": "https://meghalaya.gov.in/meghalaya/index.php/schemes/content/35904",
                "department_contact": "Agriculture Development Officer of a CD Block",
                "source_type": "scheme_page",
                "evidence_snippet": "apply in plain paper",
                "confidence": "medium",
                "needs_review": True,
            }
        ]),
        encoding="utf-8",
    )
    import_pilot.main(str(norm_db), str(jpath))

    con = sqlite3.connect(norm_db)
    con.row_factory = sqlite3.Row
    st = con.execute(
        "SELECT status, official_url, department_contact FROM scheme_doc_status WHERE scheme_id = 3 AND state = 'Meghalaya'"
    ).fetchone()
    con.close()
    assert dict(st) == {
        "status": "not_published",
        "official_url": "https://meghalaya.gov.in/meghalaya/index.php/schemes/content/35904",
        "department_contact": "Agriculture Development Officer of a CD Block",
    }

    monkeypatch.setattr(doc_loader, "NORM_DB_PATH", norm_db)
    monkeypatch.setattr(doc_loader, "DEFAULT_DB_PATH", str(schemes_db))
    payload = doc_loader.load_scheme_documents(3, db_path=str(schemes_db))
    assert payload is not None
    assert payload["documents"] == []
    assert payload["doc_status_by_state"][0]["status"] == "not_published"
    assert "Agriculture Development Officer" in payload["scheme"]["department_contact"]
    assert payload["scheme"]["official_url"] == "https://meghalaya.gov.in/meghalaya/index.php/schemes/content/35904"


def test_state_and_delivery_mode_separation(tmp_path: Path):
    db = tmp_path / "norm.db"
    jpath = tmp_path / "pilot.json"
    jpath.write_text(
        json.dumps([
            {
                "scheme_id": 49,
                "state": "Goa",
                "required_documents": ["Goa Only Doc"],
                "optional_documents": [],
                "source_url": "https://www.goa.gov.in/jsy.pdf",
                "source_type": "guidelines_pdf",
                "evidence_snippet": "Goa Only Doc",
                "confidence": "high",
                "needs_review": False,
            },
            {
                "scheme_id": 49,
                "state": "Maharashtra",
                "required_documents": ["JSY Card"],
                "optional_documents": [],
                "source_url": "https://nhm.maharashtra.gov.in/jsy",
                "source_type": "scheme_page",
                "evidence_snippet": "JSY Card",
                "confidence": "high",
                "needs_review": False,
            },
            {
                "scheme_id": 48,
                "state": "Uttar Pradesh",
                "required_documents": ["MCP Card"],
                "optional_documents": [],
                "source_url": "https://upnrhm.gov.in/jsy.pdf",
                "source_type": "guidelines_pdf",
                "evidence_snippet": "MCP Card",
                "confidence": "medium",
                "needs_review": True,
            },
            {
                "scheme_id": 50,
                "state": "Uttar Pradesh",
                "required_documents": ["Age Proof"],
                "optional_documents": [],
                "source_url": "https://upnrhm.gov.in/jsy.pdf",
                "source_type": "guidelines_pdf",
                "evidence_snippet": "Age Proof",
                "confidence": "medium",
                "needs_review": True,
            },
        ]),
        encoding="utf-8",
    )
    import_pilot.main(str(db), str(jpath))
    con = sqlite3.connect(db)
    try:
        mh_docs = [r[0] for r in con.execute("SELECT raw_name FROM scheme_documents WHERE scheme_id=49 AND state='Maharashtra'").fetchall()]
        assert mh_docs == ["JSY Card"]
        assert "Goa Only Doc" not in mh_docs

        home_docs = [r[0] for r in con.execute("SELECT raw_name FROM scheme_documents WHERE scheme_id=50 AND state='Uttar Pradesh'").fetchall()]
        assert home_docs == ["Age Proof"]
        assert "MCP Card" not in home_docs
    finally:
        con.close()


def test_import_idempotency(tmp_path: Path):
    db = tmp_path / "norm.db"
    jpath = tmp_path / "pilot.json"
    jpath.write_text(
        json.dumps([
            {
                "scheme_id": 49,
                "state": "Goa",
                "required_documents": ["Aadhar card"],
                "optional_documents": ["Caste certificate (for SC/ST women)"],
                "source_url": "https://www.goa.gov.in/jsy.pdf",
                "source_type": "guidelines_pdf",
                "evidence_snippet": "Aadhar card",
                "confidence": "high",
                "needs_review": False,
            }
        ]),
        encoding="utf-8",
    )
    import_pilot.main(str(db), str(jpath))
    con = sqlite3.connect(db)
    c1 = (
        con.execute("SELECT COUNT(*) FROM scheme_documents").fetchone()[0],
        con.execute("SELECT COUNT(*) FROM scheme_doc_status").fetchone()[0],
    )
    con.close()

    import_pilot.main(str(db), str(jpath))
    con = sqlite3.connect(db)
    c2 = (
        con.execute("SELECT COUNT(*) FROM scheme_documents").fetchone()[0],
        con.execute("SELECT COUNT(*) FROM scheme_doc_status").fetchone()[0],
    )
    con.close()
    assert c1 == c2 == (2, 1)


def test_forms_and_identifiers_separated_from_documents(tmp_path: Path):
    db = tmp_path / "norm.db"
    jpath = tmp_path / "pilot.json"
    jpath.write_text(
        json.dumps([
            {
                "scheme_id": 49,
                "state": "Tamil Nadu",
                "supporting_documents": [{"name": "Aadhaar", "requirement": "required", "condition": None}],
                "forms": ["JSY application form"],
                "identifiers": ["RCH ID", "Bank Account Number"],
                "source_url": "https://nhm.tn.gov.in/jsy.pdf",
                "source_type": "guidelines_pdf",
                "evidence_snippet": "Aadhaar, RCH ID",
                "confidence": "medium",
                "needs_review": True,
            }
        ]),
        encoding="utf-8",
    )
    import_pilot.main(str(db), str(jpath))
    con = sqlite3.connect(db)
    try:
        docs_only = [
            r[0]
            for r in con.execute("SELECT raw_name FROM scheme_documents WHERE item_type = 'document'").fetchall()
        ]
        forms = [
            r[0]
            for r in con.execute("SELECT raw_name FROM scheme_documents WHERE item_type = 'form'").fetchall()
        ]
        idents = [
            r[0]
            for r in con.execute("SELECT raw_name FROM scheme_documents WHERE item_type = 'identifier'").fetchall()
        ]
        assert docs_only == ["Aadhaar"]
        assert forms == ["JSY application form"]
        assert set(idents) == {"RCH ID", "Bank Account Number"}
    finally:
        con.close()


def test_unmatched_document_names_are_reported(tmp_path: Path, capsys):
    db = tmp_path / "norm.db"
    jpath = tmp_path / "pilot.json"
    jpath.write_text(
        json.dumps([
            {
                "scheme_id": 49,
                "state": "Goa",
                "required_documents": ["Unknown Special Certificate"],
                "optional_documents": [],
                "source_url": "https://www.goa.gov.in/jsy.pdf",
                "source_type": "guidelines_pdf",
                "evidence_snippet": "Unknown Special Certificate",
                "confidence": "high",
                "needs_review": False,
            }
        ]),
        encoding="utf-8",
    )
    import_pilot.main(str(db), str(jpath))
    captured = capsys.readouterr()
    assert "Unknown Special Certificate" in captured.out

    con = sqlite3.connect(db)
    row = con.execute("SELECT doc_id, raw_name FROM scheme_documents WHERE scheme_id=49").fetchone()
    con.close()
    assert row == (None, "Unknown Special Certificate")


def test_needs_review_exposed_to_loader(tmp_path: Path, monkeypatch):
    norm_db = tmp_path / "norm.db"
    schemes_db = tmp_path / "schemes.db"
    shutil.copy2(SCHEMES_DB_PATH, schemes_db)

    jpath = tmp_path / "pilot.json"
    jpath.write_text(
        json.dumps([
            {
                "scheme_id": 48,
                "state": "Uttar Pradesh",
                "supporting_documents": [{"name": "Aadhaar", "requirement": "required", "condition": None}],
                "forms": [],
                "identifiers": [],
                "source_url": "https://upnrhm.gov.in/jsy.pdf",
                "source_type": "guidelines_pdf",
                "evidence_snippet": "Aadhaar",
                "confidence": "medium",
                "needs_review": True,
            }
        ]),
        encoding="utf-8",
    )
    import_pilot.main(str(norm_db), str(jpath))

    monkeypatch.setattr(doc_loader, "NORM_DB_PATH", norm_db)
    monkeypatch.setattr(doc_loader, "DEFAULT_DB_PATH", str(schemes_db))
    payload = doc_loader.load_scheme_documents(48, db_path=str(schemes_db))
    assert payload is not None
    assert payload["normalized_records"][0]["needs_review"] == 1
    assert payload["documents"][0]["verified"] is False



def test_applicant_level_stored_in_status(tmp_path: Path):
    db = tmp_path / "norm.db"
    jpath = tmp_path / "pilot.json"
    jpath.write_text(
        json.dumps([
            {
                "scheme_id": 56,
                "state": "national",
                "applicant_level": "group_or_institution",
                "supporting_documents": [{"name": "Signed PGS-India pledge", "requirement": "required", "condition": None}],
                "forms": [],
                "identifiers": [],
                "source_url": "https://www.pgsindia-ncof.gov.in/pgs.pdf",
                "source_type": "guidelines_pdf",
                "evidence_snippet": "Signed pledge",
                "confidence": "medium",
                "needs_review": True,
            }
        ]),
        encoding="utf-8",
    )
    import_pilot.main(str(db), str(jpath))
    con = sqlite3.connect(db)
    try:
        row = con.execute(
            "SELECT applicant_level, status, needs_review FROM scheme_doc_status WHERE scheme_id=56 AND state='national'"
        ).fetchone()
        assert row == ("group_or_institution", "documents_found", 1)
    finally:
        con.close()


def test_multi_scheme_pdf_empty_fallback_sets_not_published_and_needs_review(tmp_path: Path):
    db = tmp_path / "norm.db"
    jpath = tmp_path / "pilot.json"
    jpath.write_text(
        json.dumps([
            {
                "scheme_id": 119,
                "state": "national",
                "applicant_level": "group_or_institution",
                "supporting_documents": [],
                "forms": [],
                "identifiers": [],
                "source_url": "https://nconf.dac.gov.in/uploads/news/NFCS_Operational_Guideline.pdf",
                "source_type": "guidelines_pdf",
                "evidence_snippet": "",
                "confidence": "low",
                "needs_review": True,
                "notes": "PDF does not cover MOVCDNER.",
            }
        ]),
        encoding="utf-8",
    )
    import_pilot.main(str(db), str(jpath))
    con = sqlite3.connect(db)
    try:
        row = con.execute(
            "SELECT status, needs_review, applicant_level FROM scheme_doc_status WHERE scheme_id=119 AND state='national'"
        ).fetchone()
        assert row == ("not_published", 1, "group_or_institution")
        assert con.execute("SELECT COUNT(*) FROM scheme_documents WHERE scheme_id=119").fetchone()[0] == 0
    finally:
        con.close()
