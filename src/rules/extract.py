"""Offline structured rule extractor with caching, retries, dry-run, and spend cap (A5)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from typing import Any, Callable
import urllib.error
import urllib.request

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules.build import load_variables, validate_and_build  # noqa: E402
from src.rules.db import DEFAULT_DB_PATH, audit, migrate  # noqa: E402

PROMPT_PATH = PROJECT_ROOT / "prompts" / "extract_v1.md"
CONFIG_PATH = PROJECT_ROOT / "scheme_db" / "config.json"


def _load_env_key(name: str) -> str | None:
    if os.environ.get(name):
        return os.environ[name]
    for env_path in (PROJECT_ROOT / ".env", PROJECT_ROOT / "scheme_db" / ".env"):
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if s.startswith(f"{name}="):
                    return s.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def _build_variables_table() -> str:
    vmap, _ = load_variables()
    lines = []
    for v in vmap.values():
        vals = ", ".join(v["allowed_values"]) if v["allowed_values"] else (v["unit"] or "-")
        lines.append(f"- {v['name']} | {v['type']} | {vals}")
    return "\n".join(lines)


def load_prompt(prompt_path: Path = PROMPT_PATH) -> tuple[str, str]:
    raw = prompt_path.read_text(encoding="utf-8")
    injected = raw.replace(
        "VARIABLES: (injected table: name | type | allowed values)",
        "VARIABLES:\n" + _build_variables_table(),
    )
    version = prompt_path.stem
    return version, injected


def make_cache_key(prompt_version: str, model: str, elig_text: str, excl_text: str) -> str:
    payload = f"{prompt_version}|{model}|{elig_text or ''}|{excl_text or ''}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _parse_json_object(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    s = raw.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", s, re.S)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def _call_ollama(prompt: str, model: str) -> str:
    url = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434") + "/api/generate"
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "options": {"temperature": 0}}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data.get("response", "")


def _call_gemini(prompt: str, model: str) -> str:
    api_key = _load_env_key("GEMINI_API_KEY") or _load_env_key("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not found in .env or environment.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data["candidates"][0]["content"]["parts"][0]["text"]


def extract_one(
    conn: sqlite3.Connection,
    row: dict[str, Any],
    prompt_version: str,
    system_prompt: str,
    model: str,
    call_fn: Callable[[str], str],
    max_retries: int = 2,
) -> dict[str, Any]:
    """Extract, cache, validate, and store rules for one scheme."""
    slug = row["slug"]
    elig = (row.get("eligibility") or "").strip()
    excl = (row.get("exclusions") or "").strip()
    age_ranges = row.get("age_ranges")

    now = datetime.now(timezone.utc).isoformat()
    text_hash = hashlib.sha256(f"{elig}|{excl}".encode("utf-8")).hexdigest()

    if not elig and not excl:
        conn.execute(
            """INSERT OR REPLACE INTO scheme_rules
               (slug, rules_json, status, open_items_json, preferences_json, prompt_version, model, text_hash, extracted_at)
               VALUES (?, NULL, 'no_rules', '[]', '[]', ?, ?, ?, ?)""",
            (slug, prompt_version, model, text_hash, now),
        )
        audit(conn, slug, "no_source_text", {})
        return {"slug": slug, "status": "no_rules", "cached": True, "open_items": []}

    cache_key = make_cache_key(prompt_version, model, elig, excl)
    cached_row = conn.execute(
        "SELECT raw_response FROM extraction_cache WHERE cache_key = ?",
        (cache_key,),
    ).fetchone()

    raw_response: str | None = cached_row[0] if cached_row else None
    used_cache = raw_response is not None
    parsed: dict[str, Any] | None = _parse_json_object(raw_response) if raw_response else None

    if parsed is None:
        base_prompt = (
            f"{system_prompt}\n\n"
            f"INPUT:\n"
            f"scheme_name: {row.get('name') or slug}\n"
            f"eligibility_text: {elig or '(empty)'}\n"
            f"exclusions_text: {excl or '(empty)'}\n"
            f"output:"
        )
        last_err = ""
        for attempt in range(max_retries + 1):
            p_text = base_prompt if attempt == 0 else f"{base_prompt}\n(Previous output failed: {last_err}. Return ONE valid JSON object only.)"
            try:
                raw_response = call_fn(p_text)
                parsed = _parse_json_object(raw_response)
                if parsed is not None:
                    break
                last_err = "invalid JSON"
            except Exception as exc:
                last_err = str(exc)[:160]
                time.sleep(min(2 ** attempt, 8))
        if parsed is not None and raw_response:
            conn.execute(
                "INSERT OR REPLACE INTO extraction_cache (cache_key, raw_response, created_at) VALUES (?, ?, ?)",
                (cache_key, raw_response, now),
            )

    built = validate_and_build(parsed, elig, excl, age_ranges_raw=age_ranges)
    conn.execute(
        """INSERT OR REPLACE INTO scheme_rules
           (slug, rules_json, status, open_items_json, preferences_json, prompt_version, model, text_hash, extracted_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            slug,
            json.dumps(built["rules"], ensure_ascii=False) if built["rules"] else None,
            built["status"],
            json.dumps(built["open_items"], ensure_ascii=False),
            json.dumps(built["preferences"], ensure_ascii=False),
            prompt_version,
            model,
            text_hash,
            now,
        ),
    )
    for ev in built["audit_events"]:
        audit(conn, slug, ev.get("event", "decision"), ev)
    return {"slug": slug, "status": built["status"], "cached": used_cache, "open_items": built["open_items"]}


