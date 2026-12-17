#!/usr/bin/env python3
"""Generate a realistic 3D STEP model of X1 (Abracon ABM8-272-T3,
3.2 x 2.5 mm seam-sealed ceramic SMD crystal) for the Lamoka1-DEV-Brain.

Built from the Abracon ABM8 datasheet (outline drawing, p.2) and the
ABM8-272-T3 drawing #456603 Rev B (2024-09-16):
  * Body 3.20 x 2.50 mm, overall height 0.80 mm max (previous generic
    model was 0.64 mm high, the ABM82 height class).
  * Seam-sealed construction: dark ceramic base with a nickel/silver
    metal lid (~2.78 x 2.08 mm, rounded corners, one chamfered corner --
    the datasheet notes the chamfer may be on pin 1, 3 or 4).
  * Bottom termination pads: four 0.90 x 0.70 mm pads centred at
    (+/-1.05, +/-0.75) mm, gold/Ni finish, per the datasheet bottom view.
  * No top marking is published for ABM8-272-T3, so the lid is left
    unmarked rather than inventing a marking.

Model local coordinates: long axis (3.20 mm) along X, width (2.50 mm)
along Y, Z up from the PCB. The board footprint rotates the model 90 deg.

Requires CadQuery 2.x:  pip install cadquery
Usage:  python make_crystal_model.py [output.step]
"""
import sys

import cadquery as cq

# ---------------- parameters (mm) ----------------
L = 3.20
W = 2.50
H = 0.80
BASE_T = 0.53        # ceramic base height (lid top reaches 0.80)
LID_L = 2.78         # metal lid length
LID_W = 2.08         # metal lid width
LID_T = 0.25         # lid thickness above the seam ring
SEAM_T = 0.025
PAD_L = 0.90         # bottom pad size along X
PAD_W = 0.70         # bottom pad size along Y
PAD_X = 1.05         # pad centres (+/-)
PAD_Y = 0.75
PAD_T = 0.035

C_CHAM = 0.22        # body corner chamfer
C_TOP = 0.04
LID_R = 0.28         # lid corner radius
LID_CHAM = 0.24      # one chamfered corner on the lid


def rgb(r, g, b):
    return (r / 255.0, g / 255.0, b / 255.0)


C_BASE = rgb(42, 41, 41)       # dark ceramic base
C_LID = rgb(191, 193, 196)     # nickel/silver seam-sealed metal lid
C_SEAM = rgb(176, 154, 108)    # gold braze/seam ring
C_PAD = rgb(207, 178, 122)     # gold/Ni bottom termination


def make_base():
    b = (
        cq.Workplane("XY")
        .workplane(offset=PAD_T)
        .box(L, W, BASE_T - PAD_T, centered=(True, True, False))
        .edges("|Z")
        .chamfer(C_CHAM)
        .faces(">Z")
        .edges()
        .chamfer(C_TOP)
        .val()
    )
    return b


def make_lid():
    z0 = PAD_T + BASE_T - PAD_T + SEAM_T   # = BASE_T + SEAM_T
    lid = (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .box(LID_L, LID_W, H - z0, centered=(True, True, False))
        .edges("|Z")
        .fillet(LID_R)
        .faces(">Z")
        .edges()
        .chamfer(0.03)
        .val()
    )
    # chamfer one long-side corner of the lid (datasheet: one corner)
    cut = (
        cq.Workplane("XY")
        .workplane(offset=z0 - 0.01)
        .polyline([(LID_L / 2 - LID_CHAM, LID_W / 2 + 0.1),
                   (LID_L / 2 + 0.1, LID_W / 2 + 0.1),
                   (LID_L / 2 + 0.1, LID_W / 2 - LID_CHAM)])
        .close()
        .extrude(H - z0 + 0.02)
        .val()
    )
    return cq.Workplane("XY", obj=lid).cut(cq.Workplane("XY", obj=cut)).val().clean()


def make_seam():
    """Thin gold-colored seam ring visible between base and lid."""
    z0 = BASE_T - 0.004
    outer = (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .box(LID_L + 0.08, LID_W + 0.08, SEAM_T + 0.01, centered=(True, True, False))
        .edges("|Z")
        .fillet(LID_R + 0.04)
        .val()
    )
    inner = (
        cq.Workplane("XY")
        .workplane(offset=z0 - 0.01)
        .box(LID_L - 0.10, LID_W - 0.10, SEAM_T + 0.04, centered=(True, True, False))
        .edges("|Z")
        .fillet(max(LID_R - 0.05, 0.05))
        .val()
    )
    return cq.Workplane("XY", obj=outer).cut(cq.Workplane("XY", obj=inner)).val().clean()


def make_pads():
    pads = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            p = (
                cq.Workplane("XY")
                .box(PAD_L, PAD_W, PAD_T, centered=(True, True, False))
                .translate((sx * PAD_X, sy * PAD_Y, 0.0))
                .edges("|Z")
                .fillet(0.06)
                .val()
            )
            pads.append(p)
    return pads


def build():
    asm = cq.Assembly()
    asm.add(make_base(), name="base", color=cq.Color(*C_BASE))
    asm.add(make_seam(), name="seam", color=cq.Color(*C_SEAM))
    asm.add(make_lid(), name="lid", color=cq.Color(*C_LID))
    for i, p in enumerate(make_pads()):
        asm.add(p, name=f"pad_{i+1}", color=cq.Color(*C_PAD))
    return asm


if __name__ == "__main__":
    import os
    default_out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "HARDWARE", "Kicad files", "components", "3dmodels",
        "CRYSTAL-SMD_4P-L3.2-W2.5-BL.step",
    )
    out = sys.argv[1] if len(sys.argv) > 1 else default_out
    asm = build()
    asm.save(out, exportType="STEP")
    print("wrote", out)
