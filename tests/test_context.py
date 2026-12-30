"""Item 3 (clean website text) and item 4 (load the right knowledge, and less of
it). No LLM, no network - reads the regenerated knowledge files and the sheets.

    python -m unittest tests.test_context
"""
import glob
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import qa_engine as qe

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KNOWLEDGE = os.path.join(ROOT, "knowledge")


def website_files():
    return [fp for fp in glob.glob(os.path.join(KNOWLEDGE, "*", "*.txt"))
            if "brochure_" not in os.path.basename(fp)]


FORBIDDEN = [
    (re.compile(r"h-?\s?index", re.I), "an H-index"),
    (re.compile(r"50\s*%\s*[-–]\s*75\s*%"), "the 50-75% scholarship band"),
    (re.compile(r"30\s*%\s*[-–]\s*60\s*%"), "the 30-60% scholarship band"),
    (re.compile(r"up to 100\s*%\s*in\s*ug", re.I), "the 'up to 100% in UG' line"),
    (re.compile(r"\b650\+"), "a 650+ faculty count"),
    (re.compile(r"\b450\+"), "a 450+ faculty count"),
    (re.compile(r"(₹|\brs\b|\d[\d,]{4,})\D{0,15}hostel|hostel\D{0,15}(₹|\brs\b|\d[\d,]{4,})", re.I),
     "a hostel fee amount"),
]


class TestWebsiteTextIsClean(unittest.TestCase):
    def test_no_forbidden_content_in_website_files(self):
        for fp in website_files():
            with open(fp, encoding="utf-8") as f:
                text = f.read()
            for rx, what in FORBIDDEN:
                self.assertIsNone(rx.search(text),
                                  f"{what} is still in {os.path.relpath(fp, ROOT)}")

    def test_allied_page_has_no_course_durations(self):
        fp = os.path.join(KNOWLEDGE, "programmes", "allied_healthcare_programs.txt")
        with open(fp, encoding="utf-8") as f:
            lines = f.read().splitlines()
        for line in lines:
            self.assertFalse(re.match(r"^\d+(\s*\+\s*\d+)?\s*(years?|yrs?)$", line.strip(), re.I),
                             f"duration line survived: {line!r}")


class TestLoadsRightKnowledge(unittest.TestCase):
    def test_greeting_loads_only_core(self):
        self.assertEqual(qe.load_info("hi", []), qe.CORE)

    def test_fee_question_hides_amounts_but_shows_menu(self):
        ctx = qe.load_info("What are the fees for B.Tech CSE?", ["fees"])
        self.assertIn("programme_id", ctx)       # the menu is there
        self.assertIn("btech-cse", ctx)
        self.assertNotIn("9,35,640", ctx)        # but never an amount
        self.assertNotIn("1,10,000", ctx)

    def test_scholarship_menu_hides_benefit(self):
        ctx = qe.load_info("What scholarship can I get?", ["fees"])
        self.assertIn("merit-ug-2", ctx)
        self.assertNotIn("60% of tuition fee", ctx)   # benefit is hidden from the model

    def test_context_budgets(self):
        fee = qe.load_info("What are the fees for B.Tech CSE?", ["fees"])
        self.assertLessEqual(len(fee), qe.LIMIT_FEE)
        school = qe.load_info("Tell me about B.Tech CSE", ["programmes"])
        self.assertLessEqual(len(school), qe.LIMIT_SCHOOL)
        anything = qe.load_info("Do you offer education loans?", [])
        self.assertLessEqual(len(anything), qe.LIMIT_ANY)
        # A broad question that pulls a lot of knowledge still stays within the cap.
        big = qe.load_info("When is the last date for the PhD entrance form?",
                           ["admissions", "programmes"])
        self.assertLessEqual(len(big), qe.LIMIT_ANY)

    def test_no_domain_question_is_not_empty(self):
        # "Is there a library?" matches no domain but must still pull knowledge.
        ctx = qe.load_info("Is there a library?", [])
        self.assertGreater(len(ctx), len(qe.CORE))

    def test_school_scoped_loading(self):
        # A nursing question loads the nursing files, not every school.
        ctx = qe.load_info("What is the eligibility for B.Sc. Nursing?", ["programmes"])
        self.assertIn("Nursing", ctx)
        self.assertNotIn("School of Yoga Sciences brochure", ctx)


if __name__ == "__main__":
    unittest.main()
