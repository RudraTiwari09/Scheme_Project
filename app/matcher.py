"""Deterministic state & age matcher over myscheme_schemes (never queries legacy rows)."""

from __future__ import annotations

import json
from pathlib import Path
import re
import sqlite3
from typing import Any

from app.states import is_central_scheme, normalize_state_name, split_and_normalize_states
from src.rules.match import F as R_F, derive as derive_profile, cond_eval as rule_cond_eval, resolve_status, scheme_eval

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "scheme_db" / "data" / "schemes.db"
CONFIG_PATH = Path(__file__).resolve().parent.parent / "scheme_db" / "config.json"

UNVERIFIED_LABEL = "Based on state and age only. Read the eligibility text."
VERIFY_NOTE = "Verify on myScheme before applying."
NOT_PUBLISHED_TEXT = "not published"


_ML_CACHE: dict[str, tuple[float, list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]] = {}


def _load_conservative_rules_mode() -> str:
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        mode = str(cfg.get("conservative_rules_mode", "off")).lower()
        return mode if mode in ("off", "preview") else "off"
    except Exception:
        return "off"


def _load_conservative_rules_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    try:
        rows = conn.execute(
            "SELECT slug, status, hard_rules_json, hints_json FROM conservative_scheme_rules"
        ).fetchall()
    except sqlite3.OperationalError:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        out[r["slug"]] = {
            "status": r["status"],
            "hard_rules": json.loads(r["hard_rules_json"]) if r["hard_rules_json"] else [],
            "hints": json.loads(r["hints_json"]) if r["hints_json"] else [],
        }
    return out


def _load_ml_rules_mode() -> str:
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        mode = str(cfg.get("ml_rules_mode", "off")).lower()
        return mode if mode in ("off", "preview", "on") else "off"
    except Exception:
        return "off"


def _load_ml_scheme_rules_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    try:
        rows = conn.execute(
            "SELECT slug, status, rules_json, open_items_json, blocking_open_count, non_blocking_open_count FROM ml_scheme_rules"
        ).fetchall()
    except sqlite3.OperationalError:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        out[r["slug"]] = {
            "status": r["status"],
            "rules": json.loads(r["rules_json"]) if r["rules_json"] else None,
            "open_items": json.loads(r["open_items_json"]) if r["open_items_json"] else [],
            "blocking_open_count": int(r["blocking_open_count"] or 0),
            "non_blocking_open_count": int(r["non_blocking_open_count"] or 0),
        }
    return out


