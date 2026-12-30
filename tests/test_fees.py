"""Fees and scholarships are built by code from the CSV. No LLM, no network.

    python -m unittest tests.test_fees
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fees


class TestFeeRendering(unittest.TestCase):
    def test_btech_cse(self):
        t = fees.render_fee("btech-cse")
        self.assertIn("1,10,000", t)
        self.assertIn("per semester", t)
        self.assertIn("1,65,640", t)
        self.assertIn("9,35,640", t)

    def test_btech_cse_hons(self):
        t = fees.render_fee("btech-cse-hons")
        self.assertIn("1,40,000", t)
        self.assertIn("1,95,640", t)
        self.assertIn("11,75,640", t)

    def test_bca(self):
        t = fees.render_fee("bca")
        self.assertIn("45,000", t)
        self.assertIn("1,00,640", t)
        self.assertIn("3,25,640", t)

    def test_mba_has_only_regular(self):
        t = fees.render_fee("mba")
        self.assertIn("1,82,500", t)
        self.assertNotIn("First semester", t)
        self.assertNotIn("Full course", t)

    def test_bpharm(self):
        t = fees.render_fee("bpharm")
        self.assertIn("76,500", t)
        self.assertIn("1,32,740", t)
        self.assertIn("6,68,240", t)

    def test_mha(self):
        t = fees.render_fee("mha")
        self.assertIn("62,500", t)
        self.assertIn("1,30,140", t)
        self.assertIn("3,17,640", t)

    def test_hold_rows_show_no_number(self):
        for pid in ("bsc-nursing", "bpt", "bmls", "hostel"):
            t = fees.render_fee(pid)
            self.assertNotIn("₹", t, pid)
            self.assertIn("9720444666", t, pid)

    def test_not_published_rows(self):
        for pid in ("mbbs", "pharmd"):
            t = fees.render_fee(pid)
            self.assertIn("does not publish", t, pid)
            self.assertNotIn("₹", t, pid)
            self.assertIn("9720444666", t, pid)


class TestAliasMatching(unittest.TestCase):
    def test_bca_hons_does_not_become_bca(self):
        ids = fees.match_fee_ids("what are the fees for bca hons")
        self.assertIn("bca-hons", ids)
        self.assertNotIn("bca", ids)

    def test_bca_alone(self):
        self.assertIn("bca", fees.match_fee_ids("BCA ki fees kitni hai?"))

    def test_ms_not_matched_inside_words(self):
        # 'admissions' and 'forms' must not trigger the md-ms row
        self.assertNotIn("md-ms", fees.match_fee_ids("how do admissions forms work"))

    def test_btech_cse_adds_hons(self):
        ids = fees.match_fee_ids("What are the fees for B.Tech CSE?")
        self.assertIn("btech-cse", ids)
        self.assertIn("btech-cse-hons", ids)


class TestScholarshipRendering(unittest.TestCase):
    def test_merit_ug_85_percent(self):
        # 80% to below 90% UG -> 60% of tuition fee
        self.assertIn("60% of tuition fee", fees.render_scholarship("merit-ug-2"))

    def test_yoga_merit_is_on_hold(self):
        t = fees.render_scholarship("yoga-merit")
        self.assertNotIn("%", t)
        self.assertIn("9720444666", t)


if __name__ == "__main__":
    unittest.main()
