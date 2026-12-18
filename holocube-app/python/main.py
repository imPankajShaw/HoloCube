# HoloCube (Linux side of the Arduino UNO Q)
#
# - Serves the phone page (assets/) with the WebUI brick on port 7000.
# - Renders images, animations, text, drawings, lyrics and notifications
#   with Pillow, and sends them to the display engine sketch over the Bridge.
#
# What is shown, in priority order:
#   1. a notification (for a few seconds), if Notifications is on
#   2. the current lyric line, if Lyrics is on and the song is playing
#      (with notes and sparkles floating around it, drawn by the sketch)
#   3. Text, for a few seconds while you are typing on the phone
#   4. Clock / Image / Animation / Text / Drawing: every one that is on and has
#      content, taking turns every "rotate" seconds
#
# Text is live: it auto-sizes as you type. Once it is too long for the cube it
# scrolls up a line at a time, keeping the newest line at the bottom. When you
# stop typing, the cube reads through long text from the top, line by line.

import base64
import io
import json
import urllib.parse
import urllib.request
import math
import os
import unicodedata
import threading
import time

from arduino.app_utils import App, Bridge
from arduino.app_bricks.web_ui import WebUI
import clock_face
import shapes
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageSequence, features

W = H = 128
SAFE = 118            # visible area inside the 25 mm cube (pixels, centred)
PAGE_BYTES = 128
ROTATING = ["clock", "shapes", "image", "animation", "text", "drawing"]

# ---------------- State (changed from the phone page) ----------------
lock = threading.RLock()
state = {
    "modes": {"clock": True, "shapes": False, "image": False, "animation": False, "text": False,
              "drawing": False, "lyrics": False, "notifications": True},
    "settings": {"brightness": 255, "flip_tb": True, "flip_lr": False,
                 "invert": False, "style": "solid", "threshold": 0,
                 "rotate_s": 8, "lyrics_fx": "notes",
                 "leds": True, "led_brightness": 7,
                 "clock_style": "switch", "clock_city": "", "temp_unit": "c",
                 "clock_seconds": True, "clock_24h": True, "tz": "",
                 "clock_spin": "holo", "spin_fps": 12},
    "text": {"value": "HoloCube", "size": 0},
    "anim_fps": 12,
    # 3D shapes: one pattern, or "play all" changes pattern every cycle_s seconds
    "shapes": {"pattern": "cube", "cycle": False, "cycle_s": 12, "fps": 15},
}
content = {"image": None, "animation": [], "drawing": None}
versions = {k: 0 for k in ROTATING + ["lyrics", "settings"]}
lyric = {"line": "", "playing": False}
# "Other app" mode: the board keeps time itself, so the phone page can sit in the
# background while the song plays in Spotify / YouTube Music.
lyric_timer = {"lines": [], "start": None, "paused_at": None, "offset": 0.0, "index": -2}
DISPLAY_LAG = 0.25
notification = {"img": None, "until": 0.0, "id": 0}
info = {"max_frames": 30, "live_fps": None, "fx": False, "leds": False}
# LED matrix (8 x 13 on the UNO Q): 0 off, 1 soft glow, 2 beat bars, 3 bars from the phone's music
audio = {"levels": None, "at": 0.0}
led = {"sent": None, "levels_at": 0.0, "line": None}
SPIN_FRAMES = 24      # one turn of the spinning clock
FX_MODES = {"off": 0, "notes": 1, "stars": 2}

# Live text
TEXT_SIZES = [44, 36, 30, 26, 22, 18, 15]   # auto size: biggest that fits, 15 is the smallest
TYPING_HOLD = 4.0    # seconds after the last key press: text stays on screen, newest line at the bottom
READ_HOLD = 1.8      # reading through long text: seconds per line
END_HOLD = 3.0       # pause on the last lines before starting again from the top
typing = {"at": 0.0, "focus_until": 0.0}
tv = {"ver": None, "L": None, "top": 0, "next": 0.0}   # what the text view shows now


def log(*args):
    print("[HoloCube]", *args, flush=True)


# ---------------- Rendering ----------------
_font_cache = {}
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
# Indian scripts: (first char, last char, font file). Latin text (English, German,
# Spanish...) uses DejaVu, which already has ä ö ü ß ñ á é and so on.
SCRIPTS = [
    ("\u0900", "\u097f", "NotoSansDevanagari-Bold.ttf"),  # Hindi
    ("\u0b80", "\u0bff", "NotoSansTamil-Bold.ttf"),       # Tamil
    ("\u0c80", "\u0cff", "NotoSansKannada-Bold.ttf"),     # Kannada
    ("\u0d00", "\u0d7f", "NotoSansMalayalam-Bold.ttf"),   # Malayalam
]
# Raqm joins letters correctly (matras, conjuncts). Without it Pillow still draws
# the text, but some joined letters may look slightly off.
HAS_RAQM = features.check("raqm")


