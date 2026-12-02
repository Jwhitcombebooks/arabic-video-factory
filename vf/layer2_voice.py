"""Layer 2: Arabic voice-over with Edge TTS (free, no key).

Input : script.json (scenes[].text, voice settings)
Output: <out>/voice/narration.mp3, timings.json (per scene + per caption chunk),
        envelope.json (mouth movement values, one per video frame).

Edge TTS sometimes returns no audio on the first try (seen in testing),
so every call is retried.
"""
import asyncio
import json
import struct
import wave
from pathlib import Path

import edge_tts

from .common import audio_duration, run, workdir

DEFAULT_VOICE = "ar-EG-ShakirNeural"   # Egyptian Arabic, male
DEFAULT_RATE = "-8%"                    # a little slower = warmer
DEFAULT_PITCH = "-4Hz"                  # slightly deeper
PAUSE = 0.45                            # seconds of silence between scenes
WORDS_PER_CAPTION = 6


async def _synth(text, voice, rate, pitch, mp3_path, tries=6):
    last = None
    for i in range(tries):
        try:
            comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch,
                                        boundary="WordBoundary")
            words = []
            with open(mp3_path, "wb") as f:
                async for ch in comm.stream():
                    if ch["type"] == "audio":
                        f.write(ch["data"])
                    elif ch["type"] == "WordBoundary":
                        words.append({"t": ch["offset"] / 1e7,
                                      "d": ch["duration"] / 1e7,
                                      "w": ch["text"]})
            if Path(mp3_path).stat().st_size > 1000:
                return words
        except Exception as e:  # network hiccup or NoAudioReceived
            last = e
        await asyncio.sleep(1.5 * (i + 1))
    raise RuntimeError("Edge TTS failed after %d tries: %s" % (tries, last))


def _chunks(words, dur, text, per_chunk=WORDS_PER_CAPTION):
    """Group words into caption chunks, keeping per-word times for word-by-word highlight."""
    if not words:
        ws = text.split()
        n = max(len(ws), 1)
        words = [{"t": dur * i / n, "d": dur / n, "w": w} for i, w in enumerate(ws)]
    out = []
    for i in range(0, len(words), per_chunk):
        g = words[i:i + per_chunk]
        start = g[0]["t"]
        nxt = words[i + per_chunk]["t"] if i + per_chunk < len(words) else dur
        out.append({"start": start, "end": max(nxt, start + 0.3),
                    "text": " ".join(w["w"] for w in g),
                    "words": [{"t": w["t"], "d": w["d"], "w": w["w"]} for w in g]})
    # a single orphan word at the end of a scene reads badly: fold it into the previous chunk
    if len(out) > 1 and len(out[-1]["words"]) < 2:
        last = out.pop()
        prev = out[-1]
        prev["text"] = (prev["text"] + " " + last["text"]).strip()
        prev["words"] = prev["words"] + last["words"]
        prev["end"] = last["end"]
    return out


def _envelope(wav_path, fps):
    with wave.open(str(wav_path), "rb") as w:
        n = w.getnframes()
        sr = w.getframerate()
        raw = w.readframes(n)
    samples = struct.unpack("<%dh" % (len(raw) // 2), raw)
    step = int(sr / fps)
    vals = []
    for i in range(0, len(samples) - step + 1, step):
        seg = samples[i:i + step]
        vals.append((sum(s * s for s in seg) / len(seg)) ** 0.5)
    top = sorted(vals)[int(len(vals) * 0.95)] if vals else 1
    top = max(top, 1)
    return [round(min(v / top, 1.0), 3) for v in vals]


def run_layer(script, out_dir, fps=24):
    out = workdir(out_dir) / "voice"
    out.mkdir(exist_ok=True)
    v = script.get("voice", {})
    voice = v.get("name", DEFAULT_VOICE)
    rate = v.get("rate", DEFAULT_RATE)
    pitch = v.get("pitch", DEFAULT_PITCH)
    pause = float(v.get("pause", PAUSE))
    per_chunk = int((script.get("captions") or {}).get("words_per_caption", WORDS_PER_CAPTION))

    scene_files, scenes_t = [], []
    t = 0.0
    for i, sc in enumerate(script["scenes"]):
        p = out / ("scene_%02d.mp3" % i)
        words = asyncio.run(_synth(sc["text"], voice, rate, pitch, p))
        dur = audio_duration(p)
        scene_files.append(p)
        scenes_t.append({"index": i, "start": round(t, 3), "audio": round(dur, 3),
                         "duration": round(dur + pause, 3),
                         "captions": [dict(c, start=round(c["start"] + t, 3),
                                           end=round(c["end"] + t, 3),
                                           words=[dict(w, t=round(w["t"] + t, 3)) for w in c["words"]])
                                      for c in _chunks(words, dur, sc["text"], per_chunk)]})
        t += dur + pause

    # concat with a short pause after every scene
    sil = out / "pause.mp3"
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
         "-t", str(pause), "-q:a", "9", str(sil)])
    lst = out / "list.txt"
    with open(lst, "w") as f:
        for p in scene_files:
            f.write("file '%s'\nfile '%s'\n" % (p.resolve(), sil.resolve()))
    narr = out / "narration.mp3"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-ar", "24000", "-ac", "1", "-b:a", "96k", str(narr)])

    wav = out / "narration.wav"
    run(["ffmpeg", "-y", "-i", str(narr), "-ar", "16000", "-ac", "1", str(wav)])
    env = {"fps": fps, "values": _envelope(wav, fps)}
    wav.unlink()

    timings = {"voice": voice, "total": round(t, 3), "scenes": scenes_t}
    (out / "timings.json").write_text(json.dumps(timings, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "envelope.json").write_text(json.dumps(env))
    return out
