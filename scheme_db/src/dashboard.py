"""Local zero-dependency web dashboard to browse scheme_db/data/schemes.db."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import sys
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DB_PATH, get_connection  # noqa: E402

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Indian Government Schemes DB — Local Explorer</title>
<style>
  :root {
    --bg: #0f172a; --panel: #1e293b; --panel-2: #0b1220; --border: #334155;
    --text: #e2e8f0; --muted: #94a3b8; --accent: #38bdf8; --good: #34d399; --warn: #fbbf24;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); }
  header { padding: 18px 24px; border-bottom: 1px solid var(--border); background: var(--panel-2); display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }
  header h1 { margin: 0; font-size: 18px; font-weight: 600; }
  header .sub { color: var(--muted); font-size: 13px; }
  main { max-width: 1320px; margin: 0 auto; padding: 20px 24px; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 18px; }
  .kpi { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
  .kpi .label { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }
  .kpi .val { font-size: 26px; font-weight: 700; margin-top: 4px; color: var(--accent); }
  .tabs { display: flex; gap: 8px; margin-bottom: 16px; }
  .tab { background: var(--panel); border: 1px solid var(--border); color: var(--muted); padding: 8px 14px; border-radius: 8px; cursor: pointer; font-size: 13px; }
  .tab.active { background: var(--accent); color: #082f49; border-color: var(--accent); font-weight: 600; }
  .filters { display: flex; flex-wrap: wrap; gap: 10px; background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 12px; margin-bottom: 16px; align-items: center; }
  .filters input[type="text"], .filters select { background: var(--panel-2); color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; font-size: 13px; }
  .filters input[type="text"] { flex: 1 1 240px; }
  .filters label { font-size: 13px; color: var(--text); display: inline-flex; align-items: center; gap: 6px; cursor: pointer; }
  .table-wrap { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
  th { background: var(--panel-2); color: var(--muted); font-weight: 600; font-size: 12px; text-transform: uppercase; }
  tbody tr { cursor: pointer; }
  tbody tr:hover { background: rgba(56, 189, 248, 0.08); }
  .badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; background: #1e3a8a; color: #bfdbfe; }
  .badge.state { background: #064e3b; color: #a7f3d0; }
  .badge.null { background: #334155; color: #cbd5e1; }
  .pager { display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; background: var(--panel-2); font-size: 13px; color: var(--muted); }
  .pager button { background: var(--panel); color: var(--text); border: 1px solid var(--border); padding: 6px 12px; border-radius: 6px; cursor: pointer; }
  .pager button:disabled { opacity: 0.4; cursor: default; }
  .modal-bg { position: fixed; inset: 0; background: rgba(2, 6, 23, 0.78); display: none; justify-content: center; align-items: flex-start; padding: 36px 16px; overflow-y: auto; z-index: 50; }
  .modal-bg.open { display: flex; }
  .modal { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; max-width: 820px; width: 100%; padding: 20px 24px; }
  .modal-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 14px; }
  .modal-head h2 { margin: 0; font-size: 18px; }
  .close-btn { background: var(--panel-2); border: 1px solid var(--border); color: var(--text); border-radius: 6px; padding: 6px 10px; cursor: pointer; }
  .field { margin-bottom: 12px; }
  .field .k { font-size: 11px; text-transform: uppercase; color: var(--muted); margin-bottom: 3px; letter-spacing: .04em; }
  .field .v { font-size: 13px; line-height: 1.5; white-space: pre-wrap; background: var(--panel-2); padding: 8px 10px; border-radius: 6px; border: 1px solid var(--border); }
  .hidden { display: none; }
</style>
</head>
<body>
<header>
  <div>
    <h1>Indian Government Schemes Database</h1>
    <div class="sub">Local SQLite Explorer &bull; Verbatim provenance-tracked records</div>
  </div>
  <div class="sub" id="statusLine">Loading...</div>
</header>
<main>
  <section class="kpis" id="kpis"></section>

  <div class="tabs">
    <button class="tab active" onclick="switchTab('schemes', this)">Schemes Explorer</button>
    <button class="tab" onclick="switchTab('sources', this)">Sources &amp; Provenance</button>
  </div>

  <section id="tab-schemes">
    <div class="filters">
      <input type="text" id="q" placeholder="Full-text search (name, description, eligibility, benefits)..." oninput="debounceLoad()" />
      <select id="level" onchange="resetAndLoad()"><option value="">All Levels</option></select>
      <select id="state" onchange="resetAndLoad()"><option value="">All States/Regions</option></select>
      <select id="category" onchange="resetAndLoad()"><option value="">All Categories</option></select>
      <select id="source" onchange="resetAndLoad()"><option value="">All Sources</option></select>
      <label><input type="checkbox" id="hasElig" onchange="resetAndLoad()" /> Has Eligibility</label>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Scheme / Component Name</th>
            <th>Level</th>
            <th>State / Region</th>
            <th>Ministry / Dept</th>
            <th>Eligibility</th>
            <th>Source</th>
          </tr>
        </thead>
        <tbody id="rows"></tbody>
      </table>
      <div class="pager">
        <span id="pageInfo">-</span>
        <div>
          <button id="prevBtn" onclick="changePage(-1)">Prev</button>
          <button id="nextBtn" onclick="changePage(1)">Next</button>
        </div>
      </div>
    </div>
  </section>

  <section id="tab-sources" class="hidden">
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Source</th>
            <th>Base URL</th>
            <th>Terms URL</th>
            <th>License Note</th>
            <th>Authorised</th>
            <th>Rows Stored</th>
            <th>Notes</th>
          </tr>
        </thead>
        <tbody id="sourceRows"></tbody>
      </table>
    </div>
  </section>
</main>

<div class="modal-bg" id="modalBg" onclick="if (event.target === this) closeModal()">
  <div class="modal">
    <div class="modal-head">
      <h2 id="mTitle">Scheme Detail</h2>
      <button class="close-btn" onclick="closeModal()">Close</button>
    </div>
    <div id="mBody"></div>
  </div>
</div>

<script>
let offset = 0;
const limit = 25;
let totalMatching = 0;
let timer = null;

function esc(s) {
  if (s === null || s === undefined || s === '') return '<span style="color:#64748b">NULL</span>';
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function debounceLoad() {
  clearTimeout(timer);
  timer = setTimeout(() => { offset = 0; loadSchemes(); }, 220);
}

function resetAndLoad() {
  offset = 0;
  loadSchemes();
}

function changePage(dir) {
  offset = Math.max(0, offset + dir * limit);
  loadSchemes();
}

function switchTab(name, btn) {
  document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.getElementById('tab-schemes').classList.toggle('hidden', name !== 'schemes');
  document.getElementById('tab-sources').classList.toggle('hidden', name !== 'sources');
}

async function init() {
  const res = await fetch('/api/summary');
  const data = await res.json();
  document.getElementById('statusLine').textContent = `DB: schemes.db | Total rows: ${data.total_schemes}`;

  const kpis = [
    ['Total Schemes', data.total_schemes],
    ['Central', data.by_level.Central || 0],
    ['State / UT', (data.by_level.State || 0) + (data.by_level.UT || 0)],
    ['With Eligibility', data.with_eligibility],
    ['With Benefits', data.with_benefits],
    ['Active Sources', data.sources.filter(s => s.rows_stored > 0).length],
  ];
  document.getElementById('kpis').innerHTML = kpis.map(
    ([l, v]) => `<div class="kpi"><div class="label">${l}</div><div class="val">${v}</div></div>`
  ).join('');

  const fillSelect = (id, items) => {
    const sel = document.getElementById(id);
    items.forEach(x => {
      const opt = document.createElement('option');
      opt.value = x; opt.textContent = x;
      sel.appendChild(opt);
    });
  };
  fillSelect('level', data.facets.levels);
  fillSelect('state', data.facets.states);
  fillSelect('category', data.facets.categories);
  fillSelect('source', data.sources.map(s => s.name));

  document.getElementById('sourceRows').innerHTML = data.sources.map(s => `
    <tr>
      <td><strong>${esc(s.name)}</strong></td>
      <td>${esc(s.base_url)}</td>
      <td style="word-break:break-all">${esc(s.terms_url)}</td>
      <td>${esc(s.license_note)}</td>
      <td>${s.authorised ? '<span class="badge state">Yes</span>' : '<span class="badge null">No</span>'}</td>
      <td>${s.rows_stored}</td>
      <td>${esc(s.notes)}</td>
    </tr>
  `).join('');

  loadSchemes();
}

async function loadSchemes() {
  const params = new URLSearchParams({
    q: document.getElementById('q').value.trim(),
    level: document.getElementById('level').value,
    state: document.getElementById('state').value,
    category: document.getElementById('category').value,
    source: document.getElementById('source').value,
    has_elig: document.getElementById('hasElig').checked ? '1' : '0',
    limit: String(limit),
    offset: String(offset),
  });
  const res = await fetch('/api/schemes?' + params.toString());
  const data = await res.json();
  totalMatching = data.total;

  document.getElementById('rows').innerHTML = data.items.map(r => {
    const lvlCls = r.level === 'State' ? 'badge state' : (r.level ? 'badge' : 'badge null');
    const eligPreview = r.eligibility ? (r.eligibility.length > 90 ? r.eligibility.slice(0, 90) + '...' : r.eligibility) : null;
    return `<tr onclick="openDetail(${r.id})">
      <td>${r.id}</td>
      <td><strong>${esc(r.name)}</strong></td>
      <td><span class="${lvlCls}">${esc(r.level)}</span></td>
      <td>${esc(r.state)}</td>
      <td>${esc(r.ministry_department)}</td>
      <td>${esc(eligPreview)}</td>
      <td>${esc(r.source_name)}<br><small style="color:#64748b">${esc(r.source_key)}</small></td>
    </tr>`;
  }).join('') || '<tr><td colspan="7" style="text-align:center;color:#94a3b8;padding:24px;">No matching schemes</td></tr>';

  const start = totalMatching === 0 ? 0 : offset + 1;
  const end = Math.min(offset + limit, totalMatching);
  document.getElementById('pageInfo').textContent = `Showing ${start}-${end} of ${totalMatching}`;
  document.getElementById('prevBtn').disabled = offset <= 0;
  document.getElementById('nextBtn').disabled = offset + limit >= totalMatching;
}

async function openDetail(id) {
  const res = await fetch(`/api/scheme?id=${id}`);
  const r = await res.json();
  document.getElementById('mTitle').textContent = r.name || 'Scheme Detail';
  const fields = [
    ['Source', `${r.source_name} (${r.source_key})`],
    ['Level / State', `${r.level || 'NULL'} / ${r.state || 'NULL'}`],
    ['Ministry / Department', r.ministry_department],
    ['Category / Tags', `${r.category || 'NULL'} | ${r.tags || 'NULL'}`],
    ['Target Groups', r.target_groups],
    ['Description', r.description],
    ['Eligibility', r.eligibility],
    ['Benefits', r.benefits],
    ['Application Process', r.application_process],
    ['Documents Required', r.documents_required],
    ['Exclusions', r.exclusions],
    ['Source URL', r.source_url],
    ['Last Updated / Fetched At', `${r.source_last_updated || 'NULL'} | ${r.fetched_at}`],
    ['Content Hash / Raw Path', `${r.content_hash} | ${r.raw_path}`],
  ];
  document.getElementById('mBody').innerHTML = fields.map(
    ([k, v]) => `<div class="field"><div class="k">${k}</div><div class="v">${esc(v)}</div></div>`
  ).join('');
  document.getElementById('modalBg').classList.add('open');
}

function closeModal() {
  document.getElementById('modalBg').classList.remove('open');
}

init();
</script>
</body>
</html>
"""


