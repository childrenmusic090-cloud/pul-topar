"""English title / hook / hashtags. Tries Gemini, then Groq (both have free tiers),
then falls back to built-in templates so the pipeline never stops."""
import json, random, re, requests
import config

MOODS = ["Late Night", "Rainy Day", "Midnight", "Sunset", "Deep Focus", "Calm", "Dreamy", "Golden Hour"]
USES = ["Drive", "Study", "Workout", "Chill", "Sleep", "Focus", "Walk", "Vibes"]

def _prompt(track, genre, trend):
    return f"""You write metadata for a short vertical music video (YouTube Shorts / Instagram Reels).
Track genre: {genre}. Track title: "{track['title']}".
Currently popular hashtags: {', '.join(trend.get('hashtags', [])[:12])}.
Examples of popular title styles (do NOT copy them): {' | '.join(trend.get('title_samples', [])[:6])}.
Rules: English only. Original wording. Never name or imitate real artists or famous songs.
Return ONLY JSON: {{"title": "<=65 chars, catchy, may include 1 emoji", "hook": "<=28 chars text shown on video",
"hashtags": ["#shorts", ... 6-8 relevant hashtags]}}"""

def _gemini(p):
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent",
        params={"key": config.GEMINI_API_KEY}, timeout=40,
        json={"contents": [{"parts": [{"text": p}]}],
              "generationConfig": {"temperature": 1.0, "responseMimeType": "application/json"}})
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]

def _groq(p):
    r = requests.post("https://api.groq.com/openai/v1/chat/completions", timeout=40,
                      headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"},
                      json={"model": config.GROQ_MODEL, "temperature": 1.0,
                            "response_format": {"type": "json_object"},
                            "messages": [{"role": "user", "content": p}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]

def _template(track, genre, trend):
    title = f"{random.choice(MOODS)} {genre.title()} for {random.choice(USES)}"
    tags = ["#shorts", "#music", f"#{genre}"] + random.sample(trend.get("hashtags", []), k=min(4, len(trend.get("hashtags", []))))
    return {"title": title, "hook": title[:28], "hashtags": tags}

def make_caption(track, genre, trend):
    p = _prompt(track, genre, trend)
    data = None
    for fn, ok in ((_gemini, config.GEMINI_API_KEY), (_groq, config.GROQ_API_KEY)):
        if not ok:
            continue
        try:
            txt = re.sub(r"^```json|```$", "", fn(p).strip(), flags=re.M).strip()
            data = json.loads(txt)
            break
        except Exception as e:
            print(f"[captions] {fn.__name__} failed:", e)
    if not data:
        data = _template(track, genre, trend)
    title = str(data.get("title", "")).strip()[:90] or _template(track, genre, trend)["title"]
    tags = [t if t.startswith("#") else "#" + t for t in data.get("hashtags", [])][:8]
    for must in ("#shorts", "#music"):
        if must not in [t.lower() for t in tags]:
            tags.append(must)
    seen, uniq = set(), []
    for t in tags:
        if t.lower() not in seen:
            seen.add(t.lower()); uniq.append(t)
    tags = uniq
    return {"title": title, "hook": str(data.get("hook", title))[:28], "hashtags": tags}

def build_description(cap, track):
    credit = ""
    if track.get("source") == "jamendo":
        credit = (f"\n\nMusic: \"{track['title']}\" by {track['artist']}\n"
                  f"License: {track['license']}\nSource: {track['page']}")
    return f"{cap['title']}\n\n{' '.join(cap['hashtags'])}{credit}"
