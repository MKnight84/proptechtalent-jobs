#!/usr/bin/env python3
"""Unit tests for scrape_status.json builder and feed_url helpers."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("scrape", ROOT / "scripts" / "scrape.py")
scrape = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scrape)


class ScrapeStatusTest(unittest.TestCase):
    def test_feed_url_known_ats(self):
        self.assertEqual(
            scrape.feed_url("greenhouse", "venncity"),
            "https://boards-api.greenhouse.io/v1/boards/venncity/jobs",
        )
        self.assertEqual(
            scrape.feed_url("jazzhr", "parity"),
            "https://parity.applytojob.com/apply/jobs",
        )
        self.assertEqual(
            scrape.feed_url("adp", "cid/cc"),
            "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=cid&ccId=cc&lang=en_US",
        )
        self.assertEqual(
            scrape.feed_url("sitemap", "https://careers.procore.com"),
            "https://careers.procore.com",
        )

    def test_status_categories(self):
        sources = [
            {"slug": "okco", "name": "Ok Co", "feeds": [{"ats": "greenhouse", "tenant": "ok"}]},
            {"slug": "empty", "name": "Empty", "feeds": [{"ats": "lever", "tenant": "empty"}]},
            {"slug": "none", "name": "None", "feeds": []},
            {"slug": "otherco", "name": "Other", "feeds": [{"ats": "other", "tenant": "x.com"}]},
            {"slug": "badco", "name": "Bad", "feeds": [{"ats": "greenhouse", "tenant": "bad"}]},
        ]
        report = [
            {"slug": "okco", "ats": "greenhouse", "tenant": "ok", "pulled": 2, "error": None},
            {"slug": "empty", "ats": "lever", "tenant": "empty", "pulled": 0, "error": None},
            {"slug": "otherco", "ats": "other", "tenant": "x.com", "pulled": None, "error": "uncovered"},
            {"slug": "badco", "ats": "greenhouse", "tenant": "bad", "pulled": None, "error": "HTTP Error 403"},
        ]
        jobs = [
            {"company_slug": "okco", "id": "gh-1"},
            {"company_slug": "okco", "id": "gh-2"},
        ]
        status = scrape.build_scrape_status(sources, report, jobs, generated_at="2026-12-20T00:00:00Z")
        self.assertEqual(status["generated_at"], "2026-12-20T00:00:00Z")
        by_slug = {c["slug"]: c for c in status["companies"]}
        self.assertEqual(by_slug["okco"]["status"], "ok")
        self.assertEqual(by_slug["okco"]["job_count"], 2)
        self.assertEqual(by_slug["empty"]["status"], "zero_jobs")
        self.assertEqual(by_slug["none"]["status"], "unconfigured")
        self.assertIsNone(by_slug["none"]["ats"])
        self.assertEqual(by_slug["otherco"]["status"], "unsupported")
        self.assertEqual(by_slug["badco"]["status"], "error")
        self.assertEqual(by_slug["badco"]["error"], "HTTP Error 403")
        self.assertEqual(status["summary"], {
            "total_sources": 5,
            "with_jobs": 1,
            "zero_jobs": 1,
            "unconfigured": 1,
            "unsupported": 1,
            "errors": 1,
            "total_jobs": 2,
        })

    def test_status_ok_beats_unsupported_secondary_feed(self):
        sources = [{
            "slug": "mixed", "name": "Mixed",
            "feeds": [
                {"ats": "greenhouse", "tenant": "mixed"},
                {"ats": "other", "tenant": "ignore.me"},
            ],
        }]
        report = [
            {"slug": "mixed", "ats": "greenhouse", "tenant": "mixed", "pulled": 1, "error": None},
            {"slug": "mixed", "ats": "other", "tenant": "ignore.me", "pulled": None, "error": "uncovered"},
        ]
        jobs = [{"company_slug": "mixed", "id": "gh-1"}]
        status = scrape.build_scrape_status(sources, report, jobs, generated_at="2026-12-20T00:00:00Z")
        self.assertEqual(status["companies"][0]["status"], "ok")
        self.assertEqual(status["summary"]["with_jobs"], 1)

    def test_archived_jobs_excluded_from_counts(self):
        sources = [{"slug": "acme", "name": "Acme", "feeds": [{"ats": "greenhouse", "tenant": "acme"}]}]
        report = [{"slug": "acme", "ats": "greenhouse", "tenant": "acme", "pulled": 2, "error": None}]
        jobs = [
            {"company_slug": "acme", "id": "gh-1"},
            {"company_slug": "acme", "id": "gh-old", "archived": True, "archive_reason": "stale"},
        ]
        status = scrape.build_scrape_status(sources, report, jobs, generated_at="2026-12-20T00:00:00Z")
        self.assertEqual(status["companies"][0]["job_count"], 1)
        self.assertEqual(status["summary"]["total_jobs"], 1)
        self.assertEqual(status["companies"][0]["status"], "ok")

    def test_stable_id_is_deterministic(self):
        self.assertEqual(scrape.stable_id("sitemap", "https://example.com/jobs/a"), scrape.stable_id("sitemap", "https://example.com/jobs/a"))
        self.assertNotEqual(scrape.stable_id("sitemap", "a"), scrape.stable_id("sitemap", "b"))


if __name__ == "__main__":
    unittest.main()
