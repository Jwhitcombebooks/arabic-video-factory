"""Shared helpers: paths, script loading, ffmpeg/ffprobe calls."""
import json
import subprocess
from pathlib import Path


def load_script(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def run(cmd, **kw):
    """Run a command, raise with readable output on failure."""
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if p.returncode != 0:
        raise RuntimeError("command failed: %s\n%s" % (" ".join(map(str, cmd)), p.stderr[-2000:]))
    return p


def audio_duration(path):
    p = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)])
    return float(p.stdout.strip())


def workdir(out_dir):
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d
