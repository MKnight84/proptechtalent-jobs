#!/usr/bin/env python3
"""Fail if site/scripts still reference banned host strings."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
# Split literals so this file does not match itself; escape for literal dots.
PARTS = ["getro" + ".com", "cdn." + "getro", "filestack" + "content", "116" + "09"]
BANNED = re.compile("|".join(re.escape(p) for p in PARTS), re.I)
SCAN = {".html", ".css", ".js", ".py", ".yml", ".yaml", ".md"}
SKIP_DIRS = {".git", "evidence", "node_modules", "__pycache__", "data"}
SKIP_FILES = {"check_no_getro.py"}

hits = []
for path in ROOT.rglob("*"):
    if not path.is_file():
        continue
    if path.name in SKIP_FILES:
        continue
    if any(part in SKIP_DIRS for part in path.parts):
        continue
    if path.suffix.lower() not in SCAN:
        continue
    text = path.read_text(encoding="utf-8", errors="ignore")
    for i, line in enumerate(text.splitlines(), 1):
        if BANNED.search(line):
            hits.append(f"{path.relative_to(ROOT)}:{i}:{line.strip()[:160]}")

if hits:
    print("Banned host references found:")
    print("\n".join(hits))
    sys.exit(1)

print("OK: no banned hosts in site or scripts")
