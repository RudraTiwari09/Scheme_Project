import csv, html, json, os, re, sys, time
import requests

LIST_FILE = "schemes_list.jsonl"
OUT_FILE = "schemes_eligibility.jsonl"
FAILED_FILE = "failed_slugs.txt"
BASE = "https://www.myscheme.gov.in/api/apisetu/schemes"
DELAY = 1.5
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/26.6.2 Safari/605.1.15")


def clean(text):
    """Turn the site's markdown-ish text into plain readable text."""
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<br\s*/?>", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def labels(items):
    return [i.get("label") for i in (items or []) if isinstance(i, dict)]


# 1. Load the list (dedupe by slug)
schemes = {}
with open(LIST_FILE, encoding="utf-8") as f:
    for line in f:
        rec = json.loads(line)
        schemes.setdefault(rec["slug"], rec)
print(f"{len(schemes)} schemes in list")

# 2. Resume: skip slugs already saved
done = set()
if os.path.exists(OUT_FILE):
    with open(OUT_FILE, encoding="utf-8") as f:
        for line in f:
            done.add(json.loads(line)["slug"])
print(f"{len(done)} already done")

session = requests.Session()
todo = [s for s in schemes if s not in done]

with open(OUT_FILE, "a", encoding="utf-8") as out, \
     open(FAILED_FILE, "a", encoding="utf-8") as failed:
    for n, slug in enumerate(todo, 1):
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Referer": f"https://www.myscheme.gov.in/schemes/{slug}",
            "User-Agent": UA,
        }
        data = None
        for attempt in range(3):
            try:
                r = session.get(BASE, params={"slug": slug, "lang": "en"},
                                headers=headers, timeout=30)
            except requests.RequestException as e:
                print(f"{slug}: network error ({e}), retrying")
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code in (403, 429):
                print(f"Got {r.status_code} on {slug}. Stopping. "
                      "Wait a while, then run again to resume.")
                sys.exit(1)
            if r.status_code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code == 200:
                try:
                    data = r.json().get("data")
                except ValueError:
                    data = None
            break

        if not data or "en" not in data:
            failed.write(slug + "\n")
            failed.flush()
            print(f"[{n}/{len(todo)}] {slug}: FAILED")
            time.sleep(DELAY)
            continue

        en = data["en"]
        basic = en.get("basicDetails") or {}
        elig = en.get("eligibilityCriteria") or {}
        content = en.get("schemeContent") or {}
        lst = schemes[slug]

        record = {
            "slug": slug,
            "scheme_id": data.get("_id"),
            "name": basic.get("schemeName") or lst.get("schemeName"),
            "short_title": basic.get("schemeShortTitle"),
            "url": f"https://www.myscheme.gov.in/schemes/{slug}",
            "level": (basic.get("level") or {}).get("label") or lst.get("level"),
            "scheme_type": (basic.get("schemeType") or {}).get("label"),
            "states": lst.get("beneficiaryState"),
            "ministry": (basic.get("nodalMinistryName") or {}).get("label"),
            "department": basic.get("nodalDepartmentName"),
            "categories": labels(basic.get("schemeCategory")),
            "target_beneficiaries": labels(basic.get("targetBeneficiaries")),
            "tags": basic.get("tags"),
            "dbt_scheme": basic.get("dbtScheme"),
            "brief_description": content.get("briefDescription") or lst.get("briefDescription"),
            "eligibility": clean(elig.get("eligibilityDescription_md")),
            "exclusions": clean(en.get("schemeContent", {}).get("exclusions_md")),
            "age_ranges": lst.get("age"),
            "close_date": lst.get("schemeCloseDate"),
        }
        out.write(json.dumps(record, ensure_ascii=False) + "\n")
        out.flush()
        if n % 25 == 0 or n == len(todo):
            print(f"[{n}/{len(todo)}] last: {slug}")
        time.sleep(DELAY)

# 3. Build final JSON + CSV from everything saved
rows = []
with open(OUT_FILE, encoding="utf-8") as f:
    rows = [json.loads(line) for line in f]

with open("schemes_eligibility.json", "w", encoding="utf-8") as f:
    json.dump(rows, f, ensure_ascii=False, indent=2)

def flat(v):
    if isinstance(v, list):
        return " | ".join(str(x) for x in v)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    return v

if rows:
    with open("schemes_eligibility.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for row in rows:
            w.writerow({k: flat(v) for k, v in row.items()})

print(f"Done. {len(rows)} schemes saved to schemes_eligibility.json and .csv")
