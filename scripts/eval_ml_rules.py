"""Evaluate ML clause classifier & end-to-end rules against blind Gold dev/test labels (M9)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sqlite3
import sys

import joblib
import numpy as np
from scipy.sparse import hstack
from sklearn.metrics import f1_score, precision_score, recall_score

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules_ml.labeling import ATTR_LABELS  # noqa: E402
from src.rules_ml.train import DEFAULT_DB_PATH, MODEL_PATH, THRESHOLDS_PATH, build_feature_text  # noqa: E402

GOLD_ML_DIR = PROJECT_ROOT / "gold_ml"
EVAL_ML_DIR = PROJECT_ROOT / "eval_ml"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    parser.add_argument("--calibrate", action="store_true", help="Sweep thresholds on dev ONLY targeting P >= 0.95")
    args = parser.parse_args()

    if args.calibrate and args.split != "dev":
        print("ERROR: Threshold calibration is allowed ONLY on dev split.")
        return 1

    sample_path = GOLD_ML_DIR / f"{args.split}_sample.jsonl"
    labels_path = GOLD_ML_DIR / f"{args.split}_labels.jsonl"
    if not sample_path.exists() or not labels_path.exists():
        print(f"ERROR: {sample_path} or {labels_path} missing. Complete labelling first.")
        return 1

    samples = {json.loads(ln)["clause_id"]: json.loads(ln) for ln in sample_path.read_text(encoding="utf-8").splitlines() if ln.strip()}
    labels = [json.loads(ln) for ln in labels_path.read_text(encoding="utf-8").splitlines() if ln.strip() and json.loads(ln)["clause_id"] in samples]
    if not labels:
        print("ERROR: No matching gold labels found.")
        return 1

    artifact = joblib.load(MODEL_PATH)
    thresholds = json.loads(THRESHOLDS_PATH.read_text(encoding="utf-8"))
    clauses = [samples[rec["clause_id"]] for rec in labels]
    w_txt, c_txt = build_feature_text(clauses)
    X = hstack([artifact["word_vec"].transform(w_txt), artifact["char_vec"].transform(c_txt)]).tocsr()

    EVAL_ML_DIR.mkdir(parents=True, exist_ok=True)
    if args.split == "test":
        with (EVAL_ML_DIR / "test_runs.log").open("a", encoding="utf-8") as logf:
            logf.write(f"{datetime.now(timezone.utc).isoformat()} evaluated test ({len(labels)} clauses)\n")

    report_rows = []
    err_lines = []
    all_yt, all_yp = [], []
    new_taus = dict(thresholds.get("attr") or {})

    for a in ATTR_LABELS:
        clf = artifact["attr_models"].get(a)
        if clf is None:
            continue
        probs = clf.predict_proba(X)[:, 1]
        y_true = np.array([1 if a in (r.get("attrs") or []) else 0 for r in labels])
        tau = float(new_taus.get(a, 0.90))
        if args.calibrate:
            if int(y_true.sum()) >= 5:
                chosen = 0.98
                for cand in [round(0.50 + 0.05 * i, 2) for i in range(10)] + [0.98]:
                    yp = (probs >= cand).astype(int)
                    if yp.sum() > 0 and precision_score(y_true, yp, zero_division=0) >= 0.95:
                        chosen = cand
                        break
                tau = chosen
            else:
                tau = 0.92
            new_taus[a] = tau
        y_pred = (probs >= tau).astype(int)
        all_yt.extend(y_true.tolist())
        all_yp.extend(y_pred.tolist())
        report_rows.append((a, tau, int(y_true.sum()), round(precision_score(y_true, y_pred, zero_division=0), 3), round(recall_score(y_true, y_pred, zero_division=0), 3), round(f1_score(y_true, y_pred, zero_division=0), 3)))
        for idx, (yt, yp) in enumerate(zip(y_true, y_pred)):
            if yt != yp:
                err_lines.append(f"- `{a}` {'FP' if yp == 1 else 'FN'} (p={probs[idx]:.2f}): {clauses[idx]['clean_text'][:180]}")

    if args.calibrate:
        thresholds["attr"] = new_taus
        thresholds["version"] = "ml_v1_dev_calibrated"
        THRESHOLDS_PATH.write_text(json.dumps(thresholds, indent=2) + "\n", encoding="utf-8")

    micro_p = precision_score(all_yt, all_yp, zero_division=0)
    micro_r = recall_score(all_yt, all_yp, zero_division=0)
    micro_f1 = f1_score(all_yt, all_yp, zero_division=0)

    md = [
        f"# ML Clause Extraction Report (`{args.split}`)",
        "",
        f"- Clauses evaluated: **{len(labels)}**",
        f"- Micro Precision / Recall / F1: **{micro_p:.3f} / {micro_r:.3f} / {micro_f1:.3f}**",
        "",
        "| Attribute | Tau | Pos | Precision | Recall | F1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for a, tau, pos, p, r, f in report_rows:
        md.append(f"| `{a}` | {tau:.2f} | {pos} | {p:.3f} | {r:.3f} | {f:.3f} |")
    (EVAL_ML_DIR / f"{args.split}_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (EVAL_ML_DIR / f"errors_{args.split}.md").write_text("\n".join(err_lines[:80]) + "\n", encoding="utf-8")
    print(json.dumps({"split": args.split, "clauses": len(labels), "micro_p": round(micro_p, 3), "micro_r": round(micro_r, 3), "micro_f1": round(micro_f1, 3)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
