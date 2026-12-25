"""Hindi + English number parser following B3 rules exactly."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from src.voice.normalise import normalise_text, strip_anusvara

DEFAULT_NUMBERS_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "numbers_hi.json"
_NUM_RE = re.compile(r"^\d+(?:\.\d+)?$")


def _load_tables(path: Path = DEFAULT_NUMBERS_PATH) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))

    def _norm_key(k: str) -> str:
        toks = normalise_text(k)
        return toks[0] if toks else k.lower()

    words: dict[str, float] = {}
    for k, v in raw["words"].items():
        nk = _norm_key(k)
        words[nk] = float(v)
        stripped = strip_anusvara(nk)
        if stripped not in words:
            words[stripped] = float(v)

    hundred = {_norm_key(k) for k in raw["hundred"]}
    hundred |= {strip_anusvara(k) for k in list(hundred)}

    multipliers: dict[str, float] = {}
    for k, v in raw["multipliers"].items():
        nk = _norm_key(k)
        multipliers[nk] = float(v)
        multipliers[strip_anusvara(nk)] = float(v)

    fractions: dict[str, dict[str, Any]] = {}
    for k, v in raw["fractions"].items():
        nk = _norm_key(k)
        fractions[nk] = v
        fractions[strip_anusvara(nk)] = v

    return {
        "words": words,
        "english_tens": set(raw["english_tens"]),
        "english_units": {k: float(v) for k, v in raw["english_units"].items()},
        "hundred": hundred,
        "multipliers": multipliers,
        "fractions": fractions,
    }


_TABLES = _load_tables()


def _plain_value(tok: str) -> float | None:
    if _NUM_RE.match(tok):
        return float(tok)
    w = _TABLES["words"]
    if tok in w:
        return w[tok]
    st = strip_anusvara(tok)
    if st in w:
        return w[st]
    return None


def parse_number(tokens: list[str], start: int) -> tuple[float, int] | None:
    """Parse a number starting at tokens[start] -> (value, next_index) or None."""
    n = len(tokens)
    i = start
    total = 0.0
    current: float | None = None
    can_add = True
    consumed = 0
    prev_was_en_tens = False

    while i < n:
        tok = tokens[i]
        if tok == "|":
            break
        tok_s = strip_anusvara(tok)

        # Fraction words
        frac = _TABLES["fractions"].get(tok) or _TABLES["fractions"].get(tok_s)
        if frac is not None:
            if current is not None and not can_add:
                break
            ftype = frac["type"]
            if ftype == "fixed":
                current = float(frac["value"])
                can_add = False
                consumed += 1
                prev_was_en_tens = False
                i += 1
                continue
            elif ftype == "plus_quarter_opt":
                nxt = _plain_value(tokens[i + 1]) if i + 1 < n else None
                if nxt is not None:
                    current = nxt + 0.25
                    i += 2
                    consumed += 2
                else:
                    current = 1.25
                    i += 1
                    consumed += 1
                can_add = False
                prev_was_en_tens = False
                continue
            elif ftype == "plus_half_req":
                nxt = _plain_value(tokens[i + 1]) if i + 1 < n else None
                if nxt is None:
                    break
                current = nxt + 0.5
                i += 2
                consumed += 2
                can_add = False
                prev_was_en_tens = False
                continue
            elif ftype == "minus_quarter_req":
                nxt = _plain_value(tokens[i + 1]) if i + 1 < n else None
                if nxt is None:
                    break
                current = nxt - 0.25
                i += 2
                consumed += 2
                can_add = False
                prev_was_en_tens = False
                continue

        # Plain number (digits, decimal, Hindi 0-99, English word)
        pv = _plain_value(tok)
        if pv is not None:
            if current is not None and not can_add:
                if prev_was_en_tens and tok in _TABLES["english_units"]:
                    current += _TABLES["english_units"][tok]
                    prev_was_en_tens = False
                    consumed += 1
                    i += 1
                    continue
                break
            if current is not None and can_add:
                current += pv
            else:
                current = pv
            can_add = False
            consumed += 1
            prev_was_en_tens = tok in _TABLES["english_tens"]
            i += 1
            continue

        # Hundred ("sau" / "so" / "hundred")
        if tok in _TABLES["hundred"] or tok_s in _TABLES["hundred"]:
            current = (current if current is not None else 1.0) * 100.0
            can_add = True
            consumed += 1
            prev_was_en_tens = False
            i += 1
            continue

        # Multipliers (hazaar / lakh / crore)
        mult = _TABLES["multipliers"].get(tok) or _TABLES["multipliers"].get(tok_s)
        if mult is not None:
            total += (current if current is not None else 1.0) * mult
            current = None
            can_add = True
            consumed += 1
            prev_was_en_tens = False
            i += 1
            continue

        break

    if consumed == 0:
        return None
    val = total + (current or 0.0)
    if val.is_integer():
        return int(val), i
    return round(val, 6), i
