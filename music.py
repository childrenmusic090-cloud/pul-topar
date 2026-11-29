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
    """Fetch up to 3 pages x 200 tracks; keep only CC BY / CC0. Prints a clear diagnosis."""
    if not config.JAMENDO_CLIENT_ID:
        print("[music] JAMENDO_CLIENT_ID is EMPTY - check the GitHub secret")
        return 0
    added, seen_lic = 0, {}
    offsets = random.sample([0, 200, 400, 600, 800], 3)
    for off in offsets:
        r = requests.get("https://api.jamendo.com/v3.0/tracks/", timeout=30, params=dict(
            client_id=config.JAMENDO_CLIENT_ID, format="json", limit=200, tags=genre,
            order="popularity_month", audioformat="mp32", audiodownload_allowed="true",
            offset=off))
        try:
            j = r.json()
        except Exception:
            print(f"[music] jamendo: HTTP {r.status_code}, answer is not JSON: {r.text[:150]}")
            continue
        hd = j.get("headers", {})
        if hd.get("status") != "success":
            print(f"[music] jamendo API error: HTTP {r.status_code} | {hd.get('error_message') or hd}")
            return 0
        results = j.get("results", [])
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
                              audio_url=url, genre=genre))
            added += 1
        print(f"[music] jamendo genre={genre} offset={off}: got {len(results)}, "
              f"rejected by license {rej_lic}, other {rej_other}, total usable so far {added}")
        if added >= 20:
            break
    if added == 0 and seen_lic:
        print("[music] licenses seen (all rejected):", dict(list(seen_lic.items())[:6]))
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
    others = [g for g in config.GENRES if g != genre]
    random.shuffle(others)
    for g in [genre] + others[:2]:
        for pool in (g, "local"):
            cands = db.available_tracks(pool)
            random.shuffle(cands)
            for t in cands[:5]:
                path = _materialize(t)
                if path:
                    return t, path
        try:
            _fetch_jamendo(g)
        except Exception as e:
            print("[music] jamendo error:", e)
            continue
        cands = db.available_tracks(g)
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
