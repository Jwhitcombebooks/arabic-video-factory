"""Layer 4: merge video + narration (+ optional background music) into final.mp4.

Also writes publish/metadata.json (title, description, tags) from the script,
which the publishing step and the manual upload pack use.
"""
import json
from pathlib import Path

from .common import run, workdir


def run_layer(script, video_path, narration_path, out_dir, bgm=None, bgm_volume=0.07):
    out = workdir(out_dir)
    final = out / "final.mp4"
    cmd = ["ffmpeg", "-y", "-i", str(video_path), "-i", str(narration_path)]
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", str(bgm)]
        fc = ("[2:a]volume=%s[b];[1:a][b]amix=inputs=2:duration=first:dropout_transition=0[m];"
              "[m]loudnorm=I=-16:TP=-1.5:LRA=11[a]" % bgm_volume)
    else:
        fc = "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[a]"
    cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(final)]
    run(cmd)
    pub = out / "publish"
    pub.mkdir(exist_ok=True)
    meta = script.get("publish", {})
    meta.setdefault("title", script.get("title", "Untitled"))
    meta.setdefault("description", "")
    meta.setdefault("tags", [])
    meta.setdefault("privacy", "private")
    from .portrait import credits
    cr = credits(script)
    if cr:
        meta["description"] += "\n\nالصور:\n" + "\n".join(cr)
    (pub / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return final
