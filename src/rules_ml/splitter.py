"""Atomic clause splitter with HTML cleaning, section hints, and exception splitting (M2)."""

from __future__ import annotations

import hashlib
import html
import re
from typing import Any

_BLOCK_TAG_RE = re.compile(r"<\s*(?:br|/p|p|/li|li|/div|div|/tr|tr)\b[^>]*>", re.I)
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_TAG_RE = re.compile(r"<[^>]+>")
_LIST_PREFIX_RE = re.compile(
    r"^\s*(?:[•●▪–\-*]+\s*|\d+[.)]\s*|\(\d+\)\s*|\((?:i|ii|iii|iv|v|vi|vii|viii|ix|x)\)\s*|[a-z]\)\s*|\([a-z]\)\s*)+",
    re.I,
)
_HEADING_HINT_RE = re.compile(
    r"^(eligibility(?:\s+criteria)?|who\s+can\s+apply|exclusions?|not\s+eligible|ineligib(?:ility|le)|disqualifications?|note|relaxations?|preference(?:s|\s+will\s+be\s+given)?|priority|desirable)\b",
    re.I,
)
_EXCL_HEAD_RE = re.compile(r"^(?:exclusions?|not\s+eligible|ineligib(?:ility|le)|disqualifications?)\b", re.I)
_NOTE_HEAD_RE = re.compile(r"^(?:note|relaxations?)\b", re.I)
_OR_LIST_HEAD_RE = re.compile(
    r"(?:any\s+(?:one\s+)?of\s+the\s+following|either\s+of\s+the\s+following|following\s+(?:categories|groups|persons|applicants?|conditions|criteria|are\s+eligible)|under\s+the\s+following|in\s+case\s+of\s+the\s+following|categories\s*:|options?\s*:)",
    re.I,
)
_ABBREV_RE = re.compile(
    r"\b(Rs|Re|No|Dr|Mr|Ms|Mrs|St|Sr|Jr|Prof|Govt|Ltd|Pvt|etc|viz|vs|Ref|Dept|Sec|p\.a|i\.e|e\.g|B\.A|B\.Sc|M\.A|M\.Sc|B\.Com|M\.Com|M\.Phil|D\.Phil|Ph\.D)\.\s+",
    re.I,
)
_BOILERPLATE_RE = re.compile(
    r"^(?:the\s+)?(?:applicant|candidate|beneficiary)\s+(?:must|should|shall)\s+(?:fulfill|fulfil|satisfy|meet)\s+(?:all\s+)?(?:the\s+)?(?:following\s+)?(?:criteria|conditions|requirements)\.?$|"
    r"^(?:eligibility\s+criteria|who\s+can\s+apply|general\s+eligibility|conditions\s+for\s+eligibility|basic\s+eligibility)\.?$|"
    r"^(?:see|refer\s+to)\s+annexure\b.*$|"
    r"^click\s+here\b.*$",
    re.I,
)
_EXCEPTION_RE = re.compile(r"\b(except|excluding|other\s+than)\b", re.I)


def _split_semicolon_outside_parens(text: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]" and depth > 0:
            depth -= 1
        if ch == ";" and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _split_long_sentences(line: str) -> list[str]:
    if len(line) <= 110:
        return [line]
    # Protect decimals and abbreviations with private-use sentinel
    s = re.sub(r"(\d)\.(\d)", lambda m: m.group(1) + "\uE002" + m.group(2), line)
    s = _ABBREV_RE.sub(lambda m: m.group(1) + "\uE003 ", s)
    parts = re.split(r"\.\s+(?=[A-Z])", s)
    out: list[str] = []
    for p in parts:
        restored = p.replace("\uE002", ".").replace("\uE003 ", ". ").strip()
        if restored:
            out.append(restored)
    return out


def _split_exception_clause(text: str, section_hint: str) -> list[tuple[str, str]]:
    """S4: split on except/excluding/other than outside parens with >=3 words on both sides."""
    depth = 0
    for m in _EXCEPTION_RE.finditer(text):
        # Compute paren depth at match start
        before = text[:m.start()]
        depth = before.count("(") - before.count(")") + before.count("[") - before.count("]")
        if depth > 0:
            continue
        left = text[:m.start()].strip(" ,;-")
        right = text[m.start():].strip(" ,;-")
        if len(left.split()) >= 3 and len(right.split()) >= 3:
            return [(left, section_hint), (right, "exception")]
    return [(text, section_hint)]


