"""Canonical Indian states & UTs normalization built deterministically."""

from __future__ import annotations

import re
from typing import Any

# Full official list of 28 States + 8 Union Territories (36 total), sorted alphabetically.
CANONICAL_STATES_AND_UTS: list[str] = sorted([
    # 28 States
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
    # 8 Union Territories
    "Andaman and Nicobar Islands",
    "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Jammu and Kashmir",
    "Ladakh",
    "Lakshadweep",
    "Puducherry",
])

_CANONICAL_BY_KEY: dict[str, str] = {}
for _name in CANONICAL_STATES_AND_UTS:
    _key = re.sub(r"\s+", " ", _name.lower().replace("&", "and")).strip()
    _CANONICAL_BY_KEY[_key] = _name

# Common aliases / abbreviations / legacy names
_ALIASES: dict[str, str] = {
    "nct of delhi": "Delhi",
    "new delhi": "Delhi",
    "dl": "Delhi",
    "j&k": "Jammu and Kashmir",
    "j & k": "Jammu and Kashmir",
    "jammu & kashmir": "Jammu and Kashmir",
    "andaman & nicobar": "Andaman and Nicobar Islands",
    "andaman & nicobar islands": "Andaman and Nicobar Islands",
    "andaman and nicobar": "Andaman and Nicobar Islands",
    "dadra & nagar haveli and daman & diu": "Dadra and Nagar Haveli and Daman and Diu",
    "dnh and dd": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "pondicherry": "Puducherry",
    "orissa": "Odisha",
    "uttaranchal": "Uttarakhand",
    "ml": "Meghalaya",
    "as": "Assam",
    "ka": "Karnataka",
    "mh": "Maharashtra",
    "up": "Uttar Pradesh",
    "ap": "Andhra Pradesh",
    "ar": "Arunachal Pradesh",
    "br": "Bihar",
    "cg": "Chhattisgarh",
    "ga": "Goa",
    "gj": "Gujarat",
    "hr": "Haryana",
    "hp": "Himachal Pradesh",
    "jh": "Jharkhand",
    "kl": "Kerala",
    "mp": "Madhya Pradesh",
    "mn": "Manipur",
    "mz": "Mizoram",
    "nl": "Nagaland",
    "od": "Odisha",
    "pb": "Punjab",
    "rj": "Rajasthan",
    "sk": "Sikkim",
    "tn": "Tamil Nadu",
    "ts": "Telangana",
    "tr": "Tripura",
    "uk": "Uttarakhand",
    "wb": "West Bengal",
    "an": "Andaman and Nicobar Islands",
    "ch": "Chandigarh",
    "dn": "Dadra and Nagar Haveli and Daman and Diu",
    "jk": "Jammu and Kashmir",
    "la": "Ladakh",
    "ld": "Lakshadweep",
    "py": "Puducherry",
}

CENTRAL_TOKENS = {"all", "all india", "all states", "central", "pan india", "pan-india", "india"}


def normalize_state_name(raw: str | None) -> tuple[str | None, bool]:
    """Return (canonical_name_or_ALL, is_matched).

    - Returns ("ALL", True) for central/all-India tokens.
    - Returns (canonical_state_name, True) if matched to the 28 states + 8 UTs.
    - Returns (cleaned_raw, False) if unmatched.
    """
    if not raw:
        return (None, True)
    cleaned = re.sub(r"\s+", " ", str(raw)).strip()
    if not cleaned:
        return (None, True)
    low = cleaned.lower()
    if low in CENTRAL_TOKENS:
        return ("ALL", True)
    if low in _ALIASES:
        return (_ALIASES[low], True)
    key = re.sub(r"\s+", " ", low.replace("&", "and")).strip()
    if key in _CANONICAL_BY_KEY:
        return (_CANONICAL_BY_KEY[key], True)
    if key in _ALIASES:
        return (_ALIASES[key], True)
    return (cleaned, False)


def split_and_normalize_states(raw_states: Any) -> tuple[list[str], list[str]]:
    """Split multi-state entries and normalize each token.

    Returns (normalized_unique_list, unmatched_raw_values).
    """
    items: list[str] = []
    if isinstance(raw_states, list):
        for entry in raw_states:
            if isinstance(entry, dict):
                entry = entry.get("label") or entry.get("name") or ""
            if entry is not None:
                items.append(str(entry))
    elif isinstance(raw_states, str):
        items.append(raw_states)

    normalized: list[str] = []
    unmatched: list[str] = []
    seen: set[str] = set()

    for entry in items:
        # Split on comma, semicolon, pipe, or newline if multi-state entry
        parts = [p.strip() for p in re.split(r"[,;|\n]+", entry) if p.strip()]
        for part in parts:
            canon, matched = normalize_state_name(part)
            if not canon:
                continue
            if not matched:
                unmatched.append(part)
            if canon not in seen:
                seen.add(canon)
                normalized.append(canon)
    return normalized, unmatched


def is_central_scheme(level: str | None, states: list[str]) -> bool:
    """Return True if a scheme applies to all states/UTs."""
    if level and level.strip().lower() == "central":
        return True
    if any(s.upper() == "ALL" or s.lower() in CENTRAL_TOKENS for s in states):
        return True
    return False
