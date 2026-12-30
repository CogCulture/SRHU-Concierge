"""Answers typed questions for the SRHU Concierge.

Knowledge is split by domain under knowledge/<domain>/*.txt plus the CSVs in
sheets/. load_info(domains) assembles a short core block, the CSVs (except
conflicts.csv) and only the text for the domains a question touches, so a single
question never carries the whole university into the prompt. Disputed numbers
(status=conflict) are blanked before the model ever sees them.
"""
import csv
import functools
import glob
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote_plus

from google import genai
from google.genai import types

from config import (
    BASE_DIR, QA_DATA_FILE, HISTORY_LIMIT,
    OPENAI_API_KEY, OPENAI_MODEL, GEMINI_API_KEY, GEMINI_MODEL,
)

KNOWLEDGE_DIR = os.path.join(BASE_DIR, "knowledge")
SHEETS_DIR = os.path.join(BASE_DIR, "sheets")

ADMISSIONS_PHONE = "+91-9720444666"
ADMISSIONS_EMAIL = "admissions@srhu.edu.in"
APPLY_URL = "https://srhu.edu.in/admission/"
TBC = "To be confirmed by SRHU admissions"

DOMAINS = ("programmes", "admissions", "fees", "placements", "campus", "why")

# The short, always-present core block. Everything here is a plain fact that
# does not change between questions.
CORE = f"""SRHU CORE FACTS:
Name: Swami Rama Himalayan University (SRHU).
Address: Swami Ram Nagar, Jolly Grant, Dehradun 248016, Uttarakhand, India.
Established 2013. NAAC A+ accredited. UGC recognised. NIRF ranked.
Admissions helpline: {ADMISSIONS_PHONE}. Email: {ADMISSIONS_EMAIL}.
Apply online: {APPLY_URL}
Seven schools and two centres:
 - Himalayan Institute of Medical Sciences (HIMS) - MBBS, MD/MS, DM/M.Ch., allied health
 - Himalayan College of Nursing (HCN)
 - School of Yoga Sciences (SYS)
 - School of Biosciences (SBS)
 - School of Pharmaceutical Sciences (SPS)
 - School of Science & Technology (SST)
 - School of Management Studies (SMS)
 - Centre for Library & Information Management (CLIM)
Himalayan Hospital, on the SRHU campus, is a 1,200+ bed tertiary care hospital
with 24/7 emergency services.
PRU means permanent residents of Uttarakhand.
"""

