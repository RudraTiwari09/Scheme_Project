"""Read-only loader for scheme metadata and required/supporting document provenance."""

import json
from pathlib import Path
import re
import sqlite3
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = str(ROOT_DIR / "data" / "schemes.db")
NORM_DB_PATH = ROOT_DIR.parent / "docs_pipeline" / "scheme.db"

APPLICANT_DOC_HINT = re.compile(
    r"(apply in plain paper|societies registration act|against specific proposal|"
    r"online registration|pgs certification|certification charges|organic certification)",
    re.I,
)


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _parse_documents_required_text(raw_text: str | None) -> list[str]:
    if not raw_text:
        return []
    text = raw_text.strip()
    if not text:
        return []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) > 1:
        cleaned = [re.sub(r"^(?:[-•*]|\d+[.)])\s*", "", ln).strip() for ln in lines]
        return [item for item in cleaned if item]
    numbered = re.split(r"(?:^|\s+)\d+[.)]\s+", text)
    numbered = [p.strip(" ;,") for p in numbered if p.strip(" ;,")]
    if len(numbered) > 1:
        return numbered
    if ";" in text:
        parts = [p.strip() for p in text.split(";") if p.strip()]
        if len(parts) > 1:
            return parts
    return [text]


def _extract_doc_info_from_conn(conn: sqlite3.Connection, scheme_row: sqlite3.Row) -> dict[str, Any]:
    """Assemble deduplicated document items and doc_data_status for a scheme row."""
    sid = int(scheme_row["id"])
    scheme_verified = int(scheme_row["verified"] or 0)

    rule_cols = _table_columns(conn, "scheme_rule_sets")
    has_readiness_col = "readiness_notes_json" in rule_cols
    select_rcols = "is_verified, last_verified_at, source_url" + (", readiness_notes_json" if has_readiness_col else "")
    rule_row = conn.execute(
        f"SELECT {select_rcols} FROM scheme_rule_sets WHERE scheme_id = ? AND rule_version = 1",
        (sid,),
    ).fetchone()

    is_rule_verified = int(rule_row["is_verified"]) if rule_row else 0

    items: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    def _add_item(
        doc_name: str,
        notes: str | None,
        source_ref: str,
        verified: int,
        doc_category: str = "unspecified",
        source_url: str | None = None,
        fetched_at: str | None = None,
        is_partial_hint: bool = False,
    ) -> None:
        norm = re.sub(r"\s+", " ", doc_name.strip()).lower()
        cat = (doc_category or "unspecified").lower()
        if not norm or (norm, cat) in seen_keys:
            return
        seen_keys.add((norm, cat))
        items.append(
            {
                "document_name": doc_name.strip(),
                "doc_category": cat,
                "notes": notes.strip() if isinstance(notes, str) and notes.strip() else None,
                "source_ref": source_ref,
                "source_url": source_url,
                "fetched_at": fetched_at,
                "verified": bool(verified),
                "is_partial_hint": is_partial_hint,
            }
        )

    # 1. Structured rows from scheme_documents
    sd_cols = _table_columns(conn, "scheme_documents")
    has_ext_cols = {"doc_category", "source_url", "fetched_at", "verified"}.issubset(sd_cols)
    if has_ext_cols:
        doc_rows = conn.execute(
            "SELECT document_name, doc_category, notes, source_url, fetched_at, verified FROM scheme_documents WHERE scheme_id = ? ORDER BY id",
            (sid,),
        ).fetchall()
        for dr in doc_rows:
            _add_item(
                dr["document_name"],
                dr["notes"],
                "scheme_documents",
                int(dr["verified"] or 0),
                doc_category=dr["doc_category"] or "unspecified",
                source_url=dr["source_url"],
                fetched_at=dr["fetched_at"],
            )
    else:
        doc_rows = conn.execute(
            "SELECT document_name, notes FROM scheme_documents WHERE scheme_id = ? ORDER BY id",
            (sid,),
        ).fetchall()
        for dr in doc_rows:
            _add_item(dr["document_name"], dr["notes"], "scheme_documents", scheme_verified)

    # 2. Text field schemes.documents_required (only add items not already captured with a specific category)
    existing_names = {re.sub(r"\s+", " ", it["document_name"]).lower() for it in items}
    for doc_line in _parse_documents_required_text(scheme_row["documents_required"]):
        if re.sub(r"\s+", " ", doc_line.strip()).lower() not in existing_names:
            _add_item(
                doc_line,
                None,
                "schemes.documents_required",
                scheme_verified,
                source_url=scheme_row["source_url"],
                fetched_at=scheme_row["fetched_at"],
            )

    # 3. Optional readiness_notes_json from scheme_rule_sets
    if rule_row and has_readiness_col and rule_row["readiness_notes_json"]:
        try:
            rnotes = json.loads(rule_row["readiness_notes_json"])
            if isinstance(rnotes, list):
                for entry in rnotes:
                    if isinstance(entry, str):
                        _add_item(entry, None, "scheme_rule_sets.readiness_notes_json", is_rule_verified)
                    elif isinstance(entry, dict) and entry.get("document_name"):
                        _add_item(
                            entry["document_name"],
                            entry.get("notes"),
                            entry.get("source_quote") or "scheme_rule_sets.readiness_notes_json",
                            is_rule_verified,
                        )
        except json.JSONDecodeError:
            pass

    structured_count = len(items)

    # 4. Partial/vague hints from application_process or description/eligibility/benefits if no structured docs
    partial_hints: list[dict[str, Any]] = []
    if structured_count == 0:
        for col in ("application_process", "eligibility", "description", "benefits"):
            txt = (scheme_row[col] or "").strip()
            if txt and APPLICANT_DOC_HINT.search(txt):
                partial_hints.append(
                    {
                        "document_name": txt,
                        "notes": f"Extracted verbatim from schemes.{col} (partial submission/application note, not a complete document checklist).",
                        "source_ref": f"schemes.{col}",
                        "verified": bool(scheme_verified),
                        "is_partial_hint": True,
                    }
                )

    if structured_count > 0:
        doc_data_status = "available"
    elif partial_hints:
        doc_data_status = "partial_or_vague"
    else:
        doc_data_status = "missing"

    # 5. Attached source_documents (PDFs / guidelines)
    src_docs = [
        {
            "id": int(sd["id"]),
            "url": sd["url"],
            "local_path": sd["local_path"],
            "fetched_at": sd["fetched_at"],
            "has_text": bool((sd["text"] or "").strip()) and sd["text"] != "needs_ocr",
            "needs_ocr": sd["text"] == "needs_ocr",
            "text_preview": (sd["text"] or "")[:500] if sd["text"] and sd["text"] != "needs_ocr" else None,
        }
        for sd in conn.execute(
            "SELECT id, url, local_path, text, fetched_at FROM source_documents WHERE scheme_id = ? ORDER BY id",
            (sid,),
        ).fetchall()
    ]

    if doc_data_status == "missing":
        guideline_notice = (
            "No required or supporting document list is available in the local database for this scheme. "
            "Check the official scheme notification, PDF guideline, or portal before applying."
        )
    elif doc_data_status == "partial_or_vague":
        guideline_notice = (
            "Only partial or vague application-mode text is available in the local database (no full "
            "supporting-document checklist is stored). Verify exact required certificates and proofs "
            "against the official scheme guideline or implementing office."
        )
    elif not scheme_verified:
        guideline_notice = (
            "Listed documents come from unverified local records (verified=0). "
            "Confirm current document validity and issuing-authority rules on the official portal before applying."
        )
    else:
        guideline_notice = "Document checklist loaded from verified local records. Still verify latest portal updates before submission."

    official_apply_url = None
    cols = set(scheme_row.keys())
    if "official_apply_url" in cols:
        official_apply_url = scheme_row["official_apply_url"]
    if not official_apply_url:
        official_apply_url = scheme_row["official_url"] or "NEEDS_USER_INPUT"

    last_verified_at = (
        (scheme_row["last_verified_at"] if "last_verified_at" in cols else None)
        or ((scheme_row["source_last_updated"] or scheme_row["fetched_at"] or "")[:10] or None)
    )

    # Extract department contact from application_process if present
    dept_contact = None
    app_proc = (scheme_row["application_process"] or "").strip()
    m_contact = re.search(r"Whom to contact:\s*(.+)", app_proc, re.I)
    if m_contact:
        dept_contact = m_contact.group(1).strip()

    return {
        "scheme": {
            "id": sid,
            "name": scheme_row["name"],
            "level": (scheme_row["level"] or "").lower() or None,
            "state": scheme_row["state"],
            "state_code": scheme_row["state_code"] if "state_code" in cols else None,
            "ministry_department": scheme_row["ministry_department"],
            "category": scheme_row["category"],
            "benefits": scheme_row["benefits"],
            "application_process": scheme_row["application_process"],
            "department_contact": dept_contact,
            "official_url": scheme_row["official_url"],
            "official_apply_url": official_apply_url,
            "source_url": scheme_row["source_url"],
            "source_last_updated": scheme_row["source_last_updated"],
            "fetched_at": scheme_row["fetched_at"],
            "last_verified_at": last_verified_at,
            "verified": scheme_verified,
            "is_rule_verified": is_rule_verified,
        },
        "doc_data_status": doc_data_status,
        "has_document_info": structured_count > 0,
        "document_count": structured_count,
        "documents": items,
        "required_documents": [d for d in items if d["doc_category"] == "required"],
        "supporting_documents": [d for d in items if d["doc_category"] == "supporting"],
        "unspecified_documents": [d for d in items if d["doc_category"] == "unspecified"],
        "partial_hints": partial_hints,
        "source_documents": src_docs,
        "guideline_notice": guideline_notice,
        "normalized_records": [],
        "doc_status_by_state": [],
    }


