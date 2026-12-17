#!/usr/bin/env python3
"""Generate photo-accurate 3D STEP models for the SMD chip passives on
the Lamoka1-DEV-Brain board.

Capacitors (Class II MLCC, tan ceramic body, Ni/Sn silver end caps, no marking):
  * C_0402_1005Metric.step  Samsung CL05B104KO5NNNC (100 nF, 0402) and
    CL05A106MQ5NUNC (10 uF, 0402) and FH 0402CG150J500NT (15 pF, 0402):
    1.00 x 0.50 x 0.50 mm nominal, termination band 0.25 mm.
  * C_0603_1608Metric.step  Samsung CL10A106MA8NRNC / CL10A475KA8NQNC /
    CL10A475KP8NNNC (0603): 1.60 x 0.80 x 0.80 mm, band 0.30 mm.
  * C_1206_3216Metric.step  Murata GRM31CR61A107MEA8K (100 uF, 1206):
    3.20 x 1.60 x 1.60 mm, termination band 0.50 mm (datasheet 0.3-0.8).

Resistors (Yageo RC series, 1%, near-black body, Ni/matte-tin end caps):
  * R_0402_1005Metric.step  RC0402FR-071KL: 1.00 x 0.50 x 0.35 mm,
    unmarked (Yageo RC0402 has no marking), bands 0.20 / 0.25 mm.
  * R_0603_1608Metric.step  RC0603FR-0710KL (10 kOhm): 1.60 x 0.80 x
    0.45 mm, band 0.25 mm, EIA-96 marking "01C".
  * R_0603_1608Metric_RC0603FR-075K1L.step  (5.1 kOhm) marking "69B".
  * R_0603_1608Metric_RC0603FR-07330RL.step (330 Ohm) E24 marking "331"
    with the short underline bar used for 0603 1% E24 values.
  * R_0603_1608Metric_RC0603FR-0733RL.step  (33 Ohm)  "330" + bar.
  * R_0603_1608Metric_RC0603FR-0727RL.step  (27 Ohm)  "270" + bar.

Sources: Yageo RC_L datasheet (Table 1) + Chip Resistor Marking
Guidelines Rev 3; Samsung CL05/CL10 and Murata GRM31 specifications.
Top ink is light grey; exact production ink colour/font are not published.

Requires CadQuery 2.x:  pip install cadquery
Usage:  python make_chip_models.py [output_dir]
"""
import os
import sys

import cadquery as cq

FONT = "/usr/share/fonts/liberation-sans-fonts/LiberationSans-Bold.ttf"
INK_T = 0.004
CAP_DELTA = 0.004   # metal end-cap relief over the ceramic/epoxy body


def rgb(r, g, b):
    return (r / 255.0, g / 255.0, b / 255.0)


C_CERAMIC = rgb(148, 120, 92)   # tan barium-titanate MLCC body
C_EPOXY = rgb(31, 31, 32)       # near-black resistor overcoat
C_TERM = rgb(196, 197, 196)     # Ni / matte tin termination
C_INK = rgb(216, 216, 210)      # white/light-grey resistor marking ink


def rounded_chip(length, width, height, rv):
    """Rounded rectangular chip with its bottom on z=0."""
    return (
        cq.Workplane("XY")
        .box(length, width, height, centered=(True, True, False))
        .edges("|Z")
        .fillet(rv)
        .faces(">Z")
        .edges()
        .chamfer(min(0.025, height * 0.08))
        .faces("<Z")
        .edges()
        .chamfer(min(0.015, height * 0.05))
        .val()
    )


def make_body(length, width, height, rv):
    return rounded_chip(length, width, height, rv)


def make_caps(length, width, height, rv, bw_left, bw_right):
    """Two wrap-around end caps (one solid each) covering the end bands."""
    outer = rounded_chip(
        length, width + CAP_DELTA, height + CAP_DELTA, rv + CAP_DELTA / 2
    )
    body = cq.Workplane("XY", obj=outer).val()
    x_left_in = -length / 2 + bw_left
    x_right_in = length / 2 - bw_right
    # cut away the central portion, leaving the two end caps
    mid = (
        cq.Workplane("XY")
        .box(x_right_in - x_left_in, width + 1, height + 1,
             centered=(True, True, False))
        .translate(((x_left_in + x_right_in) / 2, 0, -0.5))
        .val()
    )
    caps = cq.Workplane("XY", obj=body).cut(cq.Workplane("XY", obj=mid)).val().clean()
    solids = caps.Solids()
    if len(solids) != 2:
        # fall back to returning as one compound-like shape list
        return list(solids)
    return sorted(solids, key=lambda s: s.Center().x)


