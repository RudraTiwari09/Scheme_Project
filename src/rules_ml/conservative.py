"""Conservative full-sentence whitelist extractor (hard rules + ML unverified hints only).

Design principle:
- ML predictions are NEVER used to reject or rank down a user — they are stored strictly as unverified hints.
- Hard rules require an anchored FULL-SENTENCE match (^...$) for 4 simple applicant-only concepts:
  age (range/min/max), gender, SC/ST category, and explicit annual family/household income ceiling.
- Scheme-level veto gate: ANY alternative route, exception, relaxation, waiver, relative/dependent word,
  rural/urban split, multi-section heading, or contradiction vetoes ALL hard rules for that scheme.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sqlite3
import sys
from typing import Any

import joblib
from scipy.sparse import hstack

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules.util import parse_amount  # noqa: E402
from src.rules_ml.labeling import ATTR_LABELS  # noqa: E402
from src.rules_ml.splitter import split_clauses  # noqa: E402
from src.rules_ml.train import DEFAULT_DB_PATH, MODEL_PATH, THRESHOLDS_PATH, build_feature_text  # noqa: E402

CONSERVATIVE_VERSION = "conservative_v1"

_ANY_AGE_CLAUSE_RE = re.compile(
    r"\b(?:(?:applicant'?s\s+|eligible\s+|minimum\s+|maximum\s+|upper\s+|lower\s+)?age\s+(?:should|must|shall|is|of|limit|group|between|above|below|under|over|from)|"
    r"aged\s+(?:between|above|below|under|over|\d)|"
    r"\d{1,3}\s*(?:[-–]|to|and)\s*\d{1,3}\s*years?\s*(?:of\s+age|old)?|"
    r"(?:at\s+least|minimum|maximum|up\s*to|upto|above|below|under|over|not\s+(?:less|more)\s+than)\s+\d{1,3}\s*years?\b|"
    r"\d{1,3}\s*years?\s*(?:or|and)\s*(?:above|more|older|below|less|younger)|"
    r"attained?\s+(?:the\s+age\s+of\s+)?\d+|"
    r"completing\s+\d+\s+years?|completed\s+\d+\s+years?|"
    r"in\s+order\s+to\s+receive\s+the\s+pension.*years?)\b",
    re.I,
)


def _has_multiple_age_conditions(full_text: str) -> bool:
    """True if a scheme states more than one age condition anywhere (claim/pension age, group-specific limit, etc.)."""
    # Unescape HTML entities first so &#39; is never split on ";"
    clean_text = html.unescape(full_text)
    segs = [s.strip() for s in re.split(r"(?:\r?\n|(?<=[.!?])\s+|;)", clean_text) if s.strip()]
    age_segs = 0
    for seg in segs:
        if not re.search(r"\d", seg):
            continue
        hits = _ANY_AGE_CLAUSE_RE.findall(seg)
        if hits:
            age_segs += 1
            if age_segs >= 2:
                return True
            # Also catch two separate age expressions inside a single sentence (ignoring bare "18 and 55" range pairs)
            norm_nums = set(re.findall(r"\b(\d{1,3})\b", seg))
            if len(norm_nums) >= 3 and re.search(r"\b(?:age|aged|years?\s+(?:of\s+age|old))\b", seg, re.I):
                return True
    return False


_MIXED_ORG_TEXT_RE = re.compile(
    r"\b(?:co-?operative|societ(?:y|ies)|private\s+sector|institutions?|ngos?|compan(?:y|ies)|trusts?|shgs?|self[- ]help\s+groups?|jlgs?|fpos?|registered\s+bod(?:y|ies))\b",
    re.I,
)
_ORG_TB_SUBSTR = ("organi", "societ", "cooperat", "co-operat", "institut", "ngo", "compan", "trust", "corporate", "enterprise", "msme", "shg", "jlg", "group", "firm", "fpo")
_INDIV_T = {
    "individual", "family", "student", "farmer", "woman", "women",
    "senior citizen", "youth", "child",
}

# Scheme-wide veto patterns: if ANY match anywhere in eligibility+exclusions, create NO hard rules for that scheme.
_SCHEME_VETO_RE = re.compile(
    r"\b(?:"
    # Alternative routes / tiers / sub-plans / multi-section headers
    r"either|option\s*[12]|route\s*[12]|category\s*\(?[a-z0-9ivx]+\)?|credit\s+line|"
    r"tier\s*[12]|part\s*[ab]|sub[- ]?plan|special\s+component|optional|as\s+applicable|"
    r"for\s+registration|for\s+application|if\s+applicable|in\s+the\s+case\s+of|"
    # Exceptions / waivers / relaxations / concessions
    r"except|excluding|other\s+than|waiv\w*|relax\w*|concession\w*|exempt\w*|incapacitat\w*|"
    r"in\s+case\s+of|subject\s+to|provided\s+that|unless|notwithstanding|priority\s+given|"
    # Relative / dependent / multi-person schemes
    r"child|children|daughter|son|ward|wards|spouse|husband|wife|parents?|father|mother|"
    r"heir|nominee|deceased|bride|groom|bridegroom|widow\s+of|wife\s+of|family\s+member\s+who|"
    r"dependent|dependant|sibling|brother|sister"
    r")\b|\(\s*or\s*\)|;\s*or\b",
    re.I,
)

# --- Anchored FULL-SENTENCE whitelist patterns (^...$) ---
_AGE_RANGE_RE = re.compile(
    r"^(?:the\s+)?(?:applicant|candidate|beneficiary)(?:'s\s+age)?\s+(?:must|should|shall)\s+be\s+(?:aged?\s+)?(?:between\s+)?(\d{1,2})\s*(?:years?|yrs?)?\s*(?:to|and|-|–)\s*(\d{1,2})\s*years?(?:\s+of\s+age|\s+old)?\.?$|"
    r"^(?:the\s+)?age\s+of\s+the\s+(?:applicant|candidate|beneficiary)\s+(?:must|should|shall)\s+be\s+(?:between\s+)?(\d{1,2})\s*(?:years?|yrs?)?\s*(?:to|and|-|–)\s*(\d{1,2})\s*years?(?:\s+of\s+age|\s+old)?\.?$",
    re.I,
)
_AGE_MIN_RE = re.compile(
    r"^(?:the\s+)?(?:applicant|candidate|beneficiary)\s+(?:must|should|shall)\s+be\s+(?:at\s+least|minimum(?:\s+of)?|not\s+less\s+than)\s+(\d{1,2})\s*years?(?:\s+of\s+age|\s+old)?\.?$|"
    r"^(?:the\s+)?age\s+of\s+the\s+(?:applicant|candidate|beneficiary)\s+(?:must|should|shall)\s+(?:be\s+)?(?:at\s+least|minimum(?:\s+of)?|not\s+(?:be\s+)?less\s+than)\s+(\d{1,2})\s*years?(?:\s+of\s+age|\s+old)?\.?$",
    re.I,
)
_AGE_MAX_RE = re.compile(
    r"^(?:the\s+)?(?:applicant|candidate|beneficiary)\s+(?:must|should|shall)\s+be\s+(?:at\s+most|maximum(?:\s+of)?|up\s*to|upto|not\s+more\s+than|not\s+exceed(?:ing)?)\s+(\d{1,2})\s*years?(?:\s+of\s+age|\s+old)?\.?$|"
    r"^(?:the\s+)?age\s+of\s+the\s+(?:applicant|candidate|beneficiary)\s+(?:must|should|shall)\s+(?:be\s+)?(?:at\s+most|maximum(?:\s+of)?|up\s*to|upto|not\s+(?:be\s+)?more\s+than|not\s+exceed(?:ing)?)\s+(\d{1,2})\s*years?(?:\s+of\s+age|\s+old)?\.?$",
    re.I,
)
_GENDER_RE = re.compile(
    r"^(?:the\s+)?(?:applicant|candidate|beneficiary)\s+(?:must|should|shall)\s+be\s+(?:a\s+)?(woman|female|girl|man|male|boy|transgender)(?:\s+(?:applicant|candidate|beneficiary|person))?\.?$|"
    r"^(?:this\s+scheme\s+is\s+)?(?:only\s+for|applicable\s+(?:only\s+)?for)\s+(women|females|men|males|transgender\s+persons?)(?:\s+only)?\.?$",
    re.I,
)
_SC_ST_RE = re.compile(
    r"^(?:the\s+)?(?:applicant|candidate|beneficiary)\s+(?:must|should|shall)\s+belong\s+to\s+(?:the\s+)?(scheduled\s+castes?|scheduled\s+tribes?|sc|st|sc\s*(?:/|or|and)\s*st|scheduled\s+castes?\s*(?:/|or|and)\s*scheduled\s+tribes?)(?:\s*\((?:sc|st|sc/st)\))?(?:\s+category)?\.?$|"
    r"^(?:the\s+)?(?:applicant|candidate|beneficiary)\s+(?:must|should|shall)\s+be\s+(?:a\s+)?(sc|st|scheduled\s+caste|scheduled\s+tribe)\s+(?:applicant|candidate|beneficiary|category)\.?$",
    re.I,
)
_INCOME_INCL_RE = re.compile(
    r"^(?:the\s+)?(?:total\s+)?(?:annual\s+)?(?:family|household)\s+income(?:\s+of\s+the\s+(?:applicant|candidate|beneficiary)(?:'s\s+family)?)?(?:\s+from\s+all\s+sources)?\s+(?:must|should|shall|does)\s+not\s+(?:exceed|be\s+more\s+than)\s*(?:rs\.?|inr|rupees|₹)\s*([\d,]+(?:\.\d+)?\s*(?:lakhs?|lacs?|crores?|thousand)?)(?:\s*/-)?(?:\s+per\s+annum|\s+per\s+year|\s+annually)?\.?$|"
    r"^(?:the\s+)?(?:total\s+)?(?:annual\s+)?(?:family|household)\s+income(?:\s+of\s+the\s+(?:applicant|candidate|beneficiary)(?:'s\s+family)?)?(?:\s+from\s+all\s+sources)?\s+(?:must|should|shall)\s+be\s+(?:up\s*to|upto|at\s+most|not\s+more\s+than)\s*(?:rs\.?|inr|rupees|₹)\s*([\d,]+(?:\.\d+)?\s*(?:lakhs?|lacs?|crores?|thousand)?)(?:\s*/-)?(?:\s+per\s+annum|\s+per\s+year|\s+annually)?\.?$",
    re.I,
)
_INCOME_STRICT_RE = re.compile(
    r"^(?:the\s+)?(?:total\s+)?(?:annual\s+)?(?:family|household)\s+income(?:\s+of\s+the\s+(?:applicant|candidate|beneficiary)(?:'s\s+family)?)?(?:\s+from\s+all\s+sources)?\s+(?:must|should|shall)\s+be\s+(?:less\s+than|below)\s*(?:rs\.?|inr|rupees|₹)\s*([\d,]+(?:\.\d+)?\s*(?:lakhs?|lacs?|crores?|thousand)?)(?:\s*/-)?(?:\s+per\s+annum|\s+per\s+year|\s+annually)?\.?$",
    re.I,
)


def _norm_sent(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("“", '"').replace("”", '"')).strip()


def _match_full_sentence_hard_rule(sent: str) -> list[dict[str, Any]]:
    """Return list of hard rules if and only if `sent` matches a strict full-sentence pattern."""
    s = _norm_sent(sent)

    m = _AGE_RANGE_RE.match(s)
    if m:
        lo_s, hi_s = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        lo, hi = int(lo_s), int(hi_s)
        if 1 <= lo <= hi <= 100:
            return [
                {"var": "age", "op": "gte", "value": lo, "evidence": s, "pattern": "age_range_full"},
                {"var": "age", "op": "lte", "value": hi, "evidence": s, "pattern": "age_range_full"},
            ]
        return []

    m = _AGE_MIN_RE.match(s)
    if m:
        val = int(m.group(1) or m.group(2))
        if 1 <= val <= 100:
            return [{"var": "age", "op": "gte", "value": val, "evidence": s, "pattern": "age_min_full"}]
        return []

    m = _AGE_MAX_RE.match(s)
    if m:
        val = int(m.group(1) or m.group(2))
        if 1 <= val <= 100:
            return [{"var": "age", "op": "lte", "value": val, "evidence": s, "pattern": "age_max_full"}]
        return []

    m = _GENDER_RE.match(s)
    if m:
        tok = (m.group(1) or m.group(2)).lower()
        if tok in ("woman", "women", "female", "females", "girl"):
            val = "female"
        elif tok in ("man", "men", "male", "males", "boy"):
            val = "male"
        else:
            val = "transgender"
        return [{"var": "gender", "op": "eq", "value": val, "evidence": s, "pattern": "gender_full"}]

    m = _SC_ST_RE.match(s)
    if m:
        raw = (m.group(1) or m.group(2)).lower()
        cats = []
        if "caste" in raw or re.search(r"\bsc\b", raw):
            cats.append("SC")
        if "tribe" in raw or re.search(r"\bst\b", raw):
            cats.append("ST")
        if cats:
            return [{"var": "category", "op": "any_of", "value": sorted(set(cats)), "evidence": s, "pattern": "sc_st_full"}]

    m = _INCOME_INCL_RE.match(s)
    if m:
        amt = parse_amount(m.group(1) or m.group(2), period="per_year")
        if amt is not None and 10_000 <= amt <= 50_000_000:
            return [{"var": "annual_family_income", "op": "lte", "value": int(amt) if float(amt).is_integer() else amt, "evidence": s, "pattern": "family_income_lte_full"}]

    m = _INCOME_STRICT_RE.match(s)
    if m:
        amt = parse_amount(m.group(1), period="per_year")
        if amt is not None and 10_000 <= amt <= 50_000_000:
            return [{"var": "annual_family_income", "op": "lt", "value": int(amt) if float(amt).is_integer() else amt, "evidence": s, "pattern": "family_income_lt_full"}]

    return []


def extract_conservative_scheme(
    row: dict[str, Any],
    clauses: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Extract strict hard rules for one scheme (or return empty + veto reason)."""
    elig = (row.get("eligibility") or "").strip()
    excl = (row.get("exclusions") or "").strip()
    if not elig and not excl:
        return {"hard_rules": [], "status": "no_rules", "veto_reason": "empty_text"}

    try:
        tb = json.loads(row["target_beneficiaries"]) if isinstance(row.get("target_beneficiaries"), str) else (row.get("target_beneficiaries") or [])
    except Exception:
        tb = []
    tl = {str(t).strip().lower() for t in tb if t}
    has_org_tb = any(any(sub in t for sub in _ORG_TB_SUBSTR) for t in tl)
    has_indiv_tb = bool(tl & _INDIV_T)
    if tl and has_org_tb and not has_indiv_tb:
        return {"hard_rules": [], "status": "no_rules", "veto_reason": "organisation_only"}

    full_text = f"{elig}\n{excl}"
    m_veto = _SCHEME_VETO_RE.search(full_text)
    if m_veto:
        return {"hard_rules": [], "status": "hints_only", "veto_reason": f"scheme_veto:{m_veto.group(0).lower()}"}

    low_full = full_text.lower()
    if re.search(r"\brural\b", low_full) and re.search(r"\burban\b", low_full):
        return {"hard_rules": [], "status": "hints_only", "veto_reason": "rural_urban_split"}

    cls = clauses if clauses is not None else split_clauses(elig, excl, slug=row.get("slug", ""))
    candidates: list[dict[str, Any]] = []
    for cl in cls:
        if cl.get("in_or_list") or cl.get("section_hint") in ("exclusion", "exception", "preference", "note"):
            continue
        hits = _match_full_sentence_hard_rule(cl["clean_text"])
        candidates.extend(hits)

    # Dedupe & check for conflicts (any conflict vetoes ALL hard rules for safety!)
    seen: set[tuple] = set()
    hard: list[dict[str, Any]] = []
    for r in candidates:
        v = r["value"]
        k = (r["var"], r["op"], tuple(v) if isinstance(v, list) else v)
        if k not in seen:
            seen.add(k)
            hard.append(r)

    if not hard:
        return {"hard_rules": [], "status": "hints_only", "veto_reason": "no_full_sentence_match"}

    # Remove age rules if scheme has >1 age condition (claim/pension age, group-specific limit)
    if _has_multiple_age_conditions(full_text):
        hard = [r for r in hard if r["var"] != "age"]
        if not hard:
            return {"hard_rules": [], "status": "hints_only", "veto_reason": "multiple_age_conditions"}

    # Restrict age rules strictly to individual-only applicants (never mixed society/cooperative/individual schemes like gsis-icfsfpu!)
    is_mixed_or_group = has_org_tb or bool(_MIXED_ORG_TEXT_RE.search(full_text))
    if is_mixed_or_group:
        hard = [r for r in hard if r["var"] != "age"]
        if not hard:
            return {"hard_rules": [], "status": "hints_only", "veto_reason": "mixed_entity_age_removed"}

    # Check contradictions / duplicate bounds per attribute
    by_var_op: dict[tuple[str, str], list[Any]] = {}
    for r in hard:
        by_var_op.setdefault((r["var"], r["op"]), []).append(r["value"])
    for (var, op), vals in by_var_op.items():
        if len(vals) > 1:
            return {"hard_rules": [], "status": "hints_only", "veto_reason": f"multiple_{var}_{op}"}

    # Cross-check age interval consistency
    los = [r["value"] for r in hard if r["var"] == "age" and r["op"] == "gte"]
    his = [r["value"] for r in hard if r["var"] == "age" and r["op"] == "lte"]
    if los and his and max(los) > min(his):
        return {"hard_rules": [], "status": "hints_only", "veto_reason": "contradictory_age_range"}

    return {"hard_rules": hard, "status": "hard_rules", "veto_reason": None}


