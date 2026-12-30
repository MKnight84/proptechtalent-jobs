#!/usr/bin/env python3
"""Generate static job pages, company pages, search index, sitemap and robots.txt."""
from __future__ import annotations

import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from job_detail import detail_path, detail_stem  # noqa: E402

JOBS = json.loads((ROOT / "data" / "jobs.json").read_text())
COMPANIES = json.loads((ROOT / "data" / "companies.json").read_text()) if (ROOT / "data" / "companies.json").exists() else json.loads((ROOT / "data" / "sources.json").read_text())
COMPANY = {c["slug"]: c for c in COMPANIES}


def esc(value):
    return html.escape(str(value or ""), quote=True)


def plain(raw):
    text = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def live_jobs():
    return [j for j in JOBS if not j.get("archived")]


def ensure_detail_files(jobs):
    root = ROOT / "data" / "jobs"
    root.mkdir(parents=True, exist_ok=True)
    for job in jobs:
        path = detail_path(job["company_slug"], job["id"], root)
        if path.exists():
            continue
        path.write_text(json.dumps({"id": job["id"], "company_slug": job["company_slug"]}, separators=(",", ":")) + "\n")


def load_detail(job):
    path = detail_path(job["company_slug"], job["id"], ROOT / "data" / "jobs")
    if path.exists():
        return json.loads(path.read_text())
    return {}


def job_href(job, prefix=""):
    return f"{prefix}jobs/{detail_stem(job['company_slug'], job['id'])}/"


def company_href(slug, prefix=""):
    return f"{prefix}companies/{slug}/"


def pay_label(comp, detail):
    if detail.get("pay_summary"):
        return detail["pay_summary"]
    c = (detail.get("comp") if detail else None) or comp
    if not c:
        return ""
    low, high = c.get("min"), c.get("max")
    if not (low or high):
        return ""
    def amt(n):
        return f"{int(round(n / 1000))}k" if n and n >= 1000 else str(n)
    rng = f"{amt(low)}-{amt(high)}" if low and high and low != high else amt(low or high)
    period = f" / {c['period']}" if c.get("period") else ""
    equity = " + Equity" if detail and re.search(r"equity", str(detail.get("pay_summary") or ""), re.I) else ""
    return f"{c.get('currency') or 'USD'} {rng}{period}{equity}"


def chrome(title, description, canonical, prefix, body, extra_head=""):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(prefix)}assets/logo.png">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<link rel="icon" href="{esc(prefix)}assets/favicon.png">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto:ital,wght@0,400;0,500;0,700;1,400&display=swap">
<link rel="stylesheet" href="{esc(prefix)}style.css">
{extra_head}
</head>
<body>
<header class="ptt-bar">
  <div class="ptt-inner">
    <a class="ptt-brand" href="{esc(prefix)}" aria-label="Foundation for Innovation in Real Estate home">
      <img src="{esc(prefix)}assets/logo.png" alt="Foundation for Innovation in Real Estate" width="103" height="36">
    </a>
    <nav class="ptt-tabs" aria-label="Primary">
      <a href="{esc(prefix)}">Find a Job</a>
      <a href="{esc(prefix)}companies/">Companies</a>
    </nav>
    <div class="ptt-actions">
      <a class="btn-outline" href="{esc(prefix)}alerts/">Job alerts</a>
      <a class="btn-outline" href="{esc(prefix)}upload-profile/">Upload Your Profile</a>
      <a class="btn-solid" href="{esc(prefix)}post-job/">Post a Job</a>
    </div>
    <button type="button" class="nav-toggle" id="nav-toggle" aria-expanded="false" aria-label="Menu">
      <span></span><span></span><span></span>
    </button>
  </div>
  <nav class="ptt-mobile-tabs" aria-label="Primary mobile">
    <a href="{esc(prefix)}">Find a Job</a>
    <a href="{esc(prefix)}companies/">Companies</a>
  </nav>
</header>
{body}
<footer class="site-footer">
  <div class="site-footer-inner">
    <a href="https://innovatere.org/">Foundation for Innovation in Real Estate</a>
    <a href="{esc(prefix)}privacy/">Privacy</a>
    <a href="{esc(prefix)}alerts/">Job alerts</a>
    <span>© FIRE</span>
  </div>
