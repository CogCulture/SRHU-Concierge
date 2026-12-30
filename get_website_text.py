"""
Copies the text of the pages listed in pages.txt into knowledge/<domain>/*.txt.

Fees, scholarships and a few other numbers do NOT belong in the website text -
they live in the authoritative CSVs under sheets/ (fees.csv, scholarships.csv)
and in the brochure_*.txt files. So this script, as it scrapes, removes:

  - every fee table (the whole <table>), and any line that states a fee amount,
  - scholarship sections and any scholarship-percentage line,
  - hostel fees,
  - faculty counts and the research H-index,
  - course durations on the Allied Healthcare page (its own listing disputes the
    fee-table durations).

It also drops boilerplate that repeats across pages, and skips 2024/2025 content.
pages.txt format is one page per line: domain<space>url. On a page failure the
existing files are left unchanged, and there is a 1-second pause between requests.

It NEVER writes the CSVs or the brochure_*.txt files - those are the source of
truth and are edited by hand.
"""
import os
import re
import time
from datetime import date
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

FOLDER = os.path.dirname(os.path.abspath(__file__))
HEADERS = {"User-Agent": "Mozilla/5.0"}

# A line is dropped if it matches any of these.
RUPEE_ROW = re.compile(r"₹|\bINR\b|\bRs\.?\b|\d[\d,]{3,}")            # any fee amount
SCHOLARSHIP = re.compile(r"scholarship|tuition fee waiver|concession|merit[- ]cum[- ]means|freeship",
                         re.I)
SCHOLARSHIP_PCT = re.compile(
    r"\d+\s*%\s*(in\s+)?(ug|pg)|(ug|pg)\s*[:\-].{0,25}\d+\s*%|up to \d+\s*%|\d+\s*%.{0,25}tuition|"
    r"waiver|first-year tuition", re.I)
HOSTEL_FEE = re.compile(r"hostel.{0,40}(₹|\brs\b|\d[\d,]{2,})|(₹|\brs\b|\d[\d,]{2,}).{0,20}hostel", re.I)
H_INDEX = re.compile(r"h-?\s?index", re.I)
FACULTY_COUNT = re.compile(r"\d+\+?\s*(faculty|teaching staff)|faculty members?\s*[:\-]?\s*\d", re.I)
OLD_SESSION = re.compile(r"\b2024\b|\b2025\b|admission open for 2025", re.I)
DURATION_LINE = re.compile(r"^\d+(\s*\+\s*\d+)?\s*(years?|yrs?)$", re.I)
NUMBER_LINE = re.compile(r"^\d[\d,]*\+?$")


def path(name: str) -> str:
    return os.path.join(FOLDER, name)


def read_pages() -> list:
    out = []
    with open(path("pages.txt"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            if len(parts) == 2 and parts[1].startswith("http"):
                out.append((parts[0], parts[1]))
    return out


def slug_for(url: str) -> str:
    s = url.rstrip("/").rsplit("/", 1)[-1] or "index"
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def page_soup(url: str):
    response = requests.get(url, headers=HEADERS, timeout=25)
    response.raise_for_status()
    return BeautifulSoup(response.content, "html.parser")


def _drop_stat_pairs(lines: list) -> list:
    """Scraped stat blocks put the number on its own line above its label, e.g.
    '67' then 'University h-Index'. Drop both halves of a forbidden stat."""
    drop = set()
    for i, line in enumerate(lines):
        nxt = lines[i + 1].lower() if i + 1 < len(lines) else ""
        if NUMBER_LINE.match(line) and (H_INDEX.search(nxt) or re.search(r"\bfaculty\b", nxt)):
            drop.add(i)
            drop.add(i + 1)
    return [ln for i, ln in enumerate(lines) if i not in drop]


def clean_text(soup, url: str, drop_durations: bool) -> str:
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "table"]):
        tag.decompose()  # tables (fee tables) go entirely
    for a in soup.find_all("a", href=True):
        target = urljoin(url, a["href"])
        if target.startswith(("http", "tel:", "mailto:")) and not a["href"].startswith("#"):
            a.append(f" [link: {target}]")

    lines = []
    for raw in soup.get_text("\n", strip=True).split("\n"):
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        if RUPEE_ROW.search(line) and not low.startswith("tel"):
            continue
        if SCHOLARSHIP.search(line) or SCHOLARSHIP_PCT.search(line):
            continue
        if HOSTEL_FEE.search(line):
            continue
        if H_INDEX.search(line) or FACULTY_COUNT.search(line):
            continue
        if OLD_SESSION.search(line):
            continue
        if drop_durations and DURATION_LINE.match(line):
            continue
        lines.append(line)
    return "\n".join(_drop_stat_pairs(lines))