def build_conservative_table(
    db_path: Path = DEFAULT_DB_PATH,
    model_path: Path = MODEL_PATH,
    thresholds_path: Path = THRESHOLDS_PATH,
) -> dict[str, Any]:
    """Build conservative_scheme_rules table (hard rules + unverified ML hints only)."""
    artifact = joblib.load(model_path)
    thresholds = json.loads(thresholds_path.read_text(encoding="utf-8")) if thresholds_path.exists() else {}
    tau_map = thresholds.get("attr") or {a: 0.90 for a in ATTR_LABELS}

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS conservative_scheme_rules (
                slug TEXT PRIMARY KEY,
                hard_rules_json TEXT NOT NULL,
                hints_json TEXT NOT NULL,
                status TEXT NOT NULL,
                veto_reason TEXT,
                version TEXT NOT NULL,
                built_at TEXT NOT NULL
            )"""
        )
        rows = conn.execute(
            "SELECT slug, name, target_beneficiaries, eligibility, exclusions FROM myscheme_schemes WHERE source='myscheme_api'"
        ).fetchall()

        all_clauses: list[dict[str, Any]] = []
        slices: list[tuple[dict[str, Any], int, int]] = []
        for r in rows:
            rd = dict(r)
            st = len(all_clauses)
            cls = split_clauses(rd["eligibility"], rd["exclusions"], slug=rd["slug"])
            all_clauses.extend(cls)
            slices.append((rd, st, len(all_clauses)))

        w_txt, c_txt = build_feature_text(all_clauses)
        X = hstack([artifact["word_vec"].transform(w_txt), artifact["char_vec"].transform(c_txt)]).tocsr()
        attr_ps = {}
        for a in ATTR_LABELS:
            clf = artifact["attr_models"].get(a)
            if clf is not None:
                attr_ps[a] = clf.predict_proba(X)[:, 1]

        now = datetime.now(timezone.utc).isoformat()
        status_counts: Counter[str] = Counter()
        veto_counts: Counter[str] = Counter()
        var_counts: Counter[str] = Counter()
        records = []

        for rd, st, en in slices:
            cls = all_clauses[st:en]
            res = extract_conservative_scheme(rd, clauses=cls)
            status_counts[res["status"]] += 1
            if res["veto_reason"]:
                veto_counts[res["veto_reason"].split(":")[0]] += 1
            for hr in res["hard_rules"]:
                var_counts[hr["var"]] += 1

            # ML predictions stored strictly as UNVERIFIED HINTS (never reject or rank down!)
            hints = []
            for idx in range(st, en):
                cl = all_clauses[idx]
                for a, probs in attr_ps.items():
                    p = float(probs[idx])
                    if p >= float(tau_map.get(a, 0.90)):
                        hints.append({
                            "attr": a,
                            "sentence": cl["clean_text"],
                            "prob": round(p, 4),
                            "verified": False,
                            "label": "Unverified hint — check official page",
                        })
            records.append((
                rd["slug"],
                json.dumps(res["hard_rules"], ensure_ascii=False),
                json.dumps(hints[:20], ensure_ascii=False),
                res["status"],
                res["veto_reason"],
                CONSERVATIVE_VERSION,
                now,
            ))

        conn.executemany(
            """INSERT OR REPLACE INTO conservative_scheme_rules
               (slug, hard_rules_json, hints_json, status, veto_reason, version, built_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            records,
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "version": CONSERVATIVE_VERSION,
        "total_schemes": len(slices),
        "status_counts": dict(status_counts),
        "hard_rule_vars": dict(var_counts.most_common()),
        "top_veto_reasons": dict(veto_counts.most_common(10)),
    }


if __name__ == "__main__":
    print(json.dumps(build_conservative_table(), indent=2))
