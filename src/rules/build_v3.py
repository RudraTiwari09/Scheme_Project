"""Stage 1 v3 validator: supports applicant_type, requirements, common, tracks, exclusions, open_items."""

from __future__ import annotations

import difflib
import json
import re
from typing import Any

from src.rules.build import (
    DERIVED_DEFAULTS,
    SANITY_BOUNDS,
    _nums_in_text,
    _parse_numeric_for_var,
    load_variables,
)
from src.rules.util import (
    WORD_NUMS,
    direction_families,
    direction_of,
    is_relevant,
    norm_text,
    split_sentences,
)

# F2: Noise/fragment detectors
_LINK_ANNEX_RE = re.compile(r"^\s*(?:annexure|appendix|click here|visit|http|www\.|note\s*:|for details|see also)\b", re.I)
_HOSTEL_AMT_RE = re.compile(r"\b(?:hostel|living expenses|mess|maintenance allowance|stipend)\b.*(?:₹|rs\.?|inr)", re.I)

# F4: Non-blocking open-item reasons
NON_BLOCKING_REASONS = {
    "document_requirement",
    "conduct_rule",
    "operational_constraint",
    "application_deadline",
    "application_timeline",
    "registration_process",
    "course_list_reference",
    "state_residence",
    "state_residence_plain",
}

_NON_BLOCKING_STATE_RES_RE = re.compile(
    r"\b(?:resident|native|domicile|permanent resident)\s+of\b",
    re.I,
)
_DURATION_RE = re.compile(r"\b\d+\s*(?:years?|yrs?|months?)\b|\b(?:at least|minimum|continuous|continuously|for the last|for the past)\b", re.I)

# F5: Continuing / marital condition markers (always weak)
_CONTINUING_RE = re.compile(r"\b(?:until|remain|continue|continuing|during|should not marry|must not marry)\b", re.I)

# F7: Subject mismatch — family member/spouse/parent/guardian on individual attribute
_FAMILY_SUBJECT_RE = re.compile(r"\b(?:family member|family members|spouse|husband|wife|parent|parents|father|mother|guardian|household member|any member of the family)\b", re.I)
_INDIVIDUAL_ATTRS = {"is_income_tax_payer", "occupation", "has_disability", "disability_percent", "is_student", "current_education_level", "highest_education_completed", "ex_serviceman", "is_pregnant_or_lactating"}


def is_noise_open_item(sentence: str) -> bool:
    """F2: fewer than 4 words, no relevant keyword, or only link/annexure/hostel expense."""
    ns = norm_text(sentence)
    if not ns:
        return True
    words = ns.split()
    if len(words) < 4:
        return True
    if _LINK_ANNEX_RE.match(ns):
        return True
    if _HOSTEL_AMT_RE.search(ns) and not re.search(r"\b(?:eligible|ineligible|must|shall|income|age)\b", ns):
        return True
    if not is_relevant(sentence):
        return True
    return False


def is_non_blocking_open_item(sentence: str, reason: str) -> bool:
    """F4: True if this open item must NOT block 'Likely eligible'."""
    r = (reason or "").lower().strip()
    if r in NON_BLOCKING_REASONS:
        return True
    if any(tok in r for tok in ("document", "conduct", "operational", "deadline", "timeline", "registration", "process", "course_list")):
        return True
    # Plain state-residence sentence with NO duration (app pre-filters by state)
    if _NON_BLOCKING_STATE_RES_RE.search(sentence or "") and not _DURATION_RE.search(sentence or ""):
        return True
    return False


def _nums_and_words_match(value_text: str, evidence: str) -> bool:
    """F8: accept number words (one..twenty, 'one and a half') as matching digits."""
    vn = _nums_in_text(value_text)
    if not vn:
        return True
    en = _nums_in_text(evidence)
    ev_low = norm_text(evidence)
    for num_str in vn:
        if num_str in en:
            continue
        matched_word = False
        if num_str in ("1.5", "1.50") and "one and a half" in ev_low:
            matched_word = True
        else:
            for w, wval in WORD_NUMS.items():
                if str(int(wval)) == num_str.rstrip(".0") and re.search(rf"\b{w}\b", ev_low):
                    matched_word = True
                    break
        if not matched_word:
            return False
    return True