def _get_cached_data(db_path: Path) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Precompile scheme rows + rule maps into memory (keyed by DB path + mtime) for p95 < 150 ms."""
    resolved = db_path.resolve()
    mtime = resolved.stat().st_mtime if resolved.exists() else 0.0
    ck = str(resolved)
    cached = _ML_CACHE.get(ck)
    if cached and cached[0] == mtime:
        return cached[1], cached[2], cached[3], cached[4]

    conn = _ro_conn(db_path)
    try:
        raw_rows = conn.execute(
            """SELECT slug, scheme_id, name, short_title, level, states,
                      ministry, department, categories, target_beneficiaries, tags,
                      brief_description, eligibility, exclusions, documents_text,
                      age_ranges, close_date, url, fetched_at
               FROM myscheme_schemes
               WHERE source = 'myscheme_api'
               ORDER BY name COLLATE NOCASE ASC"""
        ).fetchall()
        rules_map = _load_scheme_rules_map(conn)
        ml_rules_map = _load_ml_scheme_rules_map(conn)
        cons_rules_map = _load_conservative_rules_map(conn)
    finally:
        conn.close()

    rows_list: list[dict[str, Any]] = []
    _ORG_TARGETS = {"organisation", "organization", "institution", "ngo", "company", "society", "trust", "corporate", "enterprise", "msme"}
    _INDIV_TARGETS = {"individual", "family", "student", "farmer", "woman", "women", "senior citizen", "youth", "child"}
    for r in raw_rows:
        try:
            states = json.loads(r["states"]) if r["states"] else []
        except (TypeError, json.JSONDecodeError):
            states = []
        try:
            categories = json.loads(r["categories"]) if r["categories"] else []
        except (TypeError, json.JSONDecodeError):
            categories = []
        try:
            targets = json.loads(r["target_beneficiaries"]) if r["target_beneficiaries"] else []
        except (TypeError, json.JSONDecodeError):
            targets = []
        try:
            tags = json.loads(r["tags"]) if r["tags"] else []
        except (TypeError, json.JSONDecodeError):
            tags = []
        t_lower = {str(t).strip().lower() for t in targets if t}
        is_org_only = bool(t_lower) and bool(t_lower & _ORG_TARGETS) and not bool(t_lower & _INDIV_TARGETS)
        central = is_central_scheme(r["level"], states)
        docs_raw = (r["documents_text"] or "").strip()
        haystack = " ".join([
            r["name"] or "",
            r["brief_description"] or "",
            r["eligibility"] or "",
            " ".join(categories),
            " ".join(tags),
            " ".join(targets),
        ]).lower()
        adv_pre: list[tuple[int, str]] = []
        for pat, pts, label in _ADVANTAGE_PATTERNS:
            if pat.search(haystack):
                adv_pre.append((pts, label))
                if len(adv_pre) >= 2:
                    break
        rows_list.append({
            "slug": r["slug"],
            "scheme_id": r["scheme_id"],
            "name": r["name"],
            "name_lower": (r["name"] or "").lower(),
            "short_title": r["short_title"],
            "level": r["level"] or "",
            "states": states,
            "states_set": set(states),
            "is_central": central,
            "is_org_only": is_org_only,
            "ministry": r["ministry"],
            "department": r["department"],
            "categories": categories,
            "tags": tags,
            "targets": targets,
            "brief_description": r["brief_description"] or "",
            "eligibility": r["eligibility"] or "",
            "exclusions": r["exclusions"] or "",
            "documents_text": docs_raw if docs_raw else NOT_PUBLISHED_TEXT,
            "documents_missing": not bool(docs_raw),
            "age_ranges": r["age_ranges"],
            "deduped_age_ranges": _dedupe_age_ranges(r["age_ranges"]),
            "padded_haystack": f" {haystack} ",
            "adv_pre": adv_pre,
            "has_elig": bool((r["eligibility"] or "").strip()),
            "close_date": r["close_date"],
            "url": r["url"],
            "fetched_at": r["fetched_at"],
            "benefit_types": classify_benefit_types(r["name"], r["brief_description"] or "", tags),
        })
    _ML_CACHE[ck] = (mtime, rows_list, rules_map, ml_rules_map, cons_rules_map)
    return rows_list, rules_map, ml_rules_map, cons_rules_map


def _load_auto_rules_mode() -> str:
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        mode = str(cfg.get("auto_rules_mode", "preview")).lower()
        return mode if mode in ("off", "preview", "on") else "preview"
    except Exception:
        return "preview"


def _load_scheme_rules_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    try:
        rows = conn.execute(
            "SELECT slug, status, rules_json, open_items_json, preferences_json FROM scheme_rules"
        ).fetchall()
    except sqlite3.OperationalError:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        out[r["slug"]] = {
            "status": r["status"],
            "rules": json.loads(r["rules_json"]) if r["rules_json"] else None,
            "open_items": json.loads(r["open_items_json"]) if r["open_items_json"] else [],
            "preferences": json.loads(r["preferences_json"]) if r["preferences_json"] else [],
        }
    return out

_BENEFIT_TYPE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("scholarship", re.compile(r"\b(scholarship|fellowship|stipend|tuition|matric)\b", re.I)),
    ("subsidy_grant", re.compile(r"\b(subsidy|subsidized|grant|financial assistance|cash assistance|dbt|direct benefit)\b", re.I)),
    ("pension", re.compile(r"\b(pension|old age allowance|monthly allowance|widow pension|disability pension)\b", re.I)),
    ("loan", re.compile(r"\b(loan|credit|interest subvention|mudra|financing)\b", re.I)),
    ("insurance", re.compile(r"\b(insurance|bima|health cover|medical cover|arogya)\b", re.I)),
    ("housing", re.compile(r"\b(housing|house|awaas|awas|shelter|home loan)\b", re.I)),
    ("training_skill", re.compile(r"\b(training|skill|apprentice|employment|rozgar|rojgar|up-gradation)\b", re.I)),
]


def classify_benefit_types(name: str, brief_description: str, tags: list[str] | None = None) -> list[str]:
    text = " ".join([name or "", brief_description or "", " ".join(tags or [])])
    return [code for code, pat in _BENEFIT_TYPE_PATTERNS if pat.search(text)]


_ADVANTAGE_PATTERNS: list[tuple[re.Pattern[str], int, str]] = [
    (re.compile(r"\b(dbt|direct benefit transfer|cash assistance|financial assistance)\b", re.I), 10, "Financial / DBT benefit"),
    (re.compile(r"\b(scholarship|fellowship|stipend|tuition)\b", re.I), 9, "Scholarship / education support"),
    (re.compile(r"\b(subsidy|subsidized|grant|incentive)\b", re.I), 8, "Subsidy / grant"),
    (re.compile(r"\b(pension|monthly|allowance)\b", re.I), 8, "Recurring pension / allowance"),
    (re.compile(r"\b(insurance|health cover|medical|hospital)\b", re.I), 7, "Insurance / health cover"),
    (re.compile(r"\b(loan|credit|interest subvention|mudra)\b", re.I), 6, "Loan / credit support"),
    (re.compile(r"\b(housing|house|awaas|awas|shelter)\b", re.I), 6, "Housing support"),
    (re.compile(r"\b(training|skill|employment|livelihood)\b", re.I), 5, "Skill / employment support"),
]

_PROFILE_KEYWORD_MAP: dict[str, dict[str, list[str]]] = {
    "occupation": {
        "farmer": ["farmer", "agriculture", "agricultural", "kisan", "crop", "livestock", "fisherman", "dairy", "horticulture"],
        "student": ["student", "school", "college", "university", "scholarship", "education", "study", "merit"],
        "salaried": ["worker", "employee", "salaried", "labour", "labor", "shram"],
        "self_employed": ["entrepreneur", "self-employed", "self employed", "msme", "business", "artisan", "vendor", "startup"],
        "unemployed": ["unemployed", "job", "employment", "skill", "apprentice"],
        "homemaker": ["homemaker", "women", "female", "mahila", "maternity", "widow"],
        "retired": ["senior", "pension", "retired", "elderly", "old age"],
    },
    "gender": {
        "female": ["women", "woman", "female", "girl", "mahila", "widow", "pregnant", "maternity", "daughter"],
        "male": ["men", "man", "male", "boy"],
        "transgender": ["transgender", "third gender", "lgbtq"],
    },
    "social_category": {
        "SC": ["scheduled caste", " sc ", "sc/st", "dalit", "harijan"],
        "ST": ["scheduled tribe", " st ", "sc/st", "tribal", "adivasi"],
        "OBC": ["obc", "other backward class", "backward class"],
        "EWS": ["ews", "economically weaker"],
    },
}


def _score_and_rank_item(
    item: dict[str, Any],
    tags: list[str],
    targets: list[str],
    profile: dict[str, Any],
    canon_state: str | None,
    *,
    padded: str | None = None,
    adv_pre: list[tuple[int, str]] | None = None,
    has_elig: bool | None = None,
) -> tuple[int, str, list[str]]:
    """Compute a deterministic relevance & advantage score (0–100)."""
    if padded is None:
        haystack = " ".join([
            item.get("name") or "",
            item.get("brief_description") or "",
            item.get("eligibility") or "",
            " ".join(item.get("categories") or []),
            " ".join(tags),
            " ".join(targets),
        ]).lower()
        padded = f" {haystack} "
    else:
        haystack = padded

    score = 20  # base score for passing state + age
    reasons: list[str] = []

    # Specificity: state-specific schemes often have clearer local targeting
    if canon_state and not item.get("is_central") and canon_state in (item.get("states") or []):
        score += 10
        reasons.append(f"State-specific: {canon_state}")
    elif item.get("is_central"):
        score += 5
        reasons.append("Central / All-India scheme")

    # Profile matching signals
    for field, mapping in _PROFILE_KEYWORD_MAP.items():
        val = profile.get(field)
        if not val:
            continue
        kws = mapping.get(str(val), [])
        if any(kw in padded for kw in kws):
            score += 12 if field == "occupation" else 10
            reasons.append(f"Matches {field.replace('_', ' ')}: {val}")

    if profile.get("disability") is True and any(k in padded for k in ("disability", "disabled", "divyang", "pwd", "handicap")):
        score += 15
        reasons.append("Matches disability / PwD")
    if profile.get("minority_status") is True and any(k in padded for k in ("minority", "minorities", "muslim", "christian", "sikh", "buddhist", "jain", "parsi")):
        score += 12
        reasons.append("Matches minority community")
    if profile.get("student_status") is True and any(k in padded for k in ("student", "scholarship", "school", "college", "university")):
        score += 12
        reasons.append("Matches student status")
    if profile.get("is_bpl") is True and any(k in padded for k in ("bpl", "below poverty", "antyodaya", "poor")):
        score += 12
        reasons.append("Matches BPL status")
    area = profile.get("residence_area")
    if area and str(area).lower() in padded:
        score += 6
        reasons.append(f"Matches {area} area")

    # Advantage / benefit signals (precomputed when available)
    if adv_pre is not None:
        for pts, label in adv_pre:
            score += pts
            reasons.append(label)
    else:
        adv_hits = 0
        for pat, pts, label in _ADVANTAGE_PATTERNS:
            if pat.search(haystack):
                score += pts
                reasons.append(label)
                adv_hits += 1
                if adv_hits >= 2:
                    break

    # Data readiness bonus
    if not item.get("documents_missing"):
        score += 5
        reasons.append("Documents list published")
    if has_elig if has_elig is not None else bool((item.get("eligibility") or "").strip()):
        score += 3

    score = min(100, score)
    if score >= 70:
        tier = "Top match"
    elif score >= 52:
        tier = "Strong match"
    elif score >= 36:
        tier = "Good match"
    else:
        tier = "General match"
    return score, tier, reasons[:5]


def _ro_conn(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    resolved = db_path.resolve()
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def get_available_states(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Build the sorted state/UT list dynamically from myscheme_schemes.

    Excludes legacy rows and splits/normalizes multi-state entries.
    """
    conn = _ro_conn(db_path)
    try:
        rows = conn.execute(
            "SELECT states FROM myscheme_schemes WHERE source = 'myscheme_api'"
        ).fetchall()
    finally:
        conn.close()

    states_set: set[str] = set()
    unmatched: set[str] = set()
    has_central = False

    for row in rows:
        raw = row["states"]
        try:
            parsed = json.loads(raw) if raw else []
        except (TypeError, json.JSONDecodeError):
            parsed = [raw] if raw else []
        norm_list, bad_list = split_and_normalize_states(parsed)
        for bad in bad_list:
            unmatched.add(bad)
        for st in norm_list:
            if st.upper() == "ALL":
                has_central = True
            else:
                states_set.add(st)

    return {
        "states": sorted(states_set),
        "has_central": has_central,
        "unmatched_states": sorted(unmatched),
    }


