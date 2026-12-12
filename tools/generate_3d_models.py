#!/usr/bin/env python3
"""Generate the Dev-Brain 3D models (STEP) from scratch.

Every model here is original parametric geometry, dimensioned from package
drawings / datasheets (facts, not copied CAD). No vendor or library STEP
file is used, so the models can be redistributed with the repo.

Conventions (verified against KiCad 10.0.8 rendering):
  * Origin at the footprint origin, Z up from the board surface.
  * STEP +X = footprint +X, STEP +Y = footprint -Y (KiCad flips Y).
  * Units mm. Board model tags all use offset (0,0,0), scale (1,1,1),
    rotate (0,0,0) -- the geometry itself carries the orientation.

Requires: build123d  (pip install build123d)
Usage:    python3 tools/generate_3d_models.py [substring ...]
          With arguments, only models whose filename contains one of the
          substrings are (re)generated; the rest are left untouched.
Output:   HARDWARE/Kicad files/components/3dmodels/*.step
"""
from __future__ import annotations

import sys
from pathlib import Path

from build123d import Align, Box, Cylinder, Pos, Rot, export_step

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "HARDWARE" / "Kicad files" / "components" / "3dmodels"


def box(x, y, z, sx, sy, sz):
    """Box centred at (x, y) in STEP XY, sitting on z (bottom at z)."""
    return Pos(x, y, z) * Box(sx, sy, sz, align=(Align.CENTER, Align.CENTER, Align.MIN))


def chip(name, lx, ly, height, cap_h):
    """Chip passive: body with slightly taller end terminations."""
    body_h = height - 0.05
    parts = [box(0, 0, 0, lx, ly, body_h)]
    cap_w = min(0.35 * lx, 0.45)
    for sx in (-1, 1):
        parts.append(box(sx * (lx / 2 - cap_w / 2), 0, 0, cap_w, ly, cap_h))
    return name, union(*parts)


def union(*parts):
    out = parts[0]
    for p in parts[1:]:
        out = out + p
    return out


