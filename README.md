# SRHU Concierge

An admissions concierge for **Swami Rama Himalayan University** (SRHU), Dehradun,
for prospective students and parents. It answers questions about programmes,
admissions, fees, placements, campus life and why SRHU, grounded in the
university website and the 2027 brochures.

Built with Streamlit. Three views — a home grid of six domains, a per-domain
screen of popular questions, and a chat view. Answers come from GPT (if an
OpenAI key is set) or Gemini, constrained to a JSON answer contract and checked
in code before they reach the screen.

## Setup

```bash
python -m venv .venv
.venv/Scripts/activate          # Windows;  source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
streamlit run app.py
```

Set **one** API key, by environment variable, a local `.env`, or
`.streamlit/secrets.toml` (all git-ignored):

```
OPENAI_API_KEY=sk-...           # used if present
# or
GEMINI_API_KEY=...              # used if no OpenAI key
```

Without a key the UI runs but the chat replies that it isn't set up yet. Model
names live in `config.py` and are intentionally not changed here.

## How it fits together

| File | Role |
|---|---|
| `app.py` | Streamlit UI. All colours/fonts come from `theme.py`; it holds no hex of its own. Caps questions per session and length. |
| `theme.py` | The single source of brand colours and fonts (measured from srhu.edu.in). |
| `fees.py` | Fees and scholarships, built by code from the CSVs. The model is shown only ids; `fees.py` renders the amounts. |
| `qa_engine.py` | Routing, knowledge loading, the rules prompt, and putting the answer together. |
| `guard.py` | Decides which of the model's sentences may be shown. |
| `chat_format.py` | Lays out an answer in the chat bubble: section titles, points, notes and buttons. |
| `get_website_text.py` | Scrapes `pages.txt` into `knowledge/<domain>/*.txt`, removing fee/scholarship lines, hostel fees, faculty counts and the H-index. Writes no CSVs. |
| `tools/extract_brochures.py` | One-off: extracts programme text from the 2027 brochure PDFs (the PDFs are never committed). |
| `tools/check_fees.py` | By-hand: re-checks each priced fee row against its source and moves it to `hold` if an amount is gone. Never writes a new amount. |
| `knowledge/<domain>/*.txt` | Per-domain website text and `brochure_*.txt`. Only the sheets and school text a question needs are loaded. |
| `sheets/*.csv` | Authoritative facts: fees, scholarships, programmes, placements, dates, phd_seats, conflicts. Treat as source of truth. |
| `qa_data.json` | Home-grid copy and the pre-authored questions per domain. |

## How wrong numbers are kept out

1. **The model never sees a fee, scholarship percentage or package figure.**
2. **`fees.py` prints them from the sheets.** It works out from the question itself
   which course is meant, so it does not depend on the model. Fees, scholarships,
   packages, seats and eligibility for a named course, and the PhD deadline all
   work this way. If the question is only about fees, none of the model's text is
   shown. These answers still work when the AI service is down.
3. **`guard.py` checks everything else the model writes.** A sentence stays only if
   it has no money in it (in digits, English, Hindi or Hinglish) and every number
   in it is already in the loaded knowledge.

Fee status: `verified` and `single_source` show amounts. `hold` and `not_published`
never do. At startup a row whose status and amounts disagree is logged and shows
the fallback. To change a price, edit `sheets/fees.csv` by hand.

`tests/test_wrong_numbers.py` feeds the app false amounts in many forms. Add a case
there if you ever see a wrong number on screen.

## Refreshing the website text

```bash
python get_website_text.py      # re-scrape every page in pages.txt (1s between requests)
```

It removes fee tables, fee and scholarship lines, hostel fees, faculty counts, the
H-index and (on the Allied Healthcare page) course durations, drops boilerplate
that repeats across pages, and skips 2024/2025 content. It **never** writes the
CSVs or the `brochure_*.txt` files — those are the source of truth. On a page
failure the existing files are left unchanged. To add or move a page, edit
`pages.txt` — one line per page, `domain<space>url`.

## When a source disagrees, or a fee can't be confirmed

`sheets/conflicts.csv` records items where sources disagree, with both values and
their sources; it is **never** sent to the model. A fee that is unconfirmed is a
`hold` row (no amount) and a fee SRHU does not publish is `not_published`.

To confirm a held fee, edit its row in `sheets/fees.csv`: fill the amounts and set
`status` to `verified` (or `single_source` if only one source lists it). Run
`python tools/check_fees.py` any time to re-check priced rows against their
sources. It only ever moves a row **to** hold.

## Fonts

The site uses **DIN Pro**, a commercial font that we do **not** download from the
website. If you have a licence, drop these three files into `assets/fonts/`:

```
assets/fonts/dinpro_light.woff2
assets/fonts/dinpro.woff2
assets/fonts/dinpro_bold.woff2
```

`app.py` base64-embeds them automatically (the same way the logo is embedded).
They are git-ignored so the licensed font is never committed or redistributed.
**Without them**, the app falls back to **Barlow** (the closest free match) from
Google Fonts — no setup needed.

## Tests

```bash
python -m unittest discover -s tests
```

Tests never call an LLM or the network — the fee-table parser runs against saved
HTML in `tests/fixtures/`, and routing/knowledge/contrast run against the local
CSVs and `theme.py`.