def suggest_metadata_hints(scheme_name: str, tags: list[str] | None, target_beneficiaries: list[str] | None) -> list[dict[str, Any]]:
    """F9: candidate hints for review mode ONLY (NEVER auto rules, NEVER shown in blind gold mode)."""
    hay = " ".join([scheme_name or "", " ".join(tags or []), " ".join(target_beneficiaries or [])])
    hints: list[dict[str, Any]] = []
    if re.search(r"\b(?:SC|Scheduled Caste)\b", hay, re.I):
        hints.append({"var": "category", "op": "any_of", "values": ["SC"], "reason": "suggested_from_metadata"})
    if re.search(r"\b(?:ST|Scheduled Tribe)\b", hay, re.I):
        hints.append({"var": "category", "op": "any_of", "values": ["ST"], "reason": "suggested_from_metadata"})
    if re.search(r"\b(?:OBC|Backward Class|SEBC)\b", hay, re.I):
        hints.append({"var": "category", "op": "any_of", "values": ["OBC"], "reason": "suggested_from_metadata"})
    if re.search(r"\b(?:Minority|Minorities)\b", hay, re.I):
        hints.append({"var": "category", "op": "any_of", "values": ["Minority"], "reason": "suggested_from_metadata"})
    if re.search(r"\b(?:EWS|Economically Weaker)\b", hay, re.I):
        hints.append({"var": "category", "op": "any_of", "values": ["EWS"], "reason": "suggested_from_metadata"})
    if re.search(r"\b(?:Women|Woman|Female|Mahila|Girl|Widow)\b", hay, re.I):
        hints.append({"var": "gender", "op": "eq", "values": ["female"], "reason": "suggested_from_metadata"})
    if re.search(r"\b(?:Student|Scholarship|Fellowship)\b", hay, re.I):
        hints.append({"var": "is_student", "op": "is_true", "values": [True], "reason": "suggested_from_metadata"})
    if re.search(r"\b(?:Disabled|Disability|Divyang|PwD|Handicapped)\b", hay, re.I):
        hints.append({"var": "has_disability", "op": "is_true", "values": [True], "reason": "suggested_from_metadata"})
    return hints

# Age context check: number must refer to a person's age, NOT residence/experience/loan/lease/course/tenure
_AGE_POS_RE = re.compile(
    r"\b(?:age|aged|years? of age|yrs? of age|years? old|yrs? old|senior citizen|born on|born after|born before|age limit|age group|upper age|lower age|minimum age|maximum age)\b",
    re.I,
)
_AGE_NEG_RE = re.compile(
    r"\b(?:residence|residing|domicile|resident for|experience|loan|lease|repayment|tenure|moratorium|investment|course|study|training|service|validity|period of|within \d+ years|last \d+ years|past \d+ years|prior \d+ years|more than \d+ years of|at least \d+ years of (?:experience|service|residence|stay|membership))\b",
    re.I,
)

# Meaning-based government employee exclusion check
_GOVT_MEANING_RE = re.compile(
    r"\b(?:government|govt\.?|central\s+(?:or\s+state\s+)?(?:gov|govt|government)|state\s+(?:or\s+central\s+)?(?:gov|govt|government)|public\s+sector|psu|civil\s+servant|gazetted|ministry|govt\s+dept|government\s+department|government\s+service|government\s+employee|government\s+servant|drawing\s+salary\s+from\s+(?:the\s+)?government|treasury|semi-government|local\s+body\s+employee)\b",
    re.I,
)

_SCHEME_NAME_HINTS: list[tuple[re.Pattern[str], set[str], str]] = [
    (re.compile(r"\b(?:SC|Scheduled Caste)\b", re.I), {"category"}, "SC"),
    (re.compile(r"\b(?:ST|Scheduled Tribe)\b", re.I), {"category"}, "ST"),
    (re.compile(r"\b(?:OBC|Backward Class|SEBC)\b", re.I), {"category"}, "OBC"),
    (re.compile(r"\b(?:Minority|Minorities)\b", re.I), {"category"}, "Minority"),
    (re.compile(r"\b(?:EWS|Economically Weaker)\b", re.I), {"category"}, "EWS"),
    (re.compile(r"\b(?:Women|Woman|Female|Mahila|Girl|Widow)\b", re.I), {"gender", "marital_status"}, "women/female"),
    (re.compile(r"\b(?:Student|Scholarship|Fellowship)\b", re.I), {"is_student", "current_education_level", "highest_education_completed"}, "student"),
    (re.compile(r"\b(?:Farmer|Kisan|Krishi)\b", re.I), {"occupation", "land_hectares"}, "farmer"),
    (re.compile(r"\b(?:Disabled|Disability|Divyang|PwD|Handicapped)\b", re.I), {"has_disability", "disability_percent"}, "disability"),
    (re.compile(r"\b(?:Senior Citizen|Old Age|Elderly)\b", re.I), {"age"}, "senior citizen"),
]


