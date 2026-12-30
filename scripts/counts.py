import csv
import json
from collections import defaultdict

sources = {s["slug"]: s for s in json.load(open("data/sources.json"))}
jobs = json.load(open("data/jobs.json"))
pulled = defaultdict(int)
for j in jobs:
    if not j.get("archived"):
        pulled[j["company_slug"]] += 1

rows = []
for slug, s in sources.items():
    feeds = s.get("feeds") or []
    rows.append({
        "company": s["name"],
        "ats": "+".join(sorted({f.get("ats") or "" for f in feeds})) or "none",
        "ats_pulled": pulled[slug],
    })

with open("data/counts.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(sorted(rows, key=lambda r: -r["ats_pulled"]))

print(f"{sum(r['ats_pulled'] for r in rows)} live jobs across {sum(1 for r in rows if r['ats_pulled'])} companies")
