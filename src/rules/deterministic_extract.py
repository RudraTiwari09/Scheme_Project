"""Conservative, high-precision v3 deterministic rule extractor (validates via validate_v3).

Design rule: precision > recall. When a sentence is multi-tier, ambiguous, family-attributed,
or mixes unrelated qualifiers, ABSTAIN (keep as open_item) rather than risking a false exclusion.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules.build_v3 import validate_v3  # noqa: E402
from src.rules.db import DEFAULT_DB_PATH  # noqa: E402
from src.rules.util import split_sentences  # noqa: E402

PROMPT_VERSION = "deterministic_v3_conservative"
MODEL_NAME = "deterministic_regex_v3"

_ORG_NAME_OR_TARGET_RE = re.compile(
    r"\b(?:companies|company|ngo|ngos|society|societies|trust|trusts|troupe|troupes|"
    r"industrial unit|proprietorship|institution|institutes|college|colleges|"
    r"cultural organization|organisation|organization|shops,\s*factories)\b",
    re.I,
)
_INDIV_TARGET_RE = re.compile(r"\b(?:individual|family|student|farmer|woman|women|senior citizen|youth|child)\b", re.I)

_SOFT_RE = re.compile(r"\b(?:preference|priority|preferably|encouraged|may be given)\b", re.I)
_EXCL_SENT_RE = re.compile(
    r"\b(?:not eligible|ineligible|excluded|not entitled|will not be considered|shall not be eligible|disqualified|barred)\b",
    re.I,
)
_DOUBLE_NEG_RE = re.compile(r"\bnot\s+be\s+not\b", re.I)
_NON_AGE_CONTEXT_RE = re.compile(
    r"\b(?:residence|residing|domicile|resident for|experience|loan|lease|repayment|tenure|"
    r"moratorium|investment|course|study|training|service|validity|startup|llp|registration|"
    r"existing|existence|last \d+|past \d+|prior \d+|continuous period)\b",
    re.I,
)
_FAMILY_SUBJ_RE = re.compile(
    r"\b(?:parent|parents|father|mother|spouse|husband|wife|guardian|child|children|son|daughter|"
    r"worker|deceased|pensioner|prisoner|martyred|legal heir|family member)\b",
    re.I,
)
_MULTI_LIMIT_RE = re.compile(
    r"\b(?:rural\b.*\burban\b|urban\b.*\brural\b|tier\s*1\b.*\btier\s*2\b|credit line\s*[-–]?\s*1\b.*\bcredit line\s*[-–]?\s*2\b)\b",
    re.I,
)
_NON_INCOME_AMT_RE = re.compile(
    r"\b(?:hostel|living expenses|mess|capital expenditure|turnover|revenue|property|land|subsidy|grant|loan amount|minimum wages)\b",
    re.I,
)
_GOVT_MEANING_RE = re.compile(
    r"\b(?:government|govt\.?)\s+(?:employee|employees|servant|servants|service|job|jobs|department|dept\.?|undertaking|official|officials|staff|personnel|pensioner|pensioners)\b|"
    r"\b(?:working|employed|serving)\s+(?:in|under|with)\s+(?:a\s+|the\s+)?(?:state\s+|central\s+)?(?:government|govt\.?|public sector)\b|"
    r"\b(?:civil\s+servant|civil\s+servants|public\s+sector\s+(?:employee|employees|undertaking|bank|enterprise))\b",
    re.I,
)
_NEGATION_RE = re.compile(r"\b(?:not|never|neither|nor|except|excluding|excluded|other\s+than|non-)\b", re.I)
_DEGREE_ABBREV_RE = re.compile(r"\b(?:b|m|d|f|h)\.?\s*sc\.?\b|\bb\.?\s*a\.?\b|\bm\.?\s*a\.?\b|\bb\.?\s*com\.?\b", re.I)
_SUB_YEAR_AGE_RE = re.compile(r"\b(?:months?|weeks?|days?|newborn|newborns|infant|infants|neonate)\b", re.I)
_UNMAPPED_CAT_RE = re.compile(r"\b(?:sbc|mbc|ebc|dnc|dnt|sahariya|\bbc\b)\b", re.I)


def _detect_applicant_type(name: str, target_beneficiaries: list[str] | None, elig: str) -> str:
    tb_low = {str(t).strip().lower() for t in (target_beneficiaries or []) if t}
    if tb_low and not any(_INDIV_TARGET_RE.search(t) for t in tb_low) and any(
        k in tb_low for k in ("organisation", "organization", "institution", "ngo", "company", "society", "trust")
    ):
        return "organisation"
    if _ORG_NAME_OR_TARGET_RE.search(name or ""):
        # Confirm it's not explicitly for individual beneficiaries in eligibility
        if not re.search(r"\b(?:applicant|beneficiary)\s+(?:must|should)\s+be\s+(?:a|an)\s+(?:student|woman|man|farmer|citizen|person|resident)\b", elig, re.I):
            return "organisation"
    return "individual"


def _extract_sentence_v3(sent: str, is_excl_section: bool, cid_start: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str], int]:
    """Return (common_conds, excl_conds, preferences, next_cid). Ultra-conservative."""
    s = sent.strip()
    if not s:
        return [], [], [], cid_start
    low = s.lower()

    # Soft preferences
    if _SOFT_RE.search(s) and not re.search(r"\b(?:must|shall|should|only|required)\b", s, re.I):
        return [], [], [s], cid_start

    # Abstain on broken/double-negation sentences
    if _DOUBLE_NEG_RE.search(low):
        return [], [], [], cid_start

    is_excl = is_excl_section or bool(_EXCL_SENT_RE.search(s))
    target_list: list[dict[str, Any]] = []
    cid = cid_start

    def _add(var: str, op: str, value_text: str | None = None, values: list[str] | None = None,
             period: str = "none", land_unit: str = "none", confidence: str = "high",
             derived_term: str | None = None) -> None:
        nonlocal cid
        target_list.append({
            "id": f"c{cid}",
            "req_id": f"r{cid}",
            "subject": "applicant",
            "var": var,
            "op": op,
            "value_text": value_text,
            "values": values,
            "period": period,
            "land_unit": land_unit,
            "evidence": s,
            "confidence": confidence,
            "ambiguous": False,
            "derived_term": derived_term,
        })
        cid += 1

    has_family_subj = bool(_FAMILY_SUBJ_RE.search(low))
    has_or = bool(re.search(r"\bor\b", low))

    # 1. AGE (ONLY with explicit person-age context + year unit, no sub-year units, no non-age context, no family subject, no OR)
    if (
        not has_family_subj
        and not has_or
        and not _NON_AGE_CONTEXT_RE.search(low)
        and not _SUB_YEAR_AGE_RE.search(low)
        and re.search(r"\b(?:years?|yrs?)\b", low)
    ):
        m_bet = re.search(
            r"\b(?:aged?|age(?:\s+of\s+the\s+applicant)?(?:\s+should\s+be|\s+must\s+be)?)\s+(?:group\s+)?(?:of\s+)?(?:between\s+)?(\d{1,3})\s*(?:years?|yrs?)?\s*(?:to|and|-|–)\s*(\d{1,3})\s*(?:years?|yrs?)\b",
            low,
        )
        if m_bet:
            lo, hi = int(m_bet.group(1)), int(m_bet.group(2))
            if 0 <= lo <= hi <= 120:
                if lo > 0:
                    _add("age", "gte", value_text=str(lo))
                _add("age", "lte", value_text=str(hi))
        else:
            m_min = re.search(r"\b(?:age|aged)\s+(?:should\s+be\s+|must\s+be\s+|is\s+)?(?:at\s+least|minimum|not\s+less\s+than)\s+(\d{1,3})\s*(?:years?|yrs?)\b", low)
            m_above_inc = re.search(r"\b(\d{1,3})\s*(?:years?|yrs?)\s+(?:and|or)\s+(?:above|more)\s+(?:of\s+age|in\s+age)\b", low)
            m_max = re.search(r"\b(?:age|aged)\s+(?:should\s+be\s+|must\s+be\s+)?(?:up\s*to|upto|maximum|not\s+more\s+than|must\s+not\s+be\s+more\s+than|not\s+exceed\w*)\s+(\d{1,3})\s*(?:years?|yrs?)\b", low)
            m_gt_lt = re.search(r"\babove\s+(\d{1,3})\s*(?:years?|yrs?)\s+and\s+below\s+(\d{1,3})\s*(?:years?|yrs?)\s+of\s+age\b", low)
            if m_gt_lt:
                _add("age", "gt", value_text=m_gt_lt.group(1))
                _add("age", "lt", value_text=m_gt_lt.group(2))
            else:
                if m_min:
                    _add("age", "gte", value_text=m_min.group(1))
                elif m_above_inc:
                    _add("age", "gte", value_text=m_above_inc.group(1))
                if m_max:
                    _add("age", "lte", value_text=m_max.group(1))

    # 2. ANNUAL FAMILY INCOME (explicit family/household only, single limit only, not hostel/property)
    if (
        not is_excl
        and not has_or
        and not _MULTI_LIMIT_RE.search(low)
        and not _NON_INCOME_AMT_RE.search(low)
        and re.search(r"\b(?:family|household)\s+income\b|\bincome\s+of\s+(?:the\s+)?(?:applicant'?s\s+)?family\b", low)
        and not re.search(r"\bper\s+month|monthly|/month\b", low)
    ):
        m_inc = re.search(
            r"\b(?:not\s+exceed\w*|no\s+more\s+than|not\s+more\s+than|up\s*to|upto|maximum|at\s+most|should\s+not\s+exceed\w*|must\s+not\s+exceed\w*)\s*(?:rs\.?|inr|rupees|₹)?\s*([\d,]+(?:\.\d+)?\s*(?:lakh|lakhs|lac|lacs|lahk|lahks|lack|lacks|crore|crores|thousand)?)",
            low,
        )
        if m_inc and re.search(r"\d", m_inc.group(1)):
            _add("annual_family_income", "lte", value_text=m_inc.group(1).strip(), period="per_year")

    # 3. GENDER (explicit applicant gender only, no family subject, no OR)
    if not is_excl and not has_family_subj and not has_or:
        if re.search(r"\b(?:only for women|women only|applicant (?:must|should) be a (?:woman|female)|female applicant)\b", low):
            _add("gender", "eq", values=["female"])
        elif re.search(r"\b(?:only for men|men only|applicant (?:must|should) be a (?:man|male)|male applicant)\b", low):
            _add("gender", "eq", values=["male"])
        elif re.search(r"\b(?:applicant (?:must|should) be transgender|transgender person)\b", low):
            _add("gender", "eq", values=["transgender"])

    # 4. CATEGORY (strictly SC/ST/OBC/EWS/Minority; no negation, strip degree abbreviations like B.Sc., abstain if BC/MBC/DNC/SBC/EBC/Sahariya present)
    low_no_deg = _DEGREE_ABBREV_RE.sub(" ", low)
    if not is_excl and not has_family_subj and not _NEGATION_RE.search(low) and not _UNMAPPED_CAT_RE.search(low_no_deg):
        cats: list[str] = []
        if re.search(r"\b(?:scheduled castes?|\bsc\b)\b", low_no_deg):
            cats.append("SC")
        if re.search(r"\b(?:scheduled tribes?|\bst\b)\b", low_no_deg):
            cats.append("ST")
        if re.search(r"\b(?:other backward class(?:es)?|\bobc\b)\b", low_no_deg):
            cats.append("OBC")
        if re.search(r"\b(?:economically weaker section|\bews\b)\b", low_no_deg):
            cats.append("EWS")
        if cats and re.search(r"\b(?:belong(?:s|ing)? to|must be|should be|category)\b", low_no_deg):
            _add("category", "any_of", values=sorted(set(cats)))

    # 5. BPL STATUS (explicit applicant/family BPL, no OR)
    if not is_excl and not has_or and re.search(r"\b(?:below poverty line|\bbpl\b)\b", low) and not re.search(r"\b(?:apl|above poverty|non-bpl)\b", low):
        _add("bpl_status", "is_true")

    # 6. DISABILITY PERCENT (explicit %, no OR, no family subject)
    if not is_excl and not has_family_subj and not has_or and re.search(r"\b(?:disabilit|disabled|divyang|\bpwd\b)\b", low):
        m_dp = re.search(r"\b(\d{1,3})\s*%\s*(?:or more|and above)\b", low)
        if m_dp and 10 <= int(m_dp.group(1)) <= 100:
            _add("disability_percent", "gte", value_text=m_dp.group(1))

    # 7. STUDENT STATUS (explicit applicant student, no family subject)
    if not is_excl and not has_family_subj and not has_or and re.search(r"\b(?:applicant|beneficiary)\s+(?:must|should)\s+be\s+a\s+student\b", low):
        _add("is_student", "is_true")

    # 8. GOVERNMENT EMPLOYEE EXCLUSION (strict meaning check, no family subject)
    if is_excl and not has_family_subj and _GOVT_MEANING_RE.search(low):
        _add("occupation", "eq", values=["government_employee"])

    if is_excl:
        return [], target_list, [], cid
    return target_list, [], [], cid


def extract_scheme_deterministic(row: dict[str, Any]) -> dict[str, Any]:
    name = str(row.get("name") or "")
    elig = (row.get("eligibility") or "").strip()
    excl = (row.get("exclusions") or "").strip()
    tb_raw = row.get("target_beneficiaries")
    if isinstance(tb_raw, str):
        try:
            tb = json.loads(tb_raw)
        except Exception:
            tb = [tb_raw]
    else:
        tb = tb_raw or []

    app_type = _detect_applicant_type(name, tb, elig)
    if app_type == "organisation":
        return validate_v3(
            {
                "applicant_type": "organisation",
                "requirements": [],
                "common": [],
                "tracks": [],
                "exclusions": [],
                "preferences": [],
                "open_items": [{"sentence": "Organisation scheme — personal rules skipped.", "reason": "organisation_only"}],
            },
            name, elig, excl,
        )

    common: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    preferences: list[str] = []
    cid = 1

    for sent in split_sentences(elig):
        c_inc, c_exc, prefs, cid = _extract_sentence_v3(sent, False, cid)
        common.extend(c_inc)
        exclusions.extend(c_exc)
        preferences.extend(prefs)
    for sent in split_sentences(excl):
        c_inc, c_exc, prefs, cid = _extract_sentence_v3(sent, True, cid)
        common.extend(c_inc)
        exclusions.extend(c_exc)
        preferences.extend(prefs)

    open_items = []
    # Deduplicate identical conditions within common / exclusions
    def _dedupe(conds: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[tuple] = set()
        out: list[dict[str, Any]] = []
        for c in conds:
            key = (c["var"], c["op"], c.get("value_text"), tuple(c.get("values") or []))
            if key in seen:
                continue
            seen.add(key)
            out.append(c)
        return out

    common = _dedupe(common)
    exclusions = _dedupe(exclusions)

    # Multi-tier guard: if multiple distinct age bounds with the same operator exist, drop all age rules
    for op_group in (("lte", "lt"), ("gte", "gt")):
        vals = {c.get("value_text") for c in common if c["var"] == "age" and c["op"] in op_group}
        if len(vals) > 1:
            dropped = [c for c in common if c["var"] == "age"]
            common = [c for c in common if c["var"] != "age"]
            for dc in dropped:
                open_items.append({"sentence": dc["evidence"], "reason": "multi_tier_age"})
            break

    # Multi-tier guard: if multiple distinct annual_family_income bounds exist, drop all income rules
    inc_vals = {c.get("value_text") for c in common if c["var"] == "annual_family_income"}
    if len(inc_vals) > 1:
        dropped = [c for c in common if c["var"] == "annual_family_income"]
        common = [c for c in common if c["var"] != "annual_family_income"]
        for dc in dropped:
            open_items.append({"sentence": dc["evidence"], "reason": "multi_tier_income"})

    if not common and not exclusions and (elig or excl) and not open_items:
        open_items.append({"sentence": "No high-precision rule matched; review manually.", "reason": "abstained"})

    extracted = {
        "applicant_type": "individual",
        "requirements": [{"id": c["req_id"], "text": c["evidence"], "kind": "condition"} for c in common + exclusions],
        "common": common,
        "tracks": [],
        "exclusions": exclusions,
        "preferences": preferences,
        "open_items": open_items,
    }
    return validate_v3(extracted, name, elig, excl)


def extract_split_non_persisting(slugs: list[str], db_path: Path = DEFAULT_DB_PATH) -> dict[str, dict[str, Any]]:
    """Safe non-persisting extraction helper for dev-only evaluation."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    out: dict[str, dict[str, Any]] = {}
    try:
        for slug in slugs:
            r = conn.execute(
                "SELECT slug, name, target_beneficiaries, eligibility, exclusions FROM myscheme_schemes WHERE slug=?",
                (slug,),
            ).fetchone()
            if r:
                out[slug] = extract_scheme_deterministic(dict(r))
    finally:
        conn.close()
    return out


if __name__ == "__main__":
    split = json.loads((PROJECT_ROOT / "gold" / "split_v3.json").read_text(encoding="utf-8"))
    res = extract_split_non_persisting(split["dev"])
    print(f"Extracted {len(res)} dev schemes (non-persisting).")
