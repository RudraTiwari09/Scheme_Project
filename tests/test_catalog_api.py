"""Tests for the myscheme_schemes catalog API routes (pagination, FTS5 search, filters)."""

from pathlib import Path
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.api import app  # noqa: E402

client = TestClient(app)


def test_catalog_filters_and_pagination():
    r_filters = client.get("/api/catalog/filters")
    assert r_filters.status_code == 200
    fdata = r_filters.json()
    assert fdata["total_schemes"] == 5263
    assert len(fdata["states"]) == 36
    assert len(fdata["categories"]) > 5
    assert len(fdata["ministries"]) > 5

    r_p1 = client.get("/api/catalog/schemes?page=1&page_size=20")
    assert r_p1.status_code == 200
    p1 = r_p1.json()
    assert p1["total"] == 5263
    assert len(p1["items"]) == 20
    assert p1["page"] == 1

    r_p2 = client.get("/api/catalog/schemes?page=2&page_size=20")
    assert r_p2.status_code == 200
    p2 = r_p2.json()
    assert len(p2["items"]) == 20
    assert p1["items"][0]["slug"] != p2["items"][0]["slug"]


def test_catalog_search_and_detail_route():
    r_q = client.get("/api/catalog/schemes?q=scholarship&page=1")
    assert r_q.status_code == 200
    qdata = r_q.json()
    assert qdata["total"] > 0
    slug = qdata["items"][0]["slug"]

    r_det = client.get(f"/api/catalog/schemes/{slug}")
    assert r_det.status_code == 200
    det = r_det.json()
    assert det["slug"] == slug
    assert det["url"].startswith("https://www.myscheme.gov.in/schemes/")
    assert "eligibility" in det
    assert "documents_text" in det
    assert "fetched_at" in det

    r_404 = client.get("/api/catalog/schemes/nonexistent-slug-xyz-999")
    assert r_404.status_code == 404


def test_catalog_spa_routes():
    assert client.get("/catalog").status_code == 200
    assert client.get("/catalog/pm-vikas").status_code == 200
