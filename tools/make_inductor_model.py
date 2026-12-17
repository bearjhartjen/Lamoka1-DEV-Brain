#!/usr/bin/env python3
"""Generate a realistic 3D STEP model of L1 (Abracon AOTA-B201610S3R3-101-T,
3.3 uH mini molded power inductor, 2016 / 0806) for the Lamoka1-DEV-Brain.

Built from the Abracon AOTA-B201610S series datasheet (3.3 uH part page /
mechanical drawing, Rev A 2024-09-13) and the official Abracon STEP model
(AOTA-B201610S.STEP):
  * Body 2.00 x 1.60 x 1.00 mm nominal (L 2.00 +/- 0.20, W 1.60 +/- 0.20,
    T 1.00 mm).
  * Two tin-plated end terminals: 0.60 mm long bottom pads (X 0.40 to 1.00
    and -0.40 to -1.00) of full 1.60 mm width and 0.05 mm pad thickness,
    leaving a 0.80 mm gap; the terminals wrap up the two end faces to the
    full package height and do not cross the top between the ends.
  * Dark charcoal molded body, light metallic tin terminals.
  * White ink polarity dot on the top face near one corner (datasheet:
    "Marking (White Ink polarity dot)"; the dot is not dimensioned, so
    0.20 mm diameter is used as a visual estimate). No value text.

Model local coordinates: length along X (2.00 mm), width along Y (1.60 mm),
Z up from the PCB; the board footprint applies a -90 deg rotation.

Requires CadQuery 2.x:  pip install cadquery
Usage:  python make_inductor_model.py [output.step]
"""
import sys

import cadquery as cq

# ---------------- parameters (mm) ----------------
L = 2.00
W = 1.60
H = 1.00
PAD_LEN = 0.60       # terminal length along L from each end
PAD_GAP = 0.80       # body gap between bottom pads
PAD_T = 0.05         # bottom pad thickness
END_WALL = 0.05      # terminal thickness on the end faces
DOT_R = 0.10
DOT_T = 0.010

FILLET_VERT = 0.12
CHAM_TOP = 0.07
CHAM_BOT = 0.03


def rgb(r, g, b):
    return (r / 255.0, g / 255.0, b / 255.0)


C_BODY = rgb(61, 62, 63)       # dark charcoal molded body
C_TERM = rgb(198, 203, 220)    # light metallic tin (cool grey tint)
C_INK = rgb(238, 238, 235)     # white polarity dot


def make_outer():
    return (
        cq.Workplane("XY")
        .box(L, W, H, centered=(True, True, False))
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


def intersect_box(shape, x0, x1, z0, z1):
    box = (
        cq.Workplane("XY")
        .box(x1 - x0, W + 1.0, z1 - z0, centered=(True, True, False))
        .translate(((x0 + x1) / 2, 0, z0))
        .val()
    )
    return cq.Workplane("XY", obj=shape).intersect(cq.Workplane("XY", obj=box)).val().clean()


def make_terminal(outer, sign):
    half = L / 2
    # bottom pad slab: 0.60 mm long from the package end, 0.05 mm thick
    if sign > 0:
        pad = intersect_box(outer, half - PAD_LEN, half + 0.1, -0.1, PAD_T)
        wall = intersect_box(outer, half - END_WALL, half + 0.1, -0.1, H + 0.1)
    else:
        pad = intersect_box(outer, -half - 0.1, -half + PAD_LEN, -0.1, PAD_T)
        wall = intersect_box(outer, -half - 0.1, -half + END_WALL, -0.1, H + 0.1)
    return cq.Workplane("XY", obj=pad).union(cq.Workplane("XY", obj=wall)).val().clean()


def make_dot():
    z = H - 0.001
    return (
        cq.Workplane("XY")
        .workplane(offset=z)
        .center(0.72, 0.50)
        .circle(DOT_R)
        .extrude(DOT_T)
        .val()
    )


def build():
    outer = make_outer()
    term_p = make_terminal(outer, +1)
    term_n = make_terminal(outer, -1)
    body = (
        cq.Workplane("XY", obj=outer)
        .cut(cq.Workplane("XY", obj=term_p))
        .cut(cq.Workplane("XY", obj=term_n))
        .val()
        .clean()
    )
    asm = cq.Assembly()
    asm.add(body, name="body", color=cq.Color(*C_BODY))
    asm.add(term_p, name="terminal_p", color=cq.Color(*C_TERM))
    asm.add(term_n, name="terminal_n", color=cq.Color(*C_TERM))
    asm.add(make_dot(), name="polarity_dot", color=cq.Color(*C_INK))
    return asm


if __name__ == "__main__":
    import os
    default_out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "HARDWARE", "Kicad files", "components", "3dmodels",
        "IND-SMD_L2.0-W1.6_AOTA-B201610S3R3-101-T.step",
    )
    out = sys.argv[1] if len(sys.argv) > 1 else default_out
    asm = build()
    asm.save(out, exportType="STEP")
    print("wrote", out)
