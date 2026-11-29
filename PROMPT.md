# PUL TOPAR — shu sxemani noldan yaratish uchun PROMPT

Quyidagi matnni Claude (yoki boshqa kodlash AI) ga to'liq nusxalab bering:

---

You are a senior Python automation engineer. Build a project called **PUL TOPAR**: a fully automated system that runs on **GitHub Actions (free)** and publishes **English-language music content** to **YouTube Shorts, Instagram Reels and weekly long-form YouTube mixes**, with the main business goal of **reaching YouTube Partner Program (YPP) monetization as fast as legitimately possible and then growing to stable income**. Quality matters more than quantity.

## Hard constraints
1. Use only **free tools/APIs**. No paid services. Python 3.12 + FFmpeg + numpy/OpenCV/Pillow/requests only.
2. **Music licensing:** only CC BY and CC0 tracks (reject NC, ND, SA) from the Jamendo API, plus an optional local `music_library/` folder. Add credit lines (title, artist, license, source URL) to every description. Never use popular copyrighted songs.
3. **Each track may be used in at most 2 videos** (SQLite counter; if nothing is published the use is rolled back; broken/low-quality tracks are burned).
4. **Zero manual involvement after setup:** cron-triggered workflows, state (`state.db`) committed back to the repo, per-step try/except so one failure never stops the pipeline.
5. **Quality over quantity:** default 3 Shorts/day (cron at 13:15, 18:15, 23:15 UTC, `--count 1`), YouTube cap 4 uploads/day (3 Shorts + 1 long mix), Instagram cap 3/day. All caps configurable.
6. **Compliance with YouTube "generic / repetitive / template" content policy:** no two videos look the same — random unique HSV colour palette per video, random ring spacing / disc size, optional countdown, varied hook text, loudest 20-34 s segment of each track, per-video AI-written original title/hook/hashtags. Never copy competitors' titles or content.
7. Do not circumvent platform rules (no fake country, no view-botting, no mass spam).

## Modules to write
- `config.py` — env keys, caps, `NICHE_GENRES` (default `lofi,chillout,ambient,piano`; ONE niche per channel), YouTube/Instagram enable checks.
- `db.py` — SQLite: `tracks(uses)`, `posts(platform, remote_id, genre, template, views, likes, day)`, `trends(day, json)`; helpers for daily caps, recent titles, genre scores.
- `trends.py` — once per day, YouTube Data API: search `music shorts` (category 10, English, last 7 days, order by viewCount) + videos.list → top hashtags, title *styles*, genre mentions; cache in DB (≈101 quota units/day). Weighted random genre choice = trend mentions + our own past average YouTube views.
- `music.py` — Jamendo fetch (`popularity_month`, random offset, `audiodownload_allowed`), strict license filter, 25-400 s duration, download to tmp, local-folder scan.
- `captions.py` — Gemini free API → Groq free API → template fallback; return JSON `{title ≤65 chars, hook ≤28 chars, hashtags 6-8}`, English only, original wording, dedupe hashtags, always include #shorts/#music for Shorts; `build_description()` with CC credits.
- `render.py` — numpy FFT audio-reactive **circular visualizer** (concentric thin rings whose length follows 120 log-spaced frequency bands mirrored around the circle, glow via blurred half-res layer, centre disc with optional countdown number, orbiting comet dot, hook text on top, "title - artist" footer). 720×1280 @30 fps for Shorts; `size=(1280,720)`, `countdown=False`, `crf=30` for long mixes. Pipe raw RGB frames to FFmpeg (libx264 + AAC, fade in/out, +faststart). `audio_ok()` quality gate (≥25 s, not silent, not flat). `best_start()` picks the loudest window.
- `uploaders.py` — YouTube resumable upload via refresh token (category 10, English, `shorts=True/False`), Instagram Graph API Reels **resumable upload from local file** (container → upload → poll `status_code` → `media_publish`), YouTube/Instagram stats helpers.
- `main.py` — pipeline: trends → genre → track (up to 4 tries through quality gate) → caption (unique title check) → render → upload to every enabled platform under its daily cap → record posts → delete temp files. `--demo` for offline test.
- `longmix.py` — weekly: pick tracks until ≈45 min, concatenate with FFmpeg `concat` filter, render one 30 s landscape loop, loop it over the audio with `-c:v copy`, chapters/tracklist with timestamps + credits in the description, upload as a normal (non-Shorts) video. Reason: only **public long-form watch hours** count towards the watch-hours YPP route; Shorts watch time does not.
- `auth_youtube.py` — one-time loopback OAuth helper that prints `YT_REFRESH_TOKEN` (scopes: youtube.upload, youtube.readonly).
- `.github/workflows/run.yml` (3×/day Shorts) and `weekly_mix.yml` (Sunday), both with `concurrency`, secrets as env, apt-get ffmpeg + fonts-dejavu-core, and a final step committing `state.db`.
- `README` — step-by-step setup that lists ONLY what the human must do (GitHub repo, API keys, YouTube OAuth consent screen set to *In production*, YouTube API compliance audit so uploads are not locked private, Instagram Professional account + Facebook Page + long-lived Page token).

## Strategy rules to document in the README
- Monetization thresholds change on **1 Feb 2027** for new applicants (1,000 subs + 8,000 watch hours or 20 M Shorts views / 90 days; before that 4,000 h or 10 M). Fan-funding tier: 500 subs + 3 uploads/90 days + 3,000 h or 3 M Shorts views. Verify current numbers in YouTube Help before relying on them.
- YPP is only available in supported countries; the channel owner must really live in one and use their own AdSense. Explain honestly; never suggest faking location.
- Shorts RPM is very low; stable income needs long-form hours, a clear niche, and extra income (affiliate links, own digital products, brand deals).
- Add human value where possible (curated niche, community replies, pinned comment, playlists, thumbnails for long mixes) because fully template-based channels risk being rejected.

## Deliverable
Complete, runnable code for every file above, tested offline with `python main.py --demo` and `python longmix.py --demo`, zipped as `pul-topar.zip`, plus a short setup guide in Uzbek.

---
