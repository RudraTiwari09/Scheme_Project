"""Offline tests for Part B: normaliser, numbers, clauses/guards, V1-V16 parses, states, API."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.api import app
from app.states import CANONICAL_STATES_AND_UTS
from src.voice.extract import parse_voice_transcript
from src.voice.normalise import normalise_text
from src.voice.numbers import parse_number
from src.voice.registry import get_form_registry

CLIENT = TestClient(app)
REG = get_form_registry()


def _by_field(res: dict) -> dict[str, dict]:
    return {f["field"]: f for f in res["fields"]}


@pytest.mark.parametrize("raw,expected", [
    ("65", 65),
    ("६५", 65),
    ("पैंसठ", 65),
    ("2 lakh", 200000),
    ("2.5 lakh", 250000),
    ("ढाई लाख", 250000),
    ("dedh lakh", 150000),
    ("सवा लाख", 125000),
    ("साढ़े तीन लाख", 350000),
    ("पौने दो लाख", 175000),
    ("दो लाख पचास हज़ार", 250000),
    ("तीन हज़ार", 3000),
    ("बारह हज़ार", 12000),
    ("ek sau bees", 120),
    ("do sau pachas", 250),
    ("pachas hazaar", 50000),
    ("अस्सी हज़ार", 80000),
    ("10 thousand", 10000),
    ("10k", 10000),
    ("1.5 crore", 15000000),
    ("एक करोड़", 10000000),
    ("one lakh twenty thousand", 120000),
    ("forty five", 45),
])
def test_numbers_b3(raw, expected):
    toks = normalise_text(raw)
    res = parse_number(toks, 0)
    assert res is not None, f"Failed to parse: {raw} -> {toks}"
    assert res[0] == expected


def test_numbers_stops_on_two_plain_numbers():
    toks = normalise_text("do teen")
    res = parse_number(toks, 0)
    assert res == (2, 1)
    assert toks[res[1]] == "teen"


def test_voice_v1_to_v16():
    # V1
    f1 = _by_field(parse_voice_transcript("मैं 65 साल की महिला हूँ, मध्य प्रदेश में रहती हूँ, किसान हूँ और सालाना आय ढाई लाख रुपये है", registry=REG))
    assert f1["age"]["value"] == 65 and f1["age"]["confidence"] == "high"
    assert f1["gender"]["value"] == "female"
    assert f1["state"]["value"] == "Madhya Pradesh" and f1["state"]["confidence"] == "high"
    assert f1["occupation"]["value"] == "farmer" and f1["occupation"]["confidence"] == "high"
    assert f1["annual_family_income"]["value"] == 250000

    # V2
    f2 = _by_field(parse_voice_transcript("main 20 saal ka student hoon Bihar se, parivar ki income 3 lakh hai", registry=REG))
    assert f2["age"]["value"] == 20
    assert f2["gender"]["value"] == "male" and f2["gender"]["confidence"] == "medium"
    assert f2["state"]["value"] == "Bihar" and f2["state"]["confidence"] == "medium"
    assert f2["occupation"]["value"] == "student"
    assert f2["annual_family_income"]["value"] == 300000 and f2["annual_family_income"]["confidence"] == "medium"

    # V3 (relation clause skipped)
    r3 = parse_voice_transcript("मेरी माँ 70 साल की हैं और विधवा हैं", registry=REG)
    assert r3["fields"] == []
    assert len(r3["skipped"]) >= 1

    # V4 (mixed: daughter 10 skipped, I 40 kept)
    f4 = _by_field(parse_voice_transcript("मेरी बेटी 10 साल की है और मैं 40 साल की हूँ विधवा हूँ यूपी से", registry=REG))
    assert f4["age"]["value"] == 40
    assert f4["gender"]["value"] == "female"
    assert f4["state"]["value"] == "Uttar Pradesh" and f4["state"]["confidence"] == "medium"

    # V5 (negated occupation)
    f5 = _by_field(parse_voice_transcript("मैं किसान नहीं हूँ", registry=REG))
    assert "occupation" not in f5

    # V6 (scheme word guard)
    f6 = _by_field(parse_voice_transcript("मुझे किसान सम्मान निधि चाहिए", registry=REG))
    assert "occupation" not in f6

    # V7 (age + disability + BPL; disability_percent only if present in registry)
    f7 = _by_field(parse_voice_transcript("मेरी उम्र साठ साल है, मैं विकलांग हूँ चालीस प्रतिशत, बीपीएल कार्ड है", registry=REG))
    assert f7["age"]["value"] == 60
    assert f7["disability"]["value"] is True
    assert f7["is_bpl"]["value"] is True
    if "disability_percent" in REG["fields"]:
        assert f7["disability_percent"]["value"] == 40
    else:
        assert "disability_percent" not in f7

    # V8
    f8 = _by_field(parse_voice_transcript("I am a 35 year old male labourer living in Delhi, monthly income 12000", registry=REG))
    assert f8["age"]["value"] == 35
    assert f8["gender"]["value"] == "male"
    assert f8["state"]["value"] == "Delhi"
    assert f8["annual_family_income"]["value"] == 144000
    assert "occupation" in f8 and f8["occupation"]["confidence"] == "medium"

    # V9
    f9 = _by_field(parse_voice_transcript("income 2 lakh", registry=REG))
    assert f9["annual_family_income"]["value"] == 200000 and f9["annual_family_income"]["confidence"] == "medium"

    # V10
    f10 = _by_field(parse_voice_transcript("आय दस हज़ार रुपये", registry=REG))
    assert f10["annual_family_income"]["status"] == "needs_choice"
    opt_vals = {o["value"] for o in f10["annual_family_income"]["options"]}
    assert opt_vals == {10000, 120000}

    # V11 (with land_hectares in a synthetic extended registry)
    ext_reg = {**REG, "fields": {**REG["fields"], "land_hectares": {"id": "land_hectares", "type": "float", "options": None, "required": False, "label": "Land", "label_key": "field_land_hectares"}}}
    f11 = _by_field(parse_voice_transcript("मैं दो एकड़ ज़मीन वाला किसान हूं", registry=ext_reg))
    assert f11["land_hectares"]["value"] == 0.809372
    assert f11["occupation"]["value"] == "farmer"

    # V12
    f12 = _by_field(parse_voice_transcript("I am forty five years old", registry=REG))
    assert f12["age"]["value"] == 45

    # V13 (duration year NOT age)
    f13 = _by_field(parse_voice_transcript("मैं दस साल से खेती कर रहा हूँ", registry=REG))
    assert "age" not in f13
    assert f13["occupation"]["value"] == "farmer"

    # V14
    f14 = _by_field(parse_voice_transcript("मेरी तनख्वाह पंद्रह हज़ार महीना है", registry=REG))
    assert f14["annual_family_income"]["value"] == 180000

    # V15
    f15 = _by_field(parse_voice_transcript("मैं गृहिणी हूँ, गाँव में रहती हूँ, अनुसूचित जनजाति से हूँ", registry=REG))
    assert f15["occupation"]["value"] == "homemaker"
    assert f15["residence_area"]["value"] == "rural"
    assert f15["social_category"]["value"] == "ST"
    assert "gender" not in f15

    # V16
    f16 = _by_field(parse_voice_transcript("मैं अनुसूचित जाति और ओबीसी हूँ", registry=REG))
    assert f16["social_category"]["status"] == "needs_choice"
    assert {o["value"] for o in f16["social_category"]["options"]} == {"SC", "OBC"}


def test_all_36_states_en_and_hi_and_non_confusion():
    aliases = json.loads((PROJECT_ROOT / "data" / "state_aliases.json").read_text(encoding="utf-8"))["states"]
    assert set(aliases.keys()) == set(CANONICAL_STATES_AND_UTS)
    for canon, al_list in aliases.items():
        for al in al_list[:3]:
            res = _by_field(parse_voice_transcript(f"मैं {al} में रहता हूँ", registry=REG))
            assert "state" in res and res["state"]["value"] == canon, f"{al} -> {res.get('state')}"

    # Explicit non-confusion check
    for st in ("Uttar Pradesh", "Uttarakhand", "Arunachal Pradesh", "Madhya Pradesh"):
        hi_name = [a for a in aliases[st] if any("\u0900" <= ch <= "\u097f" for ch in a)][0]
        res = _by_field(parse_voice_transcript(hi_name, registry=REG))
        assert res["state"]["value"] == st


def test_guards_woman_not_man_registry_filter_and_api_privacy(caplog):
    # "man" never matches inside "woman"
    fg = _by_field(parse_voice_transcript("I am a woman", registry=REG))
    assert fg["gender"]["value"] == "female"

    # Field missing from registry never appears in output
    r_miss = _by_field(parse_voice_transcript("I am married with 40% disability and 2 acre land", registry=REG))
    for missing_f in ("marital_status", "disability_percent", "land_hectares"):
        assert missing_f not in r_miss

    # API validation: oversize & non-string -> 400
    assert CLIENT.post("/api/voice_parse", json={"transcript": "a" * 1001, "lang": "hi"}).status_code == 400
    assert CLIENT.post("/api/voice_parse", json={"transcript": 12345, "lang": "hi"}).status_code == 400

    # Privacy: transcript never logged
    secret = "मैं 55 साल की किसान हूँ मध्य प्रदेश से"
    caplog.clear()
    with caplog.at_level(logging.INFO):
        ok = CLIENT.post("/api/voice_parse", json={"transcript": secret, "lang": "hi"})
    assert ok.status_code == 200
    assert secret not in " ".join(r.getMessage() for r in caplog.records)

    # Determinism
    assert ok.json() == CLIENT.post("/api/voice_parse", json={"transcript": secret, "lang": "hi"}).json()
