"""Layer 1: silent animated video (no audio, no text).

Three scene types:
  * illustration (default): flat 2D scenes drawn with Pillow - sky, sun/moon,
    clouds, pyramids, palms, river, houses, simple characters.
  * card: kinetic text cards (vf/cards.py) - the vertical-first type.
  * portrait: a real likeness, stylised (vf/portrait.py).

Illustration fields (all optional except duration, which can come from timings.json):
  time:       day | evening | night
  props:      sun moon stars clouds pyramids palms river house
  characters: [{x, action: idle|walk|talk|wave|sit, color, hat: none|turban|cap,
                dir: 1|-1, walk_to}]
  camera:     zoom_in | zoom_out | pan_left | pan_right | none
No text is drawn here on purpose: text belongs to layer 3.

The drawing grid is 100 units tall and as wide as the frame needs, so the same
scene code composes for 16:9 and for 9:16 (vertical Shorts/Reels).
"""
import json
import math
import random
import subprocess

from PIL import Image, ImageDraw

from . import cards, portrait, style as style_mod
from .common import workdir

SKY = {
    "day": ((120, 190, 240), (225, 245, 255)),
    "evening": ((90, 70, 130), (250, 170, 110)),
    "night": ((12, 18, 48), (45, 60, 110)),
}
SAND = {"day": (232, 200, 140), "evening": (200, 150, 105), "night": (70, 70, 90)}
WATER = {"day": (70, 150, 210), "evening": (120, 110, 170), "night": (25, 45, 95)}
SKIN = (222, 170, 125)


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _hex(c, default):
    if not c:
        return default
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


class Canvas:
    """Draws in 'units' where the frame height is 100 units and the width is uw."""

    def __init__(self, w, h, ss):
        self.W, self.H, self.ss = w * ss, h * ss, ss
        self.u = self.H / 100.0
        self.uw = 100.0 * w / h
        self.ps = min(1.0, self.uw / 178.0)      # prop scale for narrow frames
        self.img = Image.new("RGB", (self.W, self.H))
        self.d = ImageDraw.Draw(self.img)

    def p(self, x, y):
        return (x * self.u, y * self.u)

    def line(self, a, b, w, fill):
        self.d.line([self.p(*a), self.p(*b)], fill=fill, width=max(1, int(w * self.u)))
        r = w * self.u / 2
        for q in (a, b):
            x, y = self.p(*q)
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def ell(self, cx, cy, rx, ry, fill):
        x, y = self.p(cx, cy)
        self.d.ellipse([x - rx * self.u, y - ry * self.u, x + rx * self.u, y + ry * self.u], fill=fill)

    def rect(self, x0, y0, x1, y1, fill, r=0):
        a, b = self.p(x0, y0), self.p(x1, y1)
        if r:
            self.d.rounded_rectangle([a, b], radius=r * self.u, fill=fill)
        else:
            self.d.rectangle([a, b], fill=fill)

    def poly(self, pts, fill):
        self.d.polygon([self.p(*q) for q in pts], fill=fill)


def _sky(cv, tm):
    top, bot = SKY[tm]
    for i in range(0, cv.H, 4):
        t = i / cv.H
        cv.d.rectangle([0, i, cv.W, i + 4], fill=_mix(top, bot, t))


def _clouds(cv, t, tm, rnd):
    col = (255, 255, 255) if tm == "day" else ((235, 200, 190) if tm == "evening" else (70, 80, 120))
    span = cv.uw + 40
    for k in range(4):
        x = (rnd.random() * span + t * (2.0 + k * 0.7)) % span - 20
        y = 10 + rnd.random() * 22
        s = 0.8 + rnd.random() * 0.8
        for dx, dy, r in ((0, 0, 6), (6, 1, 7), (13, 0, 5.5), (6, -3, 5)):
            cv.ell(x + dx * s, y + dy * s, r * s, r * 0.75 * s, col)


def _sun_moon(cv, tm, which):
    if which == "sun":
        x, y = (cv.uw * 0.79, 20) if tm == "day" else (cv.uw * 0.70, 50)
        col = (255, 220, 90) if tm == "day" else (255, 150, 80)
        cv.ell(x, y, 11, 11, _mix(col, (255, 255, 255), 0.35))
        cv.ell(x, y, 8, 8, col)
    else:
        x = cv.uw * 0.76
        cv.ell(x, 20, 8, 8, (245, 245, 225))
        cv.ell(x + 4, 18, 7, 7, SKY["night"][0])


def _stars(cv, t, rnd):
    for _ in range(60):
        x, y = rnd.random() * cv.uw, rnd.random() * 50
        tw = 0.5 + 0.5 * math.sin(t * 2 + x)
        r = 0.2 + 0.25 * tw
        cv.ell(x, y, r, r, (255, 255, 230))


def _pyramids(cv, tm):
    ps = cv.ps
    base = 66
    light = _mix(SAND[tm], (255, 255, 255), 0.1)
    dark = _mix(SAND[tm], (0, 0, 0), 0.25)
    c0 = cv.uw * 0.66
    for dx, h, w in ((0, 34, 30), (27, 24, 22), (-23, 17, 15)):
        cx, h, w = c0 + dx * ps, h * ps, w * ps
        cv.poly([(cx - w, base), (cx, base - h), (cx, base)], light)
        cv.poly([(cx, base - h), (cx + w, base), (cx, base)], dark)


