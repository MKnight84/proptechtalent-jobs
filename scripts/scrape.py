import html
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TODAY = date.today()

ROLES = [
    ("Other Engineering", r"mechanic|electrical|civil|hardware|robotics|manufacturing|structural|chemical|draft"),
    ("Software Engineering", r"software|engineering|developer|frontend|backend|full.?stack|devops|sre|platform|ios|android|machine learning|\bml\b|\bai\b"),
    ("Data Science", r"\bdata\b|analytic|scientist|\bbi\b|insights"),
    ("Product", r"\bproduct\b"),
    ("Design", r"design|\bux\b|\bui\b|creative"),
    ("Sales & Business Development", r"sales|business development|account (executive|manager)|\bbdr\b|\bsdr\b|partnership|revenue|growth|leasing agent|real estate agent"),
    ("Marketing & Communications", r"marketing|communications|brand|content|\bpr\b|social media|seo"),
    ("Customer Service", r"customer|support|success|client|service rep|concierge|guest|front desk"),
    ("Operations", r"operations|\bops\b|logistic|warehouse|field|facilities|supply chain|technician|driver|construction|installer|showing agent"),
    ("Accounting & Finance", r"financ|accounting|accountant|\btax\b|payroll|treasury|\bfp&a\b|controller|billing|audit"),
    ("People & HR", r"\bhr\b|human resources|people|talent|recruit"),
    ("Legal", r"legal|counsel|attorney|paralegal"),
    ("Compliance / Regulatory", r"compliance|regulatory|risk"),
    ("IT", r"\bit\b|information technology|helpdesk|help desk|systems admin|network|security"),
    ("Quality Assurance", r"quality|\bqa\b|test"),
    ("Administration", r"admin|assistant|office manager|receptionist|coordinator"),
]
SENIORITY = [
    ("internship", r"\bintern(ship)?\b"),
    ("executive", r"\bchief\b|\bc[eftio]o\b|president|founder"),
    ("vice_president", r"\bvp\b|vice president|\bsvp\b|\bevp\b"),
    ("director", r"director|head of"),
    ("senior", r"senior|\bsr\.?\b|staff|principal|\blead\b"),
    ("entry_level", r"junior|\bjr\.?\b|entry|graduate|apprentice"),
    ("associate", r"associate|assistant"),
]


def fetch(url, body=None, as_text=False, extra=None):
    headers = {"User-Agent": UA, "Accept": "*/*" if as_text else "application/json", **(extra or {})}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    for wait in (5, 20, 60, None):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode("utf-8", "replace")
            return raw if as_text else json.loads(raw)
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait is None:
                raise
            time.sleep(wait)


def iso(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, timezone.utc).date().isoformat()
    return str(value)[:10]


def ago(text):
    text = text.lower()
    if "today" in text:
        return TODAY.isoformat()
    if "yesterday" in text:
        return (TODAY - timedelta(days=1)).isoformat()
    days = re.search(r"(\d+)", text)
    return (TODAY - timedelta(days=int(days.group(1)))).isoformat() if days else None


def job(id, title, locations, remote, url, posted, dept="", apply_url=None, comp=None):
    return {"id": id, "title": title, "locations": [l.strip() for l in locations if l and l.strip()], "remote": bool(remote),
            "url": url, "apply_url": apply_url or url, "posted": posted, "dept": dept or "", "comp": comp}


def comp(currency, low, high, period):
    if not (low or high):
        return None
    period = "year" if re.search(r"year|annual|salary", period or "", re.I) else "hour" if re.search(r"hour", period or "", re.I) else period
    return {"currency": currency or "USD", "min": low, "max": high, "period": period}


def greenhouse(token):
    base = f"https://boards-api.greenhouse.io/v1/boards/{token}"
    depts = {j["id"]: d["name"] for d in fetch(base + "/departments")["departments"] for j in d["jobs"]}
    return [job(f"gh-{j['id']}", j["title"], [(j.get("location") or {}).get("name")], "remote" in str(j.get("location")).lower(),
                j["absolute_url"], iso(j.get("first_published") or j.get("updated_at")), depts.get(j["id"]))
            for j in fetch(base + "/jobs")["jobs"]]


