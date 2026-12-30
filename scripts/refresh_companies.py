#!/usr/bin/env python3
"""Refresh company profile fields and logos from company websites and ATS boards."""
from __future__ import annotations

import html
import json
import pathlib
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCES = ROOT / "data" / "sources.json"
LOGOS = ROOT / "assets" / "logos"
UA = "Mozilla/5.0 (compatible; FIREJobBoard/1.0; +https://innovatere.org/)"
CTX = ssl.create_default_context()


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as resp:
        return resp.geturl(), resp.headers.get_content_type(), resp.read()


def text_of(raw):
    return raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)


def meta(page, *names):
    for name in names:
        patterns = [
            rf'<meta[^>]+(?:property|name)=["\']{re.escape(name)}["\'][^>]+content=["\']([^"\']+)["\']',
            rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(name)}["\']',
        ]
        for pat in patterns:
            m = re.search(pat, page, re.I)
            if m:
                value = html.unescape(m.group(1)).strip()
                if value:
                    return value
    return ""


def json_ld_org(page):
    out = {}
    for raw in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', page, re.I | re.S):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        stack = data if isinstance(data, list) else [data]
        for item in stack:
            if not isinstance(item, dict):
                continue
            types = item.get("@type")
            types = types if isinstance(types, list) else [types]
            if not any(str(t).lower() in {"organization", "corporation", "localbusiness"} for t in types if t):
                continue
            if item.get("description") and not out.get("about"):
                out["about"] = re.sub(r"\s+", " ", html.unescape(str(item["description"]))).strip()
            employees = item.get("numberOfEmployees")
            if isinstance(employees, dict):
                employees = employees.get("value") or employees.get("minValue")
            if employees and not out.get("size"):
                out["size"] = str(employees)
            founded = item.get("foundingDate")
            if founded and not out.get("founded"):
                year = re.search(r"(19|20)\d{2}", str(founded))
                if year:
                    out["founded"] = year.group(0)
            logo = item.get("logo")
            if isinstance(logo, dict):
                logo = logo.get("url")
            if logo and not out.get("logo_url"):
                out["logo_url"] = str(logo)
            same = item.get("sameAs") or []
            if isinstance(same, str):
                same = [same]
            socials = [u for u in same if isinstance(u, str) and u.startswith("http")]
            if socials:
                out["socials"] = socials
            addr = item.get("address")
            if isinstance(addr, dict) and not out.get("hq"):
                bits = [addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")]
                hq = ", ".join(str(b) for b in bits if b)
                if hq:
                    out["hq"] = hq
    return out


def icon_href(page, base):
    for rel in ("apple-touch-icon", "icon", "shortcut icon"):
        m = re.search(rf'<link[^>]+rel=["\'][^"\']*{re.escape(rel)}[^"\']*["\'][^>]+href=["\']([^"\']+)["\']', page, re.I)
        if not m:
            m = re.search(rf'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\'][^"\']*{re.escape(rel)}[^"\']*["\']', page, re.I)
        if m:
            return urllib.parse.urljoin(base, html.unescape(m.group(1)))
    return urllib.parse.urljoin(base, "/favicon.ico")


def save_logo(slug, url):
    try:
        final, ctype, raw = fetch(url, timeout=20)
    except Exception:
        return ""
    if not raw or len(raw) < 32:
        return ""
    ext = ".png"
    if "jpeg" in ctype or "jpg" in ctype or raw[:3] == b"\xff\xd8\xff":
        ext = ".jpg"
    elif "webp" in ctype or raw[:4] == b"RIFF":
        ext = ".webp"
    elif "svg" in ctype or raw.lstrip().startswith(b"<svg") or raw.lstrip().startswith(b"<?xml"):
        ext = ".svg"
    elif "icon" in ctype or raw[:4] == b"\x00\x00\x01\x00":
        ext = ".ico"
    elif "gif" in ctype:
        ext = ".gif"
    LOGOS.mkdir(parents=True, exist_ok=True)
    path = LOGOS / f"{slug}{ext}"
    path.write_bytes(raw)
    return str(path.relative_to(ROOT))


def greenhouse_about(token):
    try:
        _, _, raw = fetch(f"https://boards-api.greenhouse.io/v1/boards/{token}")
        data = json.loads(text_of(raw))
    except Exception:
        return "", ""
    content = data.get("content") or ""
    text = re.sub(r"<[^>]+>", " ", html.unescape(content))
    text = re.sub(r"\s+", " ", text).strip()
    return text, f"https://boards-api.greenhouse.io/v1/boards/{token}"


def refresh_one(src):
    domain = (src.get("domain") or "").strip()
    source = dict(src.get("source") or {})
    source["roster"] = "company domain and public ATS feed list"
    profile = {
        "name": src["name"],
        "slug": src["slug"],
        "domain": domain,
        "website": f"https://{domain}" if domain else "",
        "logo": src.get("logo") or "",
        "feeds": src.get("feeds") or [],
    }
    page = ""
    final = profile["website"]
    if domain:
        for url in (f"https://{domain}", f"https://www.{domain}"):
            try:
                final, _, raw = fetch(url)
                page = text_of(raw)
                break
            except Exception:
                continue
    if page:
        source["website"] = final
        org = json_ld_org(page)
        about = org.get("about") or meta(page, "og:description", "description", "twitter:description")
        if about:
            profile["about"] = about[:1200]
            source["about"] = final
        if org.get("size"):
            profile["size"] = org["size"]
            source["size"] = final
        if org.get("founded"):
            profile["founded"] = org["founded"]
            source["founded"] = final
        if org.get("hq"):
            profile["hq"] = org["hq"]
            source["hq"] = final
        if org.get("socials"):
            profile["socials"] = org["socials"]
            source["socials"] = final
        logo_url = org.get("logo_url") or meta(page, "og:image", "twitter:image") or icon_href(page, final)
        if logo_url:
            saved = save_logo(src["slug"], urllib.parse.urljoin(final, logo_url))
            if saved:
                profile["logo"] = saved
                source["logo"] = urllib.parse.urljoin(final, logo_url)
    if not profile.get("about"):
        for feed in src.get("feeds") or []:
            if feed.get("ats") == "greenhouse" and feed.get("tenant"):
                about, about_src = greenhouse_about(feed["tenant"])
                if about:
                    profile["about"] = about[:1200]
                    source["about"] = about_src
                    break
    if not source.get("logo"):
        source["logo"] = "no company-site logo retrieved"
        profile["logo"] = ""
    profile["source"] = source
    return profile


def main():
    sources = json.loads(SOURCES.read_text())
    updated = []
    for i, src in enumerate(sources, 1):
        row = refresh_one(src)
        updated.append(row)
        print(f"{i}/{len(sources)} {src['slug']} about={bool(row.get('about'))} logo={bool(row.get('logo'))}", flush=True)
    SOURCES.write_text(json.dumps(updated, indent=2) + "\n")
    companies = []
    for row in updated:
        companies.append({k: row[k] for k in row if k != "feeds"})
    (ROOT / "data" / "companies.json").write_text(json.dumps(companies, indent=2) + "\n")
    about_n = sum(1 for r in updated if r.get("about"))
    logo_n = sum(1 for r in updated if r.get("logo"))
    print(f"wrote {len(updated)} companies; {about_n} with about; {logo_n} with logos")


if __name__ == "__main__":
    main()
