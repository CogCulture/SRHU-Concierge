"""How answers are laid out in the chat bubble.

    python -m unittest tests.test_chat_format
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fees
import qa_engine as qe
from chat_format import answer_html, question_html


class TestLayout(unittest.TestCase):
    def test_points_have_a_bold_label_and_their_own_block(self):
        h = answer_html("**Options**\n\nB.Sc. Nursing: Physics, Chemistry, Biology and English, at least 45% in PCB\n"
                        "B.Pharm.: Physics, Chemistry, Maths or Biology and English, at least 50%")
        self.assertEqual(h.count('class="srhu-pt '), 2)
        self.assertIn('<span class="srhu-pt-label">B.Sc. Nursing</span>', h)

    def test_fee_amount_stands_alone_with_its_detail_below(self):
        h = answer_html(fees.render_fee("bca"))
        self.assertIn('<span class="srhu-pt-value">₹45,000 per semester</span>', h)
        self.assertIn('<span class="srhu-pt-extra">Tuition ₹40,000 plus examination ₹5,000</span>', h)

    def test_nothing_is_lost(self):
        for row in fees.load_fees():
            text = fees.render_fee(row["programme_id"])
            for amount in __import__("re").findall(r"₹[\d,]+", text):
                self.assertIn(amount, answer_html(text), row["programme_id"])

    def test_headings_keep_their_case_and_lose_emoji(self):
        self.assertIn('<p class="srhu-sec-head">B.Sc. Nursing</p>', answer_html("**🎓 B.Sc. Nursing**"))

    def test_a_sentence_with_a_colon_is_not_a_point(self):
        self.assertNotIn("srhu-pt", answer_html("Two things to check: his age and his English marks."))

    def test_buttons_share_a_row_and_source_is_a_note(self):
        h = answer_html(fees.render_fee("bca"))
        self.assertEqual(h.count('class="srhu-btns"'), 1)
        self.assertIn('<p class="srhu-note">Listed on srhu.edu.in', h)

    def test_the_same_button_is_shown_once(self):
        h = answer_html(fees.render_fees(["bpt", "bpharm"]))
        self.assertLessEqual(h.count("Call admissions"), 1)

    def test_contact_sentence_is_not_a_point(self):
        h = answer_html("**X**\n\nPlease check with SRHU admissions: +91-9720444666 or admissions@srhu.edu.in.")
        self.assertNotIn("srhu-pt", h)
        self.assertIn('href="tel:+919720444666"', h)
        self.assertIn('href="mailto:admissions@srhu.edu.in"', h)

    def test_html_is_escaped(self):
        for f in (answer_html, question_html):
            self.assertNotIn("<script", f("<script>alert(1)</script>"))
        self.assertNotIn("javascript:", answer_html("[Click](javascript:alert(1))").replace("[Click](javascript:alert(1))", ""))


class TestOnHoldNote(unittest.TestCase):
    def test_names_only_the_courses_in_the_answer(self):
        note = fees.marks_on_hold_note
        self.assertEqual(note("BPT: at least 50%"), "")
        self.assertIn("BBA.", note("You could try BBA"))
        n = note("B.Sc. Biotechnology / Microbiology: 10+2 PCB")
        self.assertTrue(n.endswith("B.Sc. Biotechnology, B.Sc. Microbiology."), n)
        self.assertNotIn("M.Sc.", n)


class TestPhdDate(unittest.TestCase):
    def test_last_date_is_shown_once(self):
        model = {"scope": "srhu", "intro": "The PhD window closes on 3 January 2027.",
                 "sections": [{"title": "PhD application", "facts": [{"label": "Apply", "value": "17 November 2026 - 03 January 2027"}]}]}
        ask = lambda i, m: json.dumps(model)
        a = qe.find_best_answer("When is the last date to apply for PhD?", ask=ask)["answer"]
        self.assertIn("Last date: 3 January 2027", a)
        self.assertNotIn("03 January", a)


class TestSuggestions(unittest.TestCase):
    def labels(self, q):
        return [p["label"] for p in qe.find_best_answer(q, ask=lambda i, m: "{}")["followups"]]

    def test_suggestions_name_the_course(self):
        self.assertEqual(self.labels("What are the fees for BCA?")[0], "What is the eligibility for BCA?")
        self.assertEqual(self.labels("Tell me about MBA")[0], "What are the fees for MBA?")

    def test_no_suggestion_says_this_course(self):
        for q in ("What is machine learning?", "Is Graphic Era better than SRHU?", "Which courses need NEET?"):
            self.assertFalse(any("this course" in x for x in self.labels(q)), q)


if __name__ == "__main__":
    unittest.main()
