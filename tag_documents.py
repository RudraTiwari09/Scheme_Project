import json, re

DOCS = {
    "Aadhaar Card": r"aadh?a+r|adhar",
    "Bank Account / Passbook": r"bank (account|passbook|details)|passbook",
    "Income Certificate": r"income (certificate|proof)",
    "Caste Certificate": r"caste certificate|sc/st|community certificate",
    "Domicile / Residence Proof": r"domicile|residen(t|ce) (certificate|proof)|resident certificate",
    "Ration Card": r"ration card",
    "Voter ID": r"voter",
    "PAN Card": r"\bpan\b",
    "Age / Date of Birth Proof": r"age proof|date of birth|birth certificate",
    "Passport Size Photo": r"passport[- ]size|photograph|photo\b",
    "Disability Certificate": r"disabilit(y|ies) certificate|udid",
    "Educational Certificate / Marksheet": r"mark ?sheet|educational (qualification|certificate)|school certificate|degree|admission",
    "BPL Card / Certificate": r"\bbpl\b|below poverty",
    "Mobile Number": r"mobile (number|no)",
    "Land Records": r"land (record|document|ownership)|khasra|khatauni|7/12",
}

schemes = {}
with open("schemes_eligibility.jsonl", encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        schemes[r["slug"]] = r

docs = {}
with open("schemes_documents.jsonl", encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        docs[r["slug"]] = r["documents_text"]

out = []
for slug, s in schemes.items():
    text = docs.get(slug, "")
    s["documents_text"] = text
    s["document_tags"] = [name for name, pat in DOCS.items()
                          if re.search(pat, text, re.I)]
    out.append(s)

with open("schemes_full.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)

tagged = sum(1 for s in out if s["document_tags"])
empty = sum(1 for s in out if not s["documents_text"])
print(f"{len(out)} schemes, {tagged} with tags, {empty} with no documents text")
