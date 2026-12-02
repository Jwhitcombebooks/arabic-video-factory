# video-factory

مصنع فيديو مجاني من أربع طبقات منفصلة: من سكربت عربي كامل إلى فيديو MP4 جاهز.
A free, modular, four-layer video pipeline: from a full Arabic script to a finished MP4.

## الطبقات / Layers

| # | Layer | ملف / File | ماذا يفعل / What it does |
|---|-------|-----------|---------------------------|
| 1 | Visual | `vf/layer1_visual.py` | فيديو صامت بلا صوت وبلا نص: مشاهد ورسوم بسيطة وشخصيات. Silent video, no audio, no text. |
| 2 | Voice | `vf/layer2_voice.py` | تعليق صوتي عربي بصوت Edge TTS (افتراضي `ar-EG-ShakirNeural`، أبطأ قليلا وأعمق قليلا). Arabic narration + timings + mouth data. |
| 3 | Captions | `vf/layer3_captions.py` | ترجمة عربية (ASS) تُحرق على الفيديو مع تشكيل الحروف واتجاه RTL. Burned-in Arabic captions. |
| 4 | Assembly | `vf/layer4_assemble.py` | دمج الصوت والفيديو في `final.mp4` وتجهيز بيانات النشر. Final MP4 + publish metadata. |
| 5 | Publish | `vf/layer5_publish.py` | حزمة رفع يدوي دائما، ورفع YouTube عبر API اختياري. Manual upload pack, optional YouTube API. |

كل طبقة تعمل وحدها: `python run.py visual|voice|captions|assemble script.json out/` أو `python run.py all script.json out/`.

## تشغيل سريع / Quick start

```bash
pip install -r requirements.txt     # needs ffmpeg with libass (Colab and most Linux have it)
python run.py all examples/demo_30s.json out/
# result: out/final.mp4 and out/upload_pack/
```

Google Colab: افتح `notebooks/colab_demo.ipynb`.

## شكل السكربت / Script format

ملف JSON واحد: `title`, `voice`, `publish`, و`scenes[]`. لكل مشهد `text` (النص المنطوق) و`visual` (الوقت، العناصر، الشخصيات، حركة الكاميرا). انظر `examples/demo_30s.json`.
مدة كل مشهد تأتي من طول الصوت تلقائيا.

---

## Vertical: Shorts and Reels (9:16) | فيديوهات عمودية

One file feeds both: YouTube Shorts and Facebook Reels take the same vertical MP4.
ملف واحد يطلع فيديو عمودي واحد يترفع زي ما هو على يوتيوب شورتس وفيسبوك ريلز.

```bash
python run.py all examples/mo_hospitality_short_vertical.json out/mo1 --seed 1
python run.py batch scripts/ out/            # one video per JSON, styles rotate by seed
```

| Field | What it does |
|-------|--------------|
| `"format": "vertical"` | 1080x1920, 30 fps, safe areas for the app UI. `"horizontal"` is 1280x720, 24 fps. |
| `"seed": N` | Picks the palette and the display font, so two videos never look the same. `--seed` overrides it. |
| `"type": "card"` | Kinetic text card: `kicker`, `headline`, `body`, `items`, `number`, `align`, `motion`. |
| `"type": "scene"` | The drawn illustration (sky, palms, river, characters) - now composes for 9:16 too. |
| `voice.name` | Any Edge TTS voice: `en-GB-RyanNeural` (English), `ar-EG-ShakirNeural` (Arabic, default). |
| `captions` | `words_per_caption`, `upper`, `font`, `size`, `margin`. |
| `publish` | `title`, `description`, `tags`, `hashtags`, `facebook.caption`, `privacy`. |

Output: `out/<name>/final.mp4` plus `out/<name>/upload_pack/` with `video.mp4`,
`cover.jpg`, `youtube.txt` (title, description, tags) and `facebook.txt` (Reels
caption). Same video, two captions.

Safe areas: on 9:16 text stays between 11.5% and 78% of the height and captions
sit at about 78%, above the Reels/Shorts buttons and caption bar.

**Tested:** a 31 second English vertical sample (6 cards, Egyptian male voice off,
en-GB voice on, burned captions with word-by-word highlight) rendered end to end
on a 1-CPU box in about 70 s, checked frame by frame. The 16:9 Arabic demo still
renders unchanged.

**Not tested:** music (no free library bundled - pass `--bgm FILE` with a track
you have the rights to), Facebook/TikTok API upload (no free path used here),
auto-posting and daily scheduling (not built yet), a multi-video batch on the
free Colab runtime.

**RTL note:** word-by-word colour highlighting only works for Latin text.
Arabic captions are burned as plain chunks, because inline colour tags make
libass reorder the words wrongly.

## ما تم اختباره / What was tested

- FACT: demo of ~23 seconds ran end to end on a 1-CPU Linux sandbox: visual render about 36 s, Arabic captions showed joined letters and correct right-to-left order (checked on frames).
- Edge TTS sometimes returns no audio on the first try, so the code retries.
- NOT tested yet: a 5-7 minute episode, Google Colab free runtime limits, YouTube API upload.

## النشر / Publishing, honestly

- المسار المجاني المضمون: حزمة الرفع اليدوي (`out/upload_pack/`) ترفعها من الموبايل.
- YouTube Data API: free but needs a Google Cloud OAuth client; uploads from a new unverified API project may be limited to private. Check current Google docs before relying on it.
- TikTok / Instagram: no free upload code here. Use the upload pack.

## الرخص والمحتوى / Licenses and content

- Code: MIT (see `LICENSE`). Font: SIL OFL (downloaded on first run, see `fonts/README.md`).
- Edge TTS is an unofficial client of a Microsoft online service. It can stop working or change terms. Do not rely on it as your only voice option.
- Use only music, images and facts you have the rights to. Check history and science claims before publishing. YouTube may limit mass-produced repetitive content.
- Never commit keys. Use environment variables (`YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`).

---

## Real historical figures (portraits) | شخصيات تاريخية حقيقية

- AR: لكل حلقة عن شخصية، نبدأ من أقرب صورة معروفة لها (رسم أو صورة من عصرها)، ونحوّلها لأسلوب حبر بني مع حركة كاميرا وغبار خفيف. المصدر والترخيص يتكتبوا تلقائيا في وصف الفيديو. لو مفيش صورة معروفة، المشهد بيرسم ظلّ بسيط والوصف بيقول إن الرسم تخيلي.
- EN: each episode about a person starts from the closest known likeness. Use `python -m vf.portraits "File:<name>" assets/x.jpg` to fetch from Wikimedia Commons; only Public domain, CC0, CC BY and CC BY-SA are accepted, and the credit goes into the video description. If no likeness exists, a plain silhouette is drawn and the description says it is imagined. Always re-check the licence on the file page.
- Example: `examples/ali_mubarak.json` (needs the fetch command above first).

## Run it for free | تشغيل مجاني

- Google Colab (your own account): [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Jwhitcombebooks/arabic-video-factory/blob/main/notebooks/colab_demo.ipynb)
- GitHub Actions: Actions tab > demo-video > Run workflow. The video is in the run's Artifacts.
