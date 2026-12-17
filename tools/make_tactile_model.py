"""Generate a realistic 3D STEP model of SW1 (C&K / Littelfuse PTS636SM43JSMTR LFS)
for the Lamoka1-DEV-Brain KiCad project.

Built from the published C&K PTS636 series datasheet
(https://www.littelfuse.com/.../littelfuse-c-k-tactile-pts636-series-datasheet):
  * 6.0 x 3.5 mm footprint, SMT J-lead termination, H = 4.3 mm ("43" height code)
  * J-lead drawing: body 6.0 x 3.5, metal cap 1.0 from each end, button 3.0 x 1.5,
    housing height 3.3, overall J span 7.1 +/- 0.2, pad centres at 3.25,
    PCB land 5.6 / 7.4 (pad 0.9 wide) x 1.4.
  * Mechanical table: PTS636SM43JSMTR LFS = J-leads SMT, 1.8 +/- 0.5 N,
    travel 0.25 +/- 0.1 mm, product height 4.30 mm, actuator colour black.

Coordinate system matches the footprint components:SW_PTS636_CNK:
  X = 6.0 mm body length (pads at +/-3.25 mm)
  Y = 3.5 mm body width
  Z = up from the PCB surface (z = 0)

Requires CadQuery 2.x
Usage:  python make_tactile_model.py [output.step]
"""
import sys

import cadquery as cq

# ---------------- parameters (mm) ----------------
L = 6.0            # body length
W = 3.5            # body width
HOUSING_H = 3.3    # housing height above the PCB
H = 4.3            # overall height to the top of the button

R_VERT = 0.45      # housing vertical corner radius
CHAM_TOP = 0.18    # housing top edge chamfer

# Top cover lobes (two raised rounded metal pads on the housing top, per
# datasheet top/front views: ~0.8 x 2.0 mm pills centred at X = +/-2.30)
CAP_X = 2.30       # lobe centre X offset
CAP_LX = 0.80      # lobe size along X
CAP_LY = 2.00      # lobe size along Y
CAP_R = 0.30       # lobe corner radius
CAP_H = 0.18       # lobe height above the housing top
CAP_EMBED = 0.02   # lobe seated slightly into the housing top

LEAD_W = 1.00      # J-lead / foot width in Y (datasheet top view)
LEAD_OUT = 3.55    # outer edge of the J-lead foot (overall span 7.1)

FOOT_IN = 2.80     # inner edge of the foot under the body
LEAD_T = 0.10      # lead thickness
STANDOFF = 0.10    # housing standoff above the PCB

BTN_L = 3.0        # button length
BTN_W = 1.5        # button width
BTN_R = 0.30       # button corner radius
BTN_TOP_F = 0.12   # button top edge fillet


def rgb(r, g, b):
    return (r / 255.0, g / 255.0, b / 255.0)


# colours from the product photographs
C_BODY = rgb(52, 52, 56)      # black housing
C_BTN = rgb(38, 38, 42)       # black actuator
C_LEAD = rgb(196, 198, 201)   # silver-plated terminals


def make_housing():
    h = HOUSING_H - STANDOFF
    b = (
        cq.Workplane("XY")
        .workplane(offset=STANDOFF)
        .box(L, W, h, centered=(True, True, False))
        .edges("|Z")
        .fillet(R_VERT)
        .faces(">Z")
        .edges()
        .chamfer(CHAM_TOP)
        .faces("<Z")
        .edges()
        .chamfer(0.05)
    )
    housing = b.val()
    # cover/base seam groove around the housing
    seam_z = 1.40
    groove = (
        cq.Workplane("XY")
        .workplane(offset=seam_z - 0.03)
        .box(L + 1, W + 1, 0.06, centered=(True, True, False))
        .val()
    )
    inner = (
        cq.Workplane("XY")
        .workplane(offset=seam_z - 0.03)
        .box(L - 0.16, W - 0.16, 0.06, centered=(True, True, False))
        .edges("|Z")
        .fillet(max(R_VERT - 0.08, 0.1))
        .val()
    )
    ring = groove.cut(inner)
    return housing.cut(ring).clean()


def make_button():
    z0 = HOUSING_H - 0.25
    h = H - z0
    b = (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .box(BTN_L, BTN_W, h, centered=(True, True, False))
        .edges("|Z")
        .fillet(BTN_R)
        .faces(">Z")
        .edges()
        .fillet(BTN_TOP_F)
    )
    return b.val()


def make_clip(sign):
    """J-lead terminal: flat foot on the PCB plus an angled riser to the body."""
    x_out = sign * LEAD_OUT
    x_in = sign * FOOT_IN
    # foot on the PCB (overall J span 7.1 mm, 1.0 mm wide)
    foot = (
        cq.Workplane("XY")
        .box(abs(x_out - x_in), LEAD_W, LEAD_T, centered=(False, True, False))
        .translate((min(x_in, x_out), 0, 0))
        .edges("|Z")
        .fillet(0.12)
        .val()
    )
    # angled riser from the body side (~z=0.55) down to the outer foot bend
    prof = [
        (2.90, 0.55),
        (3.00, 0.55),
        (3.55, 0.10),
        (3.55, 0.00),
        (3.40, 0.00),
        (2.90, 0.42),
    ]
    pts = [(sign * x, z) for x, z in prof]
    if sign < 0:
        pts = list(reversed(pts))
    arm = (
        cq.Workplane("XZ")
        .polyline(pts)
        .close()
        .extrude(LEAD_W / 2.0, both=True)
        .val()
    )
    clip = foot.fuse(arm).clean()
    return clip.clean()


def make_cap_lobe(sign):
    """Raised rounded metal cover lobe on the housing top (no overhang)."""
    z0 = HOUSING_H - CAP_EMBED
    lobe = (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .box(CAP_LX, CAP_LY, CAP_H + CAP_EMBED, centered=(True, True, False))
        .translate((sign * CAP_X, 0, 0))
        .edges("|Z")
        .fillet(CAP_R)
        .faces(">Z")
        .edges()
        .fillet(min(0.06, CAP_H / 3.0))
        .val()
    )
    return lobe


def build():
    housing = make_housing()
    button = make_button()
    clip_p = make_clip(+1)
    clip_n = make_clip(-1)
    cap_p = make_cap_lobe(+1)
    cap_n = make_cap_lobe(-1)

    asm = cq.Assembly()
    asm.add(housing, name="housing", color=cq.Color(*C_BODY))
    asm.add(button, name="button", color=cq.Color(*C_BTN))
    asm.add(clip_p, name="clip_p", color=cq.Color(*C_LEAD))
    asm.add(clip_n, name="clip_n", color=cq.Color(*C_LEAD))
    asm.add(cap_p, name="cap_p", color=cq.Color(*C_LEAD))
    asm.add(cap_n, name="cap_n", color=cq.Color(*C_LEAD))
    return asm


if __name__ == "__main__":
    import os
    default_out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "HARDWARE", "Kicad files", "components", "3dmodels",
        "SW_Tactile_SPST_NO_Straight_CK_PTS636Sx25SMTRLFS.step",
    )
    out = sys.argv[1] if len(sys.argv) > 1 else default_out
    asm = build()
    asm.save(out, exportType="STEP")
    print("wrote", out)
