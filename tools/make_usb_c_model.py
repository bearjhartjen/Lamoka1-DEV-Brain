#!/usr/bin/env python3
"""Generate a realistic 3D STEP model of J3 (HRO Electronics TYPE-C-31-M-12,
16-pin USB 2.0 Type-C receptacle, SMD contacts + THT shield tabs) for the
Lamoka1-DEV-Brain KiCad project.

Built from the HRO/LCSC drawing (C165948), the repo footprint
USB_C_Receptacle_HRO_TYPE-C-31-M-12, the GCT USB4105 reference drawing
(USB-C interface opening 8.34 +0.06/-0.02 x 2.56 +/-0.04 mm) and LCSC
product photos:
  * Shell 8.94 mm wide x 7.30 mm deep (front y=-3.675, rear y=+3.625),
    3.16 mm tall (z=0.15..3.31), 0.30 mm shell wall around the
    rounded-rectangle 8.34 x 2.56 mm mating opening.
  * Stamped top shell windows seen in the product photos, black LCP rear
    contact carrier and tongue, 12 gold SMD contact tails on the board
    matching the footprint pads (0.60 mm wide outer power pads, 0.30 mm
    inner signal pads), 4 through-hole shield tabs at x=+/-4.32,
    y=+3.13 and y=-1.05, and 2 locating pegs at x=+/-2.89, y=+2.60.
  * Stainless steel shell / nickel finish, black LCP insulator, gold
    contacts (materials per the comparable GCT USB4105 specification).

Model coordinates match the KiCad footprint (3D model Y-up, +Z out of the
board); front/mating face is at model -Y, SMD contact tails at +Y.

Requires CadQuery 2.x:  pip install cadquery
Usage:  python make_usb_c_model.py [output.step]
"""
import sys

import cadquery as cq

# ---------------- parameters (mm) ----------------
W = 8.94             # shell width
DEPTH = 7.30         # shell depth front-to-back
Y_FRONT = -3.675
Y_REAR = 3.625
Z_BOT = 0.15
Z_TOP = 3.31
SHELL_WALL = 0.30
OPEN_W = 8.34        # USB-C mating opening
OPEN_H = 2.56
R_OUT = 1.35
R_IN = 1.05

# SMD contact tails (x centre, width) matching the HRO footprint pads
PADS = [
    (-3.25, 0.55), (-2.45, 0.55), (-1.75, 0.25), (-1.25, 0.25),
    (-0.75, 0.25), (-0.25, 0.25), (0.25, 0.25), (0.75, 0.25),
    (1.25, 0.25), (1.75, 0.25), (2.45, 0.55), (3.25, 0.55),
]
SHIELD_TABS = [(3.13, 1.50), (-1.05, 1.00)]   # (y centre, y length), both sides
PEG_X = 2.89
PEG_Y = 2.60


def rgb(r, g, b):
    return (r / 255.0, g / 255.0, b / 255.0)


C_SHELL = rgb(178, 181, 185)   # stainless steel / nickel plated shell
C_PLASTIC = rgb(25, 25, 27)    # black LCP insulator
C_GOLD = rgb(209, 175, 96)     # gold-plated contacts


def rounded_profile_solid(width, height, depth, radius, center_z):
    """Rounded-rectangle prism: X width, Z height, Y depth (centred)."""
    solid = (
        cq.Workplane("XY")
        .box(width, height, depth, centered=(True, True, True))
        .translate((0, center_z, 0))
        .edges("|Z")
        .fillet(radius)
        .val()
    )
    # local (x, y_profile, z_depth) -> global (x, z_profile, y_depth)
    solid = solid.rotate((0, 0, 0), (1, 0, 0), 90)
    return solid


