"""trendsound.py - measures the SOUND of what is trending right now.
Takes the public charts (Deezer; Apple/iTunes as backup), downloads the official 30-second PREVIEW clips, measures
tempo / key / energy / brightness with analyze.py and (optionally) lets Gemini describe each clip in words.
ANALYSIS ONLY: the clips are deleted right away and never end up in any video. The numbers steer our own ORIGINAL music."""
import os, base64, statistics, subprocess, tempfile, requests
import analyze, config

DEEZER = "https://api.deezer.com/chart/0/tracks"
ITUNES = "https://itunes.apple.com/us/rss/topsongs/limit=25/json"
HEAD = {"User-Agent": "pul-topar/1.0 (sound analysis)"}

def _chart():
    out = []
    try:
        j = requests.get(DEEZER, params={"limit": 25}, headers=HEAD, timeout=25).json()
        for t in j.get("data", []):
            if t.get("preview"):
                out.append({"title": t.get("title", ""), "artist": (t.get("artist") or {}).get("name", ""), "preview": t["preview"]})
    except Exception:
        print("[sound] deezer chart failed")
    if len(out) < 8:
        try:
            j = requests.get(ITUNES, headers=HEAD, timeout=25).json()
            for e in j.get("feed", {}).get("entry", []):
                links = e.get("link") if isinstance(e.get("link"), list) else [e.get("link")]
                href = next((l["attributes"]["href"] for l in links if l and l.get("attributes", {}).get("type", "").startswith("audio")), None)
                if href:
                    out.append({"title": e["im:name"]["label"], "artist": e["im:artist"]["label"], "preview": href})
        except Exception:
            print("[sound] itunes chart failed")
    return out

def _download(url, suffix):
    r = requests.get(url, headers=HEAD, timeout=40)
    if r.status_code != 200 or len(r.content) < 20000 or len(r.content) > 6 * 1024 * 1024:
        raise RuntimeError("bad preview")
    f = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    f.write(r.content); f.close()
    return f.name

def describe(path):
    """Gemini listens to the clip and describes it (genre, mood, instruments, production). Empty string on any failure."""
    if not config.GEMINI_API_KEY:
        return ""
    try:
        import captions
        mp3 = path + ".small.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-t", "30", "-ac", "1", "-b:a", "48k", mp3], check=True)
        data = base64.b64encode(open(mp3, "rb").read()).decode()
        os.remove(mp3)
        body = {"contents": [{"parts": [
            {"inline_data": {"mime_type": "audio/mp3", "data": data}},
            {"text": "Describe this music in ONE sentence (max 35 words) for a producer: genre, mood, tempo feel, main sounds/instruments "
                     "and production style (for example slowed+reverb, sped-up, lo-fi, 808 trap, EDM drop). "
                     "Do NOT name the song, the artist or any lyrics."}]}]}
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{captions._gemini_model()}:generateContent",
                          params={"key": config.GEMINI_API_KEY}, json=body, timeout=90)
        if r.status_code != 200:
            return ""
        return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()[:300]
    except Exception:
        return ""

def measure(limit=12, describe_n=3):
    """Returns the 'sound profile' of today's charts, or None if nothing could be measured."""
    tracks = _chart()[:limit]
    rows, notes = [], []
    for k, t in enumerate(tracks):
        path = None
        try:
            path = _download(t["preview"], ".m4a" if ".m4a" in t["preview"] else ".mp3")
            y = analyze.decode(path, 30)
            p = analyze.profile(y)
            rows.append(dict(title=t["title"], artist=t["artist"], **p))
            if k < describe_n:
                d = describe(path)
                if d:
                    notes.append(d)
        except Exception:
            pass
        finally:
            if path and os.path.exists(path):
                os.remove(path)
    if len(rows) < 4:
        return None
    med = lambda key: float(statistics.median(r[key] for r in rows))
    return dict(n=len(rows), bpm=round(med("bpm")), energy=round(med("energy"), 3), brightness=round(med("brightness")),
                onset_rate=round(med("onset_rate"), 2), minor_share=round(sum(r["mode"] == "minor" for r in rows) / len(rows), 2),
                descriptions=notes, top=[dict(title=r["title"], artist=r["artist"], bpm=r["bpm"]) for r in rows[:5]])
