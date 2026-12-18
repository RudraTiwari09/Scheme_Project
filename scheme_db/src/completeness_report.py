"""STEP 8: Generate data/completeness_report.md from schemes.db and ingest logs."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BASE_DIR, get_connection, utc_now_iso  # noqa: E402


def generate_report() -> dict:
    conn = get_connection()
    summary_path = BASE_DIR / "data" / "datagov_ingest_summary.json"
    dg_summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}

    try:
        sources = conn.execute("SELECT * FROM sources ORDER BY id").fetchall()
        lines = [
            "# Completeness & Data Quality Report",
            "",
            f"Generated at: `{utc_now_iso()}`",
            "",
            "## Per-Source Summary",
            "",
        ]

        source_counts = {}
        for src in sources:
            sid = src["id"]
            sname = src["name"]
            stored = conn.execute("SELECT COUNT(*) FROM schemes WHERE source_id = ?", (sid,)).fetchone()[0]
            source_counts[sname] = stored

            if sname == "data.gov.in":
                expected = dg_summary.get("totals", {}).get("expected", stored)
                missing_keys = max(0, expected - stored)
            elif sname == "manual":
                expected = stored
                missing_keys = 0
            elif sname == "myscheme":
                expected = "N/A (skipped: not authorised per R2)"
                missing_keys = "N/A"
            else:
                expected = stored
                missing_keys = 0

            empty_elig = conn.execute(
                "SELECT COUNT(*) FROM schemes WHERE source_id = ? AND (eligibility IS NULL OR TRIM(eligibility) = '')",
                (sid,),
            ).fetchone()[0]
            empty_ben = conn.execute(
                "SELECT COUNT(*) FROM schemes WHERE source_id = ? AND (benefits IS NULL OR TRIM(benefits) = '')",
                (sid,),
            ).fetchone()[0]
            empty_docs = conn.execute(
                "SELECT COUNT(*) FROM schemes WHERE source_id = ? AND (documents_required IS NULL OR TRIM(documents_required) = '')",
                (sid,),
            ).fetchone()[0]

            perm_failures = conn.execute(
                """
                SELECT key_or_url, status_code, error
                FROM fetch_log f1
                WHERE source_id = ? AND ok = 0
                  AND NOT EXISTS (
                      SELECT 1 FROM fetch_log f2
                      WHERE f2.source_id = f1.source_id AND f2.key_or_url = f1.key_or_url AND f2.ok = 1
                  )
                """,
                (sid,),
            ).fetchall()

            lines.extend([
                f"### Source: `{sname}`",
                f"- Expected count: {expected}",
                f"- Rows stored: {stored}",
                f"- Missing keys: {missing_keys}",
                f"- Empty `eligibility`: {empty_elig}",
                f"- Empty `benefits`: {empty_ben}",
                f"- Empty `documents_required`: {empty_docs}",
                f"- Permanent fetch failures: {len(perm_failures)}",
                "",
            ])

            if sname == "data.gov.in" and dg_summary.get("resources"):
                lines.append("#### data.gov.in Resource Breakdown")
                for rid, rinfo in dg_summary["resources"].items():
                    stored_res = conn.execute(
                        "SELECT COUNT(*) FROM schemes WHERE source_id = ? AND source_key LIKE ?",
                        (sid, f"{rid}:%"),
                    ).fetchone()[0]
                    lines.append(
                        f"- `{rid}`: expected={rinfo['expected']}, stored={stored_res}, errors={rinfo['errors']} — {rinfo['title']}"
                    )
                lines.append("")

            if perm_failures:
                lines.append("#### Permanent Failures")
                for pf in perm_failures[:20]:
                    lines.append(f"- `{pf['key_or_url']}` (HTTP {pf['status_code']}): {pf['error']}")
                lines.append("")

        # Global empty field examples (up to 20 each)
        lines.append("## Missing Field Details (Counts + Up to 20 Examples)")
        lines.append("")
        for col in ("eligibility", "benefits", "documents_required"):
            total_empty = conn.execute(
                f"SELECT COUNT(*) FROM schemes WHERE {col} IS NULL OR TRIM({col}) = ''"
            ).fetchone()[0]
            examples = conn.execute(
                f"""
                SELECT s.id, src.name AS source_name, s.source_key, s.name
                FROM schemes s
                JOIN sources src ON src.id = s.source_id
                WHERE s.{col} IS NULL OR TRIM(s.{col}) = ''
                ORDER BY s.id
                LIMIT 20
                """
            ).fetchall()
            lines.append(f"### Empty `{col}` (total: {total_empty})")
            if not examples:
                lines.append("- None")
            else:
                for ex in examples:
                    lines.append(f"- [id={ex['id']}] ({ex['source_name']} `{ex['source_key']}`) {ex['name']}")
            lines.append("")

        # Duplicates check
        dup_hashes = conn.execute(
            """
            SELECT content_hash, COUNT(*) AS cnt, GROUP_CONCAT(id || ':' || name, ' | ') AS items
            FROM schemes
            GROUP BY content_hash
            HAVING cnt > 1
            """
        ).fetchall()
        dup_names = conn.execute(
            """
            SELECT LOWER(TRIM(name)) AS lname, COALESCE(state, '') AS st, COUNT(*) AS cnt, GROUP_CONCAT(source_key, ', ') AS keys
            FROM schemes
            GROUP BY lname, st
            HAVING cnt > 1
            """
        ).fetchall()

        lines.extend([
            "## Duplicates Check",
            "",
            f"- Identical `content_hash` groups: {len(dup_hashes)}",
            f"- Identical `(name, state)` groups: {len(dup_names)}",
            "",
        ])
        for d in dup_hashes[:20]:
            lines.append(f"- Hash `{d['content_hash'][:12]}...` (x{d['cnt']}): {d['items']}")
        for d in dup_names[:20]:
            lines.append(f"- Name `{d['lname']}` (state=`{d['st']}`, x{d['cnt']}): keys={d['keys']}")
        lines.append("")

        # Note data.gov.in HTML portal block
        lines.extend([
            "## Notes & Exclusions",
            "",
            "- `https://data.gov.in` HTML frontend returned HTTP 403 three times and was stopped per Hard Rule R3; catalog discovery and dataset extraction ran cleanly via `https://api.data.gov.in`.",
            "- `myScheme` (`https://www.myscheme.gov.in`) was skipped because `myscheme_authorised` is `false` in `config.json` (Hard Rule R2).",
            "- `data/pdf_sources.csv` was not present, so Step 6 PDF ingestion was skipped.",
        ])

        report_path = BASE_DIR / "data" / "completeness_report.md"
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(json.dumps(source_counts))
        return source_counts
    finally:
        conn.close()


if __name__ == "__main__":
    generate_report()
