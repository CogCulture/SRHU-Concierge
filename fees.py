"""
Fees and scholarships are written by code, never by the model.

The model is given only ids, names, aliases and conditions - never an amount.
It returns ids (and an optional filter), and the functions here turn a row from
sheets/fees.csv or sheets/scholarships.csv into the on-screen section, so a wrong
number is impossible: there is no path by which a model-authored amount reaches
the screen.
"""
import csv
import functools
import os
import re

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
def _norm(s: str) -> str:
    """Lowercase and drop periods, so 'B.Tech' and 'btech' match, and collapse
    spaces. Word order and other characters are kept."""
    return re.sub(r"\s+", " ", (s or "").lower().replace(".", "")).strip()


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


def match_fee_ids(question: str) -> list:
    """Programme ids whose alias appears in the question as a whole word/phrase.
    Longest aliases win their span, so 'bca hons' does not also match 'bca', and
    'ms' never matches inside another word."""
    q = " " + _norm(question) + " "
    consumed = []
    found = []
    for alias, pid in _alias_index():
        pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
        for m in re.finditer(pattern, q):
            s, e = m.span()
            if any(not (e <= cs or s >= ce) for cs, ce in consumed):
                continue
            consumed.append((s, e))
            if pid not in found:
                found.append(pid)
            break
    # "B.Tech CSE" with no detail means both the plain and the Hons. prices.
    if "btech-cse" in found and not re.search(r"\bhons|honours|honors\b", q) \
            and "btech-cse-hons" not in found:
        found.append("btech-cse-hons")
    return found


# ── Rendering a fee row to on-screen text ───────────────────────
def render_fee(programme_id: str) -> str:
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
                         f"(includes the one-time charges and a refundable security deposit)")
        if row.get("programme_total"):
            lines.append(f"Full course: ₹{indian(row['programme_total'])} (hostel is extra)")
        if row.get("public_note"):
            lines.append(row["public_note"])
        lines.append(f"Listed on srhu.edu.in, checked on {row.get('checked_on')}. "
                     "Confirm the fee for your session with admissions.")
        blocks.append("\n".join(lines))
        if row.get("source_1"):
            blocks.append(f"[View details]({row['source_1']})")
        blocks.append(_call_button())

    elif status == "hold":
        blocks.append("SRHU admissions is confirming this fee, so I can't give you a number yet. "
                      + _admissions_line())
        blocks.append(_call_button())

    elif status == "not_published":
        blocks.append("SRHU does not publish a current fee for this course. " + _admissions_line())
        blocks.append(_call_button())

    return "\n\n".join(blocks)


def render_scholarship(scholarship_id: str) -> str:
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
        lines.append("Only one scholarship or concession applies, and numbers are limited. "
                     "Confirm with admissions.")
        blocks.append("\n".join(lines))
        if row.get("source_url"):
            blocks.append(f"[View details]({row['source_url']})")
    else:  # hold
        blocks.append("SRHU admissions is confirming this scholarship, so I can't give you a "
                      "percentage yet. " + _admissions_line())
        blocks.append(_call_button())

    return "\n\n".join(blocks)


# ── "Cheapest / under X" filter ─────────────────────────────────
def level_of(programme: str) -> str:
    p = (programme or "").strip().lower()
    if p.startswith(("m.", "mba", "mca", "mha", "msw", "mpt", "m.mls", "md ", "md/", "md ", "ms ", "ms/", "dm ")) \
            or p.startswith(("master", "m.sc", "m.tech", "m.pharm", "m.lib")):
        return "PG"
    if p.startswith(("b.", "bba", "bca", "bcom", "b com", "bpt", "mbbs", "bachelor")):
        return "UG"
    return ""


def apply_fee_filter(filt: dict) -> list:
    """Programme ids for a 'cheapest' or 'under N' question, over verified rows
    that have a full programme_total. Up to 6. Unconfirmed fees are not included."""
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
    return [r["programme_id"] for r in rows[:6]]
