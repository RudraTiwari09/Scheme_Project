import html, json, os, re, sys, time
import requests

IN_FILE = "schemes_eligibility.jsonl"
OUT_FILE = "schemes_documents.jsonl"
FAILED_FILE = "failed_documents.txt"
BASE = "https://www.myscheme.gov.in/api/apisetu/schemes/{sid}/documents"
DELAY = 1.5
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/26.6.2 Safari/605.1.15")


def clean(text):
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<br\s*/?>", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


schemes = []
with open(IN_FILE, encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        if r.get("scheme_id"):
            schemes.append((r["slug"], r["scheme_id"]))

done = set()
if os.path.exists(OUT_FILE):
    with open(OUT_FILE, encoding="utf-8") as f:
        done = {json.loads(l)["slug"] for l in f}

todo = [(s, i) for s, i in schemes if s not in done]
print(f"{len(schemes)} schemes, {len(done)} done, {len(todo)} to fetch")

session = requests.Session()
with open(OUT_FILE, "a", encoding="utf-8") as out, \
     open(FAILED_FILE, "a", encoding="utf-8") as failed:
    for n, (slug, sid) in enumerate(todo, 1):
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Referer": f"https://www.myscheme.gov.in/schemes/{slug}",
            "User-Agent": UA,
        }
        payload = None
        for attempt in range(3):
            try:
                r = session.get(BASE.format(sid=sid), params={"lang": "en"},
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
                    payload = r.json().get("data")
                except ValueError:
                    payload = None
            break

        if payload is None:
            failed.write(slug + "\n")
            failed.flush()
            print(f"[{n}/{len(todo)}] {slug}: FAILED")
        else:
            en = payload.get("en") or {}
            rec = {
                "slug": slug,
                "scheme_id": sid,
                "documents_text": clean(en.get("documentsRequired_md")),
            }
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            if n % 25 == 0 or n == len(todo):
                print(f"[{n}/{len(todo)}] last: {slug}")
        time.sleep(DELAY)

print("Done.")
