"""Shared database, HTTP politeness, raw storage, and upsert utilities."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from dotenv import load_dotenv
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "schemes.db"
CONFIG_PATH = BASE_DIR / "config.json"
RAW_DIR = BASE_DIR / "raw"
LOG_DIR = BASE_DIR / "logs"

load_dotenv(BASE_DIR / ".env")

HASH_TEXT_FIELDS = (
    "name",
    "level",
    "state",
    "ministry_department",
    "category",
    "tags",
    "target_groups",
    "description",
    "benefits",
    "eligibility",
    "exclusions",
    "application_process",
    "documents_required",
    "official_url",
    "source_url",
    "source_last_updated",
)


class HostBlockedError(RuntimeError):
    """Raised when a host returns 403 or 429 three times."""


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_config() -> dict[str, Any]:
    """Load config.json from scheme_db root."""
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Open SQLite connection with foreign keys and WAL enabled."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def ensure_source(
    conn: sqlite3.Connection,
    name: str,
    base_url: str | None = None,
    terms_url: str | None = None,
    license_note: str | None = None,
    access_method: str | None = None,
    authorised: int = 0,
    notes: str | None = None,
) -> int:
    """Insert or update a source row and return its id."""
    row = conn.execute("SELECT id FROM sources WHERE name = ?", (name,)).fetchone()
    if row:
        conn.execute(
            """
            UPDATE sources
            SET base_url = COALESCE(?, base_url),
                terms_url = COALESCE(?, terms_url),
                license_note = COALESCE(?, license_note),
                access_method = COALESCE(?, access_method),
                authorised = ?,
                notes = COALESCE(?, notes)
            WHERE id = ?
            """,
            (base_url, terms_url, license_note, access_method, authorised, notes, row["id"]),
        )
        conn.commit()
        return int(row["id"])
    cur = conn.execute(
        """
        INSERT INTO sources (name, base_url, terms_url, license_note, access_method, authorised, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (name, base_url, terms_url, license_note, access_method, authorised, notes),
    )
    conn.commit()
    return int(cur.lastrowid)


