#!/usr/bin/env python3
"""Prepare daily job-alert emails. Disabled until the owner approves go-live.

This script never sends mail unless ALERTS_SEND=1 is set in the environment.
The GitHub schedule that would call it stays commented out.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def matching_jobs(jobs, alert):
    query = str(alert.get("query") or "").strip().lower()
    hits = []
    for job in jobs:
        if job.get("archived"):
            continue
        hay = " ".join([
            job.get("title") or "",
            job.get("company") or "",
            " ".join(job.get("locations") or []),
            " ".join(job.get("roles") or []),
        ]).lower()
        if query and query not in hay:
            continue
        hits.append(job)
        if len(hits) >= 10:
            break
    return hits


def main():
    jobs = json.loads((ROOT / "data" / "jobs.json").read_text())
    alerts_path = ROOT / "private" / "alerts.json"
    alerts = json.loads(alerts_path.read_text()) if alerts_path.exists() else []
    send = os.environ.get("ALERTS_SEND") == "1"
    print(f"{len(alerts)} saved alerts; send={'yes' if send else 'no (disabled)'}")
    if not send:
        print("Refusing to send. Set ALERTS_SEND=1 only after go-live approval.")
        return 0
    # Intentionally unimplemented: live sending needs the private sheet export
    # and a mail provider the owner has approved.
    print("Sending is approved in env but no mail transport is configured.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
