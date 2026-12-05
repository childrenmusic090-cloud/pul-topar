"""llm.py - the bot never depends on ONE AI. Five free providers share the work:
   gemini, groq, mistral, openrouter, cerebras. Every call picks a provider by preference WEIGHT (so the load is spread),
   skips providers that are cooling down after a failure (429 = 3 h, 5xx = 10 min, bad key = 24 h), and falls through
   to the next one. Results/failures are stored in the database and shown by /ai and in the daily report.
   If every provider fails the callers fall back to built-in templates, so the pipeline never stops."""
import json, re, time, random, requests
import config, db

TASK_PREFS = {
    "caption": ["groq", "mistral", "cerebras", "gemini", "openrouter"],     # short, fast jobs
    "brief":   ["gemini", "mistral", "openrouter", "groq", "cerebras"],     # longer creative job
    "generic": ["gemini", "groq", "mistral", "cerebras", "openrouter"],
}
WEIGHTS = [4, 3, 2, 1.5, 1]

def _compat(url, key, model, prompt, extra_headers=None):
    body = {"model": model, "temperature": 1.0, "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"}}
    h = {"Authorization": f"Bearer {key}", **(extra_headers or {})}
    r = requests.post(url, json=body, headers=h, timeout=45)
    if r.status_code == 400:                                   # some models do not support json mode
        body.pop("response_format")
        r = requests.post(url, json=body, headers=h, timeout=45)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:120]}")
    return r.json()["choices"][0]["message"]["content"]

def _gemini(p):
    import captions
    return captions._gemini(p)

def _groq(p):
    import captions
    return captions._groq(p)

PROVIDERS = {
    "gemini": (lambda: config.GEMINI_API_KEY, _gemini),
    "groq": (lambda: config.GROQ_API_KEY, _groq),
    "mistral": (lambda: config.MISTRAL_API_KEY, lambda p: _compat("https://api.mistral.ai/v1/chat/completions", config.MISTRAL_API_KEY, config.MISTRAL_MODEL, p)),
    "openrouter": (lambda: config.OPENROUTER_API_KEY, lambda p: _compat("https://openrouter.ai/api/v1/chat/completions", config.OPENROUTER_API_KEY, config.OPENROUTER_MODEL, p, {"X-Title": "pul-topar"})),
    "cerebras": (lambda: config.CEREBRAS_API_KEY, lambda p: _compat("https://api.cerebras.ai/v1/chat/completions", config.CEREBRAS_API_KEY, config.CEREBRAS_MODEL, p)),
}

def _parse(txt):
    txt = re.sub(r"^```(?:json)?|```$", "", (txt or "").strip(), flags=re.M).strip()
    try:
        return json.loads(txt)
    except Exception:
        m = re.search(r"\{.*\}", txt, flags=re.S)
        if m:
            return json.loads(m.group(0))
        raise

def _cooldown(err):
    e = str(err)
    if "429" in e or "quota" in e.lower() or "rate" in e.lower():
        return 3 * 3600
    if "401" in e or "403" in e or "invalid" in e.lower() and "key" in e.lower():
        return 24 * 3600
    return 10 * 60

def order_for(task, rnd=random):
    """Available providers, chosen by weighted draw WITHOUT replacement so every provider gets work."""
    now = time.time()
    cool = {r["provider"]: r["cooldown_until"] for r in db.llm_rows()}
    prefs = [p for p in TASK_PREFS.get(task, TASK_PREFS["generic"]) if PROVIDERS[p][0]() and cool.get(p, 0) < now]
    out, pool = [], list(zip(prefs, WEIGHTS))
    while pool:
        pick = rnd.choices(range(len(pool)), weights=[w for _, w in pool], k=1)[0]
        out.append(pool.pop(pick)[0])
    return out

def ask_json(prompt, task="generic"):
    """Returns (dict, provider_name) or (None, None)."""
    for name in order_for(task):
        try:
            data = _parse(PROVIDERS[name][1](prompt))
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
            db.llm_record(name, True)
            return data, name
        except Exception as e:
            msg = str(e)
            for key in (config.GEMINI_API_KEY, config.GROQ_API_KEY, config.MISTRAL_API_KEY, config.OPENROUTER_API_KEY, config.CEREBRAS_API_KEY):
                if key and len(key) > 6:
                    msg = msg.replace(key, "***")
            db.llm_record(name, False, msg, _cooldown(msg))
            print(f"[llm] {name} failed ({task}): {msg[:100]}")
    return None, None

def status_text():
    rows = db.llm_rows()
    if not rows:
        return "🤖 AI statistikasi hali yo'q."
    now = time.time()
    names = {"gemini": "Gemini", "groq": "Groq", "mistral": "Mistral", "openrouter": "OpenRouter", "cerebras": "Cerebras"}
    lines = ["🤖 AI provayderlar (yuk taqsimoti):"]
    for r in rows:
        state = "⏳ dam olmoqda" if r["cooldown_until"] > now else "✅ tayyor"
        err = f" | oxirgi xato: {r['last_error'][:40]}" if r["last_error"] and r["cooldown_until"] > now else ""
        lines.append(f"• {names.get(r['provider'], r['provider'])}: {r['ok']} ta muvaffaqiyat, {r['fail']} ta xato, {state}{err}")
    have = [names[p] for p in PROVIDERS if PROVIDERS[p][0]()]
    lines.append("Kalitlari bor: " + (", ".join(have) or "yo'q"))
    return "\n".join(lines)
