"""Routing tests for classify_domain(). No LLM, no network.

    python -m unittest tests.test_classify_domain
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from qa_engine import classify_domain, domain_hits, load_qa_data, _resolve_domains, DOMAINS


def _all_questions():
    data = load_qa_data()
    return [
        (cat["domain"], qa["question"])
        for cat in data.get("categories", [])
        for qa in cat.get("qa_pairs", [])
        if qa.get("question")
    ]


class TestRouting(unittest.TestCase):
    def test_every_qa_question_routes_to_its_own_domain(self):
        for domain, question in _all_questions():
            self.assertEqual(
                classify_domain(question), domain,
                f"{question!r} routed to {classify_domain(question)}, expected {domain}")

    def test_short_course_questions_reach_a_domain(self):
        # Two-words-or-fewer must NOT short-circuit to general.
        self.assertEqual(classify_domain("MBA fees"), "fees")
        self.assertEqual(classify_domain("BCA eligibility"), "programmes")

    def test_fees_checked_before_programmes(self):
        self.assertEqual(classify_domain("What are the fees for B.Tech CSE?"), "fees")
        self.assertEqual(classify_domain("How much is the MBA?"), "fees")

    def test_greeting_prefix_does_not_hide_a_real_question(self):
        self.assertEqual(classify_domain("Hi, what are the BCA fees?"), "fees")

    def test_whole_message_greeting_is_general(self):
        for g in ("Hi", "hello there", "Thanks!", "good morning"):
            self.assertEqual(classify_domain(g), "general")

    def test_two_domains(self):
        self.assertEqual(domain_hits("MBA fees and placements"), ["fees", "placements"])

    def test_followup_reuses_last_domain(self):
        hist = [{"role": "user", "content": "What are the fees for B.Tech CSE?", "domain": "fees"}]
        self.assertEqual(classify_domain("what about MCA?", hist), "fees")
        self.assertEqual(_resolve_domains("what about MCA?", hist, None), ("fees", ["fees"]))

    def test_no_decline_outcomes(self):
        # Every question now reaches the model; there is no 'medical' or
        # 'out_of_scope' route any more (item 2).
        for q in ("I have fever, what medicine should I take?",
                  "Is Graphic Era better than SRHU?",
                  "My son has 72% in PCB, what can he apply for?"):
            self.assertIn(classify_domain(q), DOMAINS + ("general",), q)

    def test_programme_words_still_route_to_programmes(self):
        self.assertEqual(classify_domain("Is MBBS available?"), "programmes")
        self.assertEqual(classify_domain("How many nursing seats are there?"), "programmes")


if __name__ == "__main__":
    unittest.main()