def _evidence_exists(evidence: str, elig: str, excl: str) -> bool:
    ne = norm_text(evidence)
    if not ne:
        return False
    combined = norm_text(f"{elig or ''}\n{excl or ''}")
    if ne in combined:
        return True
    for s in split_sentences(elig) + split_sentences(excl):
        ns = norm_text(s)
        if ns and difflib.SequenceMatcher(None, ne, ns).ratio() >= 0.90:
            return True
    return False


def _is_true_age_reference(evidence: str, value_text: str | None) -> bool:
    """Accept an age rule ONLY if the number itself refers to a person's age."""
    ev = str(evidence or "")
    if not ev.strip():
        return False
    has_pos = bool(_AGE_POS_RE.search(ev))
    has_neg = bool(_AGE_NEG_RE.search(ev))
    if has_pos:
        # Check if the specific number sits next to a negative word like "experience of 5 years"
        if value_text:
            num = re.escape(str(value_text).strip())
            if re.search(rf"\b(?:experience|residence|residing|loan|lease|tenure|moratorium|investment|course|service|validity|last|past)\b[^.;,]{{0,25}}\b{num}\b", ev, re.I):
                return False
            if re.search(rf"\b{num}\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|residence|residing|service|stay|membership|course|tenure|lease|loan)\b", ev, re.I):
                return False
        return True
    if has_neg:
        return False
    # Ambiguous bare "years" without "age"/"aged"/"old" -> reject safely!
    return False


def _validate_cond(
    rc: dict[str, Any],
    group: str,
    elig: str,
    excl: str,
    vmap: dict[str, Any],
    allowed_ops: dict[str, list[str]],
) -> tuple[dict[str, Any] | None, str | None]:
    """Validate one v3 condition -> (clean_cond | None, drop_reason | None)."""
    var = rc.get("var")
    op = rc.get("op")
    value_text = rc.get("value_text")
    period = rc.get("period") or "none"
    land_unit = rc.get("land_unit") or "none"
    values = rc.get("values")
    evidence = str(rc.get("evidence") or "").strip()
    derived_term = rc.get("derived_term") or None
    ambiguous = bool(rc.get("ambiguous", False))
    confidence = str(rc.get("confidence") or "medium").lower()
    or_group = rc.get("or_group") or None
    and_group = rc.get("and_group") or None

    if var not in vmap:
        return None, "unknown_var"
    vspec = vmap[var]
    vtype = vspec["type"]
    if op not in allowed_ops.get(vtype, []):
        return None, "invalid_op"

    # Evidence check
    if not _evidence_exists(evidence, elig, excl):
        return None, "evidence_not_found"

    # Stage 1.4: Strict age-vs-tenure guard
    if var == "age" and not derived_term:
        if not _is_true_age_reference(evidence, str(value_text) if value_text is not None else None):
            return None, "not_person_age"

    # Stage 1.4: Government employee exclusion judged by meaning
    if group == "exclude" and var == "occupation":
        vcheck = values if isinstance(values, list) else ([value_text] if value_text else [])
        if "government_employee" in [str(x) for x in vcheck]:
            if not _GOVT_MEANING_RE.search(evidence):
                return None, "non_govt_employment"

    # SUBJECT check: never compare subject="family_member" against applicant's own details
    # (annual_family_income stays "applicant" and is unaffected)
    subject = str(rc.get("subject") or "applicant").strip().lower()
    if subject == "family_member" and var != "annual_family_income":
        return None, "subject_family_member"

    # F7: Subject check — family member/spouse/parent/guardian on individual attribute
    if var in _INDIVIDUAL_ATTRS and _FAMILY_SUBJECT_RE.search(evidence):
        # Allow if sentence explicitly says "the applicant ... is ..." without "family member is"
        if re.search(r"\b(?:family member|family members|spouse|husband|wife|parent|parents|father|mother|guardian|household member)\b[^.;]{0,40}\b(?:is|are|be|working|drawing|should|must|shall|has|have)\b", evidence, re.I):
            return None, "subject_mismatch"

    # Parse canonical value
    canon_value: Any = None
    if vtype == "num":
        if derived_term:
            if derived_term not in DERIVED_DEFAULTS:
                return None, "unknown_derived_term"
            var, op, canon_value = DERIVED_DEFAULTS[derived_term]
        else:
            if period == "per_day":
                return None, "income_period_unclear"
            canon_value = _parse_numeric_for_var(var, value_text, period, land_unit)
            if canon_value is None:
                return None, "unparseable_number"
            if value_text is not None and not _nums_and_words_match(str(value_text), evidence):
                return None, "number_not_in_evidence"
        if var in SANITY_BOUNDS:
            lo_b, hi_b = SANITY_BOUNDS[var]
            if not (lo_b <= float(canon_value) <= hi_b):
                return None, "out_of_bounds"
        if not derived_term:
            d_tags = direction_of(evidence)
            fams = direction_families(d_tags)
            if len(fams) == 1:
                fam = next(iter(fams))
                op_fam = "UPPER" if op in ("lt", "lte") else "LOWER" if op in ("gt", "gte") else None
                if op_fam and op_fam != fam:
                    return None, "direction_mismatch"
            elif len(fams) > 1:
                # Audit fix: contradictory directions in one sentence stay open instead of passing unguarded
                return None, "ambiguous_direction"
    elif vtype in ("enum", "ordinal"):
        allowed_vals = set(vspec["allowed_values"] or [])
        vlist = values if isinstance(values, list) else ([value_text] if value_text is not None else [])
        vlist = [str(x).strip() for x in vlist if x is not None and str(x).strip()]
        if not vlist or any(x not in allowed_vals for x in vlist):
            return None, "invalid_enum_value"
        canon_value = vlist[0] if op in ("eq", "neq", "gte", "lte") else sorted(set(vlist))
    elif vtype == "set":
        allowed_vals = set(vspec["allowed_values"] or [])
        vlist = values if isinstance(values, list) else ([value_text] if value_text is not None else [])
        vlist = sorted({str(x).strip() for x in vlist if x is not None and str(x).strip()})
        if not vlist or any(x not in allowed_vals for x in vlist):
            return None, "invalid_set_value"
        canon_value = vlist
    elif vtype == "bool":
        canon_value = True if op == "is_true" else False

    if confidence == "low":
        return None, "low_confidence"

    # F5: Strength rules — include-occupation, marital_status, and continuing conditions ALWAYS weak
    is_weak_forced = (
        (group == "include" and var == "occupation")
        or var == "marital_status"
        or bool(_CONTINUING_RE.search(evidence))
        or derived_term in ("marginal_farmer", "small_marginal_farmer")
    )
    strength = "strong" if (confidence == "high" and not ambiguous and not is_weak_forced) else "weak"
    return {
        "var": var,
        "op": op,
        "value": canon_value,
        "evidence": evidence,
        "strength": strength,
        "or_group": or_group if group == "include" else None,
        "and_group": and_group if group == "exclude" else None,
        "req_id": rc.get("req_id"),
    }, None


