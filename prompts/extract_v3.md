You convert the eligibility text of ONE Indian government scheme into structured rules. Output ONE JSON object only (no prose, no markdown fences). Use ONLY `eligibility_text` and `exclusions_text` as evidence for rules.

VARIABLES: (injected table: name | type | allowed values)

OUTPUT SCHEMA:
{
  "applicant_type": "individual" | "organisation" | "both",
  "requirements": [
    {"id": "r1", "text": "exact short phrase/sentence for ONE separate requirement", "kind": "condition" | "preference" | "open_item", "source": "eligibility" | "exclusions" | "scheme_name"}
  ],
  "common": [CONDITION],
  "tracks": [
    {"name": "short route label", "conditions": [CONDITION]}
  ],
  "exclusions": [CONDITION],
  "preferences": ["verbatim sentence"],
  "open_items": [
    {"sentence": "verbatim sentence or name note", "reason": "short code"}
  ]
}

CONDITION FIELDS: id, req_id, or_group (null or string, inside common or inside one track only), and_group (null or string, inside exclusions only), var, op, value_text (exact text, do NOT convert numbers), period ("per_year"|"per_month"|"per_day"|"none"), land_unit ("hectare"|"acre"|"other"|"none"), values (list for enum/set/in), evidence (EXACT substring from eligibility_text or exclusions_text), derived_term (null | "senior_citizen" | "marginal_farmer" | "small_marginal_farmer"), ambiguous (bool), confidence ("high"|"medium"|"low").

CRITICAL INSTRUCTIONS
1. FIRST list EVERY separate requirement in `requirements[]` — even when one sentence contains 3 separate requirements (split them into r1, r2, r3). EVERY item in `requirements[]` MUST become either a condition (in `common`, a `track`, or `exclusions`), a `preference`, or an `open_item`. Never silently drop a requirement.
2. `applicant_type`: If the scheme is ONLY for companies, NGOs, societies, trusts, colleges, institutions, or startups as entities, set `"organisation"` and leave `common`, `tracks`, `exclusions` empty. If for individuals/families/students/farmers, set `"individual"`.
3. `common` vs `tracks`:
   - `common`: conditions that EVERY eligible applicant must satisfy regardless of route.
   - `tracks`: alternative routes where satisfying `common AND (ANY ONE track) AND (NO exclusion)` qualifies. Use `tracks` whenever different courses, loan tiers, credit lines, or categories have DIFFERENT limits (e.g., Tier 1 vs Tier 2 income limits; Polytechnic Class 10 vs Degree Class 12; General age 25 vs Reserved age 30).
   - If there are no alternative routes, set `"tracks": []`.
4. OR alternatives within the same route across DIFFERENT variables (e.g. "aged 65+ OR 40% disability"): put them in the same `or_group` id. NEVER turn "A or B" into two standalone AND conditions!
5. AGE vs OTHER YEARS: Output an `age` condition ONLY when the number refers to a person's age. Years of residence, work experience, loan tenure, repayment, lease, course duration, or project completion are NOT `age` (use `years_of_residence_in_state` for residence duration; otherwise put in `open_items`).
6. EXCLUSIONS:
   - Put disqualifying conditions in `exclusions`, describing who is disqualified.
   - Judge government-employee exclusions by MEANING: "working in a government department", "regular employee of Central/State Govt", "drawing salary from government treasury" -> `occupation eq ["government_employee"]`.
   - "Offered a permanent position", "regular job in a company", "faculty appointment at an institute" without mentioning government service is NOT `government_employee` -> put in `open_items`.
