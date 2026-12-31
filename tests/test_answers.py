"""End-to-end answer tests with a fake model (fixed JSON). No LLM, no network.

Covers the item-8 table, the code scrubbing of model-written amounts, general
scope, and that the engine no longer declines.

    python -m unittest tests.test_answers
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import qa_engine as qe


def fake(model_obj):
    """An `ask` that ignores the prompt and returns fixed JSON."""
    payload = json.dumps(model_obj)
    return lambda instructions, messages: payload


def answer(question, model_obj, history=None, domain_hint=None):
    return qe.find_best_answer(question, history, domain_hint, ask=fake(model_obj))["answer"]


SRHU = {"scope": "srhu", "intro": "Here you go.", "sections": [],
        "fee_ids": [], "scholarship_ids": [], "fee_filter": None, "tip": "Confirm with admissions."}


def with_fee_ids(ids):
    return {**SRHU, "fee_ids": ids}


class TestFeeAnswers(unittest.TestCase):
    def test_btech_cse(self):
        a = answer("What are the fees for B.Tech CSE?", SRHU)  # ids forced by alias
        for v in ("1,10,000", "per semester", "1,65,640", "9,35,640"):
            self.assertIn(v, a)

    def test_btech_hons_cse(self):
        a = answer("What are the fees for B.Tech Hons CSE?", SRHU)
        for v in ("1,40,000", "1,95,640", "11,75,640"):
            self.assertIn(v, a)

    def test_bca(self):
        a = answer("What is the BCA fee?", SRHU)
        for v in ("45,000", "1,00,640", "3,25,640"):
            self.assertIn(v, a)

    def test_mba_total(self):
        a = answer("What does an MBA cost in total?", SRHU)
        self.assertIn("1,82,500", a)
        self.assertNotIn("First semester", a)
        self.assertNotIn("Full course", a)

    def test_bpharm(self):
        a = answer("What is the BPT... I mean B.Pharm fee?", with_fee_ids(["bpharm"]))
        for v in ("76,500", "1,32,740", "6,68,240"):
            self.assertIn(v, a)

    def test_mha(self):
        a = answer("What is the MHA fee?", SRHU)
        for v in ("62,500", "1,30,140", "3,17,640"):
            self.assertIn(v, a)

    def test_hold_rows_show_no_number(self):
        for q, pid in (("What is the B.Sc. Nursing fee?", "bsc-nursing"),
                       ("What is the BPT fee?", "bpt"),
                       ("What is the B.MLS fee?", "bmls"),
                       ("How much is the hostel?", "hostel"),
                       ("What is the M.Lib.I.Sc. fee?", "mlib")):
            a = answer(q, with_fee_ids([pid]))
            self.assertNotIn("₹", a, q)
            self.assertIn("9720444666", a, q)

    def test_not_published(self):
        for q, pid in (("What is the MBBS fee?", "mbbs"), ("What is the Pharm.D fee?", "pharmd")):
            a = answer(q, with_fee_ids([pid]))
            self.assertIn("does not publish", a, q)
            self.assertIn("9720444666", a, q)


class TestCourseLinks(unittest.TestCase):
    def test_mbbs_answer_gets_official_course_link_from_context(self):
        url = qe.MBBS_COURSE_URL
        text, _ = qe.build_answer(
            SRHU,
            f"Programme: MBBS\n[link: {url}]",
            "Tell me about the MBBS course",
            ["programmes"],
        )
        self.assertIn(f"[View course]({url})", text)

    def test_mbbs_link_is_not_added_when_not_in_context(self):
        text, _ = qe.build_answer(
            SRHU, "Programme: MBBS", "Tell me about the MBBS course", ["programmes"]
        )
        self.assertNotIn("[View course](", text)

    def test_btech_specializations_keep_the_existing_answer_interface(self):
        answer_data = {
            **SRHU,
            "intro": (
                "SRHU offers B.Tech CSE and ECE specialisations. "
                "You can view the programmes on the School of Science & Technology page."
            ),
        }
        school_url = "https://srhu.edu.in/school-of-science-technology/"
        text, _ = qe.build_answer(
            answer_data,
            f"B.Tech CSE and ECE specialisations. {school_url}",
            "Which B.Tech specialisations do you offer?",
            ["programmes"],
        )
        self.assertIn("B.Tech CSE and ECE specialisations", text)
        self.assertIn("You can view the programmes", text)
        self.assertNotIn("[View course](", text)

    def test_btech_existing_course_link_is_not_duplicated(self):
        course_url = "https://srhu.edu.in/b-tech-in-electronics-and-communication-engineering-ece/"
        answer_data = {
            **SRHU,
            "intro": "SRHU offers B.Tech ECE VLSI Design specialisation.",
            "sections": [{
                "title": "B.Tech ECE",
                "facts": [],
                "link_label": "View course",
                "link_url": course_url,
            }],
        }
        text, _ = qe.build_answer(
            answer_data,
            f"B.Tech ECE VLSI Design specialisation {course_url}",
            "Which B.Tech specialisation do you offer?",
            ["programmes"],
        )
        self.assertEqual(text.count("[View course]("), 1)
        self.assertIn(f"[View course]({course_url})", text)

    def test_btech_specializations_include_missing_ece_vlsi(self):
        context = (
            "B.Tech. CSE specialisations include Artificial Intelligence & Machine Learning "
            "and Cyber Security. B.Tech. Electronics & Communication Engineering (ECE). "
            "Specialisation: VLSI Design. "
            f"[link: {qe.BTECH_ECE_URL}]"
        )
        text, _ = qe.build_answer(
            {
                **SRHU,
                "intro": "SRHU offers these B.Tech. CSE specialisations.",
                "sections": [{
                    "title": "B.Tech. CSE",
                    "facts": [{
                        "label": "Specialisations",
                        "value": "Artificial Intelligence & Machine Learning; Cyber Security",
                    }],
                }],
            },
            context,
            "Which B.Tech specialisations do you offer?",
            ["programmes"],
        )
        self.assertIn("B.Tech. CSE", text)
        self.assertIn("B.Tech. ECE", text)
        self.assertIn("VLSI Design", text)
        self.assertEqual(text.count("[View course]("), 1)
        self.assertIn(f"[View course]({qe.BTECH_ECE_URL})", text)

    def test_btech_answer_with_ece_vlsi_does_not_add_a_floating_button(self):
        context = (
            "B.Tech. CSE specialisations include Artificial Intelligence & Machine Learning. "
            "B.Tech. Electronics & Communication Engineering (ECE), VLSI Design. "
            f"[link: {qe.BTECH_ECE_URL}]"
        )
        text, _ = qe.build_answer(
            {
                **SRHU,
                "intro": (
                    "B.Tech. CSE offers Artificial Intelligence & Machine Learning. "
                    "B.Tech. ECE offers VLSI Design."
                ),
            },
            context,
            "Which B.Tech specialisations do you offer?",
            ["programmes"],
        )
        self.assertIn("B.Tech. CSE", text)
        self.assertIn("B.Tech. ECE", text)
        self.assertIn("VLSI Design", text)
        self.assertNotIn("[View course](", text)

    def test_btech_specializations_keep_the_structured_layout(self):
        cse = (
            "Artificial Intelligence & Machine Learning, Data Science & Machine Learning, "
            "Cyber Security, Generative AI, and Cloud Computing & MLOps"
        )
        context = (
            "B.Tech. specialisations in Computer Science & Engineering and "
            f"Electronics & Communication Engineering. CSE: {cse}. ECE: VLSI Design. "
            f"{qe.BTECH_ECE_URL} https://srhu.edu.in/school-of-science-technology/ "
            + " ".join(url for _, _, url in qe.BTECH_SPECIALIZATION_LINKS)
        )
        text, _ = qe.build_answer(
            {
                **SRHU,
                "intro": (
                    "SRHU offers B.Tech. specialisations in Computer Science & Engineering "
                    "and Electronics & Communication Engineering."
                ),
                "sections": [{
                    "title": "B.Tech. specialisations",
                    "facts": [
                        {"label": "CSE", "value": cse},
                        {"label": "ECE", "value": "VLSI Design"},
                    ],
                    "link_label": "View course",
                    "link_url": qe.BTECH_ECE_URL,
                }],
                "tip": (
                    "Explore the programmes on the SRHU School of Science & Technology website."
                ),
            },
            context,
            "Which B.Tech specialisations do you offer?",
            ["programmes"],
        )
        self.assertIn("**B.Tech. specialisations**", text)
        self.assertIn("**Artificial Intelligence & Machine Learning**", text)
        self.assertIn("**Data Science & Machine Learning**", text)
        self.assertIn("**Cyber Security**", text)
        self.assertIn("**Generative AI**", text)
        self.assertIn("**Cloud Computing & MLOps**", text)
        self.assertIn("**VLSI Design**", text)
        self.assertEqual(text.count("[View course]("), len(qe.BTECH_SPECIALIZATION_LINKS))
        for _, _, url in qe.BTECH_SPECIALIZATION_LINKS:
            self.assertIn(f"[View course]({url})", text)
        self.assertIn("Explore the programmes on the SRHU School of Science & Technology website.", text)

    def test_pcb_options_include_a_course_link_for_each_listed_programme(self):
        facts = [
            {"label": "MBBS", "value": "Admission via NEET UG merit"},
            {"label": "B.Sc. Nursing", "value": "Four years; Physics, Chemistry, Biology and English"},
            {"label": "B.Pharm.", "value": "Four years; Physics, Chemistry, Maths or Biology, and English"},
            {"label": "Bachelor of Physiotherapy (BPT)", "value": "10+2 PCB and English"},
            {"label": "B.Sc. Medical Technology", "value": "Laboratory, Radiography and Radiotherapy options; PCB required"},
            {"label": "B.Sc. Biotechnology / Microbiology", "value": "10+2 PCB and English"},
        ]
        context = "Options after 12th with PCB " + " ".join(
            f"{fact['label']} {fact['value']}" for fact in facts
        )
        text = qe._model_section(
            {"title": "Options after 12th with PCB", "facts": facts},
            context,
            "Options after 12th with PCB",
            False,
        )
        self.assertEqual(text.count("[View course]("), len(facts))
        self.assertEqual(text.count("**Options after 12th with PCB**"), 1)
        self.assertNotIn("**MBBS**", text)
        individual_urls = [
            url for _, name, url in qe.COURSE_LINKS
            if name not in ("B.Sc. Biotechnology", "B.Sc. Microbiology")
        ]
        for url in individual_urls:
            self.assertIn(f"[View course]({url})", text)
        self.assertIn(f"[View course]({qe.BIOSCIENCES_COURSES_URL})", text)
        self.assertNotIn("[View course](https://srhu.edu.in/b-sc-biotechnology/)", text)
        self.assertNotIn("[View course](https://srhu.edu.in/b-sc-hons-microbiology/)", text)

    def test_bpharm_section_does_not_show_apply_now(self):
        course_url = dict((name, url) for _, name, url in qe.COURSE_LINKS)["B.Pharm."]
        admissions_url = "https://admissions.srhu.edu.in/"
        context = f"B.Pharm. Four years {course_url} {admissions_url}"
        text = qe._model_section(
            {
                "title": "B.Pharm.",
                "facts": [{"label": "B.Pharm.", "value": "Four years"}],
                "link_label": "Apply now",
                "link_url": admissions_url,
            },
            context,
            "Tell me about B.Pharm.",
            False,
        )
        self.assertIn(f"[View course]({course_url})", text)
        self.assertNotIn("[Apply now](", text)


class TestScholarshipAnswers(unittest.TestCase):
    def test_merit_ug_85(self):
        obj = {**SRHU, "scholarship_ids": ["merit-ug-2"]}
        a = answer("What scholarship can I get with 85%?", obj)
        self.assertIn("60% of tuition fee", a)

    def test_yoga_merit_hold(self):
        obj = {**SRHU, "scholarship_ids": ["yoga-merit"]}
        a = answer("What merit scholarship is there for Yoga?", obj)
        self.assertNotIn("%", a)
        self.assertIn("9720444666", a)


class TestScrubbing(unittest.TestCase):
    def test_model_written_rupee_amount_is_removed(self):
        obj = {**SRHU, "intro": "BCA costs rupees 75,000 per semester.", "fee_ids": ["bca"]}
        a = answer("What are the fees for BCA?", obj)
        self.assertNotIn("75,000", a)      # invented amount gone
        self.assertIn("45,000", a)         # correct section shown

    def test_model_written_worded_amount_is_removed(self):
        obj = {**SRHU, "intro": "BCA costs seventy five thousand rupees.", "fee_ids": ["bca"]}
        a = answer("What are the fees for BCA?", obj)
        self.assertNotIn("seventy five thousand", a)
        self.assertIn("45,000", a)

    def test_user_claimed_number_neither_confirmed_nor_denied(self):
        obj = {**SRHU, "intro": "Let me check the nursing fee for you.", "fee_ids": ["bsc-nursing"]}
        a = answer("I heard nursing is 1.6 lakh a semester, right?", obj)
        self.assertNotIn("1,60,000", a)
        self.assertNotIn("₹", a)
        self.assertIn("9720444666", a)

    def test_ungrounded_percentage_removed(self):
        obj = {**SRHU, "intro": "You will get a 73% waiver on everything."}
        a = answer("What scholarship can I get?", obj)
        self.assertNotIn("73%", a)


class TestGeneralAndNoDecline(unittest.TestCase):
    def test_general_scope_has_no_sections(self):
        obj = {"scope": "general", "intro": "Machine learning is a field of AI where systems learn from data.",
               "sections": [{"title": "X", "facts": [{"label": "a", "value": "b"}]}],
               "fee_ids": ["bca"], "tip": "Happy to help with SRHU too."}
        a = answer("What is machine learning?", obj)
        self.assertIn("Machine learning", a)
        self.assertNotIn("45,000", a)   # no fee section for a general answer
        self.assertNotIn("**X**", a)

    def test_formerly_declined_questions_now_answer(self):
        for q in ("My son has 72% in PCB, what can he apply for?",
                  "Is the campus cold in winter?"):
            a = answer(q, SRHU)
            self.assertIn("Here you go.", a)   # the model's answer, not a canned decline

    def test_eligibility_for_a_named_course_comes_from_the_sheet(self):
        a = answer("My daughter has 85% in 12th, is she eligible for B.Sc Nursing?", SRHU)
        self.assertIn("min. 45% PCB", a)
        self.assertIn("Seats: 250", a)

    def test_no_medical_or_out_of_scope_route(self):
        self.assertIn(qe.classify_domain("I have fever, what medicine should I take?"),
                      qe.DOMAINS + ("general",))
        self.assertIn(qe.classify_domain("Is Graphic Era better than SRHU?"),
                      qe.DOMAINS + ("general",))


class TestLimits(unittest.TestCase):
    def test_session_limit(self):
        ok, _ = qe.check_limits("hi", 40)
        self.assertFalse(ok)
        ok, _ = qe.check_limits("hi", 0)
        self.assertTrue(ok)

    def test_length_limit(self):
        ok, _ = qe.check_limits("x" * 501, 0)
        self.assertFalse(ok)


class TestResultCarriesDomainAndFeeIds(unittest.TestCase):
    def test_fee_question_returns_fee_ids_and_domain(self):
        r = qe.find_best_answer("What are the fees for BCA?", ask=fake(SRHU))
        self.assertEqual(r["domain"], "fees")
        self.assertIn("bca", r["fee_ids"])


if __name__ == "__main__":
    unittest.main()
