"""
Copies the text of the pages listed in pages.txt into knowledge/<domain>/*.txt,
and pulls every fee table into sheets/fees.csv.

pages.txt format, one page per line:   domain<space>url

Three things the old GMR script did not do, handled here:
  1. Fee tables are expanded span-by-span into a real grid and written to
     fees.csv as one row per course per fee head, then removed from the page
     text (so the chatbot never sees a flattened, course-less list of amounts).
  2. Boilerplate that repeats on most pages (leadership profiles, quick links)
     is dropped: any text block appearing on more than half the pages is cut.
  3. Old-session content (2024/2025 prospectus links, "Admission Open For 2025"
     banners) is skipped.

Fee and scholarship numbers are additionally stripped from the saved page text,
because those belong in the CSVs where load_info() can blank the disputed ones.
On a page failure the existing files are left unchanged, and there is a 1-second
pause between requests.

The grid/table functions are importable and unit-tested (see tests/).
"""
import csv
import os
import re
import time
from datetime import date
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

FOLDER = os.path.dirname(os.path.abspath(__file__))
HEADERS = {"User-Agent": "Mozilla/5.0"}

# Which school a fee table on a given page belongs to. Keyed by a substring of
# the URL path. The school is set from the page, never guessed from the table.
PAGE_SCHOOL = {
    "school-of-science-technology": "School of Science & Technology",
    "school-of-management-studies": "School of Management Studies",
    "school-of-biosciences": "School of Biosciences",
    "school-of-pharmaceutical-sciences": "School of Pharmaceutical Sciences",
    "school-of-yoga-science": "School of Yoga Sciences",
    "himalayan-college-of-nursing": "Himalayan College of Nursing",
    "allied-healthcare-programs": "Allied Healthcare (HIMS)",
    "admission-in-himalayan-institute-of-medical-sciences": "Himalayan Institute of Medical Sciences",
    "b-sc-nursing": "Himalayan College of Nursing",
    "p-b-b-sc-nursing": "Himalayan College of Nursing",
    "m-sc-nursing": "Himalayan College of Nursing",
    "centre-for-library-and-information-management": "Centre for Library & Information Management",
}

RUPEE_ROW = re.compile(r"(₹|\bINR\b|\bRs\.?\b|\d[\d,]{3,})")
SCHOLARSHIP_WORD = re.compile(r"scholarship|tuition fee waiver|concession|merit[- ]cum[- ]means", re.I)
OLD_SESSION = re.compile(r"2024|2025|admission open for 2025", re.I)


def path(name: str) -> str:
    return os.path.join(FOLDER, name)


def indian_format(n: int) -> str:
    """12,34,567 style grouping for a plain integer."""
    s = str(int(n))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
    return head + "," + tail


# ── Table grid expansion ────────────────────────────────────────
def expand_grid(table) -> list:
    """Expands a BeautifulSoup <table> into a dense 2D list of strings, resolving
    every colspan/rowspan so each merged cell's text sits in its top-left slot and
    the slots it spans are empty strings. This is what lets a fee table with
    merged headers be read column by column."""
    rows = table.find_all("tr")
    grid, occupied = {}, set()
    for ri, tr in enumerate(rows):
        ci = 0
        for cell in tr.find_all(["td", "th"]):
            while (ri, ci) in occupied:
                ci += 1
            cs = int(cell.get("colspan") or 1)
            rs = int(cell.get("rowspan") or 1)
            text = cell.get_text(" ", strip=True)
            for dr in range(rs):
                for dc in range(cs):
                    occupied.add((ri + dr, ci + dc))
                    grid[(ri + dr, ci + dc)] = text if (dr == 0 and dc == 0) else ""
            ci += cs
    if not occupied:
        return []
    ncol = max(c for _, c in occupied) + 1
    return [[grid.get((r, c), "") for c in range(ncol)] for r in range(len(rows))]


def _find_row(grid, needle: str):
    needle = needle.lower()
    for i, row in enumerate(grid):
        if row and needle in (row[0] or "").lower():
            return i
    return None


def parse_fee_table(table, school: str = "", source_url: str = "", copied_on: str = "") -> list:
    """Reads one fee table into a list of fee dicts, one per course per fee head.

    Handles two layouts found on srhu.edu.in:
      A. Course-as-columns (school pages): a "Fee Category" header row names the
         courses across the top, a duration row and an "INR" row follow, then one
         data row per fee head (fee head in col 0, frequency in col 1, amounts in
         the course columns).
      B. Course-as-rows (HIMS admission page): a "Programmes" header with a
         "Total Fee" column; one row per course.

    Returns [] for any table that is not a fee table."""
    grid = expand_grid(table)
    if not grid:
        return []
    header0 = " ".join(grid[0]).lower()

    # ── Layout B: programmes down the side, a Total Fee column ──
    if "programme" in (grid[0][0] or "").lower() and "total fee" in header0:
        cols = [c.lower() for c in grid[0]]
        def idx(name):
            for i, c in enumerate(cols):
                if name in c:
                    return i
            return None
        i_dur, i_total = idx("duration"), idx("total")
        i_first = idx("i year") or idx("1st")
        rows = []
        for r in grid[1:]:
            prog = r[0].strip()
            if not prog or not r[i_total].strip():
                continue
            amt = re.sub(r"[^\d]", "", r[i_total])
            if not amt:
                continue
            dur = (r[i_dur].strip() + " Years") if i_dur is not None and r[i_dur].strip() else ""
            rows.append({
                "school": school, "programme": prog, "duration": dur,
                "fee_head": "Total Fee", "frequency": "Full programme",
                "category": "General", "amount_inr": indian_format(amt),
                "status": "ok", "source_url": source_url, "copied_on": copied_on,
            })
        return rows

    # ── Layout A: fee categories down the side, courses across the top ──
    cat_row = _find_row(grid, "fee category")
    if cat_row is None:
        return []
    course_names = grid[cat_row]
    dur_row = grid[cat_row + 1] if cat_row + 1 < len(grid) else []
    # First data row = first row after cat_row whose col1 looks like a frequency.
    freq_words = ("per semester", "one time", "per course", "per year", "per month", "half yearly")
    data_start = cat_row + 1
    for i in range(cat_row + 1, len(grid)):
        if (grid[i][1] or "").strip().lower() in freq_words:
            data_start = i
            break
    rows = []
    ncol = len(course_names)
    for i in range(data_start, len(grid)):
        r = grid[i]
        fee_head = (r[0] or "").strip()
        freq = (r[1] or "").strip()
        if not fee_head or freq.lower() not in freq_words:
            continue
        for ci in range(2, ncol):
            prog = (course_names[ci] or "").strip()
            amount = (r[ci] or "").strip()
            if not prog or not re.search(r"\d", amount):
                continue
            dur = (dur_row[ci] or "").strip() if ci < len(dur_row) else ""
            rows.append({
                "school": school, "programme": prog, "duration": dur.strip("()"),
                "fee_head": fee_head, "frequency": freq, "category": "General",
                "amount_inr": amount, "status": "ok",
                "source_url": source_url, "copied_on": copied_on,
            })
    return rows


