"""Import manually curated schemes from import/manual_import.csv."""

import csv
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    BASE_DIR,
    clean_val,
    ensure_source,
    get_connection,
    is_fetched_ok,
    log_fetch,
    save_raw,
    upsert_scheme,
    utc_now_iso,
)

CSV_PATH = BASE_DIR / "import" / "manual_import.csv"


def import_manual_csv(csv_path: Path = CSV_PATH) -> dict[str, int]:
    """Read manual_import.csv and upsert valid rows under source 'manual'."""
    conn = get_connection()
    counts = {"inserted": 0, "updated": 0, "unchanged": 0, "skipped": 0, "invalid": 0}
    try:
        source_id = ensure_source(
            conn,
            name="manual",
            base_url=None,
            terms_url=None,
            license_note="Manually curated entries with per-row source_url attribution",
            access_method="manual_csv",
            authorised=1,
            notes="Verified manual entries from import/manual_import.csv",
        )
        if not csv_path.exists():
            return counts

        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader, start=1):
                name = clean_val(row.get("name"))
                source_url = clean_val(row.get("source_url"))
                eligibility = clean_val(row.get("eligibility"))
                if not name or not source_url or not eligibility:
                    counts["invalid"] += 1
                    log_fetch(
                        conn,
                        source_id,
                        f"row_{idx}",
                        None,
                        False,
                        "Missing required field (name, source_url, or eligibility)",
                    )
                    continue

                source_key = hashlib.sha256(f"{name}|{source_url}".encode("utf-8")).hexdigest()[:24]
                if is_fetched_ok(conn, source_id, source_key):
                    counts["skipped"] += 1
                    continue

                raw_path = save_raw(
                    "manual",
                    source_key,
                    json.dumps(row, indent=2, ensure_ascii=False),
                    "json",
                )
                record = {
                    "source_id": source_id,
                    "source_key": source_key,
                    "name": name,
                    "level": clean_val(row.get("level")),
                    "state": clean_val(row.get("state")),
                    "ministry_department": clean_val(row.get("ministry_department")),
                    "category": clean_val(row.get("category")),
                    "tags": clean_val(row.get("tags")),
                    "target_groups": clean_val(row.get("target_groups")),
                    "description": clean_val(row.get("description")),
                    "benefits": clean_val(row.get("benefits")),
                    "eligibility": eligibility,
                    "exclusions": clean_val(row.get("exclusions")),
                    "application_process": clean_val(row.get("application_process")),
                    "documents_required": clean_val(row.get("documents_required")),
                    "official_url": clean_val(row.get("official_url")),
                    "source_url": source_url,
                    "fetched_at": utc_now_iso(),
                    "raw_path": raw_path,
                    "verified": 1,
                }
                action, _ = upsert_scheme(conn, record)
                counts[action] += 1
                log_fetch(conn, source_id, source_key, 200, True, None)
        return counts
    finally:
        conn.close()


if __name__ == "__main__":
    summary = import_manual_csv()
    print(json.dumps(summary))
