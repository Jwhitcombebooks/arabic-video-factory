"""Kinetic text cards for layer 1 (the vertical-first scene type).

A card scene draws a headline (and optionally a kicker, a body line, a big
number and a bullet list) over a moving gradient background. Elements slide up
in sequence, the whole card breathes with a slow zoom, and the background
drifts. No images needed, so it works for any topic.

Scene fields (inside "visual"):
  kicker:  small uppercase label
  headline: big text (auto-fitted, max 4 lines)
  body:    one or two supporting lines
  items:   list of short lines with accent bullets
  number:  big translucent numeral behind the text
  align:   "left" (default) | "center"
  motion:  "slide_up" (default) | "pop"
"""
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


@lru_cache(maxsize=512)
def _q(v):
    return max(6, int(round(v / 6.0)) * 6)


@lru_cache(maxsize=256)
def _font_q(path, size, weight):
    return _font(path, size, weight)


def _font(path, size, weight=None):
    f = ImageFont.truetype(path, int(size))
    if weight:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def _wrap(d, text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        trial = (cur + " " + w).strip()
        if not cur or d.textlength(trial, font=f) <= maxw:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _fit(d, text, path, weight, maxw, maxh, start, min_size, max_lines=4):
    size = int(start)
    while size > min_size:
        f = _font_q(path, _q(size), weight)
        lines = _wrap(d, text, f, maxw)
        lh = size * 1.10
        if len(lines) <= max_lines and len(lines) * lh <= maxh and \
                max(d.textlength(l, font=f) for l in lines) <= maxw:
            return f, lines, lh
        size -= 6
    f = _font_q(path, _q(min_size), weight)
    return f, _wrap(d, text, f, maxw), min_size * 1.10


def _spaced(d, text, f, x, y, fill, sp):
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f) + sp
    return x


_bg_cache = {}


def _background(W, H, pal, index, seed):
    key = (W, H, pal["bg1"], pal["bg2"], pal["accent"], index, seed)
    if key in _bg_cache:
        return _bg_cache[key]
    top, bot, acc = _hex(pal["bg1"]), _hex(pal["bg2"]), _hex(pal["accent"])
    shift = 0.10 * (index % 3) / 2.0
    bot = _mix(bot, acc, shift)
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=_mix(top, bot, y / H))

    # soft accent glow, off-centre, changes side per scene
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    cx = W * (0.78 if index % 2 == 0 else 0.22)
    r = int(W * 0.85)
    g.ellipse([cx - r, -r * 0.55, cx + r, r * 0.55], fill=(acc[0], acc[1], acc[2], 46))
    glow = glow.filter(ImageFilter.GaussianBlur(int(W * 0.09)))
    img = Image.alpha_composite(img.convert("RGBA"), glow)

    # faint diagonal texture
    tex = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(tex)
    step = int(W * 0.055)
    for x in range(-H, W, step):
        td.line([(x, 0), (x + H, H)], fill=(255, 255, 255, 7), width=max(1, int(W * 0.0012)))
    img = Image.alpha_composite(img, tex)

    # grain
    noise = Image.effect_noise((W, H), 14).convert("L").point(lambda v: 255 if v > 122 else 0)
    img = Image.composite(Image.alpha_composite(img, Image.new("RGBA", (W, H), (255, 255, 255, 8))),
                          img, noise)

    # bottom scrim so captions stay readable over the card
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    band = int(H * 0.30)
    for i in range(band):
        a = int(120 * (i / band) ** 1.5)
        sd.line([(0, H - band + i), (W, H - band + i)], fill=(0, 0, 0, a))
    img = Image.alpha_composite(img, scrim)
    _bg_cache[key] = img
    return img


