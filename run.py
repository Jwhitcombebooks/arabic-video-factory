#!/usr/bin/env python3
"""Run the video factory. Layers can be run separately or together.

  python run.py all     script.json out/        # layers 2 -> 1 -> 3 -> 4 -> upload pack
  python run.py visual  script.json out/        # layer 1 only (silent video, no audio, no text)
  python run.py voice   script.json out/        # layer 2 only
  python run.py captions script.json out/       # layer 3 (needs voice + visual first)
  python run.py assemble script.json out/       # layer 4

Options: --max-seconds N (render only the first N seconds), --fast (no supersampling),
         --bgm FILE (optional background music you have the rights to).
"""
import argparse
import json
from pathlib import Path

from vf import (common, layer1_visual, layer2_voice, layer3_captions,
                layer4_assemble, layer5_publish)


def _read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["all", "visual", "voice", "captions", "assemble"])
    ap.add_argument("script")
    ap.add_argument("out")
    ap.add_argument("--max-seconds", type=float)
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--bgm")
    ap.add_argument("--upload", action="store_true", help="also try the YouTube API upload")
    a = ap.parse_args()
    script = common.load_script(a.script)
    out = common.workdir(a.out)
    ss = 1 if a.fast else 2
    W, H = script.get("width", 1280), script.get("height", 720)
    voice_dir = out / "voice"

    if a.step in ("all", "voice"):
        layer2_voice.run_layer(script, out)
    timings = _read(voice_dir / "timings.json") if (voice_dir / "timings.json").exists() else None
    env = _read(voice_dir / "envelope.json") if (voice_dir / "envelope.json").exists() else None

    if a.step in ("all", "visual"):
        layer1_visual.run_layer(script, out, timings=timings, envelope=env, width=W, height=H,
                                supersample=ss, max_seconds=a.max_seconds,
                                base_dir=str(Path(a.script).resolve().parent))
    if a.step in ("all", "captions"):
        layer3_captions.run_layer(timings, out / "visual" / "silent.mp4", out, width=W, height=H)
    if a.step in ("all", "assemble"):
        layer4_assemble.run_layer(script, out / "captions" / "captioned.mp4",
                                  voice_dir / "narration.mp3", out, bgm=a.bgm)
        layer5_publish.make_upload_pack(out)
        if a.upload:
            layer5_publish.upload_youtube(out)
    print("done:", out)


if __name__ == "__main__":
    main()
