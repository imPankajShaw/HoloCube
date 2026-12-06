#!/usr/bin/env python3
"""
HoloCube phone stand speaker -- parametric model.

Parts (all mm):
  base.stl         base box: UNO Q bay, USB-C cutout, speaker holes, screw bosses
  cover.stl        top cover: phone cradle + back support + cube pillar
  pillar_back.stl  removable back panel of the pillar (slides down from the top)

Requires:  pip install manifold3d trimesh numpy matplotlib
Run:       python3 holocube_stand.py          (writes STLs + preview PNGs here)
Change any value in the PARAMETERS block and re-run.

Axes: X = width (left->right), Y = depth (front=0 -> back), Z = up.
"""
import math, os
import numpy as np
from manifold3d import Manifold, CrossSection

# ============================ PARAMETERS ============================
# --- base box ---
BASE_W, BASE_D, BASE_H = 175.0, 95.0, 40.0
WALL = 2.5           # side walls
FLOOR = 2.5          # base floor
CORNER_R = 3.0       # outer corner radius
# sliding lid: slides in from the FRONT along rails in the left, right and back walls
RAIL_W = 2.5         # inner rail band added to left/right/back walls at the top
RAIL_Z0 = 31.0       # rail band starts here (45 deg chamfer below it, printable)
GROOVE_D = 2.2       # groove depth into rail + wall
TONGUE_T = 2.0       # lid edge tongue thickness
SLIDE_CLR = 0.25     # clearance per side (raise if too tight)

# --- Arduino UNO Q (UNO footprint 68.6 x 53.3) ---
BOARD_L, BOARD_WD = 68.6, 53.3
UNO_HOLES = [(14.0, 2.5), (15.3, 50.7), (66.1, 7.6), (66.1, 35.5)]  # (x from USB edge, y)
BOARD_X0 = 110.0     # base X where board y=0 edge sits
BOARD_BACK_GAP = 1.5 # gap between USB edge of board and inner back wall
STANDOFF_H = 5.0
STANDOFF_R = 3.0
STANDOFF_HOLE_D = 2.6            # M3 self-tap (use 4.0 for heat-set inserts)
PCB_T = 1.6
USB_Y_ON_BOARD = 38.0            # USB-C centre measured along the board's short edge -- CHECK ON YOUR BOARD
USB_CUT_W, USB_CUT_H = 12.0, 7.0

# --- speaker grille (front wall, under the phone) ---
SPK_W, SPK_H, SPK_RIB = 38.0, 8.0, 4.0   # two wide, short slots side by side
SPK_Z = 21.0                     # centre height of holes

# --- cover ---
COVER_T = 4.0        # lid thickness; lid top is flush with the base top

# --- phone cradle (iPhone 18 Pro 150.0 x 71.9 x 8.75, ~78 x 155 x 13 in a case) ---
PHONE_CX = 62.0      # cradle centre X
SLOT_LEN = 90.0      # slot length along X
SLOT_T = 18.0        # slot width, measured square to the phone
LEAN = 70.0          # phone angle from horizontal
LIP_H = 25.0         # cradle / front lip height above cover
LIP_FRONT_Y = 4.0    # cradle front face
LIP_WALL = 4.0       # lip thickness at the slot floor
SLOT_FLOOR = 2.0     # phone rests this high above the cover
CHAMFER = 3.0        # lead-in chamfer at the slot mouth
CRADLE_BACK_WALL = 4.0
CABLE_HOLE = (16.0, 9.0)   # charge-cable hole in slot floor (w, d); set None to drop
PHONE_SPK_HOLE = (18.0, 9.0)  # two sound holes either side of the cable hole (w, d); None to drop
PHONE_SPK_GAP = 10.0       # inner edge of each sound hole from the slot centre
# back support: plain plate + one centre brace
SUPPORT_H = 70.0     # top of back support, measured from the cover top   # along the phone's back, from the cradle top
SUPPORT_W = 60.0
SUPPORT_T = 4.0
RIB_T = 6.0          # single centre brace