def _attach_normalized_docs(info: dict[str, Any], scheme_id: int) -> None:
    """Enrich info from docs_pipeline/scheme.db if present."""
    if not NORM_DB_PATH.exists():
        return
    nconn = sqlite3.connect(f"file:{NORM_DB_PATH.resolve()}?mode=ro", uri=True)
    nconn.row_factory = sqlite3.Row
    try:
        statuses = [
            dict(r)
            for r in nconn.execute(
                "SELECT scheme_id, state, status, official_url, department_contact, notes FROM scheme_doc_status WHERE scheme_id = ? ORDER BY state",
                (scheme_id,),
            ).fetchall()
        ]
        norm_rows = [
            dict(r)
            for r in nconn.execute(
                """
                SELECT sd.state, sd.item_type, sd.raw_name, sd.requirement_type, sd.condition_note,
                       sd.source_url, sd.source_type, sd.evidence_snippet, sd.confidence,
                       sd.needs_review, sd.last_verified,
                       d.canonical_name, d.category, d.issuing_authority, d.how_to_get
                FROM scheme_documents sd
                LEFT JOIN documents d ON d.doc_id = sd.doc_id
                WHERE sd.scheme_id = ?
                ORDER BY sd.state, sd.requirement_type, sd.id
                """,
                (scheme_id,),
            ).fetchall()
        ]
        info["doc_status_by_state"] = statuses
        info["normalized_records"] = norm_rows

        # Update department_contact & official_url from normalized status if missing
        for st in statuses:
            if st.get("department_contact") and not info["scheme"].get("department_contact"):
                info["scheme"]["department_contact"] = st["department_contact"]
            if st.get("official_url") and not info["scheme"].get("official_url"):
                info["scheme"]["official_url"] = st["official_url"]

        if norm_rows and not info["documents"]:
            docs_out = []
            for nr in norm_rows:
                cat = "required" if nr["requirement_type"] == "required" else "supporting"
                note_parts = []
                if nr["condition_note"]:
                    note_parts.append(f"Condition: {nr['condition_note']}")
                if nr["issuing_authority"]:
                    note_parts.append(f"Issuing authority: {nr['issuing_authority']}")
                if nr["how_to_get"]:
                    note_parts.append(f"How to get: {nr['how_to_get']}")
                if nr["evidence_snippet"]:
                    note_parts.append(f"Evidence: \"{nr['evidence_snippet']}\"")
                docs_out.append(
                    {
                        "document_name": f"[{nr['state']}] {nr['canonical_name'] or nr['raw_name']}",
                        "doc_category": cat,
                        "notes": " | ".join(note_parts) if note_parts else None,
                        "source_ref": nr["source_type"] or "normalized_pilot",
                        "source_url": nr["source_url"],
                        "fetched_at": nr["last_verified"],
                        "verified": not bool(nr["needs_review"]),
                        "is_partial_hint": False,
                        "item_type": nr["item_type"],
                        "confidence": nr["confidence"],
                    }
                )
            info["documents"] = docs_out
            info["required_documents"] = [d for d in docs_out if d["doc_category"] == "required"]
            info["supporting_documents"] = [d for d in docs_out if d["doc_category"] == "supporting"]
            info["unspecified_documents"] = []
            info["has_document_info"] = True
            info["document_count"] = len(docs_out)
            info["doc_data_status"] = "available"
    finally:
        nconn.close()


