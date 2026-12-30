#!/usr/bin/env python3
"""Fixture test for scrape carry-forward and first_seen / last_seen."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("scrape", ROOT / "scripts" / "scrape.py")
scrape = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scrape)


class ScrapeMergeTest(unittest.TestCase):
    def test_success_preserves_first_seen_and_updates_last_seen(self):
        previous = [
            {
                "id": "gh-1", "company_slug": "acme", "title": "Old", "locations": ["NYC"],
                "first_seen": "2026-01-01", "last_seen": "2026-01-10",
            },
            {
                "id": "gh-2", "company_slug": "acme", "title": "Gone", "locations": ["SF"],
                "first_seen": "2026-01-02", "last_seen": "2026-01-10",
            },
        ]
        prior = scrape.prior_index(previous)
        pulled = [
            {"id": "gh-1", "company_slug": "acme", "title": "Still here", "locations": ["NYC"]},
            {"id": "gh-3", "company_slug": "acme", "title": "Brand new", "locations": ["Austin"]},
        ]
        stamped = scrape.stamp_pulled(pulled, prior, today="2026-12-17")
        by_id = {j["id"]: j for j in stamped}
        self.assertEqual(by_id["gh-1"]["first_seen"], "2026-01-01")
        self.assertEqual(by_id["gh-1"]["last_seen"], "2026-12-17")
        self.assertEqual(by_id["gh-3"]["first_seen"], "2026-12-17")
        self.assertEqual(by_id["gh-3"]["last_seen"], "2026-12-17")

    def test_seed_first_seen_from_posted_when_missing(self):
        prior = scrape.prior_index([
            {
                "id": "gh-legacy", "company_slug": "acme", "title": "Legacy", "locations": ["NYC"],
                "posted": "2026-06-01", "last_seen": "2026-06-15",
            },
        ])
        pulled = [
            {
                "id": "gh-legacy", "company_slug": "acme", "title": "Legacy", "locations": ["NYC"],
                "posted": "2026-06-01",
            },
            {
                "id": "gh-dated", "company_slug": "acme", "title": "Dated", "locations": ["SF"],
                "posted": "2026-11-01",
            },
            {
                "id": "gh-undated", "company_slug": "acme", "title": "No date", "locations": ["LA"],
                "posted": None,
            },
        ]
        stamped = scrape.stamp_pulled(pulled, prior, today="2026-12-17")
        by_id = {j["id"]: j for j in stamped}
        self.assertEqual(by_id["gh-legacy"]["first_seen"], "2026-06-01")
        self.assertEqual(by_id["gh-legacy"]["last_seen"], "2026-12-17")
        self.assertEqual(by_id["gh-dated"]["first_seen"], "2026-11-01")
        self.assertEqual(by_id["gh-dated"]["last_seen"], "2026-12-17")
        self.assertEqual(by_id["gh-undated"]["first_seen"], "2026-12-17")
        self.assertEqual(by_id["gh-undated"]["last_seen"], "2026-12-17")

    def test_failed_feed_carries_forward_same_ats(self):
        previous = [
            {
                "id": "gh-10", "company_slug": "acme", "title": "Engineer", "locations": ["NYC"],
                "first_seen": "2026-02-01", "last_seen": "2026-02-10",
            },
            {
                "id": "ashby-99", "company_slug": "acme", "title": "Other ATS", "locations": ["Remote"],
                "first_seen": "2026-02-01", "last_seen": "2026-02-10",
            },
            {
                "id": "gh-11", "company_slug": "otherco", "title": "Nope", "locations": ["LA"],
                "first_seen": "2026-02-01", "last_seen": "2026-02-10",
            },
        ]
        carried = scrape.carry_jobs(previous, "acme", "greenhouse")
        self.assertEqual([j["id"] for j in carried], ["gh-10"])
        self.assertEqual(carried[0]["first_seen"], "2026-02-01")
        self.assertEqual(carried[0]["last_seen"], "2026-02-10")

    def test_merge_success_and_carry(self):
        previous = [
            {
                "id": "gh-1", "company_slug": "okco", "title": "A", "locations": ["NYC"],
                "first_seen": "2026-03-01", "last_seen": "2026-03-10",
            },
            {
                "id": "lever-1", "company_slug": "badco", "title": "B", "locations": ["Remote"],
                "first_seen": "2026-03-01", "last_seen": "2026-03-10",
            },
        ]
        prior = scrape.prior_index(previous)
        ok = scrape.stamp_pulled(
            [{"id": "gh-1", "company_slug": "okco", "title": "A", "locations": ["NYC", "Boston"]}],
            prior,
            today="2026-12-17",
        )
        carried = scrape.carry_jobs(previous, "badco", "lever")
        report = [
            {"slug": "okco", "ats": "greenhouse", "pulled": 1, "error": None},
            {"slug": "badco", "ats": "lever", "pulled": None, "error": "timeout", "carried": len(carried)},
        ]
        jobs = scrape.merge_unique(ok + carried)
        by_key = {(j["company_slug"], j["id"]): j for j in jobs}
        self.assertEqual(len(jobs), 2)
        self.assertEqual(by_key[("okco", "gh-1")]["first_seen"], "2026-03-01")
        self.assertEqual(by_key[("okco", "gh-1")]["last_seen"], "2026-12-17")
        self.assertEqual(by_key[("okco", "gh-1")]["locations"], ["NYC", "Boston"])
        self.assertEqual(by_key[("badco", "lever-1")]["first_seen"], "2026-03-01")
        self.assertEqual(by_key[("badco", "lever-1")]["last_seen"], "2026-03-10")
        self.assertEqual(report[1]["carried"], 1)
        self.assertIsNone(report[0].get("carried"))


if __name__ == "__main__":
    unittest.main()
