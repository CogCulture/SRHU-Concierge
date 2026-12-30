"""
Single source of brand colours and fonts for the SRHU Concierge.

Every colour and font used by app.py (and the inline SVG icons it builds) comes
from here. app.py holds no hex literals of its own - if a colour needs to change,
change it here and in .streamlit/config.toml, nowhere else.

Values measured from srhu.edu.in.

Contrast notes (WCAG, on white #FFFFFF):
  * MAGENTA on white is ~3.4:1 and GOLD ~3.2:1 - NEVER use either for text
    under 24px. Links and buttons use BLUE (~6.2:1). NAVY body text is ~9:1.
"""

# ── Core palette ────────────────────────────────────────────────
NAVY = "#1D3C71"        # headings, body text, blocks
NAVY_DEEP = "#1A3868"   # theme primary, button/pill hover
BLUE = "#0053E4"        # gradient start; links, buttons, icon strokes, dots
MAGENTA = "#DB52D7"     # gradient end - decoration only, never text
GOLD = "#B8862E"        # secondary accent, used sparingly, never small text

GRADIENT = "linear-gradient(90deg, #0053E4 0%, #DB52D7 100%)"  # signature accent

# ── Surfaces & lines ────────────────────────────────────────────
PAGE_BG = "#F4F5F8"     # app canvas / light sections
SURFACE = "#FFFFFF"     # cards, shell, page
TINT = "#EEF2FB"        # light blue card fill
HAIRLINE = "#DDE3EF"    # card and bubble borders
MUTED = "#4A5A7A"       # secondary text (>=4.5:1 on white)


def shadow(alpha: float) -> str:
    """Navy-tinted shadow colour. Replaces GMR's warm/old-navy rgba shadows."""
    return f"rgba(29, 60, 113, {alpha})"


# ── Home-grid card tints and icon colours ───────────────────────
# The three tints cycle across the 3x2 grid. The icon colours marked _DARK are
# darker shades of the site's own blue/gold/magenta, chosen so a 20px line icon
# clears 3:1 against its tint (large-graphic threshold).
TINT_BLUE = TINT          # "#EEF2FB"
TINT_GOLD = "#FDF6EA"
TINT_MAGENTA = "#FADFF9"

ICON_NAVY = NAVY          # "#1D3C71", on TINT_BLUE
ICON_GOLD_DARK = "#8A6214"   # on TINT_GOLD
ICON_MAGENTA_DARK = "#8E2A8B"  # on TINT_MAGENTA

# ── Fonts ───────────────────────────────────────────────────────
# The site uses DIN Pro (a commercial font). We do NOT download it from the
# website. If the three woff2 files are dropped into assets/fonts/ they are
# embedded by app.py; otherwise Barlow (the closest free match) loads from
# Google Fonts. Either way the stack below names 'DIN Pro' first so an
# embedded or locally installed copy wins.
FONT_STACK = "'DIN Pro', 'Barlow', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"

# Google Fonts import for the Barlow fallback (400 light-ish, 500, 600, 700).
BARLOW_IMPORT = (
    "@import url('https://fonts.googleapis.com/css2?"
    "family=Barlow:wght@400;500;600;700&display=swap');"
)
