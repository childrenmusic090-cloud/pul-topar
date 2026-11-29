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
        ("tags+popular+dl", dict(tags=genre, order="popularity_month", audiodlallowed="true", offset=off)),
        ("tags+popular", dict(tags=genre, order="popularity_month", offset=off)),
        ("tags only", dict(tags=genre)),
        ("fuzzytags", dict(fuzzytags=genre, order="popularity_total")),
        ("any-genre popular", dict(order="popularity_month", audiodlallowed="true")),
    ]
    added, seen_lic = 0, {}
    for name, extra in variants:
        params = dict(client_id=config.JAMENDO_CLIENT_ID, format="json", limit=200)
        params.update(extra)
        label = "any" if name.startswith("any") else genre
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
            _fetch_jamendo(g)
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