# ── Page text extraction ────────────────────────────────────────
def page_soup(url: str):
    response = requests.get(url, headers=HEADERS, timeout=25)
    response.raise_for_status()
    return BeautifulSoup(response.content, "html.parser")


def clean_text(soup, url: str) -> str:
    """Page text with tables already removed, menus/footers gone, links kept
    inline, and fee/scholarship/old-session lines dropped."""
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer"]):
        tag.decompose()
    for a in soup.find_all("a", href=True):
        target = urljoin(url, a["href"])
        if target.startswith(("http", "tel:", "mailto:")) and not a["href"].startswith("#"):
            a.append(f" [link: {target}]")
    lines = []
    for raw in soup.get_text("\n", strip=True).split("\n"):
        line = raw.strip()
        if not line:
            continue
        if RUPEE_ROW.search(line) and not line.lower().startswith("tel"):
            continue  # fee numbers live in the CSVs, not the prompt text
        if SCHOLARSHIP_WORD.search(line):
            continue
        if OLD_SESSION.search(line):
            continue
        lines.append(line)
    return "\n".join(lines)


def _lines(text: str) -> list:
    return [ln.strip() for ln in text.split("\n") if ln.strip()]


# ── Main scrape ─────────────────────────────────────────────────
def read_pages() -> list:
    """[(domain, url)] from pages.txt, ignoring blanks and comments."""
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


def school_for(url: str) -> str:
    for key, name in PAGE_SCHOOL.items():
        if key in url:
            return name
    return ""


def slug_for(url: str) -> str:
    s = url.rstrip("/").rsplit("/", 1)[-1] or "index"
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def main():
    pages = read_pages()
    results = []   # (domain, url, text)
    fee_rows = []
    failed = []
    today = f"{date.today():%d %B %Y}"

    for domain, url in pages:
        try:
            soup = page_soup(url)
            for table in soup.find_all("table"):
                fee_rows.extend(parse_fee_table(table, school_for(url), url, today))
                table.decompose()  # remove the table so its amounts never hit the text
            text = clean_text(soup, url)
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

    # Drop boilerplate lines that appear on more than half the pages (repeated
    # leadership profiles, quick links and menus). Short lines are left alone so a
    # genuinely shared short fact isn't cut; only substantial repeated lines go.
    seen = {}
    for _, _, text in results:
        for ln in set(_lines(text)):
            seen[ln] = seen.get(ln, 0) + 1
    threshold = len(results) / 2
    common = {ln for ln, n in seen.items() if n > threshold and len(ln) > 30}

    # Write one file per page under knowledge/<domain>/.
    per_domain = {}
    for domain, url, text in results:
        kept = [ln for ln in _lines(text) if ln not in common]
        body = "\n".join(kept)
        folder = path(os.path.join("knowledge", domain))
        os.makedirs(folder, exist_ok=True)
        fname = os.path.join(folder, slug_for(url) + ".txt")
        with open(fname, "w", encoding="utf-8") as f:
            f.write(f"LINK: {url}\nCOPIED ON: {today}\n\n{body}\n")
        per_domain.setdefault(domain, 0)
        per_domain[domain] += len(body.split())

    # Merge fee tables into sheets/fees.csv (scraped rows replace earlier scraped
    # rows for the same pages; manual/brochure rows elsewhere are kept by hand).
    if fee_rows:
        os.makedirs(path("sheets"), exist_ok=True)
        cols = ["school", "programme", "duration", "fee_head", "frequency",
                "category", "amount_inr", "status", "source_url", "copied_on"]
        with open(path(os.path.join("sheets", "fees_website.csv")), "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(fee_rows)
        print(f"\nWrote {len(fee_rows)} fee rows to sheets/fees_website.csv")

    print("\nWord count per domain:")
    for d, n in sorted(per_domain.items()):
        print(f"  {d:<12} {n:>6} words")
    print(f"\nDropped {len(common)} boilerplate lines that repeated across pages.")
    print(f"Saved {len(results)} of {len(pages)} pages. Failed: {len(failed)}")
    for u in failed:
        print("  FAILED:", u)


if __name__ == "__main__":
    main()
