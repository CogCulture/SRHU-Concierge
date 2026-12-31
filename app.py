"""
SRHU Concierge — Swami Rama Himalayan University admissions assistant.
Navy-and-blue concierge UI with a domain home grid and an interactive chat view,
for prospective students and parents. Colours and fonts come from theme.py.
"""

import base64
import os
import html
import time
import streamlit as st
from qa_engine import (
    find_best_answer,
    get_bot_config,
    get_domain_questions,
    check_limits,
    DEFAULT_FOLLOWUPS,
)
from chat_format import answer_html, question_html
from config import PAGE_TITLE, MAX_QUESTION_CHARS
import theme as T

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Load fees.csv strictly at startup: log any row whose status and amounts
# disagree (render_fee shows a safe fallback for those rows).
import fees as _fees
for _problem in _fees.validate_all():
    print("[startup] fees.csv problem:", _problem)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Page Config (must be first Streamlit call)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
st.set_page_config(
    page_title=PAGE_TITLE,
    page_icon="✨",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Session State Init
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
if "messages" not in st.session_state:
    st.session_state.messages = []
if "bot_config" not in st.session_state:
    st.session_state.bot_config = get_bot_config()
if "view" not in st.session_state:
    st.session_state.view = "answer" if st.session_state.messages else "home"
if "domain" not in st.session_state:
    st.session_state.domain = None
if "question" not in st.session_state:
    st.session_state.question = None

bot_config = st.session_state.bot_config
BOT_SUBTITLE = bot_config.get("subtitle", "Ask me anything about studying here.")
WELCOME_MSG = bot_config.get(
    "welcome_message",
    "Hello! I'm the SRHU Concierge. Ask me anything about programmes, admissions, fees or campus life.",
)

ADMISSIONS_PHONE = "+91-9720444666"
ADMISSIONS_PHONE_TEL = "tel:+919720444666"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SVG & Data-URI Helpers
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def _svg_uri(svg: str) -> str:
    encoded = base64.b64encode(svg.strip().encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


# Thin wave that caps the flat navy header. Its fill matches the surface directly
# below it (the shell), and its stroke is an SVG gradient from BLUE to MAGENTA -
# the site's signature accent. Rendered as an <img> on a data URI, not an inline
# <svg>: st.html() sanitises with DOMPurify's HTML-only profile, which strips raw
# <svg>/<path> nodes outright.
HEADER_WAVE_URI = _svg_uri(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 390 20" preserveAspectRatio="none">'
    '<defs><linearGradient id="hw" x1="0" y1="0" x2="1" y2="0">'
    f'<stop offset="0" stop-color="{T.BLUE}"/><stop offset="1" stop-color="{T.MAGENTA}"/>'
    '</linearGradient></defs>'
    f'<path d="M0 10 Q 98 0 195 9 T 390 6 L390 20 L0 20Z" fill="{T.SURFACE}"/>'
    '<path d="M0 10 Q 98 0 195 9 T 390 6" fill="none" stroke="url(#hw)" stroke-width="1.6" opacity=".9"/>'
    '</svg>'
)
HEADER_WAVE_HTML = f'<img class="srhu-header-wave" src="{HEADER_WAVE_URI}" alt="" aria-hidden="true">'

# Subtle bottom-right canvas wave, a very light TINT version (was champagne cream).
CANVAS_WAVE_SVG = _svg_uri(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 220" preserveAspectRatio="none">'
    f'  <path d="M120,220 C240,190 340,105 500,80 L500,220 Z" fill="{T.TINT}" fill-opacity="0.6"/>'
    f'  <path d="M230,220 C330,188 400,138 500,124 L500,220 Z" fill="{T.TINT}" fill-opacity="0.9"/>'
    '</svg>'
)


def _png_uri(path: str) -> str:
    with open(path, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")


SRHU_LOGO_URI = _png_uri(os.path.join(BASE_DIR, "assets", "srhu_logo.png"))

# Avatar: the shield crest cropped from the official logo (not redrawn as SVG).
# Falls back to a navy "SR" circle if the shield file is missing.
_SHIELD_PATH = os.path.join(BASE_DIR, "assets", "srhu_shield.png")
if os.path.exists(_SHIELD_PATH):
    AVATAR_BADGE_HTML = (
        '<div class="srhu-avatar-circle">'
        f'<img src="{_png_uri(_SHIELD_PATH)}" alt="SRHU" height="22">'
        '</div>'
    )
else:
    AVATAR_BADGE_HTML = '<div class="srhu-avatar-circle srhu-avatar-text">SR</div>'

SPARKLES_URI = _svg_uri(
    '<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">'
    f'<path d="M10 3L11.6 7.4L16 9L11.6 10.6L10 15L8.4 10.6L4 9L8.4 7.4L10 3Z" fill="{T.BLUE}"/>'
    f'<path d="M17.5 13L18.4 15.6L21 16.5L18.4 17.4L17.5 20L16.6 17.4L14 16.5L16.6 15.6L17.5 13Z" fill="{T.BLUE}"/>'
    '</svg>'
)

HEADER_BRAND_LABEL_HTML = '<div class="srhu-brand-label">SRHU Concierge</div>'

SPARKLES_HTML = (
    '<div class="ask-sparkles" aria-hidden="true">'
    f'<img src="{SPARKLES_URI}" alt="" width="20" height="20">'
    '</div>'
)

PHONE_LINK_HTML = (
    f'<a class="srhu-phone-btn" href="{ADMISSIONS_PHONE_TEL}" '
    'aria-label="Talk to an admissions counsellor" title="Talk to an admissions counsellor">'
    '<span></span></a>'
)

# Line-Art SVG Icon Registry. Strokes are theme tokens only: white on the navy
# header, NAVY for dark line icons, BLUE for the accent icons (sparkles, arrows,
# pill glyphs) that the site uses blue for.
ICONS = {
    "phone": _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M6.5 3.5h3l1.3 4-2 1.5a12 12 0 0 0 5.2 5.2l1.5-2 4 1.3v3a2 2 0 0 1-2.2 2A16 16 0 0 1 4.5 5.7 2 2 0 0 1 6.5 3.5z"/></svg>'),
    "back": _svg_uri('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5"/><path d="M12 19l-7-7 7-7"/></svg>'),
    "arrow_right_white": _svg_uri('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14"/><path d="M13 6l6 6-6 6"/></svg>'),
    "arrow_right_blue": _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{T.BLUE}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h13"/><path d="M13 7l5 5-5 5"/></svg>'),
    "sparkle_blue": _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{T.BLUE}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/></svg>'),
    "chevron_right_line": _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{T.MUTED}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>'),
    # Follow-up pill glyphs, in BLUE
    "pill_info": _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{T.BLUE}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/></svg>'),
    "pill_cap": _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{T.BLUE}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 9l10-4 10 4-10 4z"/><path d="M6 11v4.5c0 1 2.7 2.5 6 2.5s6-1.5 6-2.5V11"/><path d="M22 9v4.5"/></svg>'),
    "pill_rupee": _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{T.BLUE}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 5h12M6 9h12"/><path d="M8 5c4.5 0 7 1.5 7 4 0 2.8-2.5 4-7 4l8 6"/></svg>'),
    "pill_calendar": _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{T.BLUE}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4.5" width="18" height="16.5" rx="2.5"/><path d="M8 2.5v3.5M16 2.5v3.5M3 9.5h18"/></svg>'),
    "pill_pin": _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{T.BLUE}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 1 1 13 0c0 5.4-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.2"/></svg>'),
    "pill_phone": _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{T.BLUE}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6.5 3.5h3l1.3 4-2 1.5a12 12 0 0 0 5.2 5.2l1.5-2 4 1.3v3a2 2 0 0 1-2.2 2A16 16 0 0 1 4.5 5.7 2 2 0 0 1 6.5 3.5z"/></svg>'),
}


def _domain_icon_uri(path: str, color: str) -> str:
    return _svg_uri(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{path}</svg>'
    )


# The six home-grid domains, in 3x2 reading order. Ids match what
# qa_engine.classify_domain() returns. Tints and icon colours come from theme.py.
DOMAINS = [
    {
        "id": "programmes", "title": "Programmes",
        "sub": "Courses, seats & eligibility",
        "desc": "What you can study across SRHU's seven schools, with seats and eligibility.",
        "tint": T.TINT_BLUE, "fg": T.ICON_NAVY,
        "path": '<path d="M2 9l10-4 10 4-10 4z"/><path d="M6 11v4.5c0 1 2.7 2.5 6 2.5s6-1.5 6-2.5V11"/><path d="M22 9v4.5"/>',
    },
    {
        "id": "admissions", "title": "Admissions",
        "sub": "How to apply & entrance route",
        "desc": "How to apply for 2027, which courses need NEET, and the counselling route.",
        "tint": T.TINT_GOLD, "fg": T.ICON_GOLD_DARK,
        "path": '<rect x="5" y="5" width="14" height="16" rx="2"/><path d="M9 5V4.2A2.2 2.2 0 0 1 11.2 2h1.6A2.2 2.2 0 0 1 15 4.2V5"/><path d="M9 11h6M9 15h4"/>',
    },
    {
        "id": "fees", "title": "Fees & scholarships",
        "sub": "Costs, aid & hostel charges",
        "desc": "Tuition, hostel charges and the scholarships you may qualify for.",
        "tint": T.TINT_MAGENTA, "fg": T.ICON_MAGENTA_DARK,
        "path": '<path d="M6 5h12M6 9h12"/><path d="M8 5c4.5 0 7 1.5 7 4 0 2.8-2.5 4-7 4l8 6"/>',
    },
    {
        "id": "placements", "title": "Placements",
        "sub": "Recruiters, packages & careers",
        "desc": "Recruiters, packages and the support that gets students career-ready.",
        "tint": T.TINT_BLUE, "fg": T.ICON_NAVY,
        "path": '<rect x="3" y="7.5" width="18" height="12.5" rx="2"/><path d="M8 7.5V6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v1.5"/><path d="M3 13h18"/>',
    },
    {
        "id": "campus", "title": "Campus life",
        "sub": "Hostel, wellness & events",
        "desc": "Hostels, wellness, clubs and events on the 200-acre Jolly Grant campus.",
        "tint": T.TINT_GOLD, "fg": T.ICON_GOLD_DARK,
        "path": '<path d="M4 21V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v16"/><path d="M9 21v-4h6v4M8 7h2M14 7h2M8 11h2M14 11h2M2 21h20"/>',
    },
    {
        "id": "why", "title": "Why SRHU",
        "sub": "Rankings, approvals & research",
        "desc": "Rankings, approvals, collaborations and research facilities for students.",
        "tint": T.TINT_MAGENTA, "fg": T.ICON_MAGENTA_DARK,
        "path": '<circle cx="12" cy="9" r="5"/><path d="M8.6 13.4L7 21l5-3 5 3-1.6-7.6"/>',
    },
]

# Every domain has a home-grid entry; nothing is hidden.
HOME_GRID_DOMAINS = DOMAINS

# Per-domain card chip background + icon, built once so the big CSS block below can just drop it in.
# Uses .format() rather than an f-string so the single braces below reach the CSS output as-is.
DOMAIN_CARD_CSS = "\n".join(
    '  [class*="st-key-domain_card_{id}"] button::before {{ background-color: {tint}; background-image: url("{icon}"); }}'.format(
        id=d["id"], tint=d["tint"], icon=_domain_icon_uri(d["path"], d["fg"])
    )
    for d in DOMAINS
)


def _get_domain(domain_id: str) -> dict:
    return next((d for d in DOMAINS if d["id"] == domain_id), DOMAINS[0])


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Fonts: embed DIN Pro from assets/fonts if present, else fall back to Barlow
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def _font_css() -> str:
    """Base64-embed DIN Pro woff2 files if they exist (same approach as the logo),
    otherwise import Barlow from Google Fonts. DIN Pro is commercial and is never
    downloaded from the website - see the README."""
    specs = [("dinpro_light.woff2", 300), ("dinpro.woff2", 400), ("dinpro_bold.woff2", 700)]
    faces = []
    for fname, weight in specs:
        fp = os.path.join(BASE_DIR, "assets", "fonts", fname)
        if os.path.exists(fp):
            b64 = base64.b64encode(open(fp, "rb").read()).decode("ascii")
            faces.append(
                "@font-face{font-family:'DIN Pro';font-style:normal;font-weight:%d;"
                "font-display:swap;src:url(data:font/woff2;base64,%s) format('woff2');}" % (weight, b64)
            )
    return "\n".join(faces) if faces else T.BARLOW_IMPORT


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# CSS Styling
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Injected via st.markdown(..., unsafe_allow_html=True), not st.html(): the
# latter special-cases content that is ONLY a <style> tag and routes it to a
# different container that doesn't survive every rerun. st.markdown is the
# long-standing pattern for a page-wide stylesheet.
_APP_CSS = f"""
<style>
  {_font_css()}

  :root {{
    --srhu-navy: {T.NAVY};
    --srhu-navy-deep: {T.NAVY_DEEP};
    --srhu-blue: {T.BLUE};
    --srhu-gold: {T.GOLD};
    --srhu-page: {T.PAGE_BG};
    --srhu-surface: {T.SURFACE};
    --srhu-tint: {T.TINT};
    --srhu-hairline: {T.HAIRLINE};
    --srhu-muted: {T.MUTED};
  }}

  /* ══ ROOT-CAUSE FIX: button-label alignment, ONE rule for the whole app ══
     Streamlit/Baseweb centres a button's label by default. "button *" is used
     here, not a guess at one wrapper, so there is no gap for centring to hide
     in. This is the ONLY place that sets text-align/justify-content on a button
     or its contents anywhere in this file. */
  .stButton button, .stFormSubmitButton button,
  .stButton button *, .stFormSubmitButton button * {{
    text-align: left !important;
    justify-content: flex-start !important;
  }}

  /* ══ ROOT-CAUSE FIX: brand font on Streamlit's own interactive/text elements ══
     Streamlit's base sheet sets font-family on these components at higher
     specificity than a page-level html/body rule, so they're listed explicitly.
     Kept to real text components, not "*", so a future icon font can't break
     into tofu. */
  .stButton button, .stButton button *,
  .stTextInput input, .stTextArea textarea,
  [data-testid="stChatInput"] textarea,
  .stMarkdown, .stMarkdown * {{
    font-family: {T.FONT_STACK} !important;
  }}

  html, body, .stApp {{
    font-family: {T.FONT_STACK} !important;
    background: var(--srhu-page) !important;
    color: var(--srhu-navy) !important;
  }}

  /* Hide default Streamlit chrome */
  #MainMenu, footer, header,
  [data-testid="stToolbar"],
  [data-testid="stDecoration"],
  [data-testid="stStatusWidget"],
  [data-testid="stSidebarCollapsedControl"],
  [data-testid="InputInstructions"],
  [data-testid="stWidgetInstructions"] {{
    display: none !important;
  }}

  .block-container {{
    max-width: 480px !important;
    padding: 1rem 0.75rem 1.5rem 0.75rem !important;
    margin: 0 auto !important;
  }}

  @media (max-width: 540px) {{
    html, body, .stApp {{
      background: var(--srhu-page) !important;
      overflow-x: hidden !important;
    }}
    .block-container, [data-testid="stMain"], [data-testid="stAppViewContainer"] {{
      max-width: 100% !important;
      padding: 0 !important;
    }}
  }}

  /* ── Main App Shell Card ───────────────────── */
  /* A fixed height turns the shell into a real viewport: the scroll area can
     shrink, while the composer stays pinned at the bottom. */
  .st-key-srhu_shell {{
    display: flex !important;
    flex-direction: column !important;
    padding: 0 !important;
    background-color: {T.SURFACE} !important;
    background-image: url("{CANVAS_WAVE_SVG}") !important;
    background-position: right bottom !important;
    background-repeat: no-repeat !important;
    background-size: 100% 200px !important;
    border-radius: 28px !important;
    border: 1px solid {T.HAIRLINE} !important;
    box-shadow: 0 24px 60px {T.shadow(0.14)}, 0 2px 10px {T.shadow(0.05)} !important;
    overflow: hidden !important;
    height: 680px !important;
    min-height: 680px !important;
    max-height: 680px !important;
    gap: 0 !important;
  }}
  /* The shell's real flex children are Streamlit's element-container wrappers,
     NOT the st-key elements inside them. flex-grow has to go on the WRAPPER, one
     level up; :has() targets each wrapper by the st-key child it contains. */
  .st-key-srhu_shell > div:has(.st-key-shell_scroll) {{
    flex: 1 1 auto !important;
    min-height: 0 !important;
    overflow-y: auto !important;
  }}
  .st-key-srhu_shell > div:has(.st-key-bottom_bar_wrap) {{
    flex: 0 0 auto !important;
  }}
  .st-key-shell_scroll {{
    flex: 1 1 auto !important;
    min-height: 0 !important;
    overflow-y: auto !important;
  }}
  .st-key-shell_scroll > div:has(.st-key-srhu_header) {{
    position: sticky !important;
    top: 0 !important;
    z-index: 30 !important;
  }}

  @media (max-width: 540px) {{
    .st-key-srhu_shell {{
      border-radius: 0 !important;
      border: none !important;
      box-shadow: none !important;
      height: 100vh !important;
      min-height: 100vh !important;
      max-height: 100vh !important;
      height: 100dvh !important;
      min-height: 100dvh !important;
      max-height: 100dvh !important;
      width: 100vw !important;
      position: relative !important;
      left: 50% !important;
      right: 50% !important;
      margin-left: -50vw !important;
      margin-right: -50vw !important;
    }}
    .st-key-srhu_header.st-key-srhu_header {{
      margin-left: 0 !important;
      margin-right: 0 !important;
      width: 100% !important;
      max-width: 100% !important;
    }}
  }}

  /* ── Flat Navy Header + Thin Gradient Wave ── */
  /* Horizontal padding lives on header_row, not on srhu_header itself, so the
     wave (a sibling of header_row) spans the header's full width edge to edge.
     Class is DOUBLED (specificity 0,2,0) because Streamlit sets width:100%
     !important on vertical blocks at single-class specificity; the width
     override only wins when it outranks that. */
  .st-key-srhu_header.st-key-srhu_header {{
    background: var(--srhu-navy) !important;
    position: sticky !important;
    top: 0 !important;
    z-index: 30 !important;
    padding: 14px 0 0 0 !important;
    margin-bottom: 0 !important;
    gap: 0 !important;
    flex-shrink: 0 !important;
    margin-left: -12px !important;
    margin-right: -12px !important;
    width: calc(100% + 24px) !important;
    max-width: none !important;
  }}
  .srhu-header-wave {{
    display: block;
    width: 100%;
    height: 20px;
    margin-top: 8px;
  }}

  .st-key-header_row {{
    width: 100% !important;
    padding: 0 18px !important;
    flex-wrap: nowrap !important;
    align-items: center !important;
  }}

  /* Brand Lock — one header, identical on every view */
  .st-key-header_left {{
    flex-wrap: nowrap !important;
  }}
  .srhu-brand-label {{
    font-size: 14px;
    font-weight: 600;
    color: #FFFFFF;
    letter-spacing: 0.1px;
    white-space: nowrap;
  }}
  /* White logo tile, sized for the 243x150 logo ratio without stretching
     (contain keeps the aspect; the tile is wider than tall to suit it). */
  .st-key-btn_logo button {{
    width: 86px !important;
    height: 40px !important;
    min-height: 40px !important;
    padding: 0 !important;
    border-radius: 9px !important;
    background: #FFFFFF !important;
    border: none !important;
    position: relative !important;
    color: transparent !important;
    box-shadow: none !important;
    transition: transform 0.15s ease !important;
  }}
  .st-key-btn_logo button:hover {{
    transform: translateY(-1px) !important;
  }}
  .st-key-btn_logo button::before {{
    content: "";
    position: absolute;
    inset: 5px 8px;
    background-image: url("{SRHU_LOGO_URI}");
    background-size: contain;
    background-repeat: no-repeat;
    background-position: center;
  }}

  /* Header phone link (anchor styled as a circular button). Shown on every view. */
  .srhu-phone-btn {{
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: rgba(255, 255, 255, 0.12);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    position: relative;
    text-decoration: none;
    transition: background 0.18s ease, transform 0.15s ease;
  }}
  .srhu-phone-btn:hover {{
    background: rgba(255, 255, 255, 0.22);
    transform: translateY(-1px);
  }}
  .srhu-phone-btn span {{
    width: 17px;
    height: 17px;
    background-image: url("{ICONS['phone']}");
    background-size: contain;
    background-repeat: no-repeat;
    background-position: center;
  }}

  .st-key-btn_back button {{
    width: 34px !important;
    height: 34px !important;
    min-height: 34px !important;
    padding: 0 !important;
    border-radius: 50% !important;
    background: transparent !important;
    border: none !important;
    position: relative !important;
    color: transparent !important;
    box-shadow: none !important;
  }}
  .st-key-btn_back button:hover {{
    background: rgba(255, 255, 255, 0.14) !important;
  }}
  .st-key-btn_back button::before {{
    content: "";
    position: absolute;
    inset: 0;
    margin: auto;
    width: 18px;
    height: 18px;
    background-size: contain;
    background-repeat: no-repeat;
    background-position: center;
    background-image: url("{ICONS['back']}");
  }}

  /* ── Inner Body Padding ────────────────────── */
  .st-key-home_body,
  .st-key-domain_body,
  .st-key-answer_body {{
    padding: 6px 20px 8px 20px !important;
    gap: 0 !important;
  }}
  .st-key-bottom_bar_wrap {{
    padding: 8px 20px 24px 20px !important;
    flex-shrink: 0 !important;
  }}

  /* ── Home Hero Section ─────────────────────── */
  .srhu-hero {{
    margin: 2px 0 14px 0;
  }}
  .srhu-hero-title {{
    font-family: {T.FONT_STACK} !important;
    font-size: 30px;
    font-weight: 400;
    line-height: 1.12;
    margin: 0;
    letter-spacing: -0.3px;
    color: var(--srhu-navy);
  }}
  /* Gradient accent line of the hero (no italic). */
  .srhu-hero-title .srhu-accent {{
    background: {T.GRADIENT};
    -webkit-background-clip: text;
    background-clip: text;
    -webkit-text-fill-color: transparent;
    color: transparent;
  }}
  .srhu-hero-sub {{
    font-size: 13px;
    color: var(--srhu-muted);
    margin: 8px 0 0 0;
    line-height: 1.5;
  }}
  .srhu-rule {{
    width: 40px;
    height: 3px;
    background: {T.GRADIENT};
    border-radius: 2px;
    margin: 16px 0 20px 0;
  }}
  .srhu-sec-label {{
    font-size: 11px;
    letter-spacing: 0.9px;
    text-transform: uppercase;
    color: var(--srhu-muted);
    font-weight: 600;
    margin: 0 0 12px 0;
  }}
  .srhu-grid-note {{
    font-size: 11px;
    color: var(--srhu-muted);
    margin: 14px 2px 2px 2px;
    line-height: 1.45;
  }}

  /* ── Domain Cards: clean 3x2 grid, uniform half-width cards ── */
  .st-key-domain_cards {{
    display: grid !important;
    grid-template-columns: 1fr 1fr !important;
    gap: 10px !important;
  }}
  [class*="st-key-domain_card_"] div {{
    height: 100% !important;
  }}
  [class*="st-key-domain_card_"] button {{
    display: flex !important;
    flex-direction: column !important;
    align-items: flex-start !important;
    position: relative !important;
    width: 100% !important;
    height: 100% !important;
    min-height: 110px !important;
    background: {T.SURFACE} !important;
    border: 1px solid var(--srhu-hairline) !important;
    border-radius: 14px !important;
    padding: 14px !important;
    box-shadow: 0 3px 14px {T.shadow(0.05)} !important;
    transition: border-color 0.16s ease, box-shadow 0.16s ease !important;
  }}
  [class*="st-key-domain_card_"] button:hover {{
    border-color: {T.BLUE} !important;
    box-shadow: 0 6px 18px {T.shadow(0.1)} !important;
  }}
  [class*="st-key-domain_card_"] button::before {{
    content: "";
    display: block;
    width: 40px;
    height: 40px !important;
    border-radius: 11px;
    background-size: 20px 20px;
    background-repeat: no-repeat;
    background-position: center;
    margin-bottom: 10px;
    flex-shrink: 0;
  }}
  [class*="st-key-domain_card_"] button [data-testid="stMarkdownContainer"] {{
    width: 100% !important;
  }}
  [class*="st-key-domain_card_"] button [data-testid="stMarkdownContainer"] p {{
    margin: 0 !important;
    font-size: 11.5px !important;
    line-height: 1.35 !important;
    color: var(--srhu-muted) !important;
    font-weight: 400 !important;
  }}
  [class*="st-key-domain_card_"] button [data-testid="stMarkdownContainer"] strong {{
    font-family: {T.FONT_STACK} !important;
    font-size: 14px !important;
    font-weight: 600 !important;
    color: var(--srhu-navy) !important;
    display: block !important;
    letter-spacing: -0.1px !important;
    margin-bottom: 2px !important;
  }}

  /* Per-domain chip background + icon */
{DOMAIN_CARD_CSS}

  /* ── Domain Screen ──────────────────────────── */
  .srhu-dhero {{
    display: flex;
    align-items: center;
    gap: 13px;
    margin-bottom: 4px;
  }}
  .srhu-dhero-chip {{
    width: 52px;
    height: 52px;
    border-radius: 14px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }}
  .srhu-dhero-title {{
    font-family: {T.FONT_STACK};
    font-size: 21px;
    font-weight: 500;
    margin: 0;
    line-height: 1.2;
    color: var(--srhu-navy);
  }}
  .srhu-dhero-desc {{
    font-size: 12px;
    color: var(--srhu-muted);
    margin: 4px 0 0 0;
    line-height: 1.45;
  }}
  .st-key-qlist {{
    gap: 9px !important;
    margin-top: 6px !important;
  }}
  [class*="st-key-qrow_"] button {{
    position: relative !important;
    width: 100% !important;
    min-height: 0 !important;
    height: auto !important;
    background: {T.SURFACE} !important;
    border: 1px solid var(--srhu-hairline) !important;
    border-radius: 12px !important;
    padding: 13px 40px !important;
    font-size: 13.5px !important;
    font-weight: 400 !important;
    color: var(--srhu-navy) !important;
    line-height: 1.4 !important;
    box-shadow: none !important;
    transition: border-color 0.16s ease !important;
  }}
  [class*="st-key-qrow_"] button:hover {{
    border-color: {T.BLUE} !important;
  }}
  [class*="st-key-qrow_"] button [data-testid="stMarkdownContainer"] {{
    width: 100% !important;
  }}
  [class*="st-key-qrow_"] button::before {{
    content: "";
    position: absolute;
    left: 14px;
    top: 50%;
    transform: translateY(-50%);
    width: 14px;
    height: 14px;
    background-image: url("{ICONS['sparkle_blue']}");
    background-size: contain;
    background-repeat: no-repeat;
    opacity: 0.9;
  }}
  [class*="st-key-qrow_"] button::after {{
    content: "";
    position: absolute;
    right: 14px;
    top: 50%;
    transform: translateY(-50%);
    width: 13px;
    height: 13px;
    background-image: url("{ICONS['chevron_right_line']}");
    background-size: contain;
    background-repeat: no-repeat;
  }}

  .st-key-scroll_helper {{
    position: absolute !important;
    height: 0 !important;
    overflow: hidden !important;
  }}
  .srhu-user-row {{
    scroll-margin-top: 12px;
  }}

  /* ── Chat Messages ─────────────────────────── */
  .st-key-chat_stream {{
    min-height: 500px !important;
    gap: 12px !important;
    padding-top: 8px !important;
    padding-bottom: 10px !important;
  }}

  /* User Bubble (right-aligned navy, white text) */
  .srhu-user-row {{
    display: flex;
    justify-content: flex-end;
    width: 100%;
  }}
  .srhu-user-bubble {{
    background: var(--srhu-navy);
    border-radius: 16px 16px 4px 16px;
    padding: 11px 16px;
    max-width: 78%;
    color: #FFFFFF;
    font-size: 13.8px;
    line-height: 1.45;
    font-weight: 400;
    box-shadow: 0 2px 8px {T.shadow(0.06)};
    word-wrap: break-word;
  }}

  .srhu-user-bubble p {{
    margin: 0;
    color: inherit;
  }}

  /* Assistant Row: Avatar + Bubble (white with hairline border) */
  .srhu-asst-row {{
    display: flex;
    align-items: flex-start;
    gap: 10px;
    width: 100%;
    box-sizing: border-box;
    padding-right: 6px;
  }}
  .srhu-avatar-circle {{
    width: 32px;
    height: 32px;
    border-radius: 50%;
    background: #FFFFFF;
    border: 1px solid var(--srhu-hairline);
    box-shadow: 0 2px 8px {T.shadow(0.1)};
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    margin-top: 2px;
    overflow: hidden;
  }}
  .srhu-avatar-circle img {{
    display: block;
  }}
  .srhu-avatar-text {{
    background: var(--srhu-navy);
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.5px;
  }}
  .srhu-asst-bubble {{
    background: {T.SURFACE};
    border: 1px solid var(--srhu-hairline);
    border-radius: 16px;
    padding: 15px 18px;
    max-width: calc(100% - 44px);
    color: var(--srhu-navy);
    font-size: 14px;
    line-height: 1.55;
    box-shadow: 0 3px 12px {T.shadow(0.05)};
    word-wrap: break-word;
  }}
  /* Answer text: intro, section titles, points, notes, buttons (chat_format.py) */
  .srhu-asst-bubble p {{
    margin: 0;
  }}
  .srhu-asst-bubble p + p {{
    margin-top: 10px;
  }}
  .srhu-asst-bubble .srhu-sec-head {{
    margin: 18px 0 0 0 !important;
    padding-top: 16px;
    border-top: 1px solid var(--srhu-hairline);
    font-size: 15px;
    line-height: 1.35;
    font-weight: 700;
    color: var(--srhu-blue);
  }}
  .srhu-asst-bubble .srhu-sec-head:first-child {{
    margin-top: 0 !important;
    padding-top: 0;
    border-top: none;
  }}
  .srhu-pts {{
    display: flex;
    flex-direction: column;
    margin-top: 10px;
  }}
  .srhu-pt {{
    padding: 9px 0;
    border-bottom: 1px solid var(--srhu-tint);
  }}
  .srhu-pt:first-child {{
    padding-top: 2px;
  }}
  .srhu-pt:last-child {{
    border-bottom: none;
    padding-bottom: 2px;
  }}
  .srhu-pt-label {{
    font-weight: 700;
    color: var(--srhu-navy);
  }}
  .srhu-pt-stack .srhu-pt-label, .srhu-pt-stack .srhu-pt-value, .srhu-pt-extra {{
    display: block;
  }}
  .srhu-pt-stack .srhu-pt-value {{
    margin-top: 2px;
    color: var(--srhu-muted);
  }}
  .srhu-pt-row {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    column-gap: 14px;
  }}
  .srhu-pt-row .srhu-pt-label {{
    font-weight: 500;
    color: var(--srhu-muted);
  }}
  .srhu-pt-row .srhu-pt-value {{
    font-weight: 700;
    color: var(--srhu-navy);
  }}
  .srhu-pt-extra {{
    flex-basis: 100%;
    margin-top: 2px;
    font-size: 12.3px;
    color: var(--srhu-muted);
  }}
  .srhu-pt-value .srhu-course-link {{
    display: block;
    width: fit-content;
    max-width: 100%;
    margin: 7px 4px 0 0;
    padding: 3px 10px;
    border: 1px solid var(--srhu-blue);
    border-radius: 999px;
    background: var(--srhu-tint);
    color: var(--srhu-blue) !important;
    font-size: 11.5px;
    line-height: 1.35;
    text-decoration: none !important;
    white-space: nowrap;
  }}
  .srhu-pt-value .srhu-course-link:hover {{
    background: var(--srhu-blue);
    color: {T.SURFACE} !important;
  }}
  .srhu-pts + p, .srhu-btns + p {{
    margin-top: 14px !important;
  }}
  .srhu-asst-bubble .srhu-note {{
    font-size: 12.3px;
    line-height: 1.45;
    color: var(--srhu-muted);
  }}
  .srhu-btns {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 12px;
  }}
  .srhu-btns a {{
    display: inline-block;
    padding: 6px 15px;
    border: 1px solid var(--srhu-blue);
    border-radius: 999px;
    color: var(--srhu-blue) !important;
    font-size: 12.5px;
    font-weight: 600;
    text-decoration: none !important;
    background: var(--srhu-tint);
  }}
  .srhu-btns a:hover {{
    background: var(--srhu-blue);
    color: {T.SURFACE} !important;
  }}
  .srhu-asst-bubble a {{
    color: var(--srhu-blue);
    font-weight: 600;
    text-decoration: underline;
  }}
  .srhu-nowrap {{
    white-space: nowrap;
  }}

  /* ── Structured Recommendation Card List (inert unless the engine returns cards) ─ */
  [class*="st-key-venue_group_"] {{
    margin-left: 42px !important;
    width: calc(100% - 42px) !important;
    background: {T.SURFACE} !important;
    border: 1px solid var(--srhu-hairline) !important;
    border-radius: 18px !important;
    box-shadow: 0 6px 22px {T.shadow(0.08)} !important;
    overflow: hidden !important;
    gap: 0 !important;
    margin-top: -4px !important;
  }}
  [class*="st-key-venue_row_"] {{
    border-bottom: 1px solid var(--srhu-hairline) !important;
  }}
  [class*="st-key-venue_row_"]:last-child {{
    border-bottom: none !important;
  }}
  [class*="st-key-venue_row_"] button {{
    position: relative !important;
    width: 100% !important;
    background: {T.SURFACE} !important;
    border: none !important;
    border-radius: 0 !important;
    padding: 13px 38px 13px 68px !important;
    min-height: 64px !important;
    box-shadow: none !important;
    transition: background 0.15s ease !important;
  }}
  [class*="st-key-venue_row_"] button:hover {{
    background: var(--srhu-tint) !important;
  }}
  [class*="st-key-venue_row_"] button::before {{
    content: "";
    position: absolute;
    left: 14px;
    top: 50%;
    transform: translateY(-50%);
    width: 42px;
    height: 42px;
    border-radius: 12px;
    background-color: var(--srhu-tint);
    background-size: 21px 21px;
    background-repeat: no-repeat;
    background-position: center;
    background-image: url("{ICONS['pill_cap']}");
  }}
  [class*="st-key-venue_row_"] button::after {{
    content: "";
    position: absolute;
    right: 15px;
    top: 50%;
    transform: translateY(-50%);
    width: 16px;
    height: 16px;
    background-image: url("{ICONS['arrow_right_blue']}");
    background-size: contain;
    background-repeat: no-repeat;
  }}
  [class*="st-key-venue_row_"] button [data-testid="stMarkdownContainer"] {{
    width: 100% !important;
  }}
  [class*="st-key-venue_row_"] button [data-testid="stMarkdownContainer"] p {{
    margin: 0 !important;
    font-size: 12.2px !important;
    color: var(--srhu-muted) !important;
    line-height: 1.3 !important;
  }}
  [class*="st-key-venue_row_"] button [data-testid="stMarkdownContainer"] p:first-child {{
    margin-bottom: 1px !important;
  }}
  [class*="st-key-venue_row_"] button [data-testid="stMarkdownContainer"] strong {{
    font-size: 14px !important;
    font-weight: 700 !important;
    color: var(--srhu-navy) !important;
    display: block !important;
  }}

  /* ── Follow-up Pills ──────────────────── */
  .st-key-followups_row {{
    padding: 8px 0 6px 0 !important;
    gap: 8px !important;
    flex-wrap: wrap !important;
    justify-content: center !important;
  }}
  [class*="st-key-followup_btn_"] button {{
    position: relative !important;
    background: {T.SURFACE} !important;
    border: 1px solid var(--srhu-blue) !important;
    border-radius: 999px !important;
    padding: 7px 14px 7px 34px !important;
    min-height: 34px !important;
    box-shadow: 0 2px 8px {T.shadow(0.08)} !important;
    transition: background 0.15s ease, transform 0.15s ease !important;
  }}
  [class*="st-key-followup_btn_"] button:hover {{
    background: var(--srhu-tint) !important;
    transform: translateY(-1px) !important;
  }}
  [class*="st-key-followup_btn_"] button::before {{
    content: "";
    position: absolute;
    left: 12px;
    top: 50%;
    transform: translateY(-50%);
    width: 15px;
    height: 15px;
    background-size: contain;
    background-repeat: no-repeat;
  }}
  [class*="st-key-followup_btn_"] button p {{
    margin: 0 !important;
    font-size: 12.2px !important;
    font-weight: 500 !important;
    color: var(--srhu-navy) !important;
    white-space: nowrap !important;
  }}
  [class*="st-key-followup_btn_info"] button::before {{ background-image: url("{ICONS['pill_info']}"); }}
  [class*="st-key-followup_btn_pin"] button::before {{ background-image: url("{ICONS['pill_pin']}"); }}
  [class*="st-key-followup_btn_cap"] button::before {{ background-image: url("{ICONS['pill_cap']}"); }}
  [class*="st-key-followup_btn_rupee"] button::before {{ background-image: url("{ICONS['pill_rupee']}"); }}
  [class*="st-key-followup_btn_calendar"] button::before {{ background-image: url("{ICONS['pill_calendar']}"); }}
  [class*="st-key-followup_btn_phone"] button::before {{ background-image: url("{ICONS['pill_phone']}"); }}

  /* ── Bottom Ask Pill Bar ───────────────────── */
  .st-key-ask_form {{
    margin: 0 !important;
    padding: 0 !important;
  }}
  .st-key-ask_pill_row {{
    background: {T.SURFACE} !important;
    border: 1px solid var(--srhu-hairline) !important;
    border-radius: 999px !important;
    padding: 5px 5px 5px 14px !important;
    box-shadow: 0 6px 22px {T.shadow(0.08)} !important;
    flex-wrap: nowrap !important;
    align-items: center !important;
    gap: 8px !important;
  }}
  .ask-sparkles {{
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }}
  .st-key-ask_input {{
    flex: 1 1 auto !important;
  }}
  .st-key-ask_input div,
  .st-key-ask_input [data-baseweb="input"],
  .st-key-ask_input [data-baseweb="base-input"] {{
    background: transparent !important;
    background-color: transparent !important;
    border: none !important;
    box-shadow: none !important;
    padding: 0 !important;
  }}
  .st-key-ask_input input {{
    background: transparent !important;
    background-color: transparent !important;
    border: none !important;
    box-shadow: none !important;
    color: var(--srhu-navy) !important;
    font-size: 13.8px !important;
    padding: 6px 4px !important;
  }}
  .st-key-ask_input input::placeholder {{
    color: var(--srhu-muted) !important;
    opacity: 0.9 !important;
  }}
  .st-key-ask_submit.st-key-ask_submit button {{
    width: 38px !important;
    height: 38px !important;
    min-height: 38px !important;
    padding: 0 !important;
    border-radius: 50% !important;
    background: var(--srhu-navy) !important;
    border: none !important;
    color: transparent !important;
    position: relative !important;
    flex-shrink: 0 !important;
    transition: background 0.15s ease, transform 0.15s ease !important;
  }}
  .st-key-ask_submit.st-key-ask_submit button:hover {{
    background: var(--srhu-navy-deep) !important;
    transform: scale(1.03) !important;
  }}
  .st-key-ask_submit button::before {{
    content: "";
    position: absolute;
    inset: 0;
    margin: auto;
    width: 18px;
    height: 18px;
    background-image: url("{ICONS['arrow_right_white']}");
    background-size: contain;
    background-repeat: no-repeat;
    background-position: center;
  }}

  /* Typing Indicator (blue dots) */
  .srhu-typing {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 2px;
  }}
  .srhu-typing span {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: {T.BLUE};
    animation: srhuPulse 1.1s infinite ease-in-out;
  }}
  .srhu-typing span:nth-child(2) {{ animation-delay: 0.18s; }}
  .srhu-typing span:nth-child(3) {{ animation-delay: 0.36s; }}
  @keyframes srhuPulse {{
    0%, 80%, 100% {{ opacity: 0.28; transform: scale(0.85); }}
    40% {{ opacity: 1; transform: scale(1.1); }}
  }}
</style>
"""

# Guard so a broken/stripped stylesheet fails loudly instead of silently
# rendering the unstyled default Streamlit look.
assert "--srhu-navy" in _APP_CSS, "CSS injection broken: --srhu-navy token missing"
assert ".stButton" in _APP_CSS, "CSS injection broken: .stButton token missing"
print(f"[app.py] injected CSS length={len(_APP_CSS)} chars, tokens present: --srhu-navy, .stButton")

st.markdown(_APP_CSS, unsafe_allow_html=True)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Helper: Safe Inline Formatting & Navigation
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def submit_question(question_text: str, domain: str = None):
    """domain: pass the domain id when the question came from a tap on that domain's
    pre-authored row, so the answer engine trusts it instead of re-guessing."""
    q = (question_text or "").strip()
    if not q:
        return
    st.session_state.messages.append({"role": "user", "content": q, "domain": domain})
    st.session_state.view = "answer"
    st.rerun()


def render_header(view: str):
    """One header, identical on every view: [back, when view != home] [logo -> home]
    [SRHU Concierge] ... [phone -> admissions]. The phone link shows in every view."""
    with st.container(key="srhu_header"):
        with st.container(
            key="header_row",
            horizontal=True,
            horizontal_alignment="distribute",
            vertical_alignment="center",
        ):
            with st.container(
                key="header_left", horizontal=True, gap="small", vertical_alignment="center", width="content"
            ):
                if view != "home":
                    if st.button(" ", key="btn_back", help="Back", width="content"):
                        if view == "answer" and st.session_state.domain:
                            st.session_state.view = "domain"
                        else:
                            st.session_state.view = "home"
                            st.session_state.domain = None
                        st.rerun()
                if st.button(" ", key="btn_logo", help="Home", width="content"):
                    st.session_state.view = "home"
                    st.session_state.domain = None
                    st.rerun()
                st.html(HEADER_BRAND_LABEL_HTML, width="content")
            st.html(PHONE_LINK_HTML, width="content")
        st.html(HEADER_WAVE_HTML)


def scroll_to_latest(turn: int):
    """Scrolls the chat viewport to the newest answer after each exchange."""
    with st.container(key="scroll_helper"):
        st.html(
            f"""<script>
            /* turn {turn} */
            (() => {{
            const go = () => {{
              const rows = document.querySelectorAll('.srhu-user-row');
              const row = rows[rows.length - 1];
              if (!row) return;
              let box = row.parentElement;
              while (box) {{
                const overflowY = getComputedStyle(box).overflowY;
                if ((overflowY === 'auto' || overflowY === 'scroll') &&
                    box.scrollHeight > box.clientHeight + 4) break;
                box = box.parentElement;
              }}
              if (box) {{
                const offset = row.getBoundingClientRect().top - box.getBoundingClientRect().top - 12;
                box.scrollTop += offset;
              }}
            }};
            go();
            }})();
            </script>""", unsafe_allow_javascript=True)


def render_bottom_ask_bar():
    with st.container(key="bottom_bar_wrap"):
        with st.form("ask_form", clear_on_submit=True, enter_to_submit=True, border=False):
            with st.container(key="ask_pill_row", horizontal=True, vertical_alignment="center", gap="small"):
                st.html(SPARKLES_HTML, width="content")
                typed = st.text_input(
                    "Ask the SRHU concierge",
                    placeholder="Ask the SRHU concierge",
                    label_visibility="collapsed",
                    key="ask_input",
                    max_chars=MAX_QUESTION_CHARS,
                )
                submitted = st.form_submit_button(" ", key="ask_submit", width="content")
            if submitted and typed.strip():
                submit_question(typed.strip())


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Main Shell Container
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
with st.container(key="srhu_shell"):

    scroll = st.container(key="shell_scroll")

    with scroll:
        render_header(st.session_state.view)
        home_slot = st.empty()
        domain_slot = st.empty()
        answer_slot = st.empty()

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # VIEW 1: Home
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    if st.session_state.view == "home":
        domain_slot.empty()
        answer_slot.empty()
        with home_slot.container(key="home_body"):
            st.html(
                '<div class="srhu-hero">'
                '<h1 class="srhu-hero-title">SRHU,<br><span class="srhu-accent">at your guidance</span></h1>'
                f'<p class="srhu-hero-sub">{html.escape(BOT_SUBTITLE)}</p>'
                '<div class="srhu-rule"></div>'
                '<p class="srhu-sec-label">Where shall we start?</p>'
                '</div>'
            )

            with st.container(key="domain_cards"):
                for d in HOME_GRID_DOMAINS:
                    label = f"**{d['title']}**\n\n{d['sub']}"
                    if st.button(label, key=f"domain_card_{d['id']}", use_container_width=True):
                        st.session_state.domain = d["id"]
                        st.session_state.view = "domain"
                        st.rerun()

            # st.html(
            #     '<p class="srhu-grid-note">Based on srhu.edu.in and the 2027 brochures. '
            #     'Confirm fees and dates with admissions.</p>'
            # )

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # VIEW 2: Domain
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    elif st.session_state.view == "domain":
        home_slot.empty()
        answer_slot.empty()
        with domain_slot.container(key="domain_body"):
            domain = _get_domain(st.session_state.domain)
            st.html(
                '<div class="srhu-dhero">'
                f'<div class="srhu-dhero-chip" style="background:{domain["tint"]}">'
                f'<img src="{_domain_icon_uri(domain["path"], domain["fg"])}" width="22" height="22" alt="">'
                '</div>'
                '<div>'
                f'<h2 class="srhu-dhero-title">{html.escape(domain["title"])}</h2>'
                f'<p class="srhu-dhero-desc">{html.escape(domain["desc"])}</p>'
                '</div>'
                '</div>'
                '<div class="srhu-rule"></div>'
                '<p class="srhu-sec-label">Popular questions</p>'
            )
            with st.container(key="qlist"):
                for i, q in enumerate(get_domain_questions(domain["id"])):
                    if st.button(q, key=f"qrow_{domain['id']}_{i}", use_container_width=True):
                        submit_question(q, domain=domain["id"])

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # VIEW 3: Answer / Conversation
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    else:
        home_slot.empty()
        domain_slot.empty()
        with answer_slot.container(key="answer_body"):
            with st.container(key="chat_stream"):
                if not st.session_state.messages:
                    st.html(
                        f'<div class="srhu-asst-row">'
                        f'{AVATAR_BADGE_HTML}'
                        f'<div class="srhu-asst-bubble">{answer_html(WELCOME_MSG)}</div>'
                        f'</div>'
                    )

                for idx, msg in enumerate(st.session_state.messages):
                    if msg["role"] == "user":
                        st.html(
                            f'<div class="srhu-user-row">'
                            f'<div class="srhu-user-bubble">{question_html(msg["content"])}</div>'
                            f'</div>'
                        )
                    else:
                        st.html(
                            f'<div class="srhu-asst-row">'
                            f'{AVATAR_BADGE_HTML}'
                            f'<div class="srhu-asst-bubble">{answer_html(msg["content"])}</div>'
                            f'</div>'
                        )

                        cards = msg.get("cards") or []
                        if cards:
                            with st.container(key=f"venue_group_{idx}"):
                                for c_idx, card in enumerate(cards):
                                    c_title = card.get("title", "")
                                    c_sub = card.get("subtitle", "")
                                    c_label = f"**{c_title}**\n\n{c_sub}" if c_sub else f"**{c_title}**"
                                    if st.button(
                                        c_label,
                                        key=f"venue_row_{idx}_{c_idx}",
                                        use_container_width=True,
                                    ):
                                        submit_question(f"Tell me more about {c_title} at SRHU")

                pending = bool(
                    st.session_state.messages
                    and st.session_state.messages[-1]["role"] == "user"
                )
                if pending:
                    st.html(
                        f'<div class="srhu-asst-row">'
                        f'{AVATAR_BADGE_HTML}'
                        f'<div class="srhu-asst-bubble"><div class="srhu-typing"><span></span><span></span><span></span></div></div>'
                        f'</div>'
                    )
                    scroll_to_latest(len(st.session_state.messages))

                    user_query = st.session_state.messages[-1]["content"]
                    domain_hint = st.session_state.messages[-1].get("domain")
                    time.sleep(0.35)
                    # Session guard: cap questions per session and question length.
                    asked = sum(1 for m in st.session_state.messages[:-1] if m["role"] == "user")
                    ok, limit_msg = check_limits(user_query, asked)
                    if not ok:
                        result = {"answer": limit_msg, "followups": DEFAULT_FOLLOWUPS,
                                  "domain": domain_hint, "fee_ids": []}
                    else:
                        result = find_best_answer(user_query, st.session_state.messages[:-1], domain_hint)
                    # Remember the resolved topic on the question, so a bare follow-up
                    # ("what about MCA?") keeps it (item 5).
                    if not st.session_state.messages[-1].get("domain") and result.get("domain"):
                        st.session_state.messages[-1]["domain"] = result["domain"]
                    st.session_state.messages[-1]["fee_ids"] = result.get("fee_ids", [])
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": result["answer"],
                        "cards": result.get("cards", []),
                        "followups": result.get("followups", DEFAULT_FOLLOWUPS),
                        "domain": result.get("domain"),
                        "fee_ids": result.get("fee_ids", []),
                    })
                    st.rerun()

            latest_followups = DEFAULT_FOLLOWUPS
            for m in reversed(st.session_state.messages):
                if m["role"] == "assistant" and m.get("followups"):
                    latest_followups = m["followups"]
                    break

            with st.container(key="followups_row", horizontal=True, horizontal_alignment="center"):
                for f_idx, pill in enumerate(latest_followups[:2]):
                    p_icon = pill.get("icon", "info")
                    p_label = pill.get("label", "")
                    if st.button(
                        p_label,
                        key=f"followup_btn_{p_icon}_{f_idx}",
                        width="content",
                    ):
                        submit_question(p_label)

            if st.session_state.messages:
                scroll_to_latest(len(st.session_state.messages))

    render_bottom_ask_bar()