# --- pillar ---
PIL_CX = 145.0
PIL_W, PIL_D, PIL_H = 46.0, 52.0, 70.0   # hollow pillar
PIL_WALL = 3.0
OLED_W, OLED_D = 39.0, 43.0      # Hailege 1.5" SH1107 module board -- measure yours
OLED_CLR = 0.5                   # per side
GROOVE_DEPTH = 5.0
GROOVE_FLOOR_T = 2.0
PANEL_T = 2.0
PANEL_CLR = 0.3                  # slot is PANEL_T + PANEL_CLR
PANEL_TONGUE = 1.5               # how far panel edges sit in the side-wall slots
WIRE_SLOT = (32.0, 8.0)          # opening in groove floor at the back (w, d)
PANEL_NOTCH = (16.0, 3.0)        # notch in panel top for the header (w, depth)
COVER_WIRE_HOLE = (28.0, 22.0)   # hole through cover inside pillar into base

SEG = 64
# ====================================================================

def box(x0, y0, z0, x1, y1, z1):
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])

def cyl(cx, cy, z0, h, r, r2=None):
    return Manifold.cylinder(h, r, r if r2 is None else r2, SEG).translate([cx, cy, z0])

def rrect(x0, y0, x1, y1, z0, z1, r):
    pts = [(x0 + r, y0 + r), (x1 - r, y0 + r), (x1 - r, y1 - r), (x0 + r, y1 - r)]
    return Manifold.batch_hull([cyl(px, py, z0, z1 - z0, r) for px, py in pts])

def prism_yz(pts, x0, x1):
    """Extrude a polygon given in (y, z) along X from x0 to x1."""
    m = CrossSection([pts]).extrude(x1 - x0)          # (u,v,w) with w along Z
    return m.transform([[0, 0, 1, x0], [1, 0, 0, 0], [0, 1, 0, 0]])

def prism_xz(pts, y0, y1):
    """Extrude a polygon given in (x, z) along Y from y0 to y1."""
    m = CrossSection([pts]).extrude(y1 - y0)
    return m.transform([[1, 0, 0, 0], [0, 0, 1, y0], [0, 1, 0, 0]])

def lid_dims():
    """Groove / lid geometry shared by base and cover (base coords, z up)."""
    rail_in = WALL + RAIL_W                      # inner face of rails
    g_out = rail_in - GROOVE_D                   # groove bottom (x / back y)
    gz0 = BASE_H - COVER_T - SLIDE_CLR           # groove floor
    gz1 = BASE_H - COVER_T + TONGUE_T + SLIDE_CLR  # groove roof
    return rail_in, g_out, gz0, gz1

# ------------------------------------------------------------- base
def board_to_base(bx, by):
    yback = BASE_D - WALL - BOARD_BACK_GAP
    return BOARD_X0 + by, yback - bx

def make_base():
    b = rrect(0, 0, BASE_W, BASE_D, 0, BASE_H, CORNER_R)
    b -= rrect(WALL, WALL, BASE_W - WALL, BASE_D - WALL, FLOOR, BASE_H + 1, max(CORNER_R - WALL, 0.5))
    # rails with 45 deg chamfer underneath (left, right, back)
    rail_in, g_out, gz0, gz1 = lid_dims()
    zt = RAIL_Z0
    yb_in = BASE_D - WALL + 0.4
    L = box(WALL - 0.4, 0, zt, rail_in, yb_in, BASE_H)
    L += prism_xz([(WALL - 0.4, zt - RAIL_W - 0.4), (rail_in, zt), (WALL - 0.4, zt)], 0, yb_in)
    R = L.mirror([1, 0, 0]).translate([BASE_W, 0, 0])
    Bk = box(WALL - 0.4, BASE_D - rail_in, zt, BASE_W - WALL + 0.4, yb_in, BASE_H)
    Bk += prism_yz([(yb_in, zt - RAIL_W - 0.4), (yb_in, zt), (BASE_D - rail_in, zt)], WALL - 0.4, BASE_W - WALL + 0.4)
    b += L + R + Bk
    # grooves: left/right open at the front, back groove is the end stop
    b -= box(g_out, -1, gz0, BASE_W - g_out, BASE_D - g_out, gz1)
    # lid opening above the grooves + front wall cut down so the lid slides in
    b -= box(rail_in, -1, gz0, BASE_W - rail_in, BASE_D - rail_in, BASE_H + 1)
    # standoffs
    for hx, hy in UNO_HOLES:
        x, y = board_to_base(hx, hy)
        b += cyl(x, y, FLOOR - 0.5, STANDOFF_H + 0.5, STANDOFF_R)
        b -= cyl(x, y, 1.0, STANDOFF_H + FLOOR, STANDOFF_HOLE_D / 2)
    # USB-C cutout in back wall
    ux, _ = board_to_base(0, USB_Y_ON_BOARD)
    uz = FLOOR + STANDOFF_H + PCB_T + 1.6
    b -= box(ux - USB_CUT_W / 2, BASE_D - WALL - 1, uz - USB_CUT_H / 2,
             ux + USB_CUT_W / 2, BASE_D + 1, uz + USB_CUT_H / 2)
    # speaker holes in front wall
    for s in (-1, 1):
        cx = PHONE_CX + s * (SPK_RIB / 2 + SPK_W / 2)
        b -= box(cx - SPK_W / 2, -1, SPK_Z - SPK_H / 2, cx + SPK_W / 2, WALL + 1, SPK_Z + SPK_H / 2)
    return b

