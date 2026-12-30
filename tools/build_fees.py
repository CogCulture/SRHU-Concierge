"""
Builds sheets/fees.csv from sheets/fees_website.csv (the scraped fee tables),
then adds:
  - status=conflict on every Himalayan College of Nursing row (the website and
    the course pages disagree on per-semester vs per-year for all nursing
    tuition, examination and hostel amounts - see sheets/conflicts.csv),
  - a computed "Total Tuition" row per course (per-semester tuition x number of
    semesters), only where the duration is not itself disputed, so the model
    never has to do fee arithmetic,
  - status=not_published rows for fees SRHU does not publish on the pages scraped.

Run after get_website_text.py:  python tools/build_fees.py
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEETS = os.path.join(HERE, "sheets")
COLS = ["school", "programme", "duration", "fee_head", "frequency",
        "category", "amount_inr", "status", "source_url", "copied_on"]

# Durations the website fee tables state but that its own course listings
# contradict; totals are not computed for these (see conflicts.csv).
DURATION_DISPUTED = ("BASLP", "Pharmaceutical Chemistry")


def indian_format(n: int) -> str:
    s = str(int(n))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
    return head + "," + tail


def main():
    src = os.path.join(SHEETS, "fees_website.csv")
    if not os.path.exists(src):
        sys.exit("sheets/fees_website.csv not found - run get_website_text.py first")
    rows = [dict(r) for r in csv.DictReader(open(src, encoding="utf-8-sig"))]

    out = []
    for r in rows:
        r = {c: r.get(c, "") for c in COLS}
        # CLIM rows came through with an empty school before the mapping fix.
        if not r["school"] and "Lib" in r["programme"]:
            r["school"] = "Centre for Library & Information Management"
        # All nursing amounts are disputed (per-semester vs per-year).
        if r["school"] == "Himalayan College of Nursing":
            r["status"] = "conflict"
        out.append(r)

    # Computed total tuition per course (per-semester tuition x semesters).
    copied = rows[0]["copied_on"] if rows else ""
    for r in rows:
        if not (r["fee_head"].startswith("Tuition") and "Semester" in r["frequency"]):
            continue
        if r["school"] == "Himalayan College of Nursing":
            continue  # nursing tuition is a conflict; no total
        if any(d.lower() in r["programme"].lower() for d in DURATION_DISPUTED):
            continue  # duration disputed; no total
        m = re.match(r"(\d+)", r["duration"])
        amt = re.sub(r"[^\d]", "", r["amount_inr"])
        if not m or not amt:
            continue
        semesters = int(m.group(1)) * 2
        total = int(amt) * semesters
        out.append({
            "school": r["school"], "programme": r["programme"], "duration": r["duration"],
            "fee_head": "Total Tuition (computed)", "frequency": "Full programme",
            "category": f"{semesters} semesters x per-semester tuition",
            "amount_inr": indian_format(total), "status": "ok",
            "source_url": "", "copied_on": copied,
        })

    # Fees SRHU does not publish on the scraped pages.
    not_published = [
        ("Himalayan Institute of Medical Sciences", "MBBS"),
        ("Himalayan Institute of Medical Sciences", "MD / MS"),
        ("Himalayan Institute of Medical Sciences", "DM / M.Ch."),
        ("School of Pharmaceutical Sciences", "Pharm.D."),
        ("School of Pharmaceutical Sciences", "M.Pharm."),
        ("Allied Healthcare (HIMS)", "Professional Diploma in Clinical Psychology"),
    ]
    for school, prog in not_published:
        out.append({
            "school": school, "programme": prog, "duration": "",
            "fee_head": "Tuition Fee", "frequency": "", "category": "",
            "amount_inr": "", "status": "not_published", "source_url": "", "copied_on": copied,
        })

    dst = os.path.join(SHEETS, "fees.csv")
    with open(dst, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(out)
    conflicts = sum(1 for r in out if r["status"] == "conflict")
    totals = sum(1 for r in out if r["fee_head"].startswith("Total Tuition"))
    print(f"wrote {len(out)} rows to sheets/fees.csv "
          f"({conflicts} conflict, {totals} computed totals, {len(not_published)} not_published)")


if __name__ == "__main__":
    main()
