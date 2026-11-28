"""Portrait scenes for layer 1: start from a real historical likeness, stylised.

Scene visual fields:
  portrait: {
    "file":    path to an image you have the right to use (see vf/portraits.py to fetch from Wikimedia Commons),
    "crop":    [x0, y0, x1, y1] in pixels (optional),
    "style":   "ink" (sepia ink wash, default) | "color",
    "credit":  {"source_url", "license", "author", "likeness": "contemporary" | "later_artwork" | "imagined"}
  }
  If "file" is missing, a plain silhouette is drawn (use for figures with no known likeness).
No text is drawn here (text belongs to layer 3).
"""
import math
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

_cache = {}


def _stylise(img, style):
    g = ImageOps.autocontrast(img.convert("L"), cutoff=1)
    if style == "color":
        base = ImageOps.autocontrast(img.convert("RGB"), cutoff=1)
        base = base.filter(ImageFilter.MedianFilter(3))
        return ImageOps.posterize(base, 5)
    g = g.filter(ImageFilter.MedianFilter(3))
    g = ImageOps.posterize(g, 5)
    return ImageOps.colorize(g, black=(28, 16, 8), white=(244, 228, 190), mid=(150, 105, 62))


def _load(p, base_dir):
    key = (p.get("file"), tuple(p.get("crop") or ()), p.get("style", "ink"))
    if key in _cache:
        return _cache[key]
    f = Path(p["file"])
    if not f.is_absolute():
        f = Path(base_dir) / f
    im = Image.open(f).convert("RGB")
    if p.get("crop"):
        im = im.crop(tuple(p["crop"]))
    # upscale small sources smoothly before stylising so the result is not blocky
    s = max(1.0, 900.0 / im.height)
    if s > 1:
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    st = _stylise(im, p.get("style", "ink"))
    _cache[key] = st
    return st


def _silhouette(h):
    w = int(h * 0.8)
    im = Image.new("RGB", (w, h), (60, 40, 28))
    d = ImageDraw.Draw(im)
    cx = w // 2
    d.ellipse([cx - w * .17, h * .18, cx + w * .17, h * .52], fill=(22, 14, 10))
    d.rounded_rectangle([cx - w * .45, h * .56, cx + w * .45, h * 1.2], radius=int(w * .25), fill=(22, 14, 10))
    d.rectangle([cx - w * .06, h * .48, cx + w * .06, h * .6], fill=(22, 14, 10))
    return im.filter(ImageFilter.GaussianBlur(h * .004))


def _bg(W, H, t):
    top, bot = (46, 30, 20), (20, 12, 8)
    col = Image.linear_gradient("L").resize((W, H))
    return ImageOps.colorize(col, black=top, white=bot)


def render(v, t, dur, W, H, base_dir, seed=1):
    p = v["portrait"]
    k = t / max(dur, 0.1)
    if p.get("file"):
        art = _load(p, base_dir)
    else:
        key = ("sil", H)
        if key not in _cache:
            _cache[key] = _silhouette(900)
        art = _cache[key]
    frame = _bg(W, H, t)
    # soft blurred backdrop from the portrait itself, drifting slowly (parallax layer)
    if ("bg", id(art), W, H) not in _cache:
        b = ImageOps.fit(art, (W, H), Image.LANCZOS)
        b = b.filter(ImageFilter.GaussianBlur(H * .03))
        b = ImageChops.multiply(b, Image.new("RGB", (W, H), (110, 90, 80)))
        _cache[("bg", id(art), W, H)] = b.resize((int(W * 1.2), int(H * 1.2)), Image.BILINEAR)
    bg = _cache[("bg", id(art), W, H)]
    ox = int((bg.width - W) * (0.5 + 0.5 * math.sin(k * 1.2)))
    frame = bg.crop((ox, int((bg.height - H) / 2), ox + W, int((bg.height - H) / 2) + H))
    # main portrait: Ken Burns zoom and slow drift, soft oval window
    ph = int(H * 0.86)
    pw = int(ph * art.width / art.height)
    pw = min(pw, int(W * 0.8)) if W < H else pw
    zoom = 1.0 + 0.10 * k if v.get("camera", "zoom_in") == "zoom_in" else 1.10 - 0.10 * k
    zoom *= 1.0 + 0.004 * math.sin(t * 2.2)  # gentle breathing
    z = art.resize((int(pw * zoom), int(ph * zoom)), Image.LANCZOS)
    cx, cy = (z.width - pw) // 2, int((z.height - ph) * (0.2 + 0.2 * k))
    z = z.crop((cx, cy, cx + pw, cy + ph))
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).ellipse([pw * .04, ph * .03, pw * .96, ph * .97], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(ph * .012))
    px, py = (W - pw) // 2, (H - ph) // 2
    frame.paste(z, (px, py), mask)
    d = ImageDraw.Draw(frame)
    d.ellipse([px + pw * .04, py + ph * .03, px + pw * .96, py + ph * .97], outline=(200, 160, 90),
              width=max(2, int(H * .004)))
    # dust motes
    r = random.Random(seed)
    for _ in range(40):
        x0, y0, sp = r.random() * W, r.random() * H, 0.02 + r.random() * 0.05
        x = (x0 + t * sp * W * 0.3) % W
        y = (y0 - t * sp * H) % H
        rad = 1 + r.random() * 2
        d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=(240, 220, 170))
    # vignette
    if ("vig", W, H) not in _cache:
        v_ = Image.radial_gradient("L").resize((W, H))
        _cache[("vig", W, H)] = ImageOps.invert(v_).point(lambda a: int(a * 0.55))
    frame = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), frame, _cache[("vig", W, H)])
    # fade in at the start of the scene
    if t < 0.6:
        frame = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), frame, t / 0.6)
    return frame


def credits(script):
    """Lines to add to the video description: where each portrait came from."""
    lines, seen = [], set()
    for sc in script.get("scenes", []):
        p = sc.get("visual", {}).get("portrait")
        if not p:
            continue
        c = p.get("credit")
        if not c:
            continue
        key = (p.get("file"), c.get("source_url"))
        if key in seen:
            continue
        seen.add(key)
        lk = c.get("likeness", "imagined")
        note = {"contemporary": "صورة/رسم من عصره",
                "later_artwork": "رسم لاحق، تقريبي",
                "imagined": "لا توجد صورة معروفة، الرسم تخيلي"}.get(lk, lk)
        lines.append("%s | %s | %s | %s" % (note, c.get("license", "?"), c.get("author", "?"), c.get("source_url", "")))
    return lines
