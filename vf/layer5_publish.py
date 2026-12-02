"""Publishing step (after layer 4).

1. Upload pack (always works, free): <out>/upload_pack/ with
     video.mp4, cover.jpg,
     youtube.txt    title + description + hashtags for YouTube (Shorts)
     facebook.txt   caption for the Facebook page (Reels)
     metadata.json  everything, machine-readable
   The same file is meant for both: YouTube Shorts and Facebook Reels take the
   same 9:16 vertical video.
2. YouTube upload via the official Data API (optional): needs a Google Cloud
   OAuth client and a refresh token in env vars, never stored in this repo:
       YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
   Default privacy is "private" so a human can review before it goes public.
   Facebook and TikTok have no free upload path here: use the upload pack.
"""
import json
import os
import shutil
from pathlib import Path

from .common import run


def _tags(meta):
    tags = [t for t in meta.get("tags", []) if t]
    hashtags = [h if h.startswith("#") else "#" + h.replace(" ", "") for h in meta.get("hashtags", [])]
    return tags, hashtags


def build_metadata(script, fmt="vertical"):
    meta = dict(script.get("publish") or {})
    meta.setdefault("title", script.get("title", "Untitled"))
    meta.setdefault("description", "")
    meta.setdefault("tags", [])
    meta.setdefault("hashtags", [])
    meta.setdefault("privacy", "private")
    tags, hashtags = _tags(meta)
    yt_title = meta["title"]
    if fmt == "vertical" and "#shorts" not in yt_title.lower():
        yt_title = (yt_title[:88].rstrip() + " #Shorts")
    yt_desc = meta["description"].strip()
    if hashtags:
        yt_desc = (yt_desc + "\n\n" + " ".join(hashtags)).strip()
    fb = meta.get("facebook") or {}
    fb_caption = fb.get("caption") or meta["description"].strip()
    if hashtags and "#" not in fb_caption:
        fb_caption = (fb_caption + "\n\n" + " ".join(hashtags)).strip()
    meta["youtube"] = {"title": yt_title[:100], "description": yt_desc,
                       "tags": tags, "privacy": meta["privacy"]}
    meta["facebook"] = {"caption": fb_caption}
    return meta


def make_upload_pack(out_dir, script=None, fmt="vertical"):
    out = Path(out_dir)
    pack = out / "upload_pack"
    pack.mkdir(exist_ok=True)
    shutil.copy(out / "final.mp4", pack / "video.mp4")

    if script is not None:
        meta = build_metadata(script, fmt)
    else:
        meta = json.loads((out / "publish" / "metadata.json").read_text(encoding="utf-8"))
    (pack / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    yt = meta.get("youtube") or {"title": meta["title"], "description": meta.get("description", "")}
    (pack / "youtube.txt").write_text(
        "%s\n\n%s\n\nTags: %s\n" % (yt["title"], yt.get("description", ""),
                                        ", ".join(yt.get("tags", []))),
        encoding="utf-8")
    fb = meta.get("facebook") or {"caption": meta.get("description", "")}
    (pack / "facebook.txt").write_text(fb["caption"] + "\n", encoding="utf-8")

    cover_t = float((script or {}).get("publish", {}).get("cover_time", 1.2) or 1.2)
    try:
        run(["ffmpeg", "-y", "-ss", "%.2f" % cover_t, "-i", str(pack / "video.mp4"),
             "-frames:v", "1", "-q:v", "2", str(pack / "cover.jpg")])
    except Exception as e:
        print("cover frame skipped:", e)
    return pack


def upload_youtube(out_dir):
    cid, sec, tok = (os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and sec and tok):
        print("YouTube credentials not set: skipping API upload (use upload_pack).")
        return None
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds = Credentials(None, refresh_token=tok, client_id=cid, client_secret=sec,
                        token_uri="https://oauth2.googleapis.com/token")
    yt = build("youtube", "v3", credentials=creds)
    out = Path(out_dir)
    meta = json.loads((out / "publish" / "metadata.json").read_text(encoding="utf-8"))
    y = meta.get("youtube") or meta
    body = {"snippet": {"title": y.get("title", meta["title"])[:100],
                        "description": y.get("description", meta.get("description", "")),
                        "tags": y.get("tags", meta.get("tags", [])),
                        "defaultLanguage": meta.get("language", "en")},
            "status": {"privacyStatus": y.get("privacy", meta.get("privacy", "private")),
                       "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(out / "final.mp4"), resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    print("Uploaded, video id:", resp["id"])
    return resp["id"]
