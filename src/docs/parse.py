"""Pure, deterministic document requirement parser (version p1)."""

from __future__ import annotations

import html
import json
from pathlib import Path
import re
from typing import Any

PARSER_VERSION = "p1"
DEFAULT_MASTER_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "doc_master.json"

_NONE_REQ_RE = re.compile(
    r"\b(?:no\s+documents?\s+required|documents?\s+not\s+required|not\s+required|nil|not\s+applicable|n\s*/\s*a|none)\b",
    re.I,
)
_HEADING_RE = re.compile(
    r"^(?:required\s+documents?|documents?\s+required|list\s+of\s+(?:required\s+)?documents?|supporting\s+documents?)\s*:?$",
    re.I,
)
_BOILERPLATE_RE = re.compile(
    r"(?:original|attested|self[- ]attested|photocopy|xerox)\b.*(?:documents?|copies)|"
    r"documents?\s+(?:will|shall|must|should)\s+be\s+(?:verified|submitted|uploaded|scanned)|"
    r"upload(?:ed)?\s+(?:in|on)\s+(?:the\s+)?portal|"
    r"(?:size|kb|mb)\b|\bpdf\b|\bjpe?g\b|should\s+be\s+(?:clear|legible)",
    re.I,
)
_VAGUE_TAIL_RE = re.compile(
    r"(?:other|any\s+other|additional)\s+(?:(?:relevant|necessary|required|supporting|requisite|specified|prescribed)\s+)?documents?|"
    r"\brelevant\s+documents?|\bsupporting\s+documents?|"
    r"documents?\s+as\s+(?:required|prescribed|specified|per\s+.*(?:guidelines|norms|rules|scheme))|"
    r"as\s+per\s+(?:the\s+)?(?:scheme\s+)?guidelines|\bsuch\s+other\b",
    re.I,
)
_ETC_RE = re.compile(r"\betc\.?\b|\band\s+others\b", re.I)
_OR_HEADER_RE = re.compile(
    r"\b(?:any\s+one\s+of\s+the\s+following|any\s+of\s+the\s+following|one\s+of\s+the\s+following|either\s+of\s+the\s+following)\b.*:\s*$",
    re.I,
)
_COND_HEADER_RE = re.compile(r"^(?:for|in\s+case\s+of|if|applicable)\b.*:\s*$", re.I)
_BANK_WORD_RE = re.compile(r"\b(?:bank|account|passbook|pass\s*book|ifsc|cheque)\b", re.I)
_OPTIONAL_RE = re.compile(
    r"\b(?:optional|if\s+available|if\s+any|wherever\s+available|preferably|if\s+applicable|if\s+possible)\b",
    re.I,
)
_UNRECOG_KW_RE = re.compile(
    r"\b(?:certificate|proof|document|copy|receipt|letter|report|card|form|statement|record|deed|licen|registration|passbook|declaration|qualification|marksheet|transcript|invoice|quotation|estimate|noc|sanction|bill)",
    re.I,
)
_SHARED_SUFFIX_RE = re.compile(
    r"\b([A-Za-z0-9][A-Za-z0-9\- ]{1,30}?)\s*/\s*([A-Za-z0-9][A-Za-z0-9\- ]{1,30}?)\s+(certificates?|proofs?|documents?)\b",
    re.I,
)
_COND_PHRASE_RE = re.compile(
    r"\b(?:for|in\s+case\s+of|in\s+the\s+case\s+of|if|where|only\s+for|applicable\s+(?:to|for))\s+(?:the\s+)?([^,.;()\[\]]+)",
    re.I,
)
_NEGATION_RE = re.compile(r"\b(?:non-|other\s+than|not)\b|\bnon\s+[a-z]", re.I)

