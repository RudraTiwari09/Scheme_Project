"""Import hand-pasted myScheme blocks from import/raw_pastes.txt into schemes.db and scheme.db.

Follows Steps 1-3:
1. Parse =====URL: <url> ===== blocks verbatim -> schemes.db (source='myscheme_manual', verified=0).
2. Extract v2 document lists -> docs_pipeline/scheme.db via docs_pipeline/import_pilot.py.
3. Convert eligibility + exclusions into scheme_rule_sets using only scheme_db/variables.json;
   flag vague conditions to needs_human_check and list unmapped variables in data/new_variables.md.
"""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent  # scheme_db/
REPO_DIR = ROOT_DIR.parent
DEFAULT_PASTE_PATH = ROOT_DIR / "import" / "raw_pastes.txt"
ALT_PASTE_PATH = REPO_DIR / "import" / "raw_pastes.txt"
DEFAULT_SCHEMES_DB = ROOT_DIR / "data" / "schemes.db"
DEFAULT_DOCS_DB = REPO_DIR / "docs_pipeline" / "scheme.db"
VARIABLES_PATH = ROOT_DIR / "variables.json"
NEW_VARS_MD_PATH = ROOT_DIR / "data" / "new_variables.md"
IMPORT_PILOT_PATH = REPO_DIR / "docs_pipeline" / "import_pilot.py"

URL_MARKER_RE = re.compile(r"^={3,}\s*URL:\s*(\S+)\s*={3,}\s*$", re.IGNORECASE)

SECTION_MAP = {
    "details": "description",
    "description": "description",
    "benefits": "benefits",
    "eligibility": "eligibility",
    "exclusions": "exclusions",
    "application process": "application_process",
    "documents required": "documents_text",
    "faqs": "faqs",
    "frequently asked questions": "faqs",
}

STATE_NAME_TO_CODE = {
    "meghalaya": ("Meghalaya", "ML"),
    "assam": ("Assam", "AS"),
    "delhi": ("Delhi", "DL"),
    "nct of delhi": ("Delhi", "DL"),
    "karnataka": ("Karnataka", "KA"),
    "maharashtra": ("Maharashtra", "MH"),
    "uttar pradesh": ("Uttar Pradesh", "UP"),
    "tamil nadu": ("Tamil Nadu", "OTHER"),
    "kerala": ("Kerala", "OTHER"),
    "rajasthan": ("Rajasthan", "OTHER"),
    "gujarat": ("Gujarat", "OTHER"),
    "bihar": ("Bihar", "OTHER"),
    "west bengal": ("West Bengal", "OTHER"),
    "odisha": ("Odisha", "OTHER"),
    "madhya pradesh": ("Madhya Pradesh", "OTHER"),
    "punjab": ("Punjab", "OTHER"),
    "haryana": ("Haryana", "OTHER"),
    "telangana": ("Telangana", "OTHER"),
    "andhra pradesh": ("Andhra Pradesh", "OTHER"),
}

VAGUE_PATTERN = re.compile(
    r"(as decided by|at the discretion of|subject to availability|"
    r"as per (?:the )?(?:authority|norms|guidelines|committee)|"
    r"determined by (?:the )?authority|competent authority)",
    re.IGNORECASE,
)

NEW_VAR_HINTS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\bdisabilit|\bdivyang|\bpwd\b", re.I), "has_disability / disability_percentage", "boolean / integer"),
    (re.compile(r"\bwidow\b|\bmarital status\b|\bmarried\b|\bunmarried\b", re.I), "marital_status", "enum"),
    (re.compile(r"\bpregnant\b|\blactating\b", re.I), "is_pregnant_or_lactating", "boolean"),
    (re.compile(r"\bclass\s*\d+|\bmarks\b|\bpercentage\b|\bschool\b|\bcollege\b", re.I), "education_level / marks_percentage", "enum / number"),
    (re.compile(r"\bbank account\b|\baadhaar\b", re.I), "has_bank_account / has_aadhaar", "boolean"),
]


