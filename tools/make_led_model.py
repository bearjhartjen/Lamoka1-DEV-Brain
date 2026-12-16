#!/usr/bin/env python3
"""Generate the WS2812B_PLCC4 VRML model used for board renders.

Original model authored by Flamingo & Cactus from the Worldsemi
WS2812B datasheet dimensions (5050 package, 5.0 x 5.0 x 1.57 mm,
flush circular lens) and the published internal layout (three LED
dies + controller die + leadframe cross + wire bonds inside the
cup), checked against photos of the assembled board. Licensed the
same as this repository (CERN-OHL-W-2.0 / GPL-3.0); it contains no
KiCad library geometry.

Geometry summary (all mm, footprint-local x right, y toward the
footprint's second edge, z up from the board):
  - Package: one continuous rounded-square plastic shell, 5.0 x 5.0,
    1.57 high, vertical corner radius 0.22, top edge bevel radius
    0.12; all four corners are identical, matching the reference
    photo (no chamfer/notch on the actual part).
  - Flush circular silicone lens: 3.96 rim diameter, 3.16 milky
    window, recessed 0.008 mm (visually flush), translucent
    transparency 0.46 so the unpowered leadframe and dies ghost
    through like the reference photos. Internal leadframe traced
    from the reference photo (offset cross, stepped right arm).
  - Four 0.9 mm side leads protruding 0.2 mm (overall 5.4 mm).

Why VRML (.wrl) instead of STEP: KiCad's STEP reader (OCCT) does
not import transparency, while its VRML reader honours
per-material transparency in the renderer.

KiCad 10.0.8 VRML loader notes (all verified empirically):
  - Only Box and IndexedFaceSet geometry render. Sphere, Cone,
    Cylinder and Torus are silently ignored.
  - Box translations anchor the geometry at the translation point
    extending +z (x/y centred); IndexedFaceSet vertices are
    absolute. Z is the footprint-normal axis.
  - A root Transform scale is applied twice to nested
    translations, so do NOT use a root scale. All authored mm
    values are divided by 2.54 below (KiCad VRML unit = 2.54 mm).
"""

import math
from pathlib import Path

OUT = (
    Path(__file__).resolve().parent.parent
    / "HARDWARE"
    / "Kicad files"
    / "components"
    / "3dmodels"
    / "LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm.wrl"
)

U = 1.0 / 2.54  # KiCad VRML loader unit: 1 unit = 2.54 mm

shapes = []


def fmt(v):
    return f"{v:.4f}"


def fmtu(v):
    """Format a length authored in mm as VRML units."""
    return f"{v * U:.5f}"


def shape(geometry, color, transparency=0.0, specular=None, shininess=0.0, transform=""):
    mat = (
        f"diffuseColor {fmt(color[0])} {fmt(color[1])} {fmt(color[2])} "
        f"transparency {fmt(transparency)}"
    )
    if specular is not None:
        mat += (
            f" specularColor {fmt(specular[0])} {fmt(specular[1])} {fmt(specular[2])}"
            f" shininess {fmt(shininess)}"
        )
    body = (
        f"Shape {{ appearance Appearance {{ material Material {{ {mat} }} }} "
        f"geometry {geometry} }}"
    )
    if transform:
        body = f"Transform {{ {transform} children [ {body} ] }}"
    shapes.append(body)


def box(size, center, color, **kw):
    """Axis-aligned box given its centre in mm (anchored at bottom for KiCad)."""
    (sx, sy, sz), (cx, cy, cz) = size, center
    shape(
        f"Box {{ size {fmtu(sx)} {fmtu(sy)} {fmtu(sz)} }}",
        color,
        transform=f"translation {fmtu(cx)} {fmtu(cy)} {fmtu(cz - sz / 2)}",
        **kw,
    )


def bond(p1, p2, lift=0.09, radius=0.020, color=(0.80, 0.78, 0.70)):
    """Fine wire bond drawn as two straight box segments forming a shallow V."""
    mid = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2, (p1[2] + p2[2]) / 2 + lift)
    for a, b in ((p1, mid), (mid, p2)):
        dx, dy, dz = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        length = math.sqrt(dx * dx + dy * dy + dz * dz)
        if abs(dx) >= abs(dy) and abs(dx) >= abs(dz):
            size = (length, radius * 2, radius * 2)
        elif abs(dy) >= abs(dz):
            size = (radius * 2, length, radius * 2)
        else:
            size = (radius * 2, radius * 2, length)
        cx, cy, cz = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2)
        box(size, (cx, cy, cz), color)


def ifs(points, faces, color, **kw):
    """IndexedFaceSet from mm points and polygon index lists."""
    pts = ", ".join(fmtu(x) + " " + fmtu(y) + " " + fmtu(z) for x, y, z in points)
    idx = []
    for face in faces:
        idx.extend(face)
        idx.append(-1)
    geom = (
        f"IndexedFaceSet {{ coord Coordinate {{ point [ {pts} ] }} "
        f"coordIndex [ {', '.join(str(k) for k in idx)} ] }}"
    )
    shape(geom, color, **kw)


