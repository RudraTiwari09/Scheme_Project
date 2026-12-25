"""Re-runnable offline builder for scheme_doc_requirements and data/doc_coverage.md (A4)."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.docs.parse import PARSER_VERSION, load_doc_master, parse_documents  # noqa: E402

DEFAULT_DB_PATH = PROJECT_ROOT / "scheme_db" / "data" / "schemes.db"
COVERAGE_MD_PATH = PROJECT_ROOT / "data" / "doc_coverage.md"


def build_doc_requirements(db_path: Path = DEFAULT_DB_PATH, write_report: bool = True) -> dict:
    master = load_doc_master()
    now = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS scheme_doc_requirements (
                slug TEXT PRIMARY KEY,
                nodes_json TEXT NOT NULL,
                trivial_json TEXT NOT NULL,
                unrecognised_json TEXT NOT NULL,
                ambiguous_json TEXT NOT NULL,
                vague_tail INTEGER NOT NULL,
                status TEXT NOT NULL,
                parser_version TEXT NOT NULL,
                parsed_at TEXT NOT NULL
            )"""
        )
        rows = conn.execute(
            "SELECT slug, documents_text FROM myscheme_schemes WHERE source='myscheme_api'"
        ).fetchall()

        status_counts: Counter[str] = Counter()
        doc_count_dist: Counter[int] = Counter()
        unrec_counts: Counter[str] = Counter()
        doc_id_counts: Counter[str] = Counter()

        records = []
        for r in rows:
            parsed = parse_documents(r["documents_text"], master=master, version=PARSER_VERSION)
            status_counts[parsed["status"]] += 1
            doc_count_dist[len(parsed["nodes"])] += 1
            for u in parsed["unrecognised"]:
                unrec_counts[u.strip()] += 1
            seen_ids: set[str] = set()
            for n in parsed["nodes"]:
                seen_ids.add(n["label_doc"])
            for did in seen_ids:
                doc_id_counts[did] += 1
            records.append((
                r["slug"],
                json.dumps(parsed["nodes"], ensure_ascii=False),
                json.dumps(parsed["trivial"], ensure_ascii=False),
                json.dumps(parsed["unrecognised"], ensure_ascii=False),
                json.dumps(parsed["ambiguous"], ensure_ascii=False),
                1 if parsed["vague_tail"] else 0,
                parsed["status"],
                PARSER_VERSION,
                now,
            ))

        conn.executemany(
            """INSERT OR REPLACE INTO scheme_doc_requirements
               (slug, nodes_json, trivial_json, unrecognised_json, ambiguous_json, vague_tail, status, parser_version, parsed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            records,
        )
        conn.commit()
    finally:
        conn.close()

    top_unrec = unrec_counts.most_common(30)
    summary = {
        "total_schemes": len(rows),
        "status_counts": dict(status_counts),
        "doc_count_dist": dict(sorted(doc_count_dist.items())),
        "doc_id_counts": dict(doc_id_counts.most_common()),
        "top_unrecognised": top_unrec,
    }

    if write_report:
        lines = [
            "# Document Requirement Coverage Report",
            "",
            f"- **Generated:** {now}",
            f"- **Parser version:** `{PARSER_VERSION}`",
            f"- **Total schemes:** {len(rows)}",
            "",
            "## Status Counts",
            "",
            "| Status | Count |",
            "| --- | ---: |",
        ]
        for st, cnt in status_counts.most_common():
            lines.append(f"| `{st}` | {cnt} |")
        lines += [
            "",
            "## Documents per Scheme Distribution",
            "",
            "| Requirement Nodes | Schemes |",
            "| ---: | ---: |",
        ]
        for k, cnt in sorted(doc_count_dist.items()):
            lines.append(f"| {k} | {cnt} |")
        lines += [
            "",
            "## Schemes Mentioning Each Document ID",
            "",
            "| Document ID | Schemes |",
            "| --- | ---: |",
        ]
        for did, cnt in doc_id_counts.most_common():
            lines.append(f"| `{did}` | {cnt} |")
        lines += [
            "",
            "## Top 30 Unrecognised Lines",
            "",
            "| Count | Line |",
            "| ---: | --- |",
        ]
        for line_txt, cnt in top_unrec:
            safe = line_txt.replace("|", "\\|")
            lines.append(f"| {cnt} | {safe} |")
        COVERAGE_MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return summary


if __name__ == "__main__":
    res = build_doc_requirements()
    print("STATUS_COUNTS:", json.dumps(res["status_counts"], indent=2))
    print("DOC_COUNT_DIST:", json.dumps(res["doc_count_dist"], indent=2))
    print("DOC_ID_COUNTS:", json.dumps(res["doc_id_counts"], indent=2))
    print("TOP_30_UNRECOGNISED:")
    for line_txt, cnt in res["top_unrecognised"]:
        print(f"  {cnt:4d}  {line_txt}")
