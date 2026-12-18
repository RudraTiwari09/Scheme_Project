"""Tests for doc_loader, Results/Documents routes, and document readiness metadata."""

import csv
from pathlib import Path
import shutil
import sqlite3
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEME_DB_DIR = PROJECT_ROOT / "scheme_db"
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(SCHEME_DB_DIR / "src"))

from app.api import app  # noqa: E402
from doc_loader import load_scheme_documents  # noqa: E402
import fetch_scheme_documents  # noqa: E402

DB_PATH = SCHEME_DB_DIR / "data" / "schemes.db"
client = TestClient(app)


def test_doc_loader_partial_missing_and_nonexistent():
    partial = load_scheme_documents(3, db_path=str(DB_PATH))
    assert partial is not None
    assert partial["doc_data_status"] == "partial_or_vague"
    assert partial["has_document_info"] is False
    assert partial["document_count"] == 0
    assert len(partial["partial_hints"]) >= 1

    available = load_scheme_documents(48, db_path=str(DB_PATH))
    assert available is not None
    assert available["doc_data_status"] == "available"
    assert available["has_document_info"] is True
    assert available["document_count"] >= 2

    missing = load_scheme_documents(52, db_path=str(DB_PATH))
    assert missing is not None
    assert missing["doc_data_status"] == "missing"
    assert missing["has_document_info"] is False
    assert missing["document_count"] == 0
    assert missing["partial_hints"] == []

    assert load_scheme_documents(999999, db_path=str(DB_PATH)) is None


def test_doc_loader_structured_docs_and_dedup(tmp_path):
    temp_db = tmp_path / "schemes_docs.db"
    shutil.copy2(DB_PATH, temp_db)
    conn = sqlite3.connect(temp_db)
    try:
        conn.execute(
            "UPDATE schemes SET documents_required = ? WHERE id = 48",
            ("Aadhaar Card\nBPL Ration Card",),
        )
        conn.execute(
            "INSERT INTO scheme_documents (scheme_id, document_name, notes) VALUES (?, ?, ?)",
            (48, "Aadhaar Card", "Identity proof"),
        )
        conn.commit()
    finally:
        conn.close()

    res = load_scheme_documents(48, db_path=str(temp_db))
    assert res is not None
    assert res["doc_data_status"] == "available"
    assert res["has_document_info"] is True
    assert res["document_count"] == 2
    names = [d["document_name"] for d in res["documents"]]
    assert names == ["Aadhaar Card", "BPL Ration Card"]


def test_spa_routes_and_documents_api():
    assert client.get("/results").status_code == 200
    assert client.get("/schemes/3/documents").status_code == 200

    r3 = client.get("/api/schemes/3/documents")
    assert r3.status_code == 200
    assert r3.json()["doc_data_status"] == "partial_or_vague"

    r48 = client.get("/api/schemes/48/documents")
    assert r48.status_code == 200
    assert r48.json()["doc_data_status"] == "available"

    r52 = client.get("/api/schemes/52/documents")
    assert r52.status_code == 200
    assert r52.json()["doc_data_status"] == "missing"

    assert client.get("/api/schemes/999999/documents").status_code == 404


def test_evaluate_cards_include_doc_metadata():
    resp = client.post(
        "/api/evaluate",
        json={"profile": {"state": "ML", "occupation": "farmer", "land_tenure": "owned", "land_holding_hectares": 1.5}},
    )
    assert resp.status_code == 200
    body = resp.json()
    cards = body["eligible"] + body["possibly_eligible"] + body["not_eligible"]
    assert len(cards) == 10
    for c in cards:
        assert "has_document_info" in c
        assert "document_count" in c
        assert c["doc_data_status"] in ("available", "partial_or_vague", "missing")


def test_fetch_scheme_documents_csv_dedup_and_myscheme_skip(tmp_path):
    temp_db = tmp_path / "schemes_ingest.db"
    shutil.copy2(DB_PATH, temp_db)
    csv_file = tmp_path / "doc_sources.csv"
    report_file = tmp_path / "report.md"

    with open(csv_file, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scheme_key_or_id", "source_url", "pdf_url", "raw_doc_text", "source_type"])
        w.writerow([
            "48",
            "https://www.myscheme.gov.in/schemes/jsy",
            "",
            "Required Documents:\n- Maternal and Child Protection Card\n- Maternal and Child Protection Card\nSupporting Documents:\n- Bank Passbook",
            "official_guideline",
        ])

    summary = fetch_scheme_documents.run_ingestion(
        db_path=temp_db,
        csv_path=csv_file,
        report_path=report_file,
    )
    assert summary["skipped"] == 1
    assert summary["deduped"] == 1
    assert summary["total_doc_rows"] == 2
    assert report_file.exists()

    loaded = load_scheme_documents(48, db_path=str(temp_db))
    assert loaded is not None
    assert loaded["doc_data_status"] == "available"
    assert [d["document_name"] for d in loaded["required_documents"]] == ["Maternal and Child Protection Card"]
    assert [d["document_name"] for d in loaded["supporting_documents"]] == ["Bank Passbook"]
