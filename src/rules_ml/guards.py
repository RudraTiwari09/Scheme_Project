"""Pure safety guards for hybrid ML eligibility rule extraction (M3)."""

from __future__ import annotations

import re

_UNIV_ALL_RE = re.compile(
    r"\b(?:irrespective\s+of|regardless\s+of|open\s+to\s+all|all\s+categories|any\s+caste|"
    r"any\s+gender|both\s+male\s+and\s+female|all\s+communities|all\s+citizens|without\s+any\s+discrimination)\b",
    re.I,
)
_NO_AGE_LIMIT_RE = re.compile(r"\bno\s+(?:upper\s+)?age\s+limit\b", re.I)
_NO_INCOME_LIMIT_RE = re.compile(r"\bno\s+income\s+limit\b", re.I)

_BENEFIT_RE = re.compile(
    r"\b(?:financial\s+assistance|assistance\s+of|grant\s+of|subsidy\s+of|loan\s+(?:of|up\s*to|upto)|"
    r"scholarship\s+(?:of|amount)|pension\s+of|benefit\s+of|stipend\s+of|award\s+of|prize\s+of|"
    r"incentive\s+of|ex[- ]?gratia|compensation\s+of|insurance\s+cover|coverage\s+of|"
    r"hostel\s+(?:fee|charges|expenses)|living\s+expenses)\b",
    re.I,
)
_INCOME_CUE_RE = re.compile(
    r"\b(?:annual\s+income|family\s+income|household\s+income|monthly\s+income|parental\s+income|"
    r"parents'?\s+income|total\s+income|"
    r"income\s+(?:limit|ceiling|criteria|should|must|does\s+not|not\s+exceed|below|less\s+than|up\s*to|upto))\b",
    re.I,
)

_DEP_WORDS_RE = re.compile(
    r"\b(?:child|children|daughter|girl\s+child|son|ward|wards|infant|newborn|spouse|husband|wife|"
    r"parents?|father|mother|family\s+member|household\s+member|brother|sister|sibling|"
    r"heir|legal\s+heir|nominee|deceased|missing\s+person|bride|groom|bridegroom|"
    r"widow\s+of|wife\s+of|son\s+of|daughter\s+of|dependant|dependent)\b",
    re.I,
)
_APPL_SUBJ_RE = re.compile(
    r"\b(?:applicant|candidate|beneficiary|student|farmer|woman|widow|worker)\b",
    re.I,
)

DEPENDENT_ALLOWED_ATTRS = frozenset({"annual_family_income", "bpl_status", "social_category", "area_type", "ews", "minority"})
DEPENDENT_BLOCKED_ATTRS = frozenset({
    "age", "gender", "occupation", "has_disability", "disability_percent",
    "marital_status", "is_student", "education", "current_education_level",
    "highest_education_completed", "is_income_tax_payer", "is_pregnant_or_lactating",
})

_COMPLEX_RE = re.compile(
    r"\b(?:relaxation|relaxed\s+by|relaxable|years?\s+for\s+sc|years?\s+for\s+st|years?\s+for\s+obc|"
    r"for\s+general\b.*\bfor\s+sc|for\s+rural\b.*\bfor\s+urban|for\s+male\b.*\bfor\s+female|"
    r"in\s+case\s+of\b.*\bhowever)\b",
    re.I,
)
_GROUP_NUM_RE = re.compile(
    r"\bfor\s+(?:the\s+)?(?:sc|st|obc|general|women|female|male|rural|urban|pwd|disabled|widow)\b.{0,40}?\b\d|\b\d.{0,40}?\bfor\s+(?:the\s+)?(?:sc|st|obc|general|women|female|male|rural|urban|pwd|disabled|widow)\b",
    re.I,
)

_COMP_NEG_RE = re.compile(
    r"\b(?:(?:must|shall|should|can|may)?\s*not\s+(?:be\s+|to\s+be\s+)?(?:exceed(?:ing)?|more\s+than|greater\s+than|higher\s+than|above|over|older\s+than|less\s+than|lower\s+than|below|under|younger\s+than)|"
    r"no\s+more\s+than|no\s+less\s+than|cannot\s+exceed\w*|can't\s+exceed\w*)\b",
    re.I,
)
_CONT_RE = re.compile(r"\b(?:until|remain|continue|during\s+the|should\s+not\s+marry|must\s+not\s+marry)\b", re.I)