# Minimum marks that differ between the website and the prospectus. Until SRHU
# confirms them, the number is replaced. sheets/programmes.csv holds the rest.
TBC = "minimum marks to be confirmed by SRHU admissions"
_MARKS = r"(?:with |obtained )?(?:at least |a |an aggregate of )?(?:minimum |min\.? )?(?:of )?\d{2}\s*%(?: aggregate)? ?(?:marks|aggregate)?(?: in aggregate)?(?: or equivalent CGPA)?(?: \(\d{2}% for [^)]*\))?"
HELD_MARKS = {
    "school-of-biosciences": re.compile(r"^(10\+2 with Science|B\.Sc\. ).*\d{2}\s*%"),
    "school-of-management-studies": re.compile(r"10\+2.*\d{2}\s*%"),
    "school-of-science-technology": re.compile(r"Bachelor.s Degree in Engineering.*\d{2}\s*%"),
    "school-of-pharmaceutical-sciences": re.compile(r"Diploma in Pharmacy.*\d{2}\s*%"),
}


def hold_marks(text: str, slug: str) -> str:
    """Replaces a disputed minimum percentage with 'to be confirmed'."""
    rule = HELD_MARKS.get(slug.replace("_", "-"))
    if not rule:
        return text
    return "\n".join(re.sub(_MARKS, TBC, ln, count=1) if rule.search(ln) else ln for ln in text.split("\n"))


def _lines(text: str) -> list:
    return [ln.strip() for ln in text.split("\n") if ln.strip()]


def main():
    pages = read_pages()
    results, failed = [], []
    today = f"{date.today():%d %B %Y}"

    for domain, url in pages:
        try:
            soup = page_soup(url)
            text = clean_text(soup, url, drop_durations="allied-healthcare-programs" in url)
            if len(text.split()) < 60:
                raise ValueError("very little text found")
            results.append((domain, url, text))
            print(f"OK      {len(text.split()):>6} words  {domain:<12} {url}")
        except Exception as e:
            failed.append(url)
            print(f"FAILED  {url}  ({e})")
        time.sleep(1)

    if not results:
        print("Nothing was copied, so the knowledge files were left unchanged.")
        return

    # Drop lines that repeat on more than half the pages (menus, quick links).
    seen = {}
    for _, _, text in results:
        for ln in set(_lines(text)):
            seen[ln] = seen.get(ln, 0) + 1
    threshold = len(results) / 2
    common = {ln for ln, n in seen.items() if n > threshold and len(ln) > 30}

    per_domain = {}
    for domain, url, text in results:
        body = "\n".join(ln for ln in _lines(text) if ln not in common)
        body = hold_marks(body, slug_for(url))
        folder = path(os.path.join("knowledge", domain))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, slug_for(url) + ".txt"), "w", encoding="utf-8") as f:
            f.write(f"LINK: {url}\nCOPIED ON: {today}\n\n{body}\n")
        per_domain[domain] = per_domain.get(domain, 0) + len(body.split())

    print("\nWord count per domain (website text only):")
    for d, n in sorted(per_domain.items()):
        print(f"  {d:<12} {n:>6} words")
    print(f"\nDropped {len(common)} boilerplate lines. Saved {len(results)} of {len(pages)} pages. "
          f"Failed: {len(failed)}")
    for u in failed:
        print("  FAILED:", u)


if __name__ == "__main__":
    main()
