"""Pure transcript normaliser following B2 rules exactly."""

from __future__ import annotations

import re
import unicodedata

_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_ZW_RE = re.compile(r"[\u200b\u200c\u200d\u200e\u200f\ufeff]")
_CURRENCY_WORD_RE = re.compile(
    r"(?:₹|\brs\.?(?=\s|\d|$)|\brupees?\b|\binr\b|(?<!\w)(?:रु\.?|रुपये|रुपए|रुपया)(?!\w))",
    re.I,
)
_K_NUM_RE = re.compile(r"\b(\d+(?:\.\d+)?)k\b", re.I)


def normalise_text(text: str) -> list[str]:
    """Return normalised token list with '|' marking sentence boundaries."""
    if not text:
        return []
    s = unicodedata.normalize("NFKC", str(text))
    s = _ZW_RE.sub("", s)
    s = s.lower()
    s = s.translate(_DEV_DIGITS)

    # Strip nukta (U+093C) via NFD->NFC, map chandrabindu to anusvara
    s = unicodedata.normalize("NFD", s)
    s = s.replace("\u093c", "")
    s = unicodedata.normalize("NFC", s)
    s = s.replace("ँ", "ं")

    # Remove commas between digits ("2,50,000" -> "250000")
    while True:
        ns = re.sub(r"(\d),(\d)", r"\1\2", s)
        if ns == s:
            break
        s = ns

    # Protect decimal points between digits
    s = re.sub(r"(\d)\.(\d)", lambda m: m.group(1) + "\uE001" + m.group(2), s)

    # Sentence boundaries -> " | "
    s = re.sub(r"[।.?!\n\r]+", " | ", s)

    # % and currency tokens
    s = s.replace("%", " percent ")
    s = _CURRENCY_WORD_RE.sub(" rupees ", s)

    # Turn 10k -> 10000
    def _k_repl(m: re.Match[str]) -> str:
        val = float(m.group(1)) * 1000
        return str(int(val)) if val.is_integer() else str(val)

    s = _K_NUM_RE.sub(_k_repl, s)

    # Other punctuation -> space (preserve | and decimal sentinel)
    s = re.sub(r"[,;:\"'()\[\]{}\-–—/\\]+", " ", s)
    s = s.replace("\uE001", ".")

    tokens = [tok for tok in s.split() if tok]
    return tokens


def strip_anusvara(token: str) -> str:
    """Remove Hindi nasal dot (U+0902) for tolerant ASR word matching."""
    return token.replace("\u0902", "")
