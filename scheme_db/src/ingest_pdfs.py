"""Ingest optional official PDFs listed in data/pdf_sources.csv."""

import csv
import hashlib
from pathlib import Path
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    BASE_DIR,
    PoliteHttpClient,
    clean_val,
    ensure_source,
    get_connection,
    is_fetched_ok,
    log_fetch,
    save_raw,
    utc_now_iso,
)

PDF_CSV_PATH = BASE_DIR / "data" / "pdf_sources.csv"


def ingest_pdfs(csv_path: Path = PDF_CSV_PATH) -> dict[str, int]:
    """Download official PDFs and extract text into source_documents."""
    if not csv_path.exists():
        print("pdf_sources.csv not found; skipping official PDF ingestion.")
        return {"skipped": 1, "ingested": 0, "needs_ocr": 0, "errors": 0}

    conn = get_connection()
    client = PoliteHttpClient()
    counts = {"skipped": 0, "ingested": 0, "needs_ocr": 0, "errors": 0}
    try:
        source_id = ensure_source(
            conn,
            name="official_pdfs",
            base_url=None,
            terms_url=None,
            license_note="Official Ministry/Department guideline PDFs",
            access_method="http_pdf",
            authorised=1,
            notes="Ingested from data/pdf_sources.csv",
        )
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                url = clean_val(row.get("url"))
                scheme_name = clean_val(row.get("scheme_name"))
                if not url:
                    continue
                if is_fetched_ok(conn, source_id, url):
                    counts["skipped"] += 1
                    continue

                key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
                try:
                    resp = client.get(url, check_robots_first=True)
                    if not resp.ok:
                        log_fetch(conn, source_id, url, resp.status_code, False, f"HTTP {resp.status_code}")
                        counts["errors"] += 1
                        continue
                    raw_rel = save_raw("official_pdfs", key, resp.content, "pdf")
                    pdf_file = BASE_DIR / raw_rel
                    with pdfplumber.open(pdf_file) as pdf:
                        text = "\n".join(page.extract_text() or "" for page in pdf.pages).strip()
                    if not text:
                        text = "needs_ocr"
                        counts["needs_ocr"] += 1

                    matched_scheme_id = None
                    if scheme_name:
                        m = conn.execute(
                            "SELECT id FROM schemes WHERE LOWER(name) = LOWER(?) LIMIT 1",
                            (scheme_name,),
                        ).fetchone()
                        if m:
                            matched_scheme_id = int(m["id"])

                    conn.execute(
                        """
                        INSERT INTO source_documents (scheme_id, url, local_path, text, fetched_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (matched_scheme_id, url, raw_rel, text, utc_now_iso()),
                    )
                    conn.commit()
                    log_fetch(conn, source_id, url, resp.status_code, True, None)
                    counts["ingested"] += 1
                except Exception as exc:
                    log_fetch(conn, source_id, url, None, False, str(exc))
                    counts["errors"] += 1
        return counts
    finally:
        conn.close()


if __name__ == "__main__":
    print(ingest_pdfs())
