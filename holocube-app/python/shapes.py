# HoloCube 3D shapes: wireframe objects that turn and float in the cube.
#
# Each pattern is one seamless loop of frames: the rotation angles go round a whole
# number of times and the float goes up and down once, so the board can play the
# frames over and over without a jump. Python makes the frames once; the sketch
# plays them at full speed.

import math

from PIL import Image, ImageDraw

W = H = 128
S = 4                      # draw 4x bigger, then scale down: smooth lines

# ---------------- Geometry ----------------


def _cube(s=1.0):
    v = [(x, y, z) for x in (-s, s) for y in (-s, s) for z in (-s, s)]
    e = [(a, b) for a in range(8) for b in range(a + 1, 8)
         if sum(1 for i in range(3) if v[a][i] != v[b][i]) == 1]
    return v, e


def _octahedron(s=1.3):
    v = [(s, 0, 0), (-s, 0, 0), (0, s, 0), (0, -s, 0), (0, 0, s), (0, 0, -s)]
    e = [(a, b) for a in range(6) for b in range(a + 1, 6) if a // 2 != b // 2]
    return v, e


def _icosahedron(s=1.05):
    p = (1 + 5 ** 0.5) / 2
    raw = []
    for a in (-1, 1):
        for b in (-p, p):
            raw += [(0, a, b), (a, b, 0), (b, 0, a)]
    n = math.sqrt(1 + p * p)
    v = [(x / n * s * 1.2, y / n * s * 1.2, z / n * s * 1.2) for x, y, z in raw]
    d2 = min(_dist2(v[0], q) for q in v[1:])
    e = [(a, b) for a in range(12) for b in range(a + 1, 12) if abs(_dist2(v[a], v[b]) - d2) < 1e-6]
    return v, e


def _dodecahedron(s=1.05):
    p = (1 + 5 ** 0.5) / 2
    raw = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    for a in (-1, 1):
        for b in (-1, 1):
            raw += [(0, a / p, b * p), (a / p, b * p, 0), (b * p, 0, a / p)]
    k = s * 1.25 / math.sqrt(3)
    v = [(x * k, y * k, z * k) for x, y, z in raw]
    d2 = min(_dist2(v[0], q) for q in v[1:])
    e = [(a, b) for a in range(20) for b in range(a + 1, 20) if abs(_dist2(v[a], v[b]) - d2) < 1e-6]
    return v, e


def _pyramid(s=1.25):
    v = [(-s, s * 0.75, -s), (s, s * 0.75, -s), (s, s * 0.75, s), (-s, s * 0.75, s), (0, -s * 1.1, 0)]
    e = [(0, 1), (1, 2), (2, 3), (3, 0), (0, 4), (1, 4), (2, 4), (3, 4)]
    return v, e


def _torus(R=1.0, r=0.42, nu=14, nv=6):
    v, e = [], []
    for i in range(nu):
        a = 2 * math.pi * i / nu
        for j in range(nv):
            b = 2 * math.pi * j / nv
            v.append(((R + r * math.cos(b)) * math.cos(a), r * math.sin(b), (R + r * math.cos(b)) * math.sin(a)))
            k = i * nv + j
            e.append((k, i * nv + (j + 1) % nv))          # small ring
            e.append((k, ((i + 1) % nu) * nv + j))        # around the big ring
    return v, e


def _globe(r=1.25, lat=5, lon=8, seg=24):
    v, e = [], []
    for i in range(1, lat + 1):                          # latitude circles
        phi = math.pi * i / (lat + 1) - math.pi / 2
        start = len(v)
        for k in range(seg):
            a = 2 * math.pi * k / seg
            v.append((r * math.cos(phi) * math.cos(a), r * math.sin(phi), r * math.cos(phi) * math.sin(a)))
            e.append((start + k, start + (k + 1) % seg))
    for j in range(lon):                                 # meridians
        a = math.pi * j / lon
        start = len(v)
        for k in range(seg):
            t = 2 * math.pi * k / seg
            v.append((r * math.cos(t) * math.cos(a), r * math.sin(t), r * math.cos(t) * math.sin(a)))
            e.append((start + k, start + (k + 1) % seg))
    return v, e


def _dist2(a, b):
    return sum((a[i] - b[i]) ** 2 for i in range(3))


# ---------------- Maths ----------------


def _rot(p, ax, ay, az):
    x, y, z = p
    c, s = math.cos(ax), math.sin(ax)
    y, z = y * c - z * s, y * s + z * c
    c, s = math.cos(ay), math.sin(ay)
    x, z = x * c + z * s, -x * s + z * c
    c, s = math.cos(az), math.sin(az)
    x, y = x * c - y * s, x * s + y * c
    return x, y, z


def _project(p, scale, cx, cy, dist=6.0):
    x, y, z = p
    k = dist / (dist + z)
    return cx + x * k * scale, cy + y * k * scale, z


class Canvas:
    def __init__(self):
        self.img = Image.new("L", (W * S, H * S), 0)
        self.d = ImageDraw.Draw(self.img)

    def line(self, a, b, depth=0.0, base=1.6):
        """Lines nearer to you are drawn thicker, which gives the shape depth."""
        w = max(1, int((base - depth * 0.45) * S))
        self.d.line([(a[0] * S, a[1] * S), (b[0] * S, b[1] * S)], fill=255, width=w)

    def dot(self, p, r):
        x, y = p[0] * S, p[1] * S
        self.d.ellipse((x - r * S, y - r * S, x + r * S, y + r * S), fill=255)

    def finish(self):
        small = self.img.resize((W, H), Image.LANCZOS)
        return small.point(lambda v: 255 if v >= 100 else 0).convert("1")


def _wire(c, v, e, angles, scale, cx, cy, base=1.6, dots=0.0):
    pts = [_project(_rot(p, *angles), scale, cx, cy) for p in v]
    for a, b in sorted(e, key=lambda ab: -(pts[ab[0]][2] + pts[ab[1]][2])):   # far edges first
        c.line(pts[a], pts[b], (pts[a][2] + pts[b][2]) / 2, base)
    if dots:
        for p in pts:
            c.dot(p, dots * (1.15 - p[2] * 0.2))


def _shadow(c, cx, y, w):
    """A small floor ellipse under a floating shape: it shrinks as the shape rises."""
    c.d.ellipse(((cx - w) * S, (y - 1.2) * S, (cx + w) * S, (y + 1.2) * S), outline=255, width=S)


# ---------------- Patterns ----------------
# t goes 0 -> 1 over one loop. Every angle must turn a whole number of times.

TAU = 2 * math.pi
SAFE = 118


def _solid(model, tilt=(1, 1, 0), scale=27, base=1.6, dots=1.4, shadow=True):
    v, e = model

    def draw(c, t):
        bob = math.sin(TAU * t) * 5
        cy = 60 + bob
        _wire(c, v, e, (TAU * t * tilt[0] + 0.4, TAU * t * tilt[1], TAU * t * tilt[2]), scale, 64, cy, base, dots)
        if shadow:
            _shadow(c, 64, 112, 16 - bob * 0.8)
    return draw


def _tesseract(c, t):
    """4D hypercube: the inner cube turns inside out through the outer one."""
    v4 = [(x, y, z, w) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1) for w in (-1, 1)]
    e = [(a, b) for a in range(16) for b in range(a + 1, 16)
         if sum(1 for i in range(4) if v4[a][i] != v4[b][i]) == 1]
    a4 = TAU * t
    pts3 = []
    for x, y, z, w in v4:
        x, w = x * math.cos(a4) - w * math.sin(a4), x * math.sin(a4) + w * math.cos(a4)   # 4D turn
        k = 1.6 / (2.6 - w)
        pts3.append((x * k, y * k, z * k))
    ang = (0.5, TAU * t, 0)
    pts = [_project(_rot(p, *ang), 27, 64, 64) for p in pts3]
    for a, b in e:
        c.line(pts[a], pts[b], (pts[a][2] + pts[b][2]) / 2, 1.5)
    for p in pts:
        c.dot(p, 1.2)


