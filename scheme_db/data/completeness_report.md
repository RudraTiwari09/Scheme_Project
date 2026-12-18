# Completeness & Data Quality Report

Generated at: `2026-12-17T11:55:03Z`

## Per-Source Summary

### Source: `manual`
- Expected count: 0
- Rows stored: 0
- Missing keys: 0
- Empty `eligibility`: 0
- Empty `benefits`: 0
- Empty `documents_required`: 0
- Permanent fetch failures: 0

### Source: `data.gov.in`
- Expected count: 174
- Rows stored: 174
- Missing keys: 0
- Empty `eligibility`: 124
- Empty `benefits`: 0
- Empty `documents_required`: 174
- Permanent fetch failures: 0

#### data.gov.in Resource Breakdown
- `6cccc3b5-992a-4f00-846a-530209ea56f1`: expected=46, stored=46, errors=0 — State Plan Schemes of the Department of Agriculture - Meghalaya (46 schemes with objective, pattern_of_assistance, eligibility, how_to_apply, criteria_of_selection, whom_to_contact)
- `00c32f72-2ea7-498c-a696-4182ad1d17ea`: expected=4, stored=4, errors=0 — Category-wise Eligibility and Cash Assistance under Janani Suraksha Yojana (JSY) (4 category rows with verbatim eligibility and rural/urban cash assistance)
- `77d80e62-46f2-4145-83ba-a12fdecbe06c`: expected=10, stored=10, errors=0 — Pattern of assistance for promotion of organic farming - NMSA (10 component rows with pattern_of_assistance)
- `5fa9764d-22f4-42e3-a36f-3ec42046c836`: expected=10, stored=10, errors=0 — Pattern of assistance for promotion of organic farming 2016 - NMSA (10 component rows with pattern_of_assistance)
- `b4777ac5-0d64-4552-a8ba-d189033fb368`: expected=36, stored=36, errors=0 — Paramparagat Krishi Vikas Yojana (PKVY) component norms (36 component rows with pattern_of_assistance_rs__)
- `4b5d8637-e7cc-4580-a302-b9b6ad8e41bf`: expected=11, stored=11, errors=0 — Integrated Scheme of Oilseeds, Pulses, Oil Palm and Maize (ISOPOM) Subsidy Details and Norms (11 component rows with pattern_of_assistance)
- `da2368f1-c882-4a19-a4d4-711f897fce17`: expected=17, stored=17, errors=0 — Mission Organic Value Chain Development for North Eastern Region (MOVCDNER) (17 component rows with pattern_of_assistance__rs__)
- `4308a559-3ff1-42a2-ae79-c1f5535b515d`: expected=31, stored=31, errors=0 — Pattern of Financial Assistance for Oilseeds, Pulses and Maize Production Programme under ISOPOM (31 component rows with pattern_of_assistance)
- `f74301fd-8f97-4641-b51b-31b4f3e205b5`: expected=9, stored=9, errors=0 — Details of assistance admissible to affected people as per extant items and norms - MHA (9 housing assistance norms)

### Source: `myscheme`
- Expected count: N/A (skipped: not authorised per R2)
- Rows stored: 0
- Missing keys: N/A
- Empty `eligibility`: 0
- Empty `benefits`: 0
- Empty `documents_required`: 0
- Permanent fetch failures: 0

## Missing Field Details (Counts + Up to 20 Examples)

