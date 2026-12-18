"""Idempotent v2 database migration: provenance columns, variables table, and scheme_rule_sets."""

import json
from pathlib import Path
import sqlite3
import sys

ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = ROOT_DIR / "data" / "schemes.db"
VARIABLES_PATH = ROOT_DIR / "variables.json"

STATE_CODE_MAP = {
    "meghalaya": "ML",
    "assam": "AS",
    "delhi": "DL",
    "karnataka": "KA",
    "maharashtra": "MH",
    "uttar pradesh": "UP",
    "north eastern region": "NER",
}


def _existing_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def migrate(db_path: Path = DEFAULT_DB_PATH, variables_path: Path = VARIABLES_PATH) -> dict[str, int]:
    """Apply idempotent v2 schema updates, populate provenance columns, and sync variables."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")

        cols = _existing_columns(conn, "schemes")
        if "state_code" not in cols:
            conn.execute("ALTER TABLE schemes ADD COLUMN state_code TEXT;")
        if "official_apply_url" not in cols:
            conn.execute("ALTER TABLE schemes ADD COLUMN official_apply_url TEXT;")
        if "last_verified_at" not in cols:
            conn.execute("ALTER TABLE schemes ADD COLUMN last_verified_at TEXT;")

        # Populate state_code, official_apply_url, and last_verified_at from existing columns
        rows = conn.execute(
            "SELECT id, level, state, official_url, source_last_updated, fetched_at FROM schemes"
        ).fetchall()
        updated_schemes = 0
        for r in rows:
            st = (r["state"] or "").strip()
            st_code = STATE_CODE_MAP.get(st.lower()) if st else None
            off_url = (r["official_url"] or "").strip() or "NEEDS_USER_INPUT"
            ver_date = ((r["source_last_updated"] or r["fetched_at"]) or "")[:10] or None
            conn.execute(
                """
                UPDATE schemes
                SET state_code = ?,
                    official_apply_url = ?,
                    last_verified_at = ?
                WHERE id = ?
                """,
                (st_code, off_url, ver_date, r["id"]),
            )
            updated_schemes += 1

        # Create canonical variables table
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS variables (
                name TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                type TEXT NOT NULL,
                unit TEXT,
                allowed_values_json TEXT,
                tier TEXT NOT NULL,
                show_if_json TEXT,
                allow_prefer_not_to_say INTEGER NOT NULL,
                help_text TEXT NOT NULL,
                used_by_schemes_json TEXT NOT NULL
            );
            """
        )

        # Create scheme_rule_sets table (keeping existing eligibility_rules intact)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scheme_rule_sets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scheme_id INTEGER NOT NULL REFERENCES schemes(id) ON DELETE CASCADE,
                rule_version INTEGER NOT NULL DEFAULT 1,
                rules_json TEXT NOT NULL,
                source_url TEXT,
                last_verified_at TEXT,
                is_verified INTEGER NOT NULL DEFAULT 0,
                verification_notes TEXT,
                UNIQUE(scheme_id, rule_version)
            );
            """
        )

        # Sync variables.json -> variables table
        synced_vars = 0
        if variables_path.exists():
            data = json.loads(variables_path.read_text(encoding="utf-8"))
            var_list = data.get("variables", [])
            names = [v["name"] for v in var_list]
            if names:
                placeholders = ", ".join("?" for _ in names)
                conn.execute(f"DELETE FROM variables WHERE name NOT IN ({placeholders})", names)
            else:
                conn.execute("DELETE FROM variables")
            for v in var_list:
                conn.execute(
                    """
                    INSERT INTO variables (
                        name, label, type, unit, allowed_values_json, tier,
                        show_if_json, allow_prefer_not_to_say, help_text, used_by_schemes_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        label = excluded.label,
                        type = excluded.type,
                        unit = excluded.unit,
                        allowed_values_json = excluded.allowed_values_json,
                        tier = excluded.tier,
                        show_if_json = excluded.show_if_json,
                        allow_prefer_not_to_say = excluded.allow_prefer_not_to_say,
                        help_text = excluded.help_text,
                        used_by_schemes_json = excluded.used_by_schemes_json
                    """,
                    (
                        v["name"],
                        v["label"],
                        v["type"],
                        v.get("unit"),
                        json.dumps(v["allowed_values"], ensure_ascii=False)
                        if v.get("allowed_values") is not None
                        else None,
                        v["tier"],
                        json.dumps(v["show_if"], ensure_ascii=False)
                        if v.get("show_if") is not None
                        else None,
                        1 if v.get("allow_prefer_not_to_say", True) else 0,
                        v["help_text"],
                        json.dumps(v.get("used_by_schemes", []), ensure_ascii=False),
                    ),
                )
                synced_vars += 1

        conn.commit()
        return {"updated_schemes": updated_schemes, "synced_variables": synced_vars}
    finally:
        conn.close()


if __name__ == "__main__":
    db_arg = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DB_PATH
    result = migrate(db_arg)
    print(json.dumps(result))
