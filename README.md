# Indian Government Scheme Eligibility & Document-Readiness Matcher

A local, deterministic eligibility matcher and provenance-tracked document-readiness viewer for Indian government schemes.

- **Eligibility engine (`scheme_db/engine.py`):** Pure Python + SQLite 3-outcome evaluation (`eligible`, `possibly_eligible`, `not_eligible`) using Kleene 3-valued logic (`all_of`, `any_of`, `none_of`) with zero LLM calls at runtime and zero persistence of user answers.
- **Web app (`app/api.py`, `app/static/`):** FastAPI backend + progressive 2-stage frontend driven dynamically by `scheme_db/variables.json`, dedicated Results screen, and dedicated Required & Supporting Documents screen.
- **Document pipeline (`docs_pipeline/`):** Provenance-tracked extraction and normalization pipeline that refuses to guess missing document lists.

---

## Data Pipeline

```text
Official .gov.in / .nic.in Source
        │
        ▼ (if scanned PDF)
OCR (docs_pipeline/ocr_pdfs.py, Tesseract eng+hin)
        │
        ▼
Structured Extraction (docs_pipeline/extraction_prompt.md v2)
  • supporting_documents, forms, identifiers
  • applicant_level (individual | group_or_institution | unclear)
  • verbatim evidence_snippet (< 25 words) + confidence + needs_review
        │
        ▼
Human Verification (verification_report.md)
        │
        ▼
Normalized SQLite DB (docs_pipeline/import_pilot.py -> docs_pipeline/scheme.db)
        │
        ▼
Documents Screen (scheme_db/src/doc_loader.py -> app/api.py -> app/static/app.js)
```

---

## Data Sources & Source Rules

- **Official government domains only:** Every document record comes strictly from `.gov.in` or `.nic.in` ministry/department pages, official operational guidelines PDFs, or official application forms.
- **No scraping of `myscheme.gov.in` or third-party aggregators:** `scheme_db/src/extract_myscheme_authorized.py` enforces `myscheme_authorised: true`, a non-empty `authorisation_ref`, and environment credentials (`MYSCHEME_API_URL`, `MYSCHEME_API_KEY`) before any live API call.
- **Strict sub-component & state isolation:** Records are keyed by `(scheme_id, state)`. National guidelines vs. state implementations (and institutional vs. home delivery sub-schemes) are never merged.

---

## Coverage Summary (Generated from `docs_pipeline/scheme.db`)

Querying `scheme_doc_status` and `scheme_documents` in `docs_pipeline/scheme.db`:

| Metric | Count |
|---|---:|
| Total `(scheme_id, state)` records in `scheme_doc_status` | **23** |
| `documents_found` | **8** |
| `not_published` | **15** |
| `pending_ocr` | **0** |
| `needs_source` | **0** |
| Status rows with `needs_review = 0` (human-verified) | **2** |
| Status rows with `needs_review = 1` (pending review) | **21** |
| Extracted rows in `scheme_documents` (`document` / `form` / `identifier`) | **34** (`24` / `4` / `6`) |
| Extracted rows in `scheme_documents` with `needs_review = 1` | **24** |

> All newly extracted Batch 1 OCR records (`48 UP`, `49 TN`, `50 UP`) and all Batch 2 records (`51`, `52`, `53`, `56`, `59`, `60`, `72`, `119`, `125`) keep `needs_review = 1` until manual review against [verification_report.md](verification_report.md).

---

## Key Design Decisions

1. **"Not published" instead of hallucinating:** Many state schemes and high-level ministry guidelines do not publish an applicant-facing document checklist online. Returning `not_published` with the official department URL and contact is honest and prevents misleading applicants.
2. **Separated by `(scheme_id, state)`:** Centrally sponsored schemes (like JSY) vary by state (HPS vs. LPS, state-specific portals/cards) and delivery mode (institutional vs. home delivery). Keeping `(scheme_id, state)` separate prevents cross-state leakage.
3. **Separated `document`, `form`, and `identifier` (plus `applicant_level`):** Forms (e.g., *Format-6*) and identifiers (e.g., *RCH Portal registration number*, *Bank Account Number*) are separated from physical/digital supporting documents, and `applicant_level` distinguishes `individual` checklists from `group_or_institution` requirements (e.g., PGS Local Groups / FPOs).

---

## Known Limitations

- **OCR noise:** Scanned state PDFs (e.g., UP `up_jsy_guidelines.txt`, TN `tn_jsy_guideline.txt`) contain minor Hindi/English OCR artifacts documented in [verification_report.md](verification_report.md).
- **State-wise variation:** Eligibility rules in `scheme_rule_sets` currently cover 10 pilot schemes (Central + Meghalaya); other state-level variations are not yet modeled.
- **Document lists change over time:** Check `last_verified` and the official scheme URL before applying.
- **Pilot DB scope:** `scheme_db/data/schemes.db` holds 174 imported schemes skewed toward agriculture/JSY; only a subset have compiled eligibility rules (`10`) or document checklists (`23` `(scheme_id, state)` records).

---

## How to Add a New Scheme (3 Steps)

1. **Discover official `.gov.in` / `.nic.in` sources:** Add candidate URLs to a stage-1 CSV (`scheme_id, scheme_name, candidate_url, source_type, why_official, has_document_list`) and verify HTTP 200 + scheme match.
2. **Extract with evidence (and OCR if scanned):** Run `docs_pipeline/ocr_pdfs.py` on scanned PDFs, extract JSON following `docs_pipeline/extraction_prompt.md` (`evidence_snippet` < 25 words verbatim, `applicant_level`, `needs_review: true`), and append to `pilot_documents.json`.
3. **Import & verify:** Run `scheme_db/.venv/bin/python docs_pipeline/import_pilot.py docs_pipeline/scheme.db pilot_documents.json`, verify snippets against raw text in `verification_report.md`, and run tests.

---

## Running Tests & App

```bash
# Run full test suite
scheme_db/.venv/bin/pytest -v

# Validate compiled eligibility rules
scheme_db/.venv/bin/python scheme_db/validate_rules.py

# Check dashboard integrity
scheme_db/.venv/bin/python scheme_db/src/dashboard.py --check

# Launch local web app
scheme_db/.venv/bin/uvicorn app.api:app --reload --port 8000
```
