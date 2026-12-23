"""Draw the profile's fixed images (header and toolbox) in both themes.

python3 -m scripts.cards render   # write assets/
python3 -m scripts.cards check    # fail if assets/ is out of date
"""
import argparse
import math
import sys

from scripts.activity import ROOT, write_atomic
from scripts.design import PAD, THEMES, WIDTH, card, filename, frame, heading, label, mono_width, rect, text

ASSETS = ROOT / "assets"

TOOLBOX = (
    ("Languages", ("Swift", "C++", "Python", "TypeScript", "JavaScript", "SQL")),
    ("Apple platforms", ("AppKit", "SwiftUI", "Metal", "Sparkle", "Xcode")),
    ("Machine learning", ("PyTorch", "NumPy", "LightGBM")),
    ("Robotics", ("ROS 2", "Gazebo", "2D LiDAR")),
    ("Web and data", ("Next.js", "React", "SQLite", "PostgreSQL")),
)

INTERESTS = "AI · Mathematics · Computer science · Physics · Computational physics"


def orbit(t, sun_x, sun_y, earth=50.0):
    """Earth and Mars orbits to scale (1 : 1.524 AU), with the half-ellipse transfer between them."""
    mars = round(earth * 1.524, 2)
    a = (earth + mars) / 2
    b = round(math.sqrt(earth * mars), 2)
    ex, mx = sun_x - earth, sun_x + mars
    return [
        f'<circle cx="{sun_x}" cy="{sun_y}" r="{earth}" fill="none" stroke="{t["border"]}"/>',
        f'<circle cx="{sun_x}" cy="{sun_y}" r="{mars}" fill="none" stroke="{t["border"]}"/>',
        f'<path d="M{ex} {sun_y}A{a} {b} 0 0 1 {mx} {sun_y}" fill="none" stroke="{t["rust"]}" '
        f'stroke-width="1.5" stroke-dasharray="4 4"/>',
        f'<circle cx="{sun_x}" cy="{sun_y}" r="3.5" fill="{t["text"]}"/>',
        f'<circle cx="{ex}" cy="{sun_y}" r="5" fill="{t["blue"]}"/>',
        f'<circle cx="{mx}" cy="{sun_y}" r="5" fill="{t["rust"]}"/>',
    ]


def hero(t):
    height = 250
    handle = (f'a.k.a. <tspan fill="{t["blue"]}">ek</tspan><tspan fill="{t["rust"]}">Martian</tspan>')
    body = [
        *heading(t, "Mathematics and Computing · BITS Pilani, Goa"),
        text(PAD - 2, 112, "Arnav Kulshreshtha", 46, t["text"], weight="700", spacing=-1),
        text(PAD, 150, handle, 20, t["muted"], mono=True, italic=True, raw=True),
        text(PAD, 186, "Engineering, competitive programming and building things.", 16, t["muted"]),
        f'<path d="M{PAD} 208.5H{WIDTH - PAD}" stroke="{t["rule"]}"/>',
        label(PAD, 232, INTERESTS, t),
        # Doubles as the diagram's legend: Earth in blue, Mars in rust.
        text(WIDTH - PAD, 232, f'<tspan fill="{t["blue"]}">EARTH</tspan> → <tspan fill="{t["rust"]}">MARS</tspan>',
             11.5, t["muted"], mono=True, anchor="end", spacing=1.2, raw=True),
    ] + orbit(t, 702, 114)
    return frame(t, "Arnav Kulshreshtha (ekMartian)",
                 "Arnav Kulshreshtha, a.k.a. ekMartian. Mathematics and Computing at BITS Pilani, Goa. "
                 "Beside the name, a line drawing of the transfer orbit from Earth to Mars, to scale.",
                 height, body)


def toolbox(t):
    size, chip_h, gap, row_h = 13.5, 28, 8, 42
    left = PAD + 170
    body = []
    for row, (group, items) in enumerate(TOOLBOX):
        y = 62 + row * row_h
        body.append(label(PAD, y + 18.5, group, t))
        x = left
        for item in items:
            width = mono_width(item, size) + 24
            body += [rect(x, y, round(width, 1), chip_h, t["surface"], 3, t["border"]),
                     text(x + 12, y + 18.5, item, size, t["text"], mono=True)]
            x += width + gap
    height = 62 + len(TOOLBOX) * row_h + 14
    description = "; ".join(f"{group}: {', '.join(items)}" for group, items in TOOLBOX) + "."
    return card(t, "Toolbox", "What my projects are built with", height, body, description)


CARDS = {"hero": hero, "toolbox": toolbox}


def render_all():
    return {filename(name, theme): draw(THEMES[theme]) for name, draw in CARDS.items() for theme in THEMES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("render", "check"))
    args = parser.parse_args()
    for name, image in render_all().items():
        path = ASSETS / name
        if args.action == "render":
            write_atomic(path, image)
        elif not path.exists() or path.read_text() != image:
            sys.exit(f"{name} is out of date. Run python3 -m scripts.cards render.")


if __name__ == "__main__":
    main()