def script_font_file(text):
    """Font file for the first Indian script found in text, or None for Latin."""
    for ch in text or "":
        for lo, hi, fname in SCRIPTS:
            if lo <= ch <= hi:
                return fname
    return None


def _load_font(size, fname=None):
    """One real font: an Indian-script Noto font, or DejaVu for Latin (English,
    German, Spanish...)."""
    key = (size, fname)
    if key not in _font_cache:
        f = None
        if fname:
            try:
                engine = ImageFont.Layout.RAQM if HAS_RAQM else ImageFont.Layout.BASIC
                f = ImageFont.truetype(os.path.join(FONT_DIR, fname), size, layout_engine=engine)
            except OSError as e:
                log("font missing:", fname, e)
        for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
            if f is not None:
                break
            try:
                f = ImageFont.truetype(path, size)
            except OSError:
                pass
        if f is None:
            try:
                f = ImageFont.load_default(size=size)  # Pillow 10.1+
            except TypeError:
                f = ImageFont.load_default()
        _font_cache[key] = f
    return _font_cache[key]


def _char_font(ch):
    for lo, hi, fname in SCRIPTS:
        if lo <= ch <= hi:
            return fname
    return None


class MixFont:
    """A font that switches between scripts inside one line, so mixed lyrics
    (for example Hindi + English, or Tamil + Hindi) show every word."""

    def __init__(self, size):
        self.size = size

    def runs(self, text):
        """Split text into (piece, font) runs. Vowel signs and joiners stay with
        their letter; spaces, digits and punctuation use the Latin font, which
        has them all."""
        out, cur, cur_f = [], "", None
        for ch in text:
            cat = unicodedata.category(ch)
            if cur and (cat[0] == "M" or cat == "Cf"):
                cur += ch                      # matra / virama / ZWJ: same piece
                continue
            fname = _char_font(ch)
            if cur and fname == cur_f:
                cur += ch
            else:
                if cur:
                    out.append((cur, cur_f))
                cur, cur_f = ch, fname
        if cur:
            out.append((cur, cur_f))
        return [(t, _load_font(self.size, fname)) for t, fname in out]


def font(size, script=None):
    return MixFont(size)


def tlen(d, text, f):
    """Width of text in pixels (works for MixFont and plain fonts)."""
    if not isinstance(f, MixFont):
        return d.textlength(text, font=f)
    return sum(d.textlength(t, font=rf) for t, rf in f.runs(text))


def tdraw(d, xy, text, f, fill):
    """Draw text with its top-left at xy; each script piece in its own font,
    all sitting on one shared baseline."""
    if not isinstance(f, MixFont):
        d.text(xy, text, font=f, fill=fill)
        return
    x, y = xy
    runs = f.runs(text)
    # shared baseline: below the tallest ascent among the fonts used in this line
    base = y + max(rf.getmetrics()[0] for _, rf in runs) if runs else y
    for t, rf in runs:
        d.text((x, base), t, font=rf, fill=fill, anchor="ls")
        x += d.textlength(t, font=rf)


def blank():
    return Image.new("1", (W, H), 0)


def wrap_lines(draw, text, f, width, break_long=False):
    """Word-wrap text. break_long also splits single words wider than the box."""
    lines = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split():
            test = (cur + " " + w).strip()
            if tlen(draw, test, f) <= width or (not cur and not break_long):
                cur = test
                continue
            if cur:
                lines.append(cur)
            if break_long:
                while len(w) > 1 and tlen(draw, w, f) > width:
                    k = len(w) - 1
                    while k > 1 and tlen(draw, w[:k], f) > width:
                        k -= 1
                    lines.append(w[:k])
                    w = w[k:]
            cur = w
        lines.append(cur)
    return lines


