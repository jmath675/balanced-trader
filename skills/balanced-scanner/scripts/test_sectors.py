"""Offline tests for sectors.py: the broad sector map and the Cybersecurity / Biotech industry tags."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sectors as se


class SectorTest(unittest.TestCase):
    def test_broad_sectors_unchanged(self):
        self.assertEqual(se.sector_of("2834"), "Health Care")
        self.assertEqual(se.sector_of("2836"), "Health Care")
        self.assertEqual(se.sector_of("7372"), "Technology")
        self.assertEqual(se.sector_of("3577"), "Technology")
        self.assertIsNone(se.sector_of(None))


class IndustryTest(unittest.TestCase):
    def test_cybersecurity_pure_plays(self):
        for s, sic in [("CRWD", "7372"), ("PANW", "3577"), ("ZS", "7371"), ("okta", "7372")]:
            self.assertEqual(se.industry_of(s, sic), "Cybersecurity", s)

    def test_diversified_tech_is_not_cyber(self):
        for s, sic in [("MSFT", "7372"), ("CSCO", "3576"), ("AKAM", "7389"), ("CRM", "7372")]:
            self.assertIsNone(se.industry_of(s, sic), s)

    def test_biotech_by_sic(self):
        self.assertEqual(se.industry_of("AMGN", "2836"), "Biotech")
        self.assertEqual(se.industry_of("VRTX", "2834"), "Biotech")
        self.assertEqual(se.industry_of("INCY", "8731"), "Biotech")

    def test_pharma_tools_and_cros_are_not_biotech(self):
        for s, sic in [("LLY", "2834"), ("PFE", "2834"), ("TEVA", "2834"), ("ZTS", "2834"),
                       ("TECH", "2836"), ("IQV", "8731"), ("MDT", "3845")]:
            self.assertIsNone(se.industry_of(s, sic), s)

    def test_lists_do_not_overlap(self):
        self.assertFalse(se.CYBERSECURITY & (se.BIOTECH_INCLUDE | se.BIOTECH_EXCLUDE))
        self.assertFalse(se.BIOTECH_INCLUDE & se.BIOTECH_EXCLUDE)

    def test_set_industries_keeps_sector(self):
        state = {"sic": {"CRWD": "7372", "VRTX": "2834", "LLY": "2834", "AAPL": "3571"},
                 "sector": {"CRWD": "Technology", "VRTX": "Health Care", "LLY": "Health Care", "AAPL": "Technology"}}
        se.set_industries(state)
        self.assertEqual(state["industry"], {"CRWD": "Cybersecurity", "VRTX": "Biotech"})
        self.assertEqual(state["sector"]["CRWD"], "Technology")
        self.assertEqual(state["sector"]["VRTX"], "Health Care")


if __name__ == "__main__":
    unittest.main()
