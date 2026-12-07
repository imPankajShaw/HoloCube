# HoloCube clock: a vintage analog dial, digital time, date and the outside temperature.
#
# Everything is drawn 4x bigger in greyscale, then scaled down to 128 x 128 and cut to
# black and white, so circles and hands come out smooth on the OLED.

import json
import math
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw, ImageFont

W = H = 128
S = 4                      # supersampling
SERIF = ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"]
SANS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
_fonts = {}


def _font(size, serif=False):
    key = (size, serif)
    if key not in _fonts:
        f = None
        for p in (SERIF + SANS) if serif else SANS:
            try:
                f = ImageFont.truetype(p, size)
                break
            except OSError:
                pass
        if f is None:
            try:
                f = ImageFont.load_default(size=size)
            except TypeError:
                f = ImageFont.load_default()
        _fonts[key] = f
    return _fonts[key]


def _finish(big, cut=110):
    small = big.resize((W, H), Image.LANCZOS)
    return small.point(lambda v: 255 if v >= cut else 0).convert("1")


def _centered(d, xy, text, f, fill=255):
    x, y = xy
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    d.text((x - (l + r) / 2, y - (t + b) / 2), text, font=f, fill=fill)


# ---------------- Weather (Open-Meteo, free, no key) ----------------
weather = {"temp": None, "code": None, "place": "", "lat": None, "lon": None,
           "tz": None, "offset": None, "at": 0.0, "query": None, "error": None}
_wlock = threading.Lock()


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "HoloCube/1.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def _locate(city):
    """City name -> (lat, lon, name, tz). Empty: rough location from the internet address."""
    if city:
        q = urllib.parse.urlencode({"name": city, "count": 1, "format": "json"})
        res = (_get_json("https://geocoding-api.open-meteo.com/v1/search?" + q).get("results") or [])
        if not res:
            raise ValueError(f"place not found: {city}")
        r = res[0]
        return r["latitude"], r["longitude"], r.get("name", city), r.get("timezone")
    r = _get_json("http://ip-api.com/json/?fields=status,lat,lon,city,timezone")
    if r.get("status") != "success":
        raise ValueError("could not find the location")
    return r["lat"], r["lon"], r.get("city", ""), r.get("timezone")


def update_weather(city, log=print):
    """Fetch the outside temperature (call from a background thread)."""
    try:
        if weather["query"] != city or weather["lat"] is None:
            lat, lon, place, tz = _locate(city)
            with _wlock:
                weather.update(lat=lat, lon=lon, place=place, tz=tz, query=city)
        q = urllib.parse.urlencode({"latitude": weather["lat"], "longitude": weather["lon"],
                                    "current": "temperature_2m,weather_code", "timezone": "auto"})
        r = _get_json("https://api.open-meteo.com/v1/forecast?" + q)
        cur = r.get("current", {})
        with _wlock:
            weather.update(temp=cur.get("temperature_2m"), code=cur.get("weather_code"),
                           offset=r.get("utc_offset_seconds"), at=time.time(), error=None)
            if not weather["tz"]:
                weather["tz"] = r.get("timezone")
        log(f"weather: {weather['place']} {weather['temp']} °C")
    except Exception as e:
        with _wlock:
            weather["error"] = str(e)
            weather["at"] = time.time() - 600   # try again in about 5 minutes
        log("weather error:", e)


def now_in(tz_name):
    """Local time for the phone's / the location's time zone."""
    for name in (tz_name, weather["tz"]):
        if name:
            try:
                from zoneinfo import ZoneInfo
                return datetime.now(ZoneInfo(name))
            except Exception:
                pass
    if weather["offset"] is not None:
        return datetime.now(timezone(timedelta(seconds=weather["offset"])))
    return datetime.now()


def temp_text(unit="c"):
    t = weather["temp"]
    if t is None:
        return ""
    if unit == "f":
        return f"{round(t * 9 / 5 + 32)}°F"
    return f"{round(t)}°C"


