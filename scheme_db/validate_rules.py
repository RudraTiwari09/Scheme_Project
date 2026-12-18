"""Validate all scheme_rule_sets in schemes.db against scheme_db/variables.json and structural invariants."""

import json
from pathlib import Path
import sqlite3
import sys

ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = ROOT_DIR / "data" / "schemes.db"
VARIABLES_PATH = ROOT_DIR / "variables.json"

VALID_OPS = {"==", "!=", "<", "<=", ">", ">=", "in", "not_in"}
NUMERIC_OPS = {"<", "<=", ">", ">="}
GROUP_KEYS = {"all_of", "any_of", "none_of"}


def _check_value_type(var_spec: dict, op: str, val) -> str | None:
    vtype = var_spec["type"]
    allowed = (
        {a["value"] for a in var_spec["allowed_values"]}
        if var_spec.get("allowed_values") is not None
        else None
    )

    if op in ("in", "not_in"):
        if not isinstance(val, list) or not val:
            return f"Operator '{op}' requires a non-empty list, got {type(val).__name__}"
        for item in val:
            err = _check_scalar_type(vtype, allowed, item)
            if err:
                return err
        return None

    if op in NUMERIC_OPS and vtype not in ("integer", "number"):
        return f"Numeric operator '{op}' invalid for variable type '{vtype}'"

    return _check_scalar_type(vtype, allowed, val)


def _check_scalar_type(vtype: str, allowed: set | None, val) -> str | None:
    if vtype == "integer":
        if isinstance(val, bool) or not isinstance(val, int):
            return f"Expected integer, got {type(val).__name__} ({val!r})"
    elif vtype == "number":
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return f"Expected number, got {type(val).__name__} ({val!r})"
    elif vtype == "boolean":
        if not isinstance(val, bool):
            return f"Expected boolean, got {type(val).__name__} ({val!r})"
    elif vtype == "enum":
        if not isinstance(val, str) or (allowed is not None and val not in allowed):
            return f"Expected enum value in {sorted(allowed or [])}, got {val!r}"
    elif vtype == "string":
        if not isinstance(val, str):
            return f"Expected string, got {type(val).__name__} ({val!r})"
    else:
        return f"Unknown variable type '{vtype}'"
    return None


def _validate_node(
    node,
    scheme_id: int,
    scheme_text_blob: str,
    var_map: dict[str, dict],
    seen_ids: set[str],
    in_none_of: bool,
    errors: list[str],
) -> None:
    if not isinstance(node, dict):
        errors.append(f"Scheme {scheme_id}: rule node must be dict, got {type(node).__name__}")
        return

    if "kind" in node:
        rid = node.get("id")
        if not isinstance(rid, str) or not rid.strip():
            errors.append(f"Scheme {scheme_id}: leaf missing non-empty id")
        elif rid in seen_ids:
            errors.append(f"Scheme {scheme_id}: duplicate leaf id '{rid}'")
        else:
            seen_ids.add(rid)

        kind = node.get("kind")
        if kind not in ("evaluable", "vague_authority"):
            errors.append(f"Scheme {scheme_id} leaf {rid}: invalid kind '{kind}'")
            return

        for req_txt in ("source_quote", "fail_reason_plain", "unknown_reason_plain"):
            val = node.get(req_txt)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"Scheme {scheme_id} leaf {rid}: missing non-empty '{req_txt}'")

        quote = (node.get("source_quote") or "").strip()
        if quote and quote not in scheme_text_blob:
            errors.append(
                f"Scheme {scheme_id} leaf {rid}: source_quote not found verbatim in stored scheme text: {quote!r}"
            )

        if kind == "vague_authority":
            for k in ("field", "op", "value"):
                if node.get(k) is not None:
                    errors.append(f"Scheme {scheme_id} leaf {rid}: vague_authority must have {k}=null")
            return

        field = node.get("field")
        op = node.get("op")
        val = node.get("value")
        if field not in var_map:
            errors.append(f"Scheme {scheme_id} leaf {rid}: unknown field '{field}'")
            return
        if op not in VALID_OPS:
            errors.append(f"Scheme {scheme_id} leaf {rid}: invalid op '{op}'")
            return
        if in_none_of and op in ("!=", "not_in"):
            errors.append(
                f"Scheme {scheme_id} leaf {rid}: none_of must use positive polarity (avoid '{op}')"
            )
        type_err = _check_value_type(var_map[field], op, val)
        if type_err:
            errors.append(f"Scheme {scheme_id} leaf {rid} ({field}): {type_err}")
        return

    keys = set(node.keys())
    if not keys or not keys.issubset(GROUP_KEYS):
        errors.append(f"Scheme {scheme_id}: invalid group keys {sorted(keys)}")
        return
    for gkey in keys:
        children = node[gkey]
        if not isinstance(children, list):
            errors.append(f"Scheme {scheme_id}: group '{gkey}' must be a list")
            continue
        for child in children:
            _validate_node(
                child,
                scheme_id,
                scheme_text_blob,
                var_map,
                seen_ids,
                in_none_of or (gkey == "none_of"),
                errors,
            )


def validate_all(
    db_path: Path = DEFAULT_DB_PATH,
    variables_path: Path = VARIABLES_PATH,
) -> tuple[bool, list[str], int]:
    """Validate all rows in scheme_rule_sets. Returns (ok, errors, count)."""
    var_data = json.loads(variables_path.read_text(encoding="utf-8"))
    var_map = {v["name"]: v for v in var_data["variables"]}

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    errors: list[str] = []
    try:
        rows = conn.execute(
            """
            SELECT r.scheme_id, r.rule_version, r.rules_json,
                   s.name, s.level, s.state, s.tags, s.target_groups,
                   s.description, s.benefits, s.eligibility, s.exclusions, s.application_process
            FROM scheme_rule_sets r
            JOIN schemes s ON s.id = r.scheme_id
            ORDER BY r.scheme_id
            """
        ).fetchall()
        if not rows:
            errors.append("No rows found in scheme_rule_sets.")
            return (False, errors, 0)

        for r in rows:
            sid = int(r["scheme_id"])
            try:
                tree = json.loads(r["rules_json"])
            except json.JSONDecodeError as exc:
                errors.append(f"Scheme {sid}: invalid JSON in rules_json: {exc}")
                continue

            if not isinstance(tree, dict) or set(tree.keys()) != GROUP_KEYS:
                errors.append(
                    f"Scheme {sid}: top-level rules_json must have exact keys {sorted(GROUP_KEYS)}"
                )
                continue

            blob = "\n".join(
                str(r[col] or "")
                for col in (
                    "name",
                    "level",
                    "state",
                    "tags",
                    "target_groups",
                    "description",
                    "benefits",
                    "eligibility",
                    "exclusions",
                    "application_process",
                )
            )
            seen_ids: set[str] = set()
            for gkey in ("all_of", "any_of", "none_of"):
                children = tree[gkey]
                if not isinstance(children, list):
                    errors.append(f"Scheme {sid}: top-level '{gkey}' must be a list")
                    continue
                for child in children:
                    _validate_node(
                        child,
                        sid,
                        blob,
                        var_map,
                        seen_ids,
                        in_none_of=(gkey == "none_of"),
                        errors=errors,
                    )

        return (len(errors) == 0, errors, len(rows))
    finally:
        conn.close()


if __name__ == "__main__":
    db_arg = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DB_PATH
    ok, errs, count = validate_all(db_arg)
    if ok:
        print(f"VALIDATION_OK: {count} scheme_rule_sets validated with 0 errors.")
        sys.exit(0)
    else:
        for e in errs:
            print("ERROR:", e)
        sys.exit(1)
