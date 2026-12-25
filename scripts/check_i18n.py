"""Validate i18n/en.json and i18n/hi.json parity, non-empty values, and placeholders."""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EN_PATH = PROJECT_ROOT / "i18n" / "en.json"
HI_PATH = PROJECT_ROOT / "i18n" / "hi.json"

PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def main() -> int:
    en = json.loads(EN_PATH.read_text(encoding="utf-8"))
    hi = json.loads(HI_PATH.read_text(encoding="utf-8"))

    errors: list[str] = []
    en_keys = set(en.keys())
    hi_keys = set(hi.keys())

    missing_in_hi = sorted(en_keys - hi_keys)
    extra_in_hi = sorted(hi_keys - en_keys)
    if missing_in_hi:
        errors.append(f"Missing keys in hi.json: {missing_in_hi}")
    if extra_in_hi:
        errors.append(f"Extra keys in hi.json: {extra_in_hi}")

    for k in sorted(en_keys & hi_keys):
        ev = en[k]
        hv = hi[k]
        if not isinstance(ev, str) or not ev.strip():
            errors.append(f"Empty en value for key: {k}")
        if not isinstance(hv, str) or not hv.strip():
            errors.append(f"Empty hi value for key: {k}")
        ep = set(PLACEHOLDER_RE.findall(str(ev)))
        hp = set(PLACEHOLDER_RE.findall(str(hv)))
        if ep != hp:
            errors.append(f"Placeholder mismatch for '{k}': en={sorted(ep)} hi={sorted(hp)}")

    if errors:
        for e in errors:
            print("ERROR:", e)
        return 1

    print(f"I18N_OK: {len(en)} keys verified in en.json and hi.json (0 errors).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
