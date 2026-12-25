"""Stateless FastAPI backend for the Indian Government Scheme Eligibility Explorer."""

from pathlib import Path
import json
import sys
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEME_DB_DIR = PROJECT_ROOT / "scheme_db"
DB_PATH = SCHEME_DB_DIR / "data" / "schemes.db"
STATIC_DIR = Path(__file__).resolve().parent / "static"
I18N_DIR = PROJECT_ROOT / "i18n"

sys.path.insert(0, str(SCHEME_DB_DIR))
sys.path.insert(0, str(SCHEME_DB_DIR / "src"))
from app.catalog import get_catalog_filters, get_catalog_scheme, query_catalog_schemes
from app.matcher import evaluate_myscheme_profile, get_available_states
from app.states import normalize_state_name
from src.docs.engine import BUCKETS as DOC_BUCKETS, evaluate_doc_unlock
from src.docs.parse import load_doc_master
import sqlite3

_DOC_MASTER_CACHE: list[dict[str, Any]] | None = None
_DOC_REQ_CACHE: dict[str, dict[str, Any]] | None = None
_DOC_META_CACHE: dict[str, dict[str, Any]] | None = None


def _get_doc_master_cached() -> list[dict[str, Any]]:
    global _DOC_MASTER_CACHE
    if _DOC_MASTER_CACHE is None:
        _DOC_MASTER_CACHE = load_doc_master()
    return _DOC_MASTER_CACHE


def _get_doc_reqs_and_meta(db_path: Path = DB_PATH) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    global _DOC_REQ_CACHE, _DOC_META_CACHE
    if _DOC_REQ_CACHE is None or _DOC_META_CACHE is None:
        conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            reqs: dict[str, dict[str, Any]] = {}
            for r in conn.execute("SELECT * FROM scheme_doc_requirements").fetchall():
                reqs[r["slug"]] = {
                    "nodes": json.loads(r["nodes_json"]),
                    "trivial": json.loads(r["trivial_json"]),
                    "unrecognised": json.loads(r["unrecognised_json"]),
                    "ambiguous": json.loads(r["ambiguous_json"]),
                    "vague_tail": bool(r["vague_tail"]),
                    "status": r["status"],
                }
            meta: dict[str, dict[str, Any]] = {}
            for r in conn.execute(
                "SELECT slug, name_hi, documents_text_hi, translation_status FROM myscheme_schemes WHERE source='myscheme_api'"
            ).fetchall():
                meta[r["slug"]] = {
                    "name_hi": r["name_hi"] or "",
                    "documents_text_hi": r["documents_text_hi"] or "",
                    "translation_status": r["translation_status"] or "",
                }
        finally:
            conn.close()
        _DOC_REQ_CACHE = reqs
        _DOC_META_CACHE = meta
    return _DOC_REQ_CACHE, _DOC_META_CACHE


class DocUnlockRequest(BaseModel):
    profile: dict[str, Any] = Field(default_factory=dict)
    held: list[str] = Field(default_factory=list)
    bucket: str = "ready"
    page: int = 1
    page_size: int = 20
    strong_only: bool = False
    lang: str = "en"

PRELIMINARY_DISCLAIMER = (
    "Preliminary check based on state and published age range only. "
    "Read the eligibility text and verify on myScheme before applying."
)


class EvaluateRequest(BaseModel):
    profile: dict[str, Any] = Field(default_factory=dict)


