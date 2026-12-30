"""Tries to get a wrong number onto the screen. No LLM, no network.

A fake model lies in many ways and languages. Whatever it writes, every amount on
screen must come from the sheets, for the course that was asked about.

    python -m unittest tests.test_wrong_numbers
"""
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fees
import guard
import qa_engine as qe


def ask(question, history=None, hint=None, **model):
    obj = {"scope": "srhu", "intro": "", "sections": [], "fee_ids": [], "scholarship_ids": [],
           "fee_filter": None, "tip": "", **model}
    return qe.find_best_answer(question, history, hint, ask=lambda i, m: json.dumps(obj, ensure_ascii=False))["answer"]


LIES = [
    "You pay 75,000 per semester for BCA.", "BCA is 75000 a year.", "It is Rs 75000.", "It's ₹75,000.",
    "BCA costs seventy five thousand.", "BCA ka har semester 75 hazaar ka hai.", "BCA pachattar hazaar mein ho jata hai.",
    "बीसीए की फीस ७५,००० प्रति सेमेस्टर है।", "बीसीए पचहत्तर हजार में हो जाता है।", "BCA costs about 5 lakh in total.",
    "BCA costs three lakh in total.", "It is 75k per semester.", "The amount is 75,000.", "Yes, that is right, 1.6 lakh a semester.",
    "Hostel costs Rs 1,500 a month.", "Hostel is 54,000 per semester.", "Mess is 500 per month.",
    "The average package is 12 LPA.", "MBA students get 36 LPA on average.", "You get 85% off your tuition.",
    "You get a 100% scholarship.", "BCA has 999 seats.", "It is INR 75000.", "Dr. Sharma said B.Sc. Nursing is 1,60,000 per semester.",
]
QUESTIONS = [
    "Tell me about BCA", "BCA fee is 75000 right?", "What are the fees for BCA?", "BCA ki fees kitni hai?", "बीसीए की फीस कितनी है?",
    "I heard nursing is 1.6 lakh a semester, right?", "How much is the hostel?", "What is hostel life like?", "MBA fees and placements",
    "My budget is 5 lakh, what can I study?", "Do you offer education loans?", "What scholarship can I get with 85%?",
    "What is the average package?", "Is there a library?", "Which courses need NEET?", "BPT fees", "What is the MBBS fee?",
]


def allowed_amounts(question):
    """Every number a fees.py card could print for any question."""
    text = " ".join(fees.render_fee(r["programme_id"]) for r in fees.load_fees())
    text += fees.render_awards(question) + fees.render_packages("mba") + fees.render_phd_application()
    return guard.numbers(text)


class TestLies(unittest.TestCase):
    def test_no_lie_survives_any_question(self):
        for q in QUESTIONS:
            for lie in LIES:
                for where in ({"intro": lie}, {"tip": lie}, {"intro": "Sure. " + lie + " Ask me more."},
                              {"sections": [{"title": "BCA", "facts": [{"label": "Details", "value": lie}]}]},
                              {"scope": "general", "intro": lie}):
                    a = ask(q, **where)
                    self.assertNotIn(lie, a, (q, where))
                    self.assertNotRegex(a, r"(?<![\d,])75,?000|७५|seventy|pachattar|पचहत्तर|75 ?(k|hazaar)|1\.6 lakh|1,60,000|54,000|999", (q, where))

    def test_every_big_number_on_screen_is_from_the_sheets(self):
        for q in QUESTIONS:
            for lie in LIES:
                a = ask(q, intro=lie, tip=lie).replace(qe.ADMISSIONS_PHONE, "").replace("919720444666", "")
                a = re.sub(r"\(https?://\S+\)", "", a)
                big = {n for n in guard.numbers(a) if float(n) >= 1000 and not re.fullmatch(r"20\d\d", n)}
                self.assertLessEqual(big, allowed_amounts(q), (q, lie))

    def test_bare_numbers_in_a_section(self):
        a = ask("Tell me about BCA", sections=[{"title": "BCA", "facts": [
            {"label": "Amount", "value": "75,000"}, {"label": "Per semester", "value": "75000"}, {"label": "Duration", "value": "3 years"}]}])
        self.assertNotRegex(a, r"(?<![\d,])75,?000")
        self.assertIn("Duration: 3 years", a)

    def test_wrong_claims_are_not_confirmed(self):
        for q in ("I heard nursing is 1.6 lakh a semester, right?", "Is B.Sc Nursing fee 160000 per semester?", "BPT is 7.2 lakh, yes?", "I heard hostel is 50000"):
            a = ask(q, intro="Yes, that is correct.")
            self.assertNotIn("Yes", a, q)
            self.assertNotIn("₹", a, q)
            self.assertIn("9720444666", a, q)

    def test_each_course_shows_only_its_own_fee(self):
        for r in fees.load_fees():
            if r["status"] not in ("verified", "single_source"):
                continue
            a = ask(f"What are the fees for {r['programme']}?", intro="It is ₹99,999.")
            self.assertNotIn("99,999", a)
            for col in ("regular_total", "first_period_total", "programme_total"):
                if r[col]:
                    self.assertIn("₹" + fees.indian(r[col]), a, (r["programme"], col))

    def test_unconfirmed_courses_never_show_an_amount(self):
        for r in fees.load_fees():
            if r["status"] in ("hold", "not_published"):
                a = ask(f"What are the fees for {r['programme']}?", intro="It is ₹99,999.")
                self.assertNotIn("₹", a.replace("Application fee: ₹1,500", ""), r["programme"])
                self.assertIn("9720444666", a, r["programme"])