def query_summary(conn: sqlite3.Connection) -> dict:
    total = conn.execute(
        "SELECT COUNT(*) FROM myscheme_schemes WHERE source = 'myscheme_api'"
    ).fetchone()[0]
    by_level = {
        (row["level"] or "Unspecified"): row["cnt"]
        for row in conn.execute(
            "SELECT level, COUNT(*) AS cnt FROM myscheme_schemes WHERE source = 'myscheme_api' GROUP BY level"
        ).fetchall()
    }
    with_elig = conn.execute(
        "SELECT COUNT(*) FROM myscheme_schemes WHERE source = 'myscheme_api' AND TRIM(eligibility) != ''"
    ).fetchone()[0]
    with_docs = conn.execute(
        "SELECT COUNT(*) FROM myscheme_schemes WHERE source = 'myscheme_api' AND TRIM(documents_text) != ''"
    ).fetchone()[0]
    sources = [
        {
            "name": "myscheme_api",
            "rows_stored": total,
        }
    ]
    levels = [
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT level FROM myscheme_schemes WHERE source = 'myscheme_api' AND level IS NOT NULL AND level != '' ORDER BY level"
        ).fetchall()
    ]
    states_set: set[str] = set()
    cats_set: set[str] = set()
    for r in conn.execute(
        "SELECT states, categories FROM myscheme_schemes WHERE source = 'myscheme_api'"
    ).fetchall():
        for st in json.loads(r[0] or "[]"):
            if st and st.upper() != "ALL":
                states_set.add(st)
        cats_set.update(json.loads(r[1] or "[]"))
    return {
        "total_schemes": total,
        "by_level": by_level,
        "with_eligibility": with_elig,
        "with_benefits": with_docs,
        "sources": sources,
        "facets": {
            "levels": levels,
            "states": sorted(states_set),
            "categories": sorted(cats_set),
        },
    }