def _group_list(conds: list[dict[str, Any]], group_type: str) -> list[Any]:
    """Pack or_group -> {'type': 'any', 'items': [...]} or and_group -> {'type': 'all', 'items': [...]}."""
    standalone: list[dict[str, Any]] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    key = "or_group" if group_type == "any" else "and_group"
    for c in conds:
        clean = {k: c[k] for k in ("var", "op", "value", "evidence", "strength")}
        gid = c.get(key)
        if gid:
            grouped.setdefault(gid, []).append(clean)
        else:
            if group_type == "all":
                standalone.append({"type": "all", "items": [clean]})
            else:
                standalone.append(clean)
    for members in grouped.values():
        standalone.append({"type": group_type, "items": members})
    return standalone


def validate_v3(
    extracted: dict[str, Any] | None,
    scheme_name: str,
    eligibility_text: str,
    exclusions_text: str,
) -> dict[str, Any]:
    elig = (eligibility_text or "").strip()
    excl = (exclusions_text or "").strip()

    if not elig and not excl:
        return {"status": "no_rules", "rules": None, "open_items": [], "requirements": [], "drop_reasons": []}
    if not extracted or not isinstance(extracted, dict):
        return {"status": "failed", "rules": None, "open_items": [], "requirements": [], "drop_reasons": ["invalid_json"]}

    vmap, allowed_ops = load_variables()
    applicant_type = str(extracted.get("applicant_type") or "individual").lower()
    if applicant_type not in ("individual", "organisation", "both"):
        applicant_type = "individual"

    requirements = extracted.get("requirements") or []
    preferences = [str(p).strip() for p in (extracted.get("preferences") or []) if str(p).strip()]
    open_items: list[dict[str, str]] = []
    drop_reasons: list[str] = []

    for oi in extracted.get("open_items") or []:
        if isinstance(oi, dict) and str(oi.get("sentence") or "").strip():
            open_items.append({"sentence": str(oi["sentence"]).strip(), "reason": str(oi.get("reason") or "open")})

    # Organisation-only schemes get NO personal rules
    if applicant_type == "organisation":
        return {
            "status": "ok",
            "rules": {
                "version": 3,
                "applicant_type": "organisation",
                "common": [],
                "tracks": [],
                "exclusions": [],
                "preferences": preferences,
            },
            "open_items": open_items,
            "requirements": requirements,
            "drop_reasons": drop_reasons,
        }

    # Validate common (with OR-group integrity)
    common_ok: list[dict[str, Any]] = []
    failed_or_groups: set[str] = set()
    for rc in extracted.get("common") or []:
        if not isinstance(rc, dict):
            continue
        cond, reason = _validate_cond(rc, "include", elig, excl, vmap, allowed_ops)
        if reason:
            drop_reasons.append(f"common:{reason}")
            open_items.append({"sentence": str(rc.get("evidence") or ""), "reason": reason})
            if rc.get("or_group"):
                failed_or_groups.add(rc["or_group"])
        elif cond:
            common_ok.append(cond)
    # Drop entire OR group if any member failed
    common_kept: list[dict[str, Any]] = []
    for c in common_ok:
        if c.get("or_group") and c["or_group"] in failed_or_groups:
            open_items.append({"sentence": c["evidence"], "reason": "partial_or_group"})
            drop_reasons.append("common:partial_or_group")
        else:
            common_kept.append(c)

    # Validate tracks (if ANY track has a dropped condition -> drop ALL tracks to open_items!)
    raw_tracks = extracted.get("tracks") or []
    validated_tracks: list[dict[str, Any]] = []
    any_track_failed = False
    for tr in raw_tracks:
        if not isinstance(tr, dict):
            any_track_failed = True
            break
        tname = str(tr.get("name") or "track")
        tconds_raw = tr.get("conditions") or []
        if not tconds_raw:
            any_track_failed = True
            break
        tconds_ok: list[dict[str, Any]] = []
        for rc in tconds_raw:
            cond, reason = _validate_cond(rc, "include", elig, excl, vmap, allowed_ops)
            if reason:
                any_track_failed = True
                drop_reasons.append(f"track:{tname}:{reason}")
                open_items.append({"sentence": str(rc.get("evidence") or tname), "reason": f"track_failed:{reason}"})
            elif cond:
                tconds_ok.append(cond)
        if not any_track_failed:
            validated_tracks.append({"name": tname, "conditions": _group_list(tconds_ok, "any")})

    if any_track_failed:
        for tr in raw_tracks:
            if isinstance(tr, dict):
                open_items.append({"sentence": f"Track '{tr.get('name')}' dropped for safety.", "reason": "partial_tracks_dropped"})
        validated_tracks = []

    # Validate exclusions (with AND-group integrity)
    excl_ok: list[dict[str, Any]] = []
    failed_and_groups: set[str] = set()
    for rc in extracted.get("exclusions") or []:
        if not isinstance(rc, dict):
            continue
        cond, reason = _validate_cond(rc, "exclude", elig, excl, vmap, allowed_ops)
        if reason:
            drop_reasons.append(f"exclude:{reason}")
            open_items.append({"sentence": str(rc.get("evidence") or ""), "reason": reason})
            if rc.get("and_group"):
                failed_and_groups.add(rc["and_group"])
        elif cond:
            excl_ok.append(cond)
    excl_kept: list[dict[str, Any]] = []
    for c in excl_ok:
        if c.get("and_group") and c["and_group"] in failed_and_groups:
            open_items.append({"sentence": c["evidence"], "reason": "partial_and_exclusion"})
            drop_reasons.append("exclude:partial_and_exclusion")
        else:
            excl_kept.append(c)

    # Track all variables present in surviving rules (for Stage 1.3 scheme-name check)
    all_vars_used: set[str] = set()
    for c in common_kept + excl_kept:
        all_vars_used.add(c["var"])
    for tr in validated_tracks:
        for node in tr["conditions"]:
            if node.get("type") == "any":
                for it in node.get("items") or []:
                    all_vars_used.add(it["var"])
            elif "var" in node:
                all_vars_used.add(node["var"])

    # Stage 1.3: Scheme name implies a condition missing from rules
    for pat, expected_vars, label in _SCHEME_NAME_HINTS:
        if pat.search(scheme_name or "") and not (all_vars_used & expected_vars):
            already = any(label.lower() in (oi.get("sentence") or "").lower() for oi in open_items)
            if not already:
                open_items.append({
                    "sentence": f"Scheme name implies '{label}' requirement not captured in rules.",
                    "reason": "name_implies_missing_condition",
                })

    common_tree = _group_list(common_kept, "any")
    excl_tree = _group_list(excl_kept, "all")
    total_rules = len(common_kept) + len(excl_kept) + sum(len(tr["conditions"]) for tr in validated_tracks)

    # Stage 1.5: No rules AND no open items on non-empty text is a FAILURE
    if total_rules == 0 and len(open_items) == 0:
        return {
            "status": "failed",
            "rules": None,
            "open_items": [],
            "requirements": requirements,
            "drop_reasons": drop_reasons + ["no_rules_no_open_items_on_non_empty_text"],
        }

    # Check every listed requirement accounted for (Stage 1.2 / requirement check)
    covered_req_ids = {c.get("req_id") for c in common_kept + excl_kept if c.get("req_id")}
    for tr in raw_tracks:
        if not any_track_failed and isinstance(tr, dict):
            for rc in tr.get("conditions") or []:
                if rc.get("req_id"):
                    covered_req_ids.add(rc["req_id"])
    for req in requirements:
        if isinstance(req, dict) and req.get("kind") == "condition" and req.get("id") not in covered_req_ids:
            open_items.append({
                "sentence": str(req.get("text") or ""),
                "reason": "unmapped_requirement",
            })

    # Ensure every number in eligibility/exclusions appears in a surviving rule or open item
    covered_texts = [c["evidence"] for c in common_kept + excl_kept]
    for tr in validated_tracks:
        for node in tr["conditions"]:
            if node.get("type") == "any":
                covered_texts.extend(it.get("evidence", "") for it in (node.get("items") or []))
            elif isinstance(node, dict):
                covered_texts.append(node.get("evidence", ""))
    covered_texts.extend(preferences)
    covered_texts.extend(oi["sentence"] for oi in open_items)
    covered_nums = _nums_in_text(" ".join(covered_texts))
    for sent in split_sentences(elig) + split_sentences(excl):
        s_nums = _nums_in_text(sent)
        if s_nums and not s_nums.issubset(covered_nums):
            open_items.append({"sentence": sent, "reason": "uncovered_number"})
            covered_nums.update(s_nums)

    # F1 + F2 + F3 + F4: Clean, drop fragments, reconcile against kept evidence, tag blocking
    kept_ev_norms = [norm_text(c["evidence"]) for c in common_kept + excl_kept]
    for tr in validated_tracks:
        for node in tr["conditions"]:
            if node.get("type") == "any":
                kept_ev_norms.extend(norm_text(it.get("evidence", "")) for it in (node.get("items") or []))
            elif isinstance(node, dict):
                kept_ev_norms.append(norm_text(node.get("evidence", "")))

    deduped_oi: list[dict[str, Any]] = []
    seen_ns: set[str] = set()
    for oi in open_items:
        s = str(oi.get("sentence") or "").strip()
        r = str(oi.get("reason") or "open")
        if not s:
            continue
        # Preserve important structural/safety reasons regardless of word count
        always_keep = r in ("subject_mismatch", "subject_family_member", "non_govt_employment", "not_person_age", "name_implies_missing_condition", "partial_tracks_dropped", "partial_or_group", "partial_or", "partial_and_exclusion", "boundary_unresolved", "group_specific_limit")
        if not always_keep and is_noise_open_item(s):
            continue
        ns = norm_text(s)
        if not ns or ns in seen_ns:
            continue
        # F3: Reconcile — drop if equal to or contained in a kept rule's evidence
        if not always_keep and r in ("unmapped_requirement", "open", "uncovered_number") and any(ns == kev or ns in kev for kev in kept_ev_norms if kev):
            continue
        seen_ns.add(ns)
        blocking = not is_non_blocking_open_item(s, r)
        deduped_oi.append({"sentence": s, "reason": r, "blocking": blocking})
    open_items = deduped_oi

    return {
        "status": "ok",
        "rules": {
            "version": 3,
            "applicant_type": applicant_type,
            "common": common_tree,
            "tracks": validated_tracks,
            "exclusions": excl_tree,
            "preferences": preferences,
        },
        "open_items": open_items,
        "requirements": requirements,
        "drop_reasons": drop_reasons,
    }
