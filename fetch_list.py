import json, os, sys, time
import requests

BASE = "https://www.myscheme.gov.in/api/apisetu/search/schemes"
HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.myscheme.gov.in/search",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.6.2 Safari/605.1.15",
}
SIZE = 10
DELAY = 1.5
OUT = "schemes_list.jsonl"

# Resume support: count what we already saved
done = 0
if os.path.exists(OUT):
    with open(OUT, encoding="utf-8") as f:
        done = sum(1 for _ in f)
start = done
print(f"Resuming from record {start}")

total = None
with open(OUT, "a", encoding="utf-8") as out:
    while total is None or start < total:
        params = {"lang": "en", "q": "[]", "keyword": "", "sort": "schemename-asc",
                  "from": start, "size": SIZE}
        r = requests.get(BASE, params=params, headers=HEADERS, timeout=30)
        if r.status_code in (403, 429):
            print(f"Got {r.status_code}. Stopping. Wait a while before retrying.")
            sys.exit(1)
        r.raise_for_status()
        hits = r.json()["data"]["hits"]
        total = hits["page"]["total"]
        items = hits["items"]
        if not items:
            break
        for it in items:
            record = {"id": it["id"], **it["fields"]}
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
        out.flush()
        start += len(items)
        print(f"{start}/{total}")
        time.sleep(DELAY)

print("Done.")
