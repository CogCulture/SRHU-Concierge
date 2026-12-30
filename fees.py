"""
Fees and scholarships are written by code, never by the model.

The model is given only ids, names, aliases and conditions - never an amount.
The functions here work out what was asked, find the rows and print them. Package
figures, seats and eligibility for a named course are printed the same way.
"""
import csv
import functools
import os
import re
from datetime import date

from config import BASE_DIR

SHEETS_DIR = os.path.join(BASE_DIR, "sheets")
ADMISSIONS_PHONE = "+91-9720444666"
ADMISSIONS_EMAIL = "admissions@srhu.edu.in"
ADMISSIONS_TEL = "tel:+919720444666"


# ── CSV access (cached) ─────────────────────────────────────────
@functools.lru_cache(maxsize=8)
def _rows(name: str) -> tuple:
    path = os.path.join(SHEETS_DIR, name)
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return tuple(dict(r) for r in csv.DictReader(f))


def load_fees() -> tuple:
    return _rows("fees.csv")


def load_scholarships() -> tuple:
    return _rows("scholarships.csv")


def fees_by_id() -> dict:
    return {r["programme_id"]: r for r in load_fees()}


def _amount(row: dict, col: str) -> int:
    return int(re.sub(r"[^\d]", "", row.get(col) or "") or 0)


def validate_row(row: dict):
    """(ok, reason). A hold/not_published row must carry no amount, and a priced
    row's regular_total must equal tuition plus examination when both are given."""
    priced_cols = ("tuition", "examination", "regular_total", "first_period_total", "programme_total")
    has_amount = any(re.sub(r"[^\d]", "", row.get(c) or "") for c in priced_cols)
    status = row.get("status")
    if status in ("hold", "not_published") and has_amount:
        return False, f"{row['programme_id']}: a {status} row carries an amount"
    if status in ("verified", "single_source"):
        t, e, r = _amount(row, "tuition"), _amount(row, "examination"), _amount(row, "regular_total")
        if t and e and r and r != t + e:
            return False, (f"{row['programme_id']}: regular_total {r} "
                           f"!= tuition {t} + examination {e}")
    return True, ""


def validate_all() -> list:
    """Problems found in fees.csv, for the startup log and tests. Empty is good."""
    return [reason for row in load_fees() for ok, reason in [validate_row(row)] if not ok]


def scholarships_by_id() -> dict:
    return {r["scholarship_id"]: r for r in load_scholarships()}


# ── Formatting ──────────────────────────────────────────────────
def indian(value) -> str:
    """12,34,567 grouping for an integer or a digit string. '' for no digits."""
    s = re.sub(r"[^\d]", "", str(value or ""))
    if not s:
        return ""
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
    return head + "," + tail


def _call_button() -> str:
    return f"[Call admissions]({ADMISSIONS_TEL})"


def _admissions_line() -> str:
    return f"Please check with SRHU admissions: {ADMISSIONS_PHONE} or {ADMISSIONS_EMAIL}."


# ── Fee menu for the model (NO amounts) ─────────────────────────
def fee_menu() -> str:
    """What the model sees for fees: id, programme, aliases, school, status only.
    Never tuition, totals or any amount."""
    lines = ["FEE MENU (return programme_id values in fee_ids; never write an amount):"]
    for r in load_fees():
        lines.append(
            f"programme_id: {r['programme_id']}; programme: {r['programme']}; "
            f"school: {r['school']}; aliases: {r['aliases']}; status: {r['status']}")
    return "\n".join(lines)


def scholarship_menu() -> str:
    """What the model sees for scholarships: id, name, level, condition - no benefit."""
    lines = ["SCHOLARSHIP MENU (return scholarship_id values in scholarship_ids; never write a percentage):"]
    for r in load_scholarships():
        lines.append(
            f"scholarship_id: {r['scholarship_id']}; name: {r['name']}; "
            f"level: {r['level']}; condition: {r['condition']}; status: {r['status']}")
    return "\n".join(lines)


