import json
import os
import re
import time
import urllib.request
from collections import Counter
from urllib.parse import urlparse, parse_qs

API = "https://api.getro.com/api/v2/collections/11609/search/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "Origin": "https://proptechtalent.org",
    "Referer": "https://proptechtalent.org/",
    "User-Agent": UA,
}
SNAPSHOT = "evidence/getro_jobs.json"


def call(path, body=None):
    time.sleep(1)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["results"]


def search_jobs(filters):
    jobs, page = [], 0
    while True:
        r = call("jobs", {"hitsPerPage": 20, "page": page, "filters": filters, "query": ""})
        jobs += r["jobs"]
        if not r["jobs"] or len(jobs) >= r["count"]:
            return jobs
        page += 1


def pull():
    companies, page = [], 0
    while True:
        r = call("companies", {"hitsPerPage": 12, "page": page, "filters": {}, "query": ""})
        if not r["companies"]:
            break
        companies += r["companies"]
        page += 1
    functions = call("job_functions")["job_functions"]
    roles = {}
    for fn in functions:
        for j in search_jobs({"job_functions": [fn]}):
            roles.setdefault(j["id"], []).append(fn)
    jobs = []
    for c in companies:
        for j in search_jobs({"organization.id": [c["id"]]}) if c["active_jobs_count"] else []:
            jobs.append({
                "id": j["id"],
                "getro_company_id": c["id"],
                "title": j["title"],
                "locations": j["locations"],
                "remote": "Remote" in j["searchable_locations"] or j.get("work_mode") == "remote",
                "url": j["url"],
                "posted": time.strftime("%Y-%m-%d", time.gmtime(j["created_at"])),
                "roles": roles.get(j["id"], []),
                "seniority": j.get("seniority"),
            })
    snap = {"pulled": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "job_functions": functions, "companies": companies, "jobs": jobs}
    with open(SNAPSHOT, "w") as f:
        json.dump(snap, f)
    return snap


PROBE = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
}
QUERIES = {
    "matterport": {"query": "matterport"},
    "building-engines-2-0eb35a3b-778b-4892-a632-2e498e373794": {"query": "building engines"},
}
SUBDOMAIN_ATS = {
    "breezy.hr": "breezy",
    "bamboohr.com": "bamboohr",
    "teamtailor.com": "teamtailor",
    "jobs.personio.de": "personio",
    "freshteam.com": "freshteam",
    "workable.com": "workable",
}
PATH_ATS = {
    "ats.rippling.com": "rippling",
    "jobs.gem.com": "gem",
    "apply.workable.com": "workable",
    "jobs.ashbyhq.com": "ashby",
    "jobs.lever.co": "lever",
}


def ats_of(url):
    u = urlparse(url)
    host, parts = u.netloc.lower().removeprefix("www."), [p for p in u.path.split("/") if p]
    query = parse_qs(u.query)
    if "greenhouse.io" in host:
        return "greenhouse", query.get("for", [None])[0] if parts[:1] == ["embed"] else (parts[0] if parts else None)
    if "gh_jid" in query:
        return "greenhouse", None
    if host in PATH_ATS and parts:
        return PATH_ATS[host], parts[0]
    if host.endswith(".myworkdayjobs.com"):
        site = next((p for p in parts if not re.fullmatch(r"[a-z]{2}-[A-Z]{2}", p)), "")
        return "workday", f"{host}/{site}"
    if host == "comeet.com" and len(parts) > 2:
        return "comeet", f"{parts[1]}/{parts[2]}"
    if host.endswith(".eightfold.ai"):
        return "eightfold", f"{host}?domain={host.split('.')[0]}.com"
    for suffix, ats in SUBDOMAIN_ATS.items():
        if host.endswith("." + suffix):
            return ats, host if ats == "teamtailor" else host.split(".")[0]
    return "other", host.removeprefix("www.")


def feed_titles(ats, tenant):
    try:
        req = urllib.request.Request(PROBE[ats].format(tenant), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except Exception:
        return set()
    jobs = data if ats == "lever" else data.get("jobs", [])
    return {(j.get("text") or j.get("title") or "").strip().lower() for j in jobs}


def probe(company, jobs):
    titles = {j["title"].strip().lower() for j in jobs}
    hosts = {urlparse(j["url"]).netloc.lower().removeprefix("www.") for j in jobs}
    names = {re.sub(r"-\d+(-.*)?$", "", company["slug"]), re.sub(r"[^a-z0-9]", "", company["name"].lower())}
    names |= {h.removeprefix("careers.").removeprefix("jobs.").split(".")[0] for h in hosts}
    for ats in PROBE:
        for name in sorted(names):
            if len(titles & feed_titles(ats, name)) >= len(titles) / 2:
                return ats, name
    return None


snap = json.load(open(SNAPSHOT)) if os.path.exists(SNAPSHOT) else pull()
by_company = {}
for j in snap["jobs"]:
    by_company.setdefault(j["getro_company_id"], []).append(j)

sources = []
for c in snap["companies"]:
    jobs = by_company.get(c["id"], [])
    feeds = []
    for (ats, tenant), n in Counter(ats_of(j["url"]) for j in jobs).most_common():
        if ats == "other" or tenant is None:
            ats, tenant = probe(c, jobs) or (ats, tenant)
        feed = {"ats": ats, "tenant": tenant, "getro_jobs": n, **QUERIES.get(c["slug"], {})}
        if all((f["ats"], f["tenant"]) != (ats, tenant) for f in feeds):
            feeds.append(feed)
    domain = c.get("domain")
    sources.append({
        "getro_id": c["id"],
        "name": c["name"],
        "slug": c["slug"],
        "domain": domain,
        "logo": f"https://www.google.com/s2/favicons?domain={domain}&sz=128" if domain else c.get("logo_url"),
        "sectors": c.get("topics", []),
        "stage": c.get("stage"),
        "getro_jobs_search": len(jobs),
        "getro_companies_endpoint": c["active_jobs_count"],
        "feeds": feeds,
    })

with open("data/sources.json", "w") as f:
    json.dump(sources, f, indent=1)
print(len(sources), "companies,", len(snap["jobs"]), "jobs")
print(Counter(f["ats"] for s in sources for f in s["feeds"]))
