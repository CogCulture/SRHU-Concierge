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
| `qa_engine.py` | Routing, sparse knowledge loading, the rules prompt, and the code that scrubs model-written amounts. |
| `get_website_text.py` | Scrapes `pages.txt` into `knowledge/<domain>/*.txt`, removing fee/scholarship lines, hostel fees, faculty counts and the H-index. Writes no CSVs. |
| `tools/extract_brochures.py` | One-off: extracts programme text from the 2027 brochure PDFs (the PDFs are never committed). |
| `tools/check_fees.py` | By-hand: re-checks each priced fee row against its source and moves it to `hold` if an amount is gone. Never writes a new amount. |
| `knowledge/<domain>/*.txt` | Per-domain website text and `brochure_*.txt`. Only the sheets and school text a question needs are loaded. |
| `sheets/*.csv` | Authoritative facts: fees, scholarships, programmes, placements, dates, phd_seats, conflicts. Treat as source of truth. |
| `qa_data.json` | Home-grid copy and the pre-authored questions per domain. |

## Fees and scholarships are never written by the model

The model never sees a rupee amount or a scholarship percentage. It is given only
the **ids, names, aliases and conditions** from `sheets/fees.csv` and
`sheets/scholarships.csv`, it returns `fee_ids` / `scholarship_ids` (and an
optional `fee_filter` for "cheapest" questions), and `fees.py` renders the real,
checked numbers by `status`:

- `verified` / `single_source`: the regular, first-period and full-course lines.
- `hold`: "admissions is confirming this fee" — no number, ever.
- `not_published`: SRHU does not publish it — no number.

Any amount or percentage the model writes in its own prose is deleted unless it is
in `placements.csv` / `dates.csv` or the user typed it, and fees are never added
up for the user. At startup `fees.csv` is validated strictly (a `hold` row with an
amount, or a `regular_total` that isn't tuition + examination, logs a warning and
renders the fallback). To change a price, edit `sheets/fees.csv` by hand — nothing
regenerates it.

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
sources; it only ever moves a row **to** hold, so a wrong number cannot creep in.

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
