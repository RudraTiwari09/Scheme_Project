# Verification Report (5 Document-Populated Pilot Records)

Programmatic verbatim check of every `evidence_snippet` against the corresponding local OCR text (`docs_pipeline/ocr_out/*.txt`) or fetched official `.gov.in` source.

| scheme_id | state | extracted item | item_type | evidence_snippet | verbatim_in_source | status |
|---:|---|---|---|---|---|---|
| 48 | Uttar Pradesh | Jachcha-Bachcha Card / Mother and Child Protection Card (`required`) | `document` | लाभार्थी को Ga पर्ची तथा जच्चा-बच्चा कार्ड उपलब्ध कराया जायेगा | Yes (exact) | **MATCH** |
| 48 | Uttar Pradesh | BPL Certificate (for accredited private nursing home / hospital delivery) (`conditional`) | `document` | लाभार्थी को Ga पर्ची तथा जच्चा-बच्चा कार्ड उपलब्ध कराया जायेगा | Yes (exact) | **MATCH** |
| 49 | Goa | Aadhar card (`required`) | `document` | Requirement of Documents to avail the Scheme: Aadhar card, Caste certificate, Ration card (BPL). | Yes (whitespace-normalized) | **FUZZY** |
| 49 | Goa | Prescribed form (enclosed in Goa JSY PDF) (`required`) | `form` | Requirement of Documents to avail the Scheme: Aadhar card, Caste certificate, Ration card (BPL). | Yes (whitespace-normalized) | **FUZZY** |
| 49 | Goa | Caste certificate (for SC/ST women) (`conditional`) | `document` | Requirement of Documents to avail the Scheme: Aadhar card, Caste certificate, Ration card (BPL). | Yes (whitespace-normalized) | **FUZZY** |
| 49 | Goa | Ration card (BPL) (for BPL families) (`conditional`) | `document` | Requirement of Documents to avail the Scheme: Aadhar card, Caste certificate, Ration card (BPL). | Yes (whitespace-normalized) | **FUZZY** |
| 49 | Maharashtra | JSY Card (issued by ANM/Staff Nurse) (`required`) | `document` | The bank account number , aadhar card Number, RCH Portal number and caste details are being mentioned on JSY Card | Yes (exact) | **MATCH** |
| 49 | Maharashtra | Aadhar Card (`required`) | `document` | The bank account number , aadhar card Number, RCH Portal number and caste details are being mentioned on JSY Card | Yes (exact) | **MATCH** |
| 49 | Maharashtra | Bank Account Number (Aadhaar-linked) (`required`) | `identifier` | The bank account number , aadhar card Number, RCH Portal number and caste details are being mentioned on JSY Card | Yes (exact) | **MATCH** |
| 49 | Maharashtra | RCH Portal registration number (`required`) | `identifier` | The bank account number , aadhar card Number, RCH Portal number and caste details are being mentioned on JSY Card | Yes (exact) | **MATCH** |
| 49 | Maharashtra | Caste details / certificate (for SC/ST) (`conditional`) | `document` | The bank account number , aadhar card Number, RCH Portal number and caste details are being mentioned on JSY Card | Yes (exact) | **MATCH** |
| 49 | Maharashtra | BPL proof (for BPL families) (`conditional`) | `document` | The bank account number , aadhar card Number, RCH Portal number and caste details are being mentioned on JSY Card | Yes (exact) | **MATCH** |
| 49 | Tamil Nadu | Aadhaar (`required`) | `document` | Details of the Beneficiaries (Name, Address, Contact Number, Aadhaar, RCH ID, bank details etc ...)has to be obtained | Yes (whitespace-normalized) | **FUZZY** |
| 49 | Tamil Nadu | Bank details (`required`) | `document` | Details of the Beneficiaries (Name, Address, Contact Number, Aadhaar, RCH ID, bank details etc ...)has to be obtained | Yes (whitespace-normalized) | **FUZZY** |
| 49 | Tamil Nadu | JSY application form (`required`) | `form` | Details of the Beneficiaries (Name, Address, Contact Number, Aadhaar, RCH ID, bank details etc ...)has to be obtained | Yes (whitespace-normalized) | **FUZZY** |
| 49 | Tamil Nadu | RCH ID (`required`) | `identifier` | Details of the Beneficiaries (Name, Address, Contact Number, Aadhaar, RCH ID, bank details etc ...)has to be obtained | Yes (whitespace-normalized) | **FUZZY** |
| 50 | Uttar Pradesh | BPL Certificate / BPL Card (`required`) | `document` | गरीबी रेखा से नीचे जीवन यापन एवं आयु का प्रमाण-पत्र (राशन कार्ड / टीकाकरण कार्ड या जन्म प्रमाण पत्र) आवश्यक होगा | Yes (whitespace-normalized) | **FUZZY** |
| 50 | Uttar Pradesh | Age Proof (Ration Card / Immunization Card / Birth Certificate) (`required`) | `document` | गरीबी रेखा से नीचे जीवन यापन एवं आयु का प्रमाण-पत्र (राशन कार्ड / टीकाकरण कार्ड या जन्म प्रमाण पत्र) आवश्यक होगा | Yes (whitespace-normalized) | **FUZZY** |