_INLINE_MARKER_RE = re.compile(r"(?<!\w)\((?:i|ii|iii|iv|v|vi|vii|viii|ix|x|[0-9]+|[a-z])\)\s*", re.I)
_LIST_PREFIX_RE = re.compile(r"^\s*(?:[•●▪–\-*]+\s*|\d+[.)]\s*|\(\d+\)\s*|\((?:i|ii|iii|iv|v|vi|vii|viii|ix|x)\)\s*|[a-z]\)\s*|\([a-z]\)\s*)+", re.I)


def load_doc_master(path: Path = DEFAULT_MASTER_PATH) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_doc_master(data)
    return data


def validate_doc_master(master: list[dict[str, Any]]) -> None:
    ids: set[str] = set()
    for entry in master:
        did = entry["id"]
        if did in ids:
            raise ValueError(f"Duplicate doc id in doc_master.json: {did}")
        ids.add(did)
        if not (entry.get("name_hi") or "").strip():
            raise ValueError(f"Missing name_hi for doc id: {did}")
        cs_pats = set(entry.get("case_sensitive_patterns") or [])
        for p in entry.get("patterns") or []:
            flags = 0 if (entry.get("case_sensitive") or p in cs_pats) else re.I
            re.compile(p, flags)
    for entry in master:
        for sid in entry.get("satisfied_by") or []:
            if sid not in ids:
                raise ValueError(f"satisfied_by id '{sid}' in '{entry['id']}' does not exist in doc_master.json")


def _compile_master(master: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[tuple[str, re.Pattern[str]]]]:
    by_id = {e["id"]: e for e in master}
    compiled: list[tuple[str, re.Pattern[str]]] = []
    for e in master:
        cs_pats = set(e.get("case_sensitive_patterns") or [])
        for p in e.get("patterns") or []:
            flags = 0 if (e.get("case_sensitive") or p in cs_pats) else re.I
            compiled.append((e["id"], re.compile(p, flags)))
    return by_id, compiled