def ashby(name):
    out = []
    for j in fetch(f"https://api.ashbyhq.com/posting-api/job-board/{name}?includeCompensation=true")["jobs"]:
        if not j.get("isListed", True):
            continue
        pay = next((c for c in (j.get("compensation") or {}).get("summaryComponents", []) if c.get("compensationType") == "Salary"), None)
        out.append(job(f"ashby-{j['id']}", j["title"], [j.get("location")] + [s.get("location") for s in j.get("secondaryLocations", [])],
                       j.get("isRemote") or j.get("workplaceType") == "Remote", j["jobUrl"], iso(j.get("publishedAt")),
                       f"{j.get('department') or ''} {j.get('team') or ''}", j.get("applyUrl"),
                       pay and comp(pay.get("currencyCode"), pay.get("minValue"), pay.get("maxValue"), pay.get("interval"))))
    return out


def lever(company):
    out = []
    for j in fetch(f"https://api.lever.co/v0/postings/{company}?mode=json"):
        cat, pay = j.get("categories", {}), j.get("salaryRange") or {}
        out.append(job(f"lever-{j['id']}", j["text"], cat.get("allLocations") or [cat.get("location")], j.get("workplaceType") == "remote",
                       j["hostedUrl"], iso(j.get("createdAt")), f"{cat.get('department') or ''} {cat.get('team') or ''}", j.get("applyUrl"),
                       comp(pay.get("currency"), pay.get("min"), pay.get("max"), pay.get("interval"))))
    return out