def _build_generic_form_fields(db_path: Path = DB_PATH) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    state_info = get_available_states(db_path)
    state_options = [{"value": s, "label": s} for s in state_info["states"]]

    core_fields: list[dict[str, Any]] = [
        {
            "name": "state",
            "label": "State or Union Territory of residence",
            "type": "enum",
            "unit": None,
            "allowed_values": state_options,
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": False,
            "required": True,
            "help_text": "Select your state or union territory. Central / All-India schemes are included automatically.",
        },
        {
            "name": "age",
            "label": "Age in completed years",
            "type": "integer",
            "unit": "years",
            "allowed_values": None,
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": False,
            "required": True,
            "help_text": "Enter your current age in whole years.",
        },
        {
            "name": "gender",
            "label": "Gender",
            "type": "enum",
            "unit": None,
            "allowed_values": [
                {"value": "female", "label": "Female"},
                {"value": "male", "label": "Male"},
                {"value": "transgender", "label": "Transgender"},
                {"value": "other", "label": "Other"},
            ],
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": False,
            "required": True,
            "help_text": "Select your gender as recorded on official identity documents.",
        },
        {
            "name": "annual_family_income",
            "label": "Annual family income",
            "type": "integer",
            "unit": "INR/year",
            "allowed_values": None,
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": True,
            "required": False,
            "help_text": "Optional combined annual household income in INR.",
        },
        {
            "name": "occupation",
            "label": "Primary occupation",
            "type": "enum",
            "unit": None,
            "allowed_values": [
                {"value": "farmer", "label": "Farmer / Agriculture"},
                {"value": "student", "label": "Student"},
                {"value": "salaried", "label": "Salaried / Wage Worker"},
                {"value": "self_employed", "label": "Self-Employed / Business"},
                {"value": "unemployed", "label": "Unemployed"},
                {"value": "homemaker", "label": "Homemaker"},
                {"value": "retired", "label": "Retired"},
                {"value": "other", "label": "Other"},
            ],
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": True,
            "required": False,
            "help_text": "Optional primary occupation.",
        },
        {
            "name": "social_category",
            "label": "Social category",
            "type": "enum",
            "unit": None,
            "allowed_values": [
                {"value": "General", "label": "General"},
                {"value": "OBC", "label": "OBC"},
                {"value": "SC", "label": "Scheduled Caste (SC)"},
                {"value": "ST", "label": "Scheduled Tribe (ST)"},
                {"value": "EWS", "label": "EWS"},
            ],
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": True,
            "required": False,
            "help_text": "Optional official caste/community category.",
        },
        {
            "name": "disability",
            "label": "Person with disability (PwD)?",
            "type": "boolean",
            "unit": None,
            "allowed_values": None,
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": True,
            "required": False,
            "help_text": "Optional disability status.",
        },
        {
            "name": "minority_status",
            "label": "Do you belong to a notified minority community?",
            "type": "boolean",
            "unit": None,
            "allowed_values": None,
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": True,
            "required": False,
            "help_text": "Optional minority community status.",
        },
        {
            "name": "student_status",
            "label": "Are you currently a student?",
            "type": "boolean",
            "unit": None,
            "allowed_values": None,
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": True,
            "required": False,
            "help_text": "Optional student status.",
        },
        {
            "name": "is_bpl",
            "label": "BPL card / Below Poverty Line status?",
            "type": "boolean",
            "unit": None,
            "allowed_values": None,
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": True,
            "required": False,
            "help_text": "Optional BPL household status.",
        },
        {
            "name": "residence_area",
            "label": "Area of residence (Rural / Urban)",
            "type": "enum",
            "unit": None,
            "allowed_values": [
                {"value": "rural", "label": "Rural"},
                {"value": "urban", "label": "Urban"},
            ],
            "tier": "core",
            "show_if": None,
            "allow_prefer_not_to_say": True,
            "required": False,
            "help_text": "Optional rural or urban residence.",
        },
    ]

    # Shown ONLY in a "Refine results" step when a scheme with verified rule sets is in the results.
    refine_fields: list[dict[str, Any]] = [
        {
            "name": "jsy_state_tier",
            "label": "JSY state tier (Low / High Performing State)",
            "type": "enum",
            "allowed_values": [
                {"value": "LPS", "label": "Low Performing State (LPS)"},
                {"value": "HPS", "label": "High Performing State (HPS)"},
            ],
            "allow_prefer_not_to_say": True,
        },
        {
            "name": "trained_in_compost_production",
            "label": "Have you completed training in compost production?",
            "type": "boolean",
            "allow_prefer_not_to_say": True,
        },
        {
            "name": "intends_to_resell_subsidy_inputs",
            "label": "Do you intend to resell any government-subsidized agricultural inputs?",
            "type": "boolean",
            "allow_prefer_not_to_say": True,
        },
    ]

    return core_fields, refine_fields, state_info


