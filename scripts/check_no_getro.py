#!/usr/bin/env python3
"""Fail if the repo still references banned host strings or Getro-derived fields."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
# Split literals so this file does not match itself; escape for literal dots.
PARTS = ["getro" + ".com", "cdn." + "getro", "filestack" + "content", "116" + "09"]
BANNED = re.compile("|".join(re.escape(p) for p in PARTS), re.I)
GETRO_TOKEN = re.compile(r"getro", re.I)
SCAN = {".html", ".css", ".js", ".py", ".yml", ".yaml", ".md", ".json", ".csv", ".txt", ".xml", ".svg"}
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
SKIP_FILES = {"check_no_getro.py"}

hits = []
for path in ROOT.rglob("*"):
    if not path.is_file():
        continue
    if path.name in SKIP_FILES:
        continue
    if any(part in SKIP_DIRS for part in path.parts):
        continue
    suffix = path.suffix.lower()
    in_data = "data" in path.parts or "evidence" in path.parts
    if suffix not in SCAN and not in_data:
        continue
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        continue
    for i, line in enumerate(text.splitlines(), 1):
        if BANNED.search(line) or (in_data and GETRO_TOKEN.search(line)):
            hits.append(f"{path.relative_to(ROOT)}:{i}:{line.strip()[:160]}")

if hits:
    print("Banned host references found:")
    print("\n".join(hits[:80]))
    if len(hits) > 80:
        print(f"... {len(hits) - 80} more")
    sys.exit(1)

print("OK: no banned hosts in site, scripts, or data")
