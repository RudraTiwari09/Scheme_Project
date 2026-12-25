"""Re-runnable importer for collected myScheme JSONL files into scheme_db/data/schemes.db.

Preserves all legacy rows in `schemes` (flags them source='legacy') and never modifies
existing `scheme_rule_sets`. Stores collected schemes in `myscheme_schemes` + FTS5 index.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.states import split_and_normalize_states  # noqa: E402

DEFAULT_DB_PATH = PROJECT_ROOT / "scheme_db" / "data" / "schemes.db"
DEFAULT_ELIG_JSONL = PROJECT_ROOT / "schemes_eligibility.jsonl"
DEFAULT_DOCS_JSONL = PROJECT_ROOT / "schemes_documents.jsonl"

MYSCHEME_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS myscheme_schemes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    scheme_id TEXT,
    name TEXT NOT NULL,
    short_title TEXT,
    level TEXT,
    states TEXT NOT NULL DEFAULT '[]',
    states_text TEXT NOT NULL DEFAULT '',
    ministry TEXT,
    department TEXT,
    categories TEXT NOT NULL DEFAULT '[]',
    categories_text TEXT NOT NULL DEFAULT '',
    target_beneficiaries TEXT NOT NULL DEFAULT '[]',
    tags TEXT NOT NULL DEFAULT '[]',
    tags_text TEXT NOT NULL DEFAULT '',
    brief_description TEXT NOT NULL DEFAULT '',
    eligibility TEXT NOT NULL DEFAULT '',
    exclusions TEXT NOT NULL DEFAULT '',
    documents_text TEXT NOT NULL DEFAULT '',
    age_ranges TEXT,
    close_date TEXT,
    url TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'myscheme_api'
);

CREATE INDEX IF NOT EXISTS idx_ms_level ON myscheme_schemes(level);
CREATE INDEX IF NOT EXISTS idx_ms_states_text ON myscheme_schemes(states_text);
CREATE INDEX IF NOT EXISTS idx_ms_ministry ON myscheme_schemes(ministry);
CREATE INDEX IF NOT EXISTS idx_ms_categories_text ON myscheme_schemes(categories_text);
CREATE INDEX IF NOT EXISTS idx_ms_source ON myscheme_schemes(source);

CREATE VIRTUAL TABLE IF NOT EXISTS myscheme_schemes_fts USING fts5(
    slug UNINDEXED,
    name,
    brief_description,
    eligibility,
    exclusions,
    ministry,
    categories_text,
    tags_text
);
"""


def _text_or_label(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, dict):
        return str(val.get("label") or val.get("name") or json.dumps(val, ensure_ascii=False)).strip() or None
    if isinstance(val, list):
        parts = [_text_or_label(x) for x in val]
        joined = ", ".join(p for p in parts if p)
        return joined or None
    s = str(val).strip()
    return s or None


def _str_list(val: Any) -> list[str]:
    if isinstance(val, list):
        out = []
        for x in val:
            txt = _text_or_label(x)
            if txt:
                out.append(txt)
        return out
    txt = _text_or_label(val)
    return [txt] if txt else []


