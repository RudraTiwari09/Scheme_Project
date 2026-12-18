"""Authorized, API-first myScheme connector supporting 'mock' and 'api' modes."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def check_authorization(config_path: Path) -> dict[str, Any]:
    """Verify written myScheme authorization is explicitly enabled in config.json."""
    if not config_path.exists():
        raise PermissionError(f"Missing {config_path}. Refusing live API call.")
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    if cfg.get("myscheme_authorised") is not True or not str(cfg.get("authorisation_ref", "")).strip():
        raise PermissionError(
            "Blocked: config.json must have myscheme_authorised=true and a non-empty authorisation_ref."
        )
    return cfg


def save_raw(raw_dir: Path, name: str, payload: dict[str, Any]) -> tuple[Path, str]:
    """Save raw JSON payload to raw/myscheme_api/ before parsing and return (path, sha256)."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    out_path = raw_dir / f"{name}.json"
    out_path.write_text(text, encoding="utf-8")
    return out_path, digest


def parse_envelope(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate documented myScheme API envelope and return raw item list."""
    status_code = payload.get("statusCode")
    status = payload.get("status")
    if status_code != 200 or str(status).lower() != "success":
        err = payload.get("errorDescription") or "Unknown API error"
        raise RuntimeError(f"API returned failure ({status_code}): {err}")

    data = payload.get("data", [])
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for candidate in ("items", "hits", "schemes", "results"):
            if isinstance(data.get(candidate), list):
                return data[candidate]
        return [data]
    return []


def _check_robots(api_url: str, user_agent: str) -> bool:
    import requests

    parsed = urlparse(api_url)
    if not parsed.scheme or not parsed.netloc:
        return True
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    try:
        r = requests.get(robots_url, headers={"User-Agent": user_agent}, timeout=15)
        if r.status_code == 200:
            rp.parse(r.text.splitlines())
            return rp.can_fetch(user_agent, api_url)
    except Exception:
        return True
    return True


def fetch_live(
    api_url: str,
    api_key: str,
    user_agent: str,
    query: str,
    size: int = 10,
    lang: str = "en",
    delay_sec: float = 2.0,
) -> dict[str, Any]:
    """Perform a single polite, authorized API request matching documented parameters."""
    import requests

    if size < 1 or size > 100:
        raise ValueError("size must be between 1 and 100 (API limit).")
    if lang not in ("en", "hi"):
        raise ValueError("lang must be 'en' or 'hi'.")
    if delay_sec < 2.0:
        delay_sec = 2.0
    if not _check_robots(api_url, user_agent):
        raise PermissionError(f"Disallowed by robots.txt: {api_url}")

    headers = {
        "x-api-key": api_key,
        "User-Agent": user_agent,
        "Accept": "application/json",
    }
    params = {"suggest": query, "size": size, "lang": lang}

    time.sleep(delay_sec)
    resp = requests.get(api_url, headers=headers, params=params, timeout=30)

    if resp.status_code in (403, 429):
        raise PermissionError(f"Host returned HTTP {resp.status_code}; stopping immediately.")
    resp.raise_for_status()
    return resp.json()


def _log_to_fetch_log(
    db_path: Path | None,
    key_or_url: str,
    status_code: int | None,
    ok: bool,
    error: str | None,
    authorised: bool,
) -> None:
    """Append an audit row to fetch_log without altering existing tables or logging secrets."""
    if db_path is None or not db_path.exists():
        return
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        row = conn.execute("SELECT id FROM sources WHERE name = 'myscheme_api'").fetchone()
        if row:
            source_id = int(row[0])
            conn.execute("UPDATE sources SET authorised = ? WHERE id = ?", (1 if authorised else 0, source_id))
        else:
            cur = conn.execute(
                """
                INSERT INTO sources (name, base_url, terms_url, license_note, access_method, authorised, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "myscheme_api",
                    "https://www.myscheme.gov.in",
                    "https://www.myscheme.gov.in/terms-of-use",
                    "Authorized myScheme API access only (requires written approval + x-api-key).",
                    "authorized_api_or_mock",
                    1 if authorised else 0,
                    "Connected via src/extract_myscheme_authorized.py",
                ),
            )
            source_id = int(cur.lastrowid)

        conn.execute(
            """
            INSERT INTO fetch_log (source_id, key_or_url, status_code, ok, error, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (source_id, key_or_url, status_code, 1 if ok else 0, error, utc_now()),
        )
        conn.commit()
    finally:
        conn.close()


def run_extraction(
    mode: str,
    config_path: Path,
    raw_dir: Path,
    query: str,
    size: int,
    lang: str,
    mock_file: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Run authorized API or local mock extraction, saving raw JSON and logging to fetch_log."""
    if size < 1 or size > 100:
        raise ValueError("size must be between 1 and 100 (API limit).")
    if lang not in ("en", "hi"):
        raise ValueError("lang must be 'en' or 'hi'.")

    authorised = False
    log_key = f"{mode}:{query}:lang={lang}:size={size}"
    try:
        if mode == "mock":
            if not mock_file or not mock_file.exists():
                raise FileNotFoundError(f"Mock file not found: {mock_file}")
            payload = json.loads(mock_file.read_text(encoding="utf-8"))
            source_tag = f"mock_{int(time.time())}"
            log_key = f"mock:{mock_file.name}"
        elif mode == "api":
            cfg = check_authorization(config_path)
            authorised = True
            api_url = os.environ.get("MYSCHEME_API_URL", "").strip()
            api_key = os.environ.get("MYSCHEME_API_KEY", "").strip()
            if not api_url or not api_key:
                raise EnvironmentError("Set MYSCHEME_API_URL and MYSCHEME_API_KEY in your environment/.env.")
            log_key = f"api:{api_url}?suggest={query}&size={size}&lang={lang}"
            payload = fetch_live(
                api_url=api_url,
                api_key=api_key,
                user_agent=cfg.get("user_agent", "scheme-research-project"),
                query=query,
                size=size,
                lang=lang,
                delay_sec=max(2.0, float(cfg.get("request_delay_seconds", 2.0))),
            )
            source_tag = f"api_{hashlib.md5(query.encode('utf-8')).hexdigest()[:8]}"
        else:
            raise ValueError(f"Unsupported mode: {mode}")

        raw_path, content_hash = save_raw(raw_dir, source_tag, payload)
        items = parse_envelope(payload)
        _log_to_fetch_log(db_path, log_key, int(payload.get("statusCode", 200)), True, None, authorised)
        return {
            "ok": True,
            "mode": mode,
            "fetched_at": utc_now(),
            "raw_path": str(raw_path),
            "content_hash": content_hash,
            "record_count": len(items),
            "sample_keys": sorted(items[0].keys()) if items and isinstance(items[0], dict) else [],
        }
    except Exception as exc:
        _log_to_fetch_log(db_path, log_key, None, False, str(exc), authorised)
        raise


def main() -> int:
    load_dotenv(BASE_DIR / ".env", override=False)
    parser = argparse.ArgumentParser(description="Authorized myScheme API / mock extractor.")
    parser.add_argument("--mode", choices=["api", "mock"], required=True)
    parser.add_argument("--config", type=Path, default=BASE_DIR / "config.json")
    parser.add_argument("--raw-dir", type=Path, default=BASE_DIR / "raw" / "myscheme_api")
    parser.add_argument("--db", type=Path, default=BASE_DIR / "data" / "schemes.db")
    parser.add_argument("--query", default="scholarship")
    parser.add_argument("--size", type=int, default=10)
    parser.add_argument("--lang", choices=["en", "hi"], default="en")
    parser.add_argument("--mock-file", type=Path, default=None)
    args = parser.parse_args()

    try:
        result = run_extraction(
            mode=args.mode,
            config_path=args.config,
            raw_dir=args.raw_dir,
            query=args.query,
            size=args.size,
            lang=args.lang,
            mock_file=args.mock_file,
            db_path=args.db,
        )
        print(json.dumps(result, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
