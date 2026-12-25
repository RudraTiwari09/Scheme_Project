"""Local-only (127.0.0.1) gold labelling and rule review server (A9)."""

from __future__ import annotations

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import sys
from urllib.parse import parse_qs, urlparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules.db import DEFAULT_DB_PATH, audit, migrate  # noqa: E402

GOLD_DIR = PROJECT_ROOT / "gold"
HTML_PATH = Path(__file__).resolve().parent / "review.html"
VARS_PATH = PROJECT_ROOT / "data" / "variables.json"


class ReviewHandler(BaseHTTPRequestHandler):
    def _json(self, code: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/review"):
            body = HTML_PATH.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path == "/api/variables":
            self._json(200, json.loads(VARS_PATH.read_text(encoding="utf-8")))
            return
        if parsed.path == "/api/queue":
            mode = (parse_qs(parsed.query).get("mode") or ["gold"])[0]
            split = (parse_qs(parsed.query).get("split") or ["dev"])[0]
            conn = sqlite3.connect(DEFAULT_DB_PATH)
            conn.row_factory = sqlite3.Row
            try:
                if mode == "gold":
                    split_path = GOLD_DIR / "split_v3.json"
                    if not split_path.exists():
                        split_path = GOLD_DIR / "split.json"
                    if not split_path.exists():
                        self._json(200, {"items": []})
                        return
                    slugs = json.loads(split_path.read_text(encoding="utf-8")).get(split, [])
                    labelled = set()
                    lp = GOLD_DIR / "labels.jsonl"
                    if lp.exists():
                        for line in lp.read_text(encoding="utf-8").splitlines():
                            if line.strip():
                                labelled.add(json.loads(line).get("slug"))
                    items = []
                    for s in slugs:
                        # Blind gold mode: NEVER send extractor output or metadata hints!
                        r = conn.execute(
                            "SELECT slug, name, eligibility, exclusions FROM myscheme_schemes WHERE slug = ?",
                            (s,),
                        ).fetchone()
                        if r:
                            items.append({**dict(r), "labelled": s in labelled})
                    self._json(200, {"items": items})
                else:
                    rows = conn.execute(
                        """SELECT m.slug, m.name, m.eligibility, m.exclusions,
                                  r.status, r.rules_json, r.open_items_json, r.preferences_json
                           FROM scheme_rules r
                           JOIN myscheme_schemes m ON m.slug = r.slug
                           WHERE r.status IN ('needs_review', 'auto')
                           ORDER BY CASE WHEN r.status='needs_review' THEN 0 ELSE 1 END,
                                    LENGTH(r.open_items_json) DESC
                           LIMIT 100"""
                    ).fetchall()
                    self._json(200, {"items": [dict(r) for r in rows]})
            finally:
                conn.close()
            return
        self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        parsed = urlparse(self.path)
        if parsed.path == "/api/gold":
            no_hard = bool(payload.get("no_hard_conditions"))
            applicant_type = str(payload.get("applicant_type") or "individual").lower()
            rules = payload.get("rules") or {}
            inc = rules.get("include") or rules.get("common") or []
            exc = rules.get("exclude") or rules.get("exclusions") or []
            tracks = rules.get("tracks") or []
            has_any_rule = bool(inc or exc or any(t.get("conditions") for t in tracks if isinstance(t, dict)))
            if not no_hard and applicant_type != "organisation" and not has_any_rule:
                self._json(400, {"error": "Refused: empty label requires 'organisation' or 'No hard conditions' ticked."})
                return
            GOLD_DIR.mkdir(parents=True, exist_ok=True)
            lp = GOLD_DIR / "labels.jsonl"
            payload["saved_at"] = datetime.now(timezone.utc).isoformat()
            with lp.open("a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
            self._json(200, {"ok": True})
            return
        if parsed.path == "/api/review":
            slug = payload["slug"]
            action = payload["action"]
            now = datetime.now(timezone.utc).isoformat()
            conn = sqlite3.connect(DEFAULT_DB_PATH)
            try:
                if action == "approve":
                    rules = payload.get("rules")
                    conn.execute(
                        "UPDATE scheme_rules SET status='verified', rules_json=?, verified_by='human', verified_at=? WHERE slug=?",
                        (json.dumps(rules, ensure_ascii=False) if rules else None, now, slug),
                    )
                elif action == "reject":
                    conn.execute("UPDATE scheme_rules SET status='rejected', verified_by='human', verified_at=? WHERE slug=?", (now, slug))
                audit(conn, slug, f"human_{action}", {"by": "human"})
                conn.commit()
            finally:
                conn.close()
            self._json(200, {"ok": True})
            return
        self._json(404, {"error": "not_found"})

    def log_message(self, format: str, *args) -> None:
        return


def main() -> None:
    migrate(DEFAULT_DB_PATH)
    port = 8770
    server = ThreadingHTTPServer(("127.0.0.1", port), ReviewHandler)
    print(f"Review & gold labelling tool at http://127.0.0.1:{port} (local only)")
    server.serve_forever()


if __name__ == "__main__":
    main()
