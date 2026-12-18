"""Re-classify cached data.gov.in catalog resources and write data/datagov_findings.md."""

import glob
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BASE_DIR  # noqa: E402

# Verified per-scheme / per-component descriptive or eligibility resource IDs
CURATED_INGEST_IDS = {
    "6cccc3b5-992a-4f00-846a-530209ea56f1": "State Plan Schemes of the Department of Agriculture - Meghalaya (46 schemes with objective, pattern_of_assistance, eligibility, how_to_apply, criteria_of_selection, whom_to_contact)",
    "00c32f72-2ea7-498c-a696-4182ad1d17ea": "Category-wise Eligibility and Cash Assistance under Janani Suraksha Yojana (JSY) (4 category rows with verbatim eligibility and rural/urban cash assistance)",
    "77d80e62-46f2-4145-83ba-a12fdecbe06c": "Pattern of assistance for promotion of organic farming - NMSA (10 component rows with pattern_of_assistance)",
    "5fa9764d-22f4-42e3-a36f-3ec42046c836": "Pattern of assistance for promotion of organic farming 2016 - NMSA (10 component rows with pattern_of_assistance)",
    "b4777ac5-0d64-4552-a8ba-d189033fb368": "Paramparagat Krishi Vikas Yojana (PKVY) component norms (36 component rows with pattern_of_assistance_rs__)",
    "4b5d8637-e7cc-4580-a302-b9b6ad8e41bf": "Integrated Scheme of Oilseeds, Pulses, Oil Palm and Maize (ISOPOM) Subsidy Details and Norms (11 component rows with pattern_of_assistance)",
    "da2368f1-c882-4a19-a4d4-711f897fce17": "Mission Organic Value Chain Development for North Eastern Region (MOVCDNER) (17 component rows with pattern_of_assistance__rs__)",
    "4308a559-3ff1-42a2-ae79-c1f5535b515d": "Pattern of Financial Assistance for Oilseeds, Pulses and Maize Production Programme under ISOPOM (31 component rows with pattern_of_assistance)",
    "f74301fd-8f97-4641-b51b-31b4f3e205b5": "Details of assistance admissible to affected people as per extant items and norms - MHA (9 housing assistance norms)",
}


def build_findings() -> None:
    seen: dict[str, dict] = {}
    for p in sorted(glob.glob(str(BASE_DIR / "raw" / "datagov_catalog" / "*.json"))):
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        for rec in d.get("records", []):
            rid = rec.get("index_name")
            if rid and rid not in seen:
                seen[rid] = rec

    ingest_lines = []
    stats_lines = []
    for rid, rec in sorted(seen.items(), key=lambda kv: (kv[1].get("title") or "").lower()):
        title = (rec.get("title") or "").replace("\n", " ").strip()
        fields = [
            str(f.get("id") or "")
            for f in rec.get("field", [])
            if str(f.get("id") or "") not in ("document_id", "resource_uuid")
        ]
        if rid in CURATED_INGEST_IDS:
            ingest_lines.append(f"- `{rid}` | INGEST | {CURATED_INGEST_IDS[rid]}")
        else:
            # Note scheme-relevant statistical/names-only datasets concisely (one line each)
            if re.search(r"\b(scheme|yojana|scholarship|pension|subsidy|welfare)\b", title.lower()):
                stats_lines.append(
                    f"- `{rid}` | STATS_ONLY | {title} | fields: {', '.join(fields[:6])}"
                )

    out = [
        "# data.gov.in Catalog Findings",
        "",
        "Catalog search via `https://api.data.gov.in/lists` (`filters[active]=1`, keywords: `eligibility`, `benefits`, `scholarship`, `schemes`, `scheme`, `yojana`, `pension`, `subsidy`, `grant`, `assistance`, `welfare`).",
        f"- Total unique active resources inspected: {len(seen)}",
        f"- Resources with per-scheme / per-component descriptive or eligibility fields (`INGEST`): {len(ingest_lines)}",
        f"- Scheme-related statistics / names-only resources noted (`STATS_ONLY`, not ingested): {len(stats_lines)}",
        "",
        "## Ingested Datasets (Descriptive / Eligibility Fields)",
        "",
        *ingest_lines,
        "",
        "## Statistics-Only / Non-Descriptive Scheme Datasets (Not Ingested)",
        "",
        *stats_lines,
    ]
    (BASE_DIR / "data" / "datagov_findings.md").write_text("\n".join(out) + "\n", encoding="utf-8")

    manifest = [
        {"resource_id": rid, "note": note, "record": seen.get(rid, {})}
        for rid, note in CURATED_INGEST_IDS.items()
    ]
    (BASE_DIR / "data" / "datagov_ingest_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Total seen: {len(seen)}, INGEST: {len(ingest_lines)}, STATS_ONLY scheme datasets: {len(stats_lines)}")


if __name__ == "__main__":
    build_findings()
