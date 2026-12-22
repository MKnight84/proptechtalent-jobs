#!/usr/bin/env python3
"""Fail if public candidate data leaks emails, phones, resume links/files, or private columns.

usage: python3 scripts/check_candidates_privacy.py [candidates.json] [repo_root]

Defaults to data/candidates.json and the repository root (parent of scripts/).
Always scans the JSON; also scans the repo tree for resume/zip leaks and emails
inside candidates* files.
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.I)
PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s().-]{8,}\d)(?!\d)")
RESUME_HOSTS = re.compile(r"api\.getro\.com|filestack|drive\.google\.com/file|(?<!linkedin\.com/in/)(?<!/)\bresumes?/", re.I)
RESUME_EXT = {".pdf", ".doc", ".docx", ".rtf", ".odt", ".zip"}
ALLOWED_KEYS = {
    "id", "name", "headline", "current_title", "current_company", "linkedin_url", "location",
    "preferred_locations", "location_cities", "location_countries", "job_functions", "levels",
    "level_source", "seniority", "years_experience", "work_environment", "job_search_status",
    "interests", "has_resume", "signed_up",
}
PRIVATE_WORDS = re.compile(r"e-?mail|phone|resume_url|resume_file|resume_path|internal notes|personal", re.I)

errors = []


def strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from strings(x)


def check_json(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        errors.append(f"{path}: expected a list")
        return []
    ids = set()
    for i, rec in enumerate(data):
        extra = set(rec) - ALLOWED_KEYS
        if extra:
            errors.append(f"{path}[{i}]: unexpected keys {sorted(extra)}")
        if set(rec.get("interests", {}) or {}) - {"industry", "property_type"}:
            errors.append(f"{path}[{i}]: unexpected interests keys")
        if not isinstance(rec.get("has_resume"), bool):
            errors.append(f"{path}[{i}]: has_resume must be boolean")
        li = rec.get("linkedin_url", "") or ""
        if not re.match(r"^https://www\.linkedin\.com/in/[^/?#]+/?$", li):
            errors.append(f"{path}[{i}]: linkedin_url missing or not a public /in/ profile")
        ids.add(rec.get("id"))
        for s in strings(rec):
            if EMAIL.search(s):
                errors.append(f"{path}[{i}]: email address present")
            if RESUME_HOSTS.search(s):
                errors.append(f"{path}[{i}]: resume or private link present")
            if s != li and s != rec.get("id") and PHONE.search(s) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
                errors.append(f"{path}[{i}]: phone-like number present")
        for k in rec:
            if PRIVATE_WORDS.search(k):
                errors.append(f"{path}[{i}]: private-looking key {k}")
    if len(ids) != len(data):
        errors.append(f"{path}: duplicate ids")
    return data


def check_repo(root):
    root = Path(root)
    for p in root.rglob("*"):
        if not p.is_file() or ".git" in p.parts:
            continue
        if p.suffix.lower() in RESUME_EXT or "resumes" in p.parts or "private" in p.parts:
            errors.append(f"{p.relative_to(root)}: resume/zip/private file in repo")
        if p.suffix.lower() in {".json", ".js", ".html", ".csv", ".md"} and p.name.startswith("candidates"):
            text = p.read_text(encoding="utf-8", errors="ignore")
            if EMAIL.search(text):
                errors.append(f"{p.relative_to(root)}: email address in candidates file")
            if RESUME_HOSTS.search(text):
                errors.append(f"{p.relative_to(root)}: resume link in candidates file")


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "candidates.json"
    repo = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT
    data = check_json(path)
    check_repo(repo)
    if errors:
        print("PRIVACY CHECK FAILED")
        print("\n".join(errors[:50]))
        sys.exit(1)
    n = len(data)
    print(f"OK: {n} records, {len({k for r in data for k in r})} keys, "
          f"{sum(1 for r in data if r.get('linkedin_url'))} linkedin, "
          f"{sum(1 for r in data if r.get('has_resume'))} has_resume, 0 emails, 0 phones, 0 resume links/files")


if __name__ == "__main__":
    main()