def sanitize_key(key: str) -> str:
    """Convert a source key into a safe filename stem."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", key.strip())
    return cleaned[:150] or hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def save_raw(source_name: str, key: str, content: bytes | str, ext: str) -> str:
    """Persist raw response bytes/text to raw/<source>/<key>.<ext> before parsing."""
    ext_clean = ext.lstrip(".")
    target_dir = RAW_DIR / sanitize_key(source_name)
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{sanitize_key(key)}.{ext_clean}"
    if isinstance(content, bytes):
        target_path.write_bytes(content)
    else:
        target_path.write_text(content, encoding="utf-8")
    return str(target_path.relative_to(BASE_DIR))


def clean_val(val: Any) -> str | None:
    """Normalize blank values to None without altering verbatim text."""
    if val is None:
        return None
    if isinstance(val, (list, tuple)):
        joined = "\n".join(str(x).strip() for x in val if x is not None and str(x).strip())
        return joined if joined else None
    text = str(val).strip()
    return text if text else None


def compute_content_hash(record: dict[str, Any]) -> str:
    """Compute SHA-256 over the verbatim text fields of a scheme record."""
    payload = {field: clean_val(record.get(field)) for field in HASH_TEXT_FIELDS}
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def parse_documents_required(raw_text: str | None) -> list[str]:
    """Split clearly delimited document lists; preserve original text if unsure."""
    if not raw_text:
        return []
    text = raw_text.strip()
    if not text:
        return []
    lines = [line.strip() for line in text.splitlines() if line.strip()]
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


def _sync_scheme_children(
    conn: sqlite3.Connection,
    scheme_id: int,
    documents_required: str | None,
    faqs: list[dict[str, str]] | None,
) -> None:
    """Refresh parsed document rows and FAQs for an inserted or updated scheme."""
    conn.execute("DELETE FROM scheme_documents WHERE scheme_id = ?", (scheme_id,))
    for doc_name in parse_documents_required(documents_required):
        conn.execute(
            "INSERT INTO scheme_documents (scheme_id, document_name, notes) VALUES (?, ?, ?)",
            (scheme_id, doc_name, None),
        )
    if faqs is not None:
        conn.execute("DELETE FROM scheme_faqs WHERE scheme_id = ?", (scheme_id,))
        for faq in faqs:
            q = clean_val(faq.get("question"))
            a = clean_val(faq.get("answer"))
            if q:
                conn.execute(
                    "INSERT INTO scheme_faqs (scheme_id, question, answer) VALUES (?, ?, ?)",
                    (scheme_id, q, a),
                )


def upsert_scheme(conn: sqlite3.Connection, record: dict[str, Any]) -> tuple[str, int]:
    """Insert or update a scheme using SHA-256 change detection and history archival.

    Returns (action, scheme_id) where action is 'inserted', 'unchanged', or 'updated'.
    """
    source_id = int(record["source_id"])
    source_key = str(record["source_key"]).strip()
    fetched_at = record.get("fetched_at") or utc_now_iso()
    content_hash = compute_content_hash(record)

    existing = conn.execute(
        "SELECT * FROM schemes WHERE source_id = ? AND source_key = ?",
        (source_id, source_key),
    ).fetchone()

    if existing is None:
        cols = [
            "source_id",
            "source_key",
            "name",
            "level",
            "state",
            "ministry_department",
            "category",
            "tags",
            "target_groups",
            "description",
            "benefits",
            "eligibility",
            "exclusions",
            "application_process",
            "documents_required",
            "official_url",
            "source_url",
            "source_last_updated",
            "fetched_at",
            "content_hash",
            "raw_path",
            "status",
            "verified",
        ]
        values = [
            source_id,
            source_key,
            clean_val(record.get("name")) or "",
            clean_val(record.get("level")),
            clean_val(record.get("state")),
            clean_val(record.get("ministry_department")),
            clean_val(record.get("category")),
            clean_val(record.get("tags")),
            clean_val(record.get("target_groups")),
            clean_val(record.get("description")),
            clean_val(record.get("benefits")),
            clean_val(record.get("eligibility")),
            clean_val(record.get("exclusions")),
            clean_val(record.get("application_process")),
            clean_val(record.get("documents_required")),
            clean_val(record.get("official_url")),
            clean_val(record.get("source_url")),
            clean_val(record.get("source_last_updated")),
            fetched_at,
            content_hash,
            clean_val(record.get("raw_path")),
            clean_val(record.get("status")) or "active",
            int(record.get("verified", 0)),
        ]
        placeholders = ", ".join("?" for _ in cols)
        cur = conn.execute(
            f"INSERT INTO schemes ({', '.join(cols)}) VALUES ({placeholders})",
            values,
        )
        scheme_id = int(cur.lastrowid)
        _sync_scheme_children(
            conn,
            scheme_id,
            clean_val(record.get("documents_required")),
            record.get("faqs"),
        )
        conn.commit()
        return ("inserted", scheme_id)

    scheme_id = int(existing["id"])
    if existing["content_hash"] == content_hash:
        conn.execute(
            "UPDATE schemes SET fetched_at = ? WHERE id = ?",
            (fetched_at, scheme_id),
        )
        conn.commit()
        return ("unchanged", scheme_id)

    history_dir = RAW_DIR / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    ts_slug = fetched_at.replace(":", "-")
    history_path = history_dir / f"scheme_{scheme_id}_{ts_slug}.json"
    history_path.write_text(
        json.dumps(dict(existing), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    conn.execute(
        """
        UPDATE schemes
        SET name = ?, level = ?, state = ?, ministry_department = ?, category = ?,
            tags = ?, target_groups = ?, description = ?, benefits = ?, eligibility = ?,
            exclusions = ?, application_process = ?, documents_required = ?, official_url = ?,
            source_url = ?, source_last_updated = ?, fetched_at = ?, content_hash = ?,
            raw_path = ?, status = ?, verified = ?
        WHERE id = ?
        """,
        (
            clean_val(record.get("name")) or "",
            clean_val(record.get("level")),
            clean_val(record.get("state")),
            clean_val(record.get("ministry_department")),
            clean_val(record.get("category")),
            clean_val(record.get("tags")),
            clean_val(record.get("target_groups")),
            clean_val(record.get("description")),
            clean_val(record.get("benefits")),
            clean_val(record.get("eligibility")),
            clean_val(record.get("exclusions")),
            clean_val(record.get("application_process")),
            clean_val(record.get("documents_required")),
            clean_val(record.get("official_url")),
            clean_val(record.get("source_url")),
            clean_val(record.get("source_last_updated")),
            fetched_at,
            content_hash,
            clean_val(record.get("raw_path")) or existing["raw_path"],
            clean_val(record.get("status")) or existing["status"],
            int(record.get("verified", existing["verified"])),
            scheme_id,
        ),
    )
    _sync_scheme_children(
        conn,
        scheme_id,
        clean_val(record.get("documents_required")),
        record.get("faqs"),
    )
    conn.commit()
    return ("updated", scheme_id)


def is_fetched_ok(conn: sqlite3.Connection, source_id: int, key_or_url: str) -> bool:
    """Return True if key_or_url already has an ok=1 entry in fetch_log."""
    row = conn.execute(
        "SELECT 1 FROM fetch_log WHERE source_id = ? AND key_or_url = ? AND ok = 1 LIMIT 1",
        (source_id, key_or_url),
    ).fetchone()
    return row is not None


def log_fetch(
    conn: sqlite3.Connection,
    source_id: int,
    key_or_url: str,
    status_code: int | None,
    ok: bool,
    error: str | None = None,
) -> None:
    """Record a fetch attempt in fetch_log."""
    conn.execute(
        """
        INSERT INTO fetch_log (source_id, key_or_url, status_code, ok, error, fetched_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (source_id, key_or_url, status_code, 1 if ok else 0, error, utc_now_iso()),
    )
    conn.commit()


