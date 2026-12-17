#!/usr/bin/env python3
"""Generate a realistic 3D STEP model of U1 (Raspberry Pi RP2354A, SC1511-A4)
for the Lamoka1-DEV-Brain KiCad project.

Built from the published RP2350/RP2354 datasheet (Release 9, 2026-11-19),
section 14.1 Figure 147 (QFN-60 package drawing) and section 14.4:
  * Body 7.00 x 7.00 mm, overall height A = 0.85 mm nominal (0.80-0.90 max),
    standoff A1 = 0.000-0.050 mm, lead-frame thickness A3 = 0.203 mm REF.
  * 60 terminals, 15 per side, pitch 0.40 mm BSC, terminal width b = 0.18 mm
    nominal, terminal length L = 0.40 mm nominal.
  * Exposed pad 3.40 x 3.40 mm nominal (3.35-3.45) centred on the bottom.
  * Pin 1 upper-left with a laser-marked dot; two-line light grey laser
    marking on the top ("RP2354A0A4" for the A4 stepping / SC1511-A4, and a
    sample lot code in the style of the official RP2350 render). The exact
    lot/date field varies per unit; orientation relative to pin 1 is not
    documented and is chosen readable with pin 1 at upper-left.
  * Black moulded epoxy body, matte-tin plated terminals and exposed pad.

Coordinate system matches the KiCad footprint
QFN-60-1EP_7x7mm_P0.4mm_EP3.4x3.4mm (3D model Y-up, +Z out of the board):
  pin 1 upper-left, pins 1-15 down the left side, 16-30 along the bottom,
  31-45 up the right side, 46-60 along the top.

Requires CadQuery 2.x:  pip install cadquery
Usage:  python make_qfn60_model.py [output.step]
"""
import sys

import cadquery as cq

# ---------------- parameters (mm) ----------------
BODY = 7.00          # D / E body size
H = 0.85             # A nominal overall height
STANDOFF = 0.03      # A1 (0..0.05)
A3 = 0.203           # lead-frame / exposed pad thickness REF
N_SIDE = 15          # 60 terminals total
PITCH = 0.40
TERM_W = 0.18        # b nominal
TERM_L = 0.40        # L nominal
EP = 3.40            # D2/E2 exposed pad

FILLET_VERT = 0.06   # small moulded corner radius
CHAM_TOP = 0.05      # top edge break
CHAM_BOT = 0.02      # bottom edge break

INK_T = 0.005
FONT = "/usr/share/fonts/liberation-sans-fonts/LiberationSans-Regular.ttf"


def rgb(r, g, b):
    """STEP COLOUR_RGB values as KiCad displays them (direct 0..1 display RGB)."""
    return (r / 255.0, g / 255.0, b / 255.0)


C_BODY = rgb(36, 36, 38)       # black moulded epoxy
C_TERM = rgb(198, 199, 197)    # matte tin plated terminals / e-pad
C_INK = rgb(182, 182, 176)     # light grey laser marking


def terminal_rects():
    """Return (cx, cy, sx, sy) axis-aligned terminal footprints in model XY.

    sx is the radial (length) span, sy the tangential width; the outer face
    lies on the package edge at +/-BODY/2.
    """
    half = BODY / 2
    offs = [(k - (N_SIDE - 1) / 2) * PITCH for k in range(N_SIDE)]
    rects = []
    for t in offs:
        # left side (pins 1-15, top to bottom)
        rects.append((-half + TERM_L / 2, t, TERM_L, TERM_W))
        # bottom side (pins 16-30, left to right)
        rects.append((t, -half + TERM_L / 2, TERM_W, TERM_L))
        # right side (pins 31-45, bottom to top)
        rects.append((half - TERM_L / 2, t, TERM_L, TERM_W))
        # top side (pins 46-60, right to left)
        rects.append((t, half - TERM_L / 2, TERM_W, TERM_L))
    return rects


