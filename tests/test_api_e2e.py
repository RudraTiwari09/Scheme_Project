"""End-to-end FastAPI TestClient suite for schema, evaluation, privacy, and UI serving."""

from pathlib import Path
import sqlite3
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEME_DB_DIR = PROJECT_ROOT / "scheme_db"
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(SCHEME_DB_DIR))

from app.api import PRELIMINARY_DISCLAIMER, app  # noqa: E402

DB_PATH = SCHEME_DB_DIR / "data" / "schemes.db"

client = TestClient(app)


def test_get_schema_is_generic_and_dynamic():
    resp = client.get("/api/schema")
    assert resp.status_code == 200
    body = resp.json()

    assert body["total_schemes"] == 5263
    assert len(body["states"]) == 36
    assert body["unmatched_states"] == []
    core_names = [v["name"] for v in body["core"]]
    assert core_names[:3] == ["state", "age", "gender"]
    assert "annual_family_income" in core_names
    assert "occupation" in core_names
    assert "social_category" in core_names
    assert "disability" in core_names
    assert "minority_status" in core_names
    assert "student_status" in core_names
    assert "is_bpl" in core_names
    assert "residence_area" in core_names
    assert body["conditional"] == []
    assert [v["name"] for v in body["refine_fields"]] == [
        "jsy_state_tier",
        "trained_in_compost_production",
        "intends_to_resell_subsidy_inputs",
    ]


def test_index_and_static_assets():
    r_index = client.get("/en")
    assert r_index.status_code == 200
    assert "Indian Government Scheme Eligibility Checker" in r_index.text

    r_css = client.get("/static/styles.css")
    assert r_css.status_code == 200

    r_js = client.get("/static/app.js")
    assert r_js.status_code == 200
    assert "localStorage" not in r_js.text.replace("never saved to localStorage/sessionStorage/cookies", "")


def test_api_evaluate_never_marks_unverified_eligible():
    resp = client.post(
        "/api/evaluate",
        json={"profile": {"state": "Meghalaya", "age": 25, "gender": "female"}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["preliminary_disclaimer"] == PRELIMINARY_DISCLAIMER
    assert body["eligible"] == []
    assert body["meta"]["total_evaluated"] == 5263
    assert len(body["possibly_eligible"]) > 0
    assert len(body["not_eligible"]) > 0


def test_prefer_not_to_say_and_blank_fields_no_422():
    profile = {
        "state": "Kerala",
        "age": 30,
        "gender": "male",
        "social_category": "",
        "annual_family_income": None,
        "occupation": "prefer_not_to_say",
        "disability": "prefer_not_to_say",
        "minority_status": "prefer_not_to_say",
        "student_status": "prefer_not_to_say",
        "is_bpl": "prefer_not_to_say",
        "residence_area": "prefer_not_to_say",
    }
    resp = client.post("/api/evaluate", json={"profile": profile})
    assert resp.status_code == 200
    assert len(resp.json()["possibly_eligible"]) >= 1


def test_invalid_numeric_type_returns_400():
    bad_resp = client.post(
        "/api/evaluate",
        json={"profile": {"state": "Kerala", "age": "not-a-number", "gender": "female"}},
    )
    assert bad_resp.status_code == 400


def test_privacy_zero_writes_after_evaluate_calls():
    def _table_counts():
        conn = sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True)
        try:
            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts_%'"
                ).fetchall()
            ]
            return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
        finally:
            conn.close()

    mtime_before = DB_PATH.stat().st_mtime_ns
    size_before = DB_PATH.stat().st_size
    counts_before = _table_counts()

    for st in ("Kerala", "Gujarat", "Meghalaya", "Assam", "Delhi"):
        r = client.post("/api/evaluate", json={"profile": {"state": st, "age": 25, "gender": "female"}})
        assert r.status_code == 200

    assert DB_PATH.stat().st_mtime_ns == mtime_before
    assert DB_PATH.stat().st_size == size_before
    assert _table_counts() == counts_before
