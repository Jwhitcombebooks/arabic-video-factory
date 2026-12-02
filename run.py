#!/usr/bin/env python3
"""Run the video factory. Layers can be run separately or together.

  python run.py all     script.json out/        # layers 2 -> 1 -> 3 -> 4 -> upload pack
  python run.py visual  script.json out/        # layer 1 only (silent video, no audio, no text)
  python run.py voice   script.json out/        # layer 2 only
  python run.py captions script.json out/       # layer 3 (needs voice + visual first)
  python run.py assemble script.json out/       # layer 4
  python run.py batch   scripts/ out/           # every *.json in a folder, one video each

Format comes from the script ("format": "vertical" | "horizontal") or --format.
Options: --format, --seed N (picks palette + display font), --max-seconds N,
         --fast (no supersampling), --bgm FILE (music you have the rights to).
"""
import argparse
import json
from pathlib import Path

from vf import (common, layer1_visual, layer2_voice, layer3_captions,
                layer4_assemble, layer5_publish, style as style_mod)


def _read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def build(script_path, out_dir, fmt=None, seed=None, max_seconds=None, fast=False,
          bgm=None, upload=False):
    layer3_captions.ensure_fonts("fonts")
    script = common.load_script(script_path)
    st = style_mod.resolve(script, fmt=fmt, seed=seed, fonts_dir="fonts")
    out = common.workdir(out_dir)
    ss = 1 if (fast or st["format"] == "vertical") else 2
    W, H, fps = st["width"], st["height"], st["fps"]
    voice_dir = out / "voice"

    layer2_voice.run_layer(script, out, fps=fps)
    timings = _read(voice_dir / "timings.json")
    env = _read(voice_dir / "envelope.json")
    layer1_visual.run_layer(script, out, timings=timings, envelope=env, fps=fps,
                            width=W, height=H, supersample=ss, max_seconds=max_seconds,
                            base_dir=str(Path(script_path).resolve().parent), style=st)
    layer3_captions.run_layer(timings, out / "visual" / "silent.mp4", out, width=W, height=H,
                              cap=st["captions"])
    layer4_assemble.run_layer(script, out / "captions" / "captioned.mp4",
                              voice_dir / "narration.mp3", out, bgm=bgm)
    pack = layer5_publish.make_upload_pack(out, script=script, fmt=st["format"])
    (out / "style.json").write_text(json.dumps(
        {"format": st["format"], "width": W, "height": H, "fps": fps,
         "palette": st["palette"].get("name"), "display_font": st["display_font"]["family"],
         "seed": st["seed"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    if upload:
        layer5_publish.upload_youtube(out)
    print("done:", out, "->", pack)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["all", "visual", "voice", "captions", "assemble", "batch"])
    ap.add_argument("script")
    ap.add_argument("out")
    ap.add_argument("--format", choices=list(style_mod.FORMATS))
    ap.add_argument("--seed", type=int)
    ap.add_argument("--max-seconds", type=float)
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--bgm")
    ap.add_argument("--upload", action="store_true", help="also try the YouTube API upload")
    a = ap.parse_args()

    if a.step == "batch":
        files = sorted(Path(a.script).glob("*.json"))
        for i, f in enumerate(files):
            print("== %d/%d %s" % (i + 1, len(files), f.name))
            build(f, Path(a.out) / f.stem, fmt=a.format,
                  seed=(a.seed + i) if a.seed is not None else None,
                  max_seconds=a.max_seconds, fast=a.fast, bgm=a.bgm, upload=a.upload)
        return

    script = common.load_script(a.script)
    st = style_mod.resolve(script, fmt=a.format, seed=a.seed, fonts_dir="fonts")
    out = common.workdir(a.out)
    ss = 1 if (a.fast or st["format"] == "vertical") else 2
    W, H, fps = st["width"], st["height"], st["fps"]
    voice_dir = out / "voice"

    if a.step in ("all", "voice"):
        layer2_voice.run_layer(script, out, fps=fps)
    timings = _read(voice_dir / "timings.json") if (voice_dir / "timings.json").exists() else None
    env = _read(voice_dir / "envelope.json") if (voice_dir / "envelope.json").exists() else None

    if a.step in ("all", "visual"):
        layer1_visual.run_layer(script, out, timings=timings, envelope=env, fps=fps,
                                width=W, height=H, supersample=ss, max_seconds=a.max_seconds,
                                base_dir=str(Path(a.script).resolve().parent), style=st)
    if a.step in ("all", "captions"):
        layer3_captions.run_layer(timings, out / "visual" / "silent.mp4", out, width=W, height=H,
                                  cap=st["captions"])
    if a.step in ("all", "assemble"):
        layer4_assemble.run_layer(script, out / "captions" / "captioned.mp4",
                                  voice_dir / "narration.mp3", out, bgm=a.bgm)
        layer5_publish.make_upload_pack(out, script=script, fmt=st["format"])
        (out / "style.json").write_text(json.dumps(
            {"format": st["format"], "width": W, "height": H, "fps": fps,
             "palette": st["palette"].get("name"), "display_font": st["display_font"]["family"],
             "seed": st["seed"]}, ensure_ascii=False, indent=1), encoding="utf-8")
        if a.upload:
            layer5_publish.upload_youtube(out)
    print("done:", out)


if __name__ == "__main__":
    main()
