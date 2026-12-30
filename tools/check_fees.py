"""
Checks every priced row in sheets/fees.csv against the SRHU pages it came from.

    python tools/check_fees.py

Run it once a month, and before each admission season. It reads the fee tables on
source_1 and source_2 and compares whole numbers inside one table row, so 45,000
is never "found" inside 1,45,000 or in a phone number. If an amount has changed
or a page cannot be read, the row goes to `hold` and its amounts are cleared.
It never writes a new amount.
"""
import csv
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEES = os.path.join(HERE, "sheets", "fees.csv")
AMOUNT_COLS = ("tuition", "examination", "regular_total", "first_period_total", "programme_total")


def _number(s: str) -> str:
    return re.sub(r"[^\d]", "", s or "")


def fetch(url: str) -> list:
    """The page's table rows, each as a list of cell texts."""
    import requests
    from bs4 import BeautifulSoup
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=25)
    r.raise_for_status()
    soup = BeautifulSoup(r.content, "html.parser")
    return [[c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])] for tr in soup.find_all("tr")]


def _row_numbers(cells: list) -> set:
    return {n for c in cells for n in (_number(m) for m in re.findall(r"\d[\d,]*", c)) if len(n) >= 4}


def _one_row_has(table: list, amounts: list) -> bool:
    """True if a single table row contains every amount."""
    need = {a for a in amounts if a}
    return bool(need) and any(need <= _row_numbers(cells) for cells in table)


def _labelled(table: list, label: str, amount: str) -> bool:
    return any(cells and label in cells[0].lower() and amount in _row_numbers(cells) for cells in table)


def check_row(row: dict, fetch=fetch):
    """(changed, reason). Moves the row to hold if its amounts no longer match."""
    if row.get("status") not in ("verified", "single_source"):
        return False, ""
    n = {c: _number(row.get(c)) for c in AMOUNT_COLS}
    if not any(n.values()):
        return False, ""
    tables = []
    for url in (row.get("source_1"), row.get("source_2")):
        if not url:
            continue
        try:
            tables.append(fetch(url))
        except Exception as e:
            _to_hold(row)
            return True, f"{row['programme_id']}: could not read {url} ({e}) -> hold"

    problems = []
    if n["tuition"]:
        for col, label in (("tuition", "tuition"), ("examination", "examination")):
            if n[col] and not _labelled(tables[0], label, n[col]):
                problems.append(f"{col} {row[col]} is not in the fee table on source_1")
    totals = [n["regular_total"], n["first_period_total"], n["programme_total"]]
    if any(totals) and not _one_row_has(tables[-1], totals):
        problems.append("the totals are not together in one row of the admission page table")
    if problems:
        _to_hold(row)
        return True, f"{row['programme_id']}: {'; '.join(problems)} -> hold"
    return False, ""


def _to_hold(row: dict):
    row["status"] = "hold"
    for c in AMOUNT_COLS:
        row[c] = ""
    row["public_note"] = "Fee is being confirmed by SRHU admissions."


def main():
    with open(FEES, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, [dict(r) for r in reader]
    pages = {}

    def cached(url):
        if url not in pages:
            pages[url] = fetch(url)
        return pages[url]

    changes = [reason for row in rows for changed, reason in [check_row(row, cached)] if changed]
    print("\n".join(changes) or "Every priced row still matches SRHU's pages. Nothing changed.")
    if not changes:
        return
    with open(FEES, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"\nMoved {len(changes)} row(s) to hold. Confirm with SRHU, then enter the amounts by hand.")


if __name__ == "__main__":
    main()
