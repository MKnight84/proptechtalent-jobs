#!/usr/bin/env python3
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from archive_jobs import apply_archive, classify, is_non_job, is_stale, is_talent_pool  # noqa: E402


class ArchiveJobsTest(unittest.TestCase):
    def test_stale_before_mid_2025(self):
        self.assertTrue(is_stale("2025-06-14"))
        self.assertFalse(is_stale("2025-06-15"))
        self.assertFalse(is_stale("2026-01-01"))

    def test_non_job_titles(self):
        self.assertTrue(is_non_job("General Application"))
        self.assertTrue(is_non_job("Account Manager - Future Opportunities"))
        self.assertTrue(is_non_job("Join our Talent Pool"))
        self.assertTrue(is_non_job("Join our Talent Network"))
        self.assertTrue(is_non_job("Is 75F your dream company but you don't see your job?"))
        self.assertFalse(is_non_job("Senior Backend Engineer"))

    def test_talent_pool_flag(self):
        self.assertTrue(is_talent_pool("Join our Talent Pool"))
        self.assertTrue(is_talent_pool("VTS Talent Network - Canada"))
        self.assertFalse(is_talent_pool("General Application"))

    def test_classify_prefers_non_job(self):
        tags = classify({"title": "General Application", "posted": "2020-01-01"})
        self.assertEqual(tags["archive_reason"], "non_job")
        self.assertTrue(tags["archived"])

    def test_apply_archive_roundtrip_on_fixture(self):
        jobs = [
            {"id": "1", "title": "Engineer", "posted": "2026-01-01", "company": "A"},
            {"id": "2", "title": "General Application", "posted": "2026-01-01", "company": "B"},
            {"id": "3", "title": "Old Role", "posted": "2024-01-01", "company": "C"},
            {"id": "4", "title": "Join our Talent Pool", "posted": "2026-01-01", "company": "D"},
        ]
        updated, archived = apply_archive(jobs)
        self.assertEqual(len(updated), 4)
        self.assertEqual(len(archived), 3)
        live = [j for j in updated if not j.get("archived")]
        self.assertEqual(len(live), 1)
        talent = [j for j in archived if j.get("talent_pool_outreach")]
        self.assertEqual(len(talent), 1)

    def test_repo_archive_counts(self):
        jobs = json.loads((ROOT / "data" / "jobs.json").read_text())
        archived = [j for j in jobs if j.get("archived")]
        live = [j for j in jobs if not j.get("archived")]
        stale = [j for j in archived if j.get("archive_reason") == "stale"]
        non_job = [j for j in archived if j.get("archive_reason") == "non_job"]
        talent = [j for j in archived if j.get("talent_pool_outreach")]
        self.assertGreaterEqual(len(stale), 70)
        self.assertGreaterEqual(len(non_job), 9)
        self.assertGreaterEqual(len(talent), 2)
        self.assertEqual(len(live) + len(archived), len(jobs))
        path = ROOT / "data" / "archived_jobs.json"
        self.assertTrue(path.exists())
        dumped = json.loads(path.read_text())
        self.assertEqual(len(dumped), len(archived))


if __name__ == "__main__":
    unittest.main()
