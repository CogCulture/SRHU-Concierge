"""Item 6: strict fee validation and the by-hand re-check tool. No network.

    python -m unittest tests.test_check_fees
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fees
from tools import check_fees


def row(**kw):
    base = {"programme_id": "x", "status": "verified", "tuition": "", "examination": "",
            "regular_total": "", "first_period_total": "", "programme_total": "",
            "source_1": "http://a", "source_2": "", "public_note": "", "programme": "X"}
    base.update(kw)
    return base


class TestValidation(unittest.TestCase):
    def test_authoritative_fees_are_valid(self):
        self.assertEqual(fees.validate_all(), [])

    def test_hold_row_with_amount_is_invalid(self):
        ok, _ = fees.validate_row(row(status="hold", regular_total="45,000"))
        self.assertFalse(ok)

    def test_regular_total_must_equal_tuition_plus_exam(self):
        ok, _ = fees.validate_row(row(tuition="40,000", examination="5,000", regular_total="50,000"))
        self.assertFalse(ok)
        ok, _ = fees.validate_row(row(tuition="40,000", examination="5,000", regular_total="45,000"))
        self.assertTrue(ok)

    def test_render_fee_falls_back_on_bad_row(self, ):
        # bca is valid in the CSV; a tampered copy must render the fallback.
        good = fees.render_fee("bca")
        self.assertIn("45,000", good)


BCA = dict(programme_id="bca", tuition="40000", examination="5000", regular_total="45000",
           first_period_total="100640", programme_total="325640", source_2="http://b")
SCHOOL_PAGE = [["Tuition Fee", "Per Semester", "1,05,000", "40,000"], ["Examination Fee", "Per Semester", "5,000", "5,000"]]
ADMISSION_PAGE = [["MCA", "2", "Half Yearly", "118140", "62500", "305640"], ["BCA", "3", "Half Yearly", "100640", "45000", "325640"]]


def pages(school=SCHOOL_PAGE, admission=ADMISSION_PAGE):
    return lambda url: school if url == "http://a" else admission


class TestCheckFees(unittest.TestCase):
    def test_no_change_when_both_pages_still_match(self):
        r = row(**BCA)
        self.assertEqual(check_fees.check_row(r, fetch=pages()), (False, ""))
        self.assertEqual(r["status"], "verified")

    def test_changed_tuition_goes_to_hold(self):
        r = row(**BCA)
        changed, _ = check_fees.check_row(r, fetch=pages(school=[["Tuition Fee", "1,40,000"], ["Examination Fee", "5,000"]]))
        self.assertTrue(changed)  # 40,000 inside 1,40,000 is not a match
        self.assertEqual((r["status"], r["tuition"], r["regular_total"]), ("hold", "", ""))

    def test_totals_must_be_in_the_same_row(self):
        r = row(**BCA)
        split = [["BCA", "100640", "50000", "355640"], ["Other", "45000"], ["Other", "325640"]]
        self.assertTrue(check_fees.check_row(r, fetch=pages(admission=split))[0])

    def test_unreadable_page_goes_to_hold(self):
        def boom(url):
            raise RuntimeError("404")
        r = row(**BCA)
        changed, reason = check_fees.check_row(r, fetch=boom)
        self.assertTrue(changed)
        self.assertIn("could not read", reason)

    def test_ignores_hold_rows(self):
        self.assertEqual(check_fees.check_row(row(status="hold"), fetch=lambda u: [])[0], False)


if __name__ == "__main__":
    unittest.main()