def _atom(c, t):
    """Three electrons on tilted orbits around a nucleus."""
    cx, cy = 64, 62 + math.sin(TAU * t) * 3
    for k, tilt in enumerate((0, math.pi / 3, -math.pi / 3)):
        ring = [(1.45 * math.cos(TAU * i / 40), 0.0, 1.45 * math.sin(TAU * i / 40)) for i in range(40)]
        ang = (0.3, 0, tilt)
        pts = [_project(_rot(p, *ang), 36, cx, cy) for p in ring]
        for i in range(40):
            c.line(pts[i], pts[(i + 1) % 40], 0, 1.0)
        a = TAU * (t * (k + 1) + k / 3)
        e = _project(_rot((1.45 * math.cos(a), 0.0, 1.45 * math.sin(a)), *ang), 36, cx, cy)
        c.dot(e, 3.2 - e[2] * 0.8)
    c.dot((cx, cy), 6)


def _helix(c, t):
    """DNA: two strands with rungs, turning round."""
    n = 18
    pts = []
    for i in range(n):
        y = -1.5 + 3.0 * i / (n - 1)
        a = TAU * t + i * 0.55
        pts.append(((math.cos(a) * 0.8, y, math.sin(a) * 0.8), (math.cos(a + math.pi) * 0.8, y, math.sin(a + math.pi) * 0.8)))
    proj = [(_project(_rot(p, 0.25, 0, 0.35), 30, 64, 64), _project(_rot(q, 0.25, 0, 0.35), 30, 64, 64)) for p, q in pts]
    for i, (p, q) in enumerate(proj):
        if i % 2 == 0:
            c.line(p, q, (p[2] + q[2]) / 2, 0.9)
        if i:
            for k in (0, 1):
                c.line(proj[i - 1][k], proj[i][k], proj[i][k][2], 1.9)
        c.dot(p, 1.9 - p[2] * 0.5)
        c.dot(q, 1.9 - q[2] * 0.5)