class PoliteHttpClient:
    """Single-threaded HTTP client enforcing per-host delay, retries, and 403/429 stops."""

    def __init__(self, user_agent: str | None = None, min_delay: float = 2.0) -> None:
        cfg = load_config()
        self.user_agent = user_agent or cfg["user_agent"]
        self.min_delay = max(min_delay, float(cfg.get("request_delay_seconds", 2.0)))
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": self.user_agent})
        self._last_request_by_host: dict[str, float] = {}
        self._block_count_by_host: dict[str, int] = {}
        self._robots_by_host: dict[str, RobotFileParser | None] = {}

    def _wait_for_host(self, host: str) -> None:
        last = self._last_request_by_host.get(host)
        if last is not None:
            elapsed = time.monotonic() - last
            if elapsed < self.min_delay:
                time.sleep(self.min_delay - elapsed)
        self._last_request_by_host[host] = time.monotonic()

    def check_robots(self, url: str) -> bool:
        """Fetch and evaluate robots.txt for the target host once per session."""
        parsed = urlparse(url)
        host = parsed.netloc
        if host not in self._robots_by_host:
            robots_url = f"{parsed.scheme}://{host}/robots.txt"
            rp = RobotFileParser()
            try:
                resp = self.get(robots_url, check_robots_first=False, timeout=20)
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                    self._robots_by_host[host] = rp
                else:
                    self._robots_by_host[host] = None
            except Exception:
                self._robots_by_host[host] = None
        rp = self._robots_by_host[host]
        if rp is None:
            return True
        return rp.can_fetch(self.user_agent, url)

    def get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        timeout: int = 30,
        check_robots_first: bool = True,
    ) -> requests.Response:
        """Perform polite GET with 2s per-host spacing and retry on 5xx/timeouts."""
        host = urlparse(url).netloc
        if self._block_count_by_host.get(host, 0) >= 3:
            raise HostBlockedError(f"Host {host} stopped after 3x 403/429 responses.")
        if check_robots_first and not self.check_robots(url):
            raise PermissionError(f"Disallowed by robots.txt: {url}")

        last_exc: Exception | None = None
        for attempt in range(4):
            self._wait_for_host(host)
            try:
                resp = self.session.get(url, params=params, timeout=timeout)
                if resp.status_code in (403, 429):
                    self._block_count_by_host[host] = self._block_count_by_host.get(host, 0) + 1
                    if self._block_count_by_host[host] >= 3:
                        raise HostBlockedError(
                            f"Host {host} returned {resp.status_code} three times; stopping."
                        )
                    return resp
                if resp.status_code >= 500 and attempt < 3:
                    time.sleep(2 ** (attempt + 1))
                    continue
                return resp
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_exc = exc
                if attempt < 3:
                    time.sleep(2 ** (attempt + 1))
                    continue
                raise
        assert last_exc is not None
        raise last_exc
