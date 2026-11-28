"""Publishing step (after layer 4).

1. Upload pack (always works, free): copies final.mp4 + metadata into
   <out>/upload_pack/ so you can upload by hand from a phone.
2. YouTube upload via the official Data API (optional): needs a Google Cloud
   OAuth client and a refresh token, passed through environment variables,
   never stored in this repo:
       YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
   Default privacy is "private" so you can review before it goes public.
   TikTok and Instagram have no free upload path used here: use the upload pack.
"""
import json
import os
import shutil
from pathlib import Path


def make_upload_pack(out_dir):
    out = Path(out_dir)
    pack = out / "upload_pack"
    pack.mkdir(exist_ok=True)
    shutil.copy(out / "final.mp4", pack / "video.mp4")
    meta = json.loads((out / "publish" / "metadata.json").read_text(encoding="utf-8"))
    (pack / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    text = "%s\n\n%s\n\n%s\n" % (meta["title"], meta.get("description", ""),
                                 " ".join("#" + t.replace(" ", "") for t in meta.get("tags", [])))
    (pack / "caption_for_manual_upload.txt").write_text(text, encoding="utf-8")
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
    body = {"snippet": {"title": meta["title"][:100], "description": meta.get("description", ""),
                        "tags": meta.get("tags", []), "defaultLanguage": "ar"},
            "status": {"privacyStatus": meta.get("privacy", "private"),
                       "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(out / "final.mp4"), resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    print("Uploaded, video id:", resp["id"])
    return resp["id"]
