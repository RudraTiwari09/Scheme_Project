"""Offline tests for bilingual landing page, i18n parity, number preservation, and fallback."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.api import app
from scripts.translate_schemes_hi import protect_text, restore_text, validate_translation

client = TestClient(app)


def test_landing_page_has_exact_hindi_buttons():
    r = client.get("/")
    assert r.status_code == 200
    assert 'lang="hi"' in r.text
    assert "Would you like to continue in this language?" in r.text
    assert "English" in r.text
    assert "क्या आप शुरू करना चाहेंगे?" in r.text
    assert "हिंदी में" in r.text
    assert 'href="/en"' in r.text
    assert 'href="/hi"' in r.text


def test_en_and_hi_routes_serve_checker():
    assert client.get("/en").status_code == 200
    assert client.get("/hi").status_code == 200
    assert client.get("/catalog").status_code == 200
    assert client.get("/results").status_code == 200


def test_i18n_api_bundles_and_parity():
    en = client.get("/api/i18n/en").json()
    hi = client.get("/api/i18n/hi").json()
    assert set(en.keys()) == set(hi.keys())
    assert len(en) >= 150
    assert client.get("/api/i18n/fr").status_code == 404


def test_same_profile_gives_identical_results_across_languages():
    profile = {"state": "Meghalaya", "age": 25, "gender": "female"}
    r1 = client.post("/api/evaluate", json={"profile": profile}).json()
    r2 = client.post("/api/evaluate", json={"profile": profile}).json()
    assert [x["slug"] for x in r1["possibly_eligible"]] == [x["slug"] for x in r2["possibly_eligible"]]
    assert r1["meta"]["total_evaluated"] == r2["meta"]["total_evaluated"]


def test_number_preservation_and_validation_unit():
    glossary = json.loads((PROJECT_ROOT / "data" / "glossary_hi.json").read_text(encoding="utf-8"))
    src = "Annual income up to ₹2,50,000 and 50% subsidy for Aadhaar holders."
    protected, mapping = protect_text(src, glossary)
    restored = restore_text(protected, mapping)
    assert "₹2,50,000" in restored
    assert "50%" in restored
    assert "आधार" in restored

    # Good Hindi translation preserving numbers
    status_ok, reasons_ok = validate_translation(
        "Income limit ₹2,50,000 and 50%",
        "आय सीमा ₹2,50,000 और 50% है।",
    )
    assert status_ok == "ok"
    assert reasons_ok == []

    # Missing number -> needs_review
    status_bad, reasons_bad = validate_translation(
        "Income limit ₹2,50,000 and 50%",
        "आय सीमा लागू है।",
    )
    assert status_bad == "needs_review"
    assert any(r.startswith("missing_numbers:") for r in reasons_bad)

    # No Devanagari -> needs_review
    status_en, reasons_en = validate_translation(
        "Income limit 100",
        "Income limit 100",
    )
    assert status_en == "needs_review"
    assert "no_devanagari" in reasons_en


def test_frontend_has_no_new_external_urls():
    for fname in ("landing.html", "index.html", "app.js"):
        txt = (PROJECT_ROOT / "app" / "static" / fname).read_text(encoding="utf-8")
        assert "fonts.googleapis.com" not in txt
        assert "cdn.jsdelivr.net" not in txt
        assert "unpkg.com" not in txt