def _dedupe_age_ranges(age_ranges_raw: Any) -> list[tuple[float | None, float | None, bool, bool]]:
    """Extract unique (min_age, max_age, min_inclusive, max_inclusive) tuples from age_ranges JSON.

    Identical ranges repeated across groups are collapsed into a single range so they are
    not treated as separate group-specific rules.
    """
    if not age_ranges_raw:
        return []
    if isinstance(age_ranges_raw, str):
        try:
            data = json.loads(age_ranges_raw)
        except (TypeError, json.JSONDecodeError):
            return []
    elif isinstance(age_ranges_raw, dict):
        data = age_ranges_raw
    else:
        return []

    if not isinstance(data, dict) or not data:
        return []

    seen: set[tuple[float | None, float | None, bool, bool]] = set()
    unique: list[tuple[float | None, float | None, bool, bool]] = []

    for _group, spec in data.items():
        if not isinstance(spec, dict):
            continue
        min_age: float | None = None
        max_age: float | None = None
        min_inc = True
        max_inc = True

        if spec.get("gte") is not None:
            min_age = float(spec["gte"])
            min_inc = True
        elif spec.get("gt") is not None:
            min_age = float(spec["gt"])
            min_inc = False

        if spec.get("lte") is not None:
            max_age = float(spec["lte"])
            max_inc = True
        elif spec.get("lt") is not None:
            max_age = float(spec["lt"])
            max_inc = False

        # Ignore completely open/empty ranges? No — an open range means no limit.
        key = (min_age, max_age, min_inc, max_inc)
        if key not in seen:
            seen.add(key)
            unique.append(key)

    return unique