def disc(radius, z, segments, color, **kw):
    """Flat disc in the xy plane at height z, facing +z."""
    pts = [(0.0, 0.0, z)]
    for i in range(segments):
        a = 2 * math.pi * i / segments
        pts.append((radius * math.cos(a), radius * math.sin(a), z))
    faces = []
    for i in range(segments):
        faces.append((0, 1 + i, 1 + (i + 1) % segments))
    ifs(pts, faces, color, **kw)


# --- dimensions (mm, from the WS2812B datasheet + reference photos) --------
H = 2.5          # package half-side (5.0 x 5.0 mm)
RC = 0.22        # vertical corner radius
RB = 0.05        # top edge break (5-step grind, flat top, no roundover)
CH = 0.40        # pin-1 top-corner chamfer leg (local +x,-y corner)
TOP = 1.57       # overall package height
RIM_R = 2.015    # outer lens rim radius (4.03 mm circle, measured from datasheet)
WIN_R = 1.58     # milky translucent window radius (3.16 mm)
LENS_Z = TOP - 0.008
SEG = 120


def boundary_radius(theta):
    """Radial distance from origin to the rounded-square package outline."""
    ux, uy = math.cos(theta), math.sin(theta)
    a = H - RC

    def inside(t):
        x, y = abs(t * ux), abs(t * uy)
        dx = max(x - a, 0.0)
        dy = max(y - a, 0.0)
        return dx * dx + dy * dy <= RC * RC and x <= H and y <= H

    lo, hi = 0.0, H * math.sqrt(2.0) + 1e-3
    for _ in range(40):
        mid = (lo + hi) / 2.0
        if inside(mid):
            lo = mid
        else:
            hi = mid
    r = lo
    # Flat diagonal chamfer on the corner that renders top-right on
    # the board. KiCad places this footprint's model with screen
    # x = -local y, y = -local x, so screen top-right (+x, -y) is the
    # local corner (+x, -y).
    if ux > 1e-9 and uy < -1e-9:
        r = min(r, (2.0 * H - CH) / (ux - uy))
    return r


# --- palette: white PPA body (neutral white); lens tones and leadframe
# --- sampled from a photo of the assembled board ---------------------------
BODY = (0.730, 0.730, 0.727)      # white epoxy body
RIM = (0.690, 0.690, 0.687)       # lens seat ring, slightly shaded white
FLOOR = (0.385, 0.360, 0.315)     # grey cavity floor seen through milk
LEAD = (0.760, 0.735, 0.670)      # pale silver leadframe under silicone
DIE_R = (0.560, 0.480, 0.440)
DIE_G = (0.480, 0.520, 0.470)
DIE_B = (0.460, 0.480, 0.540)
IC = (0.300, 0.300, 0.290)
WIRE = (0.740, 0.720, 0.660)
LENS = (0.650, 0.600, 0.530)      # milky grey-beige window
TAB = (0.700, 0.700, 0.700)       # side lead tab

# --- continuous rounded-square package shell ------------------------------
# Rings from z=0 up the wall, over a quarter-round bevel, then across
# the top to the lens rim circle. All quads are oriented outward/+z.
rings = [(0.0, 0.0), (0.0, TOP - RB)]
# flat 5-step grind over the bevel zone (no smooth roundover shading)
for _k in range(1, 6):
    _t = _k / 5.0
    rings.append((RB * _t, (TOP - RB) + RB * _t))

N = SEG
thetas = [2 * math.pi * i / N for i in range(N)]
r_bound = [boundary_radius(t) for t in thetas]

pts = []
for delta, z in rings:
    for i in range(N):
        r = r_bound[i] - delta
        pts.append((r * math.cos(thetas[i]), r * math.sin(thetas[i]), z))
# last ring: inner rim circle on the top plane
for i in range(N):
    pts.append((RIM_R * math.cos(thetas[i]), RIM_R * math.sin(thetas[i]), TOP))

ring_count = len(rings) + 1
faces = []
for k in range(ring_count - 1):
    for i in range(N):
        j = (i + 1) % N
        a = k * N + i
        b = k * N + j
        c = (k + 1) * N + j
        d = (k + 1) * N + i
        faces.append((a, b, c, d))
ifs(pts, faces, BODY, specular=(0.06, 0.06, 0.06), shininess=0.35)

# --- flush circular lens: shaded seat ring + translucent window ------------
rim_pts = []
for i in range(N):
    c, s = math.cos(thetas[i]), math.sin(thetas[i])
    rim_pts.append((RIM_R * c, RIM_R * s, TOP))
    rim_pts.append((WIN_R * c, WIN_R * s, LENS_Z))
rim_faces = []
for i in range(N):
    j = (i + 1) % N
    rim_faces.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
ifs(rim_pts, rim_faces, RIM)