def render(sc, t, dur, W, H, st, env=None, index=0):
    v = sc.get("visual", {})
    pal = st["palette"]
    paths = st["font_paths"]
    safe = st["safe"]
    text_col = _hex(pal["text"])
    muted = _hex(pal["muted"])
    accent = _hex(pal["accent"])
    panel = _hex(pal["panel"])

    base = _background(W, H, pal, index, st["seed"]).copy()
    d = ImageDraw.Draw(base)

    k = min(t / max(dur, 0.001), 1.0)
    zoom = 1.0 + 0.045 * k                     # slow push-in
    left = W * safe["left"]
    right = W * safe["right"]
    maxw = right - left
    top = H * safe["top"]
    bot = H * safe["bottom"]
    center = v.get("align") == "center"

    # big translucent numeral behind everything
    # measure the block first so it can be vertically centred in the safe box
    blocks = []
    y = 0
    disp_path = paths[st["display_font"]["file"]] or paths["Anton-Regular.ttf"]
    body_path = paths["Inter[opsz,wght].ttf"] or disp_path
    if v.get("number"):
        ns = _q(H * 0.030 * zoom)
        nf = _font_q(body_path, ns, 800)
        adv = int(ns * 2.9)
        blocks.append(("number", str(v["number"]), nf, adv, adv))
        y += adv
    if v.get("kicker"):
        ks = int(H * 0.0165 * zoom)
        kf = _font_q(body_path, _q(ks), 700)
        adv = int(ks * 2.4)
        blocks.append(("kicker", v["kicker"].upper(), kf, adv, adv))
        y += adv
    if v.get("headline"):
        hf, lines, lh = _fit(d, v["headline"], disp_path, st["display_font"]["weight"],
                             maxw, H * 0.32, H * 0.070 * zoom, int(H * 0.040 * zoom), max_lines=3)
        adv = int(lh * len(lines) + H * 0.030)
        blocks.append(("headline", lines, hf, adv, lh))
        y += adv
    if v.get("body"):
        bs = int(H * 0.029 * zoom)
        bf = _font_q(body_path, _q(bs), 500)
        blines = _wrap(d, v["body"], bf, maxw * 0.95)
        adv = int(bs * 1.40 * len(blines) + H * 0.010)
        blocks.append(("body", blines, bf, adv, bs * 1.34))
        y += adv
    if v.get("items"):
        its = int(H * 0.023 * zoom)
        itf = _font_q(body_path, _q(its), 600)
        for it in v["items"]:
            adv = int(its * 2.1)
            blocks.append(("item", it, itf, adv, adv))
            y += adv

    block_h = y
    cursor = top + max(0.0, (bot - top - block_h) * 0.52)

    motion = v.get("motion", "slide_up")
    step = 0.0
    for kind, payload, f, adv, lh in blocks:
        p = _ease((t - step) / 0.55)
        step += 0.13
        dy = (1 - p) * (H * 0.045 if motion == "slide_up" else 0)
        a = int(255 * p)
        if kind == "number":
            tw = d.textlength(payload, font=f)
            pad = H * 0.016
            bw, bh = tw + pad * 2, adv * 0.62
            d.rounded_rectangle([left, cursor + dy, left + bw, cursor + dy + bh],
                                radius=bh * 0.28, fill=(accent[0], accent[1], accent[2], a))
            d.text((left + pad, cursor + dy + bh * 0.16), payload, font=f,
                   fill=(_hex(pal["bg1"])[0], _hex(pal["bg1"])[1], _hex(pal["bg1"])[2], a))
        elif kind == "kicker":
            wpx = _spaced(d, payload, f, left, cursor + dy, (accent[0], accent[1], accent[2], a), H * 0.004)
            rw = wpx * _ease(t / 0.9)
            d.rectangle([left, cursor + dy + H * 0.030, left + rw, cursor + dy + H * 0.030 + H * 0.0024],
                        fill=(accent[0], accent[1], accent[2], a))
        elif kind == "headline":
            for i, line in enumerate(payload):
                lw = d.textlength(line, font=f)
                x = (W - lw) / 2 if center else left
                d.text((x, cursor + dy + i * lh), line, font=f,
                       fill=(text_col[0], text_col[1], text_col[2], a))
        elif kind == "body":
            is_link = " " not in payload and ("." in payload or "://" in payload)
            bc = accent if is_link else muted
            for i, line in enumerate(payload):
                lw = d.textlength(line, font=f)
                x = (W - lw) / 2 if center else left
                d.text((x, cursor + dy + i * lh), line, font=f,
                       fill=(bc[0], bc[1], bc[2], a))
        elif kind == "item":
            by = cursor + dy + adv * 0.28
            d.rounded_rectangle([left, by - H * 0.004, left + H * 0.008, by + H * 0.004],
                                radius=H * 0.0015, fill=(accent[0], accent[1], accent[2], a))
            d.text((left + H * 0.018, cursor + dy + adv * 0.06), payload, font=f,
                   fill=(text_col[0], text_col[1], text_col[2], a))
        cursor += adv

    return base.convert("RGB")