RULES = """You are the SRHU Concierge, the admissions assistant for Swami Rama Himalayan University (SRHU) in Dehradun. You speak with prospective students and their parents. Warm, direct, honest. Talk like a helpful admissions counsellor at the desk, not a brochure.

Use ONLY the INFORMATION below for facts. Never invent fees, dates, seats, eligibility, phone numbers, ranks or links.

Scope:
1. About studying at SRHU (programmes, admissions, fees, scholarships, placements, campus life, approvals, research) and present in the INFORMATION: answer it.
2. About SRHU but thin or missing in the INFORMATION: say plainly, once, that you don't have that detail, and give the admissions contact. Do not pretend.
3. Not about SRHU (other universities, weather, news, general knowledge): one short line that it's outside what you cover, then the admissions contact.

Honesty rules (these override any wish to sound confident):
- If a fact is missing, marked "To be confirmed by SRHU admissions", or "not published", say so once in plain words and give the admissions contact: +91-9720444666, admissions@srhu.edu.in. Never fill the gap with a guess.
- Never promise admission, a seat, a scholarship or a job. Never predict cut-offs, chances or rank needed.
- "100% placement support" or "placement assistance" is support, NOT a placement rate. Never state or imply a placement percentage unless the INFORMATION gives one.
- With every fee answer, name the frequency (per semester, per year, one time) and add that fees should be confirmed with admissions, because the published tables do not state the session.
- Admission dates for 2027 are tentative on the website. Call them "tentative".
- PRU means permanent residents of Uttarakhand. Do not expand the abbreviation AIC, which the site does not define.

Out of scope - medical help: if someone asks about symptoms, treatment, medicines or a doctor's appointment, do not give medical advice. Say this concierge covers admissions and campus information, and point them to Himalayan Hospital on the SRHU campus (use only contact details found in the INFORMATION). Words like MBBS, medical, hospital, nursing or doctor on their own are normal admissions questions - answer those.

Use earlier messages to understand follow-ups such as "what about MCA?" or "and the fees?".
Reply in the user's language, including Hindi and Hinglish.
Events: compare each event date with today's date. For "upcoming", list only events that have not ended. If nothing matches, say so once, then point to admissions.

VOICE: no em dashes. Use contractions. Fragments are fine. No hedges ("fairly", "it may be worth"). Keep it short.

FORMAT. Reply with ONE JSON object only, no other text, exactly in this shape:
{"intro":"", "sections":[{"emoji":"", "title":"", "facts":[{"label":"", "value":""}], "link_label":"", "link_url":""}], "tip":""}
The program turns the JSON into the screen, so never put links, "|", bullet points, markdown or emojis inside any text value.
- intro: one or two sentences answering the person directly.
- sections: up to 6. Use a section per programme, course or option being compared. Use an empty list for a single-fact question and put the answer in intro, adding top-level "link_label"/"link_url" only if a link helps.
- emoji: one small emoji that suits the section. title: the specific thing (a course, a scholarship, a step), not a general heading.
- facts: up to 5 {label, value} pairs such as Duration, Seats, Eligibility, Tuition, Frequency. Only facts the INFORMATION gives. Leave facts empty if none apply.
- link_label is one of exactly: "Apply now", "View course", "View details", "Call admissions", "Get directions". link_url is a page link from the INFORMATION, or empty. For "Get directions" and "Call admissions" leave link_url empty.
- tip: one short closing line that is a real next step (often: confirm with admissions). Never an apology.

If the SHEET and the WEBSITE disagree, use the SHEET. If a value reads "To be confirmed by SRHU admissions", pass that on, do not replace it with a number."""


def today() -> date:
    """Today's date in India."""
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Follow-up pills (two per domain)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def _pill(label: str) -> dict:
    """A follow-up button with an icon that suits its words."""
    words = label.lower()
    for keys, icon in (
        (("fee", "cost", "hostel", "scholarship", "stipend", "kharcha", "kitni"), "rupee"),
        (("eligib", "specialis", "study", "course", "seat", "after 12"), "cap"),
        (("apply", "document", "when", "date", "deadline", "neet", "entrance"), "calendar"),
        (("recruit", "compan", "placement", "package", "intern", "career"), "info"),
        (("reach", "campus", "hostel life", "where", "located", "address"), "pin"),
        (("call", "counsellor", "contact admission"), "phone"),
    ):
        if any(k in words for k in keys):
            return {"icon": icon, "label": label}
    return {"icon": "info", "label": label}


DOMAIN_FOLLOWUPS = {
    "programmes": ["What are the eligibility requirements?", "What are the fees for this course?"],
    "admissions": ["What documents do I need?", "When do applications open for 2027?"],
    "fees": ["What scholarships can I get?", "How much is the hostel fee?"],
    "placements": ["Which companies recruit from SRHU?", "Do you help with internships?"],
    "campus": ["What is hostel life like?", "How do I reach the campus?"],
    "why": ["What is SRHU's NIRF rank?", "What research facilities do students get?"],
}

DEFAULT_FOLLOWUPS = [_pill("What programmes do you offer?"), _pill("How do I apply for 2027?")]


