"""Pytest suite for rule validation, golden profile evaluation, and zero-write privacy."""

import hashlib
import json
from pathlib import Path
import shutil
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEME_DB_DIR = PROJECT_ROOT / "scheme_db"
sys.path.insert(0, str(SCHEME_DB_DIR))

import engine  # noqa: E402
import migrate_v2  # noqa: E402
import validate_rules  # noqa: E402

DB_PATH = SCHEME_DB_DIR / "data" / "schemes.db"
GOLDEN_PATH = PROJECT_ROOT / "tests" / "golden_profiles.json"

REQUIRED_CARD_KEYS = {
    "scheme_id",
    "scheme_name",
    "level",
    "state_code",
    "status",
    "passed_reasons",
    "unknown_reasons",
    "failed_reasons",
    "official_apply_url",
    "source_url",
    "last_verified_at",
    "is_verified",
    "unverified_warning",
    "preliminary_notice",
}


def _load_cases():
    data = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    return data["cases"]


def test_validate_rules_passes():
    ok, errors, count = validate_rules.validate_all(DB_PATH)
    assert ok, f"Rule validation failed: {errors}"
    assert count == 10


def test_migrate_v2_is_idempotent(tmp_path):
    temp_db = tmp_path / "schemes_copy.db"
    shutil.copy2(DB_PATH, temp_db)
    res1 = migrate_v2.migrate(temp_db)
    res2 = migrate_v2.migrate(temp_db)
    assert res1 == res2
    ok, errors, count = validate_rules.validate_all(temp_db)
    assert ok, errors
    assert count == 10


@pytest.mark.parametrize("case", _load_cases(), ids=lambda c: c["case_id"])
def test_golden_profile(case):
    result = engine.evaluate_profile(case["profile"], db_path=str(DB_PATH))
    assert set(result.keys()) == {"eligible", "possibly_eligible", "not_eligible", "meta"}

    all_cards = {}
    for bucket in ("eligible", "possibly_eligible", "not_eligible"):
        for card in result[bucket]:
            assert REQUIRED_CARD_KEYS.issubset(card.keys())
            assert card["status"] == bucket
            assert card["unverified_warning"] is True
            all_cards[card["scheme_id"]] = card

    sid = case["scheme_id"]
    expected = case["expected_status"]

    if expected == "excluded_by_state":
        assert sid not in all_cards
        assert result["meta"]["excluded_by_state"] == 7
        return

    assert sid in all_cards, f"Expected scheme_id={sid} in results, got {list(all_cards.keys())}"
    card = all_cards[sid]
    assert card["status"] == expected

    sub = case["expected_reason_substring"].lower()
    if expected == "eligible":
        haystack = " | ".join(card["passed_reasons"]).lower()
    elif expected == "possibly_eligible":
        haystack = " | ".join(card["unknown_reasons"]).lower()
    else:
        haystack = " | ".join(card["failed_reasons"]).lower()

    assert sub in haystack, f"Expected substring {sub!r} in {haystack!r}"


def test_require_verified_demotes_eligible():
    profile = {"state": "ML", "occupation": "farmer", "land_tenure": "owned"}
    res = engine.evaluate_profile(
        profile,
        db_path=str(DB_PATH),
        require_verified_for_confident_eligible=True,
    )
    assert len(res["eligible"]) == 0
    s21 = next(c for c in res["possibly_eligible"] if c["scheme_id"] == 21)
    assert s21["unverified_warning"] is True
    assert any("is_verified=0" in r for r in s21["unknown_reasons"])


def test_zero_write_privacy_on_schemes_db():
    def _snapshot(p: Path):
        return (p.stat().st_mtime_ns, p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())

    before = _snapshot(DB_PATH)
    wal_path = Path(str(DB_PATH) + "-wal")
    wal_before = _snapshot(wal_path) if wal_path.exists() else None

    for case in _load_cases():
        engine.evaluate_profile(case["profile"], db_path=str(DB_PATH))

    after = _snapshot(DB_PATH)
    wal_after = _snapshot(wal_path) if wal_path.exists() else None
    assert before == after
    assert wal_before == wal_after
