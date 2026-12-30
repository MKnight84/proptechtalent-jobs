import hashlib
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

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from job_detail import (  # noqa: E402
    ashby_detail, attach_detail, gem_detail, greenhouse_detail, lever_detail,
    strip_details, write_details,
)


def stable_id(prefix, value):
    digest = hashlib.sha1(str(value).encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"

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
    out = []
    for j in fetch(base + "/jobs?content=true&pay_transparency=true")["jobs"]:
        detail, pay = greenhouse_detail(j)
        dept = detail.get("department") or ""
        item = job(f"gh-{j['id']}", j["title"], [(j.get("location") or {}).get("name")], "remote" in str(j.get("location")).lower(),
                   j["absolute_url"], iso(j.get("first_published") or j.get("updated_at")), dept, comp=pay)
        out.append(attach_detail(item, detail))
    return out


def ashby(name):
    out = []
    for j in fetch(f"https://api.ashbyhq.com/posting-api/job-board/{name}?includeCompensation=true")["jobs"]:
        if not j.get("isListed", True):
            continue
        detail, pay = ashby_detail(j)
        item = job(f"ashby-{j['id']}", j["title"], [j.get("location")] + [s.get("location") for s in j.get("secondaryLocations", [])],
                   j.get("isRemote") or j.get("workplaceType") == "Remote", j["jobUrl"], iso(j.get("publishedAt")),
                   f"{j.get('department') or ''} {j.get('team') or ''}", j.get("applyUrl"),
                   pay and comp(pay.get("currency"), pay.get("min"), pay.get("max"), pay.get("period")))
        out.append(attach_detail(item, detail))
    return out


def lever(company):
    out = []
    for j in fetch(f"https://api.lever.co/v0/postings/{company}?mode=json"):
        cat = j.get("categories", {})
        detail, pay = lever_detail(j)
        item = job(f"lever-{j['id']}", j["text"], cat.get("allLocations") or [cat.get("location")], j.get("workplaceType") == "remote",
                   j["hostedUrl"], iso(j.get("createdAt")), f"{cat.get('department') or ''} {cat.get('team') or ''}", j.get("applyUrl"),
                   pay and comp(pay.get("currency"), pay.get("min"), pay.get("max"), pay.get("period")))
        out.append(attach_detail(item, detail))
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
    out = []
    for j in fetch(f"https://api.gem.com/job_board/v0/{board}/job_posts/"):
        item = job(f"gem-{j['id']}", j["title"], [(j.get("location") or {}).get("name")], j.get("location_type") == "remote", j["absolute_url"],
                   iso(j.get("first_published_at")), " ".join(d["name"] for d in j.get("departments", [])))
        out.append(attach_detail(item, gem_detail(j)))
    return out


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


def jazzhr(board):
    host = board if "." in board else f"{board}.applytojob.com"
    page = fetch(f"https://{host}/apply/jobs", as_text=True)
    out, seen = [], set()
    for href, title in re.findall(r'href="(/apply/jobs/details/[^"?]+)\?[^"]*"[^>]*>([^<]+)</a>', page):
        title = html.unescape(title).strip()
        if not title or title.lower() == "future opportunities" or href in seen:
            continue
        seen.add(href)
        out.append(job(f"jazzhr-{href.rsplit('/', 1)[-1]}", title, [], False, f"https://{host}{href}", None))
    return out


def paylocity(tenant):
    guid = tenant.split("/", 1)[0]
    path = tenant if "/" in tenant else f"{tenant}"
    page = fetch(f"https://recruiting.paylocity.com/recruiting/jobs/All/{path}", as_text=True)
    data = json.loads(re.search(r"window\.pageData\s*=\s*(\{.*?\});\s*", page, re.S).group(1))
    out = []
    for j in data.get("Jobs") or []:
        loc = j.get("LocationName") or ""
        out.append(job(f"paylocity-{j['JobId']}", j["JobTitle"], [loc], bool(j.get("IsRemote")) or "remote" in loc.lower(),
                       f"https://recruiting.paylocity.com/Recruiting/Jobs/Details/{j['JobId']}",
                       iso(j.get("PublishedDate")), (j.get("HiringDepartment") or {}).get("Name") if isinstance(j.get("HiringDepartment"), dict) else (j.get("HiringDepartment") or "")))
    return out


def manatal(page_slug):
    out, url = [], f"https://api.manatal.com/open/v3/career-page/{page_slug}/jobs/"
    while url:
        data = fetch(url)
        for j in data.get("results") or []:
            loc = j.get("location_display") or ", ".join(p for p in (j.get("city"), j.get("state"), j.get("country")) if p)
            out.append(job(f"manatal-{j['id']}", j["position_name"], [loc], bool(j.get("is_remote")),
                           f"https://www.careers-page.com/{page_slug}/job/{j['hash']}", None))
        url = data.get("next")
    return out


def adp(tenant):
    cid, cc_id = tenant.split("/", 1)
    data = fetch(f"https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/job-requisitions?cid={cid}&ccId={cc_id}&lang=en_US&$top=100")
    out = []
    for j in data.get("jobRequisitions") or []:
        locs = []
        for loc in j.get("requisitionLocations") or []:
            name = (loc.get("nameCode") or {}).get("shortName") or (loc.get("nameCode") or {}).get("codeValue")
            if name:
                locs.append(name)
        posted = None
        for field in ((j.get("customFieldGroup") or {}).get("dateFields") or []):
            if (field.get("nameCode") or {}).get("codeValue") == "PostingDate":
                posted = iso(field.get("dateValue"))
        item = j["itemID"]
        url = f"https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid={cid}&ccId={cc_id}&jobId={item}&lang=en_US"
        out.append(job(f"adp-{item}", j.get("requisitionTitle") or item, locs, any("remote" in (l or "").lower() for l in locs), url, posted))
    return out


def smartrecruiters(company, query=""):
    brand = query.split(":", 1)[1].strip() if query.startswith("brand:") else None
    q = "" if brand is not None else query
    out, offset = [], 0
    while True:
        qs = f"limit=100&offset={offset}" + (f"&q={urllib.parse.quote(q)}" if q else "")
        data = fetch(f"https://api.smartrecruiters.com/v1/companies/{company}/postings?{qs}")
        for j in data.get("content") or []:
            if brand:
                labels = {(f.get("fieldLabel") or "", f.get("valueLabel") or "") for f in (j.get("customField") or [])}
                if ("Brands", brand) not in labels:
                    continue
            loc = j.get("location") or {}
            where = loc.get("fullLocation") or ", ".join(p for p in (loc.get("city"), loc.get("region"), loc.get("country")) if p)
            out.append(job(f"sr-{j['id']}", j["name"], [where], bool(loc.get("remote")),
                           f"https://jobs.smartrecruiters.com/{company}/{j['id']}", iso(j.get("releasedDate")),
                           (j.get("department") or {}).get("label") if isinstance(j.get("department"), dict) else ""))
        offset += 100
        if offset >= (data.get("totalFound") or 0) or not data.get("content"):
            return out


def sitemap(url, query="/jobs/"):
    """Public sitemap adapter: one job per matching <loc> URL."""
    if not url.startswith("http"):
        url = f"https://{url}"
    root = url.rstrip("/")
    xml = fetch(url if url.endswith(".xml") else f"{root}/sitemap.xml", as_text=True)
    pattern = query or "/jobs/"
    out = []
    for loc in re.findall(r"<loc>\s*(.*?)\s*</loc>", xml):
        if pattern not in loc:
            continue
        slug = urllib.parse.unquote(loc.rstrip("/").rsplit("/", 1)[-1])
        slug = re.sub(r"-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", "", slug, flags=re.I)
        parts = [p for p in slug.split("-") if p]
        # peel common trailing location tokens from Procore-style slugs
        geo = {
            "usa", "us", "uk", "ca", "au", "in", "remote", "hybrid", "united", "states", "kingdom",
            "canada", "australia", "india", "bengaluru", "karnataka", "austin", "texas", "california",
            "florida", "tampa", "carpinteria", "wales", "south", "new", "york", "city", "nsu",
        }
        loc_parts = []
        while len(parts) > 2 and parts[-1].lower() in geo:
            loc_parts.insert(0, parts.pop())
        title = re.sub(r"\s+", " ", " ".join(parts)).strip().title() if parts else slug
        locations = [" ".join(loc_parts).title()] if loc_parts else []
        remote = "remote" in loc.lower()
        out.append(job(stable_id("sitemap", loc), title, locations, remote, loc, None))
    return out


def _clean_heading(text):
    text = html.unescape(re.sub(r"<[^>]+>", "", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def careers_html(url, query=""):
    """Lightweight HTML careers-page adapter.

    query:
      - "" / "heading": job titles from h2/h3 under an openings section
      - "pairs": alternating title/location headings (Contilio-style)
      - "h4-job": h4 titles followed by job-dot-details (Kwant-style)
      - "link:/prefix": absolute/relative links whose path contains prefix
      - "eh": Employment Hero position links on the page
      - "prismhr": PrismHR job links plus unmatched opening headings
    """
    if not url.startswith("http"):
        url = f"https://{url}"
    page = fetch(url, as_text=True)
    mode = (query or "heading").strip()
    out = []
    if mode == "eh":
        for href in dict.fromkeys(re.findall(r'https://(?:www\.)?employmenthero\.com/[^"\']+/position/([^"\'/?]+)', page)):
            if "talent-pool" in href:
                continue
            # slug: company-title-tokens-location-id -> title tokens
            body = re.sub(r"^qualis-flow-limited-", "", href, flags=re.I)
            body = re.sub(r"-(?:boston-)?remote(?:-[a-z0-9]+)?$", "", body, flags=re.I)
            body = re.sub(r"-boston(?:-[a-z0-9]+)?$", "", body, flags=re.I)
            title = re.sub(r"[-_]+", " ", body).strip().title()
            title = title.replace("Accountantfinance", "Accountant/Finance")
            locs = []
            if "boston" in href:
                locs.append("Boston")
            if "remote" in href:
                locs.append("Remote")
            full = re.search(rf'https://(?:www\.)?employmenthero\.com/[^"\']+/position/{re.escape(href)}/?', page)
            out.append(job(f"html-{href}", title, locs, "remote" in href,
                           full.group(0) if full else f"https://employmenthero.com/jobs/position/{href}/", None))
        return out
    if mode == "h4-job":
        seen = set()
        for title, details in re.findall(r"<h4[^>]*>\s*([^<]+?)\s*</h4>\s*<div class=\"job-dot-details\">([\s\S]*?)</div>", page):
            title = _clean_heading(title)
            if not title or title in seen:
                continue
            seen.add(title)
            locs = re.findall(r"job-detail-text\">([^<]+)", details)
            place = locs[0] if locs else ""
            out.append(job(stable_id("html", title + url), title, [place] if place else [], "remote" in (place or "").lower(), url, None))
        return out
    if mode == "pairs":
        heads = [_clean_heading(h) for h in re.findall(r"<h[1-4][^>]*>\s*([\s\S]*?)\s*</h[1-4]>", page)]
        heads = [h for h in heads if h]
        i = 0
        while i < len(heads):
            title = re.sub(r"^\d+\s*x\s+", "", heads[i], flags=re.I).strip()
            loc = ""
            if i + 1 < len(heads) and re.search(r"\b(hybrid|remote|london|new york|san francisco|uk|usa)\b", heads[i + 1], re.I):
                loc = heads[i + 1]
                i += 2
            else:
                i += 1
            if not title or len(title) < 3:
                continue
            out.append(job(stable_id("html", title + url), title, [loc] if loc else [], "remote" in (title + loc).lower(), url, None))
        return out
    if mode == "prismhr":
        linked_tokens = []
        for href in dict.fromkeys(re.findall(r'https://[^"\']+\.prismhr-hire\.com/job/(\d+)/([^"\'/?]+)', page)):
            jid, slug = href
            title = re.sub(r"[-_]+", " ", slug).strip().title()
            full = f"https://luxwall-inc.prismhr-hire.com/job/{jid}/{slug}"
            m = re.search(rf'https://[^"\']+\.prismhr-hire\.com/job/{jid}/{re.escape(slug)}', page)
            if m:
                full = m.group(0)
            linked_tokens.append(set(re.findall(r"[a-z0-9]{4,}", title.lower())))
            out.append(job(f"html-{jid}", title, [], False, full, None))
        section = page
        m = re.search(r"Open positions([\s\S]{0,8000})", page, re.I)
        if m:
            section = m.group(1)
        for title in re.findall(r"<h[23][^>]*>\s*([\s\S]*?)\s*</h[23]>", section):
            title = _clean_heading(title)
            if not title or title.lower().startswith("open"):
                continue
            tokens = set(re.findall(r"[a-z0-9]{4,}", title.lower()))
            if any(len(tokens & prior) >= 3 for prior in linked_tokens):
                continue
            out.append(job(stable_id("html", title + url), title, [], False, url, None))
        return out
    if mode.startswith("link:"):
        prefix = mode.split(":", 1)[1]
        seen = set()
        anchors = {urllib.parse.urljoin(url, href): _clean_heading(text)
                   for href, text in re.findall(r'href="([^"]+)"[^>]*>([^<]{3,120})</a>', page)}
        for href in re.findall(r'href="([^"]+)"', page):
            if prefix not in href or href.rstrip("/") in {url.rstrip("/"), urllib.parse.urljoin(url, prefix).rstrip("/")}:
                continue
            full = urllib.parse.urljoin(url, href)
            if full in seen or not full.startswith("http"):
                continue
            path = urllib.parse.urlparse(full).path.strip("/")
            slug = path.split("/")[-1] or path
            if not slug or slug in {"careers", "jobs", "careers-2"}:
                continue
            seen.add(full)
            title = anchors.get(full) or re.sub(r"[-_]+", " ", slug).strip().title()
            if title.lower() in {"learn more", "apply", "apply now", "view role", "read more"}:
                title = re.sub(r"[-_]+", " ", slug).strip().title()
            out.append(job(stable_id("html", full), title, [], "remote" in full.lower(), full, None))
        return out
    # heading mode: titles listed on the page itself (h2/h3, else job-like <strong>)
    section = page
    for marker in (r"Open positions", r"We Are Hiring!", r"We Are Hiring", r"Current openings", r"Open Roles", r"Build the Future"):
        m = re.search(marker + r"([\s\S]{0,20000})", page, re.I)
        if not m:
            continue
        chunk = m.group(1)
        if re.search(r"<h[23][^>]*>|<strong>\s*[^<]{5,100}\s*</strong>", chunk, re.I):
            section = chunk
            break
    role_re = re.compile(
        r"\b(manager|engineer|director|head of|lead|analyst|scientist|chemist|executive|officer|"
        r"specialist|coordinator|designer|developer|accountant|technician|ambassador)\b",
        re.I,
    )
    heading_titles = [_clean_heading(t) for t in re.findall(r"<h[23][^>]*>\s*([\s\S]*?)\s*</h[23]>", section)]
    heading_titles = [t for t in heading_titles if t and role_re.search(t)]
    if not heading_titles:
        # fall back to job-like bold titles across the whole page when section headings are empty
        heading_titles = [_clean_heading(t) for t in re.findall(r"<strong>\s*([^<]{5,100}?)\s*</strong>", page)]
    for title in heading_titles:
        title = re.sub(r"^\d+\s*x\s+", "", title, flags=re.I).strip()
        if not title or len(title) < 3 or title.lower() in {"open positions", "openings", "open roles", "current openings", "we are hiring!", "we are hiring"}:
            continue
        if title.lower().startswith(("working at", "contact", "why ", "life at", "about ", "the perks", "build the")):
            continue
        if not role_re.search(title):
            continue
        out.append(job(stable_id("html", title + url), title, [], "remote" in title.lower(), url, None))
    return out


ADAPTERS = {f.__name__: f for f in (
    greenhouse, ashby, lever, workday, eightfold, rippling, gem, workable, breezy, bamboohr,
    teamtailor, personio, freshteam, comeet, jazzhr, paylocity, manatal, adp, smartrecruiters, sitemap, careers_html,
)}
ADAPTERS["html"] = ADAPTERS.pop("careers_html")
ATS_PREFIX = {
    "greenhouse": "gh-", "ashby": "ashby-", "lever": "lever-", "workday": "wd-", "eightfold": "8f-",
    "rippling": "rippling-", "gem": "gem-", "workable": "workable-", "breezy": "breezy-", "bamboohr": "bamboo-",
    "teamtailor": "tt-", "personio": "personio-", "freshteam": "fresh-", "comeet": "comeet-",
    "jazzhr": "jazzhr-", "paylocity": "paylocity-", "manatal": "manatal-", "adp": "adp-",
    "smartrecruiters": "sr-", "sitemap": "sitemap-", "html": "html-",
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
        "posted": raw["posted"], "roles": roles, "seniority": seniority[0] if seniority else None,
        "logo": src.get("logo") or "", "comp": raw["comp"],
        **({"_detail": raw["_detail"]} if raw.get("_detail") is not None else {}),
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


def feed_url(ats, tenant, query=""):
    if not tenant:
        return None
    if ats == "greenhouse":
        return f"https://boards-api.greenhouse.io/v1/boards/{tenant}/jobs"
    if ats == "ashby":
        return f"https://api.ashbyhq.com/posting-api/job-board/{tenant}"
    if ats == "lever":
        return f"https://api.lever.co/v0/postings/{tenant}"
    if ats == "workday" and "/" in tenant:
        host, site = tenant.split("/", 1)
        return f"https://{host}/{site}"
    if ats == "rippling":
        return f"https://ats.rippling.com/{tenant}/jobs"
    if ats == "workable":
        return f"https://apply.workable.com/{tenant}/"
    if ats == "breezy":
        return f"https://{tenant}.breezy.hr/"
    if ats == "bamboohr":
        return f"https://{tenant}.bamboohr.com/careers"
    if ats == "teamtailor":
        return f"https://{tenant}/jobs"
    if ats == "gem":
        return f"https://jobs.gem.com/{tenant}"
    if ats == "personio":
        return f"https://{tenant}.jobs.personio.de/"
    if ats == "freshteam":
        return f"https://{tenant}.freshteam.com/jobs"
    if ats == "comeet":
        return f"https://www.comeet.com/jobs/{tenant}"
    if ats == "eightfold" and "?" in tenant:
        host, domain = tenant.split("?", 1)
        return f"https://{host}/careers?{domain}"
    if ats == "jazzhr":
        host = tenant if "." in tenant else f"{tenant}.applytojob.com"
        return f"https://{host}/apply/jobs"
    if ats == "paylocity":
        return f"https://recruiting.paylocity.com/recruiting/jobs/All/{tenant}"
    if ats == "manatal":
        return f"https://www.careers-page.com/{tenant}"
    if ats == "adp" and "/" in tenant:
        cid, cc_id = tenant.split("/", 1)
        return f"https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid={cid}&ccId={cc_id}&lang=en_US"
    if ats == "smartrecruiters":
        return f"https://jobs.smartrecruiters.com/{tenant}"
    if ats == "sitemap":
        return tenant if tenant.startswith("http") else f"https://{tenant}/sitemap.xml"
    if ats == "html":
        return tenant if tenant.startswith("http") else f"https://{tenant}"
    if ats == "other":
        return tenant if tenant.startswith("http") else f"https://{tenant}"
    return None


def build_scrape_status(sources, report, jobs, generated_at=None):
    """Build deterministic per-company scrape status for data/scrape_status.json."""
    generated_at = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    by_slug = {}
    for row in report:
        by_slug.setdefault(row["slug"], []).append(row)
    # Match the board: archived rows stay in jobs.json but do not count as open jobs.
    live_jobs = [j for j in jobs if not j.get("archived")]
    counts = {}
    for j in live_jobs:
        counts[j["company_slug"]] = counts.get(j["company_slug"], 0) + 1

    companies = []
    for src in sources:
        slug = src["slug"]
        feeds = src.get("feeds") or []
        job_count = counts.get(slug, 0)
        rows = by_slug.get(slug, [])
        primary = feeds[0] if feeds else {}
        # prefer a successful feed for ats/url display
        for row in rows:
            if row.get("pulled"):
                primary = next((f for f in feeds if f.get("ats") == row["ats"] and f.get("tenant") == row.get("tenant")), primary)
                break
        ats = primary.get("ats")
        tenant = primary.get("tenant")
        error = None
        if not feeds:
            status = "unconfigured"
        elif job_count > 0:
            status = "ok"
        elif feeds and all(f.get("ats") not in ADAPTERS for f in feeds):
            status = "unsupported"
            error = "uncovered"
        else:
            hard_errors = [r.get("error") for r in rows if r.get("error") and r.get("error") != "uncovered"]
            uncovered = [r for r in rows if r.get("error") == "uncovered"]
            supported_rows = [r for r in rows if r.get("ats") in ADAPTERS]
            if hard_errors and not any(r.get("pulled") for r in supported_rows):
                status = "error"
                error = hard_errors[0]
            elif supported_rows and all(r.get("pulled") == 0 for r in supported_rows if r.get("error") is None):
                status = "zero_jobs"
            elif not supported_rows and uncovered:
                status = "unsupported"
                error = "uncovered"
            elif hard_errors:
                status = "error"
                error = hard_errors[0]
            else:
                status = "zero_jobs"
        companies.append({
            "slug": slug,
            "name": src["name"],
            "status": status,
            "ats": ats,
            "feed_url": feed_url(ats, tenant, primary.get("query") or "") if ats else None,
            "job_count": job_count,
            "error": error,
        })

    summary = {
        "total_sources": len(companies),
        "with_jobs": sum(1 for c in companies if c["status"] == "ok"),
        "zero_jobs": sum(1 for c in companies if c["status"] == "zero_jobs"),
        "unconfigured": sum(1 for c in companies if c["status"] == "unconfigured"),
        "unsupported": sum(1 for c in companies if c["status"] == "unsupported"),
        "errors": sum(1 for c in companies if c["status"] == "error"),
        "total_jobs": len(live_jobs),
    }
    return {"generated_at": generated_at, "summary": summary, "companies": companies}


def main(only):
    sources = json.load(open("data/sources.json"))
    previous = load_previous()
    prior = prior_index(previous)
    jobs, report = [], []
    for src in sources:
        if only and src["slug"] not in only:
            continue
        feeds = src.get("feeds") or []
        if not feeds:
            continue
        for feed in feeds:
            adapter = ADAPTERS.get(feed["ats"])
            row = {"slug": src["slug"], "ats": feed["ats"], "tenant": feed["tenant"], "pulled": None, "error": None}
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
        write_details(jobs, prune=True)
        strip_details(jobs)
        with open("data/jobs.json", "w") as f:
            json.dump(jobs, f, separators=(",", ":"))
        strip_details(archived)
        with open("data/archived_jobs.json", "w") as f:
            json.dump(archived, f, indent=2)
            f.write("\n")
        summarize(archived)  # keep helper exercised; counts printed below
    # Build status after archive tagging so live counts match the board.
    status = build_scrape_status(sources if not only else [s for s in sources if s["slug"] in only], report, jobs)
    if not only:
        with open("data/scrape_status.json", "w") as f:
            json.dump(status, f, indent=2)
            f.write("\n")
    if only:
        write_details(jobs, prune=False)
        strip_details(jobs)
    with open("data/scrape_report.json", "w") as f:
        json.dump(report, f, indent=1)
    s = status["summary"]
    print(
        len(jobs), "jobs from", sum(1 for r in report if r["pulled"] is not None), "feeds;",
        sum(1 for r in report if r["error"]), "feeds uncovered or failed;",
        sum(r.get("carried") or 0 for r in report), "carried;",
        archived_n, "archived",
    )
    print(
        f"{s['total_sources']} companies: {s['with_jobs']} ok, {s['zero_jobs']} zero_jobs, "
        f"{s['errors']} errors, {s['unsupported']} unsupported, {s['unconfigured']} unconfigured"
    )


if __name__ == "__main__":
    main(set(sys.argv[1:]))
