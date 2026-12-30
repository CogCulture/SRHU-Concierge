"""Knowledge-loading and answer-check tests. No LLM, no network.

    python -m unittest tests.test_knowledge
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import qa_engine as qe


class TestLoadInfo(unittest.TestCase):
    def test_blocked_nursing_numbers_absent_from_every_domain(self):
        # 1,60,000 and 1,10,000 are unique to nursing tuition (a conflict) and
        # must never appear in any loaded context.
        for domain in qe.DOMAINS:
            ctx = qe.load_info([domain], "")
            flat = ctx.replace(",", "")
            self.assertNotIn("160000", flat, f"nursing tuition leaked into {domain}")
            self.assertNotIn("110000", flat, f"nursing tuition leaked into {domain}")

    def test_disputed_scholarship_values_blanked(self):
        for domain in qe.DOMAINS:
            ctx = qe.load_info([domain], "")
            self.assertNotIn("Disputed across sources", ctx)
            self.assertIn(qe.TBC, ctx)  # conflict rows render as the TBC phrase

    def test_mbbs_seats_present(self):
        ctx = qe.load_info(["programmes"], "How many MBBS seats are there?")
        self.assertIn("250", ctx)

    def test_mha_total_in_fees_context(self):
        ctx = qe.load_info(["fees"], "")
        self.assertIn("3,17,640", ctx)


class TestAnswerChecks(unittest.TestCase):
    CONTEXT = "B.Tech CSE tuition is 1,05,000 per semester. Average CTC 5 LPA. Merit waiver 50%. See https://srhu.edu.in/admission/ to apply."

    def test_invented_link_is_dropped(self):
        data = {"intro": "Apply here.", "sections": [],
                "link_label": "Apply now", "link_url": "https://evil.example.com/fake"}
        out = qe._layout(data, self.CONTEXT)
        self.assertNotIn("evil.example.com", out)
        self.assertNotIn("](http", out)  # no markdown link survived

    def test_real_link_is_kept(self):
        data = {"intro": "Apply here.", "sections": [],
                "link_label": "Apply now", "link_url": "https://srhu.edu.in/admission/"}
        out = qe._layout(data, self.CONTEXT)
        self.assertIn("https://srhu.edu.in/admission/", out)

    def test_grounded_amount_passes(self):
        self.assertTrue(qe.amounts_grounded("The tuition is 1,05,000 per semester.", self.CONTEXT))
        self.assertTrue(qe.amounts_grounded("Average package is 5 LPA.", self.CONTEXT))
        self.assertTrue(qe.amounts_grounded("Merit waiver up to 50%.", self.CONTEXT))

    def test_invented_amount_fails(self):
        self.assertFalse(qe.amounts_grounded("The tuition is 9,99,999 per year.", self.CONTEXT))
        self.assertFalse(qe.amounts_grounded("Highest package 99 LPA.", self.CONTEXT))
        self.assertFalse(qe.amounts_grounded("You get a 73% waiver.", self.CONTEXT))


if __name__ == "__main__":
    unittest.main()
