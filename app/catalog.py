"""Read-only SQLite catalog queries against myscheme_schemes in scheme_db/data/schemes.db."""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
import sqlite3
from typing import Any

from app.matcher import NOT_PUBLISHED_TEXT, VERIFY_NOTE
from app.states import is_central_scheme, normalize_state_name

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "scheme_db" / "data" / "schemes.db"


def _ro_conn(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    resolved = db_path.resolve()
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _parse_json_list(raw: Any) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except (TypeError, json.JSONDecodeError):
        return []


def _row_to_summary(r: sqlite3.Row) -> dict[str, Any]:
    states = _parse_json_list(r["states"])
    central = is_central_scheme(r["level"], states)
    docs_raw = (r["documents_text"] or "").strip()
    return {
        "slug": r["slug"],
        "scheme_id": r["scheme_id"],
        "name": r["name"],
        "short_title": r["short_title"],
        "level": r["level"] or "",
        "states": ["All India"] if central else states,
        "is_central": central,
        "ministry": r["ministry"],
        "department": r["department"],
        "categories": _parse_json_list(r["categories"]),
        "brief_description": r["brief_description"] or "",
        "url": r["url"],
        "fetched_at": r["fetched_at"],
        "has_eligibility": bool((r["eligibility"] or "").strip()),
        "has_documents": bool(docs_raw),
    }


def _row_to_detail(r: sqlite3.Row) -> dict[str, Any]:
    out = _row_to_summary(r)
    docs_raw = (r["documents_text"] or "").strip()
    out.update(
        {
            "target_beneficiaries": _parse_json_list(r["target_beneficiaries"]),
            "tags": _parse_json_list(r["tags"]),
            "eligibility": r["eligibility"] or "",
            "exclusions": r["exclusions"] or "",
            "documents_text": docs_raw if docs_raw else NOT_PUBLISHED_TEXT,
            "documents_missing": not bool(docs_raw),
            "age_ranges": json.loads(r["age_ranges"]) if r["age_ranges"] else None,
            "close_date": r["close_date"],
            "verify_note": VERIFY_NOTE,
        }
    )
    return out


def get_catalog_filters(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    if not db_path.exists():
        return {
            "total_schemes": 0,
            "has_documents_count": 0,
            "states": [],
            "categories": [],
            "levels": [],
            "ministries": [],
        }
    conn = _ro_conn(db_path)
    try:
        total = conn.execute(
            "SELECT COUNT(*) FROM myscheme_schemes WHERE source = 'myscheme_api'"
        ).fetchone()[0]
        has_docs = conn.execute(
            "SELECT COUNT(*) FROM myscheme_schemes WHERE source = 'myscheme_api' AND TRIM(documents_text) != ''"
        ).fetchone()[0]
        levels = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT level FROM myscheme_schemes WHERE source = 'myscheme_api' AND level IS NOT NULL AND level != '' ORDER BY level"
            ).fetchall()
        ]
        ministries = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT ministry FROM myscheme_schemes WHERE source = 'myscheme_api' AND ministry IS NOT NULL AND TRIM(ministry) != '' ORDER BY ministry"
            ).fetchall()
        ]
        states_set: set[str] = set()
        cats_set: set[str] = set()
        for r in conn.execute(
            "SELECT states, categories FROM myscheme_schemes WHERE source = 'myscheme_api'"
        ).fetchall():
            for st in _parse_json_list(r["states"]):
                if st and st.upper() != "ALL":
                    states_set.add(st)
            cats_set.update(_parse_json_list(r["categories"]))
        return {
            "total_schemes": total,
            "has_documents_count": has_docs,
            "states": sorted(states_set),
            "categories": sorted(cats_set),
            "levels": levels,
            "ministries": ministries,
        }
    finally:
        conn.close()


def query_catalog_schemes(
    state: str = "",
    category: str = "",
    level: str = "",
    ministry: str = "",
    q: str = "",
    page: int = 1,
    page_size: int = 20,
    db_path: Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    page = max(1, page)
    page_size = max(1, min(page_size, 50))
    if not db_path.exists():
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "total_pages": 0}

    where: list[str] = ["s.source = 'myscheme_api'"]
    params: list[Any] = []

    if state.strip():
        canon, _ = normalize_state_name(state.strip())
        if canon and canon != "ALL":
            where.append("(s.states LIKE ? OR s.states LIKE '%\"ALL\"%' OR LOWER(COALESCE(s.level, '')) = 'central')")
            params.append(f'%"{canon}"%')
        elif canon == "ALL":
            where.append("(s.states LIKE '%\"ALL\"%' OR LOWER(COALESCE(s.level, '')) = 'central')")

    if category.strip():
        where.append("s.categories LIKE ?")
        params.append(f'%"{category.strip()}"%')

    if level.strip():
        where.append("LOWER(COALESCE(s.level, '')) = ?")
        params.append(level.strip().lower())

    if ministry.strip():
        where.append("LOWER(COALESCE(s.ministry, '')) = ?")
        params.append(ministry.strip().lower())

    tokens = re.findall(r"[A-Za-z0-9]+", q.strip())
    if tokens:
        fts_query = " AND ".join(f'"{t}"*' for t in tokens)
        where.append("s.slug IN (SELECT slug FROM myscheme_schemes_fts WHERE myscheme_schemes_fts MATCH ?)")
        params.append(fts_query)

    where_sql = "WHERE " + " AND ".join(where)
    conn = _ro_conn(db_path)
    try:
        total = conn.execute(f"SELECT COUNT(*) FROM myscheme_schemes s {where_sql}", params).fetchone()[0]
        total_pages = math.ceil(total / page_size) if total else 0
        offset = (page - 1) * page_size
        rows = conn.execute(
            f"""SELECT s.*
                FROM myscheme_schemes s
                {where_sql}
                ORDER BY s.name COLLATE NOCASE ASC
                LIMIT ? OFFSET ?""",
            [*params, page_size, offset],
        ).fetchall()
        return {
            "items": [_row_to_summary(r) for r in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }
    finally:
        conn.close()


def get_catalog_scheme(slug: str, db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    if not db_path.exists():
        return None
    conn = _ro_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM myscheme_schemes WHERE slug = ? AND source = 'myscheme_api'",
            (slug,),
        ).fetchone()
        return _row_to_detail(row) if row else None
    finally:
        conn.close()