# ------------------------------------------------------------- cover
def slot_geometry():
    t = math.tan(math.radians(90 - LEAN))
    yf0 = LIP_FRONT_Y + LIP_WALL
    yb0 = yf0 + SLOT_T / math.cos(math.radians(90 - LEAN))
    yf = lambda z: yf0 + (z - SLOT_FLOOR) * t
    yb = lambda z: yb0 + (z - SLOT_FLOOR) * t
    return t, yf, yb

def make_cover():
    rail_in, g_out, gz0, gz1 = lid_dims()
    k = SLIDE_CLR
    c = box(rail_in + k, 0, -COVER_T, BASE_W - rail_in - k, BASE_D - rail_in - k, 0)           # main plate
    c += box(g_out + k, 0, -COVER_T, BASE_W - g_out - k, BASE_D - g_out - k, -COVER_T + TONGUE_T)  # tongues
    c ^= rrect(0, 0, BASE_W, BASE_D, -COVER_T - 1, 1, CORNER_R)    # follow base corners
    # finger pull at the front edge
    c -= box(PIL_CX - 12, -1, -1.2, PIL_CX + 12, 3, 1)

    # ---- phone cradle
    t, yf, yb = slot_geometry()
    H = LIP_H
    x0, x1 = PHONE_CX - SLOT_LEN / 2 - 5, PHONE_CX + SLOT_LEN / 2 + 5
    cradle_back = yb(H) + CRADLE_BACK_WALL
    c += prism_yz([(LIP_FRONT_Y, 0), (cradle_back, 0), (cradle_back, H), (LIP_FRONT_Y, H)], x0, x1)
    ch = CHAMFER
    slot = [(yf(SLOT_FLOOR), SLOT_FLOOR), (yb(SLOT_FLOOR), SLOT_FLOOR),
            (yb(H - ch), H - ch), (yb(H) + ch, H), (yb(H) + ch, H + 50),
            (yf(H) - ch, H + 50), (yf(H) - ch, H), (yf(H - ch), H - ch)]
    c -= prism_yz(slot, PHONE_CX - SLOT_LEN / 2, PHONE_CX + SLOT_LEN / 2)
    if CABLE_HOLE:
        w, d = CABLE_HOLE
        ym = (yf(SLOT_FLOOR) + yb(SLOT_FLOOR)) / 2
        c -= box(PHONE_CX - w / 2, ym - d / 2, -COVER_T - 1, PHONE_CX + w / 2, ym + d / 2, SLOT_FLOOR + 1)
    if PHONE_SPK_HOLE:
        w, d = PHONE_SPK_HOLE
        ym = (yf(SLOT_FLOOR) + yb(SLOT_FLOOR)) / 2
        for sgn in (-1, 1):
            xa = PHONE_CX + sgn * PHONE_SPK_GAP
            xb = PHONE_CX + sgn * (PHONE_SPK_GAP + w)
            c -= box(min(xa, xb), ym - d / 2, -COVER_T - 1, max(xa, xb), ym + d / 2, SLOT_FLOOR + 1)

    # ---- back support: plate continuing the slot's back face, plus ribs
    a = math.radians(LEAN)
    ux, uz = math.cos(a), math.sin(a)          # along the phone (y, z)
    nx, nz = math.sin(a), -math.cos(a)         # normal pointing back/down
    p0 = (yb(H - ch), H - ch)                  # start just below the chamfer
    L = (SUPPORT_H - LIP_H) / uz + ch / uz
    p1 = (p0[0] + ux * L, p0[1] + uz * L)
    q0 = (p0[0] + nx * SUPPORT_T, p0[1] + nz * SUPPORT_T)
    q1 = (p1[0] + nx * SUPPORT_T, p1[1] + nz * SUPPORT_T)
    sx0, sx1 = PHONE_CX - SUPPORT_W / 2, PHONE_CX + SUPPORT_W / 2
    c += prism_yz([p0, q0, q1, p1], sx0, sx1)
    foot = min(q1[0] + 0.45 * (q1[1]), BASE_D - 4)
    rib_top = (q0[0] + 0.8 * (q1[0] - q0[0]), q0[1] + 0.8 * (q1[1] - q0[1]))
    rib = [(cradle_back - 1, 0), (foot, 0), (rib_top[0] + 0.5, rib_top[1]), (q0[0] - 0.5, q0[1])]
    c += prism_yz(rib, PHONE_CX - RIB_T / 2, PHONE_CX + RIB_T / 2)

    # ---- pillar
    px0 = PIL_CX - PIL_W / 2
    py0 = BASE_D / 2 - PIL_D / 2
    gw, gd = OLED_W + 2 * OLED_CLR, OLED_D + 2 * OLED_CLR
    gx0 = PIL_CX - gw / 2
    gy0 = py0 + PIL_WALL - 0.5
    slot_y0 = gy0 + gd                      # panel slot starts where groove ends
    slot_y1 = slot_y0 + PANEL_T + PANEL_CLR
    gz = PIL_H - GROOVE_DEPTH
    p = box(px0, py0, 0, px0 + PIL_W, py0 + PIL_D, PIL_H)
    p -= box(px0 + PIL_WALL, py0 + PIL_WALL, -1, px0 + PIL_W - PIL_WALL, py0 + PIL_D + 1, gz - GROOVE_FLOOR_T)
    p -= box(gx0, gy0, gz, gx0 + gw, slot_y0 + 0.01, PIL_H + 1)           # OLED groove
    p -= box(gx0 - PANEL_TONGUE, slot_y0, -1, gx0 + gw + PANEL_TONGUE, slot_y1, PIL_H + 1)  # panel slot
    p -= box(gx0, slot_y1 - 0.01, -1, gx0 + gw, py0 + PIL_D + 1, PIL_H + 1)  # open behind panel
    ww, wd = WIRE_SLOT
    p -= box(PIL_CX - ww / 2, slot_y0 - wd, gz - GROOVE_FLOOR_T - 1, PIL_CX + ww / 2, slot_y0 + 0.01, gz + 1)
    c += p
    hw, hd = COVER_WIRE_HOLE
    c -= box(PIL_CX - hw / 2, slot_y0 - hd - 2, -COVER_T - 1, PIL_CX + hw / 2, slot_y0 - 2, 1)
    info = dict(px0=px0, py0=py0, gx0=gx0, gw=gw, slot_y0=slot_y0)
    return c, info