def _palm(cv, x, base, h, t, tm, flip=1):
    trunk = (120, 85, 55) if tm != "night" else (50, 40, 40)
    leaf = (50, 140, 70) if tm != "night" else (20, 70, 50)
    sway = math.sin(t * 1.2 + x) * 1.2
    top = (x + 4 * flip + sway, base - h)
    pts = [(x, base), (x + 2.5 * flip, base - h * 0.5), top]
    cv.line(pts[0], pts[1], 1.8, trunk)
    cv.line(pts[1], pts[2], 1.4, trunk)
    for k in range(7):
        a = math.radians(-160 + k * 50) + math.sin(t * 1.5 + k) * 0.06
        L = 11 * max(0.6, min(1.0, h / 30.0))
        tip = (top[0] + math.cos(a) * L, top[1] + math.sin(a) * L * 0.6 + 4)
        mid = (top[0] + math.cos(a) * L * 0.55, top[1] + math.sin(a) * L * 0.55 - 1.5)
        cv.line(top, mid, 1.3, leaf)
        cv.line(mid, tip, 1.0, leaf)


def _river(cv, t, tm):
    cv.rect(0, 60, cv.uw, 72, WATER[tm])
    wl = _mix(WATER[tm], (255, 255, 255), 0.35)
    span = cv.uw + 12
    for row in range(3):
        for k in range(int(cv.uw / 16) + 2):
            x = (k * 16 + t * (6 + row * 2) + row * 5) % span - 6
            y = 62.5 + row * 3.2
            cv.line((x, y), (x + 5, y), 0.35, wl)


def _house(cv, tm):
    wall = _mix((230, 215, 190), (0, 0, 0), 0.35 if tm == "night" else 0.0)
    x0, x1 = cv.uw * 0.055, cv.uw * 0.235
    cv.rect(x0, 52, x1, 76, wall)
    cv.rect(x0, 50, x1, 53, _mix(wall, (0, 0, 0), 0.2))
    cv.rect(x0 + (x1 - x0) * 0.38, 62, x0 + (x1 - x0) * 0.62, 76, (110, 75, 50))
    cv.rect(x0 + (x1 - x0) * 0.12, 57, x0 + (x1 - x0) * 0.28, 62,
            (255, 220, 140) if tm == "night" else (130, 180, 215))


def _draw_char(cv, cx, gy, t, action, mouth, color, hat, d):
    s = 1.0
    swing = math.sin(t * 8) * 0.55 if action == "walk" else 0.0
    bob = abs(math.sin(t * 8)) * 0.8 if action == "walk" else math.sin(t * 2.2) * 0.25
    hip_y = gy - 10 * s - bob
    shirt = color
    dark = _mix(color, (0, 0, 0), 0.35)
    if action == "sit":
        cv.line((cx, gy - 3), (cx + 7 * d, gy - 3), 2.2, dark)
        cv.line((cx + 7 * d, gy - 3), (cx + 7 * d, gy), 2.2, dark)
        hip_y = gy - 3.5
    else:
        for sgn in (-1, 1):
            a = swing * sgn
            foot = (cx + sgn * 1.8 + math.sin(a) * 8, hip_y + math.cos(a) * 10)
            cv.line((cx + sgn * 1.8, hip_y), foot, 2.2, dark)
    cv.rect(cx - 5, hip_y - 13, cx + 5, hip_y + 1, shirt, r=2.5)
    sh = (cx, hip_y - 11)
    for sgn in (-1, 1):
        if action == "wave" and sgn == d:
            a = -2.3 + math.sin(t * 9) * 0.4
        elif action == "walk":
            a = -swing * sgn * 0.9
        elif action == "talk":
            a = sgn * 0.25 + math.sin(t * 3.1 + sgn) * 0.35 * (0.3 + mouth)
        else:
            a = sgn * 0.12
        hand = (sh[0] + sgn * 4.5 + math.sin(a) * 8, sh[1] + math.cos(a) * 8)
        cv.line((sh[0] + sgn * 4.5, sh[1]), hand, 1.9, shirt)
        cv.ell(hand[0], hand[1], 1.3, 1.3, SKIN)
    hy = hip_y - 13 - 5.2
    cv.ell(cx, hy, 5.2, 5.4, SKIN)
    if hat == "turban":
        cv.ell(cx, hy - 3.2, 5.8, 3.4, (245, 245, 240))
        cv.ell(cx + d * 1.5, hy - 4.6, 2.6, 1.8, (225, 225, 220))
    elif hat == "cap":
        cv.ell(cx, hy - 3.6, 5.4, 2.6, dark)
        cv.rect(cx - 1 + (d * 3), hy - 3.2, cx + 6 * d if d > 0 else cx - 7, hy - 2.2, dark)
    cv.ell(cx + d * 1.8, hy - 0.6, 0.55, 0.55, (30, 30, 30))
    cv.ell(cx - d * 1.2 + d * 0.6, hy - 0.6, 0.55, 0.55, (30, 30, 30))
    cv.ell(cx + d * 0.8, hy + 2.6, 1.3, 0.35 + 1.2 * mouth, (140, 40, 50))