# ── Alias matching (word boundaries, longest first) ─────────────
_HINDI = {"बीटेक": "btech", "बी.टेक": "btech", "बीसीए": "bca", "एमसीए": "mca", "बीबीए": "bba", "एमबीए": "mba",
          "बीकॉम": "bcom", "एमबीबीएस": "mbbs", "नर्सिंग": "nursing", "फार्मेसी": "pharmacy", "योग": "yoga",
          "हॉस्टल": "hostel", "छात्रावास": "hostel", "पीएचडी": "phd", "फिजियोथेरेपी": "physiotherapy"}


def _norm(s: str) -> str:
    """One spelling for each course: 'B.Tech', 'B. Tech' and 'b tech' all become
    'btech', and 'Honours' becomes 'hons'."""
    s = (s or "").lower()
    for hi, en in _HINDI.items():
        s = s.replace(hi, f" {en} ")
    s = re.sub(r"\bhono(u)?rs\b", "hons", s.replace(".", ""))
    s = re.sub(r"\b([bm]) (tech|sc|com|pharm|des|lib|ed)\b", r"\1\2", s)
    s = re.sub(r"\bph d\b", "phd", s)
    s = re.sub(r"\bcomputer science( and| &)? engineering\b", "cse", s)
    return re.sub(r"\s+", " ", s).strip()


@functools.lru_cache(maxsize=1)
def _alias_index() -> tuple:
    """(alias_normalised, programme_id) pairs, longest alias first, so 'bca hons'
    is tried before 'bca' and wins the span."""
    idx = []
    for r in load_fees():
        names = [r["programme"]] + [a for a in r["aliases"].split("|")]
        for a in names:
            a = _norm(a)
            if len(a) >= 2:
                idx.append((a, r["programme_id"]))
    idx.sort(key=lambda x: -len(x[0]))
    return tuple(idx)


# Words that mean a group of courses, used when no single course is named.
_GROUPS = (
    (r"btech|engineering", ("btech-cse", "btech-cse-hons", "btech-ece")),
    (r"nursing|nurse", ("bsc-nursing", "pbbsc-nursing", "msc-nursing", "npcc", "nursing-fellowship")),
    (r"yoga", ("bsc-yoga", "msc-yoga", "msc-yogatherapy")),
    (r"pharmacy|pharma", ("bpharm", "pharmd", "mpharm")),
    (r"library", ("blib", "mlib")),
    (r"paramedical|allied health\w*", ("bpt", "bmls", "bmrit", "brtt", "baott", "boptom", "baslp", "mpt", "mmls")),
    (r"medical college|medicine|doctor", ("mbbs", "md-ms")),
)
_CSE_SPECIALISM = re.compile(
    r"\bai\b|\bml\b|artificial intelligence|machine learning|data science|cyber|cloud|mlops|generative|gen ai")