# ---------------- Drawing ----------------
ROMAN = {12: "XII", 3: "III", 6: "VI", 9: "IX"}


def _pt(cx, cy, r, ang):
    """ang in degrees, 0 = 12 o'clock, clockwise."""
    a = math.radians(ang)
    return cx + r * math.sin(a), cy - r * math.cos(a)


def _breguet_hand(d, cx, cy, ang, length, width, ring_at, ring_r, tail=0):
    """A slim tapered hand with a hollow 'moon' ring near the tip, like old pocket watches."""
    a = math.radians(ang)
    ux, uy = math.sin(a), -math.cos(a)        # along the hand
    px, py = -uy, ux                          # across
    base = (cx - ux * tail, cy - uy * tail)
    tip = (cx + ux * length, cy + uy * length)
    ring = (cx + ux * ring_at, cy + uy * ring_at)
    d.polygon([(base[0] + px * width, base[1] + py * width),
               (ring[0] + px * width * 0.55, ring[1] + py * width * 0.55),
               (ring[0] - px * width * 0.55, ring[1] - py * width * 0.55),
               (base[0] - px * width, base[1] - py * width)], fill=255)
    d.ellipse((ring[0] - ring_r, ring[1] - ring_r, ring[0] + ring_r, ring[1] + ring_r),
              outline=255, width=max(S * 2, int(width * 0.9)))
    start = (ring[0] + ux * ring_r * 0.8, ring[1] + uy * ring_r * 0.8)
    d.polygon([(start[0] + px * width * 0.55, start[1] + py * width * 0.55), tip,
               (start[0] - px * width * 0.55, start[1] - py * width * 0.55)], fill=255)


def draw_dial(d, cx, cy, R, t, seconds=True, inner_text=None, date_box=None):
    """Vintage dial in a canvas that is S times bigger. R = outer radius (big pixels)."""
    w = S
    # bezel: thick outer ring, thin inner ring
    d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=255, width=int(2.2 * w))
    # minute track: a thin ring with a tick for every minute
    ro = R - 4.2 * w
    ri = ro - 3.0 * w
    d.ellipse((cx - ri, cy - ri, cx + ri, cy + ri), outline=255, width=int(0.8 * w))
    for m in range(60):
        if m % 5:
            d.line([_pt(cx, cy, ri, m * 6), _pt(cx, cy, ro, m * 6)], fill=255, width=int(0.8 * w))
    # hour markers: Roman numerals at 12/3/6/9, small diamonds between
    f = _font(int(R * 0.27), serif=True)
    rn = ri - 0.21 * R
    for h in range(1, 13):
        ang = h * 30
        if h in ROMAN:
            x, y = _pt(cx, cy, rn, ang)
            if h == 12 or h == 6:
                _centered(d, (x, y), ROMAN[h], f)
            else:
                _centered(d, (x, y), ROMAN[h], f)
        else:
            x, y = _pt(cx, cy, ri - 0.08 * R, ang)
            s = 0.045 * R
            a = math.radians(ang)
            ux, uy = math.sin(a), -math.cos(a)
            d.polygon([(x + ux * s * 1.8, y + uy * s * 1.8), (x - uy * s, y + ux * s),
                       (x - ux * s * 1.8, y - uy * s * 1.8), (x + uy * s, y - ux * s)], fill=255)
    # temperature under XII, date window above VI
    if inner_text:
        _centered(d, (cx, cy - R * 0.34), inner_text, _font(int(R * 0.19), serif=True))
    if date_box:
        df = _font(int(R * 0.21))
        x, y = cx, cy + R * 0.36
        l, tt, r, b = d.textbbox((0, 0), date_box, font=df)
        pw, ph = (r - l) / 2 + 1.6 * w, (b - tt) / 2 + 1.4 * w
        d.rectangle((x - pw, y - ph, x + pw, y + ph), outline=255, width=int(0.8 * w))
        _centered(d, (x, y), date_box, df)
    # hands
    hr = (t.hour % 12 + t.minute / 60) * 30
    mn = (t.minute + t.second / 60) * 6
    _breguet_hand(d, cx, cy, hr, R * 0.52, 2.4 * w, R * 0.33, R * 0.1, tail=R * 0.06)
    _breguet_hand(d, cx, cy, mn, R * 0.76, 1.8 * w, R * 0.55, R * 0.085, tail=R * 0.08)
    if seconds:
        sa = t.second * 6
        d.line([_pt(cx, cy, -R * 0.2, sa), _pt(cx, cy, R * 0.8, sa)], fill=255, width=int(0.7 * w))
        x, y = _pt(cx, cy, -R * 0.14, sa)
        cr = 0.045 * R
        d.ellipse((x - cr, y - cr, x + cr, y + cr), fill=255)
    cr = 0.06 * R
    d.ellipse((cx - cr, cy - cr, cx + cr, cy + cr), fill=255)
    cr2 = 0.025 * R
    d.ellipse((cx - cr2, cy - cr2, cx + cr2, cy + cr2), fill=0)


