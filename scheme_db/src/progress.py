"""Read-only progress report for schemes.db, docs_pipeline/scheme.db, and data/new_variables.md."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sqlite3

ROOT_DIR = Path(__file__).resolve().parent.parent  # scheme_db/
REPO_DIR = ROOT_DIR.parent
DEFAULT_SCHEMES_DB = ROOT_DIR / "data" / "schemes.db"
DEFAULT_DOCS_DB = REPO_DIR / "docs_pipeline" / "scheme.db"
DEFAULT_NEW_VARS = ROOT_DIR / "data" / "new_variables.md"

COMPLETENESS_COLS = (
    "level",
    "state",
    "ministry_department",
    "category",
    "description",
    "benefits",
    "eligibility",
    "exclusions",
    "application_process",
    "documents_required",
    "official_url",
    "source_url",
)


def _ro_connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _has_vague_leaf(rules_json: str) -> bool:
    try:
        tree = json.loads(rules_json)
    except json.JSONDecodeError:
        return True

    def walk(node) -> bool:
        if isinstance(node, dict):
            if node.get("kind") == "vague_authority":
                return True
            return any(walk(v) for v in node.values() if isinstance(v, (list, dict)))
        if isinstance(node, list):
            return any(walk(x) for x in node)
        return False

    return walk(tree)


def build_report(
    schemes_db: Path = DEFAULT_SCHEMES_DB,
    docs_db: Path = DEFAULT_DOCS_DB,
    new_vars_md: Path = DEFAULT_NEW_VARS,
) -> list[str]:
    lines: list[str] = []

    s_conn = _ro_connect(schemes_db)
    d_conn = _ro_connect(docs_db) if docs_db.exists() else None
    try:
        total_schemes = s_conn.execute("SELECT COUNT(*) FROM schemes").fetchone()[0]
        manual_rows = s_conn.execute(
            """SELECT s.id, s.name, s.verified
               FROM schemes s
               JOIN sources src ON src.id = s.source_id
               WHERE src.name = 'myscheme_manual'
               ORDER BY s.id"""
        ).fetchall()
        manual_ids = [int(r["id"]) for r in manual_rows]
        manual_names = [r["name"] for r in manual_rows]

        lines.append(f"Total schemes in DB: {total_schemes} | myscheme_manual: {len(manual_rows)}")
        if manual_names:
            preview = ", ".join(manual_names[:10])
            more = f" (+{len(manual_names) - 10} more)" if len(manual_names) > 10 else ""
            lines.append(f"Manual schemes: {preview}{more}")
        else:
            lines.append("Manual schemes: (none yet)")

        # Document status for myscheme_manual
        doc_found = not_pub = pending = 0
        if d_conn and manual_ids:
            placeholders = ",".join("?" for _ in manual_ids)
            status_rows = d_conn.execute(
                f"SELECT scheme_id, status FROM scheme_doc_status WHERE scheme_id IN ({placeholders})",
                manual_ids,
            ).fetchall()
            seen_sids = set()
            for r in status_rows:
                seen_sids.add(int(r["scheme_id"]))
                st = r["status"]
                if st == "documents_found":
                    doc_found += 1
                elif st == "not_published":
                    not_pub += 1
                else:
                    pending += 1
            pending += len(set(manual_ids) - seen_sids)
        lines.append(f"Manual docs -> documents_found: {doc_found} | not_published: {not_pub} | pending: {pending}")

        # Rules created vs needs_human_check
        total_rules = s_conn.execute("SELECT COUNT(*) FROM scheme_rule_sets").fetchone()[0]
        manual_rules = 0
        needs_human = 0
        if manual_ids:
            placeholders = ",".join("?" for _ in manual_ids)
            r_rows = s_conn.execute(
                f"SELECT rules_json FROM scheme_rule_sets WHERE scheme_id IN ({placeholders})",
                manual_ids,
            ).fetchall()
            manual_rules = len(r_rows)
            needs_human = sum(1 for r in r_rows if _has_vague_leaf(r["rules_json"]))
        lines.append(f"Rules -> manual: {manual_rules} (total in DB: {total_rules}) | needs_human_check: {needs_human}")

        # needs_review=1 and verified counts
        verified_schemes = s_conn.execute("SELECT COUNT(*) FROM schemes WHERE verified = 1").fetchone()[0]
        verified_rules = s_conn.execute("SELECT COUNT(*) FROM scheme_rule_sets WHERE is_verified = 1").fetchone()[0]
        needs_review_docs = (
            d_conn.execute("SELECT COUNT(*) FROM scheme_doc_status WHERE needs_review = 1").fetchone()[0]
            if d_conn
            else 0
        )
        lines.append(
            f"Review/Verified -> doc_status needs_review=1: {needs_review_docs} | "
            f"verified schemes: {verified_schemes} | verified rules: {verified_rules}"
        )

        # data/new_variables.md (names only)
        var_names: list[str] = []
        if new_vars_md.exists():
            for ln in new_vars_md.read_text(encoding="utf-8").splitlines():
                m = re.match(r"^\s*-\s*`([^`]+)`", ln)
                if m:
                    var_names.append(m.group(1))
        lines.append(f"new_variables.md: {', '.join(var_names) if var_names else '(none)'}")

        # 5 schemes with the least data (most empty fields)
        all_rows = s_conn.execute(
            f"SELECT id, name, {', '.join(COMPLETENESS_COLS)} FROM schemes"
        ).fetchall()
        scored = []
        for r in all_rows:
            empty_cnt = sum(1 for c in COMPLETENESS_COLS if not (r[c] and str(r[c]).strip()))
            scored.append((empty_cnt, int(r["id"]), r["name"]))
        scored.sort(key=lambda x: (-x[0], x[1]))
        lines.append("Least-populated 5 schemes (empty fields / 12):")
        for empty_cnt, sid, sname in scored[:5]:
            short_name = (sname[:65] + "...") if len(sname) > 68 else sname
            lines.append(f"  [{sid}] ({empty_cnt}/12 empty) {short_name}")
    finally:
        s_conn.close()
        if d_conn:
            d_conn.close()

    return lines[:25]


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only progress report.")
    parser.add_argument("--schemes-db", type=Path, default=DEFAULT_SCHEMES_DB)
    parser.add_argument("--docs-db", type=Path, default=DEFAULT_DOCS_DB)
    parser.add_argument("--new-vars", type=Path, default=DEFAULT_NEW_VARS)
    args = parser.parse_args()
    for ln in build_report(args.schemes_db, args.docs_db, args.new_vars):
        print(ln)


if __name__ == "__main__":
    main()
