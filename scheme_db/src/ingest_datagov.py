"""Ingest descriptive/eligibility government scheme datasets from api.data.gov.in."""

import json
import os
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    BASE_DIR,
    PoliteHttpClient,
    clean_val,
    ensure_source,
    get_connection,
    is_fetched_ok,
    log_fetch,
    save_raw,
    upsert_scheme,
    utc_now_iso,
)

MANIFEST_PATH = BASE_DIR / "data" / "datagov_ingest_manifest.json"
STATS_OUT_PATH = BASE_DIR / "data" / "datagov_ingest_summary.json"


def _join_verbatim(parts: list[tuple[str, Any]]) -> str | None:
    lines = []
    for label, val in parts:
        cleaned = clean_val(val)
        if cleaned:
            lines.append(f"{label}: {cleaned}" if len(parts) > 1 else cleaned)
    return "\n".join(lines) if lines else None


def map_record(rid: str, meta: dict[str, Any], rec: dict[str, Any], idx: int) -> dict[str, Any]:
    """Map an api.data.gov.in record strictly and verbatim to the schemes table."""
    org_list = meta.get("org") or []
    ministry = ", ".join(str(x).strip() for x in org_list if str(x).strip()) or None
    sector_list = meta.get("sector") or []
    sector = ", ".join(str(x).strip() for x in sector_list if str(x).strip()) or None
    updated_date = clean_val(meta.get("updated_date"))
    api_url = f"https://api.data.gov.in/resource/{rid}"

    if rid == "6cccc3b5-992a-4f00-846a-530209ea56f1":
        scheme_type = clean_val(rec.get("scheme_type"))
        level = "State" if scheme_type and "state" in scheme_type.lower() else None
        app_proc = _join_verbatim(
            [
                ("How to apply", rec.get("how_to_apply")),
                ("Criteria of selection", rec.get("criteria_of_selection")),
                ("Whom to contact", rec.get("whom_to_contact")),
            ]
        )
        return {
            "name": clean_val(rec.get("schemename")) or f"Meghalaya Scheme {idx}",
            "level": level,
            "state": "Meghalaya",
            "ministry_department": clean_val(rec.get("department_")) or ministry,
            "category": sector or clean_val(rec.get("department_")),
            "tags": scheme_type,
            "target_groups": None,
            "description": clean_val(rec.get("objective")),
            "benefits": clean_val(rec.get("pattern_of_assistance")),
            "eligibility": clean_val(rec.get("eligibility")),
            "exclusions": None,
            "application_process": app_proc,
            "documents_required": None,
            "official_url": None,
            "source_url": api_url,
            "source_last_updated": updated_date,
        }

    if rid == "00c32f72-2ea7-498c-a696-4182ad1d17ea":
        cat = clean_val(rec.get("category")) or ""
        sub = clean_val(rec.get("sub_category")) or ""
        name = f"Janani Suraksha Yojana (JSY) - {cat}" + (f" ({sub})" if sub else "")
        benefits = _join_verbatim(
            [
                ("Rural Area (in Rs.)", rec.get("rural_area__in_rs__")),
                ("Urban Area (in Rs.)", rec.get("urban_area__in_rs__")),
            ]
        )
        return {
            "name": name,
            "level": "Central",
            "state": None,
            "ministry_department": ministry,
            "category": sector or "Health and Family Welfare",
            "tags": "Janani Suraksha Yojana, JSY, Maternal Health",
            "target_groups": sub or None,
            "description": clean_val(meta.get("title")),
            "benefits": benefits,
            "eligibility": clean_val(rec.get("eligibility")),
            "exclusions": None,
            "application_process": None,
            "documents_required": None,
            "official_url": None,
            "source_url": api_url,
            "source_last_updated": updated_date,
        }

    if rid in ("77d80e62-46f2-4145-83ba-a12fdecbe06c", "5fa9764d-22f4-42e3-a36f-3ec42046c836"):
        part = clean_val(rec.get("particular") or rec.get("component"))
        comp = clean_val(rec.get("component") if rec.get("particular") else rec.get("assistance"))
        name = f"Promotion of Organic Farming ({part}) - {comp}" if part else (comp or meta.get("title", ""))
        return {
            "name": name,
            "level": "Central",
            "state": None,
            "ministry_department": ministry,
            "category": sector or "Agriculture",
            "tags": part,
            "target_groups": None,
            "description": comp,
            "benefits": clean_val(rec.get("pattern_of_assistance")),
            "eligibility": None,
            "exclusions": None,
            "application_process": None,
            "documents_required": None,
            "official_url": None,
            "source_url": api_url,
            "source_last_updated": updated_date,
        }

    if rid == "b4777ac5-0d64-4552-a8ba-d189033fb368":
        typ = clean_val(rec.get("type"))
        comp = clean_val(rec.get("name_of_component"))
        return {
            "name": f"Paramparagat Krishi Vikas Yojana (PKVY) - {comp}" if comp else meta.get("title", ""),
            "level": "Central",
            "state": None,
            "ministry_department": ministry,
            "category": sector or "Agriculture",
            "tags": typ,
            "target_groups": None,
            "description": _join_verbatim([("Type", typ), ("Component", comp)]),
            "benefits": clean_val(rec.get("pattern_of_assistance_rs__")),
            "eligibility": None,
            "exclusions": None,
            "application_process": None,
            "documents_required": None,
            "official_url": None,
            "source_url": api_url,
            "source_last_updated": updated_date,
        }

    if rid in ("4b5d8637-e7cc-4580-a302-b9b6ad8e41bf", "4308a559-3ff1-42a2-ae79-c1f5535b515d"):
        grp = clean_val(rec.get("inputs") or rec.get("type"))
        comp = clean_val(rec.get("components") or rec.get("component"))
        sharing_c = clean_val(rec.get("__sharing_of_expenditure__central_share__state_share____central__"))
        sharing_s = clean_val(rec.get("__sharing_of_expenditure__central_share__state_share____state__"))
        benefits = _join_verbatim(
            [
                ("Pattern of Assistance", rec.get("pattern_of_assistance")),
                ("Central Share (%)", sharing_c),
                ("State Share (%)", sharing_s),
            ]
        )
        return {
            "name": f"ISOPOM - {comp}" if comp else meta.get("title", ""),
            "level": "Central",
            "state": None,
            "ministry_department": ministry,
            "category": sector or "Agriculture",
            "tags": grp,
            "target_groups": None,
            "description": _join_verbatim([("Category", grp), ("Component", comp)]),
            "benefits": benefits,
            "eligibility": None,
            "exclusions": None,
            "application_process": None,
            "documents_required": None,
            "official_url": None,
            "source_url": api_url,
            "source_last_updated": updated_date,
        }

    if rid == "da2368f1-c882-4a19-a4d4-711f897fce17":
        comp = clean_val(rec.get("components"))
        vc = clean_val(rec.get("type_of_value_chain"))
        sub_vc = clean_val(rec.get("sub_type_of_value_chain"))
        return {
            "name": f"MOVCDNER - {comp}" if comp else meta.get("title", ""),
            "level": "Central",
            "state": "North Eastern Region",
            "ministry_department": ministry,
            "category": sector or "Agriculture",
            "tags": _join_verbatim([("Value Chain", vc), ("Sub-type", sub_vc)]),
            "target_groups": None,
            "description": comp,
            "benefits": clean_val(rec.get("pattern_of_assistance__rs__")),
            "eligibility": None,
            "exclusions": None,
            "application_process": None,
            "documents_required": None,
            "official_url": None,
            "source_url": api_url,
            "source_last_updated": updated_date,
        }

    if rid == "f74301fd-8f97-4641-b51b-31b4f3e205b5":
        purpose = clean_val(rec.get("assistance_to_housing_sector_for"))
        item = clean_val(rec.get("item"))
        return {
            "name": f"MHA Housing Assistance Norms - {purpose or ''} ({item or idx})".strip(),
            "level": "Central",
            "state": None,
            "ministry_department": ministry,
            "category": sector or "Home Affairs / Disaster Relief",
            "tags": purpose,
            "target_groups": "Disaster affected people",
            "description": _join_verbatim([("Assistance for", purpose), ("Item", item)]),
            "benefits": clean_val(rec.get("norms_of_assistance")),
            "eligibility": None,
            "exclusions": None,
            "application_process": None,
            "documents_required": None,
            "official_url": None,
            "source_url": api_url,
            "source_last_updated": updated_date,
        }

    raise ValueError(f"Unmapped resource_id: {rid}")