def _format_range(r: tuple[float | None, float | None, bool, bool]) -> str:
    lo, hi, lo_inc, hi_inc = r

    def _fmt(v: float) -> str:
        return str(int(v)) if v.is_integer() else str(v)

    if lo is not None and hi is not None:
        return f"{_fmt(lo)}–{_fmt(hi)} years"
    if lo is not None:
        return f"{_fmt(lo)}+ years" if lo_inc else f">{_fmt(lo)} years"
    if hi is not None:
        return f"up to {_fmt(hi)} years" if hi_inc else f"<{_fmt(hi)} years"
    return "any age"


def evaluate_age_exclusion(age_ranges_raw: Any, user_age: int | float | None) -> tuple[bool, str | None]:
    """Return (is_excluded, reason_if_excluded).

    Only excludes if EVERY unique age range excludes `user_age`.
    """
    if user_age is None:
        return (False, None)
    ranges = _dedupe_age_ranges(age_ranges_raw)
    if not ranges:
        return (False, None)

    for lo, hi, lo_inc, hi_inc in ranges:
        ok_lo = lo is None or (user_age >= lo if lo_inc else user_age > lo)
        ok_hi = hi is None or (user_age <= hi if hi_inc else user_age < hi)
        if ok_lo and ok_hi:
            return (False, None)

    labels = sorted({_format_range(r) for r in ranges})
    age_str = str(int(user_age)) if float(user_age).is_integer() else str(user_age)
    return (
        True,
        f"Age {age_str} is outside the published age range ({', '.join(labels)}).",
    )