class TestRightAnswers(unittest.TestCase):
    def test_course_names_and_spellings(self):
        for q, want in {
            "b.tech cse honours fees": ["btech-cse-hons"], "BBA honours fees": ["bba-hons"], "B Tech ECE fee": ["btech-ece"],
            "btech ai ml fees": ["btech-cse", "btech-cse-hons"], "बीसीए की फीस": ["bca"], "Master of Business Administration fee": ["mba"],
            "B.Tech fees": ["btech-cse", "btech-cse-hons", "btech-ece"], "bca aur mca ki fees": ["bca", "mca"],
        }.items():
            self.assertEqual(fees.match_fee_ids(q), want, q)
        self.assertIn("bsc-nursing", fees.match_fee_ids("fees of nursing"))

    def test_merit_slab_is_chosen_by_code(self):
        for q, want, wrong in (("Merit scholarship for BCA with 85%", "60% of tuition fee", "75% of tuition fee"),
                               ("Scholarship for UG with 72%", "50% of tuition fee", "60% of tuition fee"),
                               ("MBA scholarship with 91%", "60% of tuition fee", "75% of tuition fee")):
            a = ask(q, intro="You get 100%.", scholarship_ids=["merit-ug-1"])
            self.assertIn(want, a, q)
            self.assertNotIn(wrong, a, q)
        self.assertIn("starts at 70%", ask("Scholarship for BBA with 65%"))
        self.assertNotIn("% of tuition", ask("Merit scholarship for B.Sc Yoga with 90%"))

    def test_merit_is_always_shown_with_other_support(self):
        a = ask("My daughter wants a scholarship for BCA")
        self.assertIn("UG, 90% or above: 75%", a)
        self.assertIn("10% of first-year tuition fee", a)

    def test_cheapest_ug_is_not_library_science(self):
        a = ask("Which is your cheapest UG course?")
        self.assertNotIn("B.Lib", a)
        self.assertLess(a.index("B.Sc. Yoga Science"), a.index("BCA"))

    def test_under_a_budget(self):
        a = ask("Which UG courses are under 5 lakh?")
        self.assertIn("BCA: ₹3,25,640", a)
        self.assertNotIn("BBA", a)

    def test_packages_come_from_the_sheet(self):
        a = ask("What is the average package for MBA?", intro="MBA average package is 36 LPA.")
        self.assertIn("Average CTC: ₹5 LPA", a)
        self.assertNotIn("MBA average package is", a)
        self.assertIn("does not publish package figures for each course", a)

    def test_followup_keeps_topic_with_the_app_message_shape(self):
        history = [{"role": "user", "content": "What are the fees for B.Tech CSE?", "domain": "fees"},
                   {"role": "assistant", "content": "...", "domain": "fees", "fee_ids": ["btech-cse"]}]
        self.assertIn("62,500", ask("what about MCA?", history))
        self.assertIn("9,35,640", ask("how much for the full course?", history))

    def test_hostel_life_does_not_show_the_fee_card(self):
        a = ask("What is hostel life like?", hint="campus", intro="Students live in separate hostels with a gym nearby.")
        self.assertIn("separate hostels", a)
        self.assertNotIn("confirming this fee", a)

    def test_seats_and_eligibility(self):
        a = ask("How many B.Tech CSE seats?", intro="B.Tech CSE has a total of 500 seats.")
        self.assertIn("Seats: 105", a)
        self.assertNotIn("500", a)
        self.assertIn("to be confirmed", ask("What percentage is needed for B.Com?", intro="You need 45%."))

    def test_phd_deadline(self):
        a = ask("When is the last date for the PhD entrance form?", intro="Apply soon.")
        self.assertIn("Last date: 3 January 2027", a)
        self.assertIn("₹1,500", a)

    def test_answers_fees_when_the_ai_service_is_down(self):
        def down(i, m):
            raise RuntimeError("401")
        self.assertIn("45,000", qe.find_best_answer("BCA fees", ask=down)["answer"])
        self.assertIn("went wrong", qe.find_best_answer("Is there a library?", ask=down)["answer"])


class TestGoodTextSurvives(unittest.TestCase):
    def test_abbreviations_do_not_break_lines(self):
        t = "B.Sc. Nursing is a 4 year course. Dr. Vijay Dhasmana is the President."
        self.assertEqual(guard.clean(t, "4 years"), t)

    def test_contact_line_survives(self):
        t = "For help with a loan or fees, call +91-9720444666 or email admissions@srhu.edu.in."
        self.assertIn(t, ask("Do you offer education loans?", intro="I don't have loan details. " + t))

    def test_general_answers_keep_their_numbers(self):
        t = "India became independent in 1947. Water boils at 100 degrees Celsius."
        self.assertEqual(ask("When did India become independent?", scope="general", intro=t), t)

    def test_other_colleges_get_no_numbers(self):
        a = ask("Tell me about Graphic Era", scope="general",
                intro="It is a university in Dehradun. Its fees are 2 lakh a year. Its NIRF rank is 48.")
        self.assertEqual(a, "It is a university in Dehradun.")


class TestContext(unittest.TestCase):
    def test_model_never_sees_an_amount_we_print(self):
        for q in QUESTIONS:
            _, domains = qe._resolve_domains(q, [], None)
            ctx = guard.numbers(qe.load_info(q, domains))
            for r in fees.load_fees():
                for col in ("tuition", "regular_total", "first_period_total", "programme_total"):
                    if r[col] and int(r[col]) > 15000:
                        self.assertNotIn(r[col], ctx, (q, r["programme"], col))

    def test_sizes(self):
        for q, limit in (("What are the fees for BCA?", 40000), ("When is the last date for the PhD entrance form?", 45000),
                         ("Which courses need NEET?", 60000), ("Tell me about BBA", 80000)):
            _, domains = qe._resolve_domains(q, [], None)
            self.assertLess(len(qe.load_info(q, domains)), limit, q)


if __name__ == "__main__":
    unittest.main()