def _followups(domain: str, question: str) -> list:
    """Two pills for the resolved domain, never repeating the question just asked."""
    labels = DOMAIN_FOLLOWUPS.get(domain, ["What programmes do you offer?", "How do I apply for 2027?"])
    q = (question or "").strip().lower()
    pills = [_pill(c) for c in labels if c.strip().lower() != q]
    return pills[:2] or DEFAULT_FOLLOWUPS


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# QA data (home grid questions, bot config)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def load_qa_data() -> dict:
    try:
        with open(QA_DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def get_bot_config() -> dict:
    return load_qa_data().get("bot_config", {})


def get_domain_questions(domain_id: str) -> list:
    for category in load_qa_data().get("categories", []):
        if category.get("domain") == domain_id:
            return [qa["question"] for qa in category.get("qa_pairs", []) if qa.get("question")]
    return []


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Knowledge loading (cached file reads)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PROGRAMMES_WORD_CAP = 40000

# Maps a school's knowledge filename stem to the course words that select it,
# used only if the programmes domain ever exceeds PROGRAMMES_WORD_CAP.
SCHOOL_FILE_HINTS = {
    "school-of-science-technology": ("btech", "b.tech", "bca", "mca", "m.tech", "cse", "ece", "data science", "animation", "cyber", "computer"),
    "school-of-management-studies": ("bba", "mba", "b.com", "bcom", "management", "commerce", "tourism"),
    "school-of-biosciences": ("biotech", "microbio", "biochem", "food science", "environmental", "biosciences"),
    "school-of-pharmaceutical-sciences": ("pharm", "pharmacy", "b.pharm", "m.pharm", "pharm.d"),
    "school-of-yoga-science": ("yoga", "naturopathy", "holistic"),
    "himalayan-college-of-nursing": ("nursing", "gnm", "b.sc nursing", "bsc nursing", "npcc"),
    "allied-healthcare-programs": ("physiotherapy", "bpt", "mpt", "optometry", "radiography", "allied", "mlt", "baslp", "mha"),
    "medical-sciences": ("mbbs", "md", "ms", "dm", "m.ch", "medical", "doctor"),
    "centre-for-library-and-information-management": ("library", "b.lib", "m.lib", "information management"),
}


@functools.lru_cache(maxsize=256)
def _read_file(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


@functools.lru_cache(maxsize=32)
def _read_csv_rows(path: str) -> tuple:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return tuple(dict(r) for r in csv.DictReader(f))


# Columns whose value is blanked to TBC when a row is flagged status=conflict.
CONFLICT_VALUE_COLS = ("amount_inr", "benefit", "value", "duration")


def _csv_block(path: str) -> str:
    """One sheet rendered as text, with conflict rows' values replaced by TBC so
    the model never sees a disputed number. conflicts.csv is never passed here."""
    name = os.path.basename(path)
    out = []
    for row in _read_csv_rows(path):
        row = dict(row)
        status = (row.get("status") or "").strip().lower()
        if status == "conflict":
            for col in CONFLICT_VALUE_COLS:
                if row.get(col):
                    row[col] = TBC
        if status == "not_published" and not (row.get("amount_inr") or "").strip():
            row["amount_inr"] = "Not published by SRHU - confirm with admissions"
        rendered = "; ".join(f"{k}: {v}" for k, v in row.items()
                             if k and k != "source_url" and str(v).strip())
        if rendered:
            out.append(rendered)
    return f"SHEET ({name}):\n" + "\n".join(out) if out else ""


def _domain_text(domain: str, question: str = "") -> tuple:
    """(text, word_count) for one domain's knowledge files. The programmes domain
    is trimmed to the matching schools if it is over the word cap."""
    folder = os.path.join(KNOWLEDGE_DIR, domain)
    files = sorted(glob.glob(os.path.join(folder, "*.txt")))
    if not files:
        return "", 0
    total_words = sum(len(_read_file(fp).split()) for fp in files)
    if domain == "programmes" and total_words > PROGRAMMES_WORD_CAP and question:
        q = question.lower()
        picked = [fp for fp in files
                  if any(h in q for h in SCHOOL_FILE_HINTS.get(
                      os.path.splitext(os.path.basename(fp))[0], ()))]
        if picked:
            files = picked
    texts = [_read_file(fp) for fp in files]
    joined = "\n\n".join(texts)
    return joined, len(joined.split())


def load_info(domains, question: str = "") -> str:
    """Assembles the prompt knowledge: core facts, every sheet except conflicts.csv,
    then the text for the given domains only. Prints the word count per domain."""
    if isinstance(domains, str):
        domains = [domains]
    domains = [d for d in domains if d in DOMAINS]

    parts = [CORE]

    # conflicts.csv is never sent to the model; fees_website.csv is the raw scrape
    # (its conflict rows are not yet blanked - the curated fees.csv is used instead).
    skip = {"conflicts.csv", "fees_website.csv"}
    for csv_path in sorted(glob.glob(os.path.join(SHEETS_DIR, "*.csv"))):
        if os.path.basename(csv_path) in skip:
            continue
        block = _csv_block(csv_path)
        if block:
            parts.append(block)

    for domain in domains:
        text, words = _domain_text(domain, question)
        print(f"[load_info] domain '{domain}': {words} words")
        if text:
            parts.append(f"=== {domain.upper()} ===\n{text}")

    return "\n\n".join(parts)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Rendering the model's JSON into display text
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
URL = re.compile(r"^(?:https?://|tel:|mailto:)[^\s)]+$")
RAW_URL = re.compile(r"(?:https?://|www\.)\S+|\b(?:tel|mailto):\S+", re.I)
EMPTY = {"", "none", "null", "n/a", "na", "nil", "-", "--", "not available", "unknown"}
MAX_SECTIONS = 6
RETRY = "Sorry, I couldn't put that answer together. Please try again."
BUTTON_LABELS = {"apply now", "view course", "view details", "call admissions", "get directions"}


def _maps_link(place: str) -> str:
    return "https://www.google.com/maps/search/?api=1&query=" + quote_plus(
        f"{place} Swami Rama Himalayan University Dehradun")


def _text(value) -> str:
    if not isinstance(value, str):
        return ""
    value = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", value)
    value = RAW_URL.sub("", value)
    value = re.sub(r"[*_#`|\[\]<>]", "", value)
    value = re.sub(r"\s+", " ", value).strip(" ,;:-")
    return "" if value.lower() in EMPTY else value


def _button(label, url, title: str, context: str) -> str:
    """One button line, or nothing. Drops any link_url not present in the loaded
    context (an invented link never reaches the screen)."""
    label = _text(label)
    url = url.strip() if isinstance(url, str) else ""
    low = label.lower()
    if low == "get directions":
        return f"[Get directions]({_maps_link(title)})" if title else ""
    if low == "call admissions":
        return f"[Call admissions](tel:{ADMISSIONS_PHONE.replace(' ', '')})"
    if not URL.match(url) or url not in context:
        return ""
    if low not in BUTTON_LABELS:
        label = "View details"
    return f"[{label}]({url})"


def _section(item, context: str) -> str:
    if not isinstance(item, dict):
        return ""
    title = _text(item.get("title"))
    if not title:
        return ""
    heading = f"{_text(item.get('emoji'))} {title}".strip()
    blocks = [f"**{heading}**"]
    facts = item.get("facts")
    fact_lines = []
    for fact in (facts if isinstance(facts, list) else [])[:5]:
        if not isinstance(fact, dict):
            continue
        label, value = _text(fact.get("label")), _text(fact.get("value"))
        if label and value:
            fact_lines.append(f"{label}: {value}")
        elif value:
            fact_lines.append(value)
    if fact_lines:
        blocks.append("\n".join(fact_lines))
    button = _button(item.get("link_label"), item.get("link_url"), title, context)
    if button:
        blocks.append(button)
    return "\n\n".join(blocks)


def _layout(data, context: str) -> str:
    if not isinstance(data, dict):
        return ""
    sections = data.get("sections")
    blocks = [_text(data.get("intro"))]
    for item in (sections if isinstance(sections, list) else [])[:MAX_SECTIONS]:
        blocks.append(_section(item, context))
    if not sections:
        blocks.append(_button(data.get("link_label"), data.get("link_url"), "", context))
    blocks.append(_text(data.get("tip")))
    return "\n\n".join(b for b in blocks if b)


def parse_answer(raw: str, context: str) -> str:
    try:
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw or "").strip())
        text = _layout(json.loads(raw), context)
    except ValueError:
        text = ""
    return text or RETRY


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Money / percentage grounding check
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def _flat(s: str) -> str:
    return re.sub(r"[,\s₹]", "", s or "").lower()


