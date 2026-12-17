"""Generate a realistic 3D STEP model of C22 (KYOCERA AVX TPSB226M016R0400,
B case / EIA 3528-21) for the Lamoka1-DEV-Brain KiCad project.

Built from the published KYOCERA AVX TPS series datasheet
(https://datasheets.avx.com/TPS.pdf), page 1:
  * B case dimensions: L=3.50 +/-0.20, W=2.80 +0.20/-0.10, H=1.90 +0.20/-0.10,
    W1=2.20 (termination width), A=0.80 (termination length), S min=1.40 mm.
  * Side and end view drawings: overall L spans the outer faces of the J-lead
    clips; the clip rises ~54% of H on the end face with a centered notch and
    folds under the body into the foot (A = 0.80 mm).
  * Product illustration / AVX product photographs: golden-yellow molded body
    with narrow edge bevels, an orange polarity band on the TOP FACE at the
    anode (+) end, and orange-brown printed marking: AVX triangle logo,
    capacitance code, rated-voltage code, lot code.
  * Marking diagram: A,B,C,D,E... case = [logo] [cap code pF] [voltage code]
    on row 1 and the 5-character ID code on row 2.
  * TPSB226M016R0400: 22 uF = "226"; 16 V rated = voltage code "C".

Coordinate system matches the KiCad footprint CP_EIA-3528-21_Kemet-B:
  X = 3.5 mm overall length (pads at +/-1.54 mm; pad 1 / anode(+) at -X)
  Y = 2.8 mm body width
  Z = up from the PCB surface (z = 0)

Envelope of the exported model: 3.500 x 2.800 x 1.906 mm (the 0.006 mm above
1.90 is the printed marking).

Requires CadQuery 2.x:  pip install cadquery
Usage:  python make_tantalum_model.py [output.step]
"""
import sys

import cadquery as cq

# ---------------- parameters (mm) ----------------
L = 3.50          # overall length including J-lead clips (datasheet L)
W = 2.80          # body width (datasheet W)
H = 1.90          # body height (datasheet H)

LEAD_T = 0.11     # J-lead metal thickness (foot thickness = body standoff)
LEAD_A = 0.80     # termination length under body (datasheet A)
LEAD_W = 2.20     # termination width (datasheet W1)
LEAD_H = 1.03     # top of lead arm above seating plane (~54% of H)
LEAD_NOTCH_W = 1.16   # centered notch width in the lead arm
LEAD_NOTCH_D = 0.28   # notch depth from the arm top

BODY_L = L - 2 * LEAD_T   # molded body length between the lead clips
STANDOFF = LEAD_T         # molded body sits on top of the lead feet

# molded body edge treatment (narrow bevels, as seen in the product photos)
FILLET_VERT = 0.12   # vertical corner radius
BEVEL_TOP = 0.10     # top edge bevel
BEVEL_BOT = 0.10     # bottom edge bevel

BAND_W = 0.56      # polarity band width on the flat top face
BAND_T = 0.006     # band print thickness

# marking layout (top face)
INK_T = 0.006
FONT = "/usr/share/fonts/liberation-sans-fonts/LiberationSans-BoldItalic.ttf"


def rgb(r, g, b):
    """STEP COLOUR_RGB values as KiCad displays them (direct 0..1 display RGB)."""
    return (r / 255.0, g / 255.0, b / 255.0)


# colours sampled from AVX product photographs / illustration, compensated for
# the bright studio lighting KiCad's renderer applies
C_BODY = rgb(193, 136, 38)    # golden-yellow molded body
C_BAND = rgb(166, 96, 40)     # orange polarity band
C_INK = rgb(150, 86, 36)      # orange-brown marking ink
C_LEAD = rgb(186, 188, 191)   # tin-plated J-lead


def make_body(length=BODY_L, width=W, top=H, off=0.0):
    """Molded body box with small edge bevels, bottom at z=STANDOFF."""
    b = (
        cq.Workplane("XY")
        .workplane(offset=STANDOFF)
        .box(length, width, top - STANDOFF, centered=(True, True, False))
        .edges("|Z")
        .fillet(FILLET_VERT)
        .faces(">Z")
        .edges()
        .chamfer(BEVEL_TOP)
        .faces("<Z")
        .edges()
        .chamfer(BEVEL_BOT)
    )
    return b.val()


def make_band(body):
    """Orange polarity band printed on the flat top face at the anode end."""
    grown = make_body(BODY_L + 2 * BAND_T, W + 2 * BAND_T, H + BAND_T)
    skin = cq.Workplane("XY", obj=grown).cut(cq.Workplane("XY", obj=body)).val()

    # X window: from the anode edge of the flat top face inward; Z window keeps
    # only the flat top face (the edge bevel stays body colour)
    x0 = -BODY_L / 2 - 0.01
    x1 = -BODY_L / 2 + BEVEL_TOP + BAND_W
    z0 = H - 0.003
    window = (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .box(x1 - x0, W + 0.6, H + BAND_T + 0.1 - z0, centered=(False, True, False))
        .translate((x0, 0, 0))
        .val()
    )
    band = cq.Workplane("XY", obj=skin).intersect(window).val()
    return band.clean()


