#!/usr/bin/env python3
"""Generate a realistic 3D STEP model of U3 (TI SN74AHCT1G125DBVR, SOT-23-5)
for the Lamoka1-DEV-Brain KiCad project.

Built from the TI SN74AHCT1G125 datasheet (SCLS378P, package addendum
2026-10-23) and the DBV0005A package outline drawing 4214839/K (JEDEC
MO-178 / SOT-23-5):
  * Body 2.90 mm (length, model Y) x 1.60 mm (width, model X); drawing
    limits D 2.60-3.00, E1 1.45-1.75.
  * Overall height 1.45 mm max (nominal body height ~1.1 mm, standoff
    0.00-0.15 mm) -- the previous generic model was 1.55 mm tall.
  * 5 gull-wing leads, 0.95 mm pitch, width 0.40 mm (0.30-0.50), lead
    thickness 0.15 mm (0.08-0.22), over-all span 2.80 mm (2.75-3.05).
  * Top marking: one of the TI-listed DBV codes for this orderable part
    (37QH, 3BEF, B253, B25G, B25J, B25L, B25S); the sample code "B25G"
    is modelled, plus a pin-1 index dot at the upper-left (pin 1 corner).

Coordinate system matches the SOT-23-5 footprint (3D model Y-up, +Z out
of the board):
  pins 1,2,3 on the -X side at Y = +0.95, 0, -0.95;
  pins 4,5 on the +X side at Y = -0.95, +0.95; pin 1 upper-left.

Requires CadQuery 2.x:  pip install cadquery
Usage:  python make_sot23_5_model.py [output.step]
"""
import sys

import cadquery as cq

# ---------------- parameters (mm) ----------------
BODY_X = 1.60        # body width (E1 nominal)
BODY_Y = 2.90        # body length (D nominal)
H_BODY = 1.15        # nominal overall height (A max 1.45)
STANDOFF = 0.08      # A1 (0.00-0.15)
LEAD_SPAN = 2.80     # E nominal (2.75-3.05)
LEAD_W = 0.40        # b nominal (0.30-0.50)
LEAD_T = 0.15        # c nominal (0.08-0.22)
PITCH = 0.95

FILLET_VERT = 0.14
CHAM_TOP = 0.11
CHAM_BOT = 0.07
INK_T = 0.005
FONT = "/usr/share/fonts/liberation-sans-fonts/LiberationSans-Bold.ttf"


def rgb(r, g, b):
    return (r / 255.0, g / 255.0, b / 255.0)


C_BODY = rgb(35, 35, 37)
C_LEAD = rgb(199, 200, 198)
C_INK = rgb(190, 190, 184)


def make_body():
    return (
        cq.Workplane("XY")
        .workplane(offset=STANDOFF)
        .box(BODY_X, BODY_Y, H_BODY - STANDOFF, centered=(True, True, False))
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


def make_lead(sign, yc):
    """Gull-wing lead on +X (sign=+1) or -X (sign=-1) side, centred at yc."""
    tip = LEAD_SPAN / 2
    prof = [
        (0.72, 0.55),
        (0.86, 0.55),
        (1.03, 0.00),
        (tip, 0.00),
        (tip, LEAD_T),
        (1.06, 0.70),
        (0.72, 0.70),
    ]
    pts = [(sign * x, z) for x, z in prof]
    if sign < 0:
        pts = list(reversed(pts))
    lead = (
        cq.Workplane("XZ")
        .polyline(pts)
        .close()
        .extrude(LEAD_W / 2.0, both=True)
        .val()
    )
    return lead.translate((0, yc, 0))


def centered_text(txt, size, z):
    t = (
        cq.Workplane("XY")
        .workplane(offset=z)
        .text(txt, size, INK_T, fontPath=FONT, combine=True)
        .val()
    )
    # rotate 90 deg so the text runs along the package long axis (model Y)
    t = t.rotate((0, 0, 0), (0, 0, 1), 90)
    bb = t.BoundingBox()
    return t.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, 0))


def make_marking():
    z = H_BODY - 0.002
    text = centered_text("B25G", 0.56, z)
    dot = (
        cq.Workplane("XY")
        .workplane(offset=H_BODY - 0.001)
        .center(-0.42, 1.08)
        .circle(0.12)
        .extrude(0.010)
        .val()
    )
    return [text, dot]


def build():
    asm = cq.Assembly()
    asm.add(make_body(), name="body", color=cq.Color(*C_BODY))
    leads = []
    for yc in (0.95, 0.0, -0.95):
        leads.append(make_lead(-1, yc))
    for yc in (-0.95, 0.95):
        leads.append(make_lead(+1, yc))
    for i, ld in enumerate(leads):
        asm.add(ld, name=f"lead_{i+1}", color=cq.Color(*C_LEAD))
    for i, m in enumerate(make_marking()):
        asm.add(m, name=f"mark_{i}", color=cq.Color(*C_INK))
    return asm


if __name__ == "__main__":
    import os
    default_out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "HARDWARE", "Kicad files", "components", "3dmodels",
        "SOT-23-5.step",
    )
    out = sys.argv[1] if len(sys.argv) > 1 else default_out
    asm = build()
    asm.save(out, exportType="STEP")
    print("wrote", out)
