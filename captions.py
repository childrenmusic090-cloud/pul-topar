"""English title / hook / hashtags. Tries Gemini, then Groq (both have free tiers),
then falls back to built-in templates so the pipeline never stops."""
import json, random, re, requests
import config

HOOK_TITLES = ["This beat hits different at 3 AM", "POV: you finally have nowhere to be", "Play this when you cannot sleep",
               "Your brain needs this 30 seconds", "The rain made this beat", "Turn this up and forget the day",
               "I made this for the last bus home", "Headphones on, world off"]
MOODS = ["Late Night", "Rainy Day", "Midnight", "Sunset", "Deep Focus", "Calm", "Dreamy", "Golden Hour"]
USES = ["Drive", "Study", "Workout", "Chill", "Sleep", "Focus", "Walk", "Vibes"]

def _prompt(track, genre, trend):
    return f"""You write metadata for a short vertical music video (YouTube Shorts / Instagram Reels).
Track genre: {genre}. Track title: "{track['title']}".
Currently popular hashtags: {', '.join(trend.get('hashtags', [])[:12])}.
Examples of popular title styles (do NOT copy them): {' | '.join(trend.get('title_samples', [])[:6])}.
Rules: English only. Original wording. Never name or imitate real artists or famous songs. AVOID the boring pattern "<Mood> <Genre> for <Activity>". Use a curiosity or emotion hook instead (for example: "This beat hits different at 3 AM", "POV: it is raining and you have nowhere to be", "Play this when you cannot sleep").
Return ONLY JSON: {{"title": "<=65 chars, catchy, may include 1 emoji", "hook": "<=28 chars text shown on video",
"hashtags": ["#shorts", ... 6-8 relevant hashtags]}}"""

_CACHE = {}

def _gemini_model():
    """Ask Google which models this key can use, instead of trusting a hard-coded name."""
    if "m" in _CACHE:
        return _CACHE["m"]
    model = config.GEMINI_MODEL
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                         params={"key": config.GEMINI_API_KEY, "pageSize": 200}, timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        names = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
        bad = ("image", "tts", "embed", "live", "audio", "vision", "robotics", "computer",
               "learnlm", "gemma", "aqa", "veo", "imagen", "native")
        good = [n for n in names if not any(x in n for x in bad)]
        flash = [n for n in good if "flash" in n and "lite" not in n]
        stable = [n for n in flash if "preview" not in n and "exp" not in n]
        pool = stable or flash or [n for n in good if "flash" in n] or good
        def ver(n):
            m = re.search(r"(\d+(?:\.\d+)?)", n)
            return float(m.group(1)) if m else 0.0
        if pool:
            model = max(pool, key=ver)
        print(f"[captions] Gemini models available: {len(names)}; using: {model}")
    except Exception as e:
        print(f"[captions] could not list Gemini models ({e}); trying {model}")
    _CACHE["m"] = model
    return model

def _gemini(p):
    model = _gemini_model()
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        params={"key": config.GEMINI_API_KEY}, timeout=40,
        json={"contents": [{"parts": [{"text": p}]}],
              "generationConfig": {"temperature": 1.0, "responseMimeType": "application/json"}})
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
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
    title = random.choice(HOOK_TITLES) if random.random() < 0.7 else f"{random.choice(MOODS)} {genre.title()} for {random.choice(USES)}"
    tags = ["#shorts", "#music", f"#{genre}"] + random.sample(trend.get("hashtags", []), k=min(4, len(trend.get("hashtags", []))))
    return {"title": title, "hook": title[:28], "hashtags": tags}

def make_caption(track, genre, trend):
    p = _prompt(track, genre, trend)
    import llm
    data, prov = llm.ask_json(p, "caption")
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
    return {"title": title, "hook": str(data.get("hook", title))[:28], "hashtags": uniq, "llm": prov}

def build_description(cap, track, extra=""):
    credit = ""
    if track.get("source") == "ai":
        credit = "\n\nMusic: original track composed with software for this channel."
    if track.get("source") == "jamendo":
        credit = (f"\n\nMusic: \"{track['title']}\" by {track['artist']}\n"
                  f"License: {track['license']}\nSource: {track['page']}")
    extra = f"\n\n{extra}" if extra else ""
    return f"{cap['title']}{extra}\n\n{' '.join(cap['hashtags'])}{credit}"


def long_title(cap, track):
    if track.get("source") == "ai":
        t = cap["title"]
        return (t + " (Full Track)")[:100] if len(t) <= 85 else t[:100]
    t = f"{cap['title']} | {track['title']}"
    if track.get("artist"):
        t += f" - {track['artist']}"
    return t[:100]

def build_description_long(cap, track):
    tags = " ".join(h for h in cap["hashtags"] if h.lower() != "#shorts")
    credit = ""
    if track.get("source") == "ai":
        credit = "\n\nMusic: original track composed with software for this channel."
    if track.get("source") == "jamendo":      # every remote CC source needs attribution
        credit = (f"\n\nMusic: \"{track['title']}\" by {track['artist']}\n"
                  f"License: {track['license']}\nSource: {track['page']}")
    return (f"{cap['title']}\n\n"
            "New music every day - subscribe so you never miss the next one.\n"
            "If you like this track, hit the like button and tell us in the comments where you are listening from.\n\n"
            f"{tags}{credit}\n\nVisuals: original audio-reactive visualizer.")


MARBLE_TITLES = ["#SoundExperiment Can a tiny ball play a whole song?", "#Satisfying This marble run writes its own melody",
                 "#ASMR Every bounce is a note", "#SoundExperiment Music made only by falling", "#Satisfying Watch the ball find every note",
                 "#ASMR The most satisfying xylophone you will see today", "#SoundExperiment What if gravity was the musician?"]

def make_caption_marble(trend):
    """Title/hashtags for the 'marble run' format. Viral titles there start with ONE hashtag + a curiosity sentence."""
    import llm
    p = ("You write metadata for a viral 'satisfying marble run music' YouTube Short: a ball bounces over colourful xylophone "
         "bars and every hit is a note of the tune. Titles that work in this format look like: '#SoundExperiment <curiosity sentence>', "
         "'#Satisfying <sentence>', '#ASMR <sentence>'. Write an ORIGINAL title (do not copy any existing video): ONE hashtag first, "
         "then a curiosity sentence, max 70 characters, English. Return ONLY JSON: "
         '{"title":"...","hook":"<=24 chars shown on the video","hashtags":["#SoundExperiment","#ASMR","#Satisfying","#Xylophone","#Shorts","plus 2 more"]}')
    data, prov = llm.ask_json(p, "caption")
    data = data or {}
    title = str(data.get("title", "")).strip()
    if not title.startswith("#") or len(title) < 12:
        title = random.choice(MARBLE_TITLES)
    tags = [t if t.startswith("#") else "#" + t for t in data.get("hashtags", [])][:8]
    for must in ("#SoundExperiment", "#ASMR", "#Satisfying", "#Xylophone", "#Shorts"):
        if must.lower() not in [t.lower() for t in tags]:
            tags.append(must)
    seen, uniq = set(), []
    for t in tags:
        if t.lower() not in seen:
            seen.add(t.lower()); uniq.append(t)
    return {"title": title[:90], "hook": str(data.get("hook", "Every bounce is a note"))[:24], "hashtags": uniq[:9], "llm": prov}