def make_lead(sign):
    """Tin-plated J-lead clip on one body end (sign=+1: +X end)."""
    x_out = sign * L / 2
    x_in = sign * BODY_L / 2        # also the body end face
    x_foot = sign * (L / 2 - LEAD_A)
    yw = LEAD_W / 2

    # arm on the end face (slightly embedded into the body face)
    ov = 0.003
    arm = (
        cq.Workplane("XY")
        .box(LEAD_T + ov, LEAD_W, LEAD_H, centered=(False, True, False))
        .translate((min(x_in, x_out) - (ov if sign > 0 else 0), 0, 0))
        .val()
    )
    # foot under the body (runs from the bend inward by A)
    foot = (
        cq.Workplane("XY")
        .box(abs(x_out - x_foot), LEAD_W, LEAD_T, centered=(False, True, False))
        .translate((min(x_foot, x_out), 0, 0))
        .val()
    )
    lead = arm.fuse(foot).clean()

    # round the outer bottom bend and the outer top edge of the arm
    try:
        lead = (
            cq.Workplane("XY", obj=lead)
            .edges("|Y")
            .edges(cq.selectors.BoxSelector(
                (x_out - 1e-3, -yw - 1, -1e-3),
                (x_out + 1e-3, yw + 1, 1e-3),
            ))
            .fillet(0.05)
            .val()
        )
    except Exception:
        pass
    try:
        lead = (
            cq.Workplane("XY", obj=lead)
            .edges("|Y")
            .edges(cq.selectors.BoxSelector(
                (x_out - 1e-3, -yw - 1, LEAD_H - 1e-3),
                (x_out + 1e-3, yw + 1, LEAD_H + 1e-3),
            ))
            .fillet(0.025)
            .val()
        )
    except Exception:
        pass

    # centered notch cut from the top of the arm
    nx0 = min(x_in, x_out) - (0.05 if sign > 0 else 0)
    nx1 = max(x_in, x_out) + (0.05 if sign < 0 else 0)
    notch = (
        cq.Workplane("XY")
        .box(nx1 - nx0, LEAD_NOTCH_W, LEAD_NOTCH_D + 0.05,
             centered=(False, True, False))
        .translate((nx0, 0, LEAD_H - LEAD_NOTCH_D))
        .val()
    )
    lead = cq.Workplane("XY", obj=lead).cut(cq.Workplane("XY", obj=notch)).val()
    return lead.clean()


def place_text(txt, left_x, center_y, size, z):
    """Extruded text with its bounding-box left edge at left_x, vertically centered."""
    t = (
        cq.Workplane("XY")
        .workplane(offset=z)
        .text(txt, size, INK_T, fontPath=FONT, combine=True)
        .val()
    )
    bb = t.BoundingBox()
    return t.translate((left_x - bb.xmin, center_y - (bb.ymin + bb.ymax) / 2, 0))


def make_marking():
    """Printed marking on the top face: [logo] 226 C / 50770.

    The 5-character ID code is a manufacturing lot code; '50770' is the sample
    lot style shown in the AVX TPS marking illustration.
    """
    z = H - 0.002
    band_end = -BODY_L / 2 + BEVEL_TOP + BAND_W

    row1_y = 0.24
    row2_y = -0.22
    x_cursor = band_end + 0.13

    # AVX logo: solid triangle pointing toward the anode (band) end
    tri_w, tri_h = 0.28, 0.32
    pts = [
        (x_cursor, row1_y),
        (x_cursor + tri_w, row1_y + tri_h / 2),
        (x_cursor + tri_w, row1_y - tri_h / 2),
    ]
    logo = (
        cq.Workplane("XY")
        .workplane(offset=z)
        .polyline(pts)
        .close()
        .extrude(INK_T)
        .val()
    )

    size1 = 0.52
    size2 = 0.48
    t226 = place_text("226", x_cursor + tri_w + 0.10, row1_y, size1, z)
    b226 = t226.BoundingBox()
    tC = place_text("C", b226.xmax + 0.13, row1_y, size1, z)
    tlot = place_text("50770", x_cursor + 0.01, row2_y, size2, z)

    ink = logo.fuse(t226).fuse(tC).fuse(tlot)
    return ink.clean()


def build():
    body = make_body()
    band = make_band(body)
    lead_p = make_lead(+1)
    lead_n = make_lead(-1)
    marking = make_marking()

    asm = cq.Assembly()
    asm.add(body, name="body", color=cq.Color(*C_BODY))
    asm.add(band, name="band", color=cq.Color(*C_BAND))
    asm.add(marking, name="marking", color=cq.Color(*C_INK))
    asm.add(lead_p, name="lead_p", color=cq.Color(*C_LEAD))
    asm.add(lead_n, name="lead_n", color=cq.Color(*C_LEAD))
    return asm


if __name__ == "__main__":
    import os
    default_out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "HARDWARE", "Kicad files", "components", "3dmodels",
        "CP_EIA-3528-21_Kemet-B.step",
    )
    out = sys.argv[1] if len(sys.argv) > 1 else default_out
    asm = build()
    asm.save(out, exportType="STEP")
    print("wrote", out)