_DOC_REQ_RE = re.compile(
    r"\b(?:aadhaar|adhar|adhaar|certificate|passbook|photograph|photo|marksheet|id\s+card|ration\s+card|udid|pan\s+card)\b",
    re.I,
)
_DOC_ACTION_RE = re.compile(
    r"\b(?:submit|upload|attach|produce|enclose|furnish|provide|copy\s+of|self[- ]attested|valid\s+document|must\s+possess|should\s+have)\b",
    re.I,
)
_APP_PROC_RE = re.compile(
    r"\b(?:apply\s+online|register\s+on|registration\s+on|portal|website|application\s+form|"
    r"within\s+\d+\s+days|last\s+date|deadline|submit(?:ted)?\s+(?:to|at|through)|nodal\s+officer|"
    r"verification\s+by|\bdbt\b|direct\s+benefit\s+transfer)\b",
    re.I,
)
_HARD_ELIG_KW_RE = re.compile(
    r"\b(?:aged?|years?\s+of\s+age|income|bpl|sc|st|obc|ews|minority|disabled|divyang|pwd|widow|"
    r"student|studying|farmer|unemployed|graduate|class\s*\d+|hectare|acre|female|male|women|woman)\b",
    re.I,
)
_PLAIN_STATE_RE = re.compile(r"\b(?:permanent\s+resident|bonafide\s+resident|domicile|native|residing\s+in|resident\s+of)\b", re.I)
_LOCAL_LIMIT_RE = re.compile(r"\b(?:\d+\s*years?|district|block|panchayat|village|ward|municipal|hostel)\b", re.I)
_STATE_EXTRA_ELIG_RE = re.compile(
    r"\b(?:aged?|years?\s+of\s+age|income|bpl|disabled|divyang|pwd|widow|student|studying|farmer|graduate|"
    r"hectare|acre|scheduled\s+caste|scheduled\s+tribe|backward\s+class|obc|sc|st|ews|ebc|sebc|minority|"
    r"female|women|woman|male|unemployed|construction\s+worker|fisherm|artisan)\b",
    re.I,
)
_PREF_RE = re.compile(r"\b(?:preference\s+will\s+be\s+given|preference\s+shall\s+be\s+given|priority\s+will\s+be\s+given|preferably|encouraged\s+to\s+apply)\b", re.I)
_HARD_MARKER_RE = re.compile(r"\b(?:must|shall|should|only|required)\b", re.I)


def is_universal_non_restrictive(text: str) -> set[str]:
    """Return unrestricted fields: {'ALL'} or subset of {'age', 'annual_family_income'}."""
    out: set[str] = set()
    if _UNIV_ALL_RE.search(text):
        out.add("ALL")
    if _NO_AGE_LIMIT_RE.search(text):
        out.add("age")
    if _NO_INCOME_LIMIT_RE.search(text):
        out.add("annual_family_income")
    return out


def is_benefit_amount_not_income(text: str) -> bool:
    return bool(_BENEFIT_RE.search(text)) and not bool(_INCOME_CUE_RE.search(text))


def check_dependent_subject(text: str) -> bool:
    """True when a dependent/relative is the grammatical subject (no applicant word before it)."""
    m = _DEP_WORDS_RE.search(text)
    if not m:
        return False
    # Check if an applicant noun appears strictly before the dependent word
    before = text[:m.start()]
    if _APPL_SUBJ_RE.search(before):
        return False
    return True


def is_complex_conditional(text: str) -> bool:
    if not re.search(r"\d", text):
        return False
    if _COMPLEX_RE.search(text):
        return True
    if len(_GROUP_NUM_RE.findall(text)) >= 2:
        return True
    return False


def strip_comparator_negations(text: str) -> str:
    return _COMP_NEG_RE.sub(" _COMP_ ", text)


def has_continuing_condition(text: str) -> bool:
    return bool(_CONT_RE.search(text))


def classify_non_blocking_reason(text: str) -> str | None:
    """Return non-blocking reason code, or None if clause may be substantive eligibility."""
    if _PREF_RE.search(text) and not _HARD_MARKER_RE.search(text):
        return "preference"
    if _PLAIN_STATE_RE.search(text) and not _LOCAL_LIMIT_RE.search(text):
        # Never swallow a sentence that also restricts category/tribe/gender/income/occupation (e.g. aks)!
        if not _STATE_EXTRA_ELIG_RE.search(text):
            return "plain_state_residence"
    if _DOC_REQ_RE.search(text) and _DOC_ACTION_RE.search(text) and not re.search(r"\b(?:has_bank_account|bank\s+account\s+(?:is\s+)?mandatory)\b", text, re.I):
        if not re.search(r"\b(?:aged?|years?\s+of\s+age|income\s+(?:below|up\s*to|not\s+exceed|less\s+than))\b", text, re.I):
            return "document_requirement"
    if _APP_PROC_RE.search(text) and not _HARD_ELIG_KW_RE.search(text):
        return "application_process"
    return None


