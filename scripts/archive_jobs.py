#!/usr/bin/env python3
"""Tag stale / non-job rows in jobs.json and write data/archived_jobs.json."""
from __future__ import annotations

import json
import pathlib
import re
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
JOBS_PATH = ROOT / "data" / "jobs.json"
ARCHIVED_PATH = ROOT / "data" / "archived_jobs.json"

# Mid-2025 cutoff: posted before this date is stale (~81 rows).
STALE_CUTOFF = datetime(2025, 6, 15, tzinfo=timezone.utc)

NON_JOB_PATTERNS = [
    re.compile(r"(?i)\bgeneral application\b"),
    re.compile(r"(?i)\bfuture opportunit"),
    re.compile(r"(?i)\btalent pool\b"),
    re.compile(r"(?i)\btalent network\b"),
    re.compile(r"(?i)dream company"),
]

TALENT_POOL_PATTERNS = [
    re.compile(r"(?i)\btalent pool\b"),
    re.compile(r"(?i)\btalent network\b"),
]


def parse_posted(iso: str | None) -> datetime | None:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def is_non_job(title: str) -> bool:
    return any(p.search(title or "") for p in NON_JOB_PATTERNS)


def is_talent_pool(title: str) -> bool:
    return any(p.search(title or "") for p in TALENT_POOL_PATTERNS)


def is_stale(posted: str | None) -> bool:
    dt = parse_posted(posted)
    return bool(dt and dt < STALE_CUTOFF)


def classify(job: dict) -> dict | None:
    """Return archive fields, or None if the job stays live."""
    title = job.get("title") or ""
    non_job = is_non_job(title)
    stale = is_stale(job.get("posted"))
    if not non_job and not stale:
        return None
    reason = "non_job" if non_job else "stale"
    out = {
        "archived": True,
        "archive_reason": reason,
    }
    if is_talent_pool(title):
        out["talent_pool_outreach"] = True
    return out


def apply_archive(jobs: list[dict]) -> tuple[list[dict], list[dict]]:
    live_or_tagged = []
    archived = []
    for job in jobs:
        tags = classify(job)
        row = dict(job)
        # Drop previous archive tags when reclassifying.
        row.pop("archived", None)
        row.pop("archive_reason", None)
        row.pop("talent_pool_outreach", None)
        if tags:
            row.update(tags)
            archived.append(row)
        live_or_tagged.append(row)
    return live_or_tagged, archived


def summarize(archived: list[dict]) -> dict:
    stale = sum(1 for j in archived if j.get("archive_reason") == "stale")
    non_job = sum(1 for j in archived if j.get("archive_reason") == "non_job")
    talent = sum(1 for j in archived if j.get("talent_pool_outreach"))
    companies = sorted({j.get("company") for j in archived if j.get("talent_pool_outreach")})
    return {
        "archived_total": len(archived),
        "stale": stale,
        "non_job": non_job,
        "talent_pool": talent,
        "talent_pool_companies": companies,
    }


def main() -> None:
    jobs = json.loads(JOBS_PATH.read_text())
    updated, archived = apply_archive(jobs)
    JOBS_PATH.write_text(json.dumps(updated, separators=(",", ":")))
    ARCHIVED_PATH.write_text(json.dumps(archived, indent=2) + "\n")
    stats = summarize(archived)
    live = sum(1 for j in updated if not j.get("archived"))
    print(json.dumps({"live": live, **stats}, indent=2))


if __name__ == "__main__":
    main()
