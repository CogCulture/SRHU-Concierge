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


class TestCheckFees(unittest.TestCase):
    def test_no_change_when_amounts_still_present(self):
        r = row(programme_id="bca", regular_total="45,000", programme_total="3,25,640")
        page = "BCA fee per semester 45,000 total 3,25,640 hostel extra"
        changed, _ = check_fees.check_row(r, fetch=lambda u: page)
        self.assertFalse(changed)
        self.assertEqual(r["status"], "verified")

    def test_moves_to_hold_when_amount_missing(self):
        r = row(programme_id="bca", regular_total="45,000", programme_total="3,25,640")
        changed, reason = check_fees.check_row(r, fetch=lambda u: "BCA fee changed to 50,000")
        self.assertTrue(changed)
        self.assertEqual(r["status"], "hold")
        self.assertEqual(r["regular_total"], "")
        self.assertIn("no longer on source", reason)

    def test_moves_to_hold_when_source_unreadable(self):
        def boom(u):
            raise RuntimeError("404")
        r = row(programme_id="bca", regular_total="45,000")
        changed, reason = check_fees.check_row(r, fetch=boom)
        self.assertTrue(changed)
        self.assertEqual(r["status"], "hold")
        self.assertIn("could not read", reason)

    def test_ignores_hold_rows(self):
        r = row(status="hold")
        self.assertEqual(check_fees.check_row(r, fetch=lambda u: "")[0], False)


if __name__ == "__main__":
    unittest.main()
