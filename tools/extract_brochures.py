"""
One-off: extract the text of the 2027 SRHU brochure PDFs into brochures_text/.

The PDFs (~235 MB across 7 files) are NOT part of the repo and must never be
committed. This reads them from a local folder and writes one .txt per brochure,
page by page, which is the committable provenance behind sheets/programmes.csv,
sheets/placements.csv and the conflict notes. The school for any fact is taken
from the brochure FILENAME, never from the text (some brochure covers mislabel
their own school).

Usage:
    python tools/extract_brochures.py "C:\\path\\to\\SRHU-7 College Brochure 2026"

Requires pymupdf (pip install pymupdf).
"""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "brochures_text")

# Brochure filename stem -> the school it belongs to (the authority, not the text).
FILE_SCHOOL = {
    "SST": "School of Science & Technology",
    "SMS": "School of Management Studies",
    "SBS": "School of Biosciences",
    "SPS": "School of Pharmaceutical Sciences",
    "SYS": "School of Yoga Sciences",
    "HCN": "Himalayan College of Nursing",
    "Prospectus": "SRHU (all schools; MBBS/MD-MS/DM-MCh and allied health are here, not in a college brochure)",
}


def school_for(filename: str) -> str:
    up = filename.upper()
    for stem, school in FILE_SCHOOL.items():
        if stem.upper() in up:
            return school
    return "Unknown (set from filename)"


def main():
    if len(sys.argv) < 2:
        sys.exit('Pass the brochure folder, e.g.\n'
                 '  python tools/extract_brochures.py "C:\\Users\\me\\Downloads\\SRHU-7 College Brochure 2026"')
    src = sys.argv[1]
    try:
        import pymupdf
    except ImportError:
        sys.exit("pymupdf is required: pip install pymupdf")

    os.makedirs(OUT, exist_ok=True)
    pdfs = sorted(f for f in os.listdir(src) if f.lower().endswith(".pdf"))
    if not pdfs:
        sys.exit(f"No PDFs found in {src}")

    for fn in pdfs:
        doc = pymupdf.open(os.path.join(src, fn))
        stem = os.path.splitext(fn)[0]
        dst = os.path.join(OUT, stem + ".txt")
        with open(dst, "w", encoding="utf-8") as f:
            f.write(f"SOURCE BROCHURE: {fn}\nSCHOOL (from filename): {school_for(fn)}\n")
            for i, page in enumerate(doc):
                f.write(f"\n\n===== PAGE {i + 1} =====\n")
                f.write(page.get_text("text"))
        print(f"{fn:45} {doc.page_count:>3} pages -> brochures_text/{stem}.txt")
        doc.close()

    print(f"\nDone. Text written to {OUT} (commit the text, never the PDFs).")


if __name__ == "__main__":
    main()