def _cubes_orbit(c, t):
    """A big cube in the middle and three small ones circling it."""
    v, e = _cube()
    _wire(c, v, e, (0.5, TAU * t, TAU * t), 22, 64, 62, 1.5, 1.0)
    for k in range(3):
        a = TAU * (t + k / 3)
        x, y, z = math.cos(a) * 1.9, math.sin(a * 2) * 0.25, math.sin(a) * 1.9
        x, y, z = _rot((x, y, z), 0.35, 0, 0)
        px, py, pz = _project((x, y, z), 20, 64, 62)
        _wire(c, v, e, (TAU * t * 2, TAU * t * 2, 0), 7 * (1.1 - pz * 0.15), px, py, 1.1)


def _tunnel(c, t):
    """Flying through a tunnel of turning squares."""
    n = 7
    for k in range(n):
        z = ((k + t) / n)
        s = 6 + 140 * z ** 2
        a = TAU * (t / n) + k * (TAU / 4 / n) * 4
        pts = [(64 + s * math.cos(a + q * TAU / 4), 64 + s * math.sin(a + q * TAU / 4)) for q in range(4)]
        for q in range(4):
            c.line(pts[q], pts[(q + 1) % 4], 1 - z * 2, 1.1 + z)


# ---------------- Text helper ----------------
_fonts = {}


def _font(size):
    from PIL import ImageFont
    if size not in _fonts:
        f = None
        for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
            try:
                f = ImageFont.truetype(path, size)
                break
            except OSError:
                pass
        _fonts[size] = f or ImageFont.load_default()
    return _fonts[size]


def _text(c, x, y, txt, size):
    f = _font(int(size * S))
    l, t, r, b = c.d.textbbox((0, 0), txt, font=f)
    c.d.text((x * S - (l + r) / 2, y * S - (t + b) / 2), txt, font=f, fill=255)


