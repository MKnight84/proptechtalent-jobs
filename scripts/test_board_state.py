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

    def test_load_more_hidden_when_zero_results(self):
        # Empty branch must hide #more; CSS must honor [hidden] over .more { display:block }.
        self.assertIn("more.hidden = true", APP)
        self.assertIsNotNone(re.search(r"if \(total === 0\) \{.*?more\.hidden = true", APP, re.S))
        self.assertIn("shown >= total", APP)
        self.assertIn(".more[hidden]", CSS)
        self.assertIn("display: none", CSS.split(".more[hidden]")[1].split("}")[0])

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
        # Logo + × stay on the first header row; menu panel renders underneath.
        self.assertIn('grid-template-areas: "brand toggle" "actions actions"', CSS)

    def test_company_unfold_when_filtered(self):
        self.assertIn("shouldUnfoldCompany", APP)
        self.assertIn("filters.companies.size === 1", APP)

    def test_drawer_loads_job_detail_files(self):
        self.assertIn("Loading job details", APP)
        self.assertIn("data/jobs/", APP)
        self.assertIn("sanitizeHtml", APP)
        self.assertIn("Full job description is hosted on", APP)


if __name__ == "__main__":
    unittest.main()
