"""Unit tests for authorized myScheme API/mock connector (zero live network calls)."""

import json
from pathlib import Path
import shutil
import sqlite3
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEME_DB_DIR = PROJECT_ROOT / "scheme_db"
sys.path.insert(0, str(SCHEME_DB_DIR / "src"))

import extract_myscheme_authorized as mod  # noqa: E402

DB_PATH = SCHEME_DB_DIR / "data" / "schemes.db"


def test_blocks_when_not_authorized(tmp_path: Path):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"myscheme_authorised": False, "authorisation_ref": ""}), encoding="utf-8")

    with pytest.raises(PermissionError, match="Blocked"):
        mod.run_extraction(
            mode="api",
            config_path=cfg,
            raw_dir=tmp_path / "raw",
            query="scholarship",
            size=5,
            lang="en",
        )


def test_blocks_when_api_env_missing(tmp_path: Path, monkeypatch):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"myscheme_authorised": True, "authorisation_ref": "TEST-REF"}), encoding="utf-8")
    monkeypatch.delenv("MYSCHEME_API_URL", raising=False)
    monkeypatch.delenv("MYSCHEME_API_KEY", raising=False)

    with pytest.raises(EnvironmentError):
        mod.run_extraction(
            mode="api",
            config_path=cfg,
            raw_dir=tmp_path / "raw",
            query="scholarship",
            size=5,
            lang="en",
        )


def test_mock_success_extracts_and_hashes(tmp_path: Path):
    mock_payload = {
        "status": "Success",
        "statusCode": 200,
        "errorDescription": "",
        "data": [
            {"slug": "sample-scholarship-scheme", "schemeName": "Sample Scholarship", "level": "Central"},
            {"slug": "sample-farmer-scheme", "schemeName": "Sample Farmer Aid", "level": "State"},
        ],
    }
    mock_file = tmp_path / "mock_200.json"
    mock_file.write_text(json.dumps(mock_payload), encoding="utf-8")

    temp_db = tmp_path / "schemes_test.db"
    shutil.copy2(DB_PATH, temp_db)

    result = mod.run_extraction(
        mode="mock",
        config_path=tmp_path / "config.json",
        raw_dir=tmp_path / "raw",
        query="scholarship",
        size=10,
        lang="en",
        mock_file=mock_file,
        db_path=temp_db,
    )

    assert result["ok"] is True
    assert result["record_count"] == 2
    assert len(result["content_hash"]) == 64
    assert Path(result["raw_path"]).exists()
    assert "slug" in result["sample_keys"]

    conn = sqlite3.connect(temp_db)
    try:
        logged = conn.execute(
            "SELECT ok, status_code, key_or_url FROM fetch_log ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert logged == (1, 200, "mock:mock_200.json")
    finally:
        conn.close()


def test_mock_403_envelope_fails_loudly_and_saves_raw(tmp_path: Path):
    mock_payload = {
        "status": "Failure",
        "statusCode": 403,
        "data": {},
        "errorDescription": "Forbidden",
    }
    mock_file = tmp_path / "mock_403.json"
    mock_file.write_text(json.dumps(mock_payload), encoding="utf-8")
    raw_dir = tmp_path / "raw"

    with pytest.raises(RuntimeError, match="403"):
        mod.run_extraction(
            mode="mock",
            config_path=tmp_path / "config.json",
            raw_dir=raw_dir,
            query="scholarship",
            size=10,
            lang="en",
            mock_file=mock_file,
        )

    saved = list(raw_dir.glob("*.json"))
    assert len(saved) == 1
    assert json.loads(saved[0].read_text(encoding="utf-8"))["statusCode"] == 403