def _rand(seed):
    """Small repeatable random numbers (same picture every time)."""
    x = seed * 2654435761 % 4294967296

    def nxt():
        nonlocal x
        x = (1103515245 * x + 12345) % 2147483648
        return x / 2147483648
    return nxt


# ---------------- Animal DNA ----------------
# Every animal's DNA has the same double-helix shape; what differs is the order of
# the base pairs and how the DNA is packed into chromosomes. The rungs here follow a
# made-up sequence per animal (solid = A-T, broken = G-C); the chromosome count is real.
ANIMALS = {
    "rat": ("RAT", 42, 11),
    "elephant": ("ELEPHANT", 56, 23),
    "tiger": ("TIGER", 38, 37),
    "dog": ("DOG", 78, 41),
    "horse": ("HORSE", 64, 53),
}


def _animal(c, kind, x0, y0, w, h):
    """Small side-view silhouette, facing right, in the box x0, y0, w, h."""
    d = c.d

    def P(x, y):
        return ((x0 + x * w) * S, (y0 + y * h) * S)

    def ell(x, y, rx, ry, fill=255):
        d.ellipse((*P(x - rx, y - ry), *P(x + rx, y + ry)), fill=fill)

    def poly(*pts, fill=255):
        d.polygon([P(*q) for q in pts], fill=fill)

    def line(*pts, wd=1.4):
        d.line([P(*q) for q in pts], fill=255, width=int(wd * S), joint="curve")

    def legs(xs, top, bottom, wd=0.07):
        for x in xs:
            d.rectangle((*P(x - wd / 2, top), *P(x + wd / 2, bottom)), fill=255)

    if kind == "rat":
        ell(0.45, 0.62, 0.28, 0.22)
        poly((0.68, 0.45), (0.95, 0.68), (0.66, 0.78))
        ell(0.68, 0.42, 0.07, 0.09)
        line((0.18, 0.7), (0.06, 0.85), (0.0, 0.6), (0.06, 0.35), wd=1.0)
        legs((0.3, 0.6), 0.78, 0.92, 0.05)
    elif kind == "elephant":
        ell(0.42, 0.42, 0.32, 0.26)
        ell(0.76, 0.34, 0.15, 0.17)
        poly((0.84, 0.4), (0.95, 0.62), (0.94, 0.95), (0.86, 0.95), (0.85, 0.66), (0.78, 0.5))
        ell(0.66, 0.38, 0.1, 0.16, fill=0)
        d.ellipse((*P(0.58, 0.24), *P(0.74, 0.54)), outline=255, width=S)
        legs((0.2, 0.36, 0.52, 0.64), 0.55, 1.0, 0.1)
        line((0.1, 0.4), (0.03, 0.62), wd=1.0)
    elif kind == "tiger":
        ell(0.45, 0.45, 0.32, 0.18)
        ell(0.8, 0.36, 0.13, 0.15)
        poly((0.72, 0.22), (0.76, 0.12), (0.8, 0.22))
        legs((0.2, 0.32, 0.58, 0.7), 0.5, 0.95, 0.07)
        line((0.14, 0.4), (0.04, 0.3), (0.02, 0.08), wd=1.2)
        for x in (0.3, 0.42, 0.54):
            d.line([P(x, 0.29), P(x + 0.04, 0.5)], fill=0, width=int(1.1 * S))
    elif kind == "dog":
        ell(0.45, 0.48, 0.28, 0.15)
        ell(0.76, 0.3, 0.12, 0.13)
        poly((0.8, 0.26), (1.0, 0.34), (0.98, 0.42), (0.8, 0.42))
        poly((0.68, 0.22), (0.66, 0.46), (0.74, 0.4))
        legs((0.24, 0.36, 0.56, 0.68), 0.52, 0.95, 0.07)
        line((0.18, 0.44), (0.08, 0.2), wd=1.2)
    else:  # horse
        ell(0.42, 0.45, 0.3, 0.15)
        poly((0.6, 0.4), (0.78, 0.06), (0.88, 0.1), (0.74, 0.45))
        poly((0.78, 0.04), (1.0, 0.22), (0.95, 0.3), (0.82, 0.18))
        legs((0.2, 0.3, 0.55, 0.65), 0.52, 1.0, 0.06)
        poly((0.13, 0.4), (0.04, 0.82), (0.09, 0.84), (0.17, 0.48))


