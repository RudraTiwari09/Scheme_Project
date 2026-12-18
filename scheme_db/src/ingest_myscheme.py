"""STEP 7: myScheme extraction gate per Hard Rule R2."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BASE_DIR, ensure_source, get_connection, load_config, utc_now_iso  # noqa: E402


def run_myscheme() -> str:
    cfg = load_config()
    authorised = bool(cfg.get("myscheme_authorised")) and bool(str(cfg.get("authorisation_ref") or "").strip())

    conn = get_connection()
    try:
        ensure_source(
            conn,
            name="myscheme",
            base_url="https://www.myscheme.gov.in",
            terms_url="https://www.myscheme.gov.in/terms-of-use",
            license_note="myScheme Terms of Use prohibit automated access without written authorisation.",
            access_method="blocked_unless_authorised",
            authorised=1 if authorised else 0,
            notes=f"authorisation_ref={cfg.get('authorisation_ref') or 'none'}",
        )
    finally:
        conn.close()

    if not authorised:
        log_path = BASE_DIR / "logs" / "run.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{utc_now_iso()}] myScheme skipped: not authorised\n")
        return "myScheme skipped: not authorised"

    return "myScheme authorised (implement STEP 7a-7d when authorisation_ref is supplied)."


if __name__ == "__main__":
    print(run_myscheme())
