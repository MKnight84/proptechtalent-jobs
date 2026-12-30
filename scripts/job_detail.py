"""Sanitize ATS HTML and write per-job detail files."""
from __future__ import annotations

import html
import json
import pathlib
import re
from html.parser import HTMLParser

DETAIL_DIR = pathlib.Path("data/jobs")

ALLOWED_TAGS = {
    "p", "br", "div", "span", "h1", "h2", "h3", "h4", "h5", "h6",
    "ul", "ol", "li", "strong", "b", "em", "i", "u", "a",
    "blockquote", "pre", "code", "hr",
    "table", "thead", "tbody", "tr", "th", "td",
}
VOID_TAGS = {"br", "hr"}
SKIP_TAGS = {
    "script", "style", "iframe", "object", "embed", "noscript", "svg",
    "form", "textarea", "select", "button", "input", "link", "meta",
}
SAFE_HREF = re.compile(r"^(https?:|mailto:)", re.I)


def detail_stem(company_slug, job_id):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", f"{company_slug}__{job_id}")


def detail_path(company_slug, job_id, root=DETAIL_DIR):
    return pathlib.Path(root) / f"{detail_stem(company_slug, job_id)}.json"


class _Sanitizer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.skip = 0
        self.stack = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            if tag not in {"meta", "link", "input"}:
                self.skip += 1
            return
        if self.skip or tag not in ALLOWED_TAGS:
            return
        parts = [tag]
        if tag == "a":
            href = next((v for k, v in attrs if k.lower() == "href" and v), "")
            href = html.unescape(href).strip()
            if SAFE_HREF.match(href):
                parts.append(f'href="{html.escape(href, quote=True)}"')
                parts.append('rel="noopener noreferrer"')
                parts.append('target="_blank"')
        self.out.append("<" + " ".join(parts) + ">")
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            if tag not in {"meta", "link", "input"} and self.skip:
                self.skip -= 1
            return
        if self.skip or tag not in ALLOWED_TAGS or tag in VOID_TAGS:
            return
        if tag in self.stack:
            while self.stack:
                open_tag = self.stack.pop()
                self.out.append(f"</{open_tag}>")
                if open_tag == tag:
                    break

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag.lower() not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data, quote=False))

    def close(self):
        super().close()
        while self.stack:
            self.out.append(f"</{self.stack.pop()}>")
        return "".join(self.out)


def decode_ats_html(raw):
    """Greenhouse escapes markup once (`&lt;p&gt;`). Unescape until tags appear."""
    text = str(raw or "")
    for _ in range(2):
        if "<" in text and "&lt;" not in text:
            break
        nxt = html.unescape(text)
        if nxt == text:
            break
        text = nxt
    return text


def sanitize_html(raw):
    text = decode_ats_html(raw).strip()
    if not text:
        return ""
    if "<" not in text:
        return f"<p>{html.escape(text)}</p>" if text else ""
    parser = _Sanitizer()
    parser.feed(text)
    cleaned = parser.close().strip()
    cleaned = re.sub(r"(?:<div>\s*</div>|<p>\s*</p>|<span>\s*</span>)+", "", cleaned)
    return cleaned.strip()


def wrap_list_html(raw):
    text = decode_ats_html(raw)
    text = re.sub(r"</?div[^>]*>", "", text, flags=re.I)
    if re.search(r"<li[\s>]", text, re.I) and not re.search(r"<(ul|ol)[\s>]", text, re.I):
        return f"<ul>{text}</ul>"
    return text


def compact(detail):
    out = {}
    for key, value in detail.items():
        if value in (None, "", [], {}):
            continue
        out[key] = value
    return out


def greenhouse_detail(raw):
    ranges = []
    for item in raw.get("pay_input_ranges") or []:
        low = item.get("min_cents")
        high = item.get("max_cents")
        ranges.append(compact({
            "label": item.get("title") or "",
            "min": None if low is None else low / 100,
            "max": None if high is None else high / 100,
            "currency": item.get("currency_type") or "USD",
            "blurb_html": sanitize_html(item.get("blurb") or ""),
        }))
    offices = []
    for office in raw.get("offices") or []:
        label = office.get("location") or office.get("name")
        if label:
            offices.append(label)
    departments = [d.get("name") for d in (raw.get("departments") or []) if d.get("name")]
    employment = ""
    for meta in raw.get("metadata") or []:
        name = str(meta.get("name") or "")
        if re.search(r"employ|commitment|job type|worker type", name, re.I) and meta.get("value"):
            employment = str(meta.get("value"))
            break
    first = ranges[0] if ranges else {}
    pay = None
    if first.get("min") or first.get("max"):
        amount = first.get("min") or first.get("max") or 0
        pay = {
            "currency": first.get("currency") or "USD",
            "min": first.get("min"),
            "max": first.get("max"),
            "period": "hour" if amount and amount < 1000 else "year",
        }
    return compact({
        "description_html": sanitize_html(raw.get("content") or ""),
        "employment_type": employment,
        "department": ", ".join(departments),
        "offices": list(dict.fromkeys(offices)),
        "comp": pay,
        "pay_ranges": ranges,
        "posted": (raw.get("first_published") or "")[:10] or None,
        "updated": (raw.get("updated_at") or "")[:10] or None,
    }), pay


