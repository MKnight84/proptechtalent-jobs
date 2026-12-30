#!/usr/bin/env python3
"""Checks for source cleanup, alert sender lock, and generated page contracts."""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class SiteBuildTest(unittest.TestCase):
    def test_sources_have_no_third_party_board_fields(self):
        sources = json.loads((ROOT / "data" / "sources.json").read_text())
        self.assertGreaterEqual(len(sources), 200)
        for src in sources:
            self.assertIn("source", src)
            self.assertNotIn("sectors", src)
            self.assertNotIn("stage", src)
            blob = json.dumps(src).lower()
            self.assertNotIn("getro", blob)

    def test_alert_sender_stays_disabled(self):
        text = (ROOT / "scripts" / "send_alerts.py").read_text()
        self.assertIn('ALERTS_SEND', text)
        self.assertIn("Refusing to send", text)
        workflow = (ROOT / ".github" / "workflows" / "alerts.yml").read_text()
        self.assertIn("# schedule:", workflow)
        self.assertNotIn("\n  schedule:", workflow)

    def test_privacy_and_404_exist(self):
        privacy = (ROOT / "privacy" / "index.html").read_text()
        self.assertIn("Second Century Foundation d/b/a FIRE", privacy)
        self.assertIn("request deletion", privacy.lower())
        missing = (ROOT / "404.html").read_text()
        self.assertIn("Page not found", missing)
        home = (ROOT / "index.html").read_text()
        self.assertIn("innovatere.org", home)
        self.assertIn("privacy/", home)

    def test_every_job_has_detail_file_page_and_matching_title(self):
        jobs = json.loads((ROOT / "data" / "jobs.json").read_text())
        self.assertGreater(len(jobs), 1000)
        missing_detail = []
        missing_page = []
        mismatched = []
        for job in jobs:
            stem = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in f"{job['company_slug']}__{job['id']}")
            detail_path = ROOT / "data" / "jobs" / f"{stem}.json"
            page_path = ROOT / "jobs" / stem / "index.html"
            if not detail_path.exists():
                missing_detail.append(job["id"])
                continue
            detail = json.loads(detail_path.read_text())
            if detail.get("title") != job.get("title"):
                mismatched.append(job["id"])
            if not job.get("archived") and not page_path.exists():
                missing_page.append(job["id"])
        self.assertEqual(missing_detail, [])
        self.assertEqual(mismatched[:10], [])
        self.assertEqual(missing_page[:10], [])

    def test_work_mode_is_not_defaulted(self):
        build = (ROOT / "scripts" / "build_site.py").read_text()
        app = (ROOT / "app.js").read_text()
        self.assertNotIn('else "On-site"', build)
        self.assertNotIn('j.remote ? "Remote" : "On-site"', app)
        flex = (ROOT / "jobs" / "flex-2-a5851101-9f65-4df0-921c-337b0808faf9__gh-4765961005" / "index.html").read_text()
        self.assertNotIn(">On-site<", flex)
        self.assertIn("Director, Outsourced Sales Operations SMB", flex)

    def test_counsel_constraints(self):
        sources = json.loads((ROOT / "data" / "sources.json").read_text())
        self.assertTrue(all(src.get("source") for src in sources))
        check = (ROOT / "scripts" / "check_no_getro.py").read_text()
        self.assertIn('"data"', check)
        self.assertIn("evidence", check)
        privacy = (ROOT / "privacy" / "index.html").read_text()
        self.assertIn("Second Century Foundation d/b/a FIRE", privacy)
        self.assertFalse((ROOT / "evidence").exists())

    def test_check_scans_data(self):
        text = (ROOT / "scripts" / "check_no_getro.py").read_text()
        self.assertIn('"data"', text)
        self.assertNotIn('SKIP_DIRS = {".git", "evidence"', text)


if __name__ == "__main__":
    unittest.main()