def _split_outside_brackets(line: str, sep: str = ";") -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in line:
        if ch in "([":
            depth += 1
        elif ch in ")]" and depth > 0:
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _expand_shared_suffixes(text: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        left = m.group(1).strip()
        right = m.group(2).strip()
        suffix = m.group(3).strip()
        # Keep singular suffix cleanly if pluralized
        suf = suffix[:-1] if suffix.lower().endswith("s") else suffix
        return f"{left} {suf} / {right} {suf}"

    # Apply twice to catch patterns safely without distorting Land records (Khasra/Khatauni)
    def _safe_repl(m: re.Match[str]) -> str:
        left = m.group(1).strip()
        right = m.group(2).strip()
        suffix = m.group(3).strip()
        if len(left.split()) > 3 or len(right.split()) > 3:
            return m.group(0)
        suf = suffix[:-1] if suffix.lower().endswith("s") else suffix
        return f"{left} {suf} / {right} {suf}"

    return _SHARED_SUFFIX_RE.sub(_safe_repl, text)


def _clean_lines(text: str | None) -> list[str]:
    if not text:
        return []
    s = html.unescape(str(text))
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[*_`#>]+", " ", s)
    s = _expand_shared_suffixes(s)

    lines: list[str] = []
    for raw_line in s.split("\n"):
        ln = raw_line.strip()
        if not ln:
            lines.append("")  # preserve blank-line boundaries for P7 OR-lists
            continue
        ln = _LIST_PREFIX_RE.sub("", ln).strip()
        if not ln:
            continue
        # Split on inline markers (i) ... (ii) ... when 2+ markers occur
        markers = list(_INLINE_MARKER_RE.finditer(ln))
        sub_chunks = [_chunk.strip() for _chunk in _INLINE_MARKER_RE.split(ln) if _chunk.strip()] if len(markers) >= 2 else [ln]
        for chunk in sub_chunks:
            for part in _split_outside_brackets(chunk, ";"):
                part = _LIST_PREFIX_RE.sub("", part).strip()
                if not part:
                    continue
                if len(part) > 220:
                    for seg in re.split(r"\.\s+(?=[A-Z])", part):
                        seg = seg.strip()
                        if seg:
                            lines.append(seg)
                else:
                    lines.append(part)
    return lines


def _find_mentions(line: str, compiled: list[tuple[str, re.Pattern[str]]]) -> list[dict[str, Any]]:
    raw: list[tuple[int, int, str]] = []
    for doc_id, pat in compiled:
        for m in pat.finditer(line):
            raw.append((m.start(), m.end(), doc_id))
    raw.sort(key=lambda x: (x[0], -(x[1] - x[0])))

    chosen: list[dict[str, Any]] = []
    used_end = -1
    for start, end, doc_id in raw:
        if start < used_end:
            continue
        chosen.append({"doc_id": doc_id, "start": start, "end": end, "text": line[start:end]})
        used_end = end

    # P4 Aadhaar-link suppression
    has_bank = bool(_BANK_WORD_RE.search(line))
    if has_bank:
        filtered: list[dict[str, Any]] = []
        for m in chosen:
            if m["doc_id"] == "aadhaar":
                after_words = re.findall(r"[a-z]+", line[m["end"]:].lower())[:2]
                before_words = re.findall(r"[a-z]+", line[:m["start"]].lower())[-3:]
                after_linked = any(w in ("linked", "seeded", "enabled", "seeding") for w in after_words)
                before_linked = (
                    len(before_words) >= 2
                    and before_words[-1] in ("with", "to")
                    and any(w in ("linked", "seeded", "link") for w in before_words[:-1])
                )
                if after_linked or before_linked:
                    continue
            filtered.append(m)
        chosen = filtered

    # P3 Merge consecutive mentions of the SAME doc into one
    merged: list[dict[str, Any]] = []
    for m in chosen:
        if merged and merged[-1]["doc_id"] == m["doc_id"]:
            between = line[merged[-1]["end"]:m["start"]]
            if not re.search(r"\band\b", between, re.I):
                merged[-1]["end"] = m["end"]
                merged[-1]["text"] = line[merged[-1]["start"]:m["end"]]
                continue
        merged.append(dict(m))
    return merged


def _parse_condition_phrase(phrase: str) -> tuple[dict[str, Any] | None, bool]:
    """Return (condition_dict_or_None, matched_unknown_negation)."""
    low = phrase.strip().lower()
    if not low:
        return None, False
    has_neg = bool(_NEGATION_RE.search(low))

    # Minority special case (may flip on negation)
    if re.search(r"\b(?:non[- ]?minority|other\s+than\s+minority|not\s+belonging\s+to\s+minority)\b", low):
        return {"var": "minority", "op": "is_false", "value": False}, False
    if re.search(r"\bminority\b", low):
        return {"var": "minority", "op": "is_true", "value": True}, False

    # Category (may match even with phrases like SC/ST)
    cats: list[str] = []
    if re.search(r"\b(?:sc|scheduled\s+caste)\b", low):
        cats.append("SC")
    if re.search(r"\b(?:st|scheduled\s+tribe)\b", low):
        cats.append("ST")
    if re.search(r"\b(?:obc|backward\s+class)\b", low):
        cats.append("OBC")
    if cats:
        if has_neg:
            return {"var": "category", "op": "none_of", "value": sorted(set(cats))}, False
        return {"var": "category", "op": "any_of", "value": sorted(set(cats))}, False

    checks: list[tuple[str, dict[str, Any]]] = [
        (r"\b(?:bpl|below\s+poverty)\b", {"var": "bpl_status", "op": "is_true", "value": True}),
        (r"\b(?:apl|above\s+poverty)\b", {"var": "bpl_status", "op": "is_false", "value": False}),
        (r"\b(?:disabled|disability|divyang|pwd|handicapped)\b", {"var": "has_disability", "op": "is_true", "value": True}),
        (r"\bwidow(?:ed)?\b", {"var": "marital_status", "op": "eq", "value": "widowed"}),
        (r"\bmarried\b", {"var": "marital_status", "op": "eq", "value": "married"}),
        (r"\b(?:divorced|separated)\b", {"var": "marital_status", "op": "eq", "value": "divorced_separated"}),
        (r"\bunmarried\b", {"var": "marital_status", "op": "eq", "value": "unmarried"}),
        (r"\b(?:women|woman|female|girl|girls)\b", {"var": "gender", "op": "eq", "value": "female"}),
        (r"\b(?:male|boys?)\b", {"var": "gender", "op": "eq", "value": "male"}),
        (r"\bstudents?\b", {"var": "is_student", "op": "is_true", "value": True}),
        (r"\bfarmers?\b", {"var": "occupation", "op": "eq", "value": "farmer"}),
        (r"\bself[- ]employed\b", {"var": "occupation", "op": "eq", "value": "self_employed_or_entrepreneur"}),
        (r"\b(?:employed|employee|employees)\b", {"var": "occupation", "op": "in", "value": ["government_employee", "private_employee"]}),
        (r"\bex[- ]?service\s*m[ae]n\b", {"var": "ex_serviceman", "op": "is_true", "value": True}),
        (r"\bsenior\s+citizen\b", {"var": "age", "op": "gte", "value": 60}),
        (r"\bpregnant\b", {"var": "is_pregnant_or_lactating", "op": "is_true", "value": True}),
        (r"\brural\b", {"var": "area_type", "op": "eq", "value": "rural"}),
        (r"\burban\b", {"var": "area_type", "op": "eq", "value": "urban"}),
    ]
    for pat, cond in checks:
        if re.search(pat, low):
            if has_neg:
                return None, True
            return cond, False
    return None, False


def _extract_conditions(line: str, mentions: list[dict[str, Any]]) -> tuple[dict[int, dict[str, Any]], bool, bool]:
    """Attach P9 conditions to mentions. Returns (idx->cond, is_ambiguous, optional_flag)."""
    is_opt = bool(_OPTIONAL_RE.search(line))
    conds: dict[int, dict[str, Any]] = {}
    ambig = False
    matches = list(_COND_PHRASE_RE.finditer(line))
    if not matches:
        return conds, ambig, is_opt

    for cm in matches:
        cond, neg_unknown = _parse_condition_phrase(cm.group(1))
        if neg_unknown:
            ambig = True
            continue
        if cond is None:
            continue
        if len(mentions) == 1:
            conds[0] = cond
        else:
            # Find mention immediately preceding this condition phrase
            attached = None
            for idx, m in enumerate(mentions):
                if m["end"] <= cm.start():
                    gap = line[m["end"]:cm.start()]
                    # No intervening connector word crossing to another mention
                    if not re.search(r"\b(?:and|or)\b", gap, re.I):
                        attached = idx
            if attached is None:
                ambig = True
            else:
                conds[attached] = cond
    return conds, ambig, is_opt


def _classify_connector(raw_between: str) -> str:
    """Return 'and', 'or', 'both', or 'none'."""
    s = re.sub(r"\([^)]*\)", " ", raw_between)
    s = _COND_PHRASE_RE.sub(" ", s)
    s = re.sub(r"\b(?:aadh?a+r|adhaar|adhar)\s+linked\b", " ", s, flags=re.I)
    s = s.lower().strip()
    if not s:
        return "none"
    has_or = bool(re.search(r"\bor\b|/", s))
    has_and = bool(re.search(r"\band\b|&|\balong\s+with\b|\bas\s+well\s+as\b", s))
    if has_or and has_and:
        return "both"
    if has_or:
        return "or"
    if has_and:
        return "and"
    if "," in s:
        return "comma"
    return "none"


def _make_node(doc_id: str, by_id: dict[str, dict[str, Any]], line: str, *,
               condition: dict[str, Any] | None = None, optional: bool = False,
               maybe: bool = False) -> dict[str, Any]:
    entry = by_id[doc_id]
    if entry.get("is_generic") and entry.get("satisfied_by"):
        return {
            "docs": [doc_id] + list(entry["satisfied_by"]),
            "label_doc": doc_id,
            "type": "any_of",
            "condition": condition,
            "optional": optional,
            "maybe": maybe,
            "evidence_line": line,
            "trivial": False,
        }
    return {
        "docs": [doc_id],
        "label_doc": doc_id,
        "type": "all",
        "condition": condition,
        "optional": optional,
        "maybe": maybe,
        "evidence_line": line,
        "trivial": False,
    }


def parse_documents(
    text: str | None,
    master: list[dict[str, Any]] | None = None,
    version: str = PARSER_VERSION,
) -> dict[str, Any]:
    if master is None:
        master = load_doc_master()
    if not (text or "").strip():
        return {
            "nodes": [],
            "trivial": [],
            "unrecognised": [],
            "ambiguous": [],
            "vague_tail": False,
            "none_required": False,
            "status": "not_published",
            "parser_version": version,
        }

    by_id, compiled = _compile_master(master)
    lines = _clean_lines(text)
    non_empty = [ln for ln in lines if ln and not _HEADING_RE.match(ln)]
    if not non_empty:
        return {
            "nodes": [],
            "trivial": [],
            "unrecognised": [],
            "ambiguous": [],
            "vague_tail": False,
            "none_required": False,
            "status": "unparsed",
            "parser_version": version,
        }

    # P2 None required
    joined = " ".join(non_empty)
    has_any_mention = any(_find_mentions(ln, compiled) for ln in non_empty)
    if len(joined.split()) <= 15 and not has_any_mention and _NONE_REQ_RE.search(joined):
        return {
            "nodes": [],
            "trivial": [],
            "unrecognised": [],
            "ambiguous": [],
            "vague_tail": False,
            "none_required": True,
            "status": "none_required",
            "parser_version": version,
        }

    nodes: list[dict[str, Any]] = []
    trivial_set: set[str] = set()
    unrecognised: list[str] = []
    ambiguous: list[dict[str, str]] = []
    vague_tail = False

    i = 0
    while i < len(lines):
        ln = lines[i]
        if not ln or _HEADING_RE.match(ln):
            i += 1
            continue

        # P7 OR-list header
        if _OR_HEADER_RE.search(ln):
            j = i + 1
            members: list[str] = []
            member_lines: list[str] = []
            while j < len(lines) and len(members) < 8:
                nxt = lines[j]
                if not nxt or len(nxt.split()) > 14:
                    break
                ms = [m for m in _find_mentions(nxt, compiled) if by_id[m["doc_id"]]["kind"] == "document"]
                if not ms:
                    break
                for m in ms:
                    if m["doc_id"] not in members:
                        members.append(m["doc_id"])
                member_lines.append(nxt)
                j += 1
            if members:
                expanded: list[str] = []
                for did in members:
                    expanded.append(did)
                    expanded.extend(by_id[did].get("satisfied_by") or [])
                nodes.append({
                    "docs": list(dict.fromkeys(expanded)),
                    "label_doc": members[0],
                    "type": "any_of",
                    "condition": None,
                    "optional": False,
                    "maybe": False,
                    "evidence_line": ln + " " + " | ".join(member_lines),
                    "trivial": False,
                })
                # Check boundary: another doc line right after 8-line cap
                if j < len(lines) and lines[j] and _find_mentions(lines[j], compiled):
                    ambiguous.append({"line": lines[j], "reason": "or_list_boundary"})
                i = j
                continue
            ambiguous.append({"line": ln, "reason": "empty_or_list"})
            i += 1
            continue

        # P7 conditional header
        if _COND_HEADER_RE.search(ln):
            ambiguous.append({"line": ln, "reason": "conditional_header"})
            j = i + 1
            count = 0
            while j < len(lines) and count < 8:
                nxt = lines[j]
                if not nxt or len(nxt.split()) > 14:
                    break
                ms = [m for m in _find_mentions(nxt, compiled) if by_id[m["doc_id"]]["kind"] == "document"]
                if not ms:
                    break
                for m in ms:
                    nodes.append(_make_node(m["doc_id"], by_id, nxt, maybe=True))
                count += 1
                j += 1
            i = j
            continue

        mentions = _find_mentions(ln, compiled)
        doc_mentions = [m for m in mentions if by_id[m["doc_id"]]["kind"] == "document"]
        triv_mentions = [m for m in mentions if by_id[m["doc_id"]]["kind"] == "trivial"]
        for tm in triv_mentions:
            trivial_set.add(tm["doc_id"])

        if not doc_mentions and not triv_mentions:
            if _BOILERPLATE_RE.search(ln):
                i += 1
                continue
            if not ln.endswith(":") and _VAGUE_TAIL_RE.search(ln):
                vague_tail = True
                i += 1
                continue
            if len(ln.split()) >= 3 and _UNRECOG_KW_RE.search(ln) and not ln.endswith(":"):
                unrecognised.append(ln)
            i += 1
            continue

        if doc_mentions and _ETC_RE.search(ln):
            vague_tail = True
        if doc_mentions and _VAGUE_TAIL_RE.search(ln):
            vague_tail = True

        if not doc_mentions:
            i += 1
            continue

        conds, cond_ambig, is_opt = _extract_conditions(ln, doc_mentions)
        if cond_ambig:
            ambiguous.append({"line": ln, "reason": "condition_ambiguous"})

        if len(doc_mentions) == 1:
            nodes.append(_make_node(doc_mentions[0]["doc_id"], by_id, ln, condition=conds.get(0), optional=is_opt))
            i += 1
            continue

        # P8 connectors
        conns = [_classify_connector(ln[doc_mentions[k]["end"]:doc_mentions[k + 1]["start"]]) for k in range(len(doc_mentions) - 1)]
        force_or = bool(re.match(r"^\s*either\b", ln, re.I) or re.search(r"\b(?:any\s+one\s+of|any\s+of)\b", ln, re.I))
        has_or = any(c in ("or", "both") for c in conns)
        has_and = any(c in ("and", "both") for c in conns)
        if has_or and has_and and not force_or:
            ambiguous.append({"line": ln, "reason": "mixed_and_or"})
            i += 1
            continue

        if force_or or has_or:
            expanded: list[str] = []
            for m in doc_mentions:
                expanded.append(m["doc_id"])
                expanded.extend(by_id[m["doc_id"]].get("satisfied_by") or [])
            nodes.append({
                "docs": list(dict.fromkeys(expanded)),
                "label_doc": doc_mentions[0]["doc_id"],
                "type": "any_of",
                "condition": conds.get(0) if len(conds) == 1 else None,
                "optional": is_opt,
                "maybe": False,
                "evidence_line": ln,
                "trivial": False,
            })
        else:
            for idx, m in enumerate(doc_mentions):
                nodes.append(_make_node(m["doc_id"], by_id, ln, condition=conds.get(idx), optional=is_opt))
        i += 1

    # P12 status
    if not nodes and not trivial_set and not unrecognised and not ambiguous and not vague_tail:
        status = "unparsed"
    elif not nodes and trivial_set and not unrecognised and not ambiguous and not vague_tail:
        status = "trivial_only"
    elif unrecognised or ambiguous or vague_tail:
        status = "parsed_with_gaps"
    else:
        status = "parsed_clean"

    return {
        "nodes": nodes,
        "trivial": sorted(trivial_set),
        "unrecognised": unrecognised,
        "ambiguous": ambiguous,
        "vague_tail": vague_tail,
        "none_required": False,
        "status": status,
        "parser_version": version,
    }
