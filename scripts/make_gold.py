"""Create stratified gold sample (30% dev / 70% test, seed 42) (A10)."""

from __future__ import annotations

import json
from pathlib import Path
import random
import sqlite3
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "scheme_db" / "data" / "schemes.db"
CONFIG_PATH = PROJECT_ROOT / "scheme_db" / "config.json"
GOLD_DIR = PROJECT_ROOT / "gold"


def make_gold_split(seed: int = 42, db_path: Path = DB_PATH) -> dict[str, int]:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    gold_size = int(cfg.get("gold_size", 100))

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """SELECT slug, name, level, eligibility, exclusions
               FROM myscheme_schemes
               WHERE source = 'myscheme_api'
                 AND (TRIM(eligibility) != '' OR TRIM(exclusions) != '')
               ORDER BY slug"""
        ).fetchall()
    finally:
        conn.close()

    enriched = []
    for r in rows:
        tlen = len((r["eligibility"] or "").strip()) + len((r["exclusions"] or "").strip())
        lvl = "central" if (r["level"] or "").strip().lower() == "central" else "state"
        enriched.append({
            "slug": r["slug"],
            "name": r["name"],
            "level_group": lvl,
            "length": tlen,
        })

    # Length terciles
    lengths = sorted(x["length"] for x in enriched)
    t1 = lengths[len(lengths) // 3]
    t2 = lengths[(2 * len(lengths)) // 3]
    strata: dict[tuple[str, str], list[dict]] = {}
    for x in enriched:
        terc = "short" if x["length"] <= t1 else ("medium" if x["length"] <= t2 else "long")
        x["tercile"] = terc
        strata.setdefault((x["level_group"], terc), []).append(x)

    rng = random.Random(seed)
    sample: list[dict] = []
    total_n = len(enriched)
    for key in sorted(strata.keys()):
        bucket = list(strata[key])
        rng.shuffle(bucket)
        take = max(1, round(gold_size * (len(bucket) / total_n)))
        sample.extend(bucket[:take])

    rng.shuffle(sample)
    sample = sample[:gold_size]

    dev_n = max(1, round(len(sample) * 0.30))
    dev_slugs = sorted(x["slug"] for x in sample[:dev_n])
    test_slugs = sorted(x["slug"] for x in sample[dev_n:])

    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    (GOLD_DIR / "sample.json").write_text(json.dumps(sample, indent=2) + "\n", encoding="utf-8")
    (GOLD_DIR / "split.json").write_text(
        json.dumps({"seed": seed, "dev": dev_slugs, "test": test_slugs}, indent=2) + "\n",
        encoding="utf-8",
    )
    return {"total_gold": len(sample), "dev": len(dev_slugs), "test": len(test_slugs)}


if __name__ == "__main__":
    print(json.dumps(make_gold_split(), indent=2))