def get_scheme_doc_summary_map(conn: sqlite3.Connection, scheme_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Return lightweight {scheme_id: {has_document_info, document_count, doc_data_status}} using an open conn."""
    if not scheme_ids:
        return {}
    placeholders = ", ".join("?" for _ in scheme_ids)
    rows = conn.execute(
        f"SELECT * FROM schemes WHERE id IN ({placeholders})",
        scheme_ids,
    ).fetchall()
    out: dict[int, dict[str, Any]] = {}
    for r in rows:
        info = _extract_doc_info_from_conn(conn, r)
        _attach_normalized_docs(info, int(r["id"]))
        out[int(r["id"])] = {
            "has_document_info": info["has_document_info"],
            "document_count": info["document_count"],
            "doc_data_status": info["doc_data_status"],
        }
    return out


def load_scheme_documents(scheme_id: int, db_path: str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    """Load complete metadata and required/supporting document info for a single scheme_id."""
    resolved = Path(db_path).resolve()
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM schemes WHERE id = ?", (scheme_id,)).fetchone()
        if row is None:
            return None
        info = _extract_doc_info_from_conn(conn, row)
        if Path(db_path).resolve() == Path(DEFAULT_DB_PATH).resolve():
            _attach_normalized_docs(info, scheme_id)
        return info
    finally:
        conn.close()