def save(name, shape):
    path = OUT / name
    export_step(shape, str(path))
    bb = shape.bounding_box()
    print(f"{name:52s} {bb.size.X:5.2f} x {bb.size.Y:5.2f} x {bb.size.Z:5.2f} mm")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only = [a.lower() for a in sys.argv[1:]]
    models = []

    # --- Chip passives (footprint sizes are the package codes) -------------
    # Heights: Yageo RC0402 0.35 / RC0603 0.45; Samsung CL05 0.50 / CL10 0.80;
    # Murata GRM31C 3216 10uF 1.25.
    models += [
        chip("R_0402_1005Metric.step", 1.0, 0.5, 0.35, 0.35),
        chip("R_0603_1608Metric.step", 1.6, 0.8, 0.45, 0.45),
        chip("C_0402_1005Metric.step", 1.0, 0.5, 0.50, 0.50),
        chip("C_0603_1608Metric.step", 1.6, 0.8, 0.80, 0.80),
        chip("C_1206_3216Metric.step", 3.2, 1.6, 1.25, 1.25),
    ]

    # --- Abracon AOTA-B201610S3R3-101-T inductor: 2.0 x 1.6 x 1.0 ----------
    # (Abracon datasheet: "2.0 x 1.6 x 1.0 mm"). Terminals wrap the ends.
    parts = [box(0, 0, 0, 2.0, 1.6, 0.85)]
    for sx in (-1, 1):
        parts.append(box(sx * 0.85, 0, 0, 0.3, 1.6, 0.35))
    parts.append(box(0, 0, 0.85, 2.0, 1.6, 0.15))
    models.append(("IND-SMD_L2.0-W1.6_AOTA-B201610S3R3-101-T.step", union(*parts)))

    # --- Abracon ABM8 crystal: footprint 2.5 (X) x 3.2 (Y), 0.8 thick ------
    parts = [box(0, 0, 0.08, 2.5, 3.2, 0.72), box(0, 0, 0, 2.5, 3.2, 0.08)]
    models.append(("CRYSTAL-SMD_4P-L3.2-W2.5-BL.step", union(*parts)))

    # --- WS2812B PLCC4: 5.0 x 5.0 x 1.6, round lens on top -----------------
    parts = [box(0, 0, 0, 5.0, 5.0, 1.35)]
    parts.append(Pos(0, 0, 1.35) * Cylinder(1.5, 0.25, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    for sx in (-1, 1):  # side leads visible at the pad rows (fp y = +/-1.65)
        for sy in (-1, 1):
            parts.append(box(sx * 2.55, -sy * 1.65, 0, 0.3, 0.9, 0.25))
    models.append(("LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm.step", union(*parts)))

    # --- TI DBV SOT-23-5 (SN74AHCT1G125): body 2.8 x 2.9, max h 1.45 -------
    # TI package drawing MPDS018T. Footprint: pins 1-3 at fp x=-1.1375
    # (y -0.95/0/+0.95), pins 4-5 at fp x=+1.1375. STEP y = -fp y.
    parts = [box(0, 0, 0.15, 2.8, 2.9, 1.05)]
    for fx, fy in [(-1.1375, -0.95), (-1.1375, 0), (-1.1375, 0.95),
                   (1.1375, 0.95), (1.1375, -0.95)]:
        side = 1 if fx > 0 else -1
        parts.append(box(side * 1.62, -fy, 0, 0.55, 0.32, 0.18))
        parts.append(box(side * 1.42, -fy, 0.18, 0.25, 0.32, 0.5))
    # pin-1 dot (fp -1.1375/-0.95 -> STEP -1.1375/+0.95)
    parts.append(Pos(-1.0, 0.95, 1.20) * Cylinder(0.22, 0.06,
                                                  align=(Align.CENTER, Align.CENTER, Align.MIN)))
    models.append(("SOT-23-5.step", union(*parts)))

    # --- SOT-223 (AMS1117): body 6.5 (X) x 3.5 (Y) x 1.6 --------------------
    # Footprint: three leads at fp y=+3.2004 (x -2.3/0/+2.3), tab at fp
    # y=-3.2004. In STEP, leads go to -Y and the tab to +Y.
    parts = [box(0, 0, 0.25, 6.5, 3.5, 1.35)]
    for lx in (-2.3, 0, 2.3):
        parts.append(box(lx, -2.3, 0, 0.89, 1.4, 0.3))          # foot
        parts.append(box(lx, -1.85, 0.3, 0.89, 0.5, 0.55))       # riser
    parts.append(box(0, 2.6, 0.15, 3.15, 1.9, 0.55))              # tab
    models.append(("SOT-223.step", union(*parts)))

    # --- RP2354A QFN-60: 7.0 x 7.0 x 0.85, 15 leads/side, EP 3.4x3.4 -------
    parts = [box(0, 0, 0.05, 7.0, 7.0, 0.80), box(0, 0, 0, 3.4, 3.4, 0.05)]
    offs = [-2.8 + 0.4 * i for i in range(15)]
    for o in offs:
        parts.append(box(o, -3.65, 0, 0.22, 0.7, 0.18))   # south
        parts.append(box(o, 3.65, 0, 0.22, 0.7, 0.18))    # north
        parts.append(box(-3.65, o, 0, 0.7, 0.22, 0.18))   # west
        parts.append(box(3.65, o, 0, 0.7, 0.22, 0.18))    # east
    # pin-1 dot: footprint pad 1 is at fp (-3.45, -2.80), so in STEP
    # coords (y flipped) it sits at (-3.45, +2.80); dot inset from there.
    parts.append(Pos(-2.9, 2.8, 0.85) * Cylinder(0.3, 0.05,
                                                  align=(Align.CENTER, Align.CENTER, Align.MIN)))
    models.append(("QFN-60_L7.0-W7.0-P0.40-TL-EP3.4.step", union(*parts)))

    # --- C&K PTS636 SM43J: 6.0 x 3.5 top-actuated tactile, h 2.5 ----------
    parts = [box(0, 0, 0, 6.0, 3.5, 2.0)]
    parts.append(Pos(0, 0, 2.0) * Cylinder(1.05, 0.5,
                                           align=(Align.CENTER, Align.CENTER, Align.MIN)))
    for sx in (-1, 1):
        parts.append(box(sx * 3.45, 0, 0, 0.9, 1.4, 0.3))
    models.append(("SW_Tactile_SPST_NO_Straight_CK_PTS636Sx25SMTRLFS.step", union(*parts)))

    # --- HRO TYPE-C-31-M-12 USB-C -------------------------------------------
    # HRO drawing: shell 8.94 wide x 3.26 high, depth 6.77, opening
    # 8.34 x 2.56, tongue inside. Footprint frame: contacts row at fp
    # y=-4.045, shell legs at fp y=-3.13/+1.05, x=+/-4.32. Mating face is
    # fp -Y, i.e. STEP +Y. Shell spans STEP y -1.77 (back) .. +5.0 (front).
    shell = box(0, 1.615, 0, 8.94, 6.77, 3.26)
    cavity = box(0, 3.2, 0.35, 8.34, 3.6, 2.56)
    tongue = box(0, 3.4, 1.15, 7.2, 3.2, 0.65)
    parts = [shell - cavity + tongue]
    for sx in (-1, 1):  # shell legs down to the SH pads (STEP y = -fp y)
        parts.append(box(sx * 4.32, 3.13, 0, 0.8, 1.8, 0.5))
        parts.append(box(sx * 4.32, -1.05, 0, 0.8, 1.4, 0.5))
    models.append(("USB-C_SMD-TYPE-C-31-M-12_1.step", union(*parts)))

    # --- Samtec TSW-113-07-G-S: 1x13 header ---------------------------------
    # Housing 2.54 wide, pins on 2.54 pitch from fp (0,0) to (0,30.48);
    # housing top 2.54 above board, -07 post 5.84 above housing (total
    # 8.38), pins extend 3.0 below the board. STEP y = -fp y.
    parts = [box(0, -15.24, 0, 2.54, 33.02, 2.54)]
    for i in range(13):
        parts.append(box(0, -i * 2.54, -3.0, 0.64, 0.64, 11.38))
    models.append(("PinHeader_1x13_P2.54mm_Vertical.step", union(*parts)))

    # --- Kemet T491 case B tantalum (C22): 3.5 x 2.8 x 1.9 ------------------
    # KEMET T491 datasheet, case B / 3528-21: L 3.5, W 2.8, H 1.9 (nominal).
    # Footprint pads at fp x = +/-1.54 (pad 1 at -X = anode). Raised stripe
    # on top at the pad-1 end marks polarity.
    parts = [box(0, 0, 0, 3.5, 2.8, 1.9)]
    for sx in (-1, 1):
        parts.append(box(sx * 1.55, 0, 0, 0.4, 2.8, 0.45))
    parts.append(box(-1.35, 0, 1.9, 0.35, 2.2, 0.06))
    models.append(("CP_EIA-3528-21_Kemet-B.step", union(*parts)))

    for name, shape in models:
        if only and not any(s in name.lower() for s in only):
            continue
        save(name, shape)


if __name__ == "__main__":
    main()