def ingest_all() -> dict[str, Any]:
    api_key = os.environ.get("DATAGOV_API_KEY", "").strip()
    if not api_key:
        print("DATAGOV_API_KEY missing; skipping data.gov.in.")
        return {"skipped": True}

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    conn = get_connection()
    client = PoliteHttpClient()

    try:
        source_id = ensure_source(
            conn,
            name="data.gov.in",
            base_url="https://api.data.gov.in",
            terms_url="https://data.gov.in/sites/default/files/Gazette_Notification_OGDL.pdf",
            license_note=(
                "Government Open Data License - India (GODL-India): Attribution required to "
                "Government of India / respective Ministries and State Departments via data.gov.in."
            ),
            access_method="api.data.gov.in/resource JSON REST API",
            authorised=1,
            notes=(
                "data.gov.in HTML portal returned HTTP 403 three times (stopped per R3); "
                "official API on api.data.gov.in accessed with user API key."
            ),
        )

        summary: dict[str, Any] = {
            "source_id": source_id,
            "resources": {},
            "totals": {"expected": 0, "inserted": 0, "updated": 0, "unchanged": 0, "skipped_resume": 0, "errors": 0},
        }

        for entry in manifest:
            rid = entry["resource_id"]
            offset = 0
            expected_total = None
            res_stats = {"title": entry.get("note", ""), "expected": 0, "inserted": 0, "updated": 0, "unchanged": 0, "skipped_resume": 0, "errors": 0}
            meta_snapshot: dict[str, Any] = {}

            while True:
                page_key = f"{rid}:offset={offset}"
                url = f"https://api.data.gov.in/resource/{rid}"
                raw_file = BASE_DIR / "raw" / "datagov" / f"{rid}_offset_{offset}.json"

                if is_fetched_ok(conn, source_id, page_key) and raw_file.exists():
                    payload = json.loads(raw_file.read_text(encoding="utf-8"))
                    res_stats["skipped_resume"] += 1
                else:
                    try:
                        resp = client.get(
                            url,
                            params={"api-key": api_key, "format": "json", "limit": 100, "offset": offset},
                            check_robots_first=False,
                        )
                        if not resp.ok:
                            log_fetch(conn, source_id, page_key, resp.status_code, False, resp.text[:300])
                            res_stats["errors"] += 1
                            break
                        raw_rel = save_raw("datagov", f"{rid}_offset_{offset}", resp.text, "json")
                        payload = resp.json()
                        log_fetch(conn, source_id, page_key, resp.status_code, True, None)
                    except Exception as exc:
                        log_fetch(conn, source_id, page_key, None, False, str(exc))
                        res_stats["errors"] += 1
                        break

                if expected_total is None:
                    expected_total = int(payload.get("total") or 0)
                    res_stats["expected"] = expected_total
                    meta_snapshot = payload

                records = payload.get("records", [])
                raw_rel = str((BASE_DIR / "raw" / "datagov" / f"{rid}_offset_{offset}.json").relative_to(BASE_DIR))

                for i, rec in enumerate(records):
                    global_idx = offset + i
                    source_key = f"{rid}:{global_idx}"
                    mapped = map_record(rid, meta_snapshot, rec, global_idx)
                    mapped["source_id"] = source_id
                    mapped["source_key"] = source_key
                    mapped["fetched_at"] = utc_now_iso()
                    mapped["raw_path"] = raw_rel
                    action, _ = upsert_scheme(conn, mapped)
                    res_stats[action] += 1

                if len(records) < 100:
                    break
                offset += 100

            summary["resources"][rid] = res_stats
            summary["totals"]["expected"] += res_stats["expected"]
            for k in ("inserted", "updated", "unchanged", "skipped_resume", "errors"):
                summary["totals"][k] += res_stats[k]

        STATS_OUT_PATH.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(summary["totals"]))
        return summary
    finally:
        conn.close()


if __name__ == "__main__":
    ingest_all()