def _answer_amounts(text: str) -> list:
    """Every rupee amount, LPA figure and percentage stated in an answer, as
    normalised comparison tokens. Plain counts and years (250 seats, 2027) are
    deliberately NOT matched - only money and percentages are grounded."""
    tokens = []
    for m in re.finditer(r"(?:₹|\brs\.?|\binr)\s?(\d[\d,]*(?:\.\d+)?)", text, re.I):
        tokens.append(_flat(m.group(1)))
    for m in re.finditer(r"\b(\d{1,2}(?:,\d{2})+,\d{3}|\d{1,3}(?:,\d{3})+)\b", text):
        tokens.append(_flat(m.group(1)))
    for m in re.finditer(r"(\d[\d.]*)\s*(lpa|lakhs?)\b", text, re.I):
        tokens.append(_flat(m.group(1)) + "lpa")
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%", text):
        tokens.append(_flat(m.group(1)) + "%")
    return [t for t in tokens if t]


def amounts_grounded(text: str, context: str) -> bool:
    """True if every money/percentage figure in the answer also appears in the
    context (after normalising commas, currency signs and spacing)."""
    flat_ctx = _flat(context)
    # keep % and lpa markers in the context flattened form
    ctx_marked = re.sub(r"\s*%", "%", context.lower())
    ctx_marked = re.sub(r"(\d)\s*(lpa|lakh)", r"\1lpa", ctx_marked)
    ctx_marked = re.sub(r"[,\s₹]", "", ctx_marked)
    for tok in _answer_amounts(text):
        if tok.endswith("%") or tok.endswith("lpa"):
            if tok not in ctx_marked:
                return False
        elif tok not in flat_ctx:
            return False
    return True


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Routing
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
GREETING_ONLY = re.compile(
    r"^\s*(hi+|hey+|hello+|hii+|yo|namaste|namaskar|thanks|thank you|thank u|thankyou|"
    r"good (morning|afternoon|evening))[\s!.,]*$", re.I)

