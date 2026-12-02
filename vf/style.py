"""Look and layout of a video: format, safe areas, palettes, fonts.

One place decides the frame size, where text may go (safe areas), the colours
and the fonts. A "seed" picks a palette + display font, so two videos from the
same factory do not look the same.
"""
from pathlib import Path

FORMATS = {
    "vertical":   {"width": 1080, "height": 1920, "fps": 30},   # Shorts / Reels
    "horizontal": {"width": 1280, "height": 720,  "fps": 24},   # YouTube / Facebook landscape
}

# Fractions of the frame. Text stays inside this box: on Shorts/Reels the top
# and bottom of the screen are covered by the app's own UI.
SAFE = {
    "vertical":   {"top": 0.115, "bottom": 0.780, "left": 0.075, "right": 0.925},
    "horizontal": {"top": 0.070, "bottom": 0.880, "left": 0.055, "right": 0.945},
}

# Captions sit above the app UI on vertical (about 70-78% down the frame).
CAPTIONS = {
    "vertical":   {"size": 0.0455, "margin": 0.200, "max_words": 4, "outline": 0.0038},
    "horizontal": {"size": 0.082,  "margin": 0.055, "max_words": 6, "outline": 0.0025},
}

PALETTES = [
    {"name": "espresso", "bg1": "#171210", "bg2": "#2A1D16", "panel": "#F5EFE6",
     "text": "#F7F1E8", "muted": "#C9BBA9", "accent": "#E0913F", "accent2": "#F2C078"},
    {"name": "midnight", "bg1": "#0B1220", "bg2": "#16233C", "panel": "#EFF3FA",
     "text": "#F4F7FC", "muted": "#A9B6CC", "accent": "#E3B25E", "accent2": "#F6D79A"},
    {"name": "bone", "bg1": "#F4EDE2", "bg2": "#E4D6C3", "panel": "#1B1512",
     "text": "#1B1512", "muted": "#6B5B4C", "accent": "#B4472B", "accent2": "#D9704F"},
    {"name": "ink", "bg1": "#101013", "bg2": "#1E1C22", "panel": "#F2F2F5",
     "text": "#F5F5F7", "muted": "#B4B2BC", "accent": "#E4573D", "accent2": "#FF8A6E"},
    {"name": "sand", "bg1": "#EFE2CD", "bg2": "#D9C3A4", "panel": "#241B13",
     "text": "#241B13", "muted": "#6E5B45", "accent": "#8A5A2B", "accent2": "#B37A43"},
]

DISPLAY_FONTS = [
    {"file": "Anton-Regular.ttf", "family": "Anton", "weight": None},
    {"file": "BebasNeue-Regular.ttf", "family": "Bebas Neue", "weight": None},
    {"file": "Oswald[wght].ttf", "family": "Oswald", "weight": 700},
    {"file": "Montserrat[wght].ttf", "family": "Montserrat", "weight": 800},
]
BODY_FONT = {"file": "Inter[opsz,wght].ttf", "family": "Inter", "weight": 600}
ARABIC_FONT = {"file": "NotoNaskhArabic-Regular.ttf", "family": "Noto Naskh Arabic", "weight": None}


def _font_paths(fonts_dir):
    d = Path(fonts_dir)
    out = {}
    for f in DISPLAY_FONTS + [BODY_FONT, ARABIC_FONT]:
        p = d / f["file"]
        out[f["file"]] = str(p) if p.exists() else None
    return out


def resolve(script, fmt=None, seed=None, fonts_dir="fonts"):
    """Return the full look for this video: size, fps, safe area, palette, fonts."""
    fmt = fmt or script.get("format") or "horizontal"
    if fmt not in FORMATS:
        raise SystemExit("unknown format %r (use %s)" % (fmt, " or ".join(FORMATS)))
    base = dict(FORMATS[fmt])
    st_in = script.get("style") or {}
    seed = int(seed if seed is not None else script.get("seed", 0))

    palette = st_in.get("palette")
    if not isinstance(palette, dict):
        palette = PALETTES[seed % len(PALETTES)]
    display = st_in.get("display_font")
    if isinstance(display, str):
        display = next((f for f in DISPLAY_FONTS if f["family"].lower() == display.lower()), None)
    if not display:
        display = DISPLAY_FONTS[(seed // len(PALETTES)) % len(DISPLAY_FONTS)]

    texts = [sc.get("text", "") for sc in script.get("scenes", [])]
    arabic = any("\u0600" <= ch <= "\u06FF" for t in texts for ch in t)

    cap = dict(CAPTIONS[fmt])
    cap.update(script.get("captions") or {})
    cap.update(st_in.get("captions") or {})
    cap.setdefault("font", ARABIC_FONT["family"] if arabic else BODY_FONT["family"])
    cap["color"] = cap.get("color") or palette["text"]
    cap["active"] = cap.get("active") or palette["accent"]
    cap["outline_color"] = cap.get("outline_color") or ("#000000" if fmt == "vertical" else "#101010")

    return {
        "format": fmt,
        "width": int(st_in.get("width") or base["width"]),
        "height": int(st_in.get("height") or base["height"]),
        "fps": int(st_in.get("fps") or base["fps"]),
        "safe": SAFE[fmt],
        "palette": palette,
        "display_font": display,
        "body_font": BODY_FONT,
        "fonts_dir": fonts_dir,
        "font_paths": _font_paths(fonts_dir),
        "captions": cap,
        "language": "ar" if arabic else "en",
        "seed": seed,
    }
