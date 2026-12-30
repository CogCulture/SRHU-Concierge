"""PhD seat matrix (Office Order 322, page 3). No network.

    python -m unittest tests.test_phd_seats
"""
import csv
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SEATS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "sheets", "phd_seats.csv")


class TestPhdSeats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(SEATS, encoding="utf-8-sig", newline="") as f:
            cls.rows = list(csv.DictReader(f))

    def test_nineteen_specialisations(self):
        self.assertEqual(len(self.rows), 19)

    def test_columns(self):
        self.assertEqual(list(self.rows[0].keys()),
                         ["specialization", "code", "seats_vacant", "source"])

    def test_known_values(self):
        by_name = {r["specialization"]: r for r in self.rows}
        self.assertEqual(by_name["Computer Science"]["code"], "1104801")
        self.assertEqual(by_name["Computer Science"]["seats_vacant"], "59")
        self.assertEqual(by_name["Clinical Research"]["seats_vacant"], "2")
        self.assertEqual(by_name["Yoga Sciences"]["seats_vacant"], "10")

    def test_every_seat_count_is_a_positive_integer(self):
        for r in self.rows:
            self.assertTrue(r["seats_vacant"].isdigit(), r["specialization"])
            self.assertGreater(int(r["seats_vacant"]), 0)


if __name__ == "__main__":
    unittest.main()
