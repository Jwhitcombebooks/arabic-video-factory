"""Fetch a portrait from Wikimedia Commons and keep only freely usable ones.

  python -m vf.portraits "File:Ali Mubarak, from his biography written by Dr Muhammad Dorry Pasha.jpg" assets/ali.jpg

Accepted licences: Public domain, CC0, CC BY, CC BY-SA (attribution is printed and saved
next to the file as <name>.credit.json). Anything else is refused.
Always re-check the file page yourself: Commons licence tags can be wrong for a given country.
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "arabic-video-factory/0.1 (https://github.com/Jwhitcombebooks/arabic-video-factory)"}
OK = re.compile(r"^(public domain|cc0|cc by(-sa)?\b|pd)", re.I)


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def fetch(title, dest):
    q = urllib.parse.urlencode({"action": "query", "format": "json", "titles": title,
                                "prop": "imageinfo", "iiprop": "url|extmetadata"})
    page = list(json.loads(_get(API + "?" + q))["query"]["pages"].values())[0]
    info = page["imageinfo"][0]
    meta = info["extmetadata"]
    lic = meta.get("LicenseShortName", {}).get("value", "")
    if not OK.match(lic):
        raise SystemExit("refused: licence is %r" % lic)
    strip = lambda s: re.sub(r"<[^>]+>", "", s).strip()
    author = strip(meta.get("Artist", {}).get("value", "unknown"))
    h = len(author) // 2
    if h and author[:h] == author[h:]:
        author = author[:h]
    credit = {"source_url": info["descriptionurl"], "license": lic,
              "author": author}
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    Path(dest).write_bytes(_get(info["url"]))
    Path(str(dest) + ".credit.json").write_text(json.dumps(credit, ensure_ascii=False, indent=1), encoding="utf-8")
    return credit


if __name__ == "__main__":
    print(fetch(sys.argv[1], sys.argv[2]))
