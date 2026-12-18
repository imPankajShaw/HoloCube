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


PATTERNS = {
    "cube": ("Cube", _solid(_cube(), (1, 1, 0))),
    "diamond": ("Diamond", _solid(_octahedron(), (0, 1, 0), scale=32)),
    "pyramid": ("Pyramid", _solid(_pyramid(), (0, 1, 0), scale=25)),
    "icosahedron": ("Crystal ball", _solid(_icosahedron(), (1, 1, 0), scale=34, dots=1.2)),
    "dodecahedron": ("Dodecahedron", _solid(_dodecahedron(), (0, 1, 1), scale=34, dots=1.0)),
    "torus": ("Donut", _solid(_torus(), (1, 1, 0), scale=35, base=1.0, dots=0, shadow=False)),
    "globe": ("Globe", _solid(_globe(), (0, 1, 0), scale=33, base=1.0, dots=0)),
    "tesseract": ("4D hypercube", _tesseract),
    "atom": ("Atom", _atom),
    "helix": ("DNA helix", _helix),
    "orbit": ("Cube with moons", _cubes_orbit),
    "tunnel": ("Tunnel", _tunnel),
}


def frames(name, count=28):
    draw = PATTERNS.get(name, PATTERNS["cube"])[1]
    out = []
    for i in range(count):
        c = Canvas()
        draw(c, i / count)
        out.append(c.finish())
    return out