def estimate_dry_run(db_path: Path = DEFAULT_DB_PATH, prompt_path: Path = PROMPT_PATH) -> dict[str, Any]:
    _, sys_prompt = load_prompt(prompt_path)
    prompt_chars = len(sys_prompt)
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT slug, eligibility, exclusions FROM myscheme_schemes WHERE source = 'myscheme_api'"
        ).fetchall()
    finally:
        conn.close()

    non_empty = 0
    total_input_chars = 0
    for _slug, elig, excl in rows:
        e1 = (elig or "").strip()
        e2 = (excl or "").strip()
        if e1 or e2:
            non_empty += 1
            total_input_chars += prompt_chars + len(e1) + len(e2)
    est_in_tokens = total_input_chars // 4
    est_out_tokens = non_empty * 300
    # Approximate Gemini 2.5 Flash paid list pricing ($0.30/1M in, $2.50/1M out) for reference
    est_cost_usd = round((est_in_tokens / 1_000_000) * 0.30 + (est_out_tokens / 1_000_000) * 2.50, 2)
    return {
        "total_schemes": len(rows),
        "non_empty_text": non_empty,
        "empty_text_no_rules": len(rows) - non_empty,
        "estimated_input_tokens": est_in_tokens,
        "estimated_output_tokens": est_out_tokens,
        "estimated_cost_usd_gemini_flash": est_cost_usd,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract structured eligibility rules.")
    parser.add_argument("--dry-run", action="store_true", help="Print counts and token/cost estimate without API calls.")
    parser.add_argument("--prompt", type=Path, default=PROMPT_PATH)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    migrate(DEFAULT_DB_PATH)
    if args.dry_run:
        print(json.dumps(estimate_dry_run(DEFAULT_DB_PATH, args.prompt), indent=2))
        return 0

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    provider = cfg.get("extraction_provider", "gemini")
    model = cfg.get("extraction_model", "gemini-2.5-flash")
    max_spend = float(cfg.get("max_spend_usd", 0.0))

    if provider != "ollama" and max_spend <= 0.0:
        print("STOPPED: max_spend_usd is $0.00 for hosted provider. Use --dry-run, configure Ollama, or raise max_spend_usd.")
        return 1

    prompt_version, sys_prompt = load_prompt(args.prompt)
    call_fn = (lambda p: _call_ollama(p, model)) if provider == "ollama" else (lambda p: _call_gemini(p, model))

    conn = sqlite3.connect(DEFAULT_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT slug, name, eligibility, exclusions, age_ranges FROM myscheme_schemes WHERE source = 'myscheme_api' ORDER BY (CASE WHEN LOWER(level)='central' THEN 0 ELSE 1 END), slug"
        ).fetchall()
        if args.limit > 0:
            rows = rows[: args.limit]
        for r in rows:
            extract_one(conn, dict(r), prompt_version, sys_prompt, model, call_fn)
        conn.commit()
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
