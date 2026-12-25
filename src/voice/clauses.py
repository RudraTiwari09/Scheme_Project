"""Clause splitter and B4 safety guards (C1 relation, C2 negation, C3 scheme words, C4 duration)."""

from __future__ import annotations

from src.voice.normalise import normalise_text, strip_anusvara


def _norm_set(words: set[str]) -> set[str]:
    out: set[str] = set()
    for w in words:
        toks = normalise_text(w)
        if toks:
            out.add(toks[0])
            out.add(strip_anusvara(toks[0]))
    return out


FIRST_PERSON = _norm_set({"मैं", "मै", "main", "mai", "i", "हम", "hum"})
CLAUSE_PREV = _norm_set({
    "है", "हैं", "hai", "hain", "हूं", "हुं", "hoon", "hun", "hu",
    "था", "थी", "tha", "thi", "और", "aur", "and", "but",
    "लेकिन", "मगर", "जबकि", "फिर", "then",
})
RELATION_WORDS = _norm_set({
    "मां", "मा", "माता", "पिता", "पापा", "मम्मी", "पति", "पत्नी", "बेटा", "बेटी",
    "बच्चा", "बच्चे", "बच्ची", "भाई", "बहन", "दादा", "दादी", "नाना", "नानी",
    "सास", "ससुर", "mother", "father", "wife", "husband", "son", "daughter",
    "child", "children", "brother", "sister", "grandfather", "grandmother",
    "mom", "dad", "maa", "papa", "beta", "beti", "bachcha", "bachche",
    "pati", "patni", "bhai", "behan",
})
NEGATION_WORDS = _norm_set({"नहीं", "नही", "ना", "nahi", "nahin", "not", "no", "never"})
SCHEME_WORDS = _norm_set({
    "योजना", "स्कीम", "scheme", "निधि", "सम्मान", "क्रेडिट", "credit",
    "कार्ड", "card", "लोन", "loan", "ऋण", "बीमा", "insurance",
    "पेंशन", "pension", "सहायता", "लाभ",
})
DURATION_AFTER = _norm_set({"से", "se", "तक", "पहले", "बाद", "ago", "अनुभव", "experience", "तजुर्बा"})
DURATION_BEFORE = _norm_set({"पिछले", "last", "past", "for"})

_SUBJECT_START = _norm_set({"मैं", "मै", "main", "mai", "i", "हम"})


def _in_set(tok: str, s: set[str]) -> bool:
    return tok in s or strip_anusvara(tok) in s


def split_clauses(tokens: list[str], orig_tokens: list[str] | None = None) -> list[dict]:
    """Split token stream into clause dicts with parallel original-case tokens."""
    clauses: list[list[int]] = []
    cur: list[int] = []
    for idx, tok in enumerate(tokens):
        if tok == "|":
            if cur:
                clauses.append(cur)
                cur = []
            continue
        if (
            cur
            and _in_set(tok, _SUBJECT_START)
            and _in_set(tokens[idx - 1], CLAUSE_PREV)
        ):
            clauses.append(cur)
            cur = [idx]
            continue
        cur.append(idx)
    if cur:
        clauses.append(cur)

    out = []
    for idxs in clauses:
        ctoks = [tokens[i] for i in idxs]
        has_rel = any(_in_set(t, RELATION_WORDS) for t in ctoks)
        # First-person pronoun: Roman "main" counts as "I" only at clause start or after CLAUSE_PREV
        has_fp = False
        for k, t in enumerate(ctoks):
            if t == "main":
                if k == 0 or _in_set(ctoks[k - 1], CLAUSE_PREV):
                    has_fp = True
            elif _in_set(t, FIRST_PERSON):
                has_fp = True
        out.append({
            "tokens": ctoks,
            "orig_tokens": [orig_tokens[i] for i in idxs] if orig_tokens else ctoks,
            "has_relation": has_rel,
            "has_first_person": has_fp,
        })
    return out


def has_relation_before(tokens: list[str], pos: int, window: int = 3) -> bool:
    lo = max(0, pos - window)
    return any(_in_set(tokens[k], RELATION_WORDS) for k in range(lo, pos))


def is_negated(tokens: list[str], pos: int, *, after: int = 3, before: int = 2) -> bool:
    lo = max(0, pos - before)
    hi = min(len(tokens), pos + 1 + after)
    return any(_in_set(tokens[k], NEGATION_WORDS) for k in range(lo, hi) if k != pos)


def is_scheme_word_after(tokens: list[str], pos: int, window: int = 2) -> bool:
    hi = min(len(tokens), pos + 1 + window)
    return any(_in_set(tokens[k], SCHEME_WORDS) for k in range(pos + 1, hi))


def is_duration_year(tokens: list[str], num_start: int, unit_pos: int) -> bool:
    if unit_pos + 1 < len(tokens) and _in_set(tokens[unit_pos + 1], DURATION_AFTER):
        return True
    if num_start > 0 and _in_set(tokens[num_start - 1], DURATION_BEFORE):
        return True
    return False