def make_panel():
    _, info = make_cover_cached()
    w = info['gw'] + 2 * PANEL_TONGUE - 2 * PANEL_CLR
    h = PIL_H - 0.3
    pnl = box(0, 0, 0, w, h, PANEL_T)
    nw, nd = PANEL_NOTCH
    if nw:
        pnl -= box(w / 2 - nw / 2, h - nd, -1, w / 2 + nw / 2, h + 1, PANEL_T + 1)
    # finger grip ridges near the top, outside face (z = PANEL_T side)
    for k in range(3):
        y = h - 10 - k * 3
        pnl += box(w / 2 - 8, y, PANEL_T - 0.01, w / 2 + 8, y + 1.2, PANEL_T + 0.8)
    return pnl, w, h

_cover = None
def make_cover_cached():
    global _cover
    if _cover is None:
        _cover = make_cover()
    return _cover

# ------------------------------------------------------------- output
def to_trimesh(m):
    import trimesh
    mesh = m.to_mesh()
    return trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3],
                           faces=np.asarray(mesh.tri_verts), process=False)

def render(meshes, path, elev=25, azim=-60, title=None, size=1100):
    """Tiny numpy z-buffer renderer (no OpenGL needed)."""
    from PIL import Image, ImageDraw
    e, az = math.radians(elev), math.radians(azim)
    # camera basis: view direction from camera toward target
    d = -np.array([math.cos(e) * math.cos(az), math.cos(e) * math.sin(az), math.sin(e)])
    right = np.cross(d, [0, 0, 1.0]); right /= np.linalg.norm(right)
    up = np.cross(right, d)
    allv = np.vstack([m.vertices for m, _ in meshes])
    ctr = (allv.min(0) + allv.max(0)) / 2
    proj = lambda v: np.stack([(v - ctr) @ right, (v - ctr) @ up, (v - ctr) @ d], -1)
    pv = proj(allv)
    span = max(np.ptp(pv[:, 0]), np.ptp(pv[:, 1])) * 1.12
    W = H = size
    sc = W / span
    zbuf = np.full((H, W), np.inf); img = np.ones((H, W, 3))
    light = -d * 0.6 + up * 0.5 + right * 0.3; light /= np.linalg.norm(light)
    for tm, rgb in meshes:
        P = proj(tm.vertices)
        sx = P[:, 0] * sc + W / 2; sy = H / 2 - P[:, 1] * sc; sz = P[:, 2]
        n = tm.face_normals
        shade = 0.25 + 0.75 * np.abs(n @ light)
        for f, sh in zip(tm.faces, shade):
            x = sx[f]; y = sy[f]; z = sz[f]
            x0, x1 = int(max(min(x.min(), W - 1), 0)), int(min(max(x.max(), 0), W - 1)) + 1
            y0, y1 = int(max(min(y.min(), H - 1), 0)), int(min(max(y.max(), 0), H - 1)) + 1
            if x1 <= x0 or y1 <= y0: continue
            gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            den = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
            if abs(den) < 1e-9: continue
            w0 = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / den
            w1 = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / den
            w2 = 1 - w0 - w1
            m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            if not m.any(): continue
            zz = w0 * z[0] + w1 * z[1] + w2 * z[2]
            sub = zbuf[y0:y1, x0:x1]
            upd = m & (zz < sub)
            sub[upd] = zz[upd]
            img[y0:y1, x0:x1][upd] = np.array(rgb) * sh
    # outline edges via depth discontinuity
    zb = np.where(np.isinf(zbuf), 1e6, zbuf)
    edge = (np.abs(np.diff(zb, axis=0, prepend=zb[:1])) > 1.5) | (np.abs(np.diff(zb, axis=1, prepend=zb[:, :1])) > 1.5)
    img[edge] *= 0.35
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
    if title:
        ImageDraw.Draw(im).text((20, 15), title, fill=(30, 30, 30))
    im.save(path)