def make_body():
    b = (
        cq.Workplane("XY")
        .workplane(offset=STANDOFF)
        .box(BODY, BODY, H - STANDOFF, centered=(True, True, False))
        .edges("|Z")
        .fillet(FILLET_VERT)
        .faces(">Z")
        .edges()
        .chamfer(CHAM_TOP)
        .faces("<Z")
        .edges()
        .chamfer(CHAM_BOT)
        .val()
    )
    # cut terminal notches open to the package edge and the bottom e-pad recess
    cutters = []
    half = BODY / 2
    for cx, cy, sx, sy in terminal_rects():
        # extend the cutter 0.02 mm past the package edge so the notch is open
        if abs(cx) > abs(cy):
            csx = sx + 0.04
            csy = sy
            cx2 = cx + (0.02 if cx > 0 else -0.02)
        else:
            csx = sx
            csy = sy + 0.04
            cx2 = cx
            cy2 = cy + (0.02 if cy > 0 else -0.02)
        if abs(cx) > abs(cy):
            cy2 = cy
        c = (
            cq.Workplane("XY")
            .box(csx, csy, A3 + 0.02, centered=(True, True, False))
            .translate((cx2, cy2, STANDOFF - 0.02))
            .val()
        )
        cutters.append(c)
    ep_cut = (
        cq.Workplane("XY")
        .box(EP, EP, A3 + 0.02, centered=(True, True, False))
        .translate((0, 0, STANDOFF - 0.02))
        .val()
    )
    cutters.append(ep_cut)
    cutter = cq.Compound.makeCompound(cutters)
    body = cq.Workplane("XY", obj=b).cut(cq.Workplane("XY", obj=cutter)).val().clean()
    return body


def make_terminals():
    """60 tin-plated terminals; each sits in its body notch, bottom at z=0."""
    solids = []
    for cx, cy, sx, sy in terminal_rects():
        t = (
            cq.Workplane("XY")
            .box(sx, sy, A3, centered=(True, True, False))
            .translate((cx, cy, 0.0))
            .val()
        )
        solids.append(t)
    return solids


def make_epad():
    return (
        cq.Workplane("XY")
        .box(EP, EP, A3, centered=(True, True, False))
        .val()
    )


def centered_text(txt, size, z, center_y):
    t = (
        cq.Workplane("XY")
        .workplane(offset=z)
        .text(txt, size, INK_T, fontPath=FONT, combine=True)
        .val()
    )
    bb = t.BoundingBox()
    return t.translate((-(bb.xmin + bb.xmax) / 2, center_y - (bb.ymin + bb.ymax) / 2, 0))


def make_marking():
    z = H - 0.001
    line1 = centered_text("RP2354A0A4", 0.42, z, 0.32)
    line2 = centered_text("P6PS56.3G TTT", 0.32, z, -0.26)
    dot = (
        cq.Workplane("XY")
        .workplane(offset=z)
        .center(-2.95, 2.95)
        .circle(0.13)
        .extrude(INK_T)
        .val()
    )
    return [line1, line2, dot]


def build():
    asm = cq.Assembly()
    asm.add(make_body(), name="body", color=cq.Color(*C_BODY))
    asm.add(make_epad(), name="epad", color=cq.Color(*C_TERM))
    for i, t in enumerate(make_terminals()):
        asm.add(t, name=f"term_{i+1:02d}", color=cq.Color(*C_TERM))
    for i, m in enumerate(make_marking()):
        asm.add(m, name=f"mark_{i}", color=cq.Color(*C_INK))
    return asm


if __name__ == "__main__":
    import os
    default_out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "HARDWARE", "Kicad files", "components", "3dmodels",
        "QFN-60_L7.0-W7.0-P0.40-TL-EP3.4.step",
    )
    out = sys.argv[1] if len(sys.argv) > 1 else default_out
    asm = build()
    asm.save(out, exportType="STEP")
    print("wrote", out)
