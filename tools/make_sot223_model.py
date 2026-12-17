#!/usr/bin/env python3
"""Generate a realistic 3D STEP model of U2 (EVVO AMS1117-3.3, SOT-223)
for the Lamoka1-DEV-Brain KiCad project.

Built from the EVVO AMS1117 datasheet (package outline, SOT-223-3L) and
the Advanced Monolithic AMS1117 datasheet (AMS DRW# 042292, JEDEC
TO-261 style):
  * Body length D 6.50 mm (model Y; 6.3-6.7 nominal), width E1 3.50 mm
    (model X; 3.50 +/- 0.30), height ~1.65 mm nominal (max 1.80).
  * Overall lead span E 7.00 mm (7.00 +/- 0.30), 3 gull-wing leads on
    one side at 2.30 mm pitch, width 0.70 mm, thickness 0.25 mm; large
    thermal tab on the opposite side, width 3.00 mm (3.00 +/- 0.20)
    with a 0.90-1.15 mm solder foot.
  * Marking: "AMS1117" over "3.3 xxxx" (EVVO datasheet pin-configuration
    drawing; xxxx is the lot/date code, modelled here as the sample code
    "1234").

Coordinate system matches the SOT-223 footprint as used on the board
(model local coordinates, 3D model Y-up, +Z out of the board; the
footprint applies a -90 deg model rotation):
  body long axis along model Y; 3 leads on the -X side at model
  Y = +2.30 (pin 1), 0, -2.30; tab on the +X side at Y = 0.

Requires CadQuery 2.x:  pip install cadquery
Usage:  python make_sot223_model.py [output.step]
"""
import sys

import cadquery as cq

# ---------------- parameters (mm) ----------------
BODY_X = 3.50        # body width E1
BODY_Y = 6.50        # body length D
H = 1.65             # nominal overall height
STANDOFF = 0.10      # body standoff
LEAD_SPAN = 7.00     # E nominal overall span across leads/tab
LEAD_W = 0.70        # b nominal
LEAD_T = 0.25        # c
TAB_W = 3.00         # b2 nominal
PITCH = 2.30

FILLET_VERT = 0.15
CHAM_TOP = 0.12
CHAM_BOT = 0.08
INK_T = 0.005
FONT = "/usr/share/fonts/liberation-sans-fonts/LiberationSans-Bold.ttf"


def rgb(r, g, b):
    return (r / 255.0, g / 255.0, b / 255.0)


C_BODY = rgb(35, 35, 37)
C_LEAD = rgb(199, 200, 198)
C_INK = rgb(200, 200, 194)


def make_body():
    return (
        cq.Workplane("XY")
        .workplane(offset=STANDOFF)
        .box(BODY_X, BODY_Y, H - STANDOFF, centered=(True, True, False))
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


def make_lead(sign, yc, width):
    """Gull-wing lead/tab on +X (sign=+1) or -X (sign=-1), centred at yc."""
    tip = LEAD_SPAN / 2
    bx = BODY_X / 2 - 0.15   # embed 0.15 into the moulded body
    # profile: shoulder exits body at z~0.80, bends down to a 1.05 mm foot
    prof = [
        (bx, 0.76),
        (bx, 1.01),
        (1.98, 1.01),
        (2.45, 0.25),
        (tip, 0.25),
        (tip, 0.00),
        (2.32, 0.00),
        (2.02, 0.76),
    ]
    pts = [(sign * x, z) for x, z in prof]
    if sign < 0:
        pts = list(reversed(pts))
    lead = (
        cq.Workplane("XZ")
        .polyline(pts)
        .close()
        .extrude(width / 2.0, both=True)
        .val()
    )
    return lead.translate((0, yc, 0))


def centered_text_rot(txt, size, z, x_center):
    """Text rotated 90 deg: reads along model +Y, glyph-up toward -X."""
    t = (
        cq.Workplane("XY")
        .workplane(offset=z)
        .text(txt, size, INK_T, fontPath=FONT, combine=True)
        .val()
    )
    t = t.rotate((0, 0, 0), (0, 0, 1), 90)
    bb = t.BoundingBox()
    cy = -(bb.ymin + bb.ymax) / 2
    return t.translate((x_center - (bb.xmin + bb.xmax) / 2, cy, 0))


def make_marking():
    z = H - 0.001
    # screen-up is -model X, so the first line sits at smaller X
    line1 = centered_text_rot("AMS1117", 0.62, z, -0.31)
    line2 = centered_text_rot("3.3 1234", 0.52, z, 0.34)
    return [line1, line2]


def build():
    asm = cq.Assembly()
    asm.add(make_body(), name="body", color=cq.Color(*C_BODY))
    for i, yc in enumerate((2.30, 0.0, -2.30)):
        asm.add(make_lead(-1, yc, LEAD_W), name=f"lead_{i+1}", color=cq.Color(*C_LEAD))
    asm.add(make_lead(+1, 0.0, TAB_W), name="tab", color=cq.Color(*C_LEAD))
    for i, m in enumerate(make_marking()):
        asm.add(m, name=f"mark_{i}", color=cq.Color(*C_INK))
    return asm


if __name__ == "__main__":
    import os
    default_out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "HARDWARE", "Kicad files", "components", "3dmodels",
        "SOT-223.step",
    )
    out = sys.argv[1] if len(sys.argv) > 1 else default_out
    asm = build()
    asm.save(out, exportType="STEP")
    print("wrote", out)