def _ensure_legacy_source_flag(conn: sqlite3.Connection) -> int:
    """Add `source` column to legacy `schemes` table if missing and flag rows as 'legacy'."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(schemes)").fetchall()}
    if "source" not in cols:
        conn.execute("ALTER TABLE schemes ADD COLUMN source TEXT NOT NULL DEFAULT 'legacy'")
    conn.execute("UPDATE schemes SET source = 'legacy' WHERE source IS NULL OR source = ''")
    return conn.execute("SELECT COUNT(*) FROM schemes WHERE source = 'legacy'").fetchone()[0]


def import_myscheme_data(
    db_path: Path = DEFAULT_DB_PATH,
    elig_jsonl: Path = DEFAULT_ELIG_JSONL,
    docs_jsonl: Path = DEFAULT_DOCS_JSONL,
) -> dict[str, Any]:
    if not elig_jsonl.exists():
        raise FileNotFoundError(f"Missing eligibility file: {elig_jsonl}")

    fallback_fetched = datetime.fromtimestamp(elig_jsonl.stat().st_mtime, tz=timezone.utc).date().isoformat()

    docs_map: dict[str, str] = {}
    docs_loaded = 0
    if docs_jsonl.exists():
        with docs_jsonl.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                slug = str(rec.get("slug") or "").strip()
                if not slug:
                    continue
                docs_map[slug] = str(rec.get("documents_text") or "")
                docs_loaded += 1

    # Dedupe by slug (last record wins if duplicates appear)
    records_by_slug: dict[str, dict[str, Any]] = {}
    raw_lines = 0
    dupes_skipped = 0
    with elig_jsonl.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            raw_lines += 1
            rec = json.loads(line)
            slug = str(rec.get("slug") or "").strip()
            if not slug:
                continue
            if slug in records_by_slug:
                dupes_skipped += 1
            records_by_slug[slug] = rec

    conn = sqlite3.connect(db_path)
    try:
        legacy_count = _ensure_legacy_source_flag(conn)
        conn.executescript(MYSCHEME_SCHEMA_SQL)

        unmatched_states: set[str] = set()
        states_found: set[str] = set()
        with_docs = 0

        for slug, r in records_by_slug.items():
            norm_states, unmatched = split_and_normalize_states(r.get("states"))
            for u in unmatched:
                unmatched_states.add(u)
            for s in norm_states:
                states_found.add(s)

            cats = _str_list(r.get("categories"))
            targets = _str_list(r.get("target_beneficiaries"))
            tags = _str_list(r.get("tags"))
            doc_text = docs_map.get(slug, str(r.get("documents_text") or ""))
            if doc_text.strip():
                with_docs += 1

            age_ranges_raw = r.get("age_ranges")
            age_ranges_json = json.dumps(age_ranges_raw, ensure_ascii=False) if age_ranges_raw is not None else None
            fetched_at = str(r.get("fetched_at") or fallback_fetched)
            url = str(r.get("url") or f"https://www.myscheme.gov.in/schemes/{slug}")

            conn.execute(
                """INSERT INTO myscheme_schemes (
                     slug, scheme_id, name, short_title, level,
                     states, states_text, ministry, department,
                     categories, categories_text, target_beneficiaries,
                     tags, tags_text, brief_description, eligibility,
                     exclusions, documents_text, age_ranges, close_date,
                     url, fetched_at, source
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'myscheme_api')
                   ON CONFLICT(slug) DO UPDATE SET
                     scheme_id=excluded.scheme_id,
                     name=excluded.name,
                     short_title=excluded.short_title,
                     level=excluded.level,
                     states=excluded.states,
                     states_text=excluded.states_text,
                     ministry=excluded.ministry,
                     department=excluded.department,
                     categories=excluded.categories,
                     categories_text=excluded.categories_text,
                     target_beneficiaries=excluded.target_beneficiaries,
                     tags=excluded.tags,
                     tags_text=excluded.tags_text,
                     brief_description=excluded.brief_description,
                     eligibility=excluded.eligibility,
                     exclusions=excluded.exclusions,
                     documents_text=excluded.documents_text,
                     age_ranges=excluded.age_ranges,
                     close_date=excluded.close_date,
                     url=excluded.url,
                     fetched_at=excluded.fetched_at,
                     source='myscheme_api'
                """,
                (
                    slug,
                    _text_or_label(r.get("scheme_id")),
                    str(r.get("name") or slug).strip(),
                    _text_or_label(r.get("short_title")),
                    _text_or_label(r.get("level")),
                    json.dumps(norm_states, ensure_ascii=False),
                    " | ".join(norm_states),
                    _text_or_label(r.get("ministry")),
                    _text_or_label(r.get("department")),
                    json.dumps(cats, ensure_ascii=False),
                    " | ".join(cats),
                    json.dumps(targets, ensure_ascii=False),
                    json.dumps(tags, ensure_ascii=False),
                    " | ".join(tags),
                    str(r.get("brief_description") or ""),
                    str(r.get("eligibility") or ""),
                    str(r.get("exclusions") or ""),
                    doc_text,
                    age_ranges_json,
                    _text_or_label(r.get("close_date")),
                    url,
                    fetched_at,
                ),
            )

        # Rebuild FTS5 cleanly so re-runs never duplicate rows
        conn.execute("DELETE FROM myscheme_schemes_fts")
        conn.execute(
            """INSERT INTO myscheme_schemes_fts (
                 slug, name, brief_description, eligibility, exclusions,
                 ministry, categories_text, tags_text
               )
               SELECT slug, name, brief_description, eligibility, exclusions,
                      COALESCE(ministry, ''), categories_text, tags_text
               FROM myscheme_schemes"""
        )

        total_in_table = conn.execute("SELECT COUNT(*) FROM myscheme_schemes").fetchone()[0]
        rule_sets_count = conn.execute("SELECT COUNT(*) FROM scheme_rule_sets").fetchone()[0]
        conn.commit()
    finally:
        conn.close()

    return {
        "raw_eligibility_lines": raw_lines,
        "dupes_skipped": dupes_skipped,
        "docs_records_read": docs_loaded,
        "imported_total": total_in_table,
        "with_documents_text": with_docs,
        "legacy_rows_flagged": legacy_count,
        "rule_sets_untouched": rule_sets_count,
        "states_found_count": len(states_found),
        "unmatched_states": sorted(unmatched_states),
        "fallback_fetched_at": fallback_fetched,
    }


def main() -> None:
    stats = import_myscheme_data()
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