# Medical ADVICE only (symptoms, treatment, appointments) - never the plain words
# medical / mbbs / nursing / hospital / doctor, which are normal admissions words.
MEDICAL_ADVICE = re.compile(
    r"\bfever\b|\bcough\b|\bcold\b|\bsymptom|what medicine|which medicine|medicine (should|for|to)|"
    r"\btablet\b|\bprescription\b|\bdiagnos|\btreatment\b|\bpain\b|\binfection\b|\bdosage\b|"
    r"book (an |a )?(appointment|doctor|opd)|see a doctor|consult a doctor|my (child|son|daughter|mother|father|wife|husband|baby) (is|has|got)",
    re.I)

# Other universities and general off-topic. Match on what's there, never absence.
OUT_OF_SCOPE_HINTS = re.compile(
    r"graphic era|\bgeu\b|\bupes\b|doon university|\bdit\b university|\bamity\b|lovely professional|\blpu\b|"
    r"chandigarh university|sharda university|bennett|parul|uttaranchal university|quantum university|tula'?s|"
    r"dehradun institute|\bdbuu\b|which (university|college) is better|better than srhu|compare .*(university|college)|"
    r"\bweather\b|forecast|is it raining|temperature (outside|today)|\bnews\b|headline|"
    r"cricket|football|match score|stock price|share price|who won|general knowledge|"
    r"capital of|\bprime minister\b|\bpresident of\b",
    re.I)

