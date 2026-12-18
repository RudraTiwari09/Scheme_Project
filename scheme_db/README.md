# Indian Government Schemes SQLite Database (`scheme_db`)

Local SQLite repository (`data/schemes.db`) of Indian government schemes with verbatim text and source provenance.

## Setup & Rerun
```bash
cd scheme_db
.venv/bin/python src/init_db.py
.venv/bin/python src/import_manual.py
.venv/bin/python src/ingest_datagov.py
.venv/bin/python src/ingest_pdfs.py
.venv/bin/python src/ingest_myscheme.py
.venv/bin/python src/completeness_report.py
```
`ingest_datagov.py` skips pages already marked `ok=1` in `fetch_log`; `upsert_scheme` updates `fetched_at` on unchanged hashes and archives prior versions in `raw/history/`.

## Dashboard
```bash
.venv/bin/python src/dashboard.py
```
Open `http://127.0.0.1:8765` to browse, filter, and full-text search extracted schemes and completeness metrics.

## Add a Source
1. Check the site's `robots.txt` and terms/copyright page, then register it in `sources` via `ensure_source()` in `src/common.py`.
2. Fetch politely via `PoliteHttpClient` (`2s` delay), save raw payloads via `save_raw()`, and call `upsert_scheme()`.
3. For manual entries, append rows to `import/manual_import.csv` and run `src/import_manual.py`. For official PDFs, create `data/pdf_sources.csv` (`url,scheme_name,publisher`) and run `src/ingest_pdfs.py`.

## Enable myScheme
1. Obtain written permission from `support-myscheme@digitalindia.gov.in`.
2. In `config.json`, set `"myscheme_authorised": true` and `"authorisation_ref": "<your-reference>"`, then run `src/ingest_myscheme.py`.