def make_shell():
    depth = Y_REAR - Y_FRONT
    center_y = (Y_FRONT + Y_REAR) / 2
    center_z = (Z_BOT + Z_TOP) / 2
    outer = rounded_profile_solid(W, Z_TOP - Z_BOT, depth, R_OUT, center_z)
    inner = rounded_profile_solid(OPEN_W, OPEN_H, depth + 0.4, R_IN, center_z)
    shell = cq.Workplane("XY", obj=outer).cut(cq.Workplane("XY", obj=inner)).val()
    shell = shell.translate((0, center_y, 0))

    # stamped top-shell windows (two side slots + one central slot)
    cutouts = []
    for cx, cy, sx, sy, r in (
        (-2.72, 2.15, 1.05, 0.42, 0.14),
        (2.72, 2.15, 1.05, 0.42, 0.14),
        (0.0, 1.35, 0.62, 0.32, 0.10),
    ):
        c = (
            cq.Workplane("XY")
            .box(sx, sy, 0.60, centered=(True, True, True))
            .edges("|Z")
            .fillet(r)
            .val()
            .translate((cx, cy, 3.16))
        )
        cutouts.append(c)
    shell = cq.Workplane("XY", obj=shell).cut(
        cq.Workplane("XY", obj=cq.Compound.makeCompound(cutouts))
    ).val().clean()

    # 4 through-hole shield tabs continuing down from the shell side walls
    tabs = []
    for sx in (-1, 1):
        x_out = sx * W / 2
        x_in = sx * (W / 2 - SHELL_WALL)
        x0, x1 = min(x_out, x_in), max(x_out, x_in)
        for yc, ylen in SHIELD_TABS:
            t = (
                cq.Workplane("XY")
                .box(x1 - x0, ylen, 1.45, centered=(False, False, False))
                .translate((x0, yc - ylen / 2, -0.95))
                .val()
            )
            tabs.append(t)
    return [shell] + tabs


def make_tongue():
    tongue = (
        cq.Workplane("XY")
        .box(6.60, 6.45, 0.66, centered=(True, True, False))
        .translate((0, -0.225, 1.40))
        .edges("|Z")
        .fillet(0.30)
        .val()
    )
    # gold contacts on both faces of the tongue, visible through the opening
    strips = []
    for i in range(12):
        x = -2.75 + 0.5 * i
        for z0 in (2.058, 1.368):
            s = (
                cq.Workplane("XY")
                .box(0.22, 0.58, 0.032, centered=(True, True, False))
                .translate((x, -3.08, z0))
                .val()
            )
            strips.append(s)
    return tongue, strips


def make_rear():
    block = (
        cq.Workplane("XY")
        .box(8.20, 0.68, 2.89, centered=(True, True, False))
        .translate((0, 3.24, 0.06))
        .edges("|Z")
        .fillet(0.22)
        .val()
    )
    tails = []
    for x, pw in PADS:
        t = (
            cq.Workplane("XY")
            .box(pw, 0.66, 0.12, centered=(True, True, False))
            .translate((x, 3.77, 0.0))
            .val()
        )
        tails.append(t)
    return block, tails


def make_pegs():
    pegs = []
    for sx in (-1, 1):
        p = (
            cq.Workplane("XY")
            .workplane(offset=-0.65)
            .center(sx * PEG_X, PEG_Y)
            .circle(0.30)
            .extrude(0.85)
            .val()
        )
        pegs.append(p)
    return pegs


def build():
    asm = cq.Assembly()
    shell_parts = make_shell()
    asm.add(shell_parts[0], name="shell", color=cq.Color(*C_SHELL))
    for i, t in enumerate(shell_parts[1:]):
        asm.add(t, name=f"shield_tab_{i+1}", color=cq.Color(*C_SHELL))
    tongue, strips = make_tongue()
    block, tails = make_rear()
    asm.add(tongue, name="tongue", color=cq.Color(*C_PLASTIC))
    asm.add(block, name="rear_block", color=cq.Color(*C_PLASTIC))
    for i, s in enumerate(strips):
        asm.add(s, name=f"contact_{i+1:02d}", color=cq.Color(*C_GOLD))
    for i, t in enumerate(tails):
        asm.add(t, name=f"tail_{i+1:02d}", color=cq.Color(*C_GOLD))
    for i, p in enumerate(make_pegs()):
        asm.add(p, name=f"peg_{i+1}", color=cq.Color(*C_PLASTIC))
    return asm


if __name__ == "__main__":
    import os
    default_out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "HARDWARE", "Kicad files", "components", "3dmodels",
        "USB-C_SMD-TYPE-C-31-M-12_1.step",
    )
    out = sys.argv[1] if len(sys.argv) > 1 else default_out
    asm = build()
    asm.save(out, exportType="STEP")
    print("wrote", out)
