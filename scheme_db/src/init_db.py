"""Initialize the local SQLite database for Indian government schemes."""

from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "schemes.db"

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    base_url TEXT,
    terms_url TEXT,
    license_note TEXT,
    access_method TEXT,
    authorised INTEGER DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS schemes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    source_key TEXT NOT NULL,
    name TEXT NOT NULL,
    level TEXT CHECK(level IS NULL OR level IN ('Central', 'State', 'UT')),
    state TEXT,
    ministry_department TEXT,
    category TEXT,
    tags TEXT,
    target_groups TEXT,
    description TEXT,
    benefits TEXT,
    eligibility TEXT,
    exclusions TEXT,
    application_process TEXT,
    documents_required TEXT,
    official_url TEXT,
    source_url TEXT,
    source_last_updated TEXT,
    fetched_at TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    raw_path TEXT,
    status TEXT DEFAULT 'active',
    verified INTEGER DEFAULT 0,
    UNIQUE(source_id, source_key)
);

CREATE TABLE IF NOT EXISTS scheme_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scheme_id INTEGER NOT NULL REFERENCES schemes(id) ON DELETE CASCADE,
    document_name TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS scheme_faqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scheme_id INTEGER NOT NULL REFERENCES schemes(id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    answer TEXT
);

CREATE TABLE IF NOT EXISTS eligibility_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scheme_id INTEGER NOT NULL REFERENCES schemes(id) ON DELETE CASCADE,
    field TEXT,
    operator TEXT,
    value TEXT,
    raw_text TEXT,
    verified INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS source_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scheme_id INTEGER REFERENCES schemes(id) ON DELETE SET NULL,
    url TEXT NOT NULL,
    local_path TEXT,
    text TEXT,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fetch_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    key_or_url TEXT NOT NULL,
    status_code INTEGER,
    ok INTEGER NOT NULL,
    error TEXT,
    fetched_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_schemes_level_state ON schemes(level, state);
CREATE INDEX IF NOT EXISTS idx_schemes_category ON schemes(category);
CREATE INDEX IF NOT EXISTS idx_schemes_content_hash ON schemes(content_hash);

CREATE VIRTUAL TABLE IF NOT EXISTS schemes_fts USING fts5(
    name,
    description,
    eligibility,
    benefits,
    content='schemes',
    content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS schemes_ai AFTER INSERT ON schemes BEGIN
    INSERT INTO schemes_fts(rowid, name, description, eligibility, benefits)
    VALUES (new.id, new.name, new.description, new.eligibility, new.benefits);
END;

CREATE TRIGGER IF NOT EXISTS schemes_ad AFTER DELETE ON schemes BEGIN
    INSERT INTO schemes_fts(schemes_fts, rowid, name, description, eligibility, benefits)
    VALUES ('delete', old.id, old.name, old.description, old.eligibility, old.benefits);
END;

CREATE TRIGGER IF NOT EXISTS schemes_au AFTER UPDATE ON schemes BEGIN
    INSERT INTO schemes_fts(schemes_fts, rowid, name, description, eligibility, benefits)
    VALUES ('delete', old.id, old.name, old.description, old.eligibility, old.benefits);
    INSERT INTO schemes_fts(rowid, name, description, eligibility, benefits)
    VALUES (new.id, new.name, new.description, new.eligibility, new.benefits);
END;
"""


def init_db(db_path: Path = DB_PATH) -> list[str]:
    """Create schema and return table names."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        return [r[0] for r in rows]
    finally:
        conn.close()


if __name__ == "__main__":
    tables = init_db()
    print(", ".join(tables))
