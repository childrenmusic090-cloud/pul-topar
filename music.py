"""Music sources with safe licenses only.
1) Jamendo API: only CC BY / CC0 tracks (no NC, no ND, no SA) -> commercial use + editing allowed.
2) music_library/ folder: any files you add yourself (you are responsible for their license)."""
import os, random, glob, requests, hashlib
import config, db

TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tmp")
LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "music_library")
os.makedirs(TMP, exist_ok=True)

def _license_ok(url):
    u = (url or "").lower()
    if "publicdomain/zero" in u:
        return "CC0"
    if "/licenses/by/" in u:
        return "CC BY " + (u.rstrip("/").split("/")[-1] or "")
    return None

def _fetch_jamendo(genre):
    if not config.JAMENDO_CLIENT_ID:
        return 0
    r = requests.get("https://api.jamendo.com/v3.0/tracks/", timeout=30, params=dict(
        client_id=config.JAMENDO_CLIENT_ID, format="json", limit=50, tags=genre,
        order="popularity_month", audioformat="mp32", audiodownload_allowed="true",
        offset=random.randint(0, 150)))
    r.raise_for_status()
    added = 0
    for t in r.json().get("results", []):
        lic = _license_ok(t.get("license_ccurl"))
        url = t.get("audiodownload") or t.get("audio")
        if not lic or not url or not (25 <= int(t.get("duration", 0)) <= 400):
            continue
        db.add_track(dict(id=f"jamendo:{t['id']}", source="jamendo", title=t["name"],
                          artist=t["artist_name"], license=lic, page=t.get("shareurl", ""),
                          audio_url=url, genre=genre))
        added += 1
    return added

def _scan_local():
    for p in glob.glob(os.path.join(LIB, "*")):
        if p.lower().endswith((".mp3", ".wav", ".m4a", ".ogg", ".flac")):
            name = os.path.splitext(os.path.basename(p))[0]
            db.add_track(dict(id=f"local:{os.path.basename(p)}", source="local", title=name,
                              artist="", license="user-provided", page="", audio_url=p,
                              genre="local"))

def pick_track(genre):
    """Returns (track_dict, local_audio_path) or (None, None)."""
    _scan_local()
    pools = [genre, "local"]
    random.shuffle(pools)
    for attempt in range(3):
        for g in pools:
            cands = db.available_tracks(g)
            if cands:
                t = random.choice(cands)
                path = _materialize(t)
                if path:
                    return t, path
        try:
            if _fetch_jamendo(genre) == 0 and attempt >= 1:
                break
        except Exception as e:
            print("[music] jamendo error:", e)
            break
    return None, None

def _materialize(t):
    if t["source"] == "local":
        return t["audio_url"] if os.path.exists(t["audio_url"]) else None
    path = os.path.join(TMP, hashlib.md5(t["id"].encode()).hexdigest() + ".mp3")
    if os.path.exists(path):
        return path
    try:
        r = requests.get(t["audio_url"], timeout=120)
        r.raise_for_status()
        with open(path, "wb") as f:
            f.write(r.content)
        return path
    except Exception as e:
        print("[music] download failed:", e)
        db.bump_use(t["id"], 2)   # burn broken track
        return None