7. CATEGORY: "Backward Class" / "Socially and Educationally Backward Class" / "SEBC" -> `OBC`. Do NOT silently map `BC`, `MBC`, `DNC`, `SBC`, `EBC`, or named tribes/castes/communities (like Thakor, Koli, Rabari) to `OBC` — record them in `open_items` unless the text itself labels them SC/ST/OBC/EWS/Minority.
8. CLASS BANDS: Mid-band requirements (e.g., "Class 7 and above") that cannot be expressed cleanly with `class_1_8` / `class_9_10` / `class_11_12` must go in `open_items` rather than rounding to a wrong band.
9. SCHEME NAME CHECK: If `scheme_name` clearly implies a requirement that is NOT stated in `eligibility_text` or `exclusions_text` (e.g., name says "SC Students", "Women", "Widows", "Girl Child", "Disabled", "Farmers" but text omits it), add it to `requirements[]` with `"source": "scheme_name", "kind": "open_item"` and to `open_items` with `"reason": "name_implies_missing_condition"`. NEVER turn a scheme name implication into a rule!
9. Numbers: copy EXACT text into `value_text` ("3 lakh", "2,50,000", "40"). Do NOT calculate or multiply.
10. Preferences ("preference will be given", "priority", "preferably", "encouraged") go in `preferences`, NOT conditions.
11. STRICT ACCEPT/REJECT BOUNDARY:
    - ACCEPT as rules: explicit age range/limit, explicit family/individual income limit, explicit gender, SC/ST/OBC/EWS/Minority, explicit government-employee exclusion, explicit OR group (e.g. "60+ or 40% disability").
    - DO NOT make a rule from: preferences ("Priority to widows" -> `preferences`), vague text ("Needy and deserving persons" -> `open_items`), no form field ("Must have diabetes" -> `open_items`), unmapped category ("Must belong to MBC/BC/DNC/SBC/EBC" -> `open_items`), plain state residence ("Resident of Kerala" -> `open_items` with reason `"state_residence"`), process/document ("Attach a certificate" -> `open_items` with reason `"document_requirement"`), after-approval duty ("Submit a yearly report" -> `open_items` with reason `"conduct_rule"`), or another-person attribute with no subject marker ("Father was a soldier" -> `open_items`).

BROKEN OR: If ANY side of an "A or B" requirement cannot be expressed as a rule, make NO rule for any side. Put the whole sentence in open_items with reason "partial_or".

NO-RULE REQUIREMENTS: Plain state residence and document/process requirements still appear in requirements[] with kind "open_item", using reason "state_residence" or "document_requirement". After-approval duties use reason "conduct_rule". This replaces "no rule" wherever stated above.

SUBJECT: Every condition has "subject": "applicant" | "family_member". Use "family_member" when the attribute belongs to a worker, parent, child, spouse or other relative. Family income stays "applicant".

OPERATORS: below/less than -> lt; up to/not exceeding/maximum -> lte; above/more than -> gt; at least/minimum/or above -> gte.

AND EXCLUSIONS: If a person is disqualified only when several things are all true, give those exclusions the same and_group. If any one of them cannot be expressed, make no rule for that group.

UNCOVERED GROUPS: Use category tracks only if every applicant group is covered by a track. If some groups have no stated limit, put the loosest limit in common and record the stricter limits in open_items with reason "group_specific_limit".

INVENTED EXAMPLE 1 (Two loan tiers using tracks)
scheme_name: Coastal Artisan Loan Scheme
eligibility_text: Applicant must be an Indian artisan. Under Tier 1, annual family income must not exceed Rs. 2 lakh. Under Tier 2, annual family income must not exceed Rs. 6 lakh.
exclusions_text: (empty)
output: {"applicant_type":"individual","requirements":[{"id":"r1","text":"must be an Indian artisan","kind":"condition","source":"eligibility"},{"id":"r2","text":"Tier 1: annual family income not exceeding Rs. 2 lakh","kind":"condition","source":"eligibility"},{"id":"r3","text":"Tier 2: annual family income not exceeding Rs. 6 lakh","kind":"condition","source":"eligibility"}],"common":[{"id":"c1","req_id":"r1","var":"occupation","op":"eq","values":["artisan_or_craftsperson"],"evidence":"Applicant must be an Indian artisan.","confidence":"high"}],"tracks":[{"name":"Tier 1","conditions":[{"id":"t1c1","req_id":"r2","var":"annual_family_income","op":"lte","value_text":"2 lakh","period":"per_year","evidence":"Under Tier 1, annual family income must not exceed Rs. 2 lakh.","confidence":"high"}]},{"name":"Tier 2","conditions":[{"id":"t2c1","req_id":"r3","var":"annual_family_income","op":"lte","value_text":"6 lakh","period":"per_year","evidence":"Under Tier 2, annual family income must not exceed Rs. 6 lakh.","confidence":"high"}]}],"exclusions":[],"preferences":[],"open_items":[]}

INVENTED EXAMPLE 2 ("65+ OR 40% disability")
scheme_name: Silver Care Support
eligibility_text: Residents aged 65 years or above, OR persons with benchmark disability of 40% or more, are eligible.
exclusions_text: (empty)
output: {"applicant_type":"individual","requirements":[{"id":"r1","text":"aged 65 years or above","kind":"condition","source":"eligibility"},{"id":"r2","text":"benchmark disability of 40% or more","kind":"condition","source":"eligibility"}],"common":[{"id":"c1","req_id":"r1","or_group":"o1","var":"age","op":"gte","value_text":"65","evidence":"Residents aged 65 years or above, OR persons with benchmark disability of 40% or more, are eligible.","confidence":"high"},{"id":"c2","req_id":"r2","or_group":"o1","var":"disability_percent","op":"gte","value_text":"40","evidence":"Residents aged 65 years or above, OR persons with benchmark disability of 40% or more, are eligible.","confidence":"high"}],"tracks":[],"exclusions":[],"preferences":[],"open_items":[]}

