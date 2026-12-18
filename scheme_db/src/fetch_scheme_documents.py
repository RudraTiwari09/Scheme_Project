"""Repeatable, polite document-source fetcher, parser, deduplicator, and reporter."""

import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup
import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    BASE_DIR,
    PoliteHttpClient,
    clean_val,
    get_connection,
    load_config,
    save_raw,
    utc_now_iso,
)

DOC_SOURCES_CSV = BASE_DIR / "import" / "scheme_doc_sources.csv"
REPORT_PATH = BASE_DIR / "data" / "doc_ingestion_report.md"


def ensure_scheme_documents_columns(conn: sqlite3.Connection) -> None:
    """Safely add doc_category, source_url, fetched_at, verified columns if missing."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(scheme_documents)").fetchall()}
    if "doc_category" not in cols:
        conn.execute("ALTER TABLE scheme_documents ADD COLUMN doc_category TEXT DEFAULT 'unspecified';")
    if "source_url" not in cols:
        conn.execute("ALTER TABLE scheme_documents ADD COLUMN source_url TEXT;")
    if "fetched_at" not in cols:
        conn.execute("ALTER TABLE scheme_documents ADD COLUMN fetched_at TEXT;")
    if "verified" not in cols:
        conn.execute("ALTER TABLE scheme_documents ADD COLUMN verified INTEGER DEFAULT 0;")
    conn.commit()


def _is_myscheme_url(url: str | None) -> bool:
    if not url:
        return False
    host = urlparse(url).netloc.lower()
    return "myscheme.gov.in" in host


def _myscheme_allowed() -> bool:
    cfg = load_config()
    return bool(cfg.get("myscheme_authorised")) and bool(str(cfg.get("authorisation_ref") or "").strip())


def parse_document_sections(raw_text: str) -> list[dict[str, str | None]]:
    """Parse required and supporting document items verbatim without inventing fields."""
    if not raw_text or not raw_text.strip():
        return []

    current_cat = "unspecified"
    items: list[dict[str, str | None]] = []

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower().rstrip(":")
        if re.match(r"^(required|mandatory)\s+documents?$", low):
            current_cat = "required"
            continue
        if re.match(r"^(supporting|optional|conditional|additional)\s+documents?$", low):
            current_cat = "supporting"
            continue

        # Support inline prefixes like "Required: Aadhaar Card" or "Supporting: BPL Card (if applicable)"
        inline_cat = current_cat
        inline_match = re.match(r"^(required|mandatory|supporting|optional)\s*:\s*(.+)$", line, re.I)
        if inline_match:
            prefix = inline_match.group(1).lower()
            inline_cat = "required" if prefix in ("required", "mandatory") else "supporting"
            line = inline_match.group(2).strip()

        # Split semicolon-separated items if single-line
        sub_parts = [p.strip() for p in line.split(";")] if ";" in line else [line]
        for part in sub_parts:
            cleaned = re.sub(r"^(?:[-•*]|\d+[.)])\s*", "", part).strip()
            if not cleaned:
                continue
            note = None
            if inline_cat == "unspecified" and re.search(r"\b(if applicable|optional|supporting)\b", cleaned, re.I):
                inline_cat = "supporting"
            items.append({"document_name": cleaned, "doc_category": inline_cat, "notes": note})

    return items


def _resolve_scheme_id(conn: sqlite3.Connection, key_or_id: str) -> int | None:
    val = (key_or_id or "").strip()
    if not val:
        return None
    if val.isdigit():
        row = conn.execute("SELECT id FROM schemes WHERE id = ?", (int(val),)).fetchone()
        if row:
            return int(row["id"])
    row = conn.execute("SELECT id FROM schemes WHERE source_key = ? LIMIT 1", (val,)).fetchone()
    return int(row["id"]) if row else None


def _fetch_and_cache_source(
    conn: sqlite3.Connection,
    client: PoliteHttpClient,
    scheme_id: int,
    url: str,
    is_pdf: bool,
    skipped_log: list[str],
    needs_ocr_list: list[str],
    blocked_list: list[str],
) -> str | None:
    """Fetch a permitted URL into raw/doc_sources/ and source_documents (cache-first)."""
    if _is_myscheme_url(url) and not _myscheme_allowed():
        skipped_log.append(f"scheme_id={scheme_id}: {url} (myScheme skipped: not authorised per R3)")
        return None

    existing = conn.execute(
        "SELECT text FROM source_documents WHERE scheme_id = ? AND url = ? ORDER BY id DESC LIMIT 1",
        (scheme_id, url),
    ).fetchone()
    if existing and existing["text"]:
        if existing["text"] == "needs_ocr":
            needs_ocr_list.append(f"scheme_id={scheme_id}: {url}")
            return None
        return str(existing["text"])

    key = hashlib.sha256(f"{scheme_id}|{url}".encode("utf-8")).hexdigest()[:24]
    try:
        resp = client.get(url, check_robots_first=True)
        if not resp.ok:
            blocked_list.append(f"scheme_id={scheme_id}: {url} (HTTP {resp.status_code})")
            return None
        ext = "pdf" if is_pdf or url.lower().endswith(".pdf") or "pdf" in resp.headers.get("Content-Type", "").lower() else "html"
        raw_rel = save_raw("doc_sources", key, resp.content, ext)
        raw_file = BASE_DIR / raw_rel

        if ext == "pdf":
            with pdfplumber.open(raw_file) as pdf:
                text = "\n".join(page.extract_text() or "" for page in pdf.pages).strip()
            if not text:
                text = "needs_ocr"
                needs_ocr_list.append(f"scheme_id={scheme_id}: {url}")
        else:
            soup = BeautifulSoup(resp.text, "lxml")
            text = soup.get_text("\n", strip=True)

        conn.execute(
            "INSERT INTO source_documents (scheme_id, url, local_path, text, fetched_at) VALUES (?, ?, ?, ?, ?)",
            (scheme_id, url, raw_rel, text, utc_now_iso()),
        )
        conn.commit()
        return None if text == "needs_ocr" else text
    except Exception as exc:
        blocked_list.append(f"scheme_id={scheme_id}: {url} ({exc})")
        return None


def deduplicate_scheme_documents(conn: sqlite3.Connection) -> int:
    """Remove exact duplicate document rows per scheme while preserving distinct categories/notes."""
    rows = conn.execute(
        "SELECT id, scheme_id, document_name, COALESCE(doc_category, 'unspecified') AS doc_category, notes FROM scheme_documents ORDER BY id"
    ).fetchall()
    seen: set[tuple[int, str, str]] = set()
    to_delete: list[int] = []
    for r in rows:
        key = (
            int(r["scheme_id"]),
            re.sub(r"\s+", " ", (r["document_name"] or "").strip()).lower(),
            (r["doc_category"] or "unspecified").lower(),
        )
        if key in seen:
            to_delete.append(int(r["id"]))
        else:
            seen.add(key)
    if to_delete:
        placeholders = ", ".join("?" for _ in to_delete)
        conn.execute(f"DELETE FROM scheme_documents WHERE id IN ({placeholders})", to_delete)
        conn.commit()
    return len(to_delete)


def run_ingestion(
    db_path: Path | None = None,
    csv_path: Path = DOC_SOURCES_CSV,
    report_path: Path = REPORT_PATH,
) -> dict[str, Any]:
    """Ingest document sources from CSV / DB official_url / source_documents and generate report."""
    conn = get_connection(db_path) if db_path else get_connection()
    client = PoliteHttpClient()
    ensure_scheme_documents_columns(conn)

    skipped_log: list[str] = []
    needs_ocr_list: list[str] = []
    blocked_list: list[str] = []
    added_per_scheme: dict[int, int] = {}

    try:
        # 1. Process scheme_doc_sources.csv if present
        if csv_path.exists():
            with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    sid = _resolve_scheme_id(conn, row.get("scheme_key_or_id", ""))
                    if sid is None:
                        continue
                    src_url = clean_val(row.get("source_url"))
                    pdf_url = clean_val(row.get("pdf_url"))
                    raw_doc_text = clean_val(row.get("raw_doc_text"))
                    src_type = clean_val(row.get("source_type")) or "csv"
                    now_ts = utc_now_iso()

                    collected_texts: list[tuple[str, str | None]] = []
                    if raw_doc_text:
                        collected_texts.append((raw_doc_text, src_url or pdf_url or f"local:{src_type}"))
                    if pdf_url:
                        txt = _fetch_and_cache_source(conn, client, sid, pdf_url, True, skipped_log, needs_ocr_list, blocked_list)
                        if txt:
                            collected_texts.append((txt, pdf_url))
                    if src_url:
                        txt = _fetch_and_cache_source(conn, client, sid, src_url, False, skipped_log, needs_ocr_list, blocked_list)
                        if txt:
                            collected_texts.append((txt, src_url))

                    for txt, ref_url in collected_texts:
                        parsed = parse_document_sections(txt)
                        for item in parsed:
                            conn.execute(
                                """
                                INSERT INTO scheme_documents (scheme_id, document_name, doc_category, notes, source_url, fetched_at, verified)
                                VALUES (?, ?, ?, ?, ?, ?, 0)
                                """,
                                (
                                    sid,
                                    item["document_name"],
                                    item["doc_category"],
                                    item["notes"],
                                    ref_url,
                                    now_ts,
                                ),
                            )
                            added_per_scheme[sid] = added_per_scheme.get(sid, 0) + 1
                        conn.commit()

        # 2. Check existing schemes.official_url (skip myScheme unless authorised)
        off_rows = conn.execute(
            "SELECT id, official_url FROM schemes WHERE official_url IS NOT NULL AND TRIM(official_url) != ''"
        ).fetchall()
        for r in off_rows:
            sid = int(r["id"])
            off_url = str(r["official_url"]).strip()
            txt = _fetch_and_cache_source(conn, client, sid, off_url, False, skipped_log, needs_ocr_list, blocked_list)
            if txt:
                for item in parse_document_sections(txt):
                    conn.execute(
                        """
                        INSERT INTO scheme_documents (scheme_id, document_name, doc_category, notes, source_url, fetched_at, verified)
                        VALUES (?, ?, ?, ?, ?, ?, 0)
                        """,
                        (sid, item["document_name"], item["doc_category"], item["notes"], off_url, utc_now_iso()),
                    )
                    added_per_scheme[sid] = added_per_scheme.get(sid, 0) + 1
                conn.commit()

        # 3. Sync schemes.documents_required if empty for schemes that now have scheme_documents rows
        for sid in added_per_scheme:
            cur = conn.execute("SELECT documents_required FROM schemes WHERE id = ?", (sid,)).fetchone()
            if cur and not (cur["documents_required"] or "").strip():
                docs = conn.execute(
                    "SELECT document_name FROM scheme_documents WHERE scheme_id = ? ORDER BY id", (sid,)
                ).fetchall()
                if docs:
                    conn.execute(
                        "UPDATE schemes SET documents_required = ? WHERE id = ?",
                        ("\n".join(d["document_name"] for d in docs), sid),
                    )
        conn.commit()

        deduped = deduplicate_scheme_documents(conn)

        # Write completeness report
        total_schemes = conn.execute("SELECT COUNT(*) FROM schemes").fetchone()[0]
        total_doc_rows = conn.execute("SELECT COUNT(*) FROM scheme_documents").fetchone()[0]
        schemes_with_docs = conn.execute(
            """
            SELECT COUNT(DISTINCT s.id)
            FROM schemes s
            LEFT JOIN scheme_documents sd ON sd.scheme_id = s.id
            WHERE (s.documents_required IS NOT NULL AND TRIM(s.documents_required) != '')
               OR sd.id IS NOT NULL
            """
        ).fetchone()[0]
        still_missing = total_schemes - schemes_with_docs
        req_cnt = conn.execute(
            "SELECT COUNT(*) FROM scheme_documents WHERE doc_category = 'required'"
        ).fetchone()[0]
        sup_cnt = conn.execute(
            "SELECT COUNT(*) FROM scheme_documents WHERE doc_category = 'supporting'"
        ).fetchone()[0]

        lines = [
            "# Document Ingestion Report",
            "",
            f"Generated at: `{utc_now_iso()}`",
            "",
            "## Summary",
            "",
            f"- **Total schemes in DB:** {total_schemes}",
            f"- **Schemes with structured documents:** {schemes_with_docs}",
            f"- **Schemes still missing structured document data:** {still_missing}",
            f"- **Total `scheme_documents` rows stored:** {total_doc_rows} (required: {req_cnt}, supporting: {sup_cnt})",
            f"- **Duplicate rows removed:** {deduped}",
            f"- **Skipped URLs (`myscheme` without auth):** {len(skipped_log)}",
            f"- **Blocked / failed URLs:** {len(blocked_list)}",
            f"- **PDFs needing OCR:** {len(needs_ocr_list)}",
            "",
        ]
        if skipped_log:
            lines.extend(["## Skipped URLs", "", *[f"- {x}" for x in skipped_log], ""])
        if blocked_list:
            lines.extend(["## Blocked / Failed URLs", "", *[f"- {x}" for x in blocked_list], ""])
        if needs_ocr_list:
            lines.extend(["## PDFs Needing OCR", "", *[f"- {x}" for x in needs_ocr_list], ""])

        lines.extend([
            "## Per-Scheme Status (Pilot Schemes)",
            "",
            "| ID | Added | Docs Stored | Required | Supporting | Status | Name |",
            "|---:|---:|---:|---:|---:|---|---|",
        ])
        pilot_path = BASE_DIR / "pilot_schemes.json"
        pilot_ids = (
            {s["scheme_id"] for s in json.loads(pilot_path.read_text(encoding="utf-8"))["schemes"]}
            if pilot_path.exists()
            else set()
        )
        for s in conn.execute("SELECT id, name, documents_required, application_process FROM schemes ORDER BY id"):
            sid = int(s["id"])
            if pilot_ids and sid not in pilot_ids:
                continue
            dcnt = conn.execute("SELECT COUNT(*) FROM scheme_documents WHERE scheme_id = ?", (sid,)).fetchone()[0]
            rcnt = conn.execute(
                "SELECT COUNT(*) FROM scheme_documents WHERE scheme_id = ? AND doc_category = 'required'", (sid,)
            ).fetchone()[0]
            scnt = conn.execute(
                "SELECT COUNT(*) FROM scheme_documents WHERE scheme_id = ? AND doc_category = 'supporting'", (sid,)
            ).fetchone()[0]
            st = "HAS_DOCS" if dcnt > 0 else ("PARTIAL_APP_NOTE" if "plain paper" in (s["application_process"] or "").lower() else "MISSING")
            lines.append(f"| {sid} | {added_per_scheme.get(sid, 0)} | {dcnt} | {rcnt} | {scnt} | `{st}` | {s['name']} |")

        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {
            "total_schemes": total_schemes,
            "schemes_with_docs": schemes_with_docs,
            "still_missing": still_missing,
            "total_doc_rows": total_doc_rows,
            "deduped": deduped,
            "skipped": len(skipped_log),
            "blocked": len(blocked_list),
            "needs_ocr": len(needs_ocr_list),
        }
    finally:
        conn.close()


if __name__ == "__main__":
    print(json.dumps(run_ingestion()))
