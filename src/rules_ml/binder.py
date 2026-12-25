"""Deterministic Valx-style value & operator binder for ML-predicted attributes (M6)."""

from __future__ import annotations

import re
from typing import Any

from src.rules.util import direction_families, direction_of, parse_amount, parse_land
from src.rules_ml.guards import (
    DEPENDENT_BLOCKED_ATTRS,
    check_dependent_subject,
    has_any_relative,
    has_continuing_condition,
    is_benefit_amount_not_income,
    is_complex_conditional,
    is_conditional_or_route_clause,
    is_universal_non_restrictive,
    narrows_group_exclusion,
)

_AGE_NON_CTX = re.compile(
    r"\b(?:years?\s+of\s+(?:experience|service|residence|domicile|standing|practice)|"
    r"for\s+the\s+last\s+\d+\s+years?|at\s+least\s+\d+\s+years?\s+(?:of\s+)?(?:residence|domicile|experience|service))\b",
    re.I,
)
_AGE_MONTH_ONLY = re.compile(r"\b\d+\s*months?\b", re.I)

_AMOUNT_RE = re.compile(
    r"(?:₹|rs\.?|inr|rupees?)?\s*(\d[\d,]*(?:\.\d+)?\s*(?:crores?|cr|lakhs?|lacs?|thousand|k)?|\b(?:one\s+and\s+a\s+half|one|two|three|four|five|six|seven|eight|nine|ten)\s*(?:crores?|lakhs?|lacs?|thousand))",
    re.I,
)
_PERIOD_MONTH_RE = re.compile(r"\b(?:per\s+month|monthly|p\.?m\.?|/month|/m)\b", re.I)
_PERIOD_DAY_RE = re.compile(r"\b(?:per\s+day|daily|p\.?d\.?|/day)\b", re.I)
_PERIOD_YEAR_RE = re.compile(r"\b(?:per\s+annum|per\s+year|annual(?:ly)?|yearly|p\.?a\.?|/year|/yr)\b", re.I)
_INCOME_DEFAULT_LTE_RE = re.compile(r"\b(?:limit|ceiling|up\s*to|upto|not\s+exceed\w*|below|less\s+than|maximum|at\s+most|within)\b", re.I)

_OCC_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:government\s+employee|govt\.?\s*employee|government\s+servant|civil\s+servant|public\s+sector\s+employee)\b", re.I), "government_employee"),
    (re.compile(r"\b(?:private\s+employee|salaried)\b", re.I), "private_employee"),
    (re.compile(r"\b(?:agricultural\s+labour\w*)\b", re.I), "agricultural_labourer"),
    (re.compile(r"\b(?:construction\s+worker|building\s+worker|unorgani[sz]ed\s+worker)\b", re.I), "construction_or_unorganised_worker"),
    (re.compile(r"\b(?:self[- ]employed|entrepreneur|street\s+vendor|hawker)\b", re.I), "self_employed_or_entrepreneur"),
    (re.compile(r"\b(?:artisan|craftsperson|handloom|weaver)\b", re.I), "artisan_or_craftsperson"),
    (re.compile(r"\b(?:fisherm[ae]n|fisherfolk)\b", re.I), "fisherman"),
    (re.compile(r"\b(?:farmer|cultivator|agriculturist)\b", re.I), "farmer"),
    (re.compile(r"\b(?:homemaker|housewife)\b", re.I), "homemaker"),
    (re.compile(r"\b(?:unemployed)\b", re.I), "unemployed"),
    (re.compile(r"\b(?:retired|pensioner)\b", re.I), "retired_or_pensioner"),
    (re.compile(r"\b(?:student)\b", re.I), "student"),
]

_ORD_EDU_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:doctorate|ph\.?\s*d\.?)\b", re.I), "doctorate"),
    (re.compile(r"\b(?:post[- ]?graduate|pg\b|masters?)\b", re.I), "postgraduate"),
    (re.compile(r"\b(?:graduate|graduation|bachelor)\b", re.I), "graduate"),
    (re.compile(r"\b(?:diploma|iti|polytechnic)\b", re.I), "diploma_iti"),
    (re.compile(r"\b(?:12th|class\s*(?:12|xii)|higher\s+secondary|intermediate)\b", re.I), "class_12"),
    (re.compile(r"\b(?:10th|class\s*(?:10|x)|matric(?:ulation)?)\b", re.I), "class_10"),
    (re.compile(r"\b(?:8th|class\s*(?:8|viii))\b", re.I), "class_8"),
    (re.compile(r"\b(?:5th|class\s*(?:5|v))\b", re.I), "class_5"),
]


