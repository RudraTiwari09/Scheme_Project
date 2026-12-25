"""Weak-supervision Labeling Functions (Snorkel-style abstention) for clause classification (M4)."""

from __future__ import annotations

import re
from typing import Any

from src.rules_ml.guards import (
    check_dependent_subject,
    classify_non_blocking_reason,
    is_benefit_amount_not_income,
    is_universal_non_restrictive,
    strip_comparator_negations,
)

ATTR_LABELS: list[str] = [
    "age",
    "gender",
    "annual_family_income",
    "social_category",
    "ews",
    "minority",
    "occupation",
    "bpl_status",
    "has_disability",
    "marital_status",
    "area_type",
    "is_student",
    "education",
    "land_hectares",
]

_WORD_NUM_RE = re.compile(r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\b", re.I)

_AGE_POS = re.compile(r"\b(?:age|aged|years?\s+of\s+age|yrs?\s+of\s+age|attained.*\byears?|senior\s+citizen)\b", re.I)
_AGE_NON = re.compile(r"\b(?:years?\s+of\s+(?:experience|service|residence|domicile|standing|practice)|for\s+the\s+last\s+\d+\s+years?|at\s+least\s+\d+\s+years?\s+(?:of\s+)?(?:residence|domicile|experience|service))\b", re.I)

_INCOME_POS = re.compile(
    r"\b(?:annual\s+income|family\s+income|household\s+income|monthly\s+income|yearly\s+income|"
    r"parental\s+income|parents'?\s+income|total\s+income|income\s+limit|income\s+ceiling|"
    r"income\s+(?:from\s+all\s+sources|should|must|does\s+not|not\s+exceed|below|less\s+than|up\s*to|upto))\b",
    re.I,
)
_INCOME_ZERO = re.compile(r"\b(?:no\s+income|zero\s+income)\b", re.I)

_GENDER_POS = re.compile(r"\b(?:women|woman|female|girl|girls|widow|widows|male|men|boys?|transgender|third\s+gender)\b", re.I)

_CAT_CI = re.compile(r"(?:scheduled\s+caste|scheduled\s+tribe|other\s+backward\s+class|backward\s+class|most\s+backward|general\s+category|unreserved)", re.I)
_CAT_CS = re.compile(r"\b(?:SC|ST|OBC)\b")

_EWS_CI = re.compile(r"(?:economically\s+weaker\s+section)", re.I)
_EWS_CS = re.compile(r"\bEWS\b")

_MINORITY_POS = re.compile(r"\b(?:minority\s+communit(?:y|ies)|notified\s+minorit|muslim|christian|sikh|buddhist|jain|parsi|zoroastrian)\b", re.I)

_OCC_POS = re.compile(
    r"\b(?:farmer|cultivator|agriculturist|agricultural\s+labour|fisherm[ae]n|artisan|handloom|weaver|"
    r"construction\s+worker|building\s+worker|unorgani[sz]ed\s+worker|street\s+vendor|hawker|entrepreneur|"
    r"self[- ]employed|government\s+employee|govt\.?\s*employee|public\s+sector\s+employee|private\s+employee|"
    r"homemaker|housewife|unemployed|retired|pensioner|income\s+tax\s*payer|tax\s*payee)\b"
    r"(?!\s+(?:scheme|yojana|nidhi|card|board|welfare\s+board|department|ministry)\b)",
    re.I,
)

_BPL_POS = re.compile(r"\b(?:bpl|below\s+poverty\s+line|antyodaya|aay|above\s+poverty\s+line|apl)\b", re.I)

_DISAB_POS = re.compile(
    r"\b(?:disabilit(?:y|ies)|divyang(?:jan)?|differently[- ]abled|persons?\s+with\s+disabilit|pwd|handicapped|"
    r"benchmark\s+disability|visually\s+impaired|hearing\s+impaired|orthopedically)\b",
    re.I,
)

_MARITAL_POS = re.compile(r"\b(?:widow(?:ed)?|destitute\s+woman|divorced|separated|deserted\s+woman|unmarried|single\s+woman|married\s+couple|newly\s+married)\b", re.I)

_AREA_POS = re.compile(r"\b(?:rural\s+area|rural\s+household|rural\s+resident|gram\s+panchayat|village|urban\s+area|urban\s+resident|municipality|municipal\s+corporation|urban\s+local\s+body)\b", re.I)

_STUDENT_POS = re.compile(r"\b(?:student|studying\s+in|enrolled\s+in|pursuing\s+(?:a\s+|full[- ]time\s+|regular\s+)?(?:course|degree|diploma)|school[- ]going|college\s+student|bonafide\s+student)\b", re.I)

_EDU_POS = re.compile(
    r"\b(?:passed\s+class|class\s*(?:5|8|10|12|v|viii|x|xii)|matric(?:ulation)?|10th\s+pass|12th\s+pass|"
    r"intermediate|higher\s+secondary|graduate|graduation|post[- ]?graduate|diploma|iti|polytechnic|doctorate|ph\.?d)\b",
    re.I,
)

_LAND_POS = re.compile(r"\b(?:hectares?|acres?|landholding|land\s+holding|cultivable\s+land|agricultural\s+land|marginal\s+farmer|small\s+farmer|landless)\b", re.I)
_LAND_KEY = re.compile(r"\b(?:landless|small\s+farmer|marginal\s+farmer)\b", re.I)

# Weak keyword overlap detectors (used ONLY to avoid emitting false 0 on multi-attribute clauses)
_KW_OVERLAP: dict[str, re.Pattern[str]] = {
    "age": re.compile(r"\b(?:age|aged|years?|yrs?|senior)\b", re.I),
    "gender": re.compile(r"\b(?:women|woman|female|girl|male|man|men|boy|widow|transgender)\b", re.I),
    "annual_family_income": re.compile(r"\b(?:income|lakh|crore|rs|₹|salary|earning)\b", re.I),
    "social_category": re.compile(r"\b(?:caste|tribe|backward|general|unreserved|sc|st|obc)\b", re.I),
    "ews": re.compile(r"\b(?:ews|economically\s+weaker)\b", re.I),
    "minority": re.compile(r"\b(?:minority|muslim|christian|sikh|buddhist|jain|parsi)\b", re.I),
    "occupation": re.compile(r"\b(?:farmer|labour|worker|artisan|vendor|entrepreneur|employee|homemaker|unemployed|retired|tax\s*payer|weaver|fisherm)\b", re.I),
    "bpl_status": re.compile(r"\b(?:bpl|poverty|antyodaya|aay|apl)\b", re.I),
    "has_disability": re.compile(r"\b(?:disab|divyang|pwd|handicap|impaired)\b", re.I),
    "marital_status": re.compile(r"\b(?:widow|divorce|separat|desert|unmarried|married|single)\b", re.I),
    "area_type": re.compile(r"\b(?:rural|village|panchayat|urban|municip|city|town)\b", re.I),
    "is_student": re.compile(r"\b(?:student|study|enroll|school|college|pursuing)\b", re.I),
    "education": re.compile(r"\b(?:class|matric|10th|12th|secondary|graduate|diploma|iti|polytechnic|degree|ph\.?d|doctorate)\b", re.I),
    "land_hectares": re.compile(r"\b(?:hectare|acre|land|farmer|bigha)\b", re.I),
}

_EXCL_MARKER_RE = re.compile(
    r"\b(?:not\s+eligible|ineligible|disqualified|barred\s+from|shall\s+not\s+be|should\s+not\s+be|"
    r"must\s+not\s+be|cannot\s+be|excluded|not\s+entitled|will\s+not\s+be\s+considered|not\s+applicable\s+to)\b",
    re.I,
)
_INCL_MARKER_RE = re.compile(r"\b(?:must\s+be|should\s+be|shall\s+be|applicant\s+is|open\s+to|eligible|belong(?:ing)?\s+to|aged|income)\b", re.I)


def label_clause_attributes(clause: dict[str, Any]) -> dict[str, int]:
    """Return {attr: 1|0|-1} for all 14 attributes using strict Snorkel abstention."""
    text = clause["clean_text"]
    univ = is_universal_non_restrictive(text)
    nb = classify_non_blocking_reason(text)

    if nb is not None or "ALL" in univ:
        return {a: 0 for a in ATTR_LABELS}

    dep = check_dependent_subject(text)
    has_num = bool(re.search(r"\d", text)) or bool(_WORD_NUM_RE.search(text))

    pos: dict[str, bool] = {
        "age": bool(_AGE_POS.search(text)) and (has_num or bool(re.search(r"\bsenior\s+citizen\b", text, re.I))) and not dep and not bool(_AGE_NON.search(text)) and "age" not in univ,
        "annual_family_income": bool(_INCOME_POS.search(text)) and (has_num or bool(_INCOME_ZERO.search(text))) and not is_benefit_amount_not_income(text) and "annual_family_income" not in univ,
        "gender": bool(_GENDER_POS.search(text)) and not dep,
        "social_category": bool(_CAT_CI.search(text) or _CAT_CS.search(text)),
        "ews": bool(_EWS_CI.search(text) or _EWS_CS.search(text)),
        "minority": bool(_MINORITY_POS.search(text)),
        "occupation": bool(_OCC_POS.search(text)) and not dep,
        "bpl_status": bool(_BPL_POS.search(text)),
        "has_disability": bool(_DISAB_POS.search(text)) and not dep,
        "marital_status": bool(_MARITAL_POS.search(text)) and not dep,
        "area_type": bool(_AREA_POS.search(text)),
        "is_student": bool(_STUDENT_POS.search(text)) and not dep,
        "education": bool(_EDU_POS.search(text)) and not dep,
        "land_hectares": bool(_LAND_POS.search(text)) and (has_num or bool(_LAND_KEY.search(text))),
    }

    if any(pos.values()):
        out: dict[str, int] = {}
        for a in ATTR_LABELS:
            if pos[a]:
                out[a] = 1
            elif not _KW_OVERLAP[a].search(text):
                out[a] = 0
            else:
                out[a] = -1  # abstain when overlapping keywords exist but strict LF didn't fire
        return out

    # All 14 abstain & not non-blocking -> reserve for ML generalization & Active Learning
    return {a: -1 for a in ATTR_LABELS}


def lf_exclude(clause: dict[str, Any]) -> int:
    hint = clause.get("section_hint", "eligibility")
    if hint in ("exclusion", "exception"):
        return 1
    stripped = strip_comparator_negations(clause["clean_text"])
    if _EXCL_MARKER_RE.search(stripped):
        return 1
    if hint == "eligibility" and _INCL_MARKER_RE.search(stripped):
        return 0
    return -1


def lf_non_blocking(clause: dict[str, Any], attr_labels: dict[str, int] | None = None) -> int:
    al = attr_labels if attr_labels is not None else label_clause_attributes(clause)
    if any(v == 1 for v in al.values()):
        return 0
    if classify_non_blocking_reason(clause["clean_text"]) is not None:
        return 1
    return -1