def query_schemes(conn: sqlite3.Connection, params: dict[str, list[str]]) -> dict:
    q = (params.get("q") or [""])[0].strip()
    level = (params.get("level") or [""])[0].strip()
    state = (params.get("state") or [""])[0].strip()
    category = (params.get("category") or [""])[0].strip()
    has_elig = (params.get("has_elig") or ["0"])[0] == "1"
    limit = min(100, max(1, int((params.get("limit") or ["25"])[0])))
    offset = max(0, int((params.get("offset") or ["0"])[0]))

    where = ["s.source = 'myscheme_api'"]
    args: list = []
    if q:
        tokens = [t for t in q.replace('"', "").split() if t]
        if tokens:
            fts_query = " ".join(f'"{t}"*' for t in tokens)
            where.append(
                "s.slug IN (SELECT slug FROM myscheme_schemes_fts WHERE myscheme_schemes_fts MATCH ?)"
            )
            args.append(fts_query)
    if level:
        where.append("s.level = ?")
        args.append(level)
    if state:
        where.append("(s.states LIKE ? OR s.states LIKE '%\"ALL\"%' OR LOWER(COALESCE(s.level, '')) = 'central')")
        args.append(f'%"{state}"%')
    if category:
        where.append("s.categories LIKE ?")
        args.append(f'%"{category}"%')
    if has_elig:
        where.append("TRIM(s.eligibility) != ''")

    where_sql = "WHERE " + " AND ".join(where)
    base_from = f"FROM myscheme_schemes s {where_sql}"

    total = conn.execute(f"SELECT COUNT(*) {base_from}", args).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT s.id, s.slug AS source_key, s.name, s.level, s.states_text AS state,
               COALESCE(s.ministry, s.department) AS ministry_department,
               s.categories_text AS category, s.eligibility, s.source AS source_name
        {base_from}
        ORDER BY s.id
        LIMIT ? OFFSET ?
        """,
        [*args, limit, offset],
    ).fetchall()
    return {"total": total, "items": [dict(r) for r in rows]}


def query_scheme_detail(conn: sqlite3.Connection, scheme_id: int) -> dict | None:
    row = conn.execute(
        """
        SELECT s.*, s.source AS source_name, s.states_text AS state,
               COALESCE(s.ministry, s.department) AS ministry_department,
               s.categories_text AS category
        FROM myscheme_schemes s
        WHERE s.id = ? AND s.source = 'myscheme_api'
        """,
        (scheme_id,),
    ).fetchone()
    return dict(row) if row else None


class DashboardHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        conn = get_connection(DB_PATH)
        try:
            if parsed.path == "/api/summary":
                self._send_json(200, query_summary(conn))
            elif parsed.path == "/api/schemes":
                self._send_json(200, query_schemes(conn, parse_qs(parsed.query)))
            elif parsed.path == "/api/scheme":
                qs = parse_qs(parsed.query)
                sid = int((qs.get("id") or ["0"])[0])
                detail = query_scheme_detail(conn, sid)
                if detail is None:
                    self._send_json(404, {"error": "Not found"})
                else:
                    self._send_json(200, detail)
            else:
                self._send_json(404, {"error": "Unknown route"})
        finally:
            conn.close()

    def log_message(self, format: str, *args) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local scheme_db dashboard.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--check", action="store_true", help="Verify query functions and exit.")
    args = parser.parse_args()

    if args.check:
        conn = get_connection(DB_PATH)
        try:
            s = query_summary(conn)
            q = query_schemes(conn, {"q": ["farmer"], "limit": ["5"], "offset": ["0"]})
            d = query_scheme_detail(conn, q["items"][0]["id"]) if q["items"] else None
            print(json.dumps({"total_schemes": s["total_schemes"], "farmer_hits": q["total"], "detail_ok": d is not None}))
        finally:
            conn.close()
        return

    server = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    print(f"Dashboard serving on http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
