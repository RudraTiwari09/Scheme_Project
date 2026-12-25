"""Deterministic parsing, text normalization, coverage, and direction utilities (A4)."""

from __future__ import annotations

import html
import re
from typing import Any

WORD_NUMS: dict[str, float] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
}

RELEVANT_KEYWORDS = {
    "must", "shall", "should", "only", "required", "eligible", "eligibility",
    "ineligible", "excluded", "exclusion", "except", "aged", "age", "years",
    "income", "annual", "lakh", "crore", "₹", "rs", "below", "above", "between",
    "resident", "domicile", "belong", "member", "household", "family", "bpl",
    "sc", "st", "obc", "ews", "minority", "woman", "women", "female", "male",
    "widow", "disab", "student", "studying", "farmer", "land", "hectare", "acre",
}

# Ordered direction patterns — processed strictly in order, consuming matched spans!
_DIR_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("UPPER_INCL", re.compile(
        r"\b("
        r"(?:must|shall|should|can|may)?\s*not\s+(?:be\s+|to\s+be\s+)?(?:more\s+than|greater\s+than|higher\s+than|above|exceed\w*|older\s+than)"
        r"|no\s+more\s+than|cannot\s+exceed\w*|can't\s+exceed\w*"
        r"|up\s*to|upto|maximum|at\s+most|within|or\s+below|and\s+below|or\s+less"
        r")\b",
        re.I,
    )),
    ("LOWER_INCL", re.compile(
        r"\b("
        r"(?:must|shall|should|can|may)?\s*not\s+(?:be\s+|to\s+be\s+)?(?:less\s+than|lower\s+than|below|under|younger\s+than)"
        r"|no\s+less\s+than"
        r"|at\s+least|minimum|or\s+above|and\s+above|or\s+more|and\s+over"
        r")\b",
        re.I,
    )),
    ("UPPER_STRICT", re.compile(
        r"\b(below|less than|under|lower than|younger than)\b",
        re.I,
    )),
    ("LOWER_STRICT", re.compile(
        r"\b(above|more than|exceed\w*|over|higher than|greater than|older than)\b",
        re.I,
    )),
]


def parse_amount(text: Any, period: str = "per_year") -> float | None:
    """Parse an Indian currency/number string into an annual INR float, or None."""
    if text is None:
        return None
    if period == "per_day":
        return None
    s = str(text).strip().lower()
    if not s:
        return None
    # Strip currency tokens, spaces, commas, trailing slash-dash
    s = re.sub(r"(?:₹|rs\.?|inr|rupees?|\s*/-\s*)", " ", s)
    s = s.replace(",", "").strip()

    # Reject compound amounts (e.g. "1 lakh 50 thousand") rather than silently understating them
    mult_hits = re.findall(r"\b(?:crore|crores|cr|lakh|lakhs|lac|lacs|lahk|lahks|lack|lacks|thousand|k)\b", s)
    if len(set(mult_hits)) > 1:
        return None

    # Multiplier detection
    mult = 1.0
    if re.search(r"\b(?:crore|crores|cr)\b", s):
        mult = 10_000_000.0
        s = re.sub(r"\b(?:crore|crores|cr)\b", " ", s)
    elif re.search(r"\b(?:lakh|lakhs|lac|lacs|lahk|lahks|lack|lacks)\b", s):
        mult = 100_000.0
        s = re.sub(r"\b(?:lakh|lakhs|lac|lacs|lahk|lahks|lack|lacks)\b", " ", s)
    elif re.search(r"\b(?:thousand|k)\b", s):
        mult = 1_000.0
        s = re.sub(r"\b(?:thousand|k)\b", " ", s)

    s = re.sub(r"\s+", " ", s).strip()

    # Handle "one and a half"
    val: float | None = None
    if "one and a half" in s:
        val = 1.5
    else:
        m = re.search(r"\d+(?:\.\d+)?", s)
        if m:
            val = float(m.group(0))
        else:
            for word, num in sorted(WORD_NUMS.items(), key=lambda kv: -len(kv[0])):
                if re.search(rf"\b{word}\b", s):
                    val = num
                    break
    if val is None:
        return None

    result = val * mult
    if period == "per_month":
        result *= 12.0
    return round(result, 4)