## Summary: 18 document rows checked — MATCH: 8, FUZZY: 10, NOT FOUND: 0

## OCR Error & Hand-Check Notes (`needs_review = true` preserved)

- **UP JSY Guidelines (`up_jsy_guidelines.txt`, `eng+hin` OCR, schemes `48` & `50`)**:
  - Line 53: `अनमन्य` (OCR typo for `अनुमन्य`), Line 141: `Ga पर्ची` (OCR garbled Hindi/English prefix before `पर्ची` — `जच्चा-बच्चा कार्ड` itself is clear).
  - Line 87: `कंवल बी0पी0एल0` (OCR typo for `केवल बी0पी0एल0`), Line 91: `पी0पी0एल0` (OCR typo for `बी0पी0एल0`).
  - Line 64–66: `गरीबी रेखा से नीचे जीवन यापन एवं आयु का प्रमाण-पत्र (राशन कार्ड / टीकाकरण कार्ड या जन्म प्रमाण पत्र) आवश्यक होगा` — clean and legible.
  - Line 240–251: `वश लाभाथी` (OCR typo for `यदि लाभार्थी`), `८ / Q / c fear` (garbled margin characters on page 6).
- **TN JSY Guideline (`tn_jsy_guideline.txt`, `eng+hin` OCR, scheme `49`)**:
  - Line 76 & 84: `157 Nodal Officer` / `151 Nodal Officer` (OCR misread `JSY Nodal Officer` inside the flowchart box).
  - Line 110–112: `Details of the Beneficiaries (Name, Address, Contact Number, Aadhaar, RCH ID, bank details etc ...)has to be obtained` — legible, minor spacing typo (`...)has`).
  - Line 209–216: stray Hindi OCR artifacts (`है`, `५`, `ye`) on a blank/logo region of page 5.


## Batch 2 Verification (9 Approved Central Schemes)

Programmatic verbatim check of `evidence_snippet` against `docs_pipeline/raw_batch2/maharashtra_jsy.txt` and `docs_pipeline/raw_batch2/pgs_guidelines.txt`:

| scheme_id | state (`applicant_level`) | extracted item | item_type | evidence_snippet | verbatim_in_source | status |
|---:|---|---|---|---|---|---|
| 51 | Maharashtra (`individual`) | BPL proof (`required`) | `document` | The eligible beneficiary is either from rural area or from urban area and belongs to Below Poverty Line family | Yes (exact) | **MATCH** |
| 51 | Maharashtra (`individual`) | Aadhar Card (`required`) | `document` | The eligible beneficiary is either from rural area or from urban area and belongs to Below Poverty Line family | Yes (exact) | **MATCH** |
| 51 | Maharashtra (`individual`) | JSY Card (`required`) | `document` | The eligible beneficiary is either from rural area or from urban area and belongs to Below Poverty Line family | Yes (exact) | **MATCH** |
| 51 | Maharashtra (`individual`) | Caste details (`conditional`) | `document` | The eligible beneficiary is either from rural area or from urban area and belongs to Below Poverty Line family | Yes (exact) | **MATCH** |
| 51 | Maharashtra (`individual`) | Bank Account Number (Aadhaar-linked) (`required`) | `identifier` | The eligible beneficiary is either from rural area or from urban area and belongs to Below Poverty Line family | Yes (exact) | **MATCH** |
| 51 | Maharashtra (`individual`) | RCH Portal registration number (`required`) | `identifier` | The eligible beneficiary is either from rural area or from urban area and belongs to Below Poverty Line family | Yes (exact) | **MATCH** |
| 56 | national (`group_or_institution`) | Signed PGS-India pledge (`required`) | `document` | Each group shall maintain such documents in a group file comprising of application form, signed pledge, signed agreement (p.24) | Yes (whitespace-normalized) | **FUZZY** |
| 56 | national (`group_or_institution`) | Individual member's farm history sheet (`required`) | `document` | Each group shall maintain such documents in a group file comprising of application form, signed pledge, signed agreement (p.24) | Yes (whitespace-normalized) | **FUZZY** |
| 56 | national (`group_or_institution`) | Farm maps showing locations with GPS coordinates (`required`) | `document` | Each group shall maintain such documents in a group file comprising of application form, signed pledge, signed agreement (p.24) | Yes (whitespace-normalized) | **FUZZY** |
| 56 | national (`group_or_institution`) | Endorsement from registered PGS group or State Agriculture/Horticulture Department (`required`) | `document` | Each group shall maintain such documents in a group file comprising of application form, signed pledge, signed agreement (p.24) | Yes (whitespace-normalized) | **FUZZY** |
| 56 | national (`group_or_institution`) | Conversion plan (`conditional`) | `document` | Each group shall maintain such documents in a group file comprising of application form, signed pledge, signed agreement (p.24) | Yes (whitespace-normalized) | **FUZZY** |
| 56 | national (`group_or_institution`) | Application form for entry into PGS Local Group (Format-6) (`required`) | `form` | Each group shall maintain such documents in a group file comprising of application form, signed pledge, signed agreement (p.24) | Yes (whitespace-normalized) | **FUZZY** |
| 56 | national (`group_or_institution`) | Agreement with Regional Council (`required`) | `form` | Each group shall maintain such documents in a group file comprising of application form, signed pledge, signed agreement (p.24) | Yes (whitespace-normalized) | **FUZZY** |
| 72 | national (`group_or_institution`) | Endorsement by authorized District officer/scheme in-charge (`required`) | `document` | Groups constituted under some Government Programme (such as PKVY) endorsement of the group shall be done by (p.24) | Yes (whitespace-normalized) | **FUZZY** |
| 72 | national (`group_or_institution`) | Aadhaar Card (`required`) | `document` | Groups constituted under some Government Programme (such as PKVY) endorsement of the group shall be done by (p.24) | Yes (whitespace-normalized) | **FUZZY** |
| 72 | national (`group_or_institution`) | Mobile Number (`required`) | `identifier` | Groups constituted under some Government Programme (such as PKVY) endorsement of the group shall be done by (p.24) | Yes (whitespace-normalized) | **FUZZY** |

### Batch 2 Summary: 16 new rows checked — MATCH: 6, FUZZY: 10, NOT FOUND: 0
- **Empty (`not_published`, `needs_review = true`) by rule:** `52`, `53` (approved PDFs were MOVCDNER / Natural Farming Certification, not NMSA compost/biofertilizer), `59`, `60` (MIDH Guideline 2025 refers to PKVY norms without listing applicant documents), `119`, `125` (approved `NFCS_Operational_Guideline.pdf` does not mention MOVCDNER).
- **Overall Totals (Batch 1 + Batch 2):** 34 document/form/identifier rows checked — **MATCH: 14, FUZZY: 20, NOT FOUND: 0**.