def _single_op(text: str, default: str | None = None) -> str | None:
    tags = direction_of(text)
    fams = direction_families(tags)
    if len(fams) > 1:
        return None
    if "UPPER_INCL" in tags:
        return "lte"
    if "UPPER_STRICT" in tags:
        return "lt"
    if "LOWER_INCL" in tags:
        return "gte"
    if "LOWER_STRICT" in tags:
        return "gt"
    return default


def _strength(
    *,
    prob: float,
    tau_attr: float,
    polarity_prob: float,
    group: str,
    var: str,
    text: str,
    derived_sm: bool = False,
) -> str:
    if prob < tau_attr or polarity_prob < 0.85:
        return "weak"
    if has_continuing_condition(text):
        return "weak"
    if group == "include" and var == "occupation":
        return "weak"
    if var == "marital_status":
        return "weak"
    if derived_sm:
        return "weak"
    return "strong"


def bind_clause_attribute(
    clause: dict[str, Any],
    attr: str,
    polarity: str,
    *,
    prob: float = 1.0,
    tau_attr: float = 0.90,
    polarity_prob: float = 1.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Bind one predicted attribute into deterministic conditions or safe open items."""
    text = clause["clean_text"]
    group = "exclude" if polarity == "exclude" else "include"

    # G_UNIV clears unrestricted fields
    univ = is_universal_non_restrictive(text)
    if "ALL" in univ or attr in univ:
        return [], []

    # Rule (2): Strict standalone applicant-only guard — conditional / OR-route / list items go to open_items!
    if clause.get("in_or_list"):
        return [], [{"sentence": text, "reason": "or_list_item", "blocking": True}]
    if is_conditional_or_route_clause(text):
        return [], [{"sentence": text, "reason": "conditional_or_or_route", "blocking": True}]

    # Rule (3): Create NO exclusion when the clause narrows a group ("students who failed", "women under 27")!
    # Keep only clean unqualified govt-employee / income-tax-payer / student exclusions.
    if group == "exclude" and attr in (
        "gender", "is_student", "marital_status", "has_disability",
        "social_category", "ews", "minority", "bpl_status", "area_type",
        "education", "age", "land_hectares",
    ) and narrows_group_exclusion(text):
        return [], [{"sentence": text, "reason": "narrowed_group_exclusion", "blocking": True}]

    # Rule (4): Strict relative/dependent guard — ANY relative blocks individual applicant attrs
    if has_any_relative(text) and attr in DEPENDENT_BLOCKED_ATTRS:
        return [], [{"sentence": text, "reason": "subject_mismatch", "blocking": True}]

    # G_SUBJ blocks individual applicant attrs when dependent/relative is subject
    if check_dependent_subject(text) and attr in DEPENDENT_BLOCKED_ATTRS:
        return [], [{"sentence": text, "reason": "subject_mismatch", "blocking": True}]

    # G_MULTI blocks multi-group numeric thresholds
    if attr in ("age", "annual_family_income", "land_hectares") and is_complex_conditional(text):
        return [], [{"sentence": text, "reason": "complex_conditional", "blocking": True}]

    def _cond(var: str, op: str, value: Any, *, derived_sm: bool = False, force_group: str | None = None) -> dict[str, Any]:
        g = force_group or group
        return {
            "group": g,
            "var": var,
            "op": op,
            "value": value,
            "subject": "applicant",
            "evidence": text,
            "strength": _strength(
                prob=prob, tau_attr=tau_attr, polarity_prob=polarity_prob,
                group=g, var=var, text=text, derived_sm=derived_sm,
            ),
            "prob": round(float(prob), 4),
        }

    # --- AGE ---
    if attr == "age":
        if _AGE_NON_CTX.search(text) and not re.search(r"\b(?:aged?|years?\s+of\s+age|yrs?\s+of\s+age|senior\s+citizen)\b", text, re.I):
            return [], []
        if re.search(r"\b(?:payment\s+period|duration\s+of|period\s+of|for\s+a\s+period|tenure|term\s+of|course\s+duration|instal(?:l)?ments?|years?\s+of\s+service|years?\s+of\s+experience|honorarium|whichever\s+is\s+earlier)\b", text, re.I):
            return [], [{"sentence": text, "reason": "not_person_age", "blocking": True}]
        if _AGE_MONTH_ONLY.search(text) and not re.search(r"\b(?:years?|yrs?)\b", text, re.I):
            return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]
        # Never turn class numbers (e.g. "Class 1 and 2: Maximum age 6 to 8 years") into ages
        if re.search(r"\b(?:class|std\.?|standard|grade)\s*\d+", text, re.I):
            return [], [{"sentence": text, "reason": "complex_conditional", "blocking": True}]
        # Multi-group parenthetical age band (e.g. "Pregnant Women, Lactating Mothers, and Adolescent Girls (11-14 years)")
        if re.search(r"\b(?:pregnant\s+women|lactating\s+mothers)\b.*\badolescent\b", text, re.I):
            return [], [{"sentence": text, "reason": "complex_conditional", "blocking": True}]
        if re.search(r"\bsenior\s+citizen\b", text, re.I) and not re.search(r"\d", text):
            return [_cond("age", "gte", 60)], []
        if not re.search(r"\b(?:age|aged|years?\s+of\s+age|yrs?\s+of\s+age|years?\s+old|yrs?\s+old)\b", text, re.I):
            return [], [{"sentence": text, "reason": "not_person_age", "blocking": True}]
        # Strict dual-bound phrasing: "above 23 and below 60"
        m_strict = re.search(r"\b(?:above|over|more\s+than|older\s+than)\s+(\d{1,3})\s*(?:years?|yrs?)?\s+and\s+(?:below|under|less\s+than|younger\s+than)\s+(\d{1,3})\b", text, re.I)
        if m_strict:
            lo, hi = int(m_strict.group(1)), int(m_strict.group(2))
            if 1 <= lo <= hi <= 120:
                return [_cond("age", "gt", lo), _cond("age", "lt", hi)], []
        m_rng = re.search(r"\b(?:between\s+)?(\d{1,3})\s*(?:years?|yrs?)?\s*(?:to|and|-|–)\s*(\d{1,3})\s*(?:years?|yrs?)\b", text, re.I)
        if not m_rng:
            m_rng = re.search(r"\b(?:age|aged)\b.{0,20}?\bbetween\s+(\d{1,3})\s*(?:to|and|-|–)\s*(\d{1,3})\b", text, re.I)
        if m_rng:
            lo, hi = int(m_rng.group(1)), int(m_rng.group(2))
            if 1 <= lo <= hi <= 120:
                return [_cond("age", "gte", lo), _cond("age", "lte", hi)], []
        op = _single_op(text)
        m_num = re.search(r"\b(\d{1,3})\s*(?:years?|yrs?)\b|\b(?:age|aged)\s+(?:is|of|above|below|under|over|minimum|maximum|at\s+least|at\s+most|up\s*to)?\s*(\d{1,3})\b", text, re.I)
        if op and m_num:
            val = int(m_num.group(1) or m_num.group(2))
            if 1 <= val <= 120:
                return [_cond("age", op, val)], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    # --- ANNUAL FAMILY INCOME ---
    if attr == "annual_family_income":
        if is_benefit_amount_not_income(text):
            return [], [{"sentence": text, "reason": "benefit_amount_not_income", "blocking": False}]
        # Never confuse personal/individual income with family/household income (reodpbocwwb!)
        if re.search(r"\b(?:personal|individual|own)\s+(?:monthly\s+|annual\s+)?income\b", text, re.I) and not re.search(r"\b(?:family|household|parents'?|parental)\b", text, re.I):
            return [], [{"sentence": text, "reason": "individual_not_family_income", "blocking": True}]
        if re.search(r"\b(?:no\s+income|zero\s+income)\b", text, re.I):
            return [_cond("annual_family_income", "eq", 0)], []
        if _PERIOD_DAY_RE.search(text):
            return [], [{"sentence": text, "reason": "income_period_ambiguous", "blocking": True}]
        period = "per_month" if _PERIOD_MONTH_RE.search(text) else ("per_year" if _PERIOD_YEAR_RE.search(text) else "none")
        # Find numeric amount closest to income/currency cue
        candidates = [m.group(1).strip() for m in _AMOUNT_RE.finditer(text) if re.search(r"\d|one|two|three|four|five|six|seven|eight|nine|ten", m.group(1), re.I)]
        amt = None
        for c_txt in candidates:
            p_val = parse_amount(c_txt, period="per_month" if period == "per_month" else "per_year")
            if p_val is not None and 0 <= p_val <= 1_000_000_000:
                amt = p_val
                break
        if amt is None:
            return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]
        if period == "none" and amt < 100_000:
            return [], [{"sentence": text, "reason": "income_period_ambiguous", "blocking": True}]
        op = _single_op(text, default="lte" if _INCOME_DEFAULT_LTE_RE.search(text) else None)
        if not op:
            return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]
        return [_cond("annual_family_income", op, int(amt) if float(amt).is_integer() else amt)], []

    # --- GENDER ---
    if attr == "gender":
        has_f = bool(re.search(r"\b(?:women|woman|female|girl|girls|widow|widows)\b", text, re.I))
        has_m = bool(re.search(r"\b(?:male|men|boys?)\b", text, re.I))
        has_t = bool(re.search(r"\b(?:transgender|third\s+gender)\b", text, re.I))
        hits = [g for g, flag in (("female", has_f), ("male", has_m), ("transgender", has_t)) if flag]
        if len(hits) == 1:
            return [_cond("gender", "eq", hits[0])], []
        # Both male and female mentioned (e.g. "single women or single men") -> non-restrictive!
        if "male" in hits and "female" in hits:
            return [], []
        if len(hits) > 1 and re.search(r"\bor\b", text, re.I):
            return [_cond("gender", "in", hits)], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    # --- SOCIAL CATEGORY ---
    if attr == "social_category":
        cats: list[str] = []
        if re.search(r"scheduled\s+caste", text, re.I) or re.search(r"\bSC\b", text):
            cats.append("SC")
        if re.search(r"scheduled\s+tribe", text, re.I) or re.search(r"\bST\b", text):
            cats.append("ST")
        if re.search(r"other\s+backward\s+class", text, re.I) or re.search(r"\bOBC\b", text):
            cats.append("OBC")
        if re.search(r"general\s+category|unreserved", text, re.I):
            cats.append("General")
        if cats:
            op = "none_of" if group == "exclude" else "any_of"
            return [_cond("category", op, sorted(set(cats)), force_group="include")], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    if attr == "ews":
        if re.search(r"economically\s+weaker\s+section", text, re.I) or re.search(r"\bEWS\b", text):
            return [_cond("category", "none_of" if group == "exclude" else "any_of", ["EWS"], force_group="include")], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    if attr == "minority":
        if re.search(r"\b(?:minority|muslim|christian|sikh|buddhist|jain|parsi|zoroastrian)\b", text, re.I):
            return [_cond("category", "none_of" if group == "exclude" else "any_of", ["Minority"], force_group="include")], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    # --- OCCUPATION ---
    if attr == "occupation":
        # Strip org/scheme names so "Fishermen Co-operative Society" never triggers fisherman!
        cleaned_occ = re.sub(
            r"\b(?:fisherm[ae]n|fisherfolk|artisans?|weavers?|farmers?)\s+(?:co-?operative|society|societies|welfare|board|federation|association|financing\s+scheme|scheme|yojana)\b",
            " ",
            text,
            flags=re.I,
        )
        found = [code for pat, code in _OCC_MAP if pat.search(cleaned_occ)]
        found = list(dict.fromkeys(found))
        # pmkmdy fix: never exclude all pensioners/retired from a govt-employee exclusion clause!
        if group == "exclude" and "retired_or_pensioner" in found and re.search(r"\b(?:government|govt\.?|central|state|ministry|department|pse|psu)\b", text, re.I):
            found = [f for f in found if f != "retired_or_pensioner"]
            if "government_employee" not in found:
                found.append("government_employee")
        if group == "exclude" and re.search(r"\b(?:except|excluding)\b.*\b(?:group\s*d|class\s*iv|multi[- ]tasking|mts)\b", text, re.I):
            return [], [{"sentence": text, "reason": "exception_inside_exclusion", "blocking": True}]
        if found:
            return [_cond("occupation", "in", found)], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    # --- BPL ---
    if attr == "bpl_status":
        if re.search(r"\b(?:bpl|below\s+poverty\s+line|antyodaya|aay)\b", text, re.I):
            return [_cond("bpl_status", "is_true", True)], []
        if re.search(r"\b(?:apl|above\s+poverty\s+line)\b", text, re.I):
            return [_cond("bpl_status", "is_false", False)], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    # --- DISABILITY ---
    if attr == "has_disability":
        # rgfis / fais fix: death OR disability is an alternative route, never require disability!
        if re.search(r"\b(?:death|deceased|dead|died|fatal|loss\s+of\s+life|accidental\s+death)\b", text, re.I):
            return [], [{"sentence": text, "reason": "death_or_disability_route", "blocking": True}]
        if not re.search(r"\b(?:disabilit(?:y|ies)|disabled|divyang(?:jan)?|pwd|handicapped|differently[- ]abled|impaired)\b", text, re.I):
            return [], [{"sentence": text, "reason": "ungrounded_disability", "blocking": True}]
        out = [_cond("has_disability", "is_true", True)]
        m_pct = re.search(r"\b(\d{1,3})\s*%", text)
        if m_pct:
            pct = int(m_pct.group(1))
            if 1 <= pct <= 100:
                op = _single_op(text, default="gte") or "gte"
                out.append(_cond("disability_percent", op, pct))
        return out, []

    # --- MARITAL STATUS (always weak per F5) ---
    if attr == "marital_status":
        if re.search(r"\bwidow(?:ed)?\b", text, re.I):
            return [_cond("marital_status", "eq", "widowed")], []
        if re.search(r"\bunmarried|single\s+woman\b", text, re.I):
            return [_cond("marital_status", "eq", "unmarried")], []
        if re.search(r"\b(?:divorced|separated|deserted\s+woman)\b", text, re.I):
            return [_cond("marital_status", "eq", "divorced_separated")], []
        if re.search(r"\bmarried\b", text, re.I):
            return [_cond("marital_status", "eq", "married")], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    # --- AREA TYPE ---
    if attr == "area_type":
        is_r = bool(re.search(r"\b(?:rural|gram\s+panchayat|village)\b", text, re.I))
        is_u = bool(re.search(r"\b(?:urban|municipality|municipal\s+corporation|urban\s+local\s+body)\b", text, re.I))
        if is_r and not is_u:
            return [_cond("area_type", "eq", "rural")], []
        if is_u and not is_r:
            return [_cond("area_type", "eq", "urban")], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    # --- STUDENT ---
    if attr == "is_student":
        # Strip scheme names (e.g. "Student Project scheme") so they never trigger is_student!
        cleaned_st = re.sub(
            r"\bstudent\s+(?:project|scholarship|credit|innovation|startup|welfare|aid|grant|fund|benefit)?\s*(?:scheme|yojana|nidhi|card|loan|portal)\b",
            " ",
            text,
            flags=re.I,
        )
        # Evidence grounding: never emit student rule when clause doesn't mention student/studying/enrolled
        if not re.search(r"\b(?:student|students|studying|enrolled|school[- ]going|scholar|pursuing)\b", cleaned_st, re.I):
            return [], []
        # Never turn a redirect or qualified student exclusion (professional courses / repeaters / full-time / detained) into excluding ALL students!
        if group == "exclude":
            if re.search(r"\b(?:shall|may|can|should)\s+apply\s+under\b", text, re.I):
                return [], [{"sentence": text, "reason": "other_scheme_redirect", "blocking": False}]
            if re.search(r"\b(?:professional\s+courses?|full[- ]time|regular\s+student|detained|repeat(?:er|ing)|improvement|backlog|already\s+receiving|same\s+class|another\s+scholarship)\b", text, re.I):
                return [], [{"sentence": text, "reason": "qualified_student_exclusion", "blocking": True}]
        # In Kleene 3VL, exclude: is_student is_true disqualifies students (NOT non-students!)
        return [_cond("is_student", "is_true", True)], []

    # --- EDUCATION ---
    if attr == "education":
        # Never turn scraped table rows or improvement/backlog/dropout notes into education rules
        if re.search(r"\b(?:branch/course|total\s+\d|improvement\s+examinations?|backlog\s+examinations?|dropped\s+out|detained)\b", text, re.I):
            return [], [{"sentence": text, "reason": "non_requirement_education", "blocking": True}]
        # Multiple distinct course levels in one clause (e.g. "PG, Diploma after Graduation and Ph.D") -> open item
        edu_hits = [code for pat, code in _ORD_EDU_MAP if pat.search(text)]
        if len(edu_hits) >= 2 and re.search(r"\b(?:or|,|/)\b", text, re.I):
            return [], [{"sentence": text, "reason": "multiple_course_levels", "blocking": True}]
        is_studying = bool(re.search(r"\b(?:studying\s+in|enrolled\s+in|pursuing|pursues|currently\s+in|admitted\s+(?:in|to|and\s+pursues)|registered\s+in|reading\s+in|student\s+of)\b", text, re.I))
        for pat, code in _ORD_EDU_MAP:
            if pat.search(text):
                if is_studying:
                    cur_map = {
                        "class_5": "class_1_8",
                        "class_8": "class_1_8",
                        "class_10": "class_9_10",
                        "class_12": "class_11_12",
                        "diploma_iti": "diploma_iti",
                        "graduate": "undergraduate",
                        "postgraduate": "postgraduate",
                        "doctorate": "doctoral",
                    }
                    return [_cond("current_education_level", "eq", cur_map.get(code, "class_1_8"))], []
                op = _single_op(text, default="gte") or "gte"
                if op in ("gt", "lt"):
                    op = "gte" if op == "gt" else "lte"
                return [_cond("highest_education_completed", op, code)], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    # --- LAND HECTARES ---
    if attr == "land_hectares":
        # Cluster / farmer-group land must never be required of an individual!
        if re.search(r"\b(?:in\s+a\s+cluster|cluster|farmer\s+group|fpo|collective|group\s+of\s+farmers)\b", text, re.I):
            return [], [{"sentence": text, "reason": "group_or_cluster_land", "blocking": True}]
        # Never bind land limits from definitions ("marginal farmer means...", "defined as...")
        if re.search(r"\b(?:definition|defined\s+as|means\s+a\s+farmer|meaning\s+of)\b", text, re.I):
            return [], [{"sentence": text, "reason": "land_definition_or_ambiguous", "blocking": True}]
        if re.search(r"\blandless\b", text, re.I):
            return [_cond("land_hectares", "eq", 0)], []
        if re.search(r"\bmarginal\s+farmer\b", text, re.I) and not re.search(r"\bsmall\b", text, re.I):
            return [_cond("land_hectares", "lt", 1.0, derived_sm=True)], []
        if re.search(r"\bsmall\s+(?:and\s+)?marginal\s+farmer\b", text, re.I):
            return [_cond("land_hectares", "lte", 2.0, derived_sm=True)], []
        m_land = re.search(r"(\d+(?:\.\d+)?)\s*(hectares?|ha|acres?|bigha|guntha|kanal)\b", text, re.I)
        if m_land:
            unit = m_land.group(2).lower()
            if unit in ("bigha", "guntha", "kanal"):
                return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]
            ha = parse_land(m_land.group(0), unit="acre" if "acre" in unit else "hectare")
            op = _single_op(text, default="lte") or "lte"
            if ha is not None:
                return [_cond("land_hectares", op, ha)], []
        return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]

    return [], [{"sentence": text, "reason": "bind_failed", "blocking": True}]
