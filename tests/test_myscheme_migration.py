"""Offline tests for the myscheme_schemes migration, matching rules, and catalog API."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.api import app
from app.matcher import (
    NOT_PUBLISHED_TEXT,
    UNVERIFIED_LABEL,
    evaluate_age_exclusion,
    evaluate_myscheme_profile,
    get_available_states,
)
from app.states import CANONICAL_STATES_AND_UTS, split_and_normalize_states
from scheme_db.src.import_myscheme_catalog import MYSCHEME_SCHEMA_SQL

client = TestClient(app)


def _create_temp_db(tmp_path: Path) -> Path:
    db = tmp_path / "test_schemes.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE schemes (id INTEGER PRIMARY KEY, name TEXT, state TEXT, source TEXT DEFAULT 'legacy')"
    )
    conn.execute(
        "INSERT INTO schemes (name, state, source) VALUES ('Legacy Only Scheme', 'Meghalaya', 'legacy')"
    )
    conn.executescript(MYSCHEME_SCHEMA_SQL)

    rows = [
        (
            "central-empty-docs",
            "c1",
            "Central Student Aid",
            "CSA",
            "Central",
            json.dumps(["ALL"]),
            "ALL",
            "Ministry of Education",
            "Higher Ed",
            json.dumps(["Education"]),
            "Education",
            json.dumps(["Student"]),
            json.dumps(["student"]),
            "student",
            "All India aid",
            "Open to all Indian students",
            "",
            "",
            json.dumps({"general": {"gte": 18, "lte": 25}, "sc": {"gte": 18, "lte": 25}, "st": {"gte": 18, "lte": 25}}),
            None,
            "https://www.myscheme.gov.in/schemes/central-empty-docs",
            "2026-12-18",
            "myscheme_api",
        ),
        (
            "kerala-senior",
            "k1",
            "Kerala Senior Support",
            "KSS",
            "State/ UT",
            json.dumps(["Kerala"]),
            "Kerala",
            None,
            "Social Justice",
            json.dumps(["Social welfare"]),
            "Social welfare",
            json.dumps(["Senior Citizen"]),
            json.dumps(["senior"]),
            "senior",
            "Senior support in Kerala",
            "Kerala residents aged 60+",
            "",
            "Aadhaar Card and Age Proof",
            json.dumps({"general": {"gte": 60, "lte": 120}}),
            None,
            "https://www.myscheme.gov.in/schemes/kerala-senior",
            "2026-12-18",
            "myscheme_api",
        ),
        (
            "gujarat-youth",
            "g1",
            "Gujarat Youth Grant",
            "GYG",
            "State",
            json.dumps(["Gujarat"]),
            "Gujarat",
            "Ministry of Youth",
            "Youth Dept",
            json.dumps(["Employment"]),
            "Employment",
            json.dumps(["Youth"]),
            json.dumps(["youth"]),
            "youth",
            "Grant for Gujarat youth",
            "Gujarat residents aged 18-30",
            "",
            "Domicile Certificate",
            json.dumps({"general": {"gte": 18, "lte": 30}, "female": {"gte": 18, "lte": 35}}),
            None,
            "https://www.myscheme.gov.in/schemes/gujarat-youth",
            "2026-12-18",
            "myscheme_api",
        ),
    ]
    conn.executemany(
        """INSERT INTO myscheme_schemes (
             slug, scheme_id, name, short_title, level, states, states_text,
             ministry, department, categories, categories_text, target_beneficiaries,
             tags, tags_text, brief_description, eligibility, exclusions, documents_text,
             age_ranges, close_date, url, fetched_at, source
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )
    conn.execute(
        """INSERT INTO myscheme_schemes_fts
           SELECT slug, name, brief_description, eligibility, exclusions,
                  COALESCE(ministry, ''), categories_text, tags_text
           FROM myscheme_schemes"""
    )
    conn.commit()
    conn.close()
    return db