def _weather_icon(d, x, y, s, code):
    """Tiny weather symbol centred at x, y, size s (big pixels)."""
    if code is None:
        return
    lw = max(3, int(s * 0.12))
    def cloud(cx, cy, k):
        for dx, dy, r in ((-0.25, 0.1, 0.25), (0.05, -0.08, 0.32), (0.32, 0.1, 0.22)):
            d.ellipse((cx + (dx - r) * k, cy + (dy - r) * k, cx + (dx + r) * k, cy + (dy + r) * k), fill=255)
        d.rectangle((cx - 0.25 * k, cy + 0.05 * k, cx + 0.32 * k, cy + 0.32 * k), fill=255)
    if code <= 1:                                     # clear
        r = s * 0.24
        d.ellipse((x - r, y - r, x + r, y + r), fill=255)
        for k in range(8):
            a = math.radians(k * 45)
            d.line([(x + math.cos(a) * s * 0.34, y + math.sin(a) * s * 0.34),
                    (x + math.cos(a) * s * 0.48, y + math.sin(a) * s * 0.48)], fill=255, width=lw)
    elif code <= 3 or code in (45, 48):               # cloudy / fog
        if code == 2:
            r = s * 0.2
            d.ellipse((x - 0.05 * s - r, y - 0.2 * s - r, x - 0.05 * s + r, y - 0.2 * s + r), outline=255, width=lw)
        cloud(x, y + 0.05 * s, s)
    else:                                             # rain / snow / storm
        cloud(x, y - 0.12 * s, s)
        for k in (-0.25, 0.0, 0.25):
            if 71 <= code <= 77 or code in (85, 86):
                r = s * 0.05
                d.ellipse((x + k * s - r, y + 0.36 * s - r, x + k * s + r, y + 0.36 * s + r), fill=255)
            else:
                d.line([(x + k * s, y + 0.27 * s), (x + (k - 0.08) * s, y + 0.45 * s)], fill=255, width=lw)


