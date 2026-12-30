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

    def test_check_scans_data(self):
        text = (ROOT / "scripts" / "check_no_getro.py").read_text()
        self.assertIn('"data"', text)
        self.assertNotIn('SKIP_DIRS = {".git", "evidence"', text)


if __name__ == "__main__":
    unittest.main()
