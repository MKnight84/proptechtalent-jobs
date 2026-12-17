import csv
import json
import sys
from collections import defaultdict

sources = {s["slug"]: s for s in json.load(open("data/sources.json"))}
report = json.load(open("evidence/scrape_report.json"))
pulled, ats, errors = defaultdict(int), defaultdict(set), defaultdict(list)
for j in json.load(open("data/jobs.json")):
    pulled[j["company_slug"]] += 1
for r in report:
    ats[r["slug"]].add(r["ats"])
    if r["error"]:
        errors[r["slug"]].append(f"{r['ats']}:{r['tenant']} {r['error']}")

rows = []
for slug, s in sources.items():
    rows.append({
        "company": s["name"],
        "ats": "+".join(sorted(ats[slug])) or "none",
        "getro_jobs_search": s["getro_jobs_search"],
        "getro_companies_endpoint": s["getro_companies_endpoint"],
        "ats_pulled": pulled[slug],
        "delta": pulled[slug] - s["getro_jobs_search"],
        "note": "; ".join(errors[slug]),
    })
with open("evidence/counts.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(sorted(rows, key=lambda r: -r["getro_jobs_search"]))

total = sum(r["getro_jobs_search"] for r in rows)
matched = sum(min(r["ats_pulled"], r["getro_jobs_search"]) for r in rows)
print(f"getro {total}, pulled {sum(r['ats_pulled'] for r in rows)}, covered {matched} ({matched / total:.1%})")
print(f"exact match {sum(1 for r in rows if r['delta'] == 0)} of {len(rows)} companies")
for r in rows:
    if r["delta"] and "-v" in sys.argv:
        print(r["company"], r["ats"], r["getro_jobs_search"], r["ats_pulled"], r["delta"], r["note"])
