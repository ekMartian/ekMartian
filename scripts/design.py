"""Shared look for every profile image: colours, type, and the card frame.

Each image is drawn twice, once per GitHub theme. The README picks the right
file with <picture> and prefers-color-scheme.
"""
from html import escape

WIDTH = 840
PAD = 28  # outer margin on all four sides
COLUMNS = (28, 296, 564)  # one three-column grid shared by every card
COLUMN = 248  # column width; right edges at 276, 544 and 812
LABEL = 13  # smallest text size, so labels stay legible on a phone
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, 'SF Mono', SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
MONO_ADVANCE = 0.6  # width of one monospace glyph, in ems

THEMES = {
    "dark": {
        "bg": "#0E0F11", "surface": "#17191C", "border": "#2A2D31", "rule": "#202226",
        "text": "#E8E6E3", "muted": "#9A9A9A", "faint": "#8B8D91",
        "rust": "#D9653A", "blue": "#6A9BD1",
        "heat": ("#1B1D20", "#4B2A1D", "#7D3D24", "#B0512D", "#E06C3F"),
        "series": ("#D9653A", "#6A9BD1", "#C9A66B", "#7FA98B", "#A78BC6", "#5F6368"),
    },
    "light": {
        "bg": "#FFFFFF", "surface": "#F5F3F0", "border": "#D9D6D0", "rule": "#ECE9E4",
        "text": "#17181A", "muted": "#62646A", "faint": "#6E7076",
        "rust": "#C2532A", "blue": "#3A6FAA",
        "heat": ("#EEEBE6", "#F4C9B3", "#E89A74", "#D26E43", "#A9471F"),
        "series": ("#C2532A", "#3A6FAA", "#A9843F", "#4F8A60", "#7F5FA8", "#9A9CA1"),
    },
}


def filename(name, theme):
    return f"{name}.svg" if theme == "dark" else f"{name}-{theme}.svg"


def mono_width(value, size, spacing=0.0):
    value = str(value)
    return len(value) * (size * MONO_ADVANCE + spacing)


def text(x, y, value, size=14, fill="#000", *, mono=False, weight=None, anchor=None,
         spacing=None, italic=False, raw=False):
    attrs = [f'x="{x:g}"', f'y="{y:g}"', f'font-size="{size:g}"', f'fill="{fill}"']
    if mono:
        attrs.append(f'font-family="{MONO}"')
    if weight:
        attrs.append(f'font-weight="{weight}"')
    if anchor:
        attrs.append(f'text-anchor="{anchor}"')
    if spacing:
        attrs.append(f'letter-spacing="{spacing:g}"')
    if italic:
        attrs.append('font-style="italic"')
    body = value if raw else escape(str(value))
    return f'<text {" ".join(attrs)}>{body}</text>'


def rect(x, y, width, height, fill, radius=0, stroke=None, extra=""):
    outline = f' stroke="{stroke}"' if stroke else ""
    corner = f' rx="{radius:g}"' if radius else ""
    return f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}"{corner} fill="{fill}"{outline}{extra}/>'


def label(x, y, value, t, *, fill=None, anchor=None, keep_case=False):
    """Small monospaced capitals, used for every caption and axis."""
    value = str(value) if keep_case else str(value).upper()
    return text(x, y, value, LABEL, fill or t["muted"], mono=True, anchor=anchor, spacing=1)


def stat(x, y, value, caption, t, *, accent=False):
    return (text(x, y, value, 34, t["rust"] if accent else t["text"], weight="700", spacing=-0.5)
            + text(x, y + 22, caption, 14, t["muted"]))


def frame(t, title, description, height, body):
    """The outer card every image shares."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" role="img" aria-labelledby="title desc">\n'
        f'<title id="title">{escape(title)}</title>\n<desc id="desc">{escape(description)}</desc>\n'
        f'{rect(0.5, 0.5, WIDTH - 1, height - 1, t["bg"], 6, t["border"])}\n'
        f'<g font-family="{SANS}">\n' + "\n".join(body) + "\n</g>\n</svg>\n"
    )


def heading(t, value):
    """The square marker and monospaced title in the top-left corner."""
    return [rect(PAD, 25, 8, 8, t["rust"]),
            text(PAD + 17, 33.5, value.upper(), LABEL, t["text"], mono=True, weight="600", spacing=1.4)]


def card(t, title, meta, bottom, body, description, keep_case=False):
    """A titled card with an optional note on the right; `bottom` is the lowest baseline drawn."""
    height = bottom + PAD + 4
    head = heading(t, title)
    if meta:
        head.append(label(WIDTH - PAD, 33.5, meta, t, anchor="end", keep_case=keep_case))
    return frame(t, title, description, height, head + list(body))