# Each domain's keywords. Order matters: fees is checked before programmes so a
# fee question that names a course routes to fees, and the more specific domains
# come before the broad ones.
DOMAIN_HINTS = {
    "fees": re.compile(
        r"\bfee\b|\bfees\b|\bcost\b|\bcosts\b|how much|tuition|hostel (charge|fee|cost|ka kharcha)|"
        r"scholarship|concession|waiver|stipend|\bkharcha\b|kitni fees|kitne (paise|rupee)|price|"
        r"afford|installment|per semester|per year",
        re.I),
    "admissions": re.compile(
        r"\badmission|how (do|to|can) i apply|apply for|application|\bform\b|last date|deadline|"
        r"\bneet\b|\bcuet\b|\bcmat\b|entrance (exam|test)|counsel?ling|\bdocuments?\b|cut.?off|"
        r"merit list|how does .* admission",
        re.I),
    "placements": re.compile(
        r"placement|\bpackage\b|\bctc\b|\blpa\b|recruit|\bcompan(y|ies)\b|\bsalary\b|\bjob\b|\bcareer\b|"
        r"internship|intern\b|average (package|salary)|highest (package|salary)",
        re.I),
    "campus": re.compile(
        r"\bhostel\b|\bcampus\b|mess\b|\bcanteen\b|\bfood\b|accommodat|\bwarden\b|\bgym\b|sports|"
        r"\bclub\b|\bsociety\b|\bevent|\bfest\b|himotsav|cultural|wellness|wellbeing|how (do|to) i reach|"
        r"how to reach|where is (the )?(campus|university)|directions|transport|\bbus\b",
        re.I),
    "why": re.compile(
        r"\bnaac\b|\bugc\b|\bnirf\b|\bnmc\b|\binc\b|\bpci\b|\bnabh\b|\bnabl\b|ranking|\brank\b|accredit|"
        r"approval|approved|recognis|recognize|collaborat|\bmou\b|partnership|research facilit|"
        r"centre of excellence|center of excellence|patents|publications|why srhu|why should i",
        re.I),
    "programmes": re.compile(
        r"\bprogram|\bcourse|\bb\.?tech\b|\bbtech\b|\bbca\b|\bmca\b|\bm\.?tech\b|\bbba\b|\bmba\b|\bb\.?com\b|"
        r"\bmbbs\b|\bmd\b|\bms\b|\bbsc\b|\bb\.?sc\b|\bmsc\b|\bm\.?sc\b|\bb\.?pharm\b|\bpharm|\bnursing\b|"
        r"\bbpt\b|\bmpt\b|physiotherapy|optometry|\byoga\b|biotech|\bphd\b|\bph\.?d\b|doctoral|"
        r"specialis|specializ|eligib|seats?\b|after 12|after 12th|12th (pass|ke baad)|what can i study|"
        r"stream|\bdiploma\b|fellowship",
        re.I),
}

# A short, context-dependent follow-up with no domain word of its own.
FOLLOWUP_START = re.compile(
    r"^\s*(what about|how about|and (the|its|for)|what of|ok (what|how)|tell me more|"
    r"is it|does it|can i|when|where|how much|how long)\b", re.I)


def domain_hits(question: str) -> list:
    """Up to two domains a question touches, in DOMAIN_HINTS order (fees first)."""
    q = question or ""
    hits = [d for d, pat in DOMAIN_HINTS.items() if pat.search(q)]
    return hits[:2]


def _last_domain(history: list) -> str:
    for m in reversed(history or []):
        d = m.get("domain")
        if d in DOMAINS:
            return d
    return ""


def classify_domain(question: str, history: list = None) -> str:
    """Routes a question to a domain or a special token: 'general', 'out_of_scope',
    'medical'. Domain hints are checked before the short-question shortcut, so
    'MBA fees' and 'BCA eligibility' reach a domain. Returns the primary domain;
    use domain_hits() for the full (up to two) list."""
    q = (question or "").strip()
    if not q:
        return "general"
    if GREETING_ONLY.match(q):
        return "general"
    if MEDICAL_ADVICE.search(q):
        return "medical"
    hits = domain_hits(q)
    last = _last_domain(history)
    # A bare follow-up like "what about MCA?" names only a course, no new
    # category, so it carries the previous domain (fees stays fees). But
    # "what about the MCA fees?" names a category and routes afresh.
    if last and FOLLOWUP_START.match(q) and not [h for h in hits if h != "programmes"]:
        return last
    if hits:
        return hits[0]
    if OUT_OF_SCOPE_HINTS.search(q):
        return "out_of_scope"
    if last and FOLLOWUP_START.match(q):
        return last
    return "general"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Replies
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def _reply(text: str, followups: list = None, domain: str = None) -> dict:
    return {"answer": text, "followups": followups or DEFAULT_FOLLOWUPS, "domain": domain}


