#!/usr/bin/env python3
"""Tests for HTML sanitization and per-job detail file generation."""
import importlib.util
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("job_detail", ROOT / "scripts" / "job_detail.py")
job_detail = importlib.util.module_from_spec(spec)
spec.loader.exec_module(job_detail)


class SanitizeHtmlTest(unittest.TestCase):
    def test_strips_scripts_styles_and_handlers(self):
        dirty = (
            '<p onclick="alert(1)">Hello</p>'
            "<script>alert(2)</script>"
            "<style>p{color:red}</style>"
            '<a href="javascript:alert(3)" onmouseover="x()">bad</a>'
            '<a href="https://example.com/jobs">ok</a>'
            '<img src=x onerror="alert(4)">'
        )
        clean = job_detail.sanitize_html(dirty)
        self.assertIn("<p>Hello</p>", clean)
        self.assertNotIn("script", clean.lower())
        self.assertNotIn("style", clean.lower())
        self.assertNotIn("onclick", clean.lower())
        self.assertNotIn("onmouseover", clean.lower())
        self.assertNotIn("javascript:", clean.lower())
        self.assertNotIn("<img", clean.lower())
        self.assertIn('href="https://example.com/jobs"', clean)
        self.assertIn("ok", clean)

    def test_decodes_greenhouse_escaped_content(self):
        escaped = "&lt;h2&gt;Build the Path Forward&lt;/h2&gt;&lt;p&gt;Join us.&lt;/p&gt;"
        clean = job_detail.sanitize_html(escaped)
        self.assertIn("<h2>Build the Path Forward</h2>", clean)
        self.assertIn("<p>Join us.</p>", clean)
        self.assertNotIn("&lt;", clean)

    def test_keeps_safe_structure_and_drops_unknown_tags(self):
        raw = "<h3>Role</h3><ul><li>One</li></ul><custom>Keep text</custom><iframe src='https://evil'></iframe>"
        clean = job_detail.sanitize_html(raw)
        self.assertIn("<h3>Role</h3>", clean)
        self.assertIn("<li>One</li>", clean)
        self.assertIn("Keep text", clean)
        self.assertNotIn("<custom", clean)
        self.assertNotIn("iframe", clean.lower())


class DetailFileTest(unittest.TestCase):
    def test_greenhouse_lever_ashby_extractors(self):
        gh, pay = job_detail.greenhouse_detail({
            "content": "&lt;p&gt;Hello GH&lt;/p&gt;",
            "departments": [{"name": "Marketing"}],
            "offices": [{"name": "HQ", "location": "Columbus, Ohio, United States"}],
            "first_published": "2026-12-22T08:46:21-05:00",
            "updated_at": "2026-12-23T08:46:21-05:00",
            "pay_input_ranges": [{
                "min_cents": 14868000, "max_cents": 21480000, "currency_type": "USD",
                "title": "Base salary", "blurb": "&lt;p&gt;Range&lt;/p&gt;",
            }],
        })
        self.assertIn("Hello GH", gh["description_html"])
        self.assertEqual(gh["department"], "Marketing")
        self.assertEqual(pay["min"], 148680)
        self.assertEqual(gh["pay_ranges"][0]["max"], 214800)

        lever, lever_pay = job_detail.lever_detail({
            "description": "<div>About the team</div>",
            "lists": [{"text": "What You'll Do:", "content": "<li>Ship work</li>"}],
            "additional": "<div>Health insurance</div>",
            "salaryRange": {"currency": "USD", "min": 145000, "max": 170000, "interval": "per-year-salary"},
            "salaryDescription": "<div>NYC only</div>",
            "categories": {"commitment": "Full Time", "department": "Sales", "team": "Enterprise", "location": "NYC", "allLocations": ["NYC"]},
            "workplaceType": "hybrid",
        })
        self.assertIn("About the team", lever["description_html"])
        self.assertEqual(lever["employment_type"], "Full Time")
        self.assertIn("Ship work", lever["sections"][0]["html"])
        self.assertIn("Health insurance", lever["benefits_html"])
        self.assertEqual(lever_pay["period"], "year")

        ashby, ashby_pay = job_detail.ashby_detail({
            "descriptionHtml": "<p>Ashby role</p><script>bad()</script>",
            "employmentType": "FullTime",
            "department": "Engineering",
            "team": "Platform",
            "location": "Edmonton",
            "workplaceType": "Hybrid",
            "publishedAt": "2026-06-25T18:47:43.356+00:00",
            "compensation": {
                "compensationTierSummary": "$137.9K – $221.4K",
                "summaryComponents": [{"compensationType": "Salary", "currencyCode": "USD", "minValue": 137900, "maxValue": 221400, "interval": "1 YEAR"}],
            },
        })
        self.assertIn("Ashby role", ashby["description_html"])
        self.assertNotIn("script", ashby["description_html"].lower())
        self.assertEqual(ashby["employment_type"], "Full-Time")
        self.assertEqual(ashby_pay["min"], 137900)
        self.assertEqual(ashby["pay_summary"], "$137.9K – $221.4K")

    def test_write_details_keeps_jobs_json_slim(self):
        jobs = [{
            "id": "gh-1",
            "company_slug": "acme",
            "title": "Engineer",
            "_detail": {"description_html": "<p>Full posting</p>", "department": "Engineering"},
        }]
        with tempfile.TemporaryDirectory() as tmp:
            written, removed = job_detail.write_details(jobs, root=tmp, prune=True)
            self.assertEqual(written, 1)
            self.assertEqual(removed, 0)
            path = job_detail.detail_path("acme", "gh-1", tmp)
            payload = json.loads(path.read_text())
            self.assertEqual(payload["description_html"], "<p>Full posting</p>")
            job_detail.strip_details(jobs)
            self.assertNotIn("_detail", jobs[0])
            self.assertNotIn("description_html", jobs[0])
            stale = pathlib.Path(tmp) / "gone__old.json"
            stale.write_text("{}\n")
            written, removed = job_detail.write_details(jobs, root=tmp, prune=True)
            self.assertEqual(removed, 1)
            self.assertFalse(stale.exists())

    def test_filename_is_unique_per_company_and_id(self):
        a = job_detail.detail_stem("zillow", "8f-1")
        b = job_detail.detail_stem("other", "8f-1")
        self.assertNotEqual(a, b)
        self.assertEqual(job_detail.detail_stem("acme co", "gh-1"), "acme_co__gh-1")


if __name__ == "__main__":
    unittest.main()
