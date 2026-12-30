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
| `app.py` | Streamlit UI. All colours/fonts come from `theme.py`; it holds no hex of its own. |
| `theme.py` | The single source of brand colours and fonts (measured from srhu.edu.in). |
| `qa_engine.py` | Routing, domain-scoped knowledge loading, the rules prompt, and the code checks on the model's answer. |
| `get_website_text.py` | Scrapes the pages in `pages.txt` into `knowledge/<domain>/*.txt` and pulls fee tables into `sheets/fees_website.csv`. |
| `tools/build_fees.py` | Builds the curated `sheets/fees.csv` from the scrape (marks conflicts, computes totals, adds not-published rows). |
| `tools/extract_brochures.py` | One-off: extracts programme/fee text from the 2027 brochure PDFs (the PDFs are never committed). |
| `knowledge/<domain>/*.txt` | Per-domain page text. Only the domains a question touches are loaded. |
| `sheets/*.csv` | Structured facts: programmes, fees, scholarships, placements, dates, conflicts. |
| `qa_data.json` | Home-grid copy and the pre-authored questions per domain. |

## Refreshing the website text

```bash
python get_website_text.py      # re-scrape every page in pages.txt (1s between requests)
python tools/build_fees.py      # rebuild sheets/fees.csv from the fresh scrape
```

`get_website_text.py` expands each fee table's colspan/rowspan into a real grid,
writes one CSV row per course per fee head, then removes the table (and any
fee/scholarship line) from the saved page text so numbers live only in the CSVs.
It drops boilerplate lines that repeat across pages, and skips 2024/2025 content.
On a page failure the existing files are left unchanged.

To add or move a page, edit `pages.txt` — one line per page, `domain<space>url`.

## Conflicts: how disputed numbers are handled

Some sources disagree (for example the nursing pages list the same tuition as
"per semester" in one place and "per year" in another). Every such item is:

1. recorded in `sheets/conflicts.csv` with **both** values and their sources
   (this file is **never** sent to the model), and
2. flagged `status=conflict` on its row in `fees.csv` / `scholarships.csv`.

At load time `qa_engine.load_info()` replaces the value of every `conflict` row
with **"To be confirmed by SRHU admissions"**, so the model never sees a disputed
number. Fees SRHU does not publish are rows with `status=not_published`.

### Clearing a conflict once SRHU confirms it

When SRHU confirms the correct value:

1. In the relevant CSV (`sheets/fees.csv` or `sheets/scholarships.csv`), find the
   row(s) for that item, set the correct `amount_inr` / `benefit`, and change
   `status` from `conflict` to `ok`.
2. Delete the matching row from `sheets/conflicts.csv`.
3. If it is a tuition row with a now-confirmed duration, re-run
   `python tools/build_fees.py` so its computed total is regenerated.

That's all — `load_info()` stops blanking it automatically once `status` is `ok`.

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