def _coerce_and_validate_profile(raw_profile: dict[str, Any], var_list: list[dict[str, Any]]) -> dict[str, Any]:
    var_map = {v["name"]: v for v in var_list}
    cleaned: dict[str, Any] = {}

    for key, raw_val in raw_profile.items():
        if key not in var_map:
            continue
        if raw_val is None:
            cleaned[key] = None
            continue
        if isinstance(raw_val, str) and raw_val.strip() in ("", "prefer_not_to_say"):
            cleaned[key] = None
            continue

        spec = var_map[key]
        vtype = spec["type"]

        if vtype == "integer":
            if isinstance(raw_val, bool):
                raise HTTPException(status_code=400, detail=f"Field '{key}' must be an integer.")
            if isinstance(raw_val, int):
                cleaned[key] = raw_val
            elif isinstance(raw_val, str):
                try:
                    cleaned[key] = int(raw_val.strip())
                except ValueError:
                    raise HTTPException(status_code=400, detail=f"Field '{key}' must be a valid integer.")
            else:
                raise HTTPException(status_code=400, detail=f"Field '{key}' must be an integer.")

        elif vtype == "boolean":
            if isinstance(raw_val, bool):
                cleaned[key] = raw_val
            elif isinstance(raw_val, str):
                low = raw_val.strip().lower()
                if low in ("true", "1", "yes"):
                    cleaned[key] = True
                elif low in ("false", "0", "no"):
                    cleaned[key] = False
                else:
                    raise HTTPException(status_code=400, detail=f"Field '{key}' must be true or false.")
            else:
                raise HTTPException(status_code=400, detail=f"Field '{key}' must be a boolean.")

        elif vtype == "enum":
            if not isinstance(raw_val, str):
                raise HTTPException(status_code=400, detail=f"Field '{key}' must be a string enum value.")
            val_str = raw_val.strip()
            if key == "state":
                canon, _ = normalize_state_name(val_str)
                val_str = canon or val_str
            allowed = {item["value"] for item in (spec.get("allowed_values") or [])}
            if allowed and val_str not in allowed:
                raise HTTPException(
                    status_code=400,
                    detail=f"Field '{key}' value '{val_str}' is not in allowed values.",
                )
            cleaned[key] = val_str

        else:
            cleaned[key] = str(raw_val).strip() or None

    return cleaned