### Empty `eligibility` (total: 124)
- [id=52] (data.gov.in `77d80e62-46f2-4145-83ba-a12fdecbe06c:0`) Promotion of Organic Farming (NMSA) - 1. Setting up of mechanized Fruit/Vegetable market waste/ Agro waste compost production unit.
- [id=53] (data.gov.in `77d80e62-46f2-4145-83ba-a12fdecbe06c:1`) Promotion of Organic Farming (NMSA) - 2.Setting up of State of art liquid/ carrier based Biofertilizer/ Biopesticide units
- [id=54] (data.gov.in `77d80e62-46f2-4145-83ba-a12fdecbe06c:2`) Promotion of Organic Farming (NMSA) - 3. Setting up of Bio-fertilizer and Organic fertilizer testing Quality Control Laboratory (BOQCL) or Strengthening of existing Laboratory under FCO.
- [id=55] (data.gov.in `77d80e62-46f2-4145-83ba-a12fdecbe06c:3`) Promotion of Organic Farming (NMSA) - NA
- [id=56] (data.gov.in `77d80e62-46f2-4145-83ba-a12fdecbe06c:4`) Promotion of Organic Farming (NMSA) - 5. Adoption of organic farming through cluster approach under Participatory Guarantee System (PGS) certification.
- [id=57] (data.gov.in `77d80e62-46f2-4145-83ba-a12fdecbe06c:5`) Promotion of Organic Farming (NMSA) - 6.Support to research for development of organic package of practices specific to state and cropping system
- [id=58] (data.gov.in `77d80e62-46f2-4145-83ba-a12fdecbe06c:6`) Promotion of Organic Farming (NMSA) - 7.Setting up of separate Organic Agriculture Research and Teaching Department
- [id=59] (data.gov.in `77d80e62-46f2-4145-83ba-a12fdecbe06c:7`) Promotion of Organic Farming (MIDH) - 1. Adoption of Organic Farming.
- [id=60] (data.gov.in `77d80e62-46f2-4145-83ba-a12fdecbe06c:8`) Promotion of Organic Farming (MIDH) - 2. Organic Certification
- [id=61] (data.gov.in `77d80e62-46f2-4145-83ba-a12fdecbe06c:9`) Promotion of Organic Farming (MIDH) - 3. Vermi compost Units/organic input production
- [id=62] (data.gov.in `5fa9764d-22f4-42e3-a36f-3ec42046c836:0`) Promotion of Organic Farming (NMSA) - Setting up of mechanized Fruit/Vegetable market waste/ Agro waste compost production unit.
- [id=63] (data.gov.in `5fa9764d-22f4-42e3-a36f-3ec42046c836:1`) Promotion of Organic Farming (NMSA) - Setting up of State of art liquid/ carrier based Biofertilizer/ Biopesticide units
- [id=64] (data.gov.in `5fa9764d-22f4-42e3-a36f-3ec42046c836:2`) Promotion of Organic Farming (NMSA) - Setting up of Bio-fertilizer and Organic fertilizer testing Quality Control Laboratory (BOQCL) or Strengthening of existing Laboratory under FCO.
- [id=65] (data.gov.in `5fa9764d-22f4-42e3-a36f-3ec42046c836:3`) Promotion of Organic Farming (NMSA) - NA
- [id=66] (data.gov.in `5fa9764d-22f4-42e3-a36f-3ec42046c836:4`) Promotion of Organic Farming (NMSA) - Paramparagat Krishi Vikas Yojana- (PKVY) Adoption of organic farming through cluster approach under Participatory Guarantee System (PGS) Certification.
- [id=67] (data.gov.in `5fa9764d-22f4-42e3-a36f-3ec42046c836:5`) Promotion of Organic Farming (NMSA) - Support to research for development of organic package of practices specific to state and cropping system
- [id=68] (data.gov.in `5fa9764d-22f4-42e3-a36f-3ec42046c836:6`) Promotion of Organic Farming (NMSA) - Setting up of separate Organic Agriculture Research and Teaching Department
- [id=69] (data.gov.in `5fa9764d-22f4-42e3-a36f-3ec42046c836:7`) Promotion of Organic Farming (MIDH) - Vermi compost Units/organic input production
- [id=70] (data.gov.in `5fa9764d-22f4-42e3-a36f-3ec42046c836:8`) Promotion of Organic Farming (NA) - NMOOP
- [id=71] (data.gov.in `5fa9764d-22f4-42e3-a36f-3ec42046c836:9`) Promotion of Organic Farming (NA) - RKVY

### Empty `benefits` (total: 0)
- None