def _clean_block(raw: str | None) -> list[str]:
    if not raw:
        return []
    # S1: html.unescape FIRST so &#39; is never split on ';'
    s = html.unescape(str(raw))
    s = _BLOCK_TAG_RE.sub("\n", s)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = _MD_LINK_RE.sub(r"\1", s)
    s = _TAG_RE.sub(" ", s)
    s = re.sub(r"[*_`#>]+", " ", s)
    out: list[str] = []
    for line in s.split("\n"):
        ln = _LIST_PREFIX_RE.sub("", line.strip())
        ln = re.sub(r"\s+", " ", ln).strip()
        if ln:
            out.append(ln)
    return out


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9₹%]+", " ", text.lower()).strip()


def split_clauses(
    eligibility_text: str | None,
    exclusions_text: str | None,
    slug: str = "",
) -> list[dict[str, Any]]:
    """Split eligibility + exclusions into deduplicated atomic Clause dicts."""
    clauses: list[dict[str, Any]] = []
    seen: set[str] = set()
    seq = 0

    for source_field, raw_block, default_hint in (
        ("eligibility", eligibility_text, "eligibility"),
        ("exclusions", exclusions_text, "exclusion"),
    ):
        section_hint = default_hint
        in_or_list = False
        for line in _clean_block(raw_block):
            words = line.split()
            # Track OR/alternative list headers ending with ':'
            if line.endswith(":") and len(words) <= 14 and _OR_LIST_HEAD_RE.search(line):
                in_or_list = True
                continue
            # S2: section heading detection (<= 8 words ending with ':' or matching heading regex)
            if len(words) <= 8 and (line.endswith(":") or _HEADING_HINT_RE.match(line)):
                stripped_h = line.rstrip(":").strip()
                if len(stripped_h.split()) <= 5 and _HEADING_HINT_RE.match(stripped_h):
                    if _EXCL_HEAD_RE.match(stripped_h):
                        section_hint = "exclusion"
                    elif re.match(r"^(?:preferences?|priority|desirable)\b", stripped_h, re.I):
                        section_hint = "preference"
                    elif _NOTE_HEAD_RE.match(stripped_h):
                        section_hint = "note"
                    else:
                        section_hint = "eligibility"
                    in_or_list = False
                    continue
                if line.endswith(":") and len(words) <= 6:
                    if _EXCL_HEAD_RE.match(line):
                        section_hint = "exclusion"
                    elif re.match(r"^(?:preferences?|priority|desirable)\b", line, re.I):
                        section_hint = "preference"
                    elif _NOTE_HEAD_RE.match(line):
                        section_hint = "note"
                    in_or_list = False
                    continue

            # S3: split semicolons (outside parens) and long sentences
            for semi_part in _split_semicolon_outside_parens(line):
                sp = _LIST_PREFIX_RE.sub("", semi_part.strip()).strip()
                if not sp:
                    continue
                for sent in _split_long_sentences(sp):
                    sent = _LIST_PREFIX_RE.sub("", sent.strip()).strip()
                    if not sent:
                        continue
                    # S4: exception split
                    for piece, p_hint in _split_exception_clause(sent, section_hint):
                        piece = re.sub(r"\s+", " ", piece).strip()
                        # S5: filter & dedupe
                        if len(piece.split()) < 3:
                            continue
                        if _BOILERPLATE_RE.match(piece):
                            continue
                        nkey = _norm_key(piece)
                        if not nkey or nkey in seen:
                            continue
                        seen.add(nkey)
                        seq += 1
                        cid = f"{slug}:{seq}" if slug else hashlib.sha1(f"{source_field}:{seq}:{nkey}".encode("utf-8")).hexdigest()[:12]
                        clauses.append({
                            "clause_id": cid,
                            "source_field": source_field,
                            "section_hint": p_hint,
                            "in_or_list": in_or_list,
                            "raw_text": piece,
                            "clean_text": piece,
                        })
    return clauses