app = FastAPI(title="Indian Government Scheme Eligibility API", version="2.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_landing() -> FileResponse:
    return FileResponse(STATIC_DIR / "landing.html")


@app.get("/en")
@app.get("/hi")
@app.get("/results")
@app.get("/catalog")
@app.get("/catalog/{slug}")
@app.get("/catalog/{slug}/checklist")
def serve_index(slug: str | None = None) -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/i18n/{lang}")
def get_i18n_bundle(lang: str) -> dict[str, Any]:
    if lang not in ("en", "hi"):
        raise HTTPException(status_code=404, detail=f"Unsupported language '{lang}'.")
    bundle_path = I18N_DIR / f"{lang}.json"
    if not bundle_path.exists():
        raise HTTPException(status_code=404, detail=f"Missing i18n bundle for '{lang}'.")
    return json.loads(bundle_path.read_text(encoding="utf-8"))


@app.get("/api/glossary/hi")
def get_glossary_hi() -> dict[str, str]:
    g_path = PROJECT_ROOT / "data" / "glossary_hi.json"
    if not g_path.exists():
        return {}
    return json.loads(g_path.read_text(encoding="utf-8"))


@app.get("/api/catalog/filters")
def get_catalog_filters_api() -> dict[str, Any]:
    return get_catalog_filters(db_path=DB_PATH)


@app.get("/api/catalog/schemes")
def list_catalog_schemes_api(
    state: str = "",
    category: str = "",
    level: str = "",
    ministry: str = "",
    q: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    return query_catalog_schemes(
        state=state,
        category=category,
        level=level,
        ministry=ministry,
        q=q,
        page=page,
        page_size=page_size,
        db_path=DB_PATH,
    )


@app.get("/api/catalog/schemes/{slug}")
def get_catalog_scheme_api(slug: str) -> dict[str, Any]:
    rec = get_catalog_scheme(slug, db_path=DB_PATH)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Scheme slug='{slug}' not found.")
    return rec


@app.get("/api/schema")
def get_schema() -> dict[str, Any]:
    core, refine_fields, state_info = _build_generic_form_fields(DB_PATH)
    filters = get_catalog_filters(db_path=DB_PATH)
    return {
        "version": 2,
        "total_schemes": filters["total_schemes"],
        "core": core,
        "conditional": [],
        "refine_fields": refine_fields,
        "states": state_info["states"],
        "unmatched_states": state_info["unmatched_states"],
    }


@app.post("/api/evaluate")
def post_evaluate(req: EvaluateRequest) -> dict[str, Any]:
    core, refine_fields, _ = _build_generic_form_fields(DB_PATH)
    cleaned_profile = _coerce_and_validate_profile(req.profile, core + refine_fields)
    result = evaluate_myscheme_profile(cleaned_profile, db_path=DB_PATH)
    result["preliminary_disclaimer"] = PRELIMINARY_DISCLAIMER
    return result


@app.get("/api/doc_master")
def get_doc_master_api() -> dict[str, Any]:
    master = _get_doc_master_cached()
    items = [
        {
            "id": e["id"],
            "category": e["category"],
            "kind": e["kind"],
            "name_en": e["name_en"],
            "name_hi": e["name_hi"],
            "how_to_get_en": e.get("how_to_get_en") or "",
            "how_to_get_hi": e.get("how_to_get_hi") or "",
        }
        for e in master
        if not e.get("is_generic") and e.get("kind") == "document"
    ]
    return {"documents": items}


@app.post("/api/doc_unlock")
def post_doc_unlock(req: DocUnlockRequest) -> dict[str, Any]:
    master = _get_doc_master_cached()
    valid_ids = {e["id"] for e in master if e.get("kind") == "document" and not e.get("is_generic")}
    for hid in req.held:
        if not isinstance(hid, str) or hid not in valid_ids:
            raise HTTPException(status_code=400, detail="Invalid held document id.")
    if req.bucket not in DOC_BUCKETS:
        raise HTTPException(status_code=400, detail="Invalid bucket name.")
    if req.lang not in ("en", "hi"):
        raise HTTPException(status_code=400, detail="Invalid language.")
    if req.page < 1:
        raise HTTPException(status_code=400, detail="Page must be >= 1.")

    core, refine_fields, _ = _build_generic_form_fields(DB_PATH)
    cleaned_profile = _coerce_and_validate_profile(req.profile, core + refine_fields)
    # Recompute eligibility candidates server-side using the exact same matcher
    eval_res = evaluate_myscheme_profile(cleaned_profile, db_path=DB_PATH)
    candidates = eval_res["eligible"] + eval_res["likely_eligible"] + eval_res["possibly_eligible"]
    reqs, meta_map = _get_doc_reqs_and_meta(DB_PATH)
    for c in candidates:
        m = meta_map.get(c["slug"])
        if m:
            c["name_hi"] = m["name_hi"]
            c["documents_text_hi"] = m["documents_text_hi"]
            c["translation_status"] = m["translation_status"]

    return evaluate_doc_unlock(
        candidates,
        reqs,
        req.held,
        profile=cleaned_profile,
        master=master,
        strong_only=req.strong_only,
        lang=req.lang,
        bucket=req.bucket,
        page=req.page,
        page_size=20,
    )


class VoiceParseRequest(BaseModel):
    transcript: Any = None
    lang: str = "hi"
    asr_confidence: float | None = None


@app.post("/api/voice_parse")
def post_voice_parse(req: VoiceParseRequest) -> dict[str, Any]:
    if not isinstance(req.transcript, str):
        raise HTTPException(status_code=400, detail="transcript must be a string.")
    if len(req.transcript) > 1000:
        raise HTTPException(status_code=400, detail="transcript exceeds 1000 characters.")
    if req.lang not in ("hi", "en"):
        raise HTTPException(status_code=400, detail="lang must be 'hi' or 'en'.")
    from src.voice.extract import parse_voice_transcript

    return parse_voice_transcript(
        req.transcript,
        lang=req.lang,
        asr_confidence=req.asr_confidence,
    )


class WarningReportRequest(BaseModel):
    slug: str = Field(min_length=1, max_length=200)
    var: str = Field(default="", max_length=64)
    op: str = Field(default="", max_length=32)
    note: str = Field(default="", max_length=300)


@app.post("/api/report_wrong")
def post_report_wrong(req: WarningReportRequest) -> dict[str, Any]:
    """Store anonymous warning feedback (scheme slug/rule ONLY — never any user profile)."""
    from datetime import datetime, timezone

    out_path = PROJECT_ROOT / "data" / "warning_reports.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "slug": req.slug.strip(),
        "var": req.var.strip(),
        "op": req.op.strip(),
        "note": req.note.strip(),
        "reported_at": datetime.now(timezone.utc).isoformat(),
    }
    with out_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return {"ok": True}