</footer>
<script>
document.getElementById("nav-toggle")?.addEventListener("click", function () {{
  var bar = document.querySelector(".ptt-bar");
  var open = !bar.classList.contains("open");
  bar.classList.toggle("open", open);
  this.setAttribute("aria-expanded", open ? "true" : "false");
  this.classList.toggle("is-open", open);
}});
</script>
</body>
</html>
"""


def logo_html(company, prefix):
    logo = company.get("logo") or ""
    name = company.get("name") or ""
    initials = "".join(p[0] for p in name.split()[:2]).upper() or "?"
    if logo:
        src = logo if logo.startswith("http") else prefix + logo
        return f'<img class="job-logo" src="{esc(src)}" alt="">'
    return f'<div class="job-logo fallback">{esc(initials)}</div>'


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def build_search(jobs):
    index = {}
    for job in jobs:
        detail = load_detail(job)
        bits = [
            job.get("title"), job.get("company"), " ".join(job.get("locations") or []),
            " ".join(job.get("roles") or []),
            plain(detail.get("description_html")),
            plain(detail.get("benefits_html")),
            " ".join(plain(s.get("html")) for s in detail.get("sections") or []),
            detail.get("department"), detail.get("team"), detail.get("employment_type"),
        ]
        index[f"{job['company_slug']}:{job['id']}"] = re.sub(r"\s+", " ", " ".join(b for b in bits if b)).lower()
    (ROOT / "data" / "search.json").write_text(json.dumps(index, separators=(",", ":"), ensure_ascii=False))


def build_job_pages(jobs):
    by_company = {}
    for job in jobs:
        by_company.setdefault(job["company_slug"], []).append(job)
    for job in jobs:
        detail = load_detail(job)
        company = COMPANY.get(job["company_slug"], {"name": job["company"], "slug": job["company_slug"], "logo": job.get("logo")})
        stem = detail_stem(job["company_slug"], job["id"])
        prefix = "../../"
        title = f"{job['title']} at {job['company']}"
        desc = plain(detail.get("description_html"))[:160] or f"{job['title']} at {job['company']}."
        locs = job.get("locations") or []
        mode = detail.get("workplace_type") or ("Remote" if job.get("remote") else "On-site")
        pay = pay_label(job.get("comp"), detail)
        facts = []
        def fact(label, value):
            if value:
                facts.append(f'<div class="drawer-fact"><dt>{esc(label)}</dt><dd>{esc(value)}</dd></div>')
        fact("Location", " · ".join(locs))
        fact("Work mode", mode)
        fact("Department", detail.get("department"))
        fact("Team", detail.get("team"))
        fact("Employment type", detail.get("employment_type"))
        fact("Pay", pay)
        fact("Posted", job.get("posted"))
        about = company.get("about") or ""
        others = [j for j in by_company.get(job["company_slug"], []) if j["id"] != job["id"]][:8]
        other_html = "".join(
            f'<li><a href="{esc(job_href(j, prefix))}">{esc(j["title"])}</a></li>' for j in others
        )
        desc_html = detail.get("description_html") or ""
        sections = "".join(
            f'<section class="drawer-block"><h2>{esc(s.get("title") or "Details")}</h2><div class="drawer-desc">{s.get("html") or ""}</div></section>'
            for s in detail.get("sections") or []
        )
        benefits = f'<section class="drawer-block"><h2>Benefits and other details</h2><div class="drawer-desc">{detail.get("benefits_html")}</div></section>' if detail.get("benefits_html") else ""
        hosted = "" if desc_html or sections else f'<p class="drawer-note">The full posting is on <a href="{esc(job.get("url") or job.get("apply_url"))}">{esc(job["company"])}\'s application page</a>.</p>'
        apply_url = job.get("apply_url") or job.get("url")
        jsonld = {
            "@context": "https://schema.org",
            "@type": "JobPosting",
            "title": job["title"],
            "description": desc_html or desc,
            "datePosted": job.get("posted"),
            "hiringOrganization": {
                "@type": "Organization",
                "name": job["company"],
                "sameAs": company.get("website") or "",
                "logo": (prefix + company["logo"]) if company.get("logo") else "",
            },
            "jobLocation": [{"@type": "Place", "address": loc} for loc in locs],
            "employmentType": detail.get("employment_type") or "",
            "directApply": False,
            "url": job.get("url"),
        }
        if job.get("comp"):
            jsonld["baseSalary"] = {
                "@type": "MonetaryAmount",
                "currency": job["comp"].get("currency") or "USD",
                "value": {"@type": "QuantitativeValue", "minValue": job["comp"].get("min"), "maxValue": job["comp"].get("max"), "unitText": (job["comp"].get("period") or "YEAR").upper()},
            }
        body = f"""
