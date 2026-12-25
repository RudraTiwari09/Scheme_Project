"""Form field registry reading directly from app/api.py (never duplicates form definition)."""

from __future__ import annotations

from typing import Any

from app.api import DB_PATH, _build_generic_form_fields

CONCEPT_TO_FIELD: dict[str, str] = {
    "state": "state",
    "age": "age",
    "gender": "gender",
    "annual_family_income": "annual_family_income",
    "occupation": "occupation",
    "social_category": "social_category",
    "ews": "ews",
    "minority": "minority_status",
    "has_disability": "disability",
    "disability_percent": "disability_percent",
    "bpl_status": "is_bpl",
    "marital_status": "marital_status",
    "area_type": "residence_area",
    "land_hectares": "land_hectares",
    "is_student": "student_status",
    "education": "education",
}


def get_form_registry(db_path=DB_PATH) -> dict[str, Any]:
    core, _refine, state_info = _build_generic_form_fields(db_path)
    fields: dict[str, dict[str, Any]] = {}
    for f in core:
        opts = [o["value"] for o in (f.get("allowed_values") or [])] if f.get("allowed_values") else None
        fields[f["name"]] = {
            "id": f["name"],
            "type": f["type"],
            "options": opts,
            "required": bool(f.get("required")),
            "label": f.get("label") or f["name"],
            "label_key": f"field_{f['name']}",
        }

    concept_map: dict[str, str] = {}
    missing_concepts: list[str] = []
    for concept, field_id in CONCEPT_TO_FIELD.items():
        if field_id in fields:
            concept_map[concept] = field_id
        else:
            missing_concepts.append(concept)

    return {
        "fields": fields,
        "states": list(state_info["states"]),
        "concept_map": concept_map,
        "missing_concepts": missing_concepts,
    }