if __name__ == '__main__':
    out = os.path.dirname(os.path.abspath(__file__))
    base = make_base()
    cover, info = make_cover_cached()
    panel, pw, ph = make_panel()
    parts = {}
    for name, m in [('base', base), ('cover', cover.translate([0, 0, COVER_T])), ('pillar_back', panel)]:
        assert m.status().name == 'NoError', (name, m.status())
        tm = to_trimesh(m)
        tm.export(os.path.join(out, f'{name}.stl'))
        parts[name] = tm
        ext = tm.bounds[1] - tm.bounds[0]
        print(f'{name:12s} {ext[0]:6.1f} x {ext[1]:6.1f} x {ext[2]:6.1f} mm  watertight={tm.is_watertight}')

    # assembly
    cov_a = to_trimesh(cover.translate([0, 0, BASE_H]))
    pan_a = panel.rotate([90, 0, 0]).rotate([0, 0, 180])   # stand up, grip ridges facing back
    lo = pan_a.bounding_box()[:3]
    pan_a = pan_a.translate([info['gx0'] - PANEL_TONGUE + PANEL_CLR - lo[0],
                             info['slot_y0'] + PANEL_CLR / 2 - lo[1],
                             BASE_H - lo[2]])
    pan_a = to_trimesh(pan_a)
    grey, blue, orange = (0.78, 0.78, 0.8), (0.45, 0.65, 0.95), (0.95, 0.6, 0.3)
    asm = [(parts['base'], grey), (cov_a, blue), (pan_a, orange)]
    render(asm, os.path.join(out, 'preview_assembly_front.png'), 22, -60, 'HoloCube stand - assembly (front)')
    render(asm, os.path.join(out, 'preview_assembly_back.png'), 22, 120, 'Assembly (back): USB-C, removable pillar panel')
    render(asm, os.path.join(out, 'preview_side.png'), 0, 180, 'Side view from the left: 70 deg phone lean + back support')
    render([(parts['cover'], blue)], os.path.join(out, 'preview_slot_top.png'), 89, -90, 'Phone slot from above: cable hole + 2 sound holes')
    render([(parts['base'], grey)], os.path.join(out, 'preview_base.png'), 55, -60, 'Base box')
    render([(parts['cover'], blue)], os.path.join(out, 'preview_cover.png'), 25, -40, 'Cover: phone cradle, back support, pillar')
    render([(parts['pillar_back'], orange)], os.path.join(out, 'preview_pillar_back.png'), 50, -60, 'Pillar back panel')
