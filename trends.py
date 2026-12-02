"""Daily trend research from YouTube (read-only). Costs ~101 API units/day.
We only learn *styles, genres and hashtags* - never copy titles or content."""
import re, datetime, collections, random, requests
import config, db

API = "https://www.googleapis.com/youtube/v3"
KEYWORDS = ["slowed", "reverb", "sped up", "nightcore", "phonk", "drift", "lofi", "chill", "study", "rain", "night", "drive",
            "gym", "workout", "sad", "aesthetic", "dark", "ambient", "synthwave", "retrowave", "vaporwave", "trap", "drill",
            "hyperpop", "afro", "house", "edm", "bass", "piano", "jazz", "cinematic", "epic", "dreamy", "relax", "sleep", "focus"]
SYN = {"retrowave": "synthwave", "vaporwave": "synthwave", "drift": "phonk", "chill": "chillhop", "relax": "ambient", "sleep": "ambient"}
DEFAULT = {
    "hashtags": ["#shorts", "#music", "#lofi", "#chill", "#vibes", "#nightdrive", "#study", "#relax"],
    "title_samples": ["Late Night Drive Vibes", "Study With Me Beat", "Calm Mind Music"],
    "genre_mentions": {},
    "keywords": {},
}

def _fetch():
    if not config.YOUTUBE_API_KEY:
        return None
    after = (datetime.datetime.utcnow() - datetime.timedelta(days=7)).strftime("%Y-%m-%dT00:00:00Z")
    r = requests.get(f"{API}/search", params=dict(
        part="id", type="video", q="music shorts", order="viewCount", maxResults=30,
        videoDuration="short", publishedAfter=after, relevanceLanguage="en",
        regionCode="US", videoCategoryId="10", key=config.YOUTUBE_API_KEY), timeout=30)
    r.raise_for_status()
    ids = [i["id"]["videoId"] for i in r.json().get("items", [])]
    if not ids:
        return None
    r = requests.get(f"{API}/videos", params=dict(
        part="snippet,statistics", id=",".join(ids), key=config.YOUTUBE_API_KEY), timeout=30)
    r.raise_for_status()
    tags, titles, genres, kw = collections.Counter(), [], collections.Counter(), collections.Counter()
    for v in r.json().get("items", []):
        sn = v["snippet"]
        text = f"{sn.get('title','')} {sn.get('description','')} {' '.join(sn.get('tags', []))}".lower()
        for h in re.findall(r"#\w+", text):
            tags[h] += 1
        for g in config.GENRES:
            if g in text:
                genres[g] += 1
        for k in KEYWORDS:
            if k in text:
                kw[k] += 1
                if SYN.get(k) in config.GENRES:
                    genres[SYN[k]] += 1
        titles.append(sn.get("title", ""))
    return {"hashtags": [h for h, _ in tags.most_common(20)] or DEFAULT["hashtags"],
            "title_samples": titles[:12],
            "genre_mentions": dict(genres),
            "keywords": dict(kw.most_common(14))}

def get_trends():
    day = db.today()
    cached = db.get_trend(day)
    if cached:
        return cached
    try:
        data = dict(_fetch() or DEFAULT)
    except Exception as e:
        print("[trends] failed, using defaults:", e)
        data = dict(DEFAULT)
    try:                                   # what do today's top tracks actually SOUND like?
        import trendsound
        data["sound"] = trendsound.measure()
        print("[trends] sound profile:", {k: v for k, v in (data["sound"] or {}).items() if k not in ("top", "descriptions")})
    except Exception as e:
        print("[trends] sound analysis skipped:", str(e)[:100])
        data["sound"] = None
    db.save_trend(day, data)
    return data

def choose_genre(trend):
    """Weighted random: YouTube trend mentions + our own past performance."""
    perf = db.genre_scores()
    weights = []
    for g in config.GENRES:
        w = 1.0 + trend.get("genre_mentions", {}).get(g, 0) + (perf.get(g, 0) ** 0.5) / 5
        weights.append(w)
    return random.choices(config.GENRES, weights=weights, k=1)[0]