<main class="page-wrap">
  <p class="crumb"><a href="{prefix}">Find a Job</a> · <a href="{esc(company_href(job['company_slug'], prefix))}">{esc(job['company'])}</a></p>
  <article class="job-page">
    <div class="drawer-top">
      {logo_html(company, prefix)}
      <div class="drawer-heading">
        <h1 class="drawer-title">{esc(job['title'])}</h1>
        <p class="drawer-company"><a href="{esc(company_href(job['company_slug'], prefix))}">{esc(job['company'])}</a></p>
      </div>
    </div>
    {f'<dl class="drawer-facts">{"".join(facts)}</dl>' if facts else ''}
    <p><a class="btn-solid drawer-apply" href="{esc(apply_url)}" target="_blank" rel="noopener noreferrer">Apply at {esc(job['company'])}</a>
       <a class="drawer-listing" href="{esc(job.get('url') or apply_url)}" target="_blank" rel="noopener noreferrer">Original posting</a></p>
    {f'<div class="drawer-desc">{desc_html}</div>' if desc_html else hosted}
    {sections}{benefits}
    {f'<section class="drawer-block"><h2>About {esc(job["company"])}</h2><p>{esc(about)}</p><p><a href="{esc(company_href(job["company_slug"], prefix))}">Company page</a></p></section>' if about else f'<p><a href="{esc(company_href(job["company_slug"], prefix))}">More about {esc(job["company"])}</a></p>'}
    {f'<section class="drawer-block"><h2>Other jobs at {esc(job["company"])}</h2><ul class="plain-list">{other_html}</ul></section>' if other_html else ''}
    <p><a class="btn-solid drawer-apply" href="{esc(apply_url)}" target="_blank" rel="noopener noreferrer">Apply at {esc(job['company'])}</a></p>
  </article>
</main>
"""
        extra = f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>'
        write(ROOT / "jobs" / stem / "index.html", chrome(title, desc, f"jobs/{stem}/", prefix, body, extra))


def build_company_pages(jobs):
    by_company = {}
    for job in jobs:
        by_company.setdefault(job["company_slug"], []).append(job)
    cards = []
    for company in sorted(COMPANIES, key=lambda c: c["name"].lower()):
        slug = company["slug"]
        openings = by_company.get(slug, [])
        prefix = "../../"
        facts = []
        def fact(label, value):
            if value:
                facts.append(f'<div class="drawer-fact"><dt>{esc(label)}</dt><dd>{esc(value)}</dd></div>')
        fact("Headquarters", company.get("hq"))
        fact("Locations", " · ".join(company.get("locations") or []))
        fact("Company size", company.get("size"))
        fact("Founded", company.get("founded"))
        website = company.get("website") or (f"https://{company['domain']}" if company.get("domain") else "")
        socials = "".join(f'<li><a href="{esc(u)}" target="_blank" rel="noopener noreferrer">{esc(u)}</a></li>' for u in company.get("socials") or [])
        job_items = "".join(
            f'<li><a href="{esc(job_href(j, prefix))}">{esc(j["title"])}</a> · {esc(" · ".join(j.get("locations") or []))}</li>'
            for j in openings
        )
        empty = "<p>This company has no open jobs on the board right now.</p>" if not openings else ""
        search = f'<p><label>Search jobs at {esc(company["name"])} <input id="company-job-q" type="search" placeholder="Title or keyword"></label></p>' if openings else ""
        body = f"""
