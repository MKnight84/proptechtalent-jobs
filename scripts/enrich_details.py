#!/usr/bin/env python3
"""Fill missing job descriptions from public ATS APIs or the posting page."""
from __future__ import annotations

import html
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from job_detail import compact, detail_path, sanitize_html  # noqa: E402

UA = "FIREJobBoard/1.0 (+https://innovatere.org/; public job postings)"
SLEEP = 0.45
SOURCES = {s["slug"]: s for s in json.loads((ROOT / "data" / "sources.json").read_text())}
SHARED_URLS = set()


def fetch(url, as_json=False, extra=None):
    headers = {"User-Agent": UA, "Accept": "application/json" if as_json else "*/*", **(extra or {})}
    req = urllib.request.Request(url, headers=headers)
    last = None
    for wait in (2, 8, 20, None):
        try:
            with urllib.request.urlopen(req, timeout=40) as resp:
                raw = resp.read().decode("utf-8", "replace")
            time.sleep(2.4 if "myworkdayjobs.com" in url else SLEEP)
            return json.loads(raw) if as_json else raw
        except urllib.error.HTTPError as err:
            last = err
            if err.code not in (429, 503) or wait is None:
                raise
            if "myworkdayjobs.com" in url:
                raise
            time.sleep(max(wait, 8))
        except Exception as err:
            last = err
            if wait is None:
                raise
            time.sleep(wait)
    raise last


def job_postings(page):
    found = []
    for raw in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', page or "", re.I | re.S):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        stack = data if isinstance(data, list) else [data]
        if isinstance(data, dict) and isinstance(data.get("@graph"), list):
            stack = data["@graph"]
        for item in stack:
            if isinstance(item, dict) and "JobPosting" in str(item.get("@type")):
                found.append(item)
    return found


def salary_from_jsonld(base):
    if not isinstance(base, dict):
        return None
    value = base.get("value") if isinstance(base.get("value"), dict) else base
    low = value.get("minValue", value.get("value"))
    high = value.get("maxValue", value.get("value"))
    if low in (None, "") and high in (None, ""):
        return None
    unit = str(value.get("unitText") or base.get("unitText") or "YEAR").lower()
    period = "hour" if "hour" in unit else "month" if "month" in unit else "year"
    try:
        low = float(low) if low not in (None, "") else None
        high = float(high) if high not in (None, "") else None
    except (TypeError, ValueError):
        return None
    return {"currency": base.get("currency") or "USD", "min": low, "max": high, "period": period}


