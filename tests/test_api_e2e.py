"""End-to-end FastAPI TestClient suite for schema, golden parity, privacy, and UI serving."""

import json
from pathlib import Path
import sqlite3
import sys

from fastapi.testclient import TestClient
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEME_DB_DIR = PROJECT_ROOT / "scheme_db"
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(SCHEME_DB_DIR))

from app.api import PRELIMINARY_DISCLAIMER, app  # noqa: E402
import engine  # noqa: E402

DB_PATH = SCHEME_DB_DIR / "data" / "schemes.db"
VARIABLES_PATH = SCHEME_DB_DIR / "variables.json"
GOLDEN_PATH = PROJECT_ROOT / "tests" / "golden_profiles.json"

client = TestClient(app)


def _load_golden_cases():
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))["cases"]


def test_get_schema_matches_variables_json():
    expected_vars = json.loads(VARIABLES_PATH.read_text(encoding="utf-8"))["variables"]
    expected_core = [v for v in expected_vars if v["tier"] == "core"]
    expected_cond = [v for v in expected_vars if v["tier"] == "conditional"]

    resp = client.get("/api/schema")
    assert resp.status_code == 200
    body = resp.json()

    assert [v["name"] for v in body["core"]] == [v["name"] for v in expected_core]
    assert len(body["core"]) == 6
    assert [v["name"] for v in body["conditional"]] == [v["name"] for v in expected_cond]
    assert len(body["conditional"]) == 12
    assert body["pilot_states_with_state_schemes"] == ["Meghalaya"]


def test_index_and_static_assets():
    r_index = client.get("/")
    assert r_index.status_code == 200
    assert "Indian Government Scheme Eligibility Checker" in r_index.text

    r_css = client.get("/static/styles.css")
    assert r_css.status_code == 200

    r_js = client.get("/static/app.js")
    assert r_js.status_code == 200
    assert "localStorage" not in r_js.text.replace("never saved to localStorage/sessionStorage/cookies", "")


@pytest.mark.parametrize("case", _load_golden_cases(), ids=lambda c: c["case_id"])
def test_api_evaluate_golden_parity(case):
    resp = client.post("/api/evaluate", json={"profile": case["profile"]})
    assert resp.status_code == 200
    api_res = resp.json()
    assert api_res["preliminary_disclaimer"] == PRELIMINARY_DISCLAIMER

    direct_res = engine.evaluate_profile(case["profile"], db_path=str(DB_PATH))
    assert api_res["meta"] == direct_res["meta"]

    for bucket in ("eligible", "possibly_eligible", "not_eligible"):
        api_ids = [c["scheme_id"] for c in api_res[bucket]]
        dir_ids = [c["scheme_id"] for c in direct_res[bucket]]
        assert api_ids == dir_ids


def test_prefer_not_to_say_and_blank_fields_no_422():
    profile = {
        "state": "ML",
        "age": "",
        "gender": "prefer_not_to_say",
        "social_category": "",
        "annual_family_income": None,
        "occupation": "farmer",
        "land_tenure": "prefer_not_to_say",
        "land_holding_hectares": "",
        "farmer_category": "prefer_not_to_say",
        "trained_in_compost_production": "prefer_not_to_say",
        "intends_to_resell_subsidy_inputs": "prefer_not_to_say",
    }
    resp = client.post("/api/evaluate", json={"profile": profile})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["possibly_eligible"]) >= 1
    assert len(body["not_eligible"]) == 0


def test_numeric_string_coercion_and_invalid_type_400():
    ok_resp = client.post(
        "/api/evaluate",
        json={"profile": {"state": "ML", "occupation": "farmer", "land_tenure": "owned", "land_holding_hectares": "1.5"}},
    )
    assert ok_resp.status_code == 200
    assert any(c["scheme_id"] == 3 for c in ok_resp.json()["eligible"])

    bad_resp = client.post(
        "/api/evaluate",
        json={"profile": {"state": "ML", "land_holding_hectares": "not-a-number"}},
    )
    assert bad_resp.status_code == 400


def test_privacy_zero_writes_after_10_evaluate_calls():
    def _table_counts():
        conn = sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True)
        try:
            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE 'schemes_fts_%'"
                ).fetchall()
            ]
            return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
        finally:
            conn.close()

    mtime_before = DB_PATH.stat().st_mtime_ns
    size_before = DB_PATH.stat().st_size
    counts_before = _table_counts()

    cases = _load_golden_cases()[:10]
    for case in cases:
        r = client.post("/api/evaluate", json={"profile": case["profile"]})
        assert r.status_code == 200

    assert DB_PATH.stat().st_mtime_ns == mtime_before
    assert DB_PATH.stat().st_size == size_before
    assert _table_counts() == counts_before
