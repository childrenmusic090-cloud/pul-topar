"""stock.py - free stock footage from the Pexels API (free key) as a rich, moving background.
Pexels licence: free for commercial use, no attribution needed (we credit the author anyway). The footage is graded to the
music's colour, lit by bass, and combined with our overlays, camera moves and equaliser - never used as it is."""
import os, random, requests
import config

QUERIES = {
    "lofi": ["rain on window night", "city night rain", "cozy room night", "rainy street night lights"],
    "chillhop": ["sunset beach waves", "golden hour city", "palm trees sunset", "ocean sunset"],
    "ambient": ["northern lights", "foggy forest", "milky way stars", "clouds sunrise"],
    "phonk": ["night car neon", "dark city street neon", "night highway lights", "neon rain city"],
    "synthwave": ["neon lights city night", "retro neon lights", "highway night lights", "futuristic city night"],
}

def fetch(genre, portrait, out_path, rnd=random):
    """Downloads one suitable clip. Returns dict(path, author, url) or None (the bot then uses a built-in scene)."""
    if not config.PEXELS_API_KEY:
        return None
    try:
        q = rnd.choice(QUERIES.get(genre, QUERIES["lofi"]))
        r = requests.get("https://api.pexels.com/videos/search", timeout=30, headers={"Authorization": config.PEXELS_API_KEY},
                         params={"query": q, "orientation": "portrait" if portrait else "landscape", "size": "medium", "per_page": 20})
        if r.status_code != 200:
            print(f"[stock] Pexels HTTP {r.status_code}")
            return None
        vids = [v for v in r.json().get("videos", []) if 6 <= v.get("duration", 0) <= 60]
        rnd.shuffle(vids)
        need_w = 720 if portrait else 1280
        for v in vids[:5]:
            files = sorted([f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= need_w],
                           key=lambda f: f["width"])
            if not files:
                continue
            d = requests.get(files[0]["link"], timeout=120, stream=True)
            if d.status_code != 200:
                continue
            size = 0
            with open(out_path, "wb") as fh:
                for chunk in d.iter_content(1 << 20):
                    size += len(chunk)
                    if size > 80 * 1024 * 1024:
                        break
                    fh.write(chunk)
            if 200_000 < size <= 80 * 1024 * 1024:
                return dict(path=out_path, author=(v.get("user") or {}).get("name", ""), url=v.get("url", ""), query=q)
    except Exception as e:
        print("[stock] failed:", type(e).__name__)
    return None