def evaluate_myscheme_profile(
    profile: dict[str, Any],
    db_path: Path = DEFAULT_DB_PATH,
    approved_rule_slugs: set[str] | None = None,
) -> dict[str, Any]:
    """Deterministically evaluate a user profile against `myscheme_schemes` only.

    - Legacy rows (`source='legacy'`) are never queried.
    - Non-verified schemes (all schemes without approved rule sets) can NEVER be 'eligible'.
    - Empty documents_text is displayed as 'not published'.
    """
    approved = approved_rule_slugs or set()
    raw_state = profile.get("state")
    canon_state, _ = normalize_state_name(str(raw_state) if raw_state else None)
    raw_age = profile.get("age")
    user_age: float | None = None
    if raw_age not in (None, "", "prefer_not_to_say"):
        user_age = float(raw_age)

    rows, rules_map, ml_rules_map, cons_rules_map = _get_cached_data(db_path)

    auto_mode = _load_auto_rules_mode()
    ml_mode = _load_ml_rules_mode()
    cons_mode = _load_conservative_rules_mode()
    derived_prof = derive_profile(profile)

    eligible: list[dict[str, Any]] = []
    likely_eligible: list[dict[str, Any]] = []
    possibly_eligible: list[dict[str, Any]] = []
    not_eligible: list[dict[str, Any]] = []
    organisation_only: list[dict[str, Any]] = []

    for r in rows:
        states = r["states"]
        categories = r["categories"]
        tags = r["tags"]
        targets = r["targets"]
        is_org_only = r["is_org_only"]
        central = r["is_central"]

        item: dict[str, Any] = {
            "slug": r["slug"],
            "scheme_id": r["scheme_id"],
            "name": r["name"],
            "short_title": r["short_title"],
            "level": r["level"],
            "states": ["All India"] if central else states,
            "is_central": central,
            "ministry": r["ministry"],
            "department": r["department"],
            "categories": categories,
            "brief_description": r["brief_description"],
            "eligibility": r["eligibility"],
            "exclusions": r["exclusions"],
            "documents_text": r["documents_text"],
            "documents_missing": r["documents_missing"],
            "close_date": r["close_date"],
            "url": r["url"],
            "fetched_at": r["fetched_at"],
            "verify_note": VERIFY_NOTE,
            "has_verified_rule_set": r["slug"] in approved,
            "reasons": [],
            "_matched_t": 0,
            "_unknown_cnt": 0,
        }

        # Separate organisation-only schemes so they are not shown as individual matches
        if is_org_only:
            item["status"] = "organisation_only"
            item["status_label"] = "Organisation / institution scheme (not individual)"
            organisation_only.append(item)
            continue

        # Rule (a): state check
        if canon_state and canon_state != "ALL" and not central:
            if canon_state not in r["states_set"]:
                state_list_str = ", ".join(states) if states else "unspecified states"
                item["status"] = "not_eligible"
                item["status_label"] = "Not eligible (state mismatch)"
                item["reasons"] = [f"Available only in {state_list_str}, not {canon_state}."]
                not_eligible.append(item)
                continue

        # Rule (b): age_ranges exclusion check (only excludes if EVERY unique range excludes user_age)
        age_ranges_dedup = r["deduped_age_ranges"]
        age_excluded = False
        age_reason = None
        if user_age is not None and age_ranges_dedup:
            matched_any_age = False
            for lo, hi, lo_inc, hi_inc in age_ranges_dedup:
                ok_lo = lo is None or (user_age >= lo if lo_inc else user_age > lo)
                ok_hi = hi is None or (user_age <= hi if hi_inc else user_age < hi)
                if ok_lo and ok_hi:
                    matched_any_age = True
                    break
            if not matched_any_age:
                age_excluded = True
                labels = sorted({_format_range(ar) for ar in age_ranges_dedup})
                age_str = str(int(user_age)) if float(user_age).is_integer() else str(user_age)
                age_reason = f"Age {age_str} is outside the published age range ({', '.join(labels)})."
        if age_excluded and age_reason:
            item["status"] = "not_eligible"
            item["status_label"] = "Not eligible (age range)"
            item["reasons"] = [age_reason]
            not_eligible.append(item)
            continue

        score, tier, match_reasons = _score_and_rank_item(
            item, tags, targets, profile, canon_state,
            padded=r["padded_haystack"], adv_pre=r["adv_pre"], has_elig=r["has_elig"],
        )
        item["benefit_types"] = r["benefit_types"]
        item["match_score"] = score
        item["match_tier"] = tier
        item["match_reasons"] = match_reasons

        # Precedence: (1) human-verified scheme_rules > (2) verified ml_scheme_rules > (3) auto scheme_rules > (4) auto ml_scheme_rules > fallback
        r_info = rules_map.get(r["slug"])
        ml_info = ml_rules_map.get(r["slug"])

        chosen_info = None
        chosen_source = None
        if r_info and r_info.get("rules") and r_info["status"] == "verified":
            chosen_info, chosen_source = r_info, "scheme_rules"
        elif ml_info and ml_info.get("rules") and ml_info["status"] == "verified":
            chosen_info, chosen_source = ml_info, "ml_scheme_rules"
        elif r_info and r_info.get("rules") and r_info["status"] == "auto" and auto_mode != "off":
            chosen_info, chosen_source = r_info, "scheme_rules"
        elif ml_info and ml_info.get("rules") and ml_info["status"] == "auto" and ml_mode != "off":
            chosen_info, chosen_source = ml_info, "ml_scheme_rules"

        if chosen_info is not None:
            eff_mode = ml_mode if chosen_source == "ml_scheme_rules" else auto_mode
            eval_out = scheme_eval(chosen_info["rules"], derived_prof, apply_strength=True)
            open_items = chosen_info.get("open_items") or []
            ui_status, status_tags = resolve_status(
                chosen_info["status"], eval_out, open_items, mode=eff_mode
            )
            item["rule_tags"] = status_tags
            item["rule_source"] = chosen_source
            item["missing"] = eval_out.get("missing") or []
            item["_matched_t"] = len(eval_out.get("matched") or [])
            blocking_cnt = chosen_info.get("blocking_open_count")
            if blocking_cnt is None:
                blocking_cnt = sum(1 for oi in open_items if oi.get("blocking", True))
            item["_unknown_cnt"] = len(item["missing"]) + int(blocking_cnt)
            non_blocking_notes = [oi["sentence"] for oi in open_items if not oi.get("blocking", True)]
            if non_blocking_notes:
                item["also_note"] = non_blocking_notes[:5]

            if ui_status == "eligible":
                item["status"] = "eligible"
                item["status_label"] = "Eligible (verified rules)"
                eligible.append(item)
                continue
            if ui_status == "likely_eligible":
                item["status"] = "likely_eligible"
                item["status_label"] = (
                    "Based on automatically extracted rules — verify on official page"
                    if chosen_source == "ml_scheme_rules"
                    else "Likely eligible (AI-checked)"
                )
                likely_eligible.append(item)
                continue
            if ui_status == "not_eligible":
                item["status"] = "not_eligible"
                item["status_label"] = "Not eligible (rule mismatch)"
                item["reasons"] = [f"Failed condition: {f.get('var', 'group')}" for f in (eval_out.get("failed") or [])]
                not_eligible.append(item)
                continue
            if "may_not_match" in status_tags:
                if chosen_source == "ml_scheme_rules" and ml_mode != "on":
                    item["status"] = "possibly_eligible"
                    item["status_label"] = UNVERIFIED_LABEL
                    item["rule_tags"] = [t for t in status_tags if t != "may_not_match"]
                    possibly_eligible.append(item)
                    continue
                item["status"] = "possibly_eligible"
                item["status_label"] = "May not match (preview mode)"
                possibly_eligible.append(item)
                continue
            if eval_out.get("result") == "T" and int(blocking_cnt) > 0:
                item["status"] = "possibly_eligible"
                item["status_label"] = f"Matches your details; also check {int(blocking_cnt)} scheme-specific condition(s)"
                possibly_eligible.append(item)
                continue

        item["status"] = "possibly_eligible"
        item["status_label"] = UNVERIFIED_LABEL

        # Conservative mode (preview ONLY): attach ML hints without affecting status/score/rank;
        # hard rules ONLY add a "may_not_match" warning with evidence sentence, never hiding a scheme.
        cons_info = cons_rules_map.get(r["slug"])
        if cons_info:
            if cons_info.get("hints"):
                item["unverified_hints"] = cons_info["hints"]
            if cons_mode == "preview" and cons_info.get("status") == "hard_rules":
                warnings = []
                for hr in cons_info.get("hard_rules") or []:
                    res_val, _ = rule_cond_eval(hr, derived_prof, apply_strength=False)
                    # Missing profile field -> U -> NEVER triggers a warning!
                    if res_val == R_F:
                        warnings.append({
                            "var": hr["var"],
                            "op": hr["op"],
                            "value": hr["value"],
                            "evidence": hr.get("evidence", ""),
                        })
                if warnings:
                    item["conservative_warnings"] = warnings
                    existing_tags = list(item.get("rule_tags") or [])
                    if "may_not_match" not in existing_tags:
                        existing_tags.append("may_not_match")
                    item["rule_tags"] = existing_tags
                    item["status_label"] = "May not match — check eligibility text"

        possibly_eligible.append(item)

    eligible.sort(key=lambda x: (-x["match_score"], (x["name"] or "").lower()))
    likely_eligible.sort(key=lambda x: (-x["_matched_t"], -x["match_score"], (x["name"] or "").lower()))
    possibly_eligible.sort(
        key=lambda x: (
            1 if (x.get("rule_source") == "ml_scheme_rules" and "may_not_match" in (x.get("rule_tags") or [])) else 0,
            -x["_matched_t"],
            x["_unknown_cnt"],
            -x["match_score"],
            (x["name"] or "").lower(),
        )
    )
    for idx, item in enumerate(eligible + likely_eligible + possibly_eligible, start=1):
        item["rank"] = idx
        item.pop("_matched_t", None)
        item.pop("_unknown_cnt", None)

    return {
        "eligible": eligible,
        "likely_eligible": likely_eligible,
        "possibly_eligible": possibly_eligible,
        "not_eligible": not_eligible,
        "organisation_only": organisation_only,
        "meta": {
            "total_evaluated": len(rows),
            "eligible_count": len(eligible),
            "likely_eligible_count": len(likely_eligible),
            "possibly_eligible_count": len(possibly_eligible),
            "not_eligible_count": len(not_eligible),
            "organisation_only_count": len(organisation_only),
            "auto_rules_mode": auto_mode,
            "ml_rules_mode": ml_mode,
            "conservative_rules_mode": cons_mode,
            "has_rule_set_matches": any(
                x["has_verified_rule_set"] for x in (*eligible, *likely_eligible, *possibly_eligible)
            ),
            "state": canon_state,
            "age": int(user_age) if user_age is not None and user_age.is_integer() else user_age,
            "source": "myscheme_api",
        },
        "verify_note": VERIFY_NOTE,
    }
