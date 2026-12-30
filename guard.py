"""Decides what the model is allowed to say.

fees.py prints every fee, scholarship, package, seat count and eligibility rule
from the sheets. This file handles the rest of the model's text. It does not try
to spot wrong amounts. It works the other way round: a sentence stays only if it
has no money in it and every number in it is already in the source text.
"""
import re

KNOWN_PHONES = ("+91-9720444666", "+91 9720444666", "919720444666", "9720444666")

MONEY = re.compile(
    r"₹|\brs\.?\s*\d|\brs\b|\binr\b|\brupees?\b|\brupa?i?y[ae]\w*|रुपय|रुपए|रुपये|रु\.|"
    r"\blakhs?\b|\blacs?\b|लाख|\bcrores?\b|करोड़|\bha[zj]a+rs?\b|हज़ार|हजार|"
    r"\bthousand\b|\d\s*k\b|\blpa\b|\bctc\b", re.I)
FEE_WORD = re.compile(
    r"\bfees?\b|\bcosts?\b|\btuition\b|\bcharges?\b|\bprices?\b|\bpay(s|ing|able)?\b|\bamount\b|"
    r"\binstal?ments?\b|\bkharch\w*|फीस|शुल्क|खर्च", re.I)
PERIOD = re.compile(
    r"\b(per|an?|each|every|har)\s+(semester|sem|year|month|annum|mahina|mahine|saal)\b|"
    r"\b(semester|yearly|monthly|annually)\b|प्रति|हर (सेमेस्टर|साल|महीन)", re.I)
AWARD = re.compile(r"scholarship|waiver|concession|discount|rebate|\boff\b|free-?ship|छात्रवृत्ति|छूट", re.I)
RANK = re.compile(r"\brank(ed|ing|s)?\b|\bnirf\b|cut-?offs?|percentile", re.I)
EDUCATION = re.compile(
    r"\bfees?\b|tuition|college|university|\bcourse|semester|\bseats?\b|package|placement|srhu|admission|"
    r"\b(b\.?tech|m\.?tech|bca|mca|bba|mba|b\.?sc|m\.?sc|b\.?com|mbbs|b\.?pharm|bpt|nursing|hostel|mess)\b|फीस|कॉलेज", re.I)
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
PERCENT = re.compile(r"\d+(?:\.\d+)?\s*(?:%|per ?cent|percent|प्रतिशत)", re.I)

# A full stop after these does not end a sentence.
_ABBR = r"(?<!\bB\.Sc)(?<!\bM\.Sc)(?<!\bB\.Tech)(?<!\bM\.Tech)(?<!\bB\.Com)(?<!\bB\.Pharm)(?<!\bM\.Pharm)" \
        r"(?<!\bB\.Des)(?<!\bM\.Ch)(?<!\bPh\.D)(?<!\bPharm\.D)(?<!\bOptom)(?<!\bHons)(?<!\bDr)(?<!\bMr)" \
        r"(?<!\bMs)(?<!\bMrs)(?<!\bProf)(?<!\bSt)(?<!\bNo)(?<!\bRs)(?<!\be\.g)(?<!\bi\.e)(?<!\betc)(?<!\bvs)"
_SPLIT = re.compile(_ABBR + r"([.!?।]+)(\s+)")


def _ascii_digits(text: str) -> str:
    return "".join(str(int(c)) if c.isdigit() and not c.isascii() else c for c in text or "")


def numbers(text: str) -> set:
    """Whole numbers as comparable strings: '1,10,000' and '110000' are the same."""
    out = set()
    for n in NUMBER.findall(_ascii_digits(text)):
        n = n.replace(",", "")
        out.add(n.rstrip("0").rstrip(".") if "." in n else (n.lstrip("0") or "0"))
    return out


def split_sentences(text: str) -> list:
    """[(sentence, separator)], so kept sentences can be joined back unchanged."""
    out, pos = [], 0
    for m in _SPLIT.finditer(text or ""):
        out.append((text[pos:m.end(1)], m.group(2)))
        pos = m.end()
    if pos < len(text or ""):
        out.append((text[pos:], ""))
    return out


def _value(n: str) -> float:
    try:
        return float(n)
    except ValueError:
        return 0.0


def _is_year(n: str) -> bool:
    return re.fullmatch(r"(19|20)\d\d", n) is not None


def sentence_ok(sentence: str, context_numbers: set, user_numbers: set,
                scope: str = "srhu", no_numbers: bool = False) -> bool:
    s = _ascii_digits(sentence)
    for p in KNOWN_PHONES:
        s = s.replace(p, " ")
    nums = numbers(s)

    if scope == "general":
        # General knowledge can use its own numbers, but never rupee amounts, or the
        # fees, seats or rankings of any college.
        big = any(_value(n) >= 1000 and not _is_year(n) for n in nums)
        if MONEY.search(s) or EDUCATION.search(s) and (nums and PERIOD.search(s) or big):
            return False
        if big and (PERIOD.search(s) or FEE_WORD.search(s)):
            return False
        if EDUCATION.search(s) and any(_value(n) >= 100 and not _is_year(n) for n in nums):
            return False
        if AWARD.search(s) and PERCENT.search(s):
            return False
        return not (RANK.search(s) and nums)

    if MONEY.search(s):
        return False
    if no_numbers and (nums or PERCENT.search(s)):
        return False
    if AWARD.search(s) and PERCENT.search(s):
        return False
    for n in nums:
        big = _value(n) >= 1000 and not _is_year(n)
        if big and (FEE_WORD.search(s) or PERIOD.search(s)):
            return False
        if _value(n) >= 100 and not _is_year(n) and re.search(r"\b(per|a|each|every|har)\s+(month|semester|sem|year)\b", s, re.I):
            return False
        if n in context_numbers:
            continue
        if n in user_numbers and not big:
            continue
        return False
    return True


def clean(text: str, context: str, user_text: str = "", scope: str = "srhu", no_numbers: bool = False) -> str:
    if not text:
        return ""
    ctx, usr = numbers(context), numbers(user_text)
    kept = "".join(s + sep for s, sep in split_sentences(text)
                   if sentence_ok(s, ctx, usr, scope, no_numbers))
    return re.sub(r"[ \t]{2,}", " ", kept).strip()