def clock_image(style, t, safe=118, unit="c", seconds=True, h24=True, big_only=False):
    """style: analog (dial with date window and temperature), combo (dial + digital line),
    digital (big time, date, temperature)."""
    big = Image.new("L", (W * S, H * S), 0)
    d = ImageDraw.Draw(big)
    c = W * S / 2
    m = (W - safe) / 2 * S
    temp = temp_text(unit)
    hh = t.strftime("%H:%M") if h24 else t.strftime("%I:%M").lstrip("0")
    if style == "digital":
        f = _font(int(36 * S))
        _centered(d, (c, m + 30 * S), hh, f)
        if seconds:
            frac = t.second / 59
            x0, x1, y = m + 10 * S, W * S - m - 10 * S, m + 55 * S
            d.line([(x0, y), (x1, y)], fill=255, width=S)
            d.ellipse((x0 + (x1 - x0) * frac - 2.5 * S, y - 2.5 * S, x0 + (x1 - x0) * frac + 2.5 * S, y + 2.5 * S), fill=255)
        _centered(d, (c, m + 72 * S), t.strftime("%a %d %b").replace(" 0", " "), _font(int(15 * S), serif=True))
        if temp:
            tf = _font(int(19 * S))
            l, tt, r, b = d.textbbox((0, 0), temp, font=tf)
            tw = r - l
            icon = 20 * S if weather["code"] is not None else 0
            x = c - (tw + icon) / 2
            _weather_icon(d, x + icon / 2 - 1 * S, m + 98 * S, 17 * S, weather["code"])
            _centered(d, (x + icon + tw / 2, m + 98 * S), temp, tf)
        return _finish(big)
    if style == "combo":
        R = (safe - 30) / 2 * S
        cy = m + R + 1 * S
        draw_dial(d, c, cy, R, t, seconds)
        line = hh + ("   " + temp if temp else "")
        _centered(d, (c, H * S - m - 13 * S), line, _font(int(13 * S)))
        _centered(d, (c, H * S - m - 2.5 * S), t.strftime("%a %d %b").replace(" 0", " "), _font(int(9 * S), serif=True))
        return big if big_only else _finish(big)
    R = safe / 2 * S - 1 * S
    draw_dial(d, c, c, R, t, seconds, inner_text=temp or None, date_box=str(t.day))
    return big if big_only else _finish(big)


def spin_frames(style, t, spin, count=24, safe=118, unit="c", h24=True):
    """One full turn of the dial as `count` frames.
    fan: the whole face turns round like fan blades. turntable: it turns round its upright axis
    like a 3D object on a turntable (the back half is the face seen from behind)."""
    big = clock_image(style, t, safe, unit, seconds=False, h24=h24, big_only=True)
    frames = []
    if style == "combo":   # only the dial part turns, the digital line stays put
        R = (safe - 30) / 2 * S
        m = (W - safe) / 2 * S
        cy = m + R + 1 * S
        box = (int(W * S / 2 - R - S), int(cy - R - S), int(W * S / 2 + R + S), int(cy + R + S))
    else:
        box = (0, 0, W * S, H * S)
    part = big.crop(box)
    if spin == "holo":
        return _holo_frames(big, box, count)
    if spin == "ledfan":
        return ledfan_frames(t, safe, count)
    for i in range(count):
        ang = 360 * i / count
        img = big.copy()
        if spin == "turntable":
            k = math.cos(math.radians(ang))
            wdt = max(1, int(part.width * abs(k)))
            p = part.resize((wdt, part.height), Image.BILINEAR)
            if k < 0:
                p = p.transpose(Image.FLIP_LEFT_RIGHT)
            img.paste(0, box)
            img.paste(p, (box[0] + (part.width - wdt) // 2, box[1]))
        else:
            img.paste(0, box)
            img.paste(part.rotate(-ang, resample=Image.BICUBIC), box[:2])
        frames.append(_finish(img))
    return frames


def _holo_frames(big, box, count, blades=3):
    """Look of a 3D hologram LED fan: the picture stands still, but it is made of
    concentric rings of light (each LED on a blade draws one circle), with the
    blades themselves sweeping round as dotted LED strips and a hub in the middle."""
    from PIL import ImageChops
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    R = (box[2] - box[0]) / 2
    # ring mask: a 1 px dark gap every 5 px (in final pixels), like the gaps between LEDs
    rings = Image.new("L", big.size, 0)
    rd = ImageDraw.Draw(rings)
    step, gap = 5 * S, 1.0 * S
    rd.ellipse((cx - R, cy - R, cx + R, cy + R), fill=255)
    r = R - step + gap
    while r > 0:
        rd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=0)
        r -= gap
        if r <= 0:
            break
        rd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
        r -= step - gap
    rd.rectangle((0, 0, big.width, box[1]), fill=255)            # outside the fan (combo text) untouched
    rd.rectangle((0, box[3], big.width, big.height), fill=255)
    base = ImageChops.multiply(big, rings)
    frames = []
    hub = 0.09 * R
    for i in range(count):
        img = base.copy()
        d = ImageDraw.Draw(img)
        d.ellipse((cx - hub * 1.6, cy - hub * 1.6, cx + hub * 1.6, cy + hub * 1.6), fill=0)
        for b in range(blades):
            ang = (360 / blades) * b + (360 / blades) * i / count
            a = math.radians(ang)
            ux, uy = math.sin(a), -math.cos(a)
            px, py = -uy, ux
            # dark slot either side of the blade, then a dotted LED strip
            for k in (-1.6, 1.6):
                d.line([(cx + px * k * S + ux * hub, cy + py * k * S + uy * hub),
                        (cx + px * k * S + ux * R, cy + py * k * S + uy * R)], fill=0, width=int(1.2 * S))
            dist = hub * 1.6
            while dist < R - 1 * S:
                x, y = cx + ux * dist, cy + uy * dist
                d.ellipse((x - 0.9 * S, y - 0.9 * S, x + 0.9 * S, y + 0.9 * S), fill=255)
                dist += 3 * S
        d.ellipse((cx - hub, cy - hub, cx + hub, cy + hub), outline=255, width=int(1.2 * S))
        frames.append(_finish(img))
    return frames



# 5 x 7 dot-matrix digits, like the LEDs of a clock fan
DOT_DIGITS = {
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    "6": [".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."],
}


def _dot(d, x, y, r):
    d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=255)