def centered_text(txt, size, z):
    t = (
        cq.Workplane("XY")
        .workplane(offset=z)
        .text(txt, size, INK_T, fontPath=FONT, combine=True)
        .val()
    )
    bb = t.BoundingBox()
    return t.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, 0))


def make_resistor_marking(code, height, underline=False):
    z = height - 0.001
    size = 0.30
    t = centered_text(code, size, z)
    parts = [t]
    if underline:
        bb = t.BoundingBox()
        bar_w = 0.22
        bar_t = 0.035
        bar = (
            cq.Workplane("XY")
            .workplane(offset=z)
            .box(bar_w, 0.035, INK_T, centered=(True, True, False))
            .translate((0, bb.ymin - 0.055, 0))
            .val()
        )
        parts.append(bar)
    return parts


def build_cap(length, width, height, bw):
    rv = min(width * 0.12, 0.10)
    asm = cq.Assembly()
    asm.add(make_body(length, width, height, rv), name="body",
            color=cq.Color(*C_CERAMIC))
    caps = make_caps(length, width, height, rv, bw, bw)
    for i, c in enumerate(caps):
        asm.add(c, name=f"cap_{i+1}", color=cq.Color(*C_TERM))
    return asm


def build_resistor(length, width, height, bw_left, bw_right, code=None,
                   underline=False):
    rv = min(width * 0.12, 0.10)
    asm = cq.Assembly()
    asm.add(make_body(length, width, height, rv), name="body",
            color=cq.Color(*C_EPOXY))
    caps = make_caps(length, width, height, rv, bw_left, bw_right)
    for i, c in enumerate(caps):
        asm.add(c, name=f"cap_{i+1}", color=cq.Color(*C_TERM))
    if code:
        for i, m in enumerate(make_resistor_marking(code, height, underline)):
            asm.add(m, name=f"mark_{i}", color=cq.Color(*C_INK))
    return asm


MODELS = {
    # capacitors
    "C_0402_1005Metric.step": lambda: build_cap(1.00, 0.50, 0.50, 0.25),
    "C_0603_1608Metric.step": lambda: build_cap(1.60, 0.80, 0.80, 0.30),
    "C_1206_3216Metric.step": lambda: build_cap(3.20, 1.60, 1.60, 0.50),
    # resistors
    "R_0402_1005Metric.step": lambda: build_resistor(
        1.00, 0.50, 0.35, 0.20, 0.25, code=None),
    "R_0603_1608Metric.step": lambda: build_resistor(
        1.60, 0.80, 0.45, 0.25, 0.25, code="01C"),          # 10 k
    "R_0603_1608Metric_RC0603FR-075K1L.step": lambda: build_resistor(
        1.60, 0.80, 0.45, 0.25, 0.25, code="69B"),          # 5.1 k
    "R_0603_1608Metric_RC0603FR-07330RL.step": lambda: build_resistor(
        1.60, 0.80, 0.45, 0.25, 0.25, code="331", underline=True),  # 330
    "R_0603_1608Metric_RC0603FR-0733RL.step": lambda: build_resistor(
        1.60, 0.80, 0.45, 0.25, 0.25, code="330", underline=True),  # 33
    "R_0603_1608Metric_RC0603FR-0727RL.step": lambda: build_resistor(
        1.60, 0.80, 0.45, 0.25, 0.25, code="270", underline=True),  # 27
}


if __name__ == "__main__":
    default_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "HARDWARE", "Kicad files", "components", "3dmodels",
    )
    outdir = sys.argv[1] if len(sys.argv) > 1 else default_dir
    os.makedirs(outdir, exist_ok=True)
    for name, fn in MODELS.items():
        out = os.path.join(outdir, name)
        fn().save(out, exportType="STEP")
        print("wrote", out)
