"""Layer 3: Arabic captions (ASS file) and burning them onto a video.

Input : timings.json from layer 2 and a video file
Output: <out>/captions/captions.ass and <out>/captions/captioned.mp4 (video only)

ffmpeg's libass handles Arabic letter joining and right-to-left order, so the
text is written as plain Unicode, no manual reshaping.
Font: Noto Naskh Arabic (SIL Open Font License), downloaded to ./fonts on first run.
"""
from pathlib import Path

from .common import run, workdir

FONT = "Noto Naskh Arabic"


def _t(s):
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = s % 60
    return "%d:%02d:%05.2f" % (h, m, sec)


def write_ass(timings, path, width=1280, height=720):
    size = int(height * 0.085)
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,%s,%d,&H00FFFFFF,&H00FFFFFF,&H00202020,&H99000000,1,0,0,0,100,100,0,0,3,3,0,2,60,60,%d,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    ) % (width, height, FONT, size, int(height * 0.06))
    lines = [head]
    for sc in timings["scenes"]:
        for c in sc["captions"]:
            txt = c["text"].replace("\n", " ")
            lines.append("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (_t(c["start"]), _t(c["end"]), txt))
    Path(path).write_text("".join(lines), encoding="utf-8")


FONT_URL = "https://github.com/notofonts/notofonts.github.io/raw/main/fonts/NotoNaskhArabic/hinted/ttf/NotoNaskhArabic-%s.ttf"


def ensure_fonts(fonts_dir):
    """Download Noto Naskh Arabic (SIL OFL) once if the fonts folder has no font file."""
    import urllib.request
    d = Path(fonts_dir)
    d.mkdir(parents=True, exist_ok=True)
    if any(d.glob("*.ttf")):
        return
    for style in ("Regular", "Bold"):
        urllib.request.urlretrieve(FONT_URL % style, str(d / ("NotoNaskhArabic-%s.ttf" % style)))


def run_layer(timings, video_path, out_dir, fonts_dir="fonts", width=1280, height=720):
    ensure_fonts(fonts_dir)
    out = workdir(out_dir) / "captions"
    out.mkdir(exist_ok=True)
    ass = out / "captions.ass"
    write_ass(timings, ass, width, height)
    res = out / "captioned.mp4"
    # run from the output folder so no special characters are needed in the filter path
    run(["ffmpeg", "-y", "-i", str(Path(video_path).resolve()),
         "-vf", "ass=captions.ass:fontsdir=%s" % Path(fonts_dir).resolve(),
         "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", "captioned.mp4"], cwd=str(out))
    return res