_NON_REQ_PREF_RE = re.compile(
    r"\b(?:preference\s+(?:shall|will|may|is)\s+(?:be\s+)?given|first\s+preference|preferably|"
    r"priority\s+(?:shall|will|may|is)\s+(?:be\s+)?given|special\s+consideration|encouraged\s+to\s+apply|desirable|"
    r"given\s+preference\s+to|preference\s+to)\b",
    re.I,
)
_NON_REQ_RELAX_RE = re.compile(
    r"\b(?:relaxation|relaxed\s+by|will\s+be\s+relaxed|is\s+relaxed|relaxable|age\s+relaxation|"
    r"concession\s+in\s+(?:upper\s+)?age|reservation\s+of\s+various\s+categories|"
    r"for\s+special\s+category\b|for\s+in[- ]service\s+candidates?)\b",
    re.I,
)
_NON_REQ_NOTE_RE = re.compile(r"^\s*(?:note\s*\d*\s*:|disclaimer\s*:|for\s+example\b|if\s+not\s+already\s+registered\b)", re.I)
_NON_REQ_STOP_RE = re.compile(
    r"\b(?:payment\s+will\s+(?:be\s+)?stop|shall\s+be\s+(?:stopped|discontinued|terminated|cancelled|withdrawn|forfeited|suspended)|"
    r"will\s+be\s+(?:stopped|discontinued|terminated|cancelled|withdrawn)|cease\s+to\s+be|"
    r"remaining\s+instal(?:l)?ments?|absent\s+for\s+more\s+than|not\s+promoted\s+to\s+next\s+year|backlog\s+papers?|"
    r"subject\s+to\s+renewal|continues?\s+studying)\b",
    re.I,
)
_OTHER_SCHEME_EXCL_RE = re.compile(
    r"\b(?:beneficiary\s+of\s+any\s+other|availing\b.*\bunder\s+any\s+other|"
    r"similar\b.*\bscheme\s+at\s+the\s+time|already\s+receiving\b.*\bscheme)\b",
    re.I,
)


def is_non_requirement_clause(text: str, section_hint: str = "eligibility") -> tuple[str | None, bool]:
    """Return (reason_code, blocking) when a clause must create NO eligibility rules."""
    if section_hint == "preference":
        return "preference", False
    if section_hint == "note" or _NON_REQ_NOTE_RE.search(text):
        return "note_or_example", False
    if _NON_REQ_PREF_RE.search(text):
        return "preference", False
    if _NON_REQ_RELAX_RE.search(text):
        return "relaxation", True
    if _NON_REQ_STOP_RE.search(text):
        return "stop_payment_or_continuation", False
    if _OTHER_SCHEME_EXCL_RE.search(text):
        return "other_scheme_exclusion", True
    return None, False


_COND_ROUTE_RE = re.compile(
    r"\b(?:if|when|whenever|unless|provided\s+that|in\s+case\s+of|in\s+the\s+case\s+of|"
    r"route\s*\d|category\s*\(?[a-z0-9ivx]+\)?|option\s*\d|either\b|and/or)\b|"
    r"\(\s*or\s*\)|;\s*or\b|,\s*or\b",
    re.I,
)
_NARROW_MODIFIER_RE = re.compile(
    r"\b(?:who|whose|which|with|having|under\s+(?:the\s+age\s+of|\d)|above\s+\d|below\s+\d|over\s+\d|aged?|between|failed|detained|"
    r"repeat(?:er|ing)|backlog|improvement|dropped|enrolled|pursuing|studying|remarried|"
    r"married|employed|working|receiving|availing|already|holding|owning|earning|belonging|"
    r"convicted|guilty|in\s+service|permanent\s+position|regular\s+student|full[- ]time)\b",
    re.I,
)


def is_conditional_or_route_clause(text: str) -> bool:
    """True if clause contains a conditional branch, OR-connector, or route label."""
    return bool(_COND_ROUTE_RE.search(text))


def narrows_group_exclusion(text: str) -> bool:
    """True when an exclusion clause qualifies/narrows a group (e.g. 'students who failed', 'women under 27')."""
    return bool(_NARROW_MODIFIER_RE.search(text))


def has_any_relative(text: str) -> bool:
    """Stricter relative/dependent check for rule creation (catches 'daughter of', 'son', 'child', 'heir', 'spouse', etc.)."""
    return bool(_DEP_WORDS_RE.search(text))