def match_fee_ids(question: str) -> list:
    """Programme ids named in the question, as whole words. The longest name wins,
    so 'bca hons' is not also read as 'bca'."""
    q = " " + _norm(question) + " "
    taken, found = [], []
    for alias, pid in _alias_index():
        for m in re.finditer(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", q):
            s, e = m.span()
            if any(s < ce and e > cs for cs, ce in taken):
                continue
            taken.append((s, e))
            if pid not in found:
                found.append(pid)
            break
    hons = re.search(r"\bhons\b", q)
    rows = fees_by_id()
    if hons:  # 'btech cse hons' names the course first and Hons. later
        found = [p + "-hons" if p + "-hons" in rows else p for p in found]
        found = list(dict.fromkeys(found))
    if not found or found == ["hostel"]:
        for words, ids in _GROUPS:
            if re.search(rf"\b({words})\b", q):
                found += [i for i in ids if i in rows]
                break
    # The B.Tech CSE and B.Tech (Hons.) CSE prices differ. Unless the question
    # says which one, show both.
    if re.search(r"\bbtech\b", q) and _CSE_SPECIALISM.search(q):
        found = [p for p in found if p not in ("btech-ece", "bsc-ds")]
        found = ["btech-cse", "btech-cse-hons"] + [p for p in found if not p.startswith("btech-cse")]
    if "btech-cse" in found and not hons and "btech-cse-hons" not in found:
        found.insert(found.index("btech-cse") + 1, "btech-cse-hons")
    return found


# ── What is being asked ─────────────────────────────────────────
_FEE = re.compile(
    r"\bfees?\b|\bcosts?\b|\btuition\b|\bcharges?\b|\bprices?\b|\bafford\w*|\binstal?ments?\b|\bemi\b|"
    r"\bbudget\b|\bexpensive\b|\bcheap\w*|\bsasta\b|\bsasti\b|\bkharch\w*|\bpaise\b|\bpaisa\b|"
    r"फीस|शुल्क|खर्च|पैसे|सस्त", re.I)
_MONEY = re.compile(
    r"₹|\brs\b|\binr\b|\brupees?\b|\brupa?i?y[ae]\w*|\blakhs?\b|\blacs?\b|\bcrores?\b|\bha[zj]a+r\b|"
    r"\bthousand\b|\d\s*k\b|लाख|हज़ार|हजार|रुपय|रुपए|रुपये", re.I)
_HOW_MUCH = re.compile(r"\bhow much\b(?!.{0,25}(percent|%|marks|score|cgpa|time|scholarship))", re.I)
_PERIOD_AMOUNT = re.compile(r"\d[\d,]{3,}.{0,20}(semester|sem\b|year|month)", re.I)
_PLACEMENT = re.compile(r"\bpackages?\b|\bctc\b|\blpa\b|\bsalar(y|ies)\b|\bplacements?\b|\bplaced\b|पैकेज|प्लेसमेंट", re.I)
_AWARD = re.compile(r"scholarship|concession|waiver|free-?ship|discount|\brebate\b|छात्रवृत्ति|स्कॉलरशिप|छूट", re.I)
_COURSE_FACT = re.compile(
    r"\bseats?\b|\beligib\w*|\bduration\b|\bhow long\b|\bhow many years\b|\bpercent\w*|\bminimum marks\b|"
    r"\bmarks\b.{0,20}\b(need|requir|chahiye)|\bqualif\w*|\bkitne (saal|number|percent)|सीट|योग्यता|कितने साल", re.I)


def wants_fee(q: str) -> bool:
    q = q or ""
    if _FEE.search(q):
        return True
    if _PLACEMENT.search(q):
        return False
    if _HOW_MUCH.search(q) or _MONEY.search(q) or _PERIOD_AMOUNT.search(q):
        return True
    # "I heard hostel is 50000": a large number next to a course name
    return user_states_amount(q) and bool(match_fee_ids(q))


def wants_award(q: str) -> bool:
    return bool(_AWARD.search(q or ""))


def wants_package(q: str) -> bool:
    return bool(_PLACEMENT.search(q or ""))


def wants_course_facts(q: str) -> bool:
    return bool(_COURSE_FACT.search(q or "")) and not wants_award(q)


def user_states_amount(q: str) -> bool:
    return bool(_MONEY.search(q or "") or re.search(r"\d,\d{3}|\b\d{4,6}\b(?<!\b20\d\d)", q or ""))


# ── Rendering a fee row to on-screen text ───────────────────────
def _date(iso: str) -> str:
    try:
        return f"{date.fromisoformat(iso):%d %B %Y}".lstrip("0")
    except (TypeError, ValueError):
        return iso or ""


def fee_footer(rows) -> str:
    checked = max((r.get("checked_on") or "" for r in rows), default="")
    return (f"Listed on srhu.edu.in, checked on {_date(checked)}. "
            "Confirm the fee for your session with admissions.")


def render_fees(ids: list, limit: int = 6) -> str:
    """Several courses together. Courses with no confirmed fee share one block, and
    the source note appears once."""
    by_id = fees_by_id()
    ids = [i for i in dict.fromkeys(ids) if i in by_id]
    priced = [i for i in ids if by_id[i]["status"] in ("verified", "single_source")
              and validate_row(by_id[i])[0]]
    rest = [i for i in ids if i not in priced]
    blocks = [render_fee(i, footer=False) for i in priced[:limit]]
    if len(rest) == 1:
        blocks.append(render_fee(rest[0], footer=bool(not priced)))
    elif rest:
        hold = [by_id[i]["programme"] for i in rest if by_id[i]["status"] != "not_published"]
        none = [by_id[i]["programme"] for i in rest if by_id[i]["status"] == "not_published"]
        blocks.append("**Fees not confirmed yet**")
        if hold:
            blocks.append("SRHU admissions is confirming the fee for: " + ", ".join(hold) + ".")
        if none:
            blocks.append("SRHU does not publish a current fee for: " + ", ".join(none) + ".")
        blocks.append(_admissions_line())
    if priced:
        blocks.append(fee_footer([by_id[i] for i in priced]))
    if priced or len(rest) > 1:
        blocks.append(_call_button())
    return "\n\n".join(blocks)


def render_fee_list(ids: list) -> str:
    """One line per course, for 'cheapest' and 'under 5 lakh' questions."""
    rows = [fees_by_id()[i] for i in ids]
    rows = [r for r in rows if validate_row(r)[0]]
    lines = [f"{r['programme']}: ₹{indian(r['programme_total'])} full course, "
             f"₹{indian(r['regular_total'])} per {r['billed_every']}" for r in rows]
    return ("**Full-course fees**\n\n" + "\n".join(lines) + "\n\n"
            "Hostel is extra. Courses whose full fee SRHU has not confirmed are not in this list. "
            + fee_footer(rows) + "\n\n" + _call_button())


def render_fee(programme_id: str, footer: bool = True) -> str:
    """The fee section for one programme, built entirely from the CSV row."""
    row = fees_by_id().get(programme_id)
    if not row:
        return ""
    name = row["programme"]
    status = row["status"]
    blocks = [f"**{name}**"]

    # Strict guard: a row that fails validation never shows a number, whatever its
    # status says. The problem is logged, not shown.
    ok, reason = validate_row(row)
    if not ok:
        print("[fees] invalid row, showing fallback:", reason)
        blocks.append("I can't give you a confirmed fee for this course right now. "
                      + _admissions_line())
        blocks.append(_call_button())
        return "\n\n".join(blocks)

    if status in ("verified", "single_source"):
        period = row.get("billed_every") or "semester"
        lines = []
        reg = row.get("regular_total")
        if reg:
            line = f"Regular fee: ₹{indian(reg)} per {period}"
            tu, ex = row.get("tuition"), row.get("examination")
            if tu and ex:
                line += f" (tuition ₹{indian(tu)} plus examination ₹{indian(ex)})"
            lines.append(line)
        if row.get("first_period_total"):
            lines.append(f"First {period}: ₹{indian(row['first_period_total'])} "
                         f"(includes one-time charges and a refundable security deposit)")
        if row.get("programme_total"):
            lines.append(f"Full course: ₹{indian(row['programme_total'])} (hostel is extra)")
        # The usual note repeats the "First semester" line, so it is only printed
        # when it says something else.
        if row.get("public_note") and not row["public_note"].startswith("First payment includes"):
            lines.append(row["public_note"])
        if footer:
            lines.append(fee_footer([row]))
        blocks.append("\n".join(lines))
        if row.get("source_1"):
            blocks.append(f"[View details]({row['source_1']})")
        if footer:
            blocks.append(_call_button())

    elif status == "hold":
        blocks.append("SRHU admissions is confirming this fee, so I can't give you a number yet. "
                      + _admissions_line())
        blocks.append(_call_button())

    elif status == "not_published":
        blocks.append("SRHU does not publish a current fee for this course. " + _admissions_line())
        blocks.append(_call_button())

    return "\n\n".join(blocks)


def render_scholarship(scholarship_id: str, footer: bool = True) -> str:
    """The scholarship section for one row, built from the CSV (benefit included)."""
    row = scholarships_by_id().get(scholarship_id)
    if not row:
        return ""
    name = row["name"]
    status = row["status"]
    blocks = [f"**{name}**"]

    if status in ("verified", "single_source"):
        lines = []
        if row.get("level"):
            lines.append(f"Level: {row['level']}")
        if row.get("condition"):
            lines.append(f"Who: {row['condition']}")
        if row.get("benefit"):
            lines.append(f"Benefit: {row['benefit']}")
        if row.get("keep_it_by"):
            lines.append(f"Keep it by: {row['keep_it_by']}")
        if footer:
            lines.append("Only one scholarship or concession applies, and numbers are limited. "
                         "Confirm with admissions.")
        blocks.append("\n".join(lines))
        if footer and row.get("source_url"):
            blocks.append(f"[View details]({row['source_url']})")
    else:  # hold
        blocks.append("SRHU admissions is confirming this scholarship, so I can't give you a "
                      "percentage yet. " + _admissions_line())
        blocks.append(_call_button())

    return "\n\n".join(blocks)


# ── "Cheapest / under X" filter ─────────────────────────────────
def level_of(programme: str) -> str:
    p = _norm(programme)
    if p.startswith("blib"):
        return "PG"  # B.Lib.I.Sc. needs a bachelor's degree first
    if re.match(r"(msc|mtech|mlib|mpharm|mba|mca|mha|msw|mpt|mmls|md|dm|master)\b", p):
        return "PG"
    if re.match(r"(bsc|btech|bdes|bpharm|bca|bba|bcom|bpt|bmls|bmrit|brtt|baott|boptom|baslp|mbbs)\b", p):
        return "UG"
    return ""


def _user_cap(q: str):
    """The user's limit in rupees, from '5 lakh', '3.5 lac' or '4,00,000'."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*(lakhs?|lacs?|लाख)", q or "", re.I)
    if m:
        return int(float(m.group(1)) * 100000)
    m = re.search(r"\d{1,2}(?:,\d{2})+,\d{3}|\d{5,7}", q or "")
    return int(m.group(0).replace(",", "")) if m else None


def filter_from_question(q: str):
    """Reads 'cheapest UG course' or 'courses under 5 lakh'. None if not asked."""
    t = (q or "").lower()
    cheap = re.search(r"\bcheap\w*|\blowest\b|\bleast expensive|\bsabse (sasta|sasti|kam)|सबसे (सस्त|कम)", t)
    costly = re.search(r"\bmost expensive|\bhighest fees?\b|\bcostliest", t)
    under = re.search(r"\b(under|below|within|less than|up ?to|ke andar|se kam)\b|के अंदर|से कम", t) and _user_cap(q)
    if not (cheap or costly or under):
        return None
    level = "UG" if re.search(r"\bug\b|undergrad|bachelor|after 12|12th", t) else \
            "PG" if re.search(r"\bpg\b|postgrad|master", t) else ""
    return {"level": level, "max_programme_total": _user_cap(q) if under else None,
            "sort": "high" if costly else "low"}


def apply_fee_filter(filt: dict) -> list:
    """Programme ids for a 'cheapest' or 'under N' question, over verified rows
    that have a full programme_total. Up to 8. Unconfirmed fees are not included."""
    if not isinstance(filt, dict):
        return []
    rows = [r for r in load_fees()
            if r["status"] == "verified" and re.sub(r"[^\d]", "", r.get("programme_total") or "")]
    want_level = (filt.get("level") or "").strip().upper()
    if want_level in ("UG", "PG"):
        rows = [r for r in rows if level_of(r["programme"]) == want_level]
    cap = filt.get("max_programme_total")
    if isinstance(cap, (int, float)):
        rows = [r for r in rows if int(re.sub(r"[^\d]", "", r["programme_total"])) <= cap]
    reverse = (filt.get("sort") or "low").lower() == "high"
    rows.sort(key=lambda r: int(re.sub(r"[^\d]", "", r["programme_total"])), reverse=reverse)
    return [r["programme_id"] for r in rows[:8]]


# ── Scholarships, chosen by code ────────────────────────────────
def _user_percent(q: str):
    m = re.search(r"(\d{2,3}(?:\.\d+)?)\s*(?:%|per ?cent|percent|प्रतिशत)", q or "", re.I)
    return float(m.group(1)) if m and float(m.group(1)) <= 100 else None


_BANDS = {"UG": ((90, "merit-ug-1"), (80, "merit-ug-2"), (70, "merit-ug-3")),
          "PG": ((90, "merit-pg-1"), (80, "merit-pg-2"), (70, "merit-pg-3"), (60, "merit-pg-4"))}


def _level_asked(q: str) -> str:
    levels = {level_of(fees_by_id()[i]["programme"]) for i in match_fee_ids(q)} - {""}
    if len(levels) == 1:
        return levels.pop()
    t = (q or "").lower()
    if re.search(r"\bug\b|undergrad|12th|after 12", t):
        return "UG"
    return "PG" if re.search(r"\bpg\b|postgrad|master", t) else ""


_AWARD_WORDS = (
    ("female", r"\bgirls?\b|\bfemale\b|\bwom[ae]n\b|\bdaughter\b|\bladki\w*|\bbeti\b"),
    ("merit-cum-means", r"\bincome\b|\bpoor\b|\bews\b|economically|means"),
    ("special-disabled", r"disab|differently|handicap|divyang"),
    ("special-defence", r"\barmy\b|defen[cs]e|military|\bforces?\b|police|\bbsf\b|\bcrpf\b|ex-?service"),
    ("special-sibling", r"\bsiblings?\b|\bbrother\b|\bsister\b"),
    ("special-single-parent", r"single (parent|mother|father)"),
    ("special-sports", r"\bsports?\b|\bplayer\b|athlete"),
    ("alumni", r"\balumn"), ("staff", r"\b(staff|employee)"),
    ("freeship", r"orphan|transgender|free-?ship"),
    ("domicile", r"uttarakhand|domicile|\bpru\b|\blocal\b"),
)


def render_awards(question: str, model_ids=()) -> str:
    """Scholarship cards. Marks decide the merit slab here, not in the model."""
    rows, q = scholarships_by_id(), (question or "").lower()
    named = [sid for sid, words in _AWARD_WORDS if re.search(words, q)]
    pct, level = _user_percent(question), _level_asked(question)
    levels = [level] if level else ["UG", "PG"]
    blocks = []

    if re.search(r"\byoga\b|योग", q):
        blocks.append(render_scholarship("yoga-merit"))
    else:
        lines = []
        for lv in levels:
            if pct is None:
                lines += [f"{lv}, {rows[i]['condition'].split(' in the ')[0]}: {rows[i]['benefit']}" for _, i in _BANDS[lv]]
                continue
            sid = next((i for cut, i in _BANDS[lv] if pct >= cut), None)
            lines.append(f"{lv}, {rows[sid]['condition'].split(' in the ')[0]}: {rows[sid]['benefit']}" if sid else
                         f"{lv}: the merit scholarship starts at {_BANDS[lv][-1][0]}% marks")
        blocks.append("**Merit Scholarship**\n\n" + "\n".join(lines) +
                      "\nBased on the last qualifying examination or entrance test (JEE / CUET). "
                      "It is set again each year from the previous year's marks.")
    for sid in named:
        blocks.append(render_scholarship(sid, footer=False))
    if pct is None and not named and "yoga" not in q:
        blocks.append("There is also support for low family income, differently abled students, wards of forces "
                      "and police personnel, siblings, single parents (EWS), sports achievers, female students, "
                      "alumni, orphans and transgender students. Ask me about any of these.")
    blocks.append("Not for Medical programmes. A student can take only one scholarship or concession, and numbers "
                  "are limited. From SRHU's policy dated 18 December 2026. Confirm with admissions.")
    blocks.append(f"[View details]({rows['merit-ug-1']['source_url']})")
    blocks.append(_call_button())
    return "\n\n".join(b for b in blocks if b)


# ── Package figures, printed by code ────────────────────────────
def render_packages(question: str) -> str:
    rows = _rows("placements.csv")
    uni = [r for r in rows if r["scope"].startswith("University")]
    out = "**Placements, whole university, batch 2023-26**\n\n" + "\n".join(f"{r['metric']}: {r['value']}" for r in uni)
    if re.search(r"\bmba\b|management|\bsms\b", question or "", re.I):
        out += "\n\n**School of Management Studies**\n\n" + "\n".join(
            f"{r['metric']}: {r['value']}" for r in rows if r not in uni)
    if match_fee_ids(question):
        out += "\n\nSRHU does not publish package figures for each course."
    return out


# ── Seats, duration and eligibility, printed by code ────────────
_COURSE_ROW = {
    "btech-cse": "B.Tech. CSE", "btech-cse-hons": "B.Tech. CSE", "btech-ece": "B.Tech. ECE", "bdes": "B.Des.",
    "bca": "BCA /", "bca-hons": "BCA /", "bsc-ds": "B.Sc. Data Science", "bsc-ds-hons": "B.Sc. Data Science",
    "bsc-animation": "B.Sc. (Animation", "mca": "MCA", "mtech-cse": "M.Tech. CSE", "bba": "BBA /", "bba-hons": "BBA /",
    "bba-tourism": "BBA - Tourism", "bcom": "B.Com /", "bcom-hons": "B.Com /", "mba": "MBA (",
    "bsc-micro": "B.Sc. Biotechnology / Microbiology", "bsc-biotech": "B.Sc. Biotechnology / Microbiology",
    "bsc-food": "B.Sc. Food", "msc-micro": "M.Sc. Biotechnology / Micro", "msc-biochem": "M.Sc. Biotechnology / Micro",
    "msc-biotech": "M.Sc. Biotechnology / Micro", "msc-env": "M.Sc. Environmental", "msc-pharmchem": "M.Sc. Pharmaceutical",
    "bpharm": "B.Pharm.", "pharmd": "Pharm.D.", "mpharm": "M.Pharm.", "bsc-yoga": "B.Sc. Yoga", "bsc-yoga-hons": "B.Sc. Yoga",
    "msc-yoga": "M.Sc. Yoga Science", "msc-yogatherapy": "M.Sc. Yoga Therapy", "blib": "B.Lib", "mlib": "M.Lib",
    "msc-medphysics": "M.Sc. Medical Physics", "msc-epi": "M.Sc. Epidemiology", "msc-clinical-research": "M.Sc. Clinical",
    "mha": "Master of Hospital", "msw": "Master of Social", "msc-stats": "M.Sc. Statistics", "pdcp": "Professional Diploma",
    "bsc-nursing": "B.Sc. Nursing", "pbbsc-nursing": "Post Basic", "msc-nursing": "M.Sc. Nursing", "npcc": "NPCC",
    "nursing-fellowship": "Fellowship (Cardiac", "bpt": "Bachelor of Physio", "bmls": "B.Sc. Medical Technology (Lab",
    "bmrit": "B.Sc. Medical Technology (Radiography", "brtt": "B.Sc. Medical Technology (Radiotherapy",
    "baott": "B.Sc. Medical Technology (Operation", "boptom": "Bachelor of Optometry", "baslp": "BASLP",
    "mpt": "Master of Physio", "mbbs": "MBBS", "md-ms": "MD / MS", "dm-mch": "DM / M.Ch.",
}


def course_rows(ids) -> list:
    out = []
    for i in ids:
        start = _COURSE_ROW.get(i)
        row = next((r for r in _rows("programmes.csv") if start and r["programme"].startswith(start)), None)
        if row and row not in out:
            out.append(row)
    return out


def render_course_facts(ids) -> str:
    blocks = []
    for r in course_rows(ids)[:6]:
        lines = [f"Eligibility: {r['eligibility']}"]
        lines += [f"{label}: {r[col]}" for label, col in (("Duration", "duration"), ("Seats", "seats")) if r[col]]
        blocks.append(f"**{r['programme']}**\n\n" + "\n".join(lines))
    if blocks:
        blocks.append("From the SRHU Prospectus 2027. Confirm with admissions before you apply.")
    return "\n\n".join(blocks)


def marks_on_hold_note(answer: str) -> str:
    """Names the courses in this answer whose minimum marks SRHU is confirming.
    A row such as "M.Sc. Biotechnology / Microbiology" counts as two courses."""
    said, names = (answer or "").lower(), []
    for row in _rows("programmes.csv"):
        if row.get("eligibility_status") != "marks_on_hold":
            continue
        first, *others = [p.strip() for p in re.sub(r"\s*\([^)]*\)", "", row["programme"]).split(" / ")]
        prefix = first.split(" ")[0]
        found = [first] if first.lower() in said else []
        found += [f"{prefix} {o}" for o in others
                  if " " not in o and "." not in o and prefix.lower() in said and re.search(rf"\b{re.escape(o.lower())}\b", said)
                  and o != first]
        names += found
    return "SRHU is still confirming the minimum marks for: " + ", ".join(dict.fromkeys(names)) + "." if names else ""


def render_phd_application() -> str:
    row = next(r for r in _rows("dates.csv") if r["event"].startswith("PhD application"))
    opened, last = [d.strip().lstrip("0") for d in row["date"].split(" - ")]
    return ("**PhD application, January 2027**\n\n"
            f"Last date: {last}\nOpened: {opened}\nApplication fee: ₹1,500 plus transaction charges\n\n"
            "[Apply now](https://admissions.srhu.edu.in/)")
