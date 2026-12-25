"""Offline TF-IDF + Calibrated LogisticRegression trainer for clause extraction (M5)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import FeatureUnion

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rules_ml.guards import strip_comparator_negations  # noqa: E402
from src.rules_ml.labeling import ATTR_LABELS, label_clause_attributes, lf_exclude, lf_non_blocking  # noqa: E402
from src.rules_ml.splitter import split_clauses  # noqa: E402

DEFAULT_DB_PATH = PROJECT_ROOT / "scheme_db" / "data" / "schemes.db"
MODELS_DIR = PROJECT_ROOT / "models"
MODEL_PATH = MODELS_DIR / "clause_extractor.joblib"
THRESHOLDS_PATH = MODELS_DIR / "thresholds.json"
DEV_GOLD_PATH = PROJECT_ROOT / "gold_ml" / "dev_labels.jsonl"

DEFAULT_THRESHOLDS: dict[str, Any] = {
    "version": "ml_v0_phase_a",
    "attr": {a: 0.90 for a in ATTR_LABELS},
    "exclude": 0.85,
    "non_blocking": 0.90,
}


def build_feature_text(clauses: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    word_texts = [f"{c.get('section_hint', 'eligibility')} | {strip_comparator_negations(c['clean_text'])}" for c in clauses]
    char_texts = [c["clean_text"] for c in clauses]
    return word_texts, char_texts


def _load_dev_gold(path: Path = DEV_GOLD_PATH) -> dict[str, dict[str, Any]]:
    """NEVER loads test_labels.jsonl — dev gold ONLY."""
    if not path.exists():
        return {}
    out: dict[str, dict[str, Any]] = {}
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            rec = json.loads(ln)
            if "clause_id" in rec:
                out[rec["clause_id"]] = rec
    return out


def _make_calibrated_clf() -> CalibratedClassifierCV:
    base = LogisticRegression(C=2.0, max_iter=500, class_weight="balanced")
    return CalibratedClassifierCV(base, method="sigmoid", cv=3)


def _silver_cv_metrics(X_sub, y_sub: np.ndarray, n_splits: int = 5) -> dict[str, float]:
    pos = int((y_sub == 1).sum())
    neg = int((y_sub == 0).sum())
    eff_splits = min(n_splits, pos, neg)
    if eff_splits < 3:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "n": int(len(y_sub)), "pos": pos}
    skf = StratifiedKFold(n_splits=eff_splits, shuffle=True, random_state=42)
    preds = np.zeros_like(y_sub)
    for tr, va in skf.split(X_sub, y_sub):
        clf = LogisticRegression(C=2.0, max_iter=500, class_weight="balanced")
        clf.fit(X_sub[tr], y_sub[tr])
        preds[va] = clf.predict(X_sub[va])
    return {
        "precision": round(float(precision_score(y_sub, preds, zero_division=0)), 3),
        "recall": round(float(recall_score(y_sub, preds, zero_division=0)), 3),
        "f1": round(float(f1_score(y_sub, preds, zero_division=0)), 3),
        "n": int(len(y_sub)),
        "pos": pos,
    }


def extract_all_clauses(db_path: Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT slug, eligibility, exclusions FROM myscheme_schemes WHERE source='myscheme_api'"
        ).fetchall()
    finally:
        conn.close()
    all_clauses: list[dict[str, Any]] = []
    for r in rows:
        for cl in split_clauses(r["eligibility"], r["exclusions"], slug=r["slug"]):
            cl["slug"] = r["slug"]
            all_clauses.append(cl)
    return all_clauses


def train_models(
    db_path: Path = DEFAULT_DB_PATH,
    save_dir: Path = MODELS_DIR,
    include_dev_gold: bool = True,
) -> dict[str, Any]:
    clauses = extract_all_clauses(db_path)
    dev_gold = _load_dev_gold() if include_dev_gold else {}

    n = len(clauses)
    word_texts, char_texts = build_feature_text(clauses)

    # Fit shared word + char TF-IDF vectorizers
    word_vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=35000, sublinear_tf=True)
    char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=35000, sublinear_tf=True)
    X_word = word_vec.fit_transform(word_texts)
    X_char = char_vec.fit_transform(char_texts)
    from scipy.sparse import hstack
    X = hstack([X_word, X_char]).tocsr()

    # Build silver matrices (+ dev gold overrides with sample_weight=5.0)
    y_attrs = {a: np.full(n, -1, dtype=np.int8) for a in ATTR_LABELS}
    y_excl = np.full(n, -1, dtype=np.int8)
    y_nb = np.full(n, -1, dtype=np.int8)
    weights = np.ones(n, dtype=np.float32)

    any_attr_labeled = 0
    for i, cl in enumerate(clauses):
        cid = cl["clause_id"]
        if cid in dev_gold:
            g = dev_gold[cid]
            g_attrs = set(g.get("attrs") or [])
            for a in ATTR_LABELS:
                y_attrs[a][i] = 1 if a in g_attrs else 0
            y_excl[i] = 1 if g.get("polarity") == "exclude" else 0
            y_nb[i] = 0 if g.get("blocking") else 1
            weights[i] = 5.0
            any_attr_labeled += 1
        else:
            al = label_clause_attributes(cl)
            for a, val in al.items():
                y_attrs[a][i] = val
            if any(v != -1 for v in al.values()):
                any_attr_labeled += 1
            y_excl[i] = lf_exclude(cl)
            y_nb[i] = lf_non_blocking(cl, al)

    attr_models: dict[str, Any] = {}
    attr_modes: dict[str, str] = {}
    cv_report: dict[str, dict[str, float]] = {}

    for a in ATTR_LABELS:
        ya = y_attrs[a]
        mask = ya != -1
        pos_cnt = int((ya[mask] == 1).sum())
        neg_cnt = int((ya[mask] == 0).sum())
        if pos_cnt < 25 or neg_cnt < 10:
            attr_modes[a] = "lf_only"
            attr_models[a] = None
            cv_report[a] = {"precision": 0.0, "recall": 0.0, "f1": 0.0, "n": int(mask.sum()), "pos": pos_cnt, "mode": "lf_only"}
            continue
        Xa = X[mask]
        y_sub = ya[mask]
        w_sub = weights[mask]
        cv_m = _silver_cv_metrics(Xa, y_sub)
        cv_m["mode"] = "ml"
        cv_report[a] = cv_m
        clf = _make_calibrated_clf()
        clf.fit(Xa, y_sub, sample_weight=w_sub)
        attr_models[a] = clf
        attr_modes[a] = "ml"

    # Polarity head
    e_mask = y_excl != -1
    excl_clf = _make_calibrated_clf()
    excl_clf.fit(X[e_mask], y_excl[e_mask], sample_weight=weights[e_mask])
    cv_report["exclude"] = _silver_cv_metrics(X[e_mask], y_excl[e_mask])

    # Non-blocking head
    nb_mask = y_nb != -1
    nb_clf = _make_calibrated_clf()
    nb_clf.fit(X[nb_mask], y_nb[nb_mask], sample_weight=weights[nb_mask])
    cv_report["non_blocking"] = _silver_cv_metrics(X[nb_mask], y_nb[nb_mask])

    save_dir.mkdir(parents=True, exist_ok=True)
    version = f"ml_v{'1_dev' if dev_gold else '0_phase_a'}"
    artifact = {
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "word_vec": word_vec,
        "char_vec": char_vec,
        "attr_models": attr_models,
        "attr_modes": attr_modes,
        "exclude_clf": excl_clf,
        "nonblock_clf": nb_clf,
        "attr_labels": ATTR_LABELS,
    }
    joblib.dump(artifact, save_dir / "clause_extractor.joblib", compress=3)

    if not (save_dir / "thresholds.json").exists():
        (save_dir / "thresholds.json").write_text(json.dumps(DEFAULT_THRESHOLDS, indent=2) + "\n", encoding="utf-8")

    macro_f1_heads = [v["f1"] for k, v in cv_report.items() if k in ATTR_LABELS and v.get("mode") == "ml"]
    summary = {
        "version": version,
        "total_clauses": n,
        "dev_gold_merged": len(dev_gold),
        "lf_labeled_clauses": any_attr_labeled,
        "lf_abstained_clauses": n - any_attr_labeled,
        "lf_coverage_pct": round(100.0 * any_attr_labeled / n, 1) if n else 0.0,
        "silver_cv_macro_f1_attr": round(float(np.mean(macro_f1_heads)), 3) if macro_f1_heads else 0.0,
        "cv_note": "SILVER CV — NOT TRUE ACCURACY",
        "cv_report": cv_report,
    }
    return summary


if __name__ == "__main__":
    res = train_models()
    print(json.dumps(res, indent=2))