### Empty `documents_required` (total: 174)
- [id=2] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:0`) Bio Control Laboratory
- [id=3] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:1`) Supply of Power Tillers Pumps etc
- [id=4] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:2`) Implementation of e -Governance
- [id=5] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:3`) Special Development Programme for Areas Bordering Assam
- [id=6] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:4`) Seed Farm - Production of Cereals, Pulses, Oilseeds etc
- [id=7] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:5`) State Rice Mission
- [id=8] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:6`) Winter Cropping and Development of Cultivable Land
- [id=9] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:7`) Seed Testing Lab and Seed Certification
- [id=10] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:8`) Fertilizer Distribution
- [id=11] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:9`) Soil Testing Lab
- [id=12] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:10`) Organic Manures including Vermicompost and Compost Pit
- [id=13] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:11`) Plant Protection including IPM
- [id=14] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:12`) Rice Development through Cluster Approach
- [id=15] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:13`) Maize Development through Cluster Approach
- [id=16] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:14`) Agriculture Information Unit
- [id=17] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:15`) Farmers Training Institute
- [id=18] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:16`) Popularising of Improved Agriculture Implements etc.
- [id=19] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:17`) Corpus Fund on Crop Insurance
- [id=20] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:18`) Jute Technology Mission
- [id=21] (data.gov.in `6cccc3b5-992a-4f00-846a-530209ea56f1:19`) Land Reclamation

## Duplicates Check

- Identical `content_hash` groups: 0
- Identical `(name, state)` groups: 8

- Name `implementation of e -governance` (state=`Meghalaya`, x2): keys=6cccc3b5-992a-4f00-846a-530209ea56f1:2, 6cccc3b5-992a-4f00-846a-530209ea56f1:27
- Name `isopom - officers training` (state=``, x2): keys=4308a559-3ff1-42a2-ae79-c1f5535b515d:23, 4308a559-3ff1-42a2-ae79-c1f5535b515d:24
- Name `mha housing assistance norms - fully damaged/ destroyed houses (i) pucca house)` (state=``, x2): keys=f74301fd-8f97-4641-b51b-31b4f3e205b5:0, f74301fd-8f97-4641-b51b-31b4f3e205b5:1
- Name `organic manures including vermicompost and compost pit` (state=`Meghalaya`, x2): keys=6cccc3b5-992a-4f00-846a-530209ea56f1:10, 6cccc3b5-992a-4f00-846a-530209ea56f1:30
- Name `paramparagat krishi vikas yojana (pkvy) - na` (state=``, x2): keys=b4777ac5-0d64-4552-a8ba-d189033fb368:9, b4777ac5-0d64-4552-a8ba-d189033fb368:25
- Name `paramparagat krishi vikas yojana (pkvy) - total` (state=``, x6): keys=b4777ac5-0d64-4552-a8ba-d189033fb368:4, b4777ac5-0d64-4552-a8ba-d189033fb368:14, b4777ac5-0d64-4552-a8ba-d189033fb368:20, b4777ac5-0d64-4552-a8ba-d189033fb368:26, b4777ac5-0d64-4552-a8ba-d189033fb368:30, b4777ac5-0d64-4552-a8ba-d189033fb368:34
- Name `plant protection including ipm` (state=`Meghalaya`, x2): keys=6cccc3b5-992a-4f00-846a-530209ea56f1:11, 6cccc3b5-992a-4f00-846a-530209ea56f1:31
- Name `promotion of organic farming (nmsa) - na` (state=``, x2): keys=77d80e62-46f2-4145-83ba-a12fdecbe06c:3, 5fa9764d-22f4-42e3-a36f-3ec42046c836:3

## Notes & Exclusions

- `https://data.gov.in` HTML frontend returned HTTP 403 three times and was stopped per Hard Rule R3; catalog discovery and dataset extraction ran cleanly via `https://api.data.gov.in`.
- `myScheme` (`https://www.myscheme.gov.in`) was skipped because `myscheme_authorised` is `false` in `config.json` (Hard Rule R2).
- `data/pdf_sources.csv` was not present, so Step 6 PDF ingestion was skipped.