def test_state_list_built_from_data():
    info = get_available_states()
    assert info["states"] == CANONICAL_STATES_AND_UTS
    assert len(info["states"]) == 36
    assert info["has_central"] is True
    assert info["unmatched_states"] == []

    # Multi-state splitting + normalization
    norm, bad = split_and_normalize_states(["Dadra & Nagar Haveli and Daman & Diu, Puducherry", "UnknownLand"])
    assert "Dadra and Nagar Haveli and Daman and Diu" in norm
    assert "Puducherry" in norm
    assert bad == ["UnknownLand"]


def test_legacy_excluded_from_matcher_and_api(tmp_path: Path):
    db = _create_temp_db(tmp_path)
    res = evaluate_myscheme_profile({"state": "Meghalaya", "age": 22}, db_path=db)
    all_names = [
        x["name"]
        for bucket in ("eligible", "possibly_eligible", "not_eligible")
        for x in res[bucket]
    ]
    assert "Legacy Only Scheme" not in all_names
    assert res["meta"]["total_evaluated"] == 3

    api_res = client.get("/api/catalog/schemes?q=Legacy&page=1")
    assert api_res.status_code == 200
    assert all("Legacy Only Scheme" != item["name"] for item in api_res.json()["items"])


def test_central_scheme_shown_for_any_state(tmp_path: Path):
    db = _create_temp_db(tmp_path)
    for st in ("Gujarat", "Kerala", "Meghalaya", "Ladakh"):
        res = evaluate_myscheme_profile({"state": st, "age": 20}, db_path=db)
        poss_slugs = {x["slug"] for x in res["possibly_eligible"]}
        assert "central-empty-docs" in poss_slugs


def test_age_exclusion_and_deduped_ranges(tmp_path: Path):
    # Identical ranges repeated across groups should yield a single range message
    excl, reason = evaluate_age_exclusion(
        {"general": {"gte": 18, "lte": 25}, "sc": {"gte": 18, "lte": 25}, "st": {"gte": 18, "lte": 25}},
        user_age=30,
    )
    assert excl is True
    assert reason is not None
    assert reason.count("18–25 years") == 1

    # Different ranges per group: if ANY range includes the user's age, NOT excluded
    db = _create_temp_db(tmp_path)
    res = evaluate_myscheme_profile({"state": "Gujarat", "age": 32}, db_path=db)
    poss_slugs = {x["slug"] for x in res["possibly_eligible"]}
    assert "gujarat-youth" in poss_slugs

    # Outside ALL group ranges -> Not eligible
    res2 = evaluate_myscheme_profile({"state": "Gujarat", "age": 40}, db_path=db)
    not_slugs = {x["slug"] for x in res2["not_eligible"]}
    assert "gujarat-youth" in not_slugs


def test_non_verified_schemes_never_eligible(tmp_path: Path):
    db = _create_temp_db(tmp_path)
    res = evaluate_myscheme_profile({"state": "Gujarat", "age": 22}, db_path=db)
    assert res["eligible"] == []
    assert all(x["status"] == "possibly_eligible" for x in res["possibly_eligible"])
    assert all(x["status_label"] == UNVERIFIED_LABEL for x in res["possibly_eligible"])


def test_empty_documents_show_not_published(tmp_path: Path):
    db = _create_temp_db(tmp_path)
    res = evaluate_myscheme_profile({"state": "Gujarat", "age": 20}, db_path=db)
    central = next(x for x in res["possibly_eligible"] if x["slug"] == "central-empty-docs")
    assert central["documents_text"] == NOT_PUBLISHED_TEXT
    assert central["documents_missing"] is True


def test_live_api_schema_pagination_and_ministry_filter():
    s = client.get("/api/schema").json()
    assert s["total_schemes"] == 5263
    assert len(s["states"]) == 36
    assert s["conditional"] == []
    core_names = [f["name"] for f in s["core"]]
    assert "jsy_state_tier" not in core_names
    assert "trained_in_compost_production" not in core_names
    assert "intends_to_resell_subsidy_inputs" not in core_names

    f = client.get("/api/catalog/filters").json()
    assert f["total_schemes"] == 5263
    assert len(f["ministries"]) > 0
    sample_ministry = f["ministries"][0]
    m_res = client.get("/api/catalog/schemes", params={"ministry": sample_ministry, "page": 1, "page_size": 20}).json()
    assert m_res["total"] > 0
    assert len(m_res["items"]) <= 20