disc(WIN_R, LENS_Z, SEG, LENS, transparency=0.51,
     specular=(0.45, 0.45, 0.45), shininess=0.75)

# --- four side lead tabs: 0.9 wide, 0.2 protrusion, 0.4 thick ---------------
for sx in (-1, 1):
    for sy in (-1, 1):
        box((0.40, 0.90, 0.40), (sx * 2.50, sy * 1.65, 0.42), TAB,
            specular=(0.6, 0.6, 0.6), shininess=0.6)

# --- cavity interior, just below the flush lens -----------------------------
# Screen coordinates used below: u = +x on the rendered top view (right),
# v = +y on the rendered top view (down). The footprint is rotated 90
# degrees on the board; validated mapping: model local (x, y) = (-v, -u).
def sbox(u, v, w, h, thickness, zc, color, **kw):
    """Box in top-view screen coordinates (w along u/right, h along v/down).

    Empirically (validated against rendered pads/pattern) KiCad
    maps this footprint's model local (x, y) to rendered top-view
    screen (dx, dy) = (-y, -x). So local x = -v and local y = -u.
    """
    box((h, w, thickness), (-v, -u, zc), color, **kw)


def sbar(u, v, w, h, color, thickness=0.03, zc=1.49, **kw):
    sbox(u, v, w, h, thickness, zc, color, **kw)


disc(1.60, 1.45, 64, FLOOR)

# Leadframe pattern traced from the reference photo of the assembled board:
# offset cross - top bar left of centre, bottom bar right of centre, left
# horizontal bar, centre horizontal bar, and a stepped right arm that enters
# high and drops to the centre bar.
sbar(-0.69, -0.79, 0.26, 1.60, LEAD)     # top vertical bar
sbar(+0.22, +0.80, 0.26, 1.56, LEAD)     # bottom vertical bar
sbar(-0.88, -0.05, 1.40, 0.26, LEAD)     # left horizontal bar
sbar(+0.27, +0.12, 0.90, 0.26, LEAD)     # centre horizontal bar
sbar(+1.15, -0.31, 0.86, 0.26, LEAD)     # right arm, entering high
sbar(+0.75, -0.10, 0.26, 0.42, LEAD)     # right arm, step down
sbar(+0.05, -0.44, 0.34, 0.26, LEAD)     # centre die paddle

# Tiny muted dies (unpowered) and controller, clustered at the cross centre.
DIES = {
    "G": ((+0.05, -0.36), 0.32, DIE_G),
    "R": ((-0.18, +0.26), 0.26, DIE_R),
    "B": ((+0.38, +0.28), 0.26, DIE_B),
}
for (du, dv), size, col in DIES.values():
    sbox(du, dv, size, size, 0.05, 1.51, col)
sbox(+0.12, -0.15, 0.46, 0.30, 0.06, 1.51, IC)

# Faint wire bonds: dies -> leadframe / controller.
def sbox_bond(p1, p2, lift=0.07, radius=0.018, color=WIRE):
    # convert screen (u,v,z) endpoints to local and reuse box segments
    a = (-p1[1], p1[0], p1[2]); b = (-p2[1], p2[0], p2[2])
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2 + lift)
    for A, B in ((a, mid), (mid, b)):
        dx, dy, dz = B[0] - A[0], B[1] - A[1], B[2] - A[2]
        length = math.sqrt(dx * dx + dy * dy + dz * dz)
        if abs(dx) >= abs(dy) and abs(dx) >= abs(dz):
            size = (length, radius * 2, radius * 2)
        elif abs(dy) >= abs(dz):
            size = (radius * 2, length, radius * 2)
        else:
            size = (radius * 2, radius * 2, length)
        c = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2, (A[2] + B[2]) / 2)
        box(size, c, color)

sbox_bond((-0.34, -0.36, 1.535), (+0.08, -0.24, 1.55))    # G -> controller
sbox_bond((-0.05, -1.30, 1.505), (+0.05, -0.50, 1.55))    # top bar -> G
sbox_bond((-0.18, +0.38, 1.535), (-0.48, +0.26, 1.505))   # R -> left bar
sbox_bond((-0.08, +0.26, 1.535), (+0.08, +0.10, 1.55))    # R -> controller
sbox_bond((+0.38, +0.38, 1.535), (+0.35, +0.26, 1.505))   # B -> bottom bar
sbox_bond((+0.24, +0.22, 1.535), (+0.22, +0.08, 1.55))    # B -> centre bar
sbox_bond((+0.35, -0.20, 1.55), (+0.42, -0.32, 1.505))    # controller -> right arm

vrml = "#VRML V2.0 utf8\n# WS2812B PLCC4 5050 - generated by tools/make_led_model.py\n"
vrml += "Transform {\n  children [\n"
for s in shapes:
    vrml += "    " + s + "\n"
vrml += "  ]\n}\n"

OUT.write_text(vrml)
print(f"wrote {OUT} ({len(shapes)} shapes, {OUT.stat().st_size} bytes)")
