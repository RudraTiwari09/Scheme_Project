"""Rule-based Hindi/English voice field extractor following B5 and B6 rules exactly."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from src.voice.clauses import (
    FIRST_PERSON,
    has_relation_before,
    is_duration_year,
    is_negated,
    is_scheme_word_after,
    split_clauses,
)
from src.voice.normalise import normalise_text, strip_anusvara
from src.voice.numbers import parse_number
from src.voice.registry import get_form_registry

DEFAULT_STATE_ALIASES_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "state_aliases.json"

def _ns(words: set[str]) -> set[str]:
    out: set[str] = set()
    for w in words:
        toks = normalise_text(w)
        if toks:
            out.add(toks[0])
            out.add(strip_anusvara(toks[0]))
    return out


_YEAR_UNITS = _ns({"साल", "वर्ष", "बरस", "saal", "sal", "varsh", "barsh", "year", "years", "yr", "yrs"})
_AGE_KWS = _ns({"उम्र", "आयु", "umar", "umra", "aayu", "age"})
_SKIP_AFTER_AGE_KW = _ns({"है", "hai", "is", "की", "ki", "का", "ka", "मेरी", "मेरा", "my", "करीब", "लगभग", "about"})

_GENDER_FEMALE = _ns({"महिला", "औरत", "स्त्री", "लड़की", "mahila", "aurat", "stri", "ladki", "female", "woman", "lady", "girl", "विधवा", "vidhwa", "widow"})
_GENDER_MALE = _ns({"पुरुष", "आदमी", "मर्द", "लड़का", "purush", "aadmi", "mard", "ladka", "male", "man", "boy"})
_GENDER_TRANS = _ns({"ट्रांसजेंडर", "transgender"})

_STATE_RES_AFTER = _ns({"में", "मे", "mein", "me", "रहता", "रहती", "रहते", "रहने", "निवासी", "rehta", "rehti", "resident"})
_STATE_RES_BEFORE = _ns({"in", "at", "living", "lives", "resident", "reside", "staying", "based"})
_STATE_ABBR_FOLLOW = _ns({"में", "मे", "mein", "me", "से", "se", "का", "ka", "के", "ke", "की", "ki", "रहता", "रहती", "rehta", "rehti", "resident"})
_STATE_BORN_BEFORE = _ns({"born", "जन्म", "पैदा"})

_INCOME_KWS = _ns({"आय", "आमदनी", "कमाई", "इनकम", "income", "salary", "वेतन", "तनख्वाह", "पगार", "कमाता", "कमाती", "earn", "earns", "earning"})
_PERIOD_YEAR = _ns({"साल", "सालाना", "वार्षिक", "annual", "annually", "yearly", "year", "saalana", "varshik", "बरस"})
_PERIOD_MONTH = _ns({"महीना", "महीने", "माह", "मासिक", "monthly", "month", "mahina", "mahine", "masik"})
_PERIOD_DAY = _ns({"दिन", "रोज", "daily", "दिहाड़ी", "din", "roz"})
_FAMILY_INCOME_WORDS = _ns({"परिवार", "परिवारिक", "पारिवारिक", "family", "घर", "household", "कुल", "parivar"})

_HOON_WORDS = _ns({"हूं", "हुं", "hoon", "hun", "hu"})
_FP_WITH_ME = FIRST_PERSON | _ns({"मुझे", "मेरा", "मेरी", "मेरे", "my", "me"})

_MINORITY_WORDS = _ns({"अल्पसंख्यक", "minority", "मुस्लिम", "मुसलमान", "muslim", "ईसाई", "christian", "सिख", "sikh", "बौद्ध", "buddhist", "जैन", "jain", "पारसी", "parsi"})
_DISAB_WORDS = _ns({"दिव्यांग", "विकलांग", "अपंग", "disabled", "disability", "handicapped"})
_PERCENT_WORDS = _ns({"percent", "प्रतिशत"})
_AREA_RURAL = _ns({"ग्रामीण", "गांव", "देहात", "village", "rural"})
_AREA_URBAN = _ns({"शहरी", "शहर", "city", "town", "urban"})
_ACRE_WORDS = _ns({"एकड़", "acre", "acres"})
_HECTARE_WORDS = _ns({"हेक्टेयर", "hectare", "hectares", "ha"})
_UNSUPPORTED_LAND_WORDS = _ns({"बीघा", "bigha", "गुंठा", "guntha", "कनाल", "kanal"})
_PICHDA_WORDS = _ns({"पिछड़ा", "पिछडा"})


def _in_s(tok: str, s: set[str]) -> bool:
    return tok in s or strip_anusvara(tok) in s


def _norm_state_key(name: str) -> str:
    return re.sub(r"\s+", " ", name.lower().replace("&", "and")).strip()


def _load_state_aliases(app_states: list[str], path: Path = DEFAULT_STATE_ALIASES_PATH) -> tuple[list[tuple[list[str], str]], dict[str, str], list[str]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    by_norm = {_norm_state_key(s): s for s in app_states}
    phrases: list[tuple[list[str], str]] = []
    unmatched: list[str] = []

    for canon_name, alias_list in (raw.get("states") or {}).items():
        target = by_norm.get(_norm_state_key(canon_name))
        if not target:
            unmatched.append(canon_name)
            continue
        for al in alias_list:
            toks = [t for t in normalise_text(al) if t != "|"]
            if toks:
                phrases.append((toks, target))
    # Ensure every app state's own English name is always matched
    for s in app_states:
        toks = [t for t in normalise_text(s) if t != "|"]
        if toks:
            phrases.append((toks, s))
    phrases.sort(key=lambda x: -len(x[0]))

    abbrs: dict[str, str] = {}
    for ab, canon_name in (raw.get("abbreviations") or {}).items():
        target = by_norm.get(_norm_state_key(canon_name))
        if not target:
            unmatched.append(f"{ab}->{canon_name}")
            continue
        ntoks = [t for t in normalise_text(ab) if t != "|"]
        if ntoks:
            abbrs[ntoks[0]] = target
    return phrases, abbrs, sorted(set(unmatched))


def _token_match_phrase(tokens: list[str], start: int, phrase: list[str]) -> bool:
    plen = len(phrase)
    if start + plen > len(tokens):
        return False
    for k in range(plen):
        if tokens[start + k] != phrase[k] and strip_anusvara(tokens[start + k]) != strip_anusvara(phrase[k]):
            return False
    return True


def _pick_occ_value(preferred: list[str], available: list[str] | None) -> str:
    if not available:
        return preferred[0]
    avail_set = set(available)
    for p in preferred:
        if p in avail_set:
            return p
    return "other" if "other" in avail_set else available[0]


def _extract_orig_tokens(raw_text: str) -> list[str]:
    """Build case-preserving token stream roughly aligned with normalise_text()."""
    if not raw_text:
        return []
    s = re.sub(r"[।.?!\n\r]+", " | ", raw_text)
    s = s.replace("%", " percent ")
    s = re.sub(r"[,;:\"'()\[\]{}\-–—/\\]+", " ", s)
    return [t for t in s.split() if t]


def _make_cand(field: str, value: Any, confidence: str, evidence: str, *,
               status: str = "ok", options: list[Any] | None = None,
               note: str | None = None, display: Any = None) -> dict[str, Any]:
    return {
        "field": field,
        "value": value,
        "display": str(value) if display is None and value is not None else (display or ""),
        "confidence": confidence,
        "status": status,
        "options": options or [],
        "evidence": evidence,
        "note": note,
    }


def _resolve_field_list(cands: list[dict[str, Any]], asr_conf: float | None) -> dict[str, Any] | None:
    if not cands:
        return None
    # If any candidate is already needs_choice, return it
    for c in cands:
        if c["status"] == "needs_choice":
            if asr_conf is not None and asr_conf < 0.6:
                c["confidence"] = "medium"
            return c
    # Deduplicate by value, preferring high confidence
    by_val: dict[Any, dict[str, Any]] = {}
    for c in cands:
        v = c["value"]
        key = str(v) if isinstance(v, (dict, list)) else v
        if key not in by_val or (c["confidence"] == "high" and by_val[key]["confidence"] != "high"):
            by_val[key] = c
    unique = list(by_val.values())
    if len(unique) == 1:
        chosen = dict(unique[0])
        if asr_conf is not None and asr_conf < 0.6:
            chosen["confidence"] = "medium"
        return chosen
    # Multiple distinct values: if strictly one is high and rest medium, keep high; else needs_choice
    highs = [u for u in unique if u["confidence"] == "high"]
    if len(highs) == 1:
        chosen = dict(highs[0])
        if asr_conf is not None and asr_conf < 0.6:
            chosen["confidence"] = "medium"
        return chosen
    opts = [{"value": u["value"], "label": u["display"] or str(u["value"])} for u in unique]
    return {
        "field": unique[0]["field"],
        "value": None,
        "display": "",
        "confidence": "medium",
        "status": "needs_choice",
        "options": opts,
        "evidence": " | ".join(u["evidence"] for u in unique),
        "note": "Multiple values heard; please choose one.",
    }


def parse_voice_transcript(
    transcript: str,
    lang: str = "hi",
    asr_confidence: float | None = None,
    *,
    registry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Parse Hindi/English transcript into structured form field candidates (pure, no logging)."""
    reg = registry or get_form_registry()
    reg_fields = reg["fields"]
    app_states = reg["states"]
    state_phrases, state_abbrs, _unmatched = _load_state_aliases(app_states)

    tokens = normalise_text(transcript)
    orig_tokens_raw = _extract_orig_tokens(transcript)
    # Build uppercase set from raw transcript for Roman SC/ST/OBC check
    raw_upper_words = set(re.findall(r"\b[A-Z]{2,3}\b", transcript))

    clauses = split_clauses(tokens)
    by_field: dict[str, list[dict[str, Any]]] = {}
    skipped: list[str] = []

    def _add(field_id: str, value: Any, conf: str, ev: str, **kw: Any) -> None:
        if field_id not in reg_fields:
            return
        by_field.setdefault(field_id, []).append(_make_cand(field_id, value, conf, ev, **kw))

    def _downgrade(conf: str, clause_mixed: bool) -> str:
        return "medium" if clause_mixed else conf

    for cl in clauses:
        ctoks: list[str] = cl["tokens"]
        n = len(ctoks)
        has_rel = cl["has_relation"]
        has_fp = cl["has_first_person"]

        # Rule C1: relation word with NO first-person pronoun -> skip entire clause
        if has_rel and not has_fp:
            skipped.append("Skipped clause about a family member (e.g. age/status of relative).")
            continue
        mixed = has_rel and has_fp

        # --- AGE ---
        i = 0
        while i < n:
            # Pattern (b): age keyword followed within 3 tokens by a number
            if _in_s(ctoks[i], _AGE_KWS):
                j = i + 1
                while j < min(n, i + 4) and _in_s(ctoks[j], _SKIP_AFTER_AGE_KW):
                    j += 1
                if j < n:
                    res = parse_number(ctoks, j)
                    if res is not None:
                        val, nxt = res
                        if isinstance(val, (int, float)) and 1 <= val <= 120:
                            fp_near = any(_in_s(ctoks[k], _FP_WITH_ME) for k in range(max(0, i - 4), i + 1))
                            conf = _downgrade("high" if fp_near else "medium", mixed)
                            _add("age", int(val) if float(val).is_integer() else val, conf, " ".join(ctoks[i:nxt]))
                            i = nxt
                            continue
            # Pattern (a): number followed within 1 token by year unit
            res = parse_number(ctoks, i)
            if res is not None:
                val, nxt = res
                if nxt < n and _in_s(ctoks[nxt], _YEAR_UNITS):
                    if not is_duration_year(ctoks, i, nxt):
                        if 1 <= float(val) <= 120:
                            fp_near = any(_in_s(ctoks[k], _FP_WITH_ME) for k in range(max(0, i - 4), i))
                            conf = _downgrade("high" if fp_near else "medium", mixed)
                            _add("age", int(val) if float(val).is_integer() else val, conf, " ".join(ctoks[i:nxt + 1]))
                    i = nxt + 1
                    continue
            i += 1

        # --- GENDER ---
        for k, tok in enumerate(ctoks):
            if has_relation_before(ctoks, k, 3):
                continue
            if _in_s(tok, _GENDER_FEMALE):
                if not is_negated(ctoks, k, after=2, before=1):
                    _add("gender", "female", _downgrade("high", mixed), tok)
            elif _in_s(tok, _GENDER_MALE):
                if not is_negated(ctoks, k, after=2, before=1):
                    _add("gender", "male", _downgrade("high", mixed), tok)
            elif _in_s(tok, _GENDER_TRANS) or (tok == "तृतीय" and k + 1 < n and ctoks[k + 1] == "लिंग"):
                _add("gender", "transgender", _downgrade("high", mixed), tok)
        # Grammar cue (medium): "साल का हूँ" -> male, "साल की हूँ" -> female
        for k, tok in enumerate(ctoks):
            if _in_s(tok, _YEAR_UNITS) and k + 1 < n and ctoks[k + 1] in ("का", "की", "ka", "ki"):
                after = ctoks[k + 2:k + 4]
                if after and after[0] not in ("उम्र", "age") and any(_in_s(a, _HOON_WORDS) for a in after):
                    gval = "male" if ctoks[k + 1] in ("का", "ka") else "female"
                    _add("gender", gval, "medium", " ".join(ctoks[k:k + 3]))

        # --- STATE ---
        matched_spans: list[tuple[int, int, str, bool]] = []  # (start, end, state_name, has_cue)
        k = 0
        while k < n:
            hit = None
            for phr, target in state_phrases:
                if _token_match_phrase(ctoks, k, phr):
                    hit = (k, k + len(phr), target, False)
                    break
            if hit:
                st, en, target, _ = hit
                # Exclude "born in / जन्म / पैदा" before state
                born_before = any(_in_s(ctoks[x], _STATE_BORN_BEFORE) for x in range(max(0, st - 3), st))
                if not born_before:
                    res_after = any(_in_s(ctoks[x], _STATE_RES_AFTER) for x in range(en, min(n, en + 4)))
                    res_before = any(_in_s(ctoks[x], _STATE_RES_BEFORE) for x in range(max(0, st - 3), st))
                    matched_spans.append((st, en, target, res_after or res_before))
                k = en
                continue
            # Abbreviations (medium, only with explicit follower)
            tok_s = strip_anusvara(ctoks[k])
            if ctoks[k] in state_abbrs or tok_s in state_abbrs:
                if k + 1 < n and _in_s(ctoks[k + 1], _STATE_ABBR_FOLLOW):
                    target = state_abbrs.get(ctoks[k]) or state_abbrs[tok_s]
                    matched_spans.append((k, k + 1, target, False))
            k += 1
        if matched_spans:
            by_st: dict[str, bool] = {}
            for st, en, target, has_cue in matched_spans:
                by_st[target] = by_st.get(target, False) or has_cue
            if len(by_st) == 1:
                st_name, has_cue = next(iter(by_st.items()))
                conf = _downgrade("high" if has_cue else "medium", mixed)
                _add("state", st_name, conf, st_name)
            else:
                with_cue = [s for s, hc in by_st.items() if hc]
                if len(with_cue) == 1:
                    _add("state", with_cue[0], "medium", with_cue[0])
                else:
                    opts = [{"value": s, "label": s} for s in sorted(by_st.keys())]
                    _add("state", None, "medium", ", ".join(sorted(by_st.keys())), status="needs_choice", options=opts, note="Multiple states heard; please choose one.")

        # --- INCOME ---
        inc_done = False
        # Zero income phrases
        joined_cl = " ".join(ctoks)
        if re.search(r"कोई\s+आय\s+नही|no\s+income|आय\s+शून्य|income\s+zero", joined_cl):
            _add("annual_family_income", 0, _downgrade("high", mixed), "0", display="0")
            inc_done = True
        if not inc_done:
            for k, tok in enumerate(ctoks):
                if not _in_s(tok, _INCOME_KWS):
                    continue
                found_num = None
                num_span = (k, k)
                # Search within 5 tokens after keyword
                for j in range(k + 1, min(n, k + 6)):
                    res = parse_number(ctoks, j)
                    if res is not None:
                        val, nxt = res
                        found_num = val
                        num_span = (j, nxt)
                        break
                # Or within 3 tokens before keyword
                if found_num is None:
                    for j in range(max(0, k - 3), k):
                        res = parse_number(ctoks, j)
                        if res is not None:
                            val, nxt = res
                            found_num = val
                            num_span = (j, nxt)
                            break
                if found_num is None:
                    continue
                ns, ne = num_span
                window = [ctoks[x] for x in range(max(0, ns - 3), min(n, ne + 3))]
                has_year = any(_in_s(w, _PERIOD_YEAR) for w in window)
                has_month = any(_in_s(w, _PERIOD_MONTH) for w in window)
                has_day = any(_in_s(w, _PERIOD_DAY) for w in window)
                is_family = any(_in_s(w, _FAMILY_INCOME_WORDS) for w in ctoks)
                ev = " ".join(ctoks[max(0, min(k, ns)):min(n, max(k + 1, ne + 1))])

                if has_day and not has_year and not has_month:
                    _add("annual_family_income", None, "medium", ev, status="needs_choice", options=[], note="Daily income cannot be converted to annual automatically.")
                elif has_month and not has_year:
                    ann = int(round(float(found_num) * 12))
                    if 0 <= ann <= 100_000_000:
                        note = None if is_family else "Assumed to be your family's income."
                        conf = _downgrade("high" if is_family else "medium", mixed)
                        _add("annual_family_income", ann, conf, ev, note=note, display=str(ann))
                elif has_year:
                    ann = int(round(float(found_num)))
                    if 0 <= ann <= 100_000_000:
                        note = None if is_family else "Assumed to be your family's income."
                        conf = _downgrade("high" if is_family else "medium", mixed)
                        _add("annual_family_income", ann, conf, ev, note=note, display=str(ann))
                else:
                    v_int = int(round(float(found_num)))
                    if v_int >= 100_000:
                        if 0 <= v_int <= 100_000_000:
                            _add("annual_family_income", v_int, "medium", ev, note="Assumed per year.", display=str(v_int))
                    else:
                        opts = [
                            {"value": v_int, "label": f"₹{v_int:,} / year"},
                            {"value": v_int * 12, "label": f"₹{v_int * 12:,} / year (₹{v_int:,} × 12 months)"},
                        ]
                        _add("annual_family_income", None, "medium", ev, status="needs_choice", options=opts, note="Choose whether this income is per year or per month.")
                break

        # --- OCCUPATION ---
        occ_opts = reg_fields.get("occupation", {}).get("options")
        occ_rules: list[tuple[set[str], list[str], str]] = [
            (_ns({"किसान", "खेती", "kheti", "farmer", "farming"}), ["farmer"], "high"),
            (_ns({"मजदूर", "मज़दूर", "labourer", "labor", "labour", "दिहाड़ी", "निर्माण", "construction", "मिस्त्री", "राजमिस्त्री"}), ["construction_or_unorganised_worker", "salaried"], "medium"),
            (_ns({"दुकान", "dukan", "व्यापार", "vyapar", "business", "रिक्शा", "ऑटो", "ठेला", "फेरी"}), ["self_employed_or_entrepreneur", "self_employed"], "medium"),
            (_ns({"रिटायर", "सेवानिवृत्त", "retired"}), ["retired_or_pensioner", "retired"], "high"),
            (_ns({"गृहिणी", "housewife", "homemaker"}), ["homemaker"], "high"),
            (_ns({"बेरोजगार", "बेरोज़गार", "unemployed"}), ["unemployed"], "high"),
            (_ns({"विद्यार्थी", "छात्र", "छात्रा", "student", "स्टूडेंट", "पढ़ता", "पढ़ती"}), ["student"], "high"),
        ]
        for k, tok in enumerate(ctoks):
            if has_relation_before(ctoks, k, 3) or is_scheme_word_after(ctoks, k, 2) or is_negated(ctoks, k, after=3, before=2):
                continue
            # Multi-word occupation cues
            if tok in ("सरकारी", "sarkari", "government") and k + 1 < n and ctoks[k + 1] in ("नौकरी", "naukri", "job"):
                _add("occupation", _pick_occ_value(["government_employee", "salaried"], occ_opts), _downgrade("high", mixed), f"{tok} {ctoks[k+1]}")
                continue
            if tok in ("प्राइवेट", "private") and k + 1 < n and ctoks[k + 1] in ("नौकरी", "job", "company"):
                _add("occupation", _pick_occ_value(["private_employee", "salaried"], occ_opts), _downgrade("high", mixed), f"{tok} {ctoks[k+1]}")
                continue
            if tok == "नौकरी" and k + 1 < n and _in_s(ctoks[k + 1], {"नहीं", "नही"}):
                _add("occupation", _pick_occ_value(["unemployed"], occ_opts), _downgrade("high", mixed), "नौकरी नहीं")
                continue
            if tok == "self" and k + 1 < n and ctoks[k + 1] == "employed":
                _add("occupation", _pick_occ_value(["self_employed_or_entrepreneur", "self_employed"], occ_opts), "medium", "self employed")
                continue
            if tok == "घर" and k + 2 < n and ctoks[k + 1] == "का" and ctoks[k + 2] == "काम":
                _add("occupation", _pick_occ_value(["homemaker"], occ_opts), _downgrade("high", mixed), "घर का काम")
                continue
            for kw_set, pref_vals, base_conf in occ_rules:
                if _in_s(tok, kw_set):
                    # Farmer + labourer -> agricultural_labourer if available
                    if tok in ("मजदूर", "labour", "labourer"):
                        if any(_in_s(ctoks[x], {"खेत", "खेतिहर", "कृषि"}) for x in range(max(0, k - 3), min(n, k + 3))):
                            pref_vals = ["agricultural_labourer", "farmer", "salaried"]
                    val = _pick_occ_value(pref_vals, occ_opts)
                    _add("occupation", val, _downgrade(base_conf, mixed), tok)
                    if "student" in pref_vals:
                        _add("student_status", True, _downgrade("high", mixed), tok)
                    break

        # --- SOCIAL CATEGORY / EWS / MINORITY / BPL ---
        cat_hits: list[str] = []
        for k, tok in enumerate(ctoks):
            if is_scheme_word_after(ctoks, k, 2) or is_negated(ctoks, k, after=2, before=1):
                continue
            if tok == "एससी" or ("SC" in raw_upper_words and tok == "sc"):
                cat_hits.append("SC")
            elif tok == "अनुसूचित" and k + 1 < n and ctoks[k + 1] == "जाति":
                cat_hits.append("SC")
            elif tok == "एसटी" or tok == "आदिवासी" or ("ST" in raw_upper_words and tok == "st"):
                cat_hits.append("ST")
            elif tok == "अनुसूचित" and k + 1 < n and ctoks[k + 1] == "जनजाति":
                cat_hits.append("ST")
            elif tok == "ओबीसी" or ("OBC" in raw_upper_words and tok == "obc"):
                cat_hits.append("OBC")
            elif tok in _PICHDA_WORDS and k + 1 < n and ctoks[k + 1] == "वर्ग":
                cat_hits.append("OBC")
            elif tok == "जनरल" or (tok == "सामान्य" and any(_in_s(ctoks[x], {"वर्ग", "कैटेगरी", "श्रेणी", "category"}) for x in range(max(0, k - 2), min(n, k + 3)))):
                cat_hits.append("General")
            elif tok == "ईडब्ल्यूएस" or ("EWS" in raw_upper_words and tok == "ews"):
                if "ews" in reg_fields:
                    _add("ews", True, _downgrade("high", mixed), tok)
                elif "social_category" in reg_fields and "EWS" in (reg_fields["social_category"].get("options") or []):
                    cat_hits.append("EWS")
        if cat_hits:
            uniq_cats = sorted(set(cat_hits))
            if len(uniq_cats) == 1:
                _add("social_category", uniq_cats[0], _downgrade("high", mixed), uniq_cats[0])
            else:
                opts = [{"value": c, "label": c} for c in uniq_cats]
                _add("social_category", None, "medium", ", ".join(uniq_cats), status="needs_choice", options=opts, note="Multiple categories heard; please choose one.")

        # Minority
        for k, tok in enumerate(ctoks):
            if _in_s(tok, _MINORITY_WORDS):
                val = not is_negated(ctoks, k, after=2, before=1)
                _add("minority_status", val, "medium", tok)
                break

        # BPL / APL
        for k, tok in enumerate(ctoks):
            if tok in ("बीपीएल", "bpl"):
                _add("is_bpl", not is_negated(ctoks, k, after=2, before=1), _downgrade("high", mixed), tok)
                break
            if tok == "गरीबी" and k + 2 < n and ctoks[k + 1] == "रेखा" and "नीचे" in ctoks[k + 1:k + 4]:
                _add("is_bpl", True, _downgrade("high", mixed), "गरीबी रेखा से नीचे")
                break
            if tok == "apl":
                _add("is_bpl", False, _downgrade("high", mixed), tok)
                break

        # Disability & disability_percent
        for k, tok in enumerate(ctoks):
            if _in_s(tok, _DISAB_WORDS):
                _add("disability", not is_negated(ctoks, k, after=2, before=1), _downgrade("high", mixed), tok)
            res = parse_number(ctoks, k)
            if res is not None:
                val, nxt = res
                if any(_in_s(ctoks[x], _PERCENT_WORDS) for x in range(nxt, min(n, nxt + 3))):
                    if "disability_percent" in reg_fields and 0 <= float(val) <= 100:
                        _add("disability_percent", int(val) if float(val).is_integer() else val, _downgrade("high", mixed), f"{val}%")

        # Marital status (only if in registry)
        if "marital_status" in reg_fields:
            for k, tok in enumerate(ctoks):
                if has_relation_before(ctoks, k, 3):
                    continue
                if tok in ("विधवा", "vidhwa", "widow"):
                    _add("marital_status", "widowed", _downgrade("high", mixed), tok)
                elif tok in ("शादीशुदा", "विवाहित", "married"):
                    _add("marital_status", "married", _downgrade("high", mixed), tok)
                elif tok in ("अविवाहित", "कुंवारी", "कुंवारा", "unmarried", "single"):
                    _add("marital_status", "unmarried", _downgrade("high", mixed), tok)
                elif tok in ("तलाकशुदा", "तलाक", "divorced", "परित्यक्ता", "separated"):
                    _add("marital_status", "divorced_separated", _downgrade("high", mixed), tok)

        # Area type
        for k, tok in enumerate(ctoks):
            if _in_s(tok, _AREA_RURAL):
                _add("residence_area", "rural", "medium", tok)
                break
            if _in_s(tok, _AREA_URBAN):
                _add("residence_area", "urban", "medium", tok)
                break

        # Land (only if in registry)
        if "land_hectares" in reg_fields:
            for k in range(n):
                res = parse_number(ctoks, k)
                if res is not None:
                    val, nxt = res
                    if nxt < n:
                        unit = ctoks[nxt]
                        if _in_s(unit, _ACRE_WORDS):
                            _add("land_hectares", round(float(val) * 0.404686, 6), _downgrade("high", mixed), f"{val} {unit}")
                        elif _in_s(unit, _HECTARE_WORDS):
                            _add("land_hectares", round(float(val), 6), _downgrade("high", mixed), f"{val} {unit}")
                        elif _in_s(unit, _UNSUPPORTED_LAND_WORDS):
                            _add("land_hectares", None, "medium", f"{val} {unit}", status="needs_choice", options=[], note="Land unit differs by state; please convert to hectares.")

    # Resolve conflicts & compute confidence per field
    resolved_fields: list[dict[str, Any]] = []
    found_ids: set[str] = set()
    for fid, cands in by_field.items():
        r = _resolve_field_list(cands, asr_confidence)
        if r:
            resolved_fields.append(r)
            if r["status"] == "ok":
                found_ids.add(fid)

    required_missing = [
        {"field": fid, "label_key": spec["label_key"], "label": spec["label"]}
        for fid, spec in reg_fields.items()
        if spec["required"] and fid not in found_ids
    ]

    return {
        "fields": resolved_fields,
        "missing_required": required_missing,
        "skipped": list(dict.fromkeys(skipped)),
        "missing_concepts": reg["missing_concepts"],
    }
