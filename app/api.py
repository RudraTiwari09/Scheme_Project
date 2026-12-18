"""Stateless FastAPI backend for the Indian Government Scheme Eligibility Explorer."""

import json
from pathlib import Path
import sqlite3
import sys
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEME_DB_DIR = PROJECT_ROOT / "scheme_db"
VARIABLES_PATH = SCHEME_DB_DIR / "variables.json"
DB_PATH = SCHEME_DB_DIR / "data" / "schemes.db"
STATIC_DIR = Path(__file__).resolve().parent / "static"

sys.path.insert(0, str(SCHEME_DB_DIR))
sys.path.insert(0, str(SCHEME_DB_DIR / "src"))
from doc_loader import load_scheme_documents  # noqa: E402
from engine import STATE_ALIASES, evaluate_profile  # noqa: E402

PRELIMINARY_DISCLAIMER = (
    "Preliminary check only. Final eligibility is determined by the official scheme portal "
    "and verifying authority. Always verify current guidelines before applying."
)


class EvaluateRequest(BaseModel):
    profile: dict[str, Any] = Field(default_factory=dict)


def _load_variables() -> dict[str, Any]:
    return json.loads(VARIABLES_PATH.read_text(encoding="utf-8"))


def _get_pilot_states(db_path: Path = DB_PATH) -> tuple[list[str], list[str]]:
    resolved = db_path.resolve()
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT DISTINCT s.state, s.state_code
            FROM scheme_rule_sets r
            JOIN schemes s ON s.id = r.scheme_id
            WHERE r.rule_version = 1
              AND LOWER(s.level) != 'central'
              AND s.state_code IS NOT NULL
              AND UPPER(s.state_code) != 'ALL'
            ORDER BY s.state
            """
        ).fetchall()
        names = [r["state"] or r["state_code"] for r in rows]
        codes = [r["state_code"] for r in rows]
        return names, codes
    finally:
        conn.close()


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

        elif vtype == "number":
            if isinstance(raw_val, bool):
                raise HTTPException(status_code=400, detail=f"Field '{key}' must be a number.")
            if isinstance(raw_val, (int, float)):
                cleaned[key] = float(raw_val)
            elif isinstance(raw_val, str):
                try:
                    cleaned[key] = float(raw_val.strip())
                except ValueError:
                    raise HTTPException(status_code=400, detail=f"Field '{key}' must be a valid number.")
            else:
                raise HTTPException(status_code=400, detail=f"Field '{key}' must be a number.")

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
                val_str = STATE_ALIASES.get(val_str.lower(), val_str)
            allowed = {item["value"] for item in (spec.get("allowed_values") or [])}
            if allowed and val_str not in allowed:
                raise HTTPException(
                    status_code=400,
                    detail=f"Field '{key}' value '{val_str}' is not in allowed values {sorted(allowed)}.",
                )
            cleaned[key] = val_str

        else:
            cleaned[key] = str(raw_val).strip() or None

    return cleaned


app = FastAPI(title="Indian Government Scheme Eligibility API", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
@app.get("/results")
@app.get("/schemes/{scheme_id}/documents")
def serve_index(scheme_id: int | None = None) -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/schemes/{scheme_id}/documents")
def get_scheme_documents_api(scheme_id: int) -> dict[str, Any]:
    payload = load_scheme_documents(scheme_id, db_path=str(DB_PATH))
    if payload is None:
        raise HTTPException(status_code=404, detail=f"Scheme id={scheme_id} not found.")
    return payload


@app.get("/api/schema")
def get_schema() -> dict[str, Any]:
    data = _load_variables()
    all_vars = data.get("variables", [])
    core = [v for v in all_vars if v.get("tier") == "core"]
    conditional = [v for v in all_vars if v.get("tier") == "conditional"]
    pilot_names, pilot_codes = _get_pilot_states(DB_PATH)
    return {
        "version": data.get("version", 1),
        "core": core,
        "conditional": conditional,
        "pilot_states_with_state_schemes": pilot_names,
        "pilot_state_codes_with_state_schemes": pilot_codes,
    }


@app.post("/api/evaluate")
def post_evaluate(req: EvaluateRequest) -> dict[str, Any]:
    data = _load_variables()
    cleaned_profile = _coerce_and_validate_profile(req.profile, data.get("variables", []))
    result = evaluate_profile(cleaned_profile, db_path=str(DB_PATH))
    result["preliminary_disclaimer"] = PRELIMINARY_DISCLAIMER
    return result
