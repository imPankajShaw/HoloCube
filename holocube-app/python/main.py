# HoloCube display pipeline (Linux side of the Arduino UNO Q)
#
# Renders pictures with Pillow and sends them to the display engine sketch
# over the Bridge. This step-2 version runs a demo loop and prints speed
# measurements in the App Lab console:
#   1. centred text
#   2. live frames (bouncing ball), measuring frames per second
#   3. a spinning 3D wireframe cube, uploaded once and played by the board
#
# Step 3 will add the phone web page on top of this.

import math
import time

from arduino.app_utils import App, Bridge
from PIL import Image, ImageDraw, ImageFont, ImageOps

# ---------------- Settings ----------------
W = H = 128
SAFE = 118            # visible area inside the 25 mm cube (pixels, centred)
FLIP_TOP_BOTTOM = True  # matches the "mirrored + upside down" setting that read correctly
FLIP_LEFT_RIGHT = False
CONTRAST = 255
# ------------------------------------------

MAX_FRAMES = 30       # updated from the sketch at start-up
PAGE_BYTES = 128


def log(*args):
    print("[HoloCube]", *args, flush=True)


# ---------- Rendering helpers ----------

def blank():
    return Image.new("1", (W, H), 0)


def font(size):
    try:
        return ImageFont.load_default(size=size)  # Pillow 10.1+
    except TypeError:
        for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
        return ImageFont.load_default()


def text_image(text, size=None):
    """Text centred in the cube. With no size, the biggest size that fits is used."""
    img = blank()
    d = ImageDraw.Draw(img)
    sizes = [size] if size else [40, 34, 28, 24, 20, 16, 13, 10]
    for s in sizes:
        f = font(s)
        l, t, r, b = d.textbbox((0, 0), text, font=f)
        if r - l <= SAFE - 6 or s == sizes[-1]:
            break
    x = (W - (r - l)) // 2 - l
    y = (H - (b - t)) // 2 - t
    d.text((x, y), text, font=f, fill=1)
    return img


def to_pages(img):
    """Convert a 128x128 image to the display's memory layout: 16 pages x 128 bytes,
    each byte = 8 vertical pixels, lowest bit at the top."""
    img = img.convert("1").resize((W, H))
    if FLIP_TOP_BOTTOM:
        img = ImageOps.flip(img)
    if FLIP_LEFT_RIGHT:
        img = ImageOps.mirror(img)
    px = img.load()
    pages = []
    for p in range(H // 8):
        y0 = p * 8
        row = bytearray(W)
        for x in range(W):
            v = 0
            for bit in range(8):
                if px[x, y0 + bit]:
                    v |= 1 << bit
            row[x] = v
        pages.append(bytes(row))
    return pages


# ---------- Talking to the sketch ----------

def upload(slot, img):
    for page, data in enumerate(to_pages(img)):
        Bridge.call("hc_page", slot, page, data)


def show(img, slot=0):
    upload(slot, img)
    Bridge.call("hc_show", slot)


def play(first, count, fps, loops=0):
    Bridge.call("hc_play", first, count, fps, loops)


# ---------- Demo content ----------

def bouncing_ball_frames(n):
    x, y, vx, vy, r = 40.0, 30.0, 5.0, 3.5, 9
    lo, hi = (W - SAFE) // 2, (W + SAFE) // 2
    for _ in range(n):
        img = blank()
        d = ImageDraw.Draw(img)
        d.rectangle((lo, lo, hi - 1, hi - 1), outline=1)
        d.ellipse((x - r, y - r, x + r, y + r), fill=1)
        yield img
        x += vx
        y += vy
        if x - r < lo or x + r > hi:
            vx = -vx
        if y - r < lo or y + r > hi:
            vy = -vy


def wire_cube_frame(angle):
    pts = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
           (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
    edges = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4),
             (0, 4), (1, 5), (2, 6), (3, 7)]
    ca, sa = math.cos(angle), math.sin(angle)
    cb, sb = math.cos(angle * 0.6), math.sin(angle * 0.6)
    proj = []
    for x, y, z in pts:
        x, z = x * ca - z * sa, x * sa + z * ca      # spin around vertical axis
        y, z = y * cb - z * sb, y * sb + z * cb      # tilt
        k = 34 / (z + 4) * 4 / 1.6
        proj.append((W / 2 + x * k, H / 2 + y * k))
    img = blank()
    d = ImageDraw.Draw(img)
    for a, b in edges:
        d.line((proj[a], proj[b]), fill=1, width=2)
    return img


# ---------- Main ----------

def setup():
    global MAX_FRAMES
    for attempt in range(20):
        try:
            MAX_FRAMES = int(Bridge.call("hc_ping"))
            break
        except Exception as e:  # sketch may still be starting
            log("waiting for sketch...", e)
            time.sleep(1)
    log("sketch ready, animation slots:", MAX_FRAMES)
    Bridge.call("hc_contrast", CONTRAST)


def loop():
    # 1. Centred text
    t0 = time.time()
    show(text_image("HoloCube"))
    log(f"text frame sent in {(time.time() - t0) * 1000:.0f} ms")
    time.sleep(3)

    # 2. Live frames: measure frames per second over the Bridge
    n = 30
    t0 = time.time()
    for img in bouncing_ball_frames(n):
        show(img)
    fps = n / (time.time() - t0)
    log(f"live streaming speed: {fps:.1f} frames per second")
    show(text_image(f"{fps:.1f} fps"))
    time.sleep(3)

    # 3. Spinning cube: upload once, then the board plays it by itself
    count = min(30, MAX_FRAMES - 1)
    show(text_image("loading", 20))
    t0 = time.time()
    for i in range(count):
        upload(1 + i, wire_cube_frame(2 * math.pi * i / count))
    log(f"uploaded {count} animation frames in {time.time() - t0:.1f} s")
    play(1, count, fps=25)
    time.sleep(10)
    Bridge.call("hc_stop")


setup()
App.run(user_loop=loop)