<main class="page-wrap">
  <p class="crumb"><a href="{prefix}companies/">Companies</a></p>
  <article class="job-page">
    <div class="drawer-top">
      {logo_html(company, prefix)}
      <div class="drawer-heading">
        <h1 class="drawer-title">{esc(company['name'])}</h1>
        {f'<p class="drawer-company"><a href="{esc(website)}" target="_blank" rel="noopener noreferrer">{esc(website)}</a></p>' if website else ''}
      </div>
    </div>
    {f'<dl class="drawer-facts">{"".join(facts)}</dl>' if facts else ''}
    {f'<section class="drawer-block"><h2>About</h2><p>{esc(company.get("about"))}</p></section>' if company.get("about") else ''}
    {f'<section class="drawer-block"><h2>Social profiles</h2><ul class="plain-list">{socials}</ul></section>' if socials else ''}
    <section class="drawer-block">
      <h2>Open jobs</h2>
      {search}{empty}
      <ul class="plain-list" id="company-jobs">{job_items}</ul>
    </section>
  </article>
</main>
<script>
const q = document.getElementById("company-job-q");
if (q) q.addEventListener("input", () => {{
  const needle = q.value.trim().toLowerCase();
  document.querySelectorAll("#company-jobs li").forEach((li) => {{
    li.hidden = needle && !li.textContent.toLowerCase().includes(needle);
  }});
}});
</script>
"""
        desc = (company.get("about") or f"Jobs and company information for {company['name']}.")[:160]
        write(ROOT / "companies" / slug / "index.html", chrome(f"{company['name']} jobs", desc, f"companies/{slug}/", prefix, body))
        count = f"{len(openings)} open job{'s' if len(openings) != 1 else ''}" if openings else "No open jobs"
        blurb = esc((company.get("about") or "")[:140])
        cards.append(
            f'<a class="company-card" href="{esc(slug)}/" data-name="{esc(company["name"].lower())}" data-text="{esc(((company.get("about") or "") + " " + company["name"]).lower())}">'
            f'{logo_html(company, "../")}<div><h2>{esc(company["name"])}</h2><p>{esc(count)}</p>{f"<p>{blurb}</p>" if blurb else ""}</div></a>'
        )
    body = f"""
<main class="page-wrap">
  <h1>Companies</h1>
  <p class="page-lead">Browse every company on the FIRE job board, including teams with no open roles today.</p>
  <p><input id="company-dir-q" type="search" placeholder="Search companies" aria-label="Search companies"></p>
  <div class="company-grid" id="company-grid">{''.join(cards)}</div>
</main>
<script>
const q = document.getElementById("company-dir-q");
q.addEventListener("input", () => {{
  const needle = q.value.trim().toLowerCase();
  document.querySelectorAll("#company-grid .company-card").forEach((card) => {{
    card.hidden = needle && !(card.dataset.name.includes(needle) || card.dataset.text.includes(needle));
  }});
}});
</script>
"""
    write(ROOT / "companies" / "index.html", chrome("Companies", "Company directory for the FIRE job board.", "companies/", "../", body))


def build_seo(jobs):
    urls = ["./", "companies/", "alerts/", "privacy/", "upload-profile/", "post-job/"]
    urls += [f"companies/{c['slug']}/" for c in COMPANIES]
    urls += [job_href(j) for j in jobs]
    items = "\n".join(f"  <url><loc>{esc(u)}</loc></url>" for u in urls)
    write(ROOT / "sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{items}\n</urlset>\n')
    write(ROOT / "robots.txt", "User-agent: *\nAllow: /\nSitemap: sitemap.xml\n")


def main():
    jobs = live_jobs()
    # Fill company locations from live jobs when the company site did not publish HQ.
    by = {}
    for job in jobs:
        by.setdefault(job["company_slug"], []).extend(job.get("locations") or [])
    for company in COMPANIES:
        locs = list(dict.fromkeys(by.get(company["slug"], [])))
        if locs and not company.get("locations"):
            company["locations"] = locs
    ensure_detail_files(JOBS)
    build_search(jobs)
    build_job_pages(jobs)
    build_company_pages(jobs)
    build_seo(jobs)
    print(f"built {len(jobs)} job pages, {len(COMPANIES)} company pages")


if __name__ == "__main__":
    main()