def parse_land(text: Any, unit: str = "hectare") -> float | None:
    """Parse land size into hectares; other units (bigha, guntha, kanal) -> None."""
    if text is None:
        return None
    s = str(text).strip().lower()
    if not s:
        return None
    if re.search(r"\b(?:bigha|guntha|kanal)\b", s):
        return None
    u = (unit or "").strip().lower()
    if u in ("other", "bigha", "guntha", "kanal"):
        return None
    if re.search(r"\bacres?\b", s):
        u = "acre"
    elif re.search(r"\b(?:hectares?|ha)\b", s):
        u = "hectare"
    s = s.replace(",", "")
    m = re.search(r"\d+(?:\.\d+)?", s)
    if not m:
        return None
    val = float(m.group(0))
    if u == "acre":
        return round(val * 0.404686, 6)
    if u in ("hectare", "ha", "none", ""):
        return round(val, 6)
    return None


def parse_age(text: Any) -> float | None:
    if text is None:
        return None
    s = str(text).strip().lower()
    if not s or "month" in s:
        return None
    m = re.search(r"\d+(?:\.\d+)?", s.replace(",", ""))
    return float(m.group(0)) if m else None


def parse_percent(text: Any) -> float | None:
    if text is None:
        return None
    s = str(text).strip().replace("%", "").replace(",", "")
    m = re.search(r"\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def clean_text_for_split(text: str | None) -> str:
    """F1: unescape HTML, flatten markdown links [text](url)->text, strip tags and list prefixes."""
    if not text:
        return ""
    s = html.unescape(str(text))
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"(?m)^\s*(?:[-•*]|\d+[.)]|\([a-z0-9]+\))\s*", "", s)
    return s


def norm_text(text: str | None) -> str:
    if not text:
        return ""
    s = html.unescape(str(text)).lower()
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    s = s.replace("–", "-").replace("—", "-")
    s = re.sub(r"[*_#>]+", " ", s)
    s = re.sub(r"^\s*(?:[-•*]|\d+[.)]|\([a-z0-9]+\))\s*", "", s)
    s = re.sub(r"(?m)^\s*(?:[-•*]|\d+[.)]|\([a-z0-9]+\))\s*", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def split_sentences(text: str | None) -> list[str]:
    cleaned = clean_text_for_split(text)
    if not cleaned:
        return []
    out: list[str] = []
    for line in cleaned.splitlines():
        line = re.sub(r"^\s*(?:[-•*]|\d+[.)]|\([a-z0-9]+\))\s*", "", line).strip()
        if not line:
            continue
        # Never split inside HTML entities or numbers/quotes on ';' or after 'Rs.' / 'Dr.' / 'Mr.' / 'Ms.' / 'No.'
        protected = re.sub(r"\b(Rs|Re|Dr|Mr|Ms|Mrs|No)\.\s+", lambda m: m.group(1) + "\uE000 ", line, flags=re.I)
        parts = [p.replace("\uE000 ", ". ") for p in re.split(r"(?:\.\s+|;(?![a-zA-Z0-9#]{1,8};))", protected)]
        for part in parts:
            p = part.strip()
            if p:
                out.append(p)
    return out


def is_relevant(sentence: str) -> bool:
    ns = norm_text(sentence)
    if not ns:
        return False
    tokens = set(re.findall(r"[a-z₹]+", ns))
    if tokens & RELEVANT_KEYWORDS:
        return True
    if "disab" in ns or "rs." in ns:
        return True
    return False


def _token_jaccard(a: str, b: str) -> float:
    ta = set(re.findall(r"[a-z0-9]+", norm_text(a)))
    tb = set(re.findall(r"[a-z0-9]+", norm_text(b)))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def accounted(sentence: str, texts: list[str]) -> bool:
    ns = norm_text(sentence)
    if not ns:
        return True
    for t in texts:
        nt = norm_text(t)
        if not nt:
            continue
        if ns in nt or nt in ns:
            return True
        if _token_jaccard(ns, nt) >= 0.6:
            return True
    return False


def direction_of(evidence: str) -> set[str]:
    """Extract direction tags by consuming spans in strict priority order."""
    remaining = str(evidence or "")
    found: set[str] = set()
    for tag, pat in _DIR_PATTERNS:
        if pat.search(remaining):
            found.add(tag)
            remaining = pat.sub(lambda m: " " * len(m.group(0)), remaining)
    return found


def direction_families(tags: set[str]) -> set[str]:
    fams: set[str] = set()
    for t in tags:
        if t.startswith("UPPER"):
            fams.add("UPPER")
        elif t.startswith("LOWER"):
            fams.add("LOWER")
    return fams
