#!/usr/bin/env python3
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from display_clean import (  # noqa: E402
    canonicalize_metro,
    clean_location,
    clean_title,
    normalize_sector,
    sector_matches,
    sector_parent,
)


class DisplayCleanTest(unittest.TestCase):
    def test_titles_strip_star(self):
        self.assertEqual(clean_title("*Enterprise Account Executive - Data Centers"), "Enterprise Account Executive - Data Centers")
        self.assertEqual(clean_title("  *Senior Backend Engineer"), "Senior Backend Engineer")
        self.assertEqual(clean_title("Office Manager"), "Office Manager")

    def test_locations_from_jobs_json_examples(self):
        cases = {
            "THA | Bangkok | IC1 69 Moo 2": "Bangkok, Thailand",
            "US | FL | Miami | 2925 Northwest 120th Terrace": "Miami, United States",
            "US | CA | Los Angeles | 15191 South Figueroa Street": "Los Angeles, United States",
            "US | AZ | Phoenix | 5100 E Roosevelt Street": "Phoenix, United States",
            "BRA | Barueri | Av. Prefeito Joao Vilallobo Quero, 2253": "Barueri, Brazil",
            "UK | Scotland | Client Site": "Scotland, United Kingdom",
            "IND | Bangalore | Level 10, CITRINE Block, WTC-4, Bagmane World Technology Center": "Bangalore, India",
            "ARE | Dubai | Plot No WA-39, WA-40, WA-41 Dubai World Central": "Dubai, United Arab Emirates",
            "NLD | Haarlem | J.W. Lucasweg 35": "Haarlem, Netherlands",
            "ROU | Cluj-Napoca | Liberty Technology Park, Strada Garii 21, Bldg. C, Floor 1": "Cluj-Napoca, Romania",
            "Remote": "Remote",
            "Remote-USA": "Remote",
            "USA": "United States",
            "New York City": "New York, United States",
            "Columbia, MO (Headquarters)": "Columbia, United States",
        }
        for raw, expected in cases.items():
            self.assertEqual(clean_location(raw), expected, raw)

    def test_real_jobs_json_samples(self):
        jobs = json.loads((ROOT / "data" / "jobs.json").read_text())
        starred = [j for j in jobs if j["title"].lstrip().startswith("*")]
        self.assertGreaterEqual(len(starred), 1)
        for j in starred[:5]:
            self.assertFalse(clean_title(j["title"]).startswith("*"))

        piped = [l for j in jobs for l in j.get("locations") or [] if "|" in l]
        self.assertGreaterEqual(len(piped), 5)
        for raw in piped[:20]:
            cleaned = clean_location(raw)
            self.assertTrue(cleaned)
            self.assertNotIn("|", cleaned)
            self.assertFalse(any(ch.isdigit() for ch in cleaned.split(",")[0]), raw + " -> " + cleaned)

    def test_normalize_sector(self):
        self.assertEqual(normalize_sector("All Types"), "")
        self.assertEqual(normalize_sector("residential"), "Residential")
        self.assertEqual(normalize_sector("CRE Technology"), "CRE Technology")
        self.assertEqual(normalize_sector("construction (hardware)"), "Construction (Hardware)")

    def test_metro_canonicalization(self):
        self.assertEqual(canonicalize_metro("New York City"), "New York, United States")
        self.assertEqual(canonicalize_metro("New York, NY"), "New York, United States")
        self.assertEqual(clean_location("New York City"), "New York, United States")
        self.assertEqual(clean_location("New York, United States"), "New York, United States")

    def test_sector_rollup(self):
        self.assertEqual(sector_parent("Residential Technology"), "Residential")
        self.assertEqual(sector_parent("Apartment"), "Residential")
        self.assertTrue(sector_matches(["Residential Technology"], "Residential"))
        self.assertTrue(sector_matches(["Apartment"], "Residential"))
        self.assertFalse(sector_matches(["Industrial"], "Residential"))


if __name__ == "__main__":
    unittest.main()