def _dna(animal):
    name, chromosomes, seed = ANIMALS[animal]
    rnd = _rand(seed)
    seq = [rnd() < 0.5 for _ in range(16)]

    def draw(c, t):
        n = 16
        cx, top, bottom = 64, 12, 92
        pts = []
        for i in range(n):
            y = top + (bottom - top) * i / (n - 1)
            a = TAU * t + i * 0.62
            pts.append(((cx + 26 * math.cos(a), y, math.sin(a)), (cx + 26 * math.cos(a + math.pi), y, math.sin(a + math.pi))))
        for i, (p, q) in enumerate(pts):
            if seq[i]:
                c.line(p, q, (p[2] + q[2]) / 2, 1.1)          # A-T: solid rung
            else:                                             # G-C: rung with a gap
                m1 = ((p[0] * 0.6 + q[0] * 0.4), p[1])
                m2 = ((p[0] * 0.4 + q[0] * 0.6), p[1])
                c.line(p, m1, p[2], 1.1)
                c.line(m2, q, q[2], 1.1)
            if i:
                for k in (0, 1):
                    c.line(pts[i - 1][k], pts[i][k], -pts[i][k][2], 1.9)
            for r in (p, q):
                c.dot(r, 1.5 + r[2] * 0.5)
        _animal(c, animal, 10, 98, 34, 24)
        _text(c, 84, 104, name, 10 if len(name) < 7 else 8.5)
        _text(c, 84, 117, f"{chromosomes} chrom.", 7.5)
    return draw


# ---------------- Scenes ----------------


def _cloud(c, cx, cy, k):
    for dx, dy, r in ((-14, 3, 9), (-4, -4, 12), (9, -1, 10), (18, 4, 7), (2, 5, 9)):
        c.d.ellipse(((cx + (dx - r) * k) * S, (cy + (dy - r) * k) * S, (cx + (dx + r) * k) * S, (cy + (dy + r) * k) * S), fill=255)
    c.d.rectangle(((cx - 16 * k) * S, (cy + 4 * k) * S, (cx + 19 * k) * S, (cy + 11 * k) * S), fill=255)


def _rain(c, t):
    """Rain falling from two clouds, splashing on the ground, with one flash of lightning."""
    rnd = _rand(7)
    ground = 112
    for i in range(26):
        x0, ph, sp = 10 + rnd() * 108, rnd(), 1 + int(rnd() * 2)
        y = 34 + ((ph + t * sp) % 1) * (ground - 34)
        x = x0 - (y - 34) * 0.12
        if y > ground - 4:                                    # splash
            c.line((x - 3, ground - 3), (x, ground), 0, 0.9)
            c.line((x + 3, ground - 3), (x, ground), 0, 0.9)
        else:
            c.line((x, y), (x - 1.2, y + 7), 0, 1.0)
    c.line((8, ground + 1), (120, ground + 1), 0, 1.0)
    for i, x in enumerate((36, 88)):                          # puddle ripples
        r = 4 + ((t * 2 + i * 0.5) % 1) * 12
        c.d.ellipse(((x - r) * S, (ground + 5 - r * 0.25) * S, (x + r) * S, (ground + 5 + r * 0.25) * S), outline=255, width=S)
    _cloud(c, 42, 24, 1.15)
    _cloud(c, 90, 20, 0.95)
    if 0.55 <= t < 0.62:                                      # lightning
        pts = [(78, 32), (70, 52), (78, 52), (66, 80), (74, 80), (60, 104)]
        for a, b in zip(pts, pts[1:]):
            c.line(a, b, 0, 1.6)