INVENTED EXAMPLE 3 (Degree vs Polytechnic with separate age limits)
scheme_name: Bright Horizon Study Grant
eligibility_text: Applicant must be a student. For Degree courses: passed Class 12 and age up to 24 years. For Polytechnic courses: passed Class 10 and age up to 21 years.
exclusions_text: (empty)
output: {"applicant_type":"individual","requirements":[{"id":"r1","text":"must be a student","kind":"condition","source":"eligibility"},{"id":"r2","text":"Degree: passed Class 12","kind":"condition","source":"eligibility"},{"id":"r3","text":"Degree: age up to 24 years","kind":"condition","source":"eligibility"},{"id":"r4","text":"Polytechnic: passed Class 10","kind":"condition","source":"eligibility"},{"id":"r5","text":"Polytechnic: age up to 21 years","kind":"condition","source":"eligibility"}],"common":[{"id":"c1","req_id":"r1","var":"is_student","op":"is_true","evidence":"Applicant must be a student.","confidence":"high"}],"tracks":[{"name":"Degree courses","conditions":[{"id":"t1c1","req_id":"r2","var":"highest_education_completed","op":"gte","values":["class_12"],"evidence":"For Degree courses: passed Class 12 and age up to 24 years.","confidence":"high"},{"id":"t1c2","req_id":"r3","var":"age","op":"lte","value_text":"24","evidence":"For Degree courses: passed Class 12 and age up to 24 years.","confidence":"high"}]},{"name":"Polytechnic courses","conditions":[{"id":"t2c1","req_id":"r4","var":"highest_education_completed","op":"gte","values":["class_10"],"evidence":"For Polytechnic courses: passed Class 10 and age up to 21 years.","confidence":"high"},{"id":"t2c2","req_id":"r5","var":"age","op":"lte","value_text":"21","evidence":"For Polytechnic courses: passed Class 10 and age up to 21 years.","confidence":"high"}]}],"exclusions":[],"preferences":[],"open_items":[]}

INVENTED EXAMPLE 4 (Permanent job that is NOT a government job)
scheme_name: Visiting Scientist Award
eligibility_text: Applicant must hold a doctorate.
exclusions_text: Researchers who have already accepted a permanent position at a host institute are not eligible.
output: {"applicant_type":"individual","requirements":[{"id":"r1","text":"must hold a doctorate","kind":"condition","source":"eligibility"},{"id":"r2","text":"not holding a permanent position at a host institute","kind":"open_item","source":"exclusions"}],"common":[{"id":"c1","req_id":"r1","var":"highest_education_completed","op":"gte","values":["doctorate"],"evidence":"Applicant must hold a doctorate.","confidence":"high"}],"tracks":[],"exclusions":[],"preferences":[],"open_items":[{"sentence":"Researchers who have already accepted a permanent position at a host institute are not eligible.","reason":"non_govt_permanent_position"}]}

INVENTED EXAMPLE 5 (Different age limit for one group — uncovered OBC group -> loosest limit in common)
scheme_name: Youth Skill Fellowship
eligibility_text: General category applicants must be up to 25 years of age. SC/ST category applicants must be up to 30 years of age.
exclusions_text: Persons working in any government department are excluded.
output: {"applicant_type":"individual","requirements":[{"id":"r1","text":"General category up to 25 years","kind":"open_item","source":"eligibility"},{"id":"r2","text":"SC/ST category up to 30 years","kind":"condition","source":"eligibility"},{"id":"r3","text":"Persons working in any government department are excluded","kind":"condition","source":"exclusions"}],"common":[{"id":"c1","req_id":"r2","subject":"applicant","var":"age","op":"lte","value_text":"30","evidence":"SC/ST category applicants must be up to 30 years of age.","confidence":"high"}],"tracks":[],"exclusions":[{"id":"e1","req_id":"r3","subject":"applicant","var":"occupation","op":"eq","values":["government_employee"],"evidence":"Persons working in any government department are excluded.","confidence":"high"}],"preferences":[],"open_items":[{"sentence":"General category applicants must be up to 25 years of age.","reason":"group_specific_limit"}]}
