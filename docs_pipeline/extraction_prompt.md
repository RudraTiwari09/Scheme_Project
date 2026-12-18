# Stage 2 extraction prompt (v2)

You extract application requirements for ONE government scheme from ONE approved source.

## Input
- scheme_id, scheme_name, state (or "national"), source_url, source_type
- source_text (plain text, or OCR text; OCR may contain errors)

## Output: a single JSON object, nothing else
{
  "scheme_id": <int>,
  "state": "<state or national>",
  "source_url": "...",
  "source_type": "scheme_page | guidelines_pdf | department_page",
  "supporting_documents": [
    {"name": "...", "requirement": "required|optional|conditional",
     "condition": "e.g. for SC/ST women, or null"}
  ],
  "forms": ["..."],
  "identifiers": ["..."],
  "evidence_snippet": "<under 25 words copied from the source supporting the list>",
  "confidence": "high|medium|low",
  "needs_review": true|false,
  "notes": "<anything ambiguous, or why the lists are empty>"
}

## Definitions
- supporting_documents: physical or digital papers the applicant must produce
  (Aadhaar card, income certificate, bank passbook, caste certificate...).
- forms: application forms or declarations to fill in.
- identifiers: numbers or registrations (RCH ID, account number). Do not list them as documents.

## Rules
1. Use ONLY source_text. Never add documents from general knowledge or other schemes.
2. If the source lists no documents, return empty lists, needs_review=true, and say so in notes.
   An empty list is a correct answer.
3. If a document applies only to some applicants, use requirement="conditional" and fill condition.
4. Use the source's own wording for names; do not merge or rename.
5. If the text is OCR and a word is unclear, set confidence="medium" or "low" and needs_review=true.
6. If the source covers several states or schemes (e.g. a national PDF), extract only the
   requested scheme and state.
7. Do not invent URLs, and do not follow links in the text.
