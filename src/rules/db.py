"""Additive, re-runnable SQLite schema for structured eligibility rules (A3)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent.parent / "scheme_db" / "data" / "schemes.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS scheme_rules (
    slug TEXT PRIMARY KEY,
    rules_json TEXT,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK(status IN ('pending', 'no_rules', 'auto', 'needs_review', 'verified', 'rejected', 'failed')),
    open_items_json TEXT NOT NULL DEFAULT '[]',
    preferences_json TEXT NOT NULL DEFAULT '[]',
    prompt_version TEXT,
    model TEXT,
    text_hash TEXT,
    extracted_at TEXT,
    notes TEXT,
    verified_by TEXT,
    verified_at TEXT
);

CREATE TABLE IF NOT EXISTS extraction_cache (
    cache_key TEXT PRIMARY KEY,
    raw_response TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rule_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL,
    event TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sr_status ON scheme_rules(status);
CREATE INDEX IF NOT EXISTS idx_ra_slug ON rule_audit(slug);
"""


def migrate(db_path: Path = DEFAULT_DB_PATH) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


def audit(conn: sqlite3.Connection, slug: str, event: str, detail: dict[str, Any] | None = None) -> None:
    conn.execute(
        "INSERT INTO rule_audit (slug, event, detail_json, at) VALUES (?, ?, ?, ?)",
        (slug, event, json.dumps(detail or {}, ensure_ascii=False), datetime.now(timezone.utc).isoformat()),
    )