def lever_detail(raw):
    cat = raw.get("categories") or {}
    sections = []
    for block in raw.get("lists") or []:
        title = (block.get("text") or "").strip()
        body = sanitize_html(wrap_list_html(block.get("content") or ""))
        if title or body:
            sections.append(compact({"title": title, "html": body}))
    pay = raw.get("salaryRange") or {}
    comp = None
    if pay.get("min") or pay.get("max"):
        interval = pay.get("interval") or ""
        period = "year" if re.search(r"year|annual|salary", interval, re.I) else "hour" if re.search(r"hour", interval, re.I) else interval
        if re.search(r"month", interval, re.I):
            period = "month"
        comp = {"currency": pay.get("currency") or "USD", "min": pay.get("min"), "max": pay.get("max"), "period": period}
    description = raw.get("description") or raw.get("opening") or raw.get("descriptionBody") or ""
    return compact({
        "description_html": sanitize_html(description),
        "employment_type": cat.get("commitment") or "",
        "department": cat.get("department") or "",
        "team": cat.get("team") or "",
        "offices": [x for x in (cat.get("allLocations") or [cat.get("location")]) if x],
        "workplace_type": (raw.get("workplaceType") or "").replace("_", " ").title(),
        "comp": comp,
        "pay_html": sanitize_html(raw.get("salaryDescription") or ""),
        "benefits_html": sanitize_html(raw.get("additional") or ""),
        "sections": sections,
        "posted": None,
        "updated": None,
    }), comp


def ashby_detail(raw):
    compensation = raw.get("compensation") or {}
    pay = next((c for c in compensation.get("summaryComponents") or [] if c.get("compensationType") == "Salary"), None)
    comp = None
    if pay and (pay.get("minValue") or pay.get("maxValue")):
        interval = pay.get("interval") or ""
        period = "year" if re.search(r"year|annual|salary", interval, re.I) else "hour" if re.search(r"hour", interval, re.I) else interval
        comp = {
            "currency": pay.get("currencyCode") or "USD",
            "min": pay.get("minValue"),
            "max": pay.get("maxValue"),
            "period": period,
        }
    offices = [raw.get("location")] + [s.get("location") for s in raw.get("secondaryLocations") or []]
    address = ((raw.get("address") or {}).get("postalAddress") or {})
    place = ", ".join(p for p in (address.get("addressLocality"), address.get("addressRegion"), address.get("addressCountry")) if p)
    if place:
        offices.append(place)
    employment = raw.get("employmentType") or ""
    employment = re.sub(r"([a-z])([A-Z])", r"\1-\2", employment)
    workplace = raw.get("workplaceType") or ""
    summary = compensation.get("compensationTierSummary") or compensation.get("scrapeableCompensationSalarySummary") or ""
    return compact({
        "description_html": sanitize_html(raw.get("descriptionHtml") or raw.get("descriptionPlain") or ""),
        "employment_type": employment,
        "department": raw.get("department") or "",
        "team": raw.get("team") or "",
        "offices": [x for x in dict.fromkeys(offices) if x],
        "workplace_type": workplace,
        "comp": comp,
        "pay_html": sanitize_html(summary) if summary and "<" in str(summary) else "",
        "pay_summary": summary if summary and "<" not in str(summary) else "",
        "posted": (raw.get("publishedAt") or "")[:10] or None,
        "updated": (raw.get("updatedAt") or "")[:10] or None,
    }), comp


def gem_detail(raw):
    offices = []
    for office in raw.get("offices") or []:
        loc = office.get("location") or {}
        label = (loc.get("name") if isinstance(loc, dict) else loc) or office.get("name")
        if label:
            offices.append(label)
    departments = [d.get("name") for d in (raw.get("departments") or []) if isinstance(d, dict) and d.get("name")]
    employment = str(raw.get("employment_type") or "").replace("_", "-")
    location_type = str(raw.get("location_type") or "").replace("_", " ").title()
    return compact({
        "description_html": sanitize_html(raw.get("content") or raw.get("content_plain") or ""),
        "employment_type": employment,
        "department": ", ".join(departments),
        "offices": list(dict.fromkeys(offices)),
        "workplace_type": location_type,
        "posted": (raw.get("first_published_at") or raw.get("created_at") or "")[:10] or None,
        "updated": (raw.get("updated_at") or "")[:10] or None,
    })


def attach_detail(job, detail):
    job["_detail"] = compact(detail or {})
    return job


def write_details(jobs, root=DETAIL_DIR, prune=False):
    root = pathlib.Path(root)
    root.mkdir(parents=True, exist_ok=True)
    keep = set()
    written = 0
    for job in jobs:
        detail = job.get("_detail")
        if detail is None:
            path = detail_path(job["company_slug"], job["id"], root)
            if path.exists():
                keep.add(path.name)
            continue
        path = detail_path(job["company_slug"], job["id"], root)
        payload = compact({"id": job["id"], "company_slug": job["company_slug"], "title": job.get("title") or "", **detail})
        path.write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n")
        keep.add(path.name)
        written += 1
    removed = 0
    if prune:
        for path in root.glob("*.json"):
            if path.name not in keep:
                path.unlink()
                removed += 1
    return written, removed


def strip_details(jobs):
    for job in jobs:
        job.pop("_detail", None)
    return jobs


def coverage(jobs, root=DETAIL_DIR):
    described = paid = 0
    root = pathlib.Path(root)
    for job in jobs:
        path = detail_path(job["company_slug"], job["id"], root)
        detail = {}
        if path.exists():
            detail = json.loads(path.read_text())
        if detail.get("description_html") or detail.get("sections") or detail.get("benefits_html"):
            described += 1
        if job.get("comp") or detail.get("comp") or detail.get("pay_ranges") or detail.get("pay_html") or detail.get("pay_summary"):
            paid += 1
    return {"jobs": len(jobs), "with_description": described, "with_pay": paid}
