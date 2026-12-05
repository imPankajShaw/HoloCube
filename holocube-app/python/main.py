# HoloCube (Linux side of the Arduino UNO Q)
#
# - Serves the phone page (assets/) with the WebUI brick on port 7000.
# - Renders images, animations, text, drawings, lyrics and notifications
#   with Pillow, and sends them to the display engine sketch over the Bridge.
#
# What is shown, in priority order:
#   1. a notification (for a few seconds), if Notifications is on
#   2. the current lyric line, if Lyrics is on and the song is playing
#   3. Image / Animation / Text / Drawing: every one that is on and has
#      content, taking turns every "rotate" seconds

import base64
import io
import json
import urllib.parse
import urllib.request
import math
import os
import threading
import time

from arduino.app_utils import App, Bridge
from arduino.app_bricks.web_ui import WebUI
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageSequence, features

W = H = 128
SAFE = 118            # visible area inside the 25 mm cube (pixels, centred)
PAGE_BYTES = 128
ROTATING = ["image", "animation", "text", "drawing"]

# ---------------- State (changed from the phone page) ----------------
lock = threading.RLock()
state = {
    "modes": {"image": False, "animation": False, "text": True,
              "drawing": False, "lyrics": False, "notifications": True},
    "settings": {"brightness": 255, "flip_tb": True, "flip_lr": False,
                 "invert": False, "style": "solid", "threshold": 0,
                 "rotate_s": 8},
    "text": {"value": "HoloCube", "size": 0},
    "anim_fps": 12,
}
content = {"image": None, "animation": [], "drawing": None}
versions = {k: 0 for k in ROTATING + ["lyrics", "settings"]}
lyric = {"line": "", "playing": False}
# "Other app" mode: the board keeps time itself, so the phone page can sit in the
# background while the song plays in Spotify / YouTube Music.
lyric_timer = {"lines": [], "start": None, "paused_at": None, "offset": 0.0, "index": -2}
DISPLAY_LAG = 0.25
notification = {"img": None, "until": 0.0, "id": 0}
info = {"max_frames": 30, "live_fps": None}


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


def font(size, script=None):
    key = (size, script)
    if key not in _font_cache:
        f = None
        if script:
            try:
                engine = ImageFont.Layout.RAQM if HAS_RAQM else ImageFont.Layout.BASIC
                f = ImageFont.truetype(os.path.join(FONT_DIR, script), size, layout_engine=engine)
            except OSError as e:
                log("font missing:", script, e)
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


def blank():
    return Image.new("1", (W, H), 0)


def wrap_lines(draw, text, f, width):
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(), ""
        for w in words:
            test = (cur + " " + w).strip()
            if draw.textlength(test, font=f) <= width or not cur:
                cur = test
            else:
                lines.append(cur)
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
        widest = max(d.textlength(l, font=f) for l in lines)
        if (total <= bh and widest <= bw) or s == sizes[-1]:
            break
    y = y0 + (bh - total) / 2
    for l in lines:
        wl = d.textlength(l, font=f)
        d.text((x0 + (bw - wl) / 2, y), l, font=f, fill=1)
        y += lh


def text_image(text, size=0):
    img = blank()
    m = (W - SAFE) // 2 + 2
    draw_text_box(ImageDraw.Draw(img), text, (m, m, W - m, H - m), size)
    return img


def notification_image(title, message):
    img = blank()
    d = ImageDraw.Draw(img)
    m = (W - SAFE) // 2 + 1
    d.rounded_rectangle((m, m, W - m - 1, H - m - 1), radius=8, outline=1, width=2)
    title = (title or "Notification").strip()
    tf = font(15, script_font_file(title))
    while d.textlength(title, font=tf) > SAFE - 14 and len(title) > 1:
        title = title[:-1]
    d.rectangle((m, m, W - m - 1, m + 22), fill=1)
    d.text(((W - d.textlength(title, font=tf)) / 2, m + 3), title, font=tf, fill=0)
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
            "max_frames": info["max_frames"],
            "live_fps": info["live_fps"],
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
    with lock:
        state["text"]["value"] = str(data.get("text", ""))[:300]
        state["text"]["size"] = int(data.get("size", 0) or 0)
        state["modes"]["text"] = True
        versions["text"] += 1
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
    available = [m for m in ROTATING if s["modes"][m] and (
        (m == "text") or (m == "image" and content["image"] is not None) or
        (m == "animation" and content["animation"]) or
        (m == "drawing" and content["drawing"] is not None))]
    if not available:
        return ("blank", sv), "blank"
    if now - rotation["since"] >= s["settings"]["rotate_s"] and len(available) > 1:
        rotation["index"] += 1
        rotation["since"] = now
    m = available[rotation["index"] % len(available)]
    return (m, versions[m], sv), m


def setup():
    for _ in range(30):
        try:
            info["max_frames"] = int(Bridge.call("hc_ping"))
            break
        except Exception as e:
            log("waiting for sketch...", e)
            time.sleep(1)
    log("sketch ready, animation slots:", info["max_frames"])
    # quick speed test, shown in the page's settings
    t0 = time.time()
    for _ in range(5):
        show(text_image("HoloCube"))
    info["live_fps"] = round(5 / (time.time() - t0), 1)
    log(f"live speed: {info['live_fps']} frames per second")
    log("open the phone page at http://<board-ip>:7000")


def loop():
    with lock:
        update_lyric_timer()
        key, kind = choose()
        b = state["settings"]["brightness"]
        snapshot = None
        if key != shown["key"]:
            if kind == "notification":
                snapshot = notification["img"]
            elif kind == "lyrics":
                snapshot = text_image(lyric["line"] or "♪")
            elif kind == "text":
                snapshot = text_image(state["text"]["value"], state["text"]["size"])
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
        if key != shown["key"]:
            if kind == "animation":
                if shown["anim_key"] != key:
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
    time.sleep(0.05)


setup()
App.run(user_loop=loop)
