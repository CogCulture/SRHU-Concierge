"""Fee-table parser tests against saved HTML fixtures. No network.

    python -m unittest tests.test_fee_table
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bs4 import BeautifulSoup
import get_website_text as g

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def _table(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        html = f.read()
    return BeautifulSoup(html, "html.parser").find("table")


class TestFeeTableParser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sst = g.parse_fee_table(_table("sst_fees.html"),
                                    "School of Science & Technology", "http://x", "today")

    def _tuition(self, course_contains):
        return [r["amount_inr"] for r in self.sst
                if r["fee_head"].startswith("Tuition")
                and course_contains.lower() in r["programme"].lower()]

    def test_row_count_is_8_courses_x_9_heads(self):
        self.assertEqual(len(self.sst), 72)
        self.assertEqual(len({r["programme"] for r in self.sst}), 8)
        self.assertEqual(len({r["fee_head"] for r in self.sst}), 9)

    def test_known_tuition_values(self):
        self.assertIn("1,05,000", self._tuition("B.Tech. Computer Science"))
        self.assertIn("1,00,000", self._tuition("Electronics"))
        self.assertIn("40,000", self._tuition("BCA"))
        self.assertIn("55,000", self._tuition("MCA"))

    def test_hostel_is_54000_per_semester(self):
        hostel = {r["amount_inr"] for r in self.sst if r["fee_head"].startswith("Hostel")}
        self.assertEqual(hostel, {"54,000"})
        freqs = {r["frequency"] for r in self.sst if r["fee_head"].startswith("Hostel")}
        self.assertEqual(freqs, {"Per Semester"})

    def test_mha_total_fee(self):
        rows = g.parse_fee_table(_table("hims_admission_fees.html"),
                                 "Himalayan Institute of Medical Sciences", "http://x", "today")
        mha = [r["amount_inr"] for r in rows if r["programme"] == "MHA"]
        self.assertEqual(mha, ["3,17,640"])


if __name__ == "__main__":
    unittest.main()
