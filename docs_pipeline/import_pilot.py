"""Load pilot_documents.json into the DB, normalizing names via document_aliases.

Supports both legacy records (required_documents / optional_documents) and v2
extraction_prompt.md records (supporting_documents, forms, identifiers).

Usage: python import_pilot.py scheme.db pilot_documents.json
"""

from datetime import date
import json
from pathlib import Path
import re
import sqlite3
import sys


def classify(name: str) -> str:
    n = name.lower()
    if "form" in n:
        return "form"
    if re.search(r"(registration|account|reference)\s*(number|no)", n):
        return "identifier"
    return "document"


def split_condition(name: str):
    m = re.search(r"\((for [^)]+)\)", name, re.I)
    cond = m.group(1) if m else None
    clean = re.sub(r"\s*\([^)]*\)", "", name).strip()
    return clean, cond


def lookup(cur, clean: str):
    row = cur.execute(
        "SELECT doc_id FROM document_aliases WHERE alias=?",
        (clean.lower(),),
    ).fetchone()
    return row[0] if row else None


def iter_normalized_items(rec: dict):
    """Yield (raw_name, item_type, requirement_type, condition_note) from v1 or v2 record."""
    if "supporting_documents" in rec or "forms" in rec or "identifiers" in rec:
        for obj in rec.get("supporting_documents", []):
            raw = obj["name"]
            clean, parsed_cond = split_condition(raw)
            cond = obj.get("condition") or parsed_cond
            req = obj.get("requirement") or ("conditional" if cond else "required")
            yield raw, "document", req, cond
        for f in rec.get("forms", []):
            clean, cond = split_condition(f)
            yield f, "form", "conditional" if cond else "required", cond
        for ident in rec.get("identifiers", []):
            clean, cond = split_condition(ident)
            yield ident, "identifier", "conditional" if cond else "required", cond
    else:
        for d in rec.get("required_documents", []):
            clean, cond = split_condition(d)
            yield d, classify(clean), "conditional" if cond else "required", cond
        for d in rec.get("optional_documents", []):
            clean, cond = split_condition(d)
            yield d, classify(clean), "conditional" if cond else "optional", cond


def main(db_path: str, json_path: str):
    schema_path = Path(__file__).resolve().parent / "schema.sql"
    con = sqlite3.connect(db_path)
    con.executescript(schema_path.read_text(encoding="utf-8"))
    cur = con.cursor()
    cols = {r[1] for r in cur.execute("PRAGMA table_info(scheme_doc_status)").fetchall()}
    if "applicant_level" not in cols:
        cur.execute("ALTER TABLE scheme_doc_status ADD COLUMN applicant_level TEXT")
    if "needs_review" not in cols:
        cur.execute("ALTER TABLE scheme_doc_status ADD COLUMN needs_review INTEGER NOT NULL DEFAULT 0")
    today = date.today().isoformat()
    unmatched = set()

    loaded = json.loads(Path(json_path).read_text(encoding="utf-8"))
    records = loaded["records"] if isinstance(loaded, dict) and "records" in loaded else loaded

    for rec in records:
        sid = rec["scheme_id"]
        state = rec.get("state") or "national"
        items = list(iter_normalized_items(rec))

        # Replace existing rows for (scheme_id, state) so reruns are idempotent
        cur.execute("DELETE FROM scheme_documents WHERE scheme_id=? AND state=?", (sid, state))

        status = "documents_found" if items else "not_published"
        cur.execute(
            """INSERT OR REPLACE INTO scheme_doc_status
               (scheme_id, state, status, official_url, department_contact, notes, applicant_level, needs_review)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                sid,
                state,
                status,
                rec.get("source_url"),
                rec.get("department_contact"),
                rec.get("notes"),
                rec.get("applicant_level"),
                int(bool(rec.get("needs_review"))),
            ),
        )

        for raw, item_type, req, cond in items:
            clean, _ = split_condition(raw)
            doc_id = lookup(cur, clean)
            if doc_id is None and item_type == "document":
                unmatched.add(clean)
            cur.execute(
                """INSERT OR REPLACE INTO scheme_documents
                  (scheme_id, state, item_type, doc_id, raw_name, requirement_type, condition_note,
                   source_url, source_type, evidence_snippet, confidence, needs_review, last_verified)
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    sid,
                    state,
                    item_type,
                    doc_id,
                    raw,
                    req,
                    cond,
                    rec.get("source_url"),
                    rec.get("source_type"),
                    rec.get("evidence_snippet"),
                    rec.get("confidence"),
                    int(bool(rec.get("needs_review"))),
                    today,
                ),
            )
    con.commit()
    con.close()
    print(f"Imported {len(records)} records into {db_path}.")
    if unmatched:
        print("Add aliases / documents for:", *sorted(unmatched), sep="\n  - ")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
