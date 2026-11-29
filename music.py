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

URL = "https://api.jamendo.com/v3.0/tracks/"

def _fetch_jamendo(genre):
    """Tries several query variants until one returns tracks; keeps only CC BY / CC0.
    Prints what Jamendo answered so problems are visible in the GitHub log."""
    if not config.JAMENDO_CLIENT_ID:
        print("[music] JAMENDO_CLIENT_ID is EMPTY - check the GitHub secret")
        return 0
    off = random.choice([0, 0, 200, 400])
    variants = [
        ("tags+popular", dict(tags=genre, order="popularity_month", offset=off)),
        ("tags only", dict(tags=genre)),
    ]
    added, seen_lic = 0, {}
    for name, extra in variants:
        params = dict(client_id=config.JAMENDO_CLIENT_ID, format="json", limit=200)
        params.update(extra)
        label = genre
        try:
            r = requests.get(URL, params=params, timeout=30)
            j = r.json()
        except Exception as e:
            print(f"[music] {name}: request/JSON failed: {e}")
            continue
        hd = j.get("headers", {}) if isinstance(j, dict) else {}
        info = {k: v for k, v in hd.items() if k in ("status", "code", "error_message", "warnings", "results_count")}
        results = j.get("results", []) if isinstance(j, dict) else []
        print(f"[music] variant '{name}': HTTP {r.status_code}, results={len(results)}, headers={info}")
        if not results:
            continue
        rej_lic = rej_other = 0
        for t in results:
            url = t.get("audiodownload") or t.get("audio")
            lic = _license_ok(t.get("license_ccurl"))
            if not lic:
                rej_lic += 1
                key = (t.get("license_ccurl") or "none").split("/licenses/")[-1]
                seen_lic[key] = seen_lic.get(key, 0) + 1
                continue
            if not url or not (25 <= int(t.get("duration", 0)) <= 400):
                rej_other += 1
                continue
            db.add_track(dict(id=f"jamendo:{t['id']}", source="jamendo", title=t["name"],
                              artist=t["artist_name"], license=lic, page=t.get("shareurl", ""),
                              audio_url=url, genre=label))
            added += 1
        print(f"[music]   -> rejected by license {rej_lic}, other {rej_other}, usable {added}")
        if added:
            break
    if added == 0:
        print("[music] NO usable tracks from Jamendo.", "Licenses seen:" if seen_lic else "",
              dict(list(seen_lic.items())[:6]) if seen_lic else "")
    return added

# NOTE: source="jamendo" is used for every remote CC source below. It only means
# "remote CC-licensed track -> credit line is added to the description".
HEAD = {"User-Agent": "pul-topar/1.0 (music automation)"}

def _fetch_openverse(genre):
    """Openverse audio search (CC BY / CC0 only). No key needed."""
    try:
        r = requests.get("https://api.openverse.org/v1/audio/", headers=HEAD, timeout=40, params=dict(
            q=genre, license="by,cc0", page_size=20, page=random.randint(1, 3)))
        j = r.json()
    except Exception as e:
        print(f"[music] openverse failed: {e}")
        return 0
    results = j.get("results", []) if isinstance(j, dict) else []
    print(f"[music] openverse genre={genre}: HTTP {r.status_code}, results={len(results)}")
    added = 0
    for t in results:
        lic = (t.get("license") or "").lower()
        if lic not in ("by", "cc0", "pdm") or not t.get("url"):
            continue
        d = t.get("duration")
        if d and not (25000 <= int(d) <= 420000):
            continue
        name = "CC0" if lic in ("cc0", "pdm") else f"CC BY {t.get('license_version') or ''}".strip()
        db.add_track(dict(id=f"openverse:{t['id']}", source="jamendo", title=t.get("title") or "Untitled",
                          artist=t.get("creator") or "Unknown", license=name,
                          page=t.get("foreign_landing_url") or t.get("url"),
                          audio_url=t["url"], genre=genre))
        added += 1
    print(f"[music]   -> openverse usable {added}")
    return added

CCM_TAGS = {"lofi": "chill,instrumental", "chillout": "chill", "ambient": "ambient", "piano": "piano"}

def _fetch_ccmixter(genre):
    """ccMixter API (CC BY / CC0 only). No key needed."""
    try:
        r = requests.get("https://ccmixter.org/api/query", headers=HEAD, timeout=40, params=dict(
            f="json", tags=CCM_TAGS.get(genre, genre), limit=50, sort="rank", offset=random.choice([0, 0, 50])))
        j = r.json()
    except Exception as e:
        print(f"[music] ccmixter failed: {e}")
        return 0
    items = j if isinstance(j, list) else []
    print(f"[music] ccmixter genre={genre}: HTTP {r.status_code}, results={len(items)}")
    added = 0
    for t in items:
        lu = (t.get("license_url") or "").lower()
        lic = "CC0" if "publicdomain/zero" in lu else ("CC BY" if "/licenses/by/" in lu else None)
        files = t.get("files") or []
        url = files[0].get("download_url") if files else None
        if not lic or not url or not url.lower().endswith((".mp3", ".ogg", ".wav", ".flac")):
            continue
        db.add_track(dict(id=f"ccmixter:{t.get('upload_id')}", source="jamendo", title=t.get("upload_name") or "Untitled",
                          artist=t.get("user_name") or "Unknown", license=lic,
                          page=t.get("file_page_url") or "", audio_url=url, genre=genre))
        added += 1
    print(f"[music]   -> ccmixter usable {added}")
    return added

def _fetch_remote(genre):
    n = _fetch_jamendo(genre)
    if n == 0:
        n = _fetch_openverse(genre)
    if n == 0:
        n = _fetch_ccmixter(genre)
    return n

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
    others = [g for g in config.GENRES if g != genre]
    random.shuffle(others)
    for g in [genre] + others[:2]:
        for pool in (g, "any", "local"):
            cands = db.available_tracks(pool)
            random.shuffle(cands)
            for t in cands[:5]:
                path = _materialize(t)
                if path:
                    return t, path
        try:
            _fetch_remote(g)
        except Exception as e:
            print("[music] jamendo error:", e)
            continue
        for pool in (g, "any"):
            cands = db.available_tracks(pool)
            random.shuffle(cands)
            for t in cands[:5]:
                path = _materialize(t)
                if path:
                    return t, path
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