def from_jsonld(page):
    posts = job_postings(page)
    if not posts:
        return {}
    post = posts[0]
    detail = {
        "description_html": sanitize_html(post.get("description") or ""),
        "employment_type": post.get("employmentType") if isinstance(post.get("employmentType"), str) else "",
        "comp": salary_from_jsonld(post.get("baseSalary")),
        "title": post.get("title") or "",
    }
    loc = post.get("jobLocation")
    places = []
    for item in loc if isinstance(loc, list) else [loc]:
        if isinstance(item, dict):
            addr = item.get("address")
            if isinstance(addr, dict):
                places.append(", ".join(p for p in (addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")) if p))
            elif isinstance(addr, str):
                places.append(addr)
    if places:
        detail["offices"] = [p for p in places if p]
    workplace = post.get("jobLocationType")
    if workplace:
        detail["workplace_type"] = str(workplace).replace("_", " ").title()
    return compact(detail)


def main_content(page):
    chunk = page or ""
    for pat in (
        r'<article[\s\S]*?</article>',
        r'id=["\']job-description["\'][\s\S]*?</div>',
        r'class=["\'][^"\']*job-description[^"\']*["\'][\s\S]*?</div>',
        r'class=["\'][^"\']*description[^"\']*["\'][\s\S]{200,20000}',
    ):
        m = re.search(pat, chunk, re.I)
        if m and len(re.sub(r"<[^>]+>", "", m.group(0))) > 200:
            return sanitize_html(m.group(0))
    text = sanitize_html(chunk)
    plain = re.sub(r"<[^>]+>", " ", text)
    return text if len(plain) > 400 else ""


def page_detail(url):
    if not url or "getro" in url.lower():
        return {}, "no posting url"
    try:
        page = fetch(url)
    except Exception as err:
        return {}, f"page fetch failed: {err}"[:160]
    detail = from_jsonld(page)
    if detail.get("description_html"):
        return detail, ""
    body = main_content(page)
    if body:
        return {"description_html": body}, ""
    return {}, "posting page had no JobPosting description or main content"


def feed_for(job):
    src = SOURCES.get(job["company_slug"]) or {}
    feeds = src.get("feeds") or []
    prefix = job["id"].split("-", 1)[0]
    ats = {
        "wd": "workday", "8f": "eightfold", "rippling": "rippling", "breezy": "breezy",
        "workable": "workable", "bamboo": "bamboohr", "sr": "smartrecruiters",
        "comeet": "comeet", "fresh": "freshteam", "lever": "lever", "manatal": "manatal",
    }.get(prefix)
    for feed in feeds:
        if not ats or feed.get("ats") == ats:
            return feed
    return feeds[0] if feeds else {}


def enrich_one(job):
    jid = job["id"]
    feed = feed_for(job)
    tenant = feed.get("tenant") or ""
    try:
        if jid.startswith("wd-"):
            m = re.match(r"https://([^/]+)/([^/]+)(/job/.+)$", job.get("url") or "")
            if not m:
                return {}, "workday url not recognized"
            host, site, path = m.groups()
            data = fetch(
                f"https://{host}/wday/cxs/{host.split('.')[0]}/{site}{path}",
                as_json=True,
                extra={"Origin": f"https://{host}", "Referer": f"https://{host}/{site}"},
            )
            info = data.get("jobPostingInfo") or {}
            workplace = info.get("remoteType") or info.get("workplaceType") or ""
            return compact({
                "title": info.get("title") or job["title"],
                "description_html": sanitize_html(info.get("jobDescription") or ""),
                "employment_type": info.get("timeType") or "",
                "offices": [info.get("location")] if info.get("location") else [],
                "workplace_type": workplace,
                "posted": (info.get("startDate") or "")[:10] or None,
            }), ""
        if jid.startswith("8f-"):
            host, domain = tenant.split("?", 1)
            data = fetch(f"https://{host}/api/apply/v2/jobs/{jid[3:]}?{domain}", as_json=True)
            workplace = data.get("work_location_option") or ""
            return compact({
                "title": data.get("name") or job["title"],
                "description_html": sanitize_html(data.get("job_description") or ""),
                "department": data.get("business_unit") or "",
                "employment_type": "" if str(data.get("type") or "").upper() == "ATS" else (data.get("type") or ""),
                "workplace_type": str(workplace).replace("_", " ") if workplace else "",
            }), ""
        if jid.startswith("workable-"):
            code = jid.split("workable-", 1)[1]
            data = fetch(f"https://apply.workable.com/api/v2/accounts/{tenant}/jobs/{code}", as_json=True)
            desc = data.get("description") or data.get("full_description") or ""
            if not desc:
                return page_detail(job.get("url"))
            return compact({
                "title": data.get("title") or job["title"],
                "description_html": sanitize_html(desc),
                "employment_type": data.get("type") or "",
                "workplace_type": "Remote" if data.get("remote") else "",
            }), ""
        if jid.startswith("bamboo-"):
            data = fetch(job["url"].rstrip("/") + "/detail", as_json=True)
            opening = ((data.get("result") or {}).get("jobOpening") or {})
            pay = None
            comp = opening.get("compensation")
            return compact({
                "title": opening.get("jobOpeningName") or job["title"],
                "description_html": sanitize_html(opening.get("description") or ""),
                "department": opening.get("departmentLabel") or "",
                "employment_type": opening.get("employmentStatusLabel") or opening.get("employmentType") or "",
                "workplace_type": opening.get("locationType") if isinstance(opening.get("locationType"), str) else "",
                "posted": (opening.get("datePosted") or "")[:10] or None,
                "comp": pay,
            }), ""
        if jid.startswith("sr-"):
            data = fetch(f"https://api.smartrecruiters.com/v1/companies/{tenant}/postings/{jid[3:]}", as_json=True)
            sections = ((data.get("jobAd") or {}).get("sections") or {})
            parts = []
            for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
                text = ((sections.get(key) or {}).get("text") or "")
                if text:
                    parts.append(text)
            return compact({
                "title": data.get("name") or job["title"],
                "description_html": sanitize_html("".join(parts)),
                "employment_type": ((data.get("typeOfEmployment") or {}).get("label") if isinstance(data.get("typeOfEmployment"), dict) else data.get("typeOfEmployment")) or "",
            }), ""
        if jid.startswith("manatal-"):
            wanted = jid.split("manatal-", 1)[1]
            match = None
            url = f"https://api.manatal.com/open/v3/career-page/{tenant}/jobs/"
            while url and not match:
                data = fetch(url, as_json=True)
                match = next((row for row in data.get("results") or [] if str(row.get("id")) == wanted), None)
                url = data.get("next")
            if not match:
                return page_detail(job.get("url"))
            return compact({
                "title": match.get("position_name") or job["title"],
                "description_html": sanitize_html(match.get("description") or ""),
                "workplace_type": "Remote" if match.get("is_remote") else "",
            }), ""
        if jid.startswith("fresh-"):
            data = fetch(f"https://{tenant}.freshteam.com/hire/widgets/jobs.json", as_json=True)
            wanted = jid.split("-", 1)[1]
            match = next((row for row in data.get("jobs") or [] if str(row.get("id")) == wanted), None)
            if not match:
                return {}, "freshteam widget had no matching job"
            return compact({
                "title": match.get("title") or job["title"],
                "description_html": sanitize_html(match.get("description") or ""),
                "employment_type": ((match.get("job_type") or {}) if isinstance(match.get("job_type"), dict) else {}).get("name") or "",
                "workplace_type": "Remote" if match.get("remote") else "",
            }), ""
        if jid.startswith("comeet-"):
            page = fetch(job["url"])
            m = re.search(r'"details"\s*:\s*(\[.*?\])\s*,\s*"', page, re.S)
            parts = []
            if m:
                try:
                    for item in json.loads(m.group(1)):
                        if item.get("value"):
                            parts.append(f"<h2>{html.escape(item.get('name') or 'Details')}</h2>{item['value']}")
                except json.JSONDecodeError:
                    parts = []
            if parts:
                return {"description_html": sanitize_html("".join(parts)), "title": job["title"]}, ""
            return page_detail(job["url"])
        if jid.startswith("jazzhr-"):
            page = fetch(job["url"])
            m = re.search(r'class=["\'][^"\']*job_description[^"\']*["\'][^>]*>([\s\S]*?)</div>\s*</div>', page, re.I)
            if not m:
                m = re.search(r'job_description[^>]*>([\s\S]{200,})', page, re.I)
            if m:
                return {"description_html": sanitize_html(m.group(1)), "title": job["title"]}, ""
            return page_detail(job["url"])
        if jid.startswith("adp-"):
            cid, cc_id = tenant.split("/", 1)
            item = jid.split("adp-", 1)[1]
            url = (
                "https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/"
                f"job-requisitions/{urllib.parse.quote(item)}?cid={cid}&ccId={cc_id}&lang=en_US"
            )
            try:
                data = fetch(url, as_json=True)
            except Exception:
                return page_detail(job.get("url"))
            desc = data.get("requisitionDescription") or data.get("jobDescription") or ""
            if isinstance(desc, dict):
                desc = desc.get("description") or ""
            if desc:
                return {"description_html": sanitize_html(desc), "title": data.get("requisitionTitle") or job["title"]}, ""
            return page_detail(job.get("url"))
        if jid.startswith("lever-"):
            # Existing Lever pull already stored metadata; retry the posting API, then the page.
            company = tenant
            data = fetch(f"https://api.lever.co/v0/postings/{company}/{jid.split('lever-', 1)[1]}", as_json=True)
            desc = data.get("description") or data.get("descriptionPlain") or ""
            if desc:
                return compact({
                    "title": data.get("text") or job["title"],
                    "description_html": sanitize_html(desc),
                    "workplace_type": (data.get("workplaceType") or "").replace("_", " ").title(),
                }), ""
            return page_detail(job.get("url"))
        url = job.get("apply_url") or job.get("url")
        if url in SHARED_URLS:
            return {}, "posting url is a shared careers page, not a single job"
        return page_detail(url)
    except Exception as err:
        if isinstance(err, urllib.error.HTTPError) and err.code in (429, 403):
            return {}, f"{type(err).__name__}: {err}"[:160]
        detail, reason = page_detail(job.get("apply_url") or job.get("url"))
        if has_description(detail):
            return detail, ""
        return {}, f"{type(err).__name__}: {err}"[:160] + (f"; {reason}" if reason else "")


def load_detail(job):
    path = detail_path(job["company_slug"], job["id"], ROOT / "data" / "jobs")
    if path.exists():
        return json.loads(path.read_text())
    return {"id": job["id"], "company_slug": job["company_slug"]}


def plain_len(detail):
    text = " ".join([
        detail.get("description_html") or "",
        detail.get("benefits_html") or "",
        " ".join((s.get("html") or "") for s in detail.get("sections") or []),
    ])
    text = re.sub(r"<[^>]+>", " ", text)
    return len(re.sub(r"\s+", " ", text).strip())


def has_description(detail):
    return plain_len(detail) >= 80


def save(job, detail):
    path = detail_path(job["company_slug"], job["id"], ROOT / "data" / "jobs")
    current = load_detail(job)
    current.update(detail)
    current["id"] = job["id"]
    current["company_slug"] = job["company_slug"]
    current["title"] = job["title"]
    path.write_text(json.dumps(compact(current), separators=(",", ":"), ensure_ascii=False) + "\n")


def missing_jobs(jobs):
    out = []
    for job in jobs:
        if job.get("archived"):
            continue
        if not has_description(load_detail(job)):
            out.append(job)
    return out


def main(argv):
    jobs = json.loads((ROOT / "data" / "jobs.json").read_text())
    counts = {}
    for job in jobs:
        url = job.get("apply_url") or job.get("url")
        if url:
            counts[url] = counts.get(url, 0) + 1
    SHARED_URLS.update(url for url, n in counts.items() if n > 1)
    todo = missing_jobs(jobs)
    todo.sort(key=lambda job: (job["id"].startswith("wd-"), job["company_slug"], job["id"]))
    sample = "--sample" in argv
    if sample:
        seen = set()
        picked = []
        for job in todo:
            prefix = job["id"].split("-", 1)[0]
            if prefix in seen:
                continue
            seen.add(prefix)
            picked.append(job)
        todo = picked
    filled = 0
    failures = []
    retry = []
    blocked_hosts = set()
    for i, job in enumerate(todo, 1):
        host = ""
        if job["id"].startswith("wd-") and job.get("url"):
            host = job["url"].split("/")[2]
            if host in blocked_hosts:
                reason = f"Workday host {host} returned 429 earlier in this run"
                failures.append({"id": job["id"], "company": job["company"], "company_slug": job["company_slug"], "url": job.get("url"), "reason": reason})
                retry.append(job)
                print(f"{i}/{len(todo)} miss {job['id']} {job['company'][:28]} {reason}", flush=True)
                continue
        detail, reason = enrich_one(job)
        if host and reason and "429" in reason:
            blocked_hosts.add(host)
        if has_description(detail):
            save(job, detail)
            if detail.get("comp") and not job.get("comp"):
                job["comp"] = detail["comp"]
            filled += 1
            status = "ok"
        else:
            failures.append({"id": job["id"], "company": job["company"], "company_slug": job["company_slug"], "url": job.get("url"), "reason": reason or "no description"})
            retry.append(job)
            status = "miss"
        print(f"{i}/{len(todo)} {status} {job['id']} {job['company'][:28]} {reason}", flush=True)
    if retry and not sample:
        print(f"retrying {len(retry)} misses", flush=True)
        time.sleep(90)
        still_fail = []
        blocked_hosts = set()
        for job in retry:
            host = job["url"].split("/")[2] if job["id"].startswith("wd-") and job.get("url") else ""
            if host and host in blocked_hosts:
                still_fail.append({"id": job["id"], "company": job["company"], "company_slug": job["company_slug"], "url": job.get("url"), "reason": f"Workday host {host} still returned 429"})
                continue
            detail, reason = enrich_one(job)
            if host and reason and "429" in reason:
                blocked_hosts.add(host)
            if has_description(detail):
                save(job, detail)
                filled += 1
                print(f"retry ok {job['id']}", flush=True)
            else:
                still_fail.append({"id": job["id"], "company": job["company"], "company_slug": job["company_slug"], "url": job.get("url"), "reason": reason or "no description"})
        failures = still_fail
    if not sample:
        (ROOT / "data" / "jobs.json").write_text(json.dumps(jobs, separators=(",", ":")))
        still = []
        for job in missing_jobs(jobs):
            prev = next((f for f in failures if f["id"] == job["id"] and f["company_slug"] == job["company_slug"]), None)
            still.append(prev or {"id": job["id"], "company": job["company"], "company_slug": job["company_slug"], "url": job.get("url"), "reason": "no description"})
        (ROOT / "data" / "missing_descriptions.json").write_text(json.dumps(still, indent=2) + "\n")
        live = [j for j in jobs if not j.get("archived")]
        described = sum(1 for j in live if has_description(load_detail(j)))
        print(f"filled {filled}; live described {described}/{len(live)}; still missing {len(still)}")
    else:
        print(f"sample filled {filled}/{len(todo)}")


if __name__ == "__main__":
    main(sys.argv[1:])
