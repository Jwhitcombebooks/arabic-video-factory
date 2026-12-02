"""Layer 3: burned-in captions (ASS), with word-by-word highlight.

Input : timings.json from layer 2 (per-word times) and the silent video
Output: <out>/captions/captions.ass and <out>/captions/captioned.mp4 (video only)

ffmpeg's libass handles Arabic letter joining and right-to-left order, so text
is written as plain Unicode. Fonts come from ./fonts (SIL OFL): the caption font
is Inter for Latin text, Noto Naskh Arabic for Arabic.

Vertical (9:16): captions are large, uppercase by default and sit above the
bottom quarter of the frame, where Reels and Shorts put their own UI.
"""
from pathlib import Path

from .common import run, workdir

FONT_URL = ("https://github.com/notofonts/notofonts.github.io/raw/main/fonts/"
            "NotoNaskhArabic/hinted/ttf/NotoNaskhArabic-%s.ttf")
LATIN_URL = "https://github.com/google/fonts/raw/main/ofl/%s"


def _t(s):
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = s % 60
    return "%d:%02d:%05.2f" % (h, m, sec)


def _ass_color(hex_color, alpha=0):
    c = hex_color.lstrip("#")
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return "&H%02X%02X%02X%02X" % (alpha, b, g, r)


def _is_rtl(text):
    return any("\u0590" <= ch <= "\u08FF" for ch in text)


def write_ass(timings, path, width, height, cap):
    size = int(height * cap.get("size", 0.0335))
    margin_v = int(height * cap.get("margin", 0.215))
    outline = max(2, int(height * cap.get("outline", 0.0035)))
    font = cap.get("font", "Inter")
    bold = 1 if cap.get("bold", True) else 0
    upper = bool(cap.get("upper"))
    col = _ass_color(cap.get("color", "#FFFFFF"))
    active = _ass_color(cap.get("active", "#E0913F"))
    outline_col = _ass_color(cap.get("outline_color", "#000000"))
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,%s,%d,%s,%s,%s,&H64000000,%d,0,0,0,100,100,0,0,1,%d,0,2,%d,%d,%d,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    ) % (width, height, font, size, col, col, outline_col, bold, outline,
         int(width * 0.06), int(width * 0.06), margin_v)

    lines = [head]
    for sc in timings["scenes"]:
        for c in sc["captions"]:
            words = c.get("words") or []
            text = c["text"].upper() if upper else c["text"]
            # Right-to-left text: inline colour tags split the line into runs and
            # libass then reorders the words wrongly, so RTL gets plain chunks.
            if not words or _is_rtl(c["text"]):
                lines.append("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n"
                             % (_t(c["start"]), _t(c["end"]), text))
                continue
            shown = [w["w"].upper() if upper else w["w"] for w in words]
            for j, w in enumerate(words):
                start = w["t"]
                end = words[j + 1]["t"] if j + 1 < len(words) else c["end"]
                if end <= start:
                    end = start + 0.12
                before = " ".join(shown[:j])
                after = " ".join(shown[j + 1:])
                body = ""
                if before:
                    body += before + " "
                body += "{\\c%s}%s{\\c%s}" % (active, shown[j], col)
                if after:
                    body += " " + after
                lines.append("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n"
                             % (_t(start), _t(end), body))
    Path(path).write_text("".join(lines), encoding="utf-8")


def ensure_fonts(fonts_dir):
    """Download the OFL fonts once if the fonts folder has no font file."""
    import urllib.request
    d = Path(fonts_dir)
    d.mkdir(parents=True, exist_ok=True)
    wanted = [
        ("NotoNaskhArabic-Regular.ttf", FONT_URL % "Regular"),
        ("NotoNaskhArabic-Bold.ttf", FONT_URL % "Bold"),
        ("Inter[opsz,wght].ttf", LATIN_URL % "inter/Inter%5Bopsz,wght%5D.ttf"),
        ("Anton-Regular.ttf", LATIN_URL % "anton/Anton-Regular.ttf"),
        ("BebasNeue-Regular.ttf", LATIN_URL % "bebasneue/BebasNeue-Regular.ttf"),
        ("Oswald[wght].ttf", LATIN_URL % "oswald/Oswald%5Bwght%5D.ttf"),
        ("Montserrat[wght].ttf", LATIN_URL % "montserrat/Montserrat%5Bwght%5D.ttf"),
    ]
    for name, url in wanted:
        f = d / name
        if f.exists() and f.stat().st_size > 1000:
            continue
        try:
            urllib.request.urlretrieve(url, str(f))
        except Exception as e:      # offline is fine: libass falls back to system fonts
            print("font not downloaded (%s): %s" % (name, e))


def run_layer(timings, video_path, out_dir, fonts_dir="fonts", width=1280, height=720, cap=None):
    cap = cap or {}
    ensure_fonts(fonts_dir)
    out = workdir(out_dir) / "captions"
    out.mkdir(exist_ok=True)
    ass = out / "captions.ass"
    write_ass(timings, ass, width, height, cap)
    res = out / "captioned.mp4"
    run(["ffmpeg", "-y", "-i", str(Path(video_path).resolve()),
         "-vf", "ass=captions.ass:fontsdir=%s" % Path(fonts_dir).resolve(),
         "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", "captioned.mp4"], cwd=str(out))
    return res