def draw_text_box(d, text, box, size=0):
    """Wrap and centre text inside box=(x0, y0, x1, y1). size 0 = biggest that fits."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    text = (text or "").strip() or " "
    sizes = [size] if size else [44, 36, 30, 26, 22, 18, 15, 12, 10]
    script = script_font_file(text)
    for s in sizes:
        f = font(s, script)
        lines = wrap_lines(d, text, f, bw)
        lh = int(s * (1.45 if script else 1.15))
        total = lh * len(lines)
        widest = max(tlen(d, l, f) for l in lines)
        if (total <= bh and widest <= bw) or s == sizes[-1]:
            break
    y = y0 + (bh - total) / 2
    for l in lines:
        wl = tlen(d, l, f)
        tdraw(d, (x0 + (bw - wl) / 2, y), l, f, 1)
        y += lh


def text_image(text, size=0):
    img = blank()
    m = (W - SAFE) // 2 + 2
    draw_text_box(ImageDraw.Draw(img), text, (m, m, W - m, H - m), size)
    return img


def text_layout(text, size=0):
    """Wrap text for the live text view: biggest size that fits, else the
    smallest size, with as many lines as it needs (the view scrolls)."""
    d = ImageDraw.Draw(blank())
    m = (W - SAFE) // 2 + 2
    box = (m, m, W - m, H - m)
    bw, bh = box[2] - box[0], box[3] - box[1]
    text = text or ""
    script = script_font_file(text)
    for s in ([size] if size else TEXT_SIZES):
        f = font(s, script)
        lh = int(s * (1.45 if script else 1.15))
        lines = wrap_lines(d, text, f, bw)
        if len(lines) * lh <= bh and max(tlen(d, l, f) for l in lines) <= bw:
            break
    else:
        lines = wrap_lines(d, text, f, bw, break_long=True)
    return {"lines": lines, "font": f, "size": s, "lh": lh, "cap": max(1, bh // lh), "box": box}


def text_frame(L, top, shift=0):
    """One picture of the text view: lines top.. top+cap, moved up by shift pixels."""
    x0, y0, x1, y1 = L["box"]
    bw, bh = x1 - x0, y1 - y0
    lines, lh, cap, f = L["lines"], L["lh"], L["cap"], L["font"]
    layer = blank()
    d = ImageDraw.Draw(layer)
    if len(lines) <= cap:
        vis, y = lines, y0 + (bh - lh * len(lines)) / 2
    else:
        vis, y = lines[top:top + cap + 1], y0 + (bh - lh * cap) / 2 - shift
    for l in vis:
        if y > y1:
            break
        tdraw(d, (x0 + (bw - tlen(d, l, f)) / 2, y), l, f, 1)
        y += lh
    clip = (x0 - 3, y0 - 3, x1 + 3, y1 + 3)   # lines sliding out vanish at the cube's edge
    img = blank()
    img.paste(layer.crop(clip), clip[:2])
    return img


def slide_frames(L, top):
    """Frames that slide the view up one line, from top to top + 1."""
    steps = max(1, min(4, round((info["live_fps"] or 8) * 0.3)))
    return [text_frame(L, top, L["lh"] * k / steps) for k in range(1, steps + 1)]


def text_tick(now, force):
    """Pictures to send for the Text mode now (often none)."""
    ver = (versions["text"], versions["settings"])
    typing_now = now - typing["at"] < TYPING_HOLD
    if tv["ver"] != ver:
        old, old_top = tv["L"], tv["top"]
        L = text_layout(state["text"]["value"], state["text"]["size"])
        n, cap = len(L["lines"]), L["cap"]
        top = max(0, n - cap) if typing_now else 0
        # a new line at the bottom while typing: slide the old top line out
        slide = (old is not None and not force and typing_now and top == old_top + 1
                 and old["size"] == L["size"] and old["cap"] == cap
                 and old["lines"][old_top + 1:old_top + cap] == L["lines"][old_top + 1:old_top + cap])
        frames = slide_frames(L, old_top) if slide else [text_frame(L, top)]
        tv.update(ver=ver, L=L, top=top,
                  next=(typing["at"] + TYPING_HOLD) if typing_now else now + READ_HOLD + 1)
        return frames
    L, top = tv["L"], tv["top"]
    n, cap = len(L["lines"]), L["cap"]
    frames = [text_frame(L, top)] if force else []
    if force:
        tv["next"] = max(tv["next"], now + READ_HOLD)
    if n > cap and not typing_now and now >= tv["next"]:
        if top < n - cap:            # pop the top line, bring in the next one
            frames += slide_frames(L, top)
            tv["top"] = top + 1
            tv["next"] = now + (END_HOLD if tv["top"] == n - cap else READ_HOLD)
        else:                        # back to the start
            tv["top"] = 0
            frames = [text_frame(L, 0)]
            tv["next"] = now + READ_HOLD + 1
    return frames


def lyric_image(line, fx):
    """The lyric line. With the animation on, it leaves a little room above
    and below for the notes and sparkles. Returns (image, box of the words)."""
    img = blank()
    m = (W - SAFE) // 2 + 2
    gap = 10 if fx else 0
    draw_text_box(ImageDraw.Draw(img), line, (m, m + gap, W - m, H - m - gap))
    return img, img.getbbox() or (64, 60, 64, 68)


def notification_image(title, message):
    img = blank()
    d = ImageDraw.Draw(img)
    m = (W - SAFE) // 2 + 1
    d.rounded_rectangle((m, m, W - m - 1, H - m - 1), radius=8, outline=1, width=2)
    title = (title or "Notification").strip()
    tf = font(15, script_font_file(title))
    while tlen(d, title, tf) > SAFE - 14 and len(title) > 1:
        title = title[:-1]
    d.rectangle((m, m, W - m - 1, m + 22), fill=1)
    tdraw(d, ((W - tlen(d, title, tf)) / 2, m + 3), title, tf, 0)
    draw_text_box(d, message or "", (m + 6, m + 26, W - m - 6, H - m - 6))
    return img


def otsu(gray):
    """Best black/white cut-off for this picture (Otsu's method)."""
    hist = gray.histogram()
    total = sum(hist)
    sum_all = sum(i * h for i, h in enumerate(hist))
    sum_b = w_b = 0
    best, best_t = -1.0, 128
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b, m_f = sum_b / w_b, (sum_all - sum_b) / w_f
        between = w_b * w_f * (m_b - m_f) ** 2
        if between > best:
            best, best_t = between, t
    return best_t


def picture_image(pic, style=None):
    """Fit any picture into the visible area and convert to black and white.

    style "solid":   clean black/white shapes, no dots (best for most pictures)
    style "outline": only the edges, like a line drawing (very holographic)
    style "shading": fakes grey with dot patterns (photos with soft detail)
    """
    st = state["settings"]
    style = style or st["style"]
    pic = ImageOps.exif_transpose(pic)
    if pic.mode in ("RGBA", "LA", "P"):
        pic = pic.convert("RGBA")
        bg = Image.new("RGBA", pic.size, (0, 0, 0, 255))
        pic = Image.alpha_composite(bg, pic)
    g = pic.convert("L")
    g = ImageOps.contain(g, (SAFE, SAFE), Image.LANCZOS)
    g = ImageOps.autocontrast(g, cutoff=2)
    if style == "shading":
        # crush the darkest tones to pure black so the background has no dots
        g = g.point(lambda v: 0 if v < 70 else v)
        bw = g.convert("1")
    elif style == "outline":
        g = g.filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
        edges = g.filter(ImageFilter.FIND_EDGES)
        thr = st["threshold"] or max(30, otsu(edges))
        bw = edges.point(lambda v: 255 if v >= thr else 0, "1")
    else:
        g = g.filter(ImageFilter.MedianFilter(3))
        thr = st["threshold"] or otsu(g)
        bw = g.point(lambda v: 255 if v >= thr else 0, "1")
    img = blank()
    img.paste(bw, ((W - bw.width) // 2, (H - bw.height) // 2))
    return img


def decode_data_url(data_url):
    b64 = data_url.split(",", 1)[1] if "," in data_url else data_url
    return Image.open(io.BytesIO(base64.b64decode(b64)))


_REVERSE_BITS = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))
_TRANSPOSE = getattr(getattr(Image, "Transpose", Image), "TRANSPOSE")


def to_pages(img):
    """128x128 image -> display memory layout: 16 pages x 128 bytes, LSB on top."""
    s = state["settings"]
    img = img.convert("1")
    if s["invert"]:
        img = ImageOps.invert(img.convert("L")).convert("1")
    if s["flip_tb"]:
        img = ImageOps.flip(img)
    if s["flip_lr"]:
        img = ImageOps.mirror(img)
    # Transposed, each row of packed bytes is one pixel column: byte p holds
    # rows 8p..8p+7 (top row in the high bit), so reverse the bits.
    data = img.transpose(_TRANSPOSE).tobytes().translate(_REVERSE_BITS)
    return [data[p::H // 8] for p in range(H // 8)]


# ---------------- Bridge (only called from the display loop) ----------------

def upload(slot, img):
    for page, data in enumerate(to_pages(img)):
        Bridge.call("hc_page", slot, page, data)


def show(img):
    upload(0, img)
    Bridge.call("hc_show", 0)


# ---------------- Phone page messages ----------------
ui = WebUI()


def public_state():
    with lock:
        return {
            "modes": dict(state["modes"]),
            "settings": dict(state["settings"]),
            "text": dict(state["text"]),
            "anim_fps": state["anim_fps"],
            "has": {"image": content["image"] is not None,
                    "animation": len(content["animation"]) > 0,
                    "drawing": content["drawing"] is not None},
            "anim_frames": len(content["animation"]),
            "shapes": dict(state["shapes"]),
            "shape_list": [[k, v[0], v[2]] for k, v in shapes.PATTERNS.items()],
            "max_frames": info["max_frames"],
            "live_fps": info["live_fps"],
            "weather": {"place": clock_face.weather["place"], "temp": clock_face.temp_text(state["settings"]["temp_unit"]),
                        "error": clock_face.weather["error"]},
        }


def broadcast():
    ui.send_message("state", public_state())


def toast(msg):
    ui.send_message("toast", {"msg": msg})


def on_get_state(sid, data):
    return public_state()


def on_set_mode(sid, data):
    with lock:
        mode = data.get("mode")
        if mode in state["modes"]:
            state["modes"][mode] = bool(data.get("enabled"))
            log(f"mode {mode}: {'on' if state['modes'][mode] else 'off'}")
    broadcast()


def on_set_settings(sid, data):
    with lock:
        for k, v in (data or {}).items():
            if k in state["settings"]:
                state["settings"][k] = type(state["settings"][k])(v)
        versions["settings"] += 1
    broadcast()


def on_set_text(sid, data):
    """live: sent while typing (several times a second). Otherwise the Show button."""
    live = bool(data.get("live"))
    now = time.time()
    with lock:
        was_on = state["modes"]["text"]
        state["text"]["value"] = str(data.get("text", ""))[:1000]
        state["text"]["size"] = int(data.get("size", 0) or 0)
        state["modes"]["text"] = True
        versions["text"] += 1
        typing["at"] = now if live else 0.0
        typing["focus_until"] = now + (TYPING_HOLD if live else max(TYPING_HOLD, state["settings"]["rotate_s"]))
    if not live or not was_on:
        broadcast()


def on_set_image(sid, data):
    try:
        pic = decode_data_url(data["data"])
        pic.load()
    except Exception as e:
        toast(f"Could not read that image: {e}")
        return
    with lock:
        content["image"] = pic
        state["modes"]["image"] = True
        versions["image"] += 1
    toast("Image received")
    broadcast()


def on_set_animation(sid, data):
    """Either {frames:[dataURL...], fps} from a video, or {gif: dataURL}."""
    limit = info["max_frames"] - 1
    frames, fps = [], int(data.get("fps") or 12)
    try:
        if data.get("gif"):
            gif = decode_data_url(data["gif"])
            raw = [f.copy() for f in ImageSequence.Iterator(gif)]
            durations = [f.info.get("duration", 80) or 80 for f in ImageSequence.Iterator(gif)]
            step = max(1, math.ceil(len(raw) / limit))
            frames = raw[::step][:limit]
            avg = sum(durations) / len(durations)
            fps = max(1, min(30, round(1000 / (avg * step))))
        else:
            frames = [decode_data_url(u) for u in data.get("frames", [])][:limit]
            for f in frames:
                f.load()
    except Exception as e:
        toast(f"Could not read that animation: {e}")
        return
    if not frames:
        toast("No frames received")
        return
    with lock:
        content["animation"] = frames
        state["anim_fps"] = fps
        state["modes"]["animation"] = True
        versions["animation"] += 1
    toast(f"Animation received: {len(frames)} frames at {fps} fps")
    broadcast()


def on_set_anim_fps(sid, data):
    with lock:
        state["anim_fps"] = max(1, min(30, int(data.get("fps", 12))))
        versions["animation"] += 1
    broadcast()


def on_set_drawing(sid, data):
    try:
        pic = decode_data_url(data["data"])
        pic.load()
    except Exception:
        return
    with lock:
        content["drawing"] = pic
        if not state["modes"]["drawing"]:
            state["modes"]["drawing"] = True
            broadcast()
        versions["drawing"] += 1


def on_lyrics(sid, data):
    with lock:
        lyric["line"] = str(data.get("line", ""))[:200]
        lyric["playing"] = bool(data.get("playing"))
        versions["lyrics"] += 1


def on_lyrics_timer(sid, data):
    """actions: start {lines:[{t,line}], offset}, pause, resume, stop, offset {offset}, tap"""
    action = data.get("action")
    now = time.time()
    with lock:
        t = lyric_timer
        if action == "start":
            t["lines"] = sorted(({"t": float(l["t"]), "line": str(l["line"])[:200]}
                                 for l in data.get("lines", [])), key=lambda l: l["t"])
            t["offset"] = float(data.get("offset", 0))
            t["start"], t["paused_at"], t["index"] = now, None, -2
            state["modes"]["lyrics"] = True
        elif action == "pause" and t["start"] and not t["paused_at"]:
            t["paused_at"] = now
        elif action == "resume" and t["paused_at"]:
            t["start"] += now - t["paused_at"]
            t["paused_at"] = None
        elif action == "stop":
            t["start"] = t["paused_at"] = None
            lyric["playing"] = False
            versions["lyrics"] += 1
        elif action == "offset":
            t["offset"] = float(data.get("offset", 0))
        elif action == "tap" and t["start"] and t["lines"]:
            # the first line is being sung right now
            t["offset"] = t["lines"][0]["t"] - (now - t["start"]) - DISPLAY_LAG
    return timer_status()


def timer_status():
    t = lyric_timer
    if not t["start"]:
        return {"running": False, "position": 0, "offset": t["offset"]}
    ref = t["paused_at"] or time.time()
    return {"running": not t["paused_at"], "position": ref - t["start"], "offset": round(t["offset"], 1)}


def update_lyric_timer():
    """Called from the display loop: pick the current line from the board's own clock."""
    t = lyric_timer
    if not t["start"] or t["paused_at"] or not t["lines"]:
        return
    pos = time.time() - t["start"] + t["offset"] + DISPLAY_LAG
    i = -1
    for k, l in enumerate(t["lines"]):
        if l["t"] <= pos:
            i = k
        else:
            break
    if i != t["index"]:
        t["index"] = i
        lyric["line"] = t["lines"][i]["line"] if i >= 0 else "♪"
        lyric["playing"] = True
        versions["lyrics"] += 1
    if pos > t["lines"][-1]["t"] + 8:   # song over
        t["start"] = None
        lyric["playing"] = False
        versions["lyrics"] += 1


def on_audio_levels(sid, data):
    """13 bands 0..8 from the phone page while a song file plays (Web Audio analyser)."""
    try:
        lv = [max(0, min(8, int(v))) for v in list(data.get("levels", []))[:13]]
    except Exception:
        return
    if len(lv) == 13:
        with lock:
            audio["levels"], audio["at"] = lv, time.time()


def led_tick(kind):
    """Pick the LED pattern for what is happening now and tell the sketch when it changes."""
    if not info["leds"]:
        return
    now = time.time()
    with lock:
        st = state["settings"]
        music = state["modes"]["lyrics"] and lyric["playing"]
        fresh = audio["levels"] is not None and now - audio["at"] < 0.6
        if not st["leds"]:
            mode = 0
        elif fresh:
            mode = 3
        elif music or kind == "animation":
            mode = 2
        else:
            mode = 1
        want = (mode, max(0, min(7, int(st["led_brightness"]))))
        levels = audio["levels"] if mode == 3 and audio["at"] != led["levels_at"] else None
        line_changed = music and led["line"] != versions["lyrics"]
        led["line"] = versions["lyrics"]
    try:
        if want != led["sent"]:
            Bridge.call("hc_led_mode", *want)
            led["sent"] = want
        if levels is not None:
            Bridge.call("hc_led_levels", bytes(levels))
            led["levels_at"] = audio["at"]
        if line_changed and mode == 2:
            Bridge.call("hc_led_pulse")     # a flash on every new lyric line
    except Exception as e:
        log("led error:", e)
        led["sent"] = None


def on_notify(sid, data):
    with lock:
        if not state["modes"]["notifications"]:
            toast("Notifications are switched off")
            return
        notification["img"] = notification_image(data.get("title"), data.get("message"))
        notification["until"] = time.time() + max(2, min(60, int(data.get("seconds", 6))))
        notification["id"] += 1
    toast("Notification sent")


def on_find_lyrics(sid, data):
    """Look up timed lyrics on LRCLIB (free community lyrics database)."""
    q = str(data.get("q", "")).strip()
    if not q:
        return {"results": [], "error": "Type a song name first"}
    url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": q})
    req = urllib.request.Request(url, headers={"User-Agent": "HoloCube/1.0 (Arduino UNO Q lyrics display)"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            items = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        log("lyrics search failed:", e)
        return {"results": [], "error": "Lyrics search failed. Is the board online?"}
    results = []
    for it in items:
        if it.get("syncedLyrics"):
            results.append({
                "track": it.get("trackName") or "",
                "artist": it.get("artistName") or "",
                "album": it.get("albumName") or "",
                "duration": it.get("duration") or 0,
                "lrc": it["syncedLyrics"],
            })
        if len(results) >= 8:
            break
    return {"results": results, "error": "" if results else "No timed lyrics found. Try other words."}


ui.on_message("find_lyrics", on_find_lyrics)
ui.on_message("lyrics_timer", on_lyrics_timer)
ui.on_message("get_state", on_get_state)
ui.on_message("set_mode", on_set_mode)
ui.on_message("set_settings", on_set_settings)
ui.on_message("set_text", on_set_text)
ui.on_message("set_image", on_set_image)
ui.on_message("set_animation", on_set_animation)
ui.on_message("set_anim_fps", on_set_anim_fps)
ui.on_message("set_drawing", on_set_drawing)
ui.on_message("lyrics", on_lyrics)
ui.on_message("notify", on_notify)
ui.on_message("audio_levels", on_audio_levels)


# ---------------- Display loop ----------------
shown = {"key": None, "anim_key": None, "brightness": None}
rotation = {"index": 0, "since": time.time()}


def choose():
    """Decide what should be on screen now. Returns (key, kind)."""
    now = time.time()
    s = state
    sv = versions["settings"]
    if s["modes"]["notifications"] and notification["img"] is not None and now < notification["until"]:
        return ("notification", notification["id"], sv), "notification"
    if s["modes"]["lyrics"] and lyric["playing"]:
        return ("lyrics", versions["lyrics"], sv), "lyrics"
    if s["modes"]["text"] and now < typing["focus_until"]:
        return ("text", sv), "text"
    if s["modes"]["shapes"] and now < shape_focus["until"]:
        rotation["since"] = now
        return ("shapes", shape_now(now), s["shapes"]["fps"], sv), "shapes"
    available = [m for m in ROTATING if s["modes"][m] and (
        (m == "text") or (m == "clock") or (m == "shapes") or (m == "image" and content["image"] is not None) or
        (m == "animation" and content["animation"]) or
        (m == "drawing" and content["drawing"] is not None))]
    if not available:
        return ("blank", sv), "blank"
    if now - rotation["since"] >= s["settings"]["rotate_s"] and len(available) > 1:
        rotation["index"] += 1
        rotation["since"] = now
    m = available[rotation["index"] % len(available)]
    if m == "text":   # the text view handles its own changes (see text_tick)
        return ("text", sv), m
    if m == "shapes":
        return ("shapes", shape_now(now), state["shapes"]["fps"], sv), m
    if m == "clock":  # redraw every second (or minute), and when the temperature changes
        st = s["settings"]
        style = clock_style_now(now)
        if st["clock_spin"] in ("ledfan", "holo", "fan", "turntable") and style != "digital":
            # the dial turns: frames are made once a minute and the board plays them
            return ("clockspin", int(now // 60), style, clock_face.weather["at"], sv), "clockspin"
        tick = int(now) if st["clock_seconds"] else int(now // 60)
        return ("clock", tick, style, clock_face.weather["at"], sv), m
    return (m, versions[m], sv), m


SHAPE_FRAMES = 28
shape_focus = {"until": 0.0}


def shape_now(now):
    sh = state["shapes"]
    if sh["cycle"]:
        names = list(shapes.PATTERNS)
        return names[int(now // max(4, sh["cycle_s"])) % len(names)]
    return sh["pattern"] if sh["pattern"] in shapes.PATTERNS else "cube"


def on_set_shapes(sid, data):
    with lock:
        sh = state["shapes"]
        if data.get("pattern") in shapes.PATTERNS:
            sh["pattern"] = data["pattern"]
            sh["cycle"] = False
        if "cycle" in data:
            sh["cycle"] = bool(data["cycle"])
        if "cycle_s" in data:
            sh["cycle_s"] = max(4, min(120, int(data["cycle_s"])))
        if "fps" in data:
            sh["fps"] = max(2, min(30, int(data["fps"])))
        if data.get("show", True):
            state["modes"]["shapes"] = True
            # show it now, not when the rotation gets round to it
            shape_focus["until"] = time.time() + max(10, state["settings"]["rotate_s"])
    broadcast()


def clock_style_now(now):
    """'switch' shows the vintage dial for 10 s, then the digital clock for 5 s."""
    style = state["settings"]["clock_style"]
    if style == "switch":
        return "analog" if now % 15 < 10 else "digital"
    return style if style in ("analog", "combo", "digital") else "analog"


def clock_snapshot():
    st = state["settings"]
    t = clock_face.now_in(st["tz"])
    return clock_face.clock_image(clock_style_now(time.time()), t, SAFE, st["temp_unit"],
                                  st["clock_seconds"], st["clock_24h"])


def weather_worker():
    """Refresh the outside temperature every 15 minutes while the clock is on."""
    tried = None
    while True:
        city = state["settings"]["clock_city"].strip()
        if state["modes"]["clock"] and (time.time() - clock_face.weather["at"] > 900 or tried != city):
            tried = city
            clock_face.update_weather(city, log)
            broadcast()
        time.sleep(5)


def setup():
    for _ in range(30):
        try:
            info["max_frames"] = int(Bridge.call("hc_ping"))
            break
        except Exception as e:
            log("waiting for sketch...", e)
            time.sleep(1)
    log("sketch ready, animation slots:", info["max_frames"])
    try:
        version = int(Bridge.call("hc_version"))
        info["fx"] = version >= 2
        info["leds"] = version >= 3
        if not info["leds"]:
            log("old sketch: no LED matrix (upload the new sketch)")
    except Exception:
        log("old sketch: no lyrics animation (upload the new sketch)")
    # quick speed test, shown in the page's settings
    t0 = time.time()
    for _ in range(5):
        show(text_image("HoloCube"))
    info["live_fps"] = round(5 / (time.time() - t0), 1)
    log(f"live speed: {info['live_fps']} frames per second")
    threading.Thread(target=weather_worker, daemon=True).start()
    log("open the phone page at http://<board-ip>:7000")


def loop():
    with lock:
        update_lyric_timer()
        key, kind = choose()
        b = state["settings"]["brightness"]
        snapshot = None
        text_frames, fx = [], None
        if kind == "text":
            text_frames = text_tick(time.time(), force=key != shown["key"])
        elif key != shown["key"]:
            if kind == "notification":
                snapshot = notification["img"]
            elif kind == "lyrics":
                st = state["settings"]
                mode = FX_MODES.get(st["lyrics_fx"], 1) if info["fx"] else 0
                snapshot, box = lyric_image(lyric["line"] or "♪", mode)
                if mode:
                    l, t, r, bt = box
                    opts = mode | (16 if st["flip_tb"] else 0) | (32 if st["flip_lr"] else 0) | (64 if st["invert"] else 0)
                    fx = (opts, l * 256 + t, (r - 1) * 256 + (bt - 1))
            elif kind == "clock":
                snapshot = clock_snapshot()
            elif kind == "clockspin":
                if shown["anim_key"] != key:
                    st = state["settings"]
                    frames = clock_face.spin_frames(key[2], clock_face.now_in(st["tz"]), st["clock_spin"],
                                                    SPIN_FRAMES, SAFE, st["temp_unit"], st["clock_24h"])
                    snapshot = frames[0]
                fps = max(2, min(30, state["settings"]["spin_fps"]))
            elif kind == "shapes":
                if shown["anim_key"] != key[:2]:
                    frames = shapes.frames(key[1], SHAPE_FRAMES)
                fps = key[2]
            elif kind == "image":
                snapshot = picture_image(content["image"])
            elif kind == "drawing":
                snapshot = picture_image(content["drawing"], style="solid")
            elif kind == "animation":
                frames = [picture_image(f) for f in content["animation"]]
                fps = state["anim_fps"]
            else:
                snapshot = blank()
    try:
        if b != shown["brightness"]:
            Bridge.call("hc_contrast", b)
            shown["brightness"] = b
        if kind == "text":
            for f in text_frames:
                show(f)
            shown["key"] = key
        elif key != shown["key"]:
            if kind == "lyrics" and fx:
                Bridge.call("hc_stop")          # hold the picture while the new words upload
                upload(0, snapshot)
                Bridge.call("hc_fx", 0, *fx)    # the board animates around them
            elif kind == "clockspin":
                if shown["anim_key"] != key:
                    show(snapshot)                  # still dial while the turning frames upload
                    for i, f in enumerate(frames):
                        upload(1 + i, f)
                    shown["anim_key"] = key
                Bridge.call("hc_play", 1, SPIN_FRAMES, fps, 0)
            elif kind == "shapes":
                if shown["anim_key"] != key[:2]:
                    # stop the old pattern first (show the new one's first frame), otherwise the
                    # board keeps playing while its frames are overwritten and both get mixed
                    show(frames[0])
                    for i, f in enumerate(frames):
                        upload(1 + i, f)
                    shown["anim_key"] = key[:2]
                Bridge.call("hc_play", 1, SHAPE_FRAMES, fps, 0)
            elif kind == "animation":
                if shown["anim_key"] != key:
                    show(frames[0])                 # stop what was playing before overwriting it
                    for i, f in enumerate(frames):
                        upload(1 + i, f)
                    shown["anim_key"] = key
                Bridge.call("hc_play", 1, len(frames), fps, 0)
            else:
                show(snapshot)
            shown["key"] = key
    except Exception as e:
        log("display error:", e)
        time.sleep(1)
    led_tick(kind)
    time.sleep(0.05)


ui.on_message("set_shapes", on_set_shapes)
setup()
App.run(user_loop=loop)
