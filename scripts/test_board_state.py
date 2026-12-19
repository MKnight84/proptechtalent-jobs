#!/usr/bin/env python3
"""Lightweight checks for URL-state helpers and empty-state copy contracted in app.js."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / "app.js").read_text()
HTML = (ROOT / "index.html").read_text()
CSS = (ROOT / "style.css").read_text()


class BoardStateTest(unittest.TestCase):
    def test_url_state_hooks_present(self):
        self.assertIn('history[method]', APP)
        self.assertIn('"pushState"', APP)
        self.assertIn('"replaceState"', APP)
        self.assertIn('addEventListener("popstate"', APP)
        self.assertIn("stateToParams", APP)
        self.assertIn("applyParams", APP)

    def test_empty_state_copy(self):
        self.assertIn("No jobs match your filters", APP)
        self.assertIn("Clear all filters", APP)
        self.assertIn("empty-state", CSS)

    def test_location_clear_also_clears_hero_loc(self):
        # clearGroup("location") must wipe locationText used by the hero search.
        block = re.search(r'function clearGroup\(group\) \{(.*?)\}', APP, re.S).group(1)
        self.assertIn('group === "location"', block)
        self.assertIn("filters.locationText = \"\"", block)

    def test_archive_filter_on_load(self):
        self.assertIn("!j.archived", APP)

    def test_mobile_nav_escape_and_toggle(self):
        self.assertIn('e.key !== "Escape"', APP)
        self.assertIn("setNavOpen", APP)
        self.assertIn("nav-toggle.is-open", CSS)

    def test_company_unfold_when_filtered(self):
        self.assertIn("shouldUnfoldCompany", APP)
        self.assertIn("filters.companies.size === 1", APP)


if __name__ == "__main__":
    unittest.main()
