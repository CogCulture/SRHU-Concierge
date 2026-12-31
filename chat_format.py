"""Turns an answer (light markdown) into the HTML shown in a chat bubble.

An answer is a list of blocks separated by blank lines:
  **Heading**                 a section title
  Label: value (one or more)  a list of points: bold label, spacing between points
  [Text](url)                 a button; buttons next to each other share a row
  anything else               a paragraph, or a small note if it is a source line
Colours and spacing are in app.py's stylesheet.
"""
import html
import re

_HEADING = re.compile(r"\*\*([^*\n]+)\*\*")
_BUTTON = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
_POINT = re.compile(r"(?!.*\b[Pp]lease\b[^:]*:)([^:\n]{2,90}?):\s+(\S.*)")
_PRICE = re.compile(r"(₹[^()]*?)\s*\((.+)\)")
_NOTE = re.compile(
    r"(Listed on srhu|From the SRHU Prospectus|From SRHU's policy|Not for Medical|SRHU is still confirming|"
    r"Hostel is extra|Based on the last|The tuition and examination|The first-semester amount|"
    r"As listed on|SRHU does not publish package)")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]+")
_PHONE = re.compile(r"\+91[- ]?\d{10}|\+91-\d{3}-\d{7}")
_EMAIL = re.compile(r"[\w.]+@srhu\.edu\.in")
SHORT = 38  # label and value together, to share one line on a phone


def _inline(text: str) -> str:
    """Escapes the text, then adds bold, and makes phone numbers and emails tappable."""
    t = html.escape(text.strip())
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = _BUTTON.sub(
        lambda m: _link(
            m.group(1),
            html.unescape(m.group(2)),
            "srhu-course-link" if m.group(1).lower() == "view course" else "",
        ),
        t,
    )
    t = _PHONE.sub(lambda m: f'<a class="srhu-nowrap" href="tel:{re.sub(r"[^+0-9]", "", m.group(0))}">{m.group(0)}</a>', t)
    return _EMAIL.sub(lambda m: f'<a class="srhu-nowrap" href="mailto:{m.group(0)}">{m.group(0)}</a>', t)


def _link(label: str, url: str, css_class: str = "") -> str:
    if not url.startswith(("https://", "http://", "tel:", "mailto:")):
        return label
    class_attr = f' class="{html.escape(css_class, quote=True)}"' if css_class else ""
    return f'<a{class_attr} href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{label}</a>'


def _split_value(value: str) -> tuple:
    """"₹45,000 per semester (tuition plus exam)" -> the amount, and its detail."""
    price = _PRICE.fullmatch(value)
    return (price.group(1), price.group(2)) if price else (value, "")


def _points(group: list) -> str:
    """One list has one style: side by side if every point is short, else label on top."""
    short = all(len(label) + len(_split_value(value)[0]) <= SHORT for label, value in group)
    return f'<div class="srhu-pts">{"".join(_point(label, value, short) for label, value in group)}</div>'


def _point(label: str, value: str, short: bool) -> str:
    label = html.escape(_EMOJI.sub("", label).strip())
    main, extra = _split_value(value)
    value_html = f'<span class="srhu-pt-value">{_inline(main)}</span>'
    extra_html = f'<span class="srhu-pt-extra">{_inline(extra[0].upper() + extra[1:])}</span>' if extra else ""
    return (f'<div class="srhu-pt {"srhu-pt-row" if short else "srhu-pt-stack"}">'
            f'<span class="srhu-pt-label">{label}</span>{value_html}{extra_html}</div>')


def _lines(block: str, after_heading: bool) -> str:
    lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
    points = [None if _NOTE.match(ln) else _POINT.fullmatch(ln) for ln in lines]
    # One lone "word: text" line is a normal sentence, unless it is under a heading.
    if not (after_heading and any(points)) and sum(p is not None for p in points) < 2:
        points = [None] * len(lines)
    out, group = [], []

    def flush():
        if group:
            out.append(_points(group))
            group.clear()

    for line, m in zip(lines, points):
        if m:
            group.append((m.group(1), m.group(2)))
            continue
        flush()
        out.append(f'<p class="{"srhu-note" if _NOTE.match(line) else "srhu-text"}">{_inline(line)}</p>')
    flush()
    return "".join(out)


def answer_html(text: str) -> str:
    blocks = [b.strip() for b in re.split(r"\n\s*\n", (text or "").strip()) if b.strip()]
    # The same button is shown once, the last time it comes up.
    blocks = [b for n, b in enumerate(blocks) if not (_BUTTON.fullmatch(b) and b in blocks[n + 1:])]
    # With one card, the source line goes above, so the two buttons sit together.
    if sum(bool(_HEADING.fullmatch(b)) for b in blocks) == 1:
        for j in range(len(blocks) - 2):
            if (_BUTTON.fullmatch(blocks[j]) and _BUTTON.fullmatch(blocks[j + 2])
                    and all(_NOTE.match(ln) for ln in blocks[j + 1].split("\n"))):
                blocks[j], blocks[j + 1] = blocks[j + 1], blocks[j]
    out, i, after_heading = [], 0, False
    while i < len(blocks):
        heading = _HEADING.fullmatch(blocks[i])
        if heading:
            title = _EMOJI.sub("", heading.group(1)).strip()
            out.append(f'<p class="srhu-sec-head">{html.escape(title)}</p>')
            after_heading = True
            i += 1
            continue
        buttons = []
        while i < len(blocks) and _BUTTON.fullmatch(blocks[i]):
            m = _BUTTON.fullmatch(blocks[i])
            buttons.append(_link(html.escape(m.group(1)), m.group(2)))
            i += 1
        if buttons:
            out.append(f'<div class="srhu-btns">{"".join(buttons)}</div>')
        else:
            out.append(_lines(blocks[i], after_heading))
            i += 1
        after_heading = False
    return "".join(out)


def question_html(text: str) -> str:
    """The user's own words, exactly as typed."""
    return "<p>" + html.escape((text or "").strip()).replace("\n", "<br>") + "</p>"