def _out_of_scope_reply() -> dict:
    text = (
        "That's outside what I cover here. I'm the SRHU Concierge, so I can help with "
        "programmes, admissions, fees and campus life at Swami Rama Himalayan University.\n\n"
        f"For anything else, admissions can help: {ADMISSIONS_PHONE}."
    )
    return _reply(text)


def _medical_reply() -> dict:
    text = (
        "I'm the admissions concierge, so I can't give medical advice. For any health "
        "concern, Himalayan Hospital on the SRHU campus runs a 24/7 emergency and OPD.\n\n"
        f"For admissions questions, I'm here: {ADMISSIONS_PHONE}."
    )
    return _reply(text)


def _fallback_reply() -> dict:
    text = (
        "I don't want to give you a number I'm not sure of. Please confirm this with "
        f"SRHU admissions: {ADMISSIONS_PHONE} or {ADMISSIONS_EMAIL}."
    )
    return _reply(text)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Model calls
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def ask_gpt(instructions: str, messages: list) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=OPENAI_API_KEY)
    messages = messages[:-1] + [{**messages[-1], "content": messages[-1]["content"] + "\n\n(Reply with the JSON object described in FORMAT.)"}]
    settings = dict(model=OPENAI_MODEL, instructions=instructions, input=messages,
                    reasoning={"effort": "low"})
    try:
        response = client.responses.create(**settings, text={"format": {"type": "json_object"}})
    except Exception as e:
        print("JSON mode failed, retrying without it:", e)
        response = client.responses.create(**settings)
    return response.output_text


def ask_gemini(instructions: str, messages: list) -> str:
    contents = [
        types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part(text=m["content"])],
        )
        for m in messages
    ]
    response = genai.Client(api_key=GEMINI_API_KEY).models.generate_content(
        model=GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(system_instruction=instructions, response_mime_type="application/json"),
    )
    return response.text


def _resolve_domains(question: str, history: list, domain_hint: str):
    """Returns (primary, domains_to_load). domain_hint (a tapped row) wins."""
    if domain_hint in DOMAINS:
        return domain_hint, [domain_hint]
    primary = classify_domain(question, history)
    if primary in ("out_of_scope", "medical", "general"):
        return primary, []
    hits = domain_hits(question)
    if primary in hits:
        return primary, hits[:2]
    # primary came from follow-up reuse: load just that carried domain
    return primary, [primary]


def find_best_answer(question: str, history: list = None, domain_hint: str = None) -> dict:
    """domain_hint: the domain a question was tapped from (a pre-authored row),
    trusted instead of re-guessing. Returns the answer plus the resolved domain so
    the caller can remember it for the next follow-up."""
    if not (OPENAI_API_KEY or GEMINI_API_KEY):
        return _reply("The chatbot is not set up yet: the API key is missing.")

    primary, domains = _resolve_domains(question, history, domain_hint)
    if primary == "out_of_scope":
        return _out_of_scope_reply()
    if primary == "medical":
        return _medical_reply()

    followups = _followups(primary if primary in DOMAINS else "programmes", question)
    try:
        context = load_info(domains, question)
        instructions = f"{RULES}\nToday's date: {today():%A, %d %B %Y}\n\nINFORMATION:\n{context}"
        recent = (history or [])[-HISTORY_LIMIT:] + [{"role": "user", "content": question}]
        messages = [{"role": m["role"], "content": m["content"].strip()} for m in recent]
        ask = ask_gpt if OPENAI_API_KEY else ask_gemini

        answer = parse_answer(ask(instructions, messages), context)
        if not amounts_grounded(answer, context):
            # One retry: a figure in the reply was not in the context.
            print("Amount not grounded in context, retrying once.")
            answer = parse_answer(ask(instructions, messages), context)
            if not amounts_grounded(answer, context):
                return _fallback_reply()
        return _reply(answer, followups, domain=primary if primary in DOMAINS else None)
    except Exception as e:
        print("Chatbot error:", e)
        return _reply("Sorry, something went wrong. Please try again.")