def ledfan_frames(t, safe=118, count=24):
    """Look of a USB LED clock fan: everything is made of separate LED dots, a dotted
    rim, dot-matrix 12 / 3 / 6 / 9, hands as rows of dots and a round hub. A short gap
    runs round the rim like the blade sweeping past, while the time stands still."""
    cx = cy = W / 2
    R = safe / 2 - 2
    rim_n = 60
    pitch = 2.6                        # dot spacing in the digits
    frames = []
    for i in range(count):
        big = Image.new("L", (W * S, H * S), 0)
        d = ImageDraw.Draw(big)
        gap = int(rim_n * i / count)
        for k in range(rim_n):
            if (k - gap) % rim_n < 3:
                continue               # the sweeping gap
            x, y = _pt(cx, cy, R, k * 6)
            _dot(d, x, y, 1.25 if k % 5 == 0 else 0.95)
        for h, txt in ((12, "12"), (3, "3"), (6, "6"), (9, "9")):
            nx, ny = _pt(cx, cy, R * 0.70, h * 30)
            wdt = (len(txt) * 6 - 1) * pitch
            x0, y0 = nx - wdt / 2 + pitch / 2, ny - 3 * pitch
            for j, ch in enumerate(txt):
                for row, line in enumerate(DOT_DIGITS[ch]):
                    for col, on in enumerate(line):
                        if on == "#":
                            _dot(d, x0 + (j * 6 + col) * pitch, y0 + row * pitch, 0.95)
        hub = R * 0.17
        hr = (t.hour % 12 + t.minute / 60) * 30
        mn = t.minute * 6
        for ang, length, step, rad in ((hr, R * 0.52, 4.2, 1.45), (mn, R * 0.8, 3.8, 1.1)):
            dist = hub + 3
            while dist <= length:
                x, y = _pt(cx, cy, dist, ang)
                _dot(d, x, y, rad)
                dist += step
        d.ellipse(((cx - hub) * S, (cy - hub) * S, (cx + hub) * S, (cy + hub) * S), fill=255)
        d.ellipse(((cx - 1.6) * S, (cy - 1.6) * S, (cx + 1.6) * S, (cy + 1.6) * S), fill=0)
        frames.append(_finish(big, cut=100))
    return frames