def _shooting_stars(c, t):
    rnd = _rand(3)
    for i in range(38):                                       # twinkling sky
        x, y, ph = 6 + rnd() * 116, 6 + rnd() * 116, rnd()
        r = 0.6 + 0.9 * (0.5 + 0.5 * math.sin(TAU * (t * 2 + ph)))
        if r > 0.8:
            c.dot((x, y), r)
    for start, x0, y0, dx, dy in ((0.0, 110, 10, -1.0, 0.55), (0.35, 120, 40, -1.0, 0.35), (0.65, 70, 6, -0.6, 0.8)):
        u = (t - start) % 1
        if u > 0.45:
            continue
        u /= 0.45
        hx, hy = x0 + dx * 100 * u, y0 + dy * 100 * u
        for k in range(10):                                   # tail: dots getting smaller
            tx, ty = hx - dx * k * 3.2, hy - dy * k * 3.2
            c.dot((tx, ty), max(0.4, 1.9 - k * 0.17))
        c.dot((hx, hy), 2.4)


def _world(c, t):
    """The Earth turning, with real coastlines (Natural Earth), tilted 23 degrees."""
    import worldmap
    bob = math.sin(TAU * t) * 3
    cx, cy, r = 64, 58 + bob, 46
    tilt = math.radians(23.4)
    ct, st = math.cos(tilt), math.sin(tilt)
    rot = 360 * t
    small = Image.new("L", (W, H), 0)
    px = small.load()
    for yy in range(int(cy - r), int(cy + r) + 1):
        for xx in range(int(cx - r), int(cx + r) + 1):
            x, y = (xx - cx) / r, (cy - yy) / r
            d2 = x * x + y * y
            if d2 > 1 or not (0 <= xx < W and 0 <= yy < H):
                continue
            z = math.sqrt(1 - d2)
            y2, z2 = y * ct + z * st, -y * st + z * ct     # undo the axis tilt
            lat = math.degrees(math.asin(max(-1, min(1, y2))))
            lon = (math.degrees(math.atan2(x, z2)) - rot + 540) % 360 - 180
            if worldmap.is_land(lat, lon):
                px[xx, yy] = 255
    c.img.paste(small.resize((W * S, H * S), Image.NEAREST))
    c.d.ellipse(((cx - r - 1) * S, (cy - r - 1) * S, (cx + r + 1) * S, (cy + r + 1) * S), outline=255, width=int(1.2 * S))
    _shadow(c, 64, 115, 14 - bob)


# ---------------- 3D printing timelapse ----------------


