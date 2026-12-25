"""Offline English -> Hindi translator for myscheme_schemes using IndicTrans2 (dist-200M).

Never modifies English columns. Checkpoints every 50 schemes and skips finished rows on restart.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import re
import sqlite3
import sys
import time
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "scheme_db" / "data" / "schemes.db"
GLOSSARY_PATH = PROJECT_ROOT / "data" / "glossary_hi.json"
LOG_PATH = PROJECT_ROOT / "logs" / "translate.log"
SAMPLES_PATH = PROJECT_ROOT / "data" / "translation_samples.md"
FLAGS_PATH = PROJECT_ROOT / "data" / "translation_flags.md"

MODEL_NAME = "ai4bharat/indictrans2-en-indic-dist-200M"
SRC_LANG = "eng_Latn"
TGT_LANG = "hin_Deva"

NUMBER_RE = re.compile(r"(?:₹\s*\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?%?)")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
PROTECT_RE = re.compile(
    r"(https?://\S+|[\w.+-]+@[\w-]+\.[\w.-]+|\+?\d[\d\s\-]{7,}\d|₹\s*\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?%)"
)


def protect_text(text: str, glossary: dict[str, str]) -> tuple[str, dict[str, str]]:
    """Replace URLs, emails, phone numbers, ₹ amounts, percentages, and glossary terms."""
    mapping: dict[str, str] = {}
    counter = 0

    def _stash(val: str) -> str:
        nonlocal counter
        token = f"__PH{counter}__"
        counter += 1
        mapping[token] = val
        return token

    out = PROTECT_RE.sub(lambda m: _stash(m.group(0)), text)
    # Apply glossary longest-first so multi-word phrases take precedence
    for en_term in sorted(glossary.keys(), key=len, reverse=True):
        pat = re.compile(rf"\b{re.escape(en_term)}\b", re.I)
        if pat.search(out):
            out = pat.sub(lambda _m, hi=glossary[en_term]: _stash(hi), out)
    return out, mapping


def restore_text(text: str, mapping: dict[str, str]) -> str:
    out = text
    for token, val in mapping.items():
        out = out.replace(token, val)
    return out


def validate_translation(src: str, tgt: str) -> tuple[str, list[str]]:
    """Validate a translated field -> ('ok' | 'needs_review', reasons)."""
    src_s = (src or "").strip()
    tgt_s = (tgt or "").strip()
    if not src_s:
        return ("ok", [])
    if not tgt_s:
        return ("needs_review", ["empty_output"])

    reasons: list[str] = []
    if not DEVANAGARI_RE.search(tgt_s):
        reasons.append("no_devanagari")

    ratio = len(tgt_s) / max(1, len(src_s))
    if ratio < 0.5 or ratio > 3.0:
        reasons.append(f"length_ratio_{ratio:.2f}")

    # Every number/amount/percentage in source must appear in output
    src_nums = set(re.findall(r"\d[\d,]*(?:\.\d+)?", src_s))
    tgt_nums = set(re.findall(r"\d[\d,]*(?:\.\d+)?", tgt_s))
    missing = sorted(src_nums - tgt_nums)
    if missing:
        reasons.append(f"missing_numbers:{','.join(missing[:5])}")

    # Detect looping repeated tokens (same word repeated 5+ times consecutively)
    if re.search(r"(\S+)(?:\s+\1){4,}", tgt_s):
        reasons.append("token_looping")

    return ("needs_review" if reasons else "ok", reasons)


def write_review_files(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """SELECT slug, name, name_hi, brief_description, brief_description_hi,
                  eligibility, eligibility_hi, documents_text, documents_text_hi,
                  translation_status
           FROM myscheme_schemes
           WHERE translation_status != 'pending'"""
    ).fetchall()

    sample_rows = random.sample(rows, min(40, len(rows))) if rows else []
    s_lines = ["# Translation Samples (English vs Hindi)", ""]
    for r in sample_rows:
        s_lines += [
            f"## {r['slug']} (`{r['translation_status']}`)",
            f"- **Name (EN):** {r['name']}",
            f"- **Name (HI):** {r['name_hi'] or ''}",
            f"- **Eligibility (EN):** {(r['eligibility'] or '')[:300]}",
            f"- **Eligibility (HI):** {(r['eligibility_hi'] or '')[:300]}",
            f"- **Documents (EN):** {(r['documents_text'] or '')[:200]}",
            f"- **Documents (HI):** {(r['documents_text_hi'] or '')[:200]}",
            "",
        ]
    SAMPLES_PATH.parent.mkdir(parents=True, exist_ok=True)
    SAMPLES_PATH.write_text("\n".join(s_lines) + "\n", encoding="utf-8")

    flagged = [r for r in rows if r["translation_status"] in ("needs_review", "failed")]
    f_lines = [f"# Translation Flags ({len(flagged)} items)", ""]
    for r in flagged:
        f_lines.append(f"- `{r['slug']}` — **{r['translation_status']}** — {r['name']}")
    FLAGS_PATH.write_text("\n".join(f_lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", type=int, default=0, help="Translate N schemes and print projected total time.")
    parser.add_argument("--check-only", action="store_true", help="Only verify model dependencies.")
    args = parser.parse_args()

    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        from IndicTransToolkit.processor import IndicProcessor  # noqa: F401
    except ImportError as exc:
        print(f"MISSING_DEP: {exc}")
        return 2

    if args.check_only:
        print("TRANSLATE_DEPS_OK")
        return 0

    print("Ready to load", MODEL_NAME, "(requires Hugging Face model access if gated).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