def workday(tenant, query=""):
    host, site = tenant.split("/")
    api = f"https://{host}/wday/cxs/{host.split('.')[0]}/{site}/jobs"
    out, offset, total = [], 0, None
    while True:
        time.sleep(1)
        page = fetch(api, {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": query},
                     extra={"Origin": f"https://{host}", "Referer": f"https://{host}/{site}", "Accept-Language": "en-US"})
        total = total or page["total"]
        for j in (p for p in page["jobPostings"] if p.get("externalPath")):
            out.append(job(f"wd-{host.split('.')[0]}-{j['externalPath'].rsplit('_', 1)[-1]}", j["title"], [j.get("locationsText")],
                           "remote" in (j.get("locationsText") or "").lower(), f"https://{host}/{site}{j['externalPath']}", ago(j.get("postedOn", ""))))
        offset += 20
        if not page["jobPostings"] or offset >= total:
            return out


def eightfold(tenant, query=""):
    out, start = [], 0
    while True:
        host, domain = tenant.split("?")
        page = fetch(f"https://{host}/api/apply/v2/jobs?{domain}&start={start}&num=10&query={urllib.parse.quote(query)}")
        for j in page["positions"]:
            out.append(job(f"8f-{j['id']}", j["name"], j.get("locations") or [j.get("location")], j.get("work_location_option") == "remote_local",
                           j["canonicalPositionUrl"], iso(j.get("t_create")), f"{j.get('department') or ''} {j.get('business_unit') or ''}"))
        start += 10
        if not page["positions"] or start >= page["count"]:
            return out


def rippling(board):
    out, page = [], 0
    while True:
        data = fetch(f"https://ats.rippling.com/api/v2/board/{board}/jobs?page={page}")
        for j in data["items"]:
            out.append(job(f"rippling-{j['id']}", j["name"], [l.get("name") for l in j.get("locations", [])],
                           any(l.get("workplaceType") == "REMOTE" for l in j.get("locations", [])), j["url"], None, (j.get("department") or {}).get("name")))
        page += 1
        if page >= data["totalPages"]:
            return out


def gem(board):
    return [job(f"gem-{j['id']}", j["title"], [(j.get("location") or {}).get("name")], j.get("location_type") == "remote", j["absolute_url"],
                iso(j.get("first_published_at")), " ".join(d["name"] for d in j.get("departments", [])))
            for j in fetch(f"https://api.gem.com/job_board/v0/{board}/job_posts/")]


def workable(account):
    return [job(f"workable-{j['shortcode']}", j["title"], [", ".join(p for p in (j.get("city"), j.get("state"), j.get("country")) if p)],
                j.get("telecommuting"), j["url"], iso(j.get("published_on")), j.get("department"), j.get("application_url"))
            for j in fetch(f"https://apply.workable.com/api/v1/widget/accounts/{account}")["jobs"]]


def breezy(company):
    return [job(f"breezy-{j['id']}", j["name"], [(j.get("location") or {}).get("name")], (j.get("location") or {}).get("is_remote"),
                j["url"], iso(j.get("published_date")), (j.get("department") or ""))
            for j in fetch(f"https://{company}.breezy.hr/json")]


def bamboohr(company):
    out = []
    for j in fetch(f"https://{company}.bamboohr.com/careers/list")["result"]:
        loc = j.get("location") or {}
        out.append(job(f"bamboo-{company}-{j['id']}", j["jobOpeningName"], [", ".join(p for p in (loc.get("city"), loc.get("state")) if p)],
                       j.get("isRemote"), f"https://{company}.bamboohr.com/careers/{j['id']}", None, j.get("departmentLabel")))
    return out


def teamtailor(host):
    root = ET.fromstring(fetch(f"https://{host}/jobs.rss", as_text=True))
    ns = {"tt": "https://teamtailor.com/locations"}
    out = []
    for item in root.iter("item"):
        locs = [l.findtext("tt:city", "", ns) for l in item.iter("{https://teamtailor.com/locations}location")]
        posted = item.findtext("pubDate")
        out.append(job(f"tt-{item.findtext('guid')}", item.findtext("title"), locs, item.findtext("remoteStatus") in ("fully", "temporary"),
                       item.findtext("link"), posted and datetime.strptime(posted[:16], "%a, %d %b %Y").date().isoformat(), item.findtext("department")))
    return out


def personio(company):
    root = ET.fromstring(fetch(f"https://{company}.jobs.personio.de/xml", as_text=True))
    return [job(f"personio-{p.findtext('id')}", p.findtext("name"), [p.findtext("office")] + [o.text for o in p.iterfind("additionalOffices/office")],
                False, f"https://{company}.jobs.personio.de/job/{p.findtext('id')}", iso(p.findtext("createdAt")), p.findtext("department"))
            for p in root.iter("position")]


def freshteam(company):
    return [job(f"fresh-{j['id']}", j["title"], [(j.get("branch") or {}).get("city")], j.get("remote"),
                f"https://{company}.freshteam.com/jobs/{j['id']}", iso(j.get("created_at")), (j.get("job_role") or {}).get("name"))
            for j in fetch(f"https://{company}.freshteam.com/hire/widgets/jobs.json")["jobs"]]


def comeet(tenant):
    page = fetch(f"https://www.comeet.com/jobs/{tenant}", as_text=True)
    data = json.loads(re.search(r"COMPANY_POSITIONS_DATA\s*=\s*(\[.*?\]);\s*\n", page, re.S).group(1))
    return [job(f"comeet-{j['uid']}", j["name"], [(j.get("location") or {}).get("name")], (j.get("location") or {}).get("is_remote"),
                j["url_comeet_hosted_page"], iso(j.get("time_updated")), j.get("department"))
            for j in data]


ADAPTERS = {f.__name__: f for f in (greenhouse, ashby, lever, workday, eightfold, rippling, gem, workable, breezy, bamboohr, teamtailor, personio, freshteam, comeet)}
ATS_PREFIX = {
    "greenhouse": "gh-", "ashby": "ashby-", "lever": "lever-", "workday": "wd-", "eightfold": "8f-",
    "rippling": "rippling-", "gem": "gem-", "workable": "workable-", "breezy": "breezy-", "bamboohr": "bamboo-",
    "teamtailor": "tt-", "personio": "personio-", "freshteam": "fresh-", "comeet": "comeet-",
}


def first_match(table, text):
    return [name for name, pattern in table if re.search(pattern, text, re.I)]


def normalize(raw, src):
    roles = first_match(ROLES, raw["dept"])[:1] or first_match(ROLES, raw["title"])[:1]
    seniority = first_match(SENIORITY, raw["title"])[:1]
    title = re.sub(r"\s+", " ", html.unescape(raw["title"])).strip()
    return {
        "id": raw["id"], "title": title, "company": src["name"], "company_slug": src["slug"],
        "locations": list(dict.fromkeys(raw["locations"])), "remote": raw["remote"], "url": raw["url"], "apply_url": raw["apply_url"],
        "posted": raw["posted"], "roles": roles, "sectors": src["sectors"], "seniority": seniority[0] if seniority else None,
        "stage": src["stage"], "logo": src["logo"], "comp": raw["comp"],
    }


def load_previous(path="data/jobs.json"):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def prior_index(previous):
    return {(j["company_slug"], j["id"]): j for j in previous}


def carry_jobs(previous, slug, ats):
    prefix = ATS_PREFIX.get(ats)
    out = []
    for j in previous:
        if j.get("company_slug") != slug:
            continue
        if prefix and not str(j.get("id", "")).startswith(prefix):
            continue
        out.append(dict(j))
    return out


def stamp_pulled(jobs, prior, today=None):
    today = today or TODAY.isoformat()
    for j in jobs:
        prev = prior.get((j["company_slug"], j["id"]))
        if prev and prev.get("first_seen"):
            j["first_seen"] = prev["first_seen"]
        else:
            j["first_seen"] = j.get("posted") or today
        j["last_seen"] = today
    return jobs


def merge_unique(jobs):
    unique = {}
    for j in jobs:
        seen = unique.setdefault((j["company_slug"], j["id"]), j)
        seen["locations"] = list(dict.fromkeys(seen.get("locations", []) + j.get("locations", [])))
    return sorted(unique.values(), key=lambda j: (j.get("posted") or "", j["id"]), reverse=True)


def main(only):
    sources = json.load(open("data/sources.json"))
    previous = load_previous()
    prior = prior_index(previous)
    jobs, report = [], []
    for src in sources:
        if only and src["slug"] not in only:
            continue
        for feed in src["feeds"]:
            adapter = ADAPTERS.get(feed["ats"])
            row = {"slug": src["slug"], "ats": feed["ats"], "tenant": feed["tenant"], "getro_jobs": feed["getro_jobs"], "pulled": None, "error": None}
            report.append(row)
            if not adapter:
                row["error"] = "uncovered"
                continue
            try:
                args = (feed["tenant"], feed["query"]) if feed.get("query") else (feed["tenant"],)
                pulled = stamp_pulled([normalize(r, src) for r in adapter(*args)], prior)
            except Exception as e:
                row["error"] = str(e)[:120]
                carried = carry_jobs(previous, src["slug"], feed["ats"])
                jobs += carried
                row["carried"] = len(carried)
                continue
            jobs += pulled
            row["pulled"] = len(pulled)
    jobs = merge_unique(jobs)
    archived_n = 0
    if not only:
        # Re-tag stale / non-job rows so archive flags survive a full scrape rewrite.
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        from archive_jobs import apply_archive, summarize  # noqa: E402

        jobs, archived = apply_archive(jobs)
        archived_n = len(archived)
        with open("data/jobs.json", "w") as f:
            json.dump(jobs, f, separators=(",", ":"))
        with open("data/archived_jobs.json", "w") as f:
            json.dump(archived, f, indent=2)
            f.write("\n")
        summarize(archived)  # keep helper exercised; counts printed below
    with open("evidence/scrape_report.json", "w") as f:
        json.dump(report, f, indent=1)
    print(
        len(jobs), "jobs from", sum(1 for r in report if r["pulled"] is not None), "feeds;",
        sum(1 for r in report if r["error"]), "feeds uncovered or failed;",
        sum(r.get("carried") or 0 for r in report), "carried;",
        archived_n, "archived",
    )


if __name__ == "__main__":
    main(set(sys.argv[1:]))