def _scene_frame(cv, sc, t, f_global, env, rnd_seed):
    tm = sc.get("time", "day")
    props = sc.get("props", [])
    rnd = random.Random(rnd_seed)
    _sky(cv, tm)
    if "stars" in props or tm == "night":
        _stars(cv, t, random.Random(rnd_seed + 1))
    if "sun" in props:
        _sun_moon(cv, tm, "sun")
    if "moon" in props:
        _sun_moon(cv, tm, "moon")
    if "clouds" in props:
        _clouds(cv, t, tm, rnd)
    if "pyramids" in props:
        _pyramids(cv, tm)
    cv.rect(0, 72, cv.uw, 100, SAND[tm])
    if "river" in props:
        _river(cv, t, tm)
    if "house" in props:
        _house(cv, tm)
    if "palms" in props:
        ps = cv.ps
        _palm(cv, cv.uw - 18 * ps, 80, 30 * ps, t, tm, -1)
        _palm(cv, cv.uw - 28 * ps, 78, 24 * ps, t + 1, tm, 1)
    for ch in sc.get("characters", []):
        x = ch.get("x", 50)
        if x > cv.uw:                       # landscape coordinates on a narrow frame
            x = x * cv.uw / 178.0
        if ch.get("action") == "walk" and "walk_to" in ch:
            k = min(t / max(sc["_dur"], 0.1), 1.0)
            to = ch["walk_to"] * (cv.uw / 178.0 if ch["walk_to"] > cv.uw else 1.0)
            x = x + (to - x) * k
        d = ch.get("dir", 1)
        if ch.get("action") == "walk" and "walk_to" in ch:
            d = 1 if ch["walk_to"] >= ch.get("x", 50) else -1
        m = 0.0
        if ch.get("action") == "talk":
            if env and f_global < len(env):
                m = env[f_global]
            else:
                m = abs(math.sin(t * 9)) * 0.7
        _draw_char(cv, x, 86, t, ch.get("action", "idle"), m,
                   _hex(ch.get("color"), (60, 120, 200)), ch.get("hat", "none"), d)
    return cv.img


def _camera(img, mode, k, W, H):
    z = 1.0
    ox = oy = 0.0
    if mode == "zoom_in":
        z = 1.0 + 0.12 * k
    elif mode == "zoom_out":
        z = 1.12 - 0.12 * k
    elif mode in ("pan_left", "pan_right"):
        z = 1.1
        span = (z - 1.0) * img.width
        ox = (span * k) if mode == "pan_right" else span * (1 - k)
        ox -= span / 2
    cw, chh = img.width / z, img.height / z
    x0 = (img.width - cw) / 2 + ox
    y0 = (img.height - chh) / 2 + oy
    x0 = max(0, min(x0, img.width - cw))
    return img.resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + chh))


def run_layer(script, out_dir, timings=None, envelope=None, fps=24, width=1280,
              height=720, supersample=2, max_seconds=None, base_dir=".", style=None):
    out = workdir(out_dir) / "visual"
    out.mkdir(exist_ok=True)
    st = style or style_mod.resolve(script, fonts_dir="fonts")
    scenes = script["scenes"]
    durs = []
    for i, sc in enumerate(scenes):
        v = sc.get("visual", {})
        if timings:
            dur = timings["scenes"][i]["duration"]
        else:
            dur = v.get("duration", 6.0)
        durs.append(dur)
    env = envelope["values"] if envelope else None

    total_frames = int(sum(durs) * fps)
    if max_seconds:
        total_frames = min(total_frames, int(max_seconds * fps))
    silent = out / "silent.mp4"
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (width, height),
         "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(silent)],
        stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    cv = Canvas(width, height, supersample)
    f = 0
    for i, sc in enumerate(scenes):
        v = dict(sc.get("visual", {}))
        v["_dur"] = durs[i]
        n = int(round(durs[i] * fps))
        kind = sc.get("type") or ("card" if ("headline" in v or "kicker" in v) else "scene")
        for j in range(n):
            if f >= total_frames:
                break
            t = j / fps
            if kind == "card":
                img = cards.render(sc, t, durs[i], width * supersample, height * supersample, st, env, i)
                if supersample != 1:
                    img = img.resize((width, height), Image.LANCZOS)
            elif "portrait" in v:
                img = portrait.render(v, t, durs[i], width, height, base_dir, 1000 + i)
            else:
                img = _scene_frame(cv, v, t, f, env, 1000 + i)
                img = _camera(img, v.get("camera", "none"), j / max(n - 1, 1), width, height)
            ff.stdin.write(img.tobytes())
            f += 1
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the silent video")
    meta = {"frames": f, "fps": fps, "seconds": round(f / fps, 2), "audio": False,
            "width": width, "height": height, "style": {"palette": st["palette"].get("name"),
                                                        "font": st["display_font"]["family"]}}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    return silent
