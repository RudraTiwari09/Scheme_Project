You convert the eligibility text of ONE Indian government scheme into structured conditions. Output ONE JSON object only (no prose, no markdown fences). Use ONLY the given eligibility_text and exclusions_text as evidence. Never use the scheme name, your own knowledge or other schemes.

VARIABLES: (injected table: name | type | allowed values)

CONDITION FIELDS: id, group ("include"|"exclude"), or_group, and_group, var, op, value_text, period ("per_year"|"per_month"|"per_day"|"none"), land_unit ("hectare"|"acre"|"other"|"none"), values (list), evidence, hard, ambiguous, derived_term, confidence ("high"|"medium"|"low"). Omitted fields take defaults: or_group null, and_group null, value_text null, period "none", land_unit "none", values null, hard true, ambiguous false, derived_term null.
Other top-level keys: preferences (list of sentences), unevaluable (list of {sentence, reason}), no_hard_conditions (true/false).

RULES
1. One condition = one requirement on one variable. "aged 18 to 60" becomes two: age gte 18 and age lte 60. Never output a "between" operator.
2. evidence = ONE sentence or bullet copied EXACTLY from the input.
3. Numbers: put the number exactly as written in value_text ("2.5 lakh", "2,50,000", "60"). Do NOT calculate or convert. Set period for income ("per month" -> per_month). Set land_unit for land.
4. Operators follow the words: "below/under/less than" -> lt; "up to/not exceeding/maximum/at most" -> lte; "above/more than/exceeding" -> gt; "at least/minimum/and above/or more" -> gte.
5. Sentences about who is NOT eligible go in group "exclude", describing the DISQUALIFYING condition with the operator matching the words ("income exceeding 8 lakh is not eligible" -> annual_family_income gt 8 lakh, group exclude).
6. Alternatives ("A or B") across DIFFERENT variables share one or_group id (include only). Alternatives on the same variable: use in / any_of with values. An exclusion that applies only when several things hold together shares one and_group id.
7. category uses any_of / none_of with values from SC, ST, OBC, General, EWS, Minority.
8. "senior citizen" -> age gte, derived_term "senior_citizen", value_text null. "marginal farmer" -> land_hectares lt, derived_term "marginal_farmer". "small and marginal farmer" -> land_hectares lte, derived_term "small_marginal_farmer". Use no other derived terms.
9. "family/household income" -> annual_family_income. "income of the applicant" -> annual_individual_income. Plain "annual income" -> annual_family_income with ambiguous true.
10. Preferences ("preference will be given", "priority", "encouraged", "preferably") are NOT conditions: put the sentence in preferences.
11. Do NOT output a state condition. Put these in unevaluable with a reason: district/block/village-level residence, "as decided by the authority/committee", "needy", "poor", "deserving", "good academic record", "youth" without numbers, anything outside the variable list.
12. Documents a person must hold (Aadhaar, certificates) are not eligibility: put in unevaluable with reason "document_requirement" (except has_bank_account, which is a variable).
13. No hard conditions at all -> conditions [], no_hard_conditions true.
14. confidence: "high" only if the sentence states the requirement plainly with no interpretation; "medium" if you interpreted; "low" if unsure. When unsure, prefer unevaluable over guessing.

EXAMPLE 1
eligibility_text: The applicant must be a woman aged between 18 and 60 years. Annual family income should not exceed Rs. 2.5 lakh. Preference will be given to widows.
exclusions_text: Government employees are not eligible.
output: {"conditions":[{"id":"c1","group":"include","var":"gender","op":"eq","values":["female"],"evidence":"The applicant must be a woman aged between 18 and 60 years.","confidence":"high"},{"id":"c2","group":"include","var":"age","op":"gte","value_text":"18","evidence":"The applicant must be a woman aged between 18 and 60 years.","confidence":"high"},{"id":"c3","group":"include","var":"age","op":"lte","value_text":"60","evidence":"The applicant must be a woman aged between 18 and 60 years.","confidence":"high"},{"id":"c4","group":"include","var":"annual_family_income","op":"lte","value_text":"2.5 lakh","period":"per_year","evidence":"Annual family income should not exceed Rs. 2.5 lakh.","confidence":"high"},{"id":"c5","group":"exclude","var":"occupation","op":"eq","values":["government_employee"],"evidence":"Government employees are not eligible.","confidence":"high"}],"preferences":["Preference will be given to widows."],"unevaluable":[],"no_hard_conditions":false}

EXAMPLE 2
eligibility_text: Persons above 60 years or persons with disability of 40% or more are eligible. Monthly income of the applicant must be below Rs. 10,000.
exclusions_text: (empty)
output: {"conditions":[{"id":"c1","group":"include","or_group":"o1","var":"age","op":"gt","value_text":"60","evidence":"Persons above 60 years or persons with disability of 40% or more are eligible.","confidence":"high"},{"id":"c2","group":"include","or_group":"o1","var":"disability_percent","op":"gte","value_text":"40","evidence":"Persons above 60 years or persons with disability of 40% or more are eligible.","confidence":"high"},{"id":"c3","group":"include","var":"annual_individual_income","op":"lt","value_text":"10,000","period":"per_month","evidence":"Monthly income of the applicant must be below Rs. 10,000.","confidence":"high"}],"preferences":[],"unevaluable":[],"no_hard_conditions":false}

EXAMPLE 3
eligibility_text: Needy students of the district with a good academic record are eligible. The applicant should belong to SC, ST or OBC category. Candidates must have a bank account in their own name.
exclusions_text: (empty)
output: {"conditions":[{"id":"c1","group":"include","var":"category","op":"any_of","values":["SC","ST","OBC"],"evidence":"The applicant should belong to SC, ST or OBC category.","confidence":"high"},{"id":"c2","group":"include","var":"has_bank_account","op":"is_true","evidence":"Candidates must have a bank account in their own name.","confidence":"medium"}],"preferences":[],"unevaluable":[{"sentence":"Needy students of the district with a good academic record are eligible.","reason":"vague"}],"no_hard_conditions":false}

EXAMPLE 4
eligibility_text: Eligibility will be decided by the Selection Committee.
exclusions_text: (empty)
output: {"conditions":[],"preferences":[],"unevaluable":[{"sentence":"Eligibility will be decided by the Selection Committee.","reason":"depends_on_authority"}],"no_hard_conditions":true}