def _print_job(kind):
    """A printer builds the object layer by layer, then shows it finished."""
    def contour(h):
        n = 28
        if kind == "vase":
            r = 0.42 + 0.2 * math.sin(h * math.pi * 1.6 + 0.3)
            return [(r * math.cos(TAU * i / n), r * math.sin(TAU * i / n)) for i in range(n)]
        if kind == "pawn":
            prof = [(0, .6), (.12, .55), (.18, .35), (.5, .22), (.62, .34), (.66, .2), (.8, .3), (.92, .28), (1, .05)]
            for (h0, r0), (h1, r1) in zip(prof, prof[1:]):
                if h <= h1:
                    r = r0 + (r1 - r0) * (h - h0) / (h1 - h0)
                    break
            return [(r * math.cos(TAU * i / n), r * math.sin(TAU * i / n)) for i in range(n)]
        if kind == "star":
            tw = h * 1.2
            return [((0.62 if i % 2 == 0 else 0.27) * math.cos(TAU * i / 10 + tw),
                     (0.62 if i % 2 == 0 else 0.27) * math.sin(TAU * i / 10 + tw)) for i in range(10)]
        # heart
        k = 0.036 * (1 - 0.25 * h)
        pts = []
        for i in range(n):
            a = TAU * i / n
            x = 16 * math.sin(a) ** 3
            y = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)
            pts.append((x * k, -y * k))
        return pts

    height = {"vase": 1.5, "pawn": 1.4, "star": 1.1, "heart": 0.7}[kind]
    cam = 0.5

    def proj(x, y, z, spin):
        x, z = x * math.cos(spin) - z * math.sin(spin), x * math.sin(spin) + z * math.cos(spin)
        y2 = y * math.cos(cam) - z * math.sin(cam)
        z2 = y * math.sin(cam) + z * math.cos(cam)
        k = 6 / (6 + z2)
        return 64 + x * k * 40, 92 - y2 * k * 40, z2

    def draw(c, t):
        build = min(1.0, t / 0.8)
        spin = 0.3
        layers = 18
        # build plate
        plate = [proj(x, 0, z, spin) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for a, b in zip(plate, plate[1:] + plate[:1]):
            c.line(a, b, 0, 1.2)
        done = int(build * layers)
        for L in range(done + 1):
            h = min(build, L / layers)
            pts = [proj(x, h * height, z, spin) for x, z in contour(h)]
            for a, b in zip(pts, pts[1:] + pts[:1]):
                c.line(a, b, a[2], 1.0)
        if build < 1:
            # nozzle runs round the newest layer, gantry rail above it
            ring = contour(build)
            k = int((t * 0.8 * len(ring) * layers / 0.8) % len(ring))
            nx, ny, _ = proj(ring[k][0], build * height + 0.05, ring[k][1], spin)
            c.d.polygon([((nx - 3) * S, (ny - 4) * S), ((nx + 3) * S, (ny - 4) * S), (nx * S, ny * S)], fill=255)
            c.d.rectangle(((nx - 5) * S, (ny - 11) * S, (nx + 5) * S, (ny - 4) * S), outline=255, width=S)
            c.line((10, ny - 13), (118, ny - 13), 0, 1.2)
            c.line((10, ny - 16), (118, ny - 16), 0, 0.8)
        else:
            _text(c, 64, 12, "DONE", 9)
    return draw


PATTERNS = {
    # key: (label, drawing function, group on the phone page)
    "cube": ("Cube", _solid(_cube(), (1, 1, 0)), "Shapes"),
    "diamond": ("Diamond", _solid(_octahedron(), (0, 1, 0), scale=32), "Shapes"),
    "pyramid": ("Pyramid", _solid(_pyramid(), (0, 1, 0), scale=25), "Shapes"),
    "icosahedron": ("Crystal ball", _solid(_icosahedron(), (1, 1, 0), scale=34, dots=1.2), "Shapes"),
    "dodecahedron": ("Dodecahedron", _solid(_dodecahedron(), (0, 1, 1), scale=34, dots=1.0), "Shapes"),
    "torus": ("Donut", _solid(_torus(), (1, 1, 0), scale=35, base=1.0, dots=0, shadow=False), "Shapes"),
    "globe": ("Wire globe", _solid(_globe(), (0, 1, 0), scale=33, base=1.0, dots=0), "Shapes"),
    "tesseract": ("4D hypercube", _tesseract, "Shapes"),
    "atom": ("Atom", _atom, "Shapes"),
    "helix": ("DNA helix", _helix, "Shapes"),
    "orbit": ("Cube with moons", _cubes_orbit, "Shapes"),
    "tunnel": ("Tunnel", _tunnel, "Shapes"),
    "world": ("World globe", _world, "Scenes"),
    "rain": ("Rain", _rain, "Scenes"),
    "meteors": ("Shooting stars", _shooting_stars, "Scenes"),
    **{f"dna_{k}": (v[0].title(), _dna(k), "Animal DNA") for k, v in ANIMALS.items()},
    "print_vase": ("Vase", _print_job("vase"), "3D printing"),
    "print_pawn": ("Chess pawn", _print_job("pawn"), "3D printing"),
    "print_star": ("Twisted star", _print_job("star"), "3D printing"),
    "print_heart": ("Heart", _print_job("heart"), "3D printing"),
}


def frames(name, count=28):
    draw = PATTERNS.get(name, PATTERNS["cube"])[1]
    out = []
    for i in range(count):
        c = Canvas()
        draw(c, i / count)
        out.append(c.finish())
    return out
