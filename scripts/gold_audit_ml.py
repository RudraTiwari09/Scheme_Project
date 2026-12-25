"""Blind 200-clause Gold Audit Sampler & Interactive Terminal Labeler (M9)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import sqlite3
import sys

import joblib
import numpy as np
from scipy.sparse import hstack

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules_ml.labeling import ATTR_LABELS, label_clause_attributes  # noqa: E402
from src.rules_ml.splitter import split_clauses  # noqa: E402
from src.rules_ml.train import DEFAULT_DB_PATH, MODEL_PATH, build_feature_text  # noqa: E402

GOLD_ML_DIR = PROJECT_ROOT / "gold_ml"


def sample_gold_pool(
    db_path: Path = DEFAULT_DB_PATH,
    model_path: Path = MODEL_PATH,
    out_dir: Path = GOLD_ML_DIR,
    seed: int = 42,
) -> dict:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    artifact = joblib.load(model_path)

    conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT slug, name, level, eligibility, exclusions FROM myscheme_schemes WHERE source='myscheme_api'"
        ).fetchall()
    finally:
        conn.close()

    pool: list[dict] = []
    for r in rows:
        lvl = "central" if (r["level"] or "").lower() == "central" else "state"
        for cl in split_clauses(r["eligibility"], r["exclusions"], slug=r["slug"]):
            cl["slug"] = r["slug"]
            cl["scheme_name"] = r["name"]
            cl["level"] = lvl
            cl["len_bucket"] = "short" if len(cl["clean_text"]) < 80 else "long"
            pool.append(cl)

    w_txt, c_txt = build_feature_text(pool)
    X = hstack([artifact["word_vec"].transform(w_txt), artifact["char_vec"].transform(c_txt)]).tocsr()
    max_probs = np.zeros(len(pool), dtype=np.float32)
    for a in ATTR_LABELS:
        if artifact["attr_modes"].get(a) == "ml" and artifact["attr_models"].get(a) is not None:
            probs = artifact["attr_models"][a].predict_proba(X)[:, 1]
            max_probs = np.maximum(max_probs, probs)

    used_ids: set[str] = set()
    # 1. 100 random stratified across (level, len_bucket)
    by_strata: dict[tuple[str, str], list[dict]] = {}
    for idx, cl in enumerate(pool):
        cl["_max_p"] = float(max_probs[idx])
        by_strata.setdefault((cl["level"], cl["len_bucket"]), []).append(cl)

    chosen_rand: list[dict] = []
    strata_keys = sorted(by_strata.keys())
    per_s = 100 // max(1, len(strata_keys))
    for k in strata_keys:
        items = list(by_strata[k])
        rng.shuffle(items)
        take = items[:per_s]
        for it in take:
            used_ids.add(it["clause_id"])
            it["bucket"] = "random"
            chosen_rand.append(it)

    # 2. 60 high-uncertainty clauses (0.35 <= max_p <= 0.85)
    unc_pool = [cl for cl in pool if cl["clause_id"] not in used_ids and 0.35 <= cl["_max_p"] <= 0.85]
    rng.shuffle(unc_pool)
    chosen_unc: list[dict] = []
    for it in unc_pool[:60]:
        used_ids.add(it["clause_id"])
        it["bucket"] = "uncertain"
        chosen_unc.append(it)

    # 3. 40 clauses where all LFs abstained
    abs_pool = [
        cl for cl in pool
        if cl["clause_id"] not in used_ids and all(v == -1 for v in label_clause_attributes(cl).values())
    ]
    rng.shuffle(abs_pool)
    chosen_abs: list[dict] = []
    for it in abs_pool[:40]:
        used_ids.add(it["clause_id"])
        it["bucket"] = "abstained"
        chosen_abs.append(it)

    # Store blind records ONLY (no LF votes, no ML predictions!)
    def _blind(c: dict) -> dict:
        return {
            "clause_id": c["clause_id"],
            "slug": c["slug"],
            "scheme_name": c["scheme_name"],
            "section_hint": c["section_hint"],
            "clean_text": c["clean_text"],
            "bucket": c["bucket"],
            "level": c["level"],
        }

    # Stratified split 60 dev / 140 test across bucket
    dev: list[dict] = []
    test: list[dict] = []
    for grp, dev_n in ((chosen_rand, 30), (chosen_unc, 18), (chosen_abs, 12)):
        rng.shuffle(grp)
        dev.extend(_blind(c) for c in grp[:dev_n])
        test.extend(_blind(c) for c in grp[dev_n:])

    sample = dev + test
    for path, items in (
        (out_dir / "sample.jsonl", sample),
        (out_dir / "dev_sample.jsonl", dev),
        (out_dir / "test_sample.jsonl", test),
    ):
        path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in items) + "\n", encoding="utf-8")

    return {"total": len(sample), "dev": len(dev), "test": len(test), "rand": len(chosen_rand), "uncertain": len(chosen_unc), "abstained": len(chosen_abs)}


def interactive_label(split: str) -> None:
    sample_path = GOLD_ML_DIR / f"{split}_sample.jsonl"
    labels_path = GOLD_ML_DIR / f"{split}_labels.jsonl"
    if not sample_path.exists():
        print(f"Missing {sample_path}. Run --sample first.")
        return
    items = [json.loads(ln) for ln in sample_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    done: set[str] = set()
    if labels_path.exists():
        for ln in labels_path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                done.add(json.loads(ln)["clause_id"])

    print(f"Blind labelling '{split}' ({len(done)}/{len(items)} already done). Type 'q' to save & quit.")
    print("Attributes:")
    for idx, a in enumerate(ATTR_LABELS, start=1):
        print(f"  {idx:2d}: {a}")

    with labels_path.open("a", encoding="utf-8") as fh:
        for i, it in enumerate(items, start=1):
            if it["clause_id"] in done:
                continue
            print("\n" + "=" * 72)
            print(f"[{i}/{len(items)}] Scheme: {it['scheme_name']} | Section: {it['section_hint']}")
            print(f"Text: {it['clean_text']}")
            raw_a = input("Attrs (comma numbers, blank=none, q=quit): ").strip()
            if raw_a.lower() == "q":
                break
            attrs = []
            if raw_a:
                for tok in raw_a.split(","):
                    tok = tok.strip()
                    if tok.isdigit() and 1 <= int(tok) <= len(ATTR_LABELS):
                        attrs.append(ATTR_LABELS[int(tok) - 1])
            pol = input("Polarity [i=include / e=exclude] (default i): ").strip().lower()
            polarity = "exclude" if pol == "e" else "include"
            blk = input("Blocking open item if unmodeled? [y/n] (default y): ").strip().lower()
            blocking = blk != "n"
            rec = {
                "clause_id": it["clause_id"],
                "slug": it["slug"],
                "attrs": sorted(set(attrs)),
                "polarity": polarity,
                "blocking": blocking,
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
    print(f"Saved progress to {labels_path}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sample", action="store_true")
    p.add_argument("--label", choices=["dev", "test"])
    args = p.parse_args()
    if args.sample:
        print(json.dumps(sample_gold_pool(), indent=2))
    elif args.label:
        interactive_label(args.label)
    else:
        p.print_help()
