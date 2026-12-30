"""
Re-check every priced row in sheets/fees.csv against its own source pages.

Run by hand:   python tools/check_fees.py

For each verified or single_source row it fetches source_1 (and source_2 if
present) and looks for the stored amounts on the page. If an amount can no longer
be found, or a page cannot be read, the row is set to `hold` and its amounts are
cleared, and the change is printed. This tool NEVER writes a new amount by
itself - it only ever moves a row to hold for a human to re-confirm.

Needs: requests, beautifulsoup4.
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEES = os.path.join(HERE, "sheets", "fees.csv")
AMOUNT_COLS = ("tuition", "examination", "regular_total", "first_period_total", "programme_total")


def _digits(s: str) -> str:
    return re.sub(r"[^\d]", "", s or "")


def fetch(url: str) -> str:
    import requests
    from bs4 import BeautifulSoup
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=25)
    r.raise_for_status()
    return BeautifulSoup(r.content, "html.parser").get_text(" ", strip=True)


def check_row(row: dict, fetch=fetch):
    """(changed, reason). Mutates `row` to hold + cleared amounts if a stored
    amount is no longer on its source page, or a source cannot be read."""
    if row.get("status") not in ("verified", "single_source"):
        return False, ""
    stored = {c: _digits(row.get(c)) for c in AMOUNT_COLS if _digits(row.get(c))}
    if not stored:
        return False, ""

    sources = [row.get("source_1"), row.get("source_2")]
    pages = []
    for url in sources:
        if not url:
            continue
        try:
            pages.append(_digits(fetch(url)))
        except Exception as e:
            _to_hold(row)
            return True, f"{row['programme_id']}: could not read {url} ({e}) -> hold"
    if not pages:
        return False, ""

    missing = [f"{c}={row[c]}" for c, d in stored.items() if not any(d in p for p in pages)]
    if missing:
        _to_hold(row)
        return True, f"{row['programme_id']}: no longer on source: {', '.join(missing)} -> hold"
    return False, ""


def _to_hold(row: dict):
    row["status"] = "hold"
    for c in AMOUNT_COLS:
        row[c] = ""
    row["public_note"] = "Fee is being re-confirmed by SRHU admissions."


def main():
    with open(FEES, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = [dict(r) for r in reader]

    changes = []
    for row in rows:
        changed, reason = check_row(row)
        if changed:
            changes.append(reason)
            print(reason)

    if not changes:
        print("All priced rows still match their sources. Nothing changed.")
        return
    with open(FEES, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"\nMoved {len(changes)} row(s) to hold and cleared their amounts. "
          "Re-confirm with admissions, then set the amount and status by hand.")


if __name__ == "__main__":
    main()
