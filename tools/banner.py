#!/usr/bin/env python3
"""Regenerate the DEV-Brain README banner.

Same family style as the Lamoka1-half, beehest and lilbee readme banners:
the project name set in the "poison" FIGlet font. Beehest and lilbee render
that art as real monospace SVG text, which stays crisp at any size, so this
banner does too. The name is long, so it stacks as two lines to keep every
character readable. Each character is coloured with the Flamingo & Cactus
palette across the width, the same gradient the half banner uses.

    python3 tools/banner.py            # writes both header SVGs
"""

import re

import pyfiglet
from pathlib import Path

LINES = ["LAMOKA1-", "DEV-BRAIN"]
FIGLET_FONT = "poison"
FONT_STACK = ("ui-monospace,'JetBrains Mono','SF Mono',Menlo,Consolas,"
              "'DejaVu Sans Mono',monospace")
FONT_SIZE = 16
CHAR_W = 9.6          # monospace advance at 16px
LINE_H = 19.0
BLOCK_GAP = 30.0
MARGIN_X = 8.0
TOP_Y = 22.0

# The Flamingo & Cactus palette, left to right, with the Lamoka1-half
# banner's colour band boundaries as fractions of the line width.
PALETTE = [
    "rgb(100%, 0%, 43.137255%)",
    "rgb(100%, 20%, 40%)",
    "rgb(100%, 40%, 20%)",
    "rgb(100%, 66.666667%, 0%)",
    "rgb(72.156863%, 66.666667%, 13.333333%)",
    "rgb(47.843137%, 60.392157%, 22.745098%)",
    "rgb(34.509804%, 50.588235%, 34.117647%)",
]
BREAKS = [0.130, 0.261, 0.435, 0.609, 0.783, 0.913]


def escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def color_for(frac):
    for start, color in zip(BREAKS, PALETTE):
        if frac < start:
            return color
    return PALETTE[-1]


def figlet(text):
    art = pyfiglet.figlet_format(text, font=FIGLET_FONT, width=100000)
    rows = [r.rstrip() for r in art.split("\n")]
    while rows and not rows[0].strip():
        rows.pop(0)
    while rows and not rows[-1].strip():
        rows.pop()
    return rows


def run_spans(line):
    """Consecutive characters that share a colour become one tspan."""
    out = []
    run_char, run_color, run = None, None, []
    for x, ch in enumerate(line):
        color = color_for(x / max(1, len(line) - 1))
        if ch == " ":
            ch_out = " "
        else:
            ch_out = escape(ch)
        if color != run_color and run:
            out.append((run_color, "".join(run)))
            run = []
        run_color = color
        run.append(ch_out)
    if run:
        out.append((run_color, "".join(run)))
    return out


def build():
    blocks = [figlet(line) for line in LINES]
    width = max(len(r) for block in blocks for r in block)
    canvas_w = int(MARGIN_X * 2 + width * CHAR_W + 10)
    canvas_h = int(TOP_Y + len(blocks) * (10 * LINE_H) + (len(blocks) - 1) * BLOCK_GAP + 14)

    parts = []
    y = TOP_Y
    for block in blocks:
        for row in block:
            spans = run_spans(row)
            if not any(chars.strip() for _, chars in spans):
                y += LINE_H
                continue
            tspans = "".join(
                '<tspan fill="%s" xml:space="preserve">%s</tspan>' % (color, chars)
                for color, chars in spans
            )
            parts.append(
                '<text x="%.1f" y="%.1f" xml:space="preserve" font-family="%s" '
                'font-size="%d" font-weight="bold">%s</text>'
                % (MARGIN_X, y, FONT_STACK, FONT_SIZE, tspans)
            )
            y += LINE_H
        y += BLOCK_GAP

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="Lamoka1-DEV-Brain">\n'
        % (canvas_w, canvas_h, canvas_w, canvas_h)
    ) + "\n".join(parts) + "\n</svg>\n"


def main():
    root = Path(__file__).resolve().parent.parent
    svg = build()
    for name in ("lamoka1-dev-brain-header-light.svg", "lamoka1-dev-brain-header-dark.svg"):
        (root / "Images" / name).write_text(svg, encoding="utf-8")
        print("wrote", name, len(svg), "bytes")


if __name__ == "__main__":
    main()