def _load_import_pilot():
    spec = importlib.util.spec_from_file_location("import_pilot", IMPORT_PILOT_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def parse_raw_pastes(text: str) -> list[dict[str, Any]]:
    """Parse =====URL: <url> ===== blocks verbatim without guessing absent fields."""
    blocks: list[tuple[str, list[str]]] = []
    current_url: str | None = None
    current_lines: list[str] = []

    for line in text.splitlines():
        m = URL_MARKER_RE.match(line.strip())
        if m:
            if current_url is not None:
                blocks.append((current_url, current_lines))
            current_url = m.group(1).strip()
            current_lines = []
        elif current_url is not None:
            current_lines.append(line)

    if current_url is not None:
        blocks.append((current_url, current_lines))

    parsed: list[dict[str, Any]] = []
    for url, lines in blocks:
        sections: dict[str, list[str]] = {}
        header_lines: list[str] = []
        active_sec: str | None = None

        for ln in lines:
            stripped = ln.strip().rstrip(":").lower()
            if stripped in SECTION_MAP:
                active_sec = SECTION_MAP[stripped]
                sections.setdefault(active_sec, [])
            elif active_sec is None:
                if ln.strip():
                    header_lines.append(ln.strip())
            else:
                sections[active_sec].append(ln)

        name = None
        ministry = None
        category = None
        explicit_state = None
        explicit_level = None

        for hl in header_lines:
            low = hl.lower()
            if low.startswith("ministry:"):
                ministry = hl.split(":", 1)[1].strip() or None
            elif low.startswith("category:"):
                category = hl.split(":", 1)[1].strip() or None
            elif low.startswith("state:"):
                explicit_state = hl.split(":", 1)[1].strip() or None
            elif low.startswith("level:"):
                explicit_level = hl.split(":", 1)[1].strip() or None
            elif name is None:
                name = hl

        sec_text = {
            k: "\n".join(v).strip() or None for k, v in sections.items()
        }
        full_blob = "\n".join(
            [t for t in [name, ministry, explicit_state, explicit_level, *sec_text.values()] if t]
        )

        state_val, state_code, level_val = _resolve_state_and_level(
            explicit_level, explicit_state, ministry, full_blob
        )

        parsed.append(
            {
                "source_url": url,
                "name": name or url,
                "level": level_val,
                "state": state_val,
                "state_code": state_code,
                "ministry": ministry,
                "category": category,
                "description": sec_text.get("description"),
                "benefits": sec_text.get("benefits"),
                "eligibility": sec_text.get("eligibility"),
                "exclusions": sec_text.get("exclusions"),
                "application_process": sec_text.get("application_process"),
                "documents_text": sec_text.get("documents_text"),
                "faqs": sec_text.get("faqs"),
            }
        )
    return parsed


def _resolve_state_and_level(
    explicit_level: str | None,
    explicit_state: str | None,
    ministry: str | None,
    full_blob: str,
) -> tuple[str, str | None, str]:
    if explicit_state and explicit_state.lower() not in ("national", "central", "all india"):
        code = STATE_NAME_TO_CODE.get(explicit_state.lower(), (explicit_state, "OTHER"))[1]
        return explicit_state, code, explicit_level or "State"

    if explicit_level and explicit_level.lower() == "central":
        return "national", None, "Central"

    low_blob = full_blob.lower()
    for key, (proper_name, code) in STATE_NAME_TO_CODE.items():
        if re.search(rf"\b(?:resident|domicile|state)\s+of\s+{re.escape(key)}\b|\bgovernment\s+of\s+{re.escape(key)}\b", low_blob):
            return proper_name, code, "State"

    if (
        (explicit_state and explicit_state.lower() in ("national", "central", "all india"))
        or (ministry and "ministry" in ministry.lower())
        or re.search(r"\b(?:central scheme|government of india|union government)\b", low_blob)
    ):
        return "national", None, "Central"

    return "national", None, explicit_level or "Central"


def extract_v2_documents(
    scheme_id: int,
    state: str,
    source_url: str,
    documents_text: str | None,
    applicant_level: str | None = None,
) -> dict[str, Any]:
    """Extract v2 document record (supporting_documents, forms, identifiers) from raw text."""
    if not documents_text or not documents_text.strip():
        return {
            "scheme_id": scheme_id,
            "state": state,
            "source_url": source_url,
            "source_type": "scheme_page",
            "supporting_documents": [],
            "forms": [],
            "identifiers": [],
            "evidence_snippet": None,
            "confidence": "high",
            "needs_review": True,
            "applicant_level": applicant_level,
            "notes": "No documents text provided in pasted block.",
        }

    supporting_documents: list[dict[str, Any]] = []
    forms: list[str] = []
    identifiers: list[str] = []

    raw_lines = [ln.strip() for ln in documents_text.splitlines() if ln.strip()]
    for ln in raw_lines:
        item = re.sub(r"^(?:[-•*]|\d+[.)])\s*", "", ln).strip()
        if not item:
            continue
        low = item.lower()
        cond_match = re.search(r"\(([^)]+)\)|\b(if applicable|where applicable|for [^,;]+)\b", item, re.I)
        condition = cond_match.group(1) or cond_match.group(2) if cond_match else None

        if "form" in low or "declaration" in low:
            forms.append(item)
        elif re.search(r"(registration|account|reference|id)\s*(number|no)|rch\s*id", low):
            identifiers.append(item)
        else:
            supporting_documents.append(
                {
                    "name": item,
                    "requirement": "conditional" if condition else "required",
                    "condition": condition,
                }
            )

    words = documents_text.strip().split()
    snippet = " ".join(words[:24]) if words else None

    return {
        "scheme_id": scheme_id,
        "state": state,
        "source_url": source_url,
        "source_type": "scheme_page",
        "supporting_documents": supporting_documents,
        "forms": forms,
        "identifiers": identifiers,
        "evidence_snippet": snippet,
        "confidence": "medium",
        "needs_review": False,
        "applicant_level": applicant_level,
        "notes": "Extracted deterministically from raw_pastes.txt.",
    }


def _split_sentences(text: str | None) -> list[str]:
    if not text:
        return []
    parts: list[str] = []
    for ln in text.splitlines():
        cleaned = re.sub(r"^(?:[-•*]|\d+[.)])\s*", "", ln).strip()
        if not cleaned:
            continue
        for sent in re.split(r"(?<=[.!?])\s+", cleaned):
            s = sent.strip()
            if s:
                parts.append(s)
    return parts


def _convert_sentence_to_leaves(
    sentence: str,
    prefix: str,
    idx: int,
    var_names: set[str],
    state_code: str | None,
) -> tuple[list[dict[str, Any]], list[str], list[tuple[str, str, str]]]:
    """Convert one eligibility/exclusion sentence into rule leaves, human-check notes, and new-var hints."""
    rid = f"{prefix}{idx}"
    leaves: list[dict[str, Any]] = []
    human_checks: list[str] = []
    new_vars: list[tuple[str, str, str]] = []

    if VAGUE_PATTERN.search(sentence):
        human_checks.append(f"[{rid}] Vague condition: {sentence}")
        leaves.append(
            {
                "id": rid,
                "kind": "vague_authority",
                "field": None,
                "op": None,
                "value": None,
                "source_quote": sentence,
                "fail_reason_plain": f"Requires authority verification: {sentence}",
                "unknown_reason_plain": f"Requires human/authority verification: {sentence}",
            }
        )
        return leaves, human_checks, new_vars

    low = sentence.lower()

    # Age patterns
    m_between = re.search(r"\bage\b.*?\bbetween\s+(\d+)\s+(?:and|to|-)\s+(\d+)", low)
    if m_between and "age" in var_names:
        lo, hi = int(m_between.group(1)), int(m_between.group(2))
        leaves.append({
            "id": f"{rid}a", "kind": "evaluable", "field": "age", "op": ">=", "value": lo,
            "source_quote": sentence,
            "fail_reason_plain": f"Applicant age must be at least {lo} years.",
            "unknown_reason_plain": f"Confirm your age to check the minimum {lo}-year requirement.",
        })
        leaves.append({
            "id": f"{rid}b", "kind": "evaluable", "field": "age", "op": "<=", "value": hi,
            "source_quote": sentence,
            "fail_reason_plain": f"Applicant age must not exceed {hi} years.",
            "unknown_reason_plain": f"Confirm your age to check the maximum {hi}-year limit.",
        })
        return leaves, human_checks, new_vars

    m_min_age = re.search(r"(?:age|aged)\s*(?:of\s*)?(?:at least|minimum|>=|above|over)\s*(\d+)|(\d+)\s*years\s*(?:or above|and above|or older)", low)
    if m_min_age and "age" in var_names:
        age_val = int(m_min_age.group(1) or m_min_age.group(2))
        leaves.append({
            "id": rid, "kind": "evaluable", "field": "age", "op": ">=", "value": age_val,
            "source_quote": sentence,
            "fail_reason_plain": f"Applicant must be at least {age_val} years old.",
            "unknown_reason_plain": f"Confirm your age to check the {age_val}-year minimum requirement.",
        })
        return leaves, human_checks, new_vars

    # Income ceiling
    m_inc = re.search(r"(?:annual|family|household)\s+income.*?(?:below|less than|up to|not exceed|<=)\s*(?:rs\.?|inr)?\s*([\d,]+)", low)
    if m_inc and "annual_family_income" in var_names:
        inc = int(m_inc.group(1).replace(",", ""))
        leaves.append({
            "id": rid, "kind": "evaluable", "field": "annual_family_income", "op": "<=", "value": inc,
            "source_quote": sentence,
            "fail_reason_plain": f"Annual family income must not exceed INR {inc}.",
            "unknown_reason_plain": f"Provide annual family income to verify the INR {inc} limit.",
        })
        return leaves, human_checks, new_vars

    # Gender
    if re.search(r"\b(women|woman|female|girl)\b", low) and "gender" in var_names:
        leaves.append({
            "id": rid, "kind": "evaluable", "field": "gender", "op": "==", "value": "female",
            "source_quote": sentence,
            "fail_reason_plain": "This scheme is only for female applicants.",
            "unknown_reason_plain": "Confirm your gender to check eligibility.",
        })
        return leaves, human_checks, new_vars

    # BPL
    if re.search(r"\bbpl\b|below poverty line", low) and "is_bpl" in var_names:
        leaves.append({
            "id": rid, "kind": "evaluable", "field": "is_bpl", "op": "==", "value": True,
            "source_quote": sentence,
            "fail_reason_plain": "Applicant household must hold BPL status.",
            "unknown_reason_plain": "Confirm whether your household has BPL status.",
        })
        return leaves, human_checks, new_vars

    # Occupation
    for kw, occ_val in (("farmer", "farmer"), ("student", "student"), ("unemployed", "unemployed")):
        if re.search(rf"\b{kw}s?\b", low) and "occupation" in var_names:
            leaves.append({
                "id": rid, "kind": "evaluable", "field": "occupation", "op": "==", "value": occ_val,
                "source_quote": sentence,
                "fail_reason_plain": f"Applicant occupation must be {occ_val}.",
                "unknown_reason_plain": f"Confirm your occupation to check {occ_val} eligibility.",
            })
            return leaves, human_checks, new_vars

    # State residency
    if state_code and re.search(r"\b(resident|domicile)\b", low) and "state" in var_names:
        leaves.append({
            "id": rid, "kind": "evaluable", "field": "state", "op": "==", "value": state_code,
            "source_quote": sentence,
            "fail_reason_plain": "Applicant must reside in the scheme's target state.",
            "unknown_reason_plain": "Confirm your state of residence.",
        })
        return leaves, human_checks, new_vars

    # Unmapped sentence -> check new_variables hints + flag for human check
    for pat, vname, vtype in NEW_VAR_HINTS:
        if pat.search(sentence):
            new_vars.append((vname, vtype, sentence))
    human_checks.append(f"[{rid}] Unmapped condition (no matching existing variable): {sentence}")
    leaves.append(
        {
            "id": rid,
            "kind": "vague_authority",
            "field": None,
            "op": None,
            "value": None,
            "source_quote": sentence,
            "fail_reason_plain": f"Manual check required: {sentence}",
            "unknown_reason_plain": f"Requires manual eligibility check: {sentence}",
        }
    )
    return leaves, human_checks, new_vars


def build_rule_tree(
    eligibility: str | None,
    exclusions: str | None,
    var_names: set[str],
    state_code: str | None,
) -> tuple[dict[str, Any] | None, list[str], list[tuple[str, str, str]]]:
    """Build ALL/ANY/NONE rule tree from eligibility and exclusions sentences."""
    all_of: list[dict[str, Any]] = []
    none_of: list[dict[str, Any]] = []
    human_checks: list[str] = []
    new_vars: list[tuple[str, str, str]] = []

    for i, sent in enumerate(_split_sentences(eligibility), start=1):
        leaves, hc, nv = _convert_sentence_to_leaves(sent, "E", i, var_names, state_code)
        all_of.extend(leaves)
        human_checks.extend(hc)
        new_vars.extend(nv)

    for i, sent in enumerate(_split_sentences(exclusions), start=1):
        leaves, hc, nv = _convert_sentence_to_leaves(sent, "X", i, var_names, state_code)
        none_of.extend(leaves)
        human_checks.extend(hc)
        new_vars.extend(nv)

    if not all_of and not none_of:
        return None, human_checks, new_vars

    return {"all_of": all_of, "any_of": [], "none_of": none_of}, human_checks, new_vars


def run_import(
    paste_path: Path = DEFAULT_PASTE_PATH,
    schemes_db_path: Path = DEFAULT_SCHEMES_DB,
    docs_db_path: Path = DEFAULT_DOCS_DB,
    variables_path: Path = VARIABLES_PATH,
    new_vars_md_path: Path = NEW_VARS_MD_PATH,
) -> dict[str, Any]:
    """Execute Steps 1-3 on raw_pastes.txt and return summary metrics."""
    if not paste_path.exists() and paste_path == DEFAULT_PASTE_PATH and ALT_PASTE_PATH.exists():
        paste_path = ALT_PASTE_PATH

    raw_text = paste_path.read_text(encoding="utf-8") if paste_path.exists() else ""
    blocks = parse_raw_pastes(raw_text)

    var_data = json.loads(variables_path.read_text(encoding="utf-8"))
    var_names = {v["name"] for v in var_data.get("variables", [])}
    today = date.today().isoformat()

    conn = sqlite3.connect(schemes_db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")

    imported = 0
    skipped_urls: list[str] = []
    docs_found_count = 0
    not_published_count = 0
    rules_created = 0
    needs_human_check: list[dict[str, Any]] = []
    new_vars_needed: list[tuple[str, str, str]] = []
    doc_records: list[dict[str, Any]] = []

    try:
        src_row = conn.execute("SELECT id FROM sources WHERE name = 'myscheme_manual'").fetchone()
        if src_row:
            source_id = int(src_row["id"])
        else:
            cur = conn.execute(
                """INSERT INTO sources (name, base_url, access_method, authorised, notes)
                   VALUES ('myscheme_manual', 'https://www.myscheme.gov.in', 'manual_paste', 0,
                           'Hand-pasted scheme text from import/raw_pastes.txt')"""
            )
            source_id = int(cur.lastrowid)

        max_id = conn.execute("SELECT COALESCE(MAX(id), 0) FROM schemes").fetchone()[0]
        next_id = int(max_id) + 1

        for blk in blocks:
            url = blk["source_url"]
            exists = conn.execute(
                "SELECT id FROM schemes WHERE source_url = ?", (url,)
            ).fetchone()
            if exists:
                skipped_urls.append(url)
                continue

            scheme_id = next_id
            next_id += 1

            blob = json.dumps(blk, sort_keys=True, ensure_ascii=False)
            content_hash = hashlib.sha256(blob.encode("utf-8")).hexdigest()

            conn.execute(
                """INSERT INTO schemes (
                     id, source_id, source_key, name, level, state, state_code,
                     ministry_department, category, description, benefits,
                     eligibility, exclusions, application_process, documents_required,
                     official_url, official_apply_url, source_url, fetched_at,
                     content_hash, status, verified
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', 0)""",
                (
                    scheme_id,
                    source_id,
                    url,
                    blk["name"],
                    blk["level"],
                    blk["state"],
                    blk["state_code"],
                    blk["ministry"],
                    blk["category"],
                    blk["description"],
                    blk["benefits"],
                    blk["eligibility"],
                    blk["exclusions"],
                    blk["application_process"],
                    blk["documents_text"],
                    url,
                    url,
                    url,
                    today,
                    content_hash,
                ),
            )
            if blk["faqs"]:
                conn.execute(
                    "INSERT INTO scheme_faqs (scheme_id, question, answer) VALUES (?, ?, ?)",
                    (scheme_id, "FAQs (raw pasted text)", blk["faqs"]),
                )
            imported += 1

            doc_rec = extract_v2_documents(
                scheme_id=scheme_id,
                state=blk["state"],
                source_url=url,
                documents_text=blk["documents_text"],
            )
            doc_records.append(doc_rec)
            if doc_rec["supporting_documents"] or doc_rec["forms"] or doc_rec["identifiers"]:
                docs_found_count += 1
            else:
                not_published_count += 1

            rule_tree, hc, nv = build_rule_tree(
                blk["eligibility"], blk["exclusions"], var_names, blk["state_code"]
            )
            if rule_tree is not None:
                conn.execute(
                    """INSERT INTO scheme_rule_sets
                       (scheme_id, rule_version, rules_json, source_url, last_verified_at, is_verified, verification_notes)
                       VALUES (?, 1, ?, ?, ?, 0, ?)""",
                    (
                        scheme_id,
                        json.dumps(rule_tree, indent=2, ensure_ascii=False),
                        url,
                        today,
                        "; ".join(hc) if hc else "Auto-converted from raw_pastes.txt; pending human verification.",
                    ),
                )
                rules_created += 1
            if hc:
                needs_human_check.append({"scheme_id": scheme_id, "name": blk["name"], "items": hc})
            new_vars_needed.extend(nv)

        conn.commit()
    finally:
        conn.close()

    if doc_records:
        import_pilot = _load_import_pilot()
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
            json.dump({"records": doc_records}, tf, indent=2, ensure_ascii=False)
            tmp_json_path = Path(tf.name)
        try:
            import_pilot.main(str(docs_db_path), str(tmp_json_path))
        finally:
            tmp_json_path.unlink(missing_ok=True)

    # Deduplicate and write data/new_variables.md if any new variables were identified
    unique_new_vars = list(dict.fromkeys(new_vars_needed))
    if unique_new_vars:
        lines = ["# Proposed New Variables (Not Yet in variables.json)\n"]
        for vname, vtype, quote in unique_new_vars:
            lines.append(f"- `{vname}` ({vtype}) — from: \"{quote}\"")
        new_vars_md_path.parent.mkdir(parents=True, exist_ok=True)
        new_vars_md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "blocks_found": len(blocks),
        "imported": imported,
        "skipped_urls": skipped_urls,
        "docs_found": docs_found_count,
        "not_published": not_published_count,
        "rules_created": rules_created,
        "needs_human_check": needs_human_check,
        "new_variables_needed": unique_new_vars,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Import hand-pasted myScheme blocks.")
    parser.add_argument("--input", type=Path, default=DEFAULT_PASTE_PATH)
    parser.add_argument("--schemes-db", type=Path, default=DEFAULT_SCHEMES_DB)
    parser.add_argument("--docs-db", type=Path, default=DEFAULT_DOCS_DB)
    args = parser.parse_args()
    summary = run_import(args.input, args.schemes_db, args.docs_db)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
