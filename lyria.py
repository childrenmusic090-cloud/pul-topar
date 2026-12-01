"""Gemini API music generation (Lyria). PAID: no free tier (about $0.08 per full song at the time of writing).
Called with the REST 'interactions' endpoint described in Google's docs. Any failure raises, and main.py then
falls back to the built-in composer, so a missing/unbilled key never stops the bot."""
import base64, requests
import config

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"

def generate(prompt, out_path, timeout=420):
    if not config.GEMINI_API_KEY:
        raise RuntimeError("no GEMINI_API_KEY")
    models = []
    for m in (config.LYRIA_MODEL, "lyria-3-pro-preview", "lyria-3-clip-preview"):
        if m and m not in models:
            models.append(m)
    errors = []
    for model in models:
        try:
            r = requests.post(URL, timeout=timeout, json={"model": model, "input": prompt}, headers={
                "Content-Type": "application/json", "Api-Revision": "2026-05-20", "x-goog-api-key": config.GEMINI_API_KEY})
        except Exception as e:
            errors.append(f"{model}: {type(e).__name__}")
            continue
        if r.status_code != 200:
            errors.append(f"{model}: HTTP {r.status_code} {r.text[:140]}")
            if r.status_code in (401, 403, 429):      # key / billing / quota problem: other models fail the same way
                break
            continue
        audio = None
        try:
            for step in r.json().get("steps", []):
                if step.get("type") == "model_output":
                    for blk in step.get("content", []):
                        if blk.get("type") == "audio" and blk.get("data"):
                            audio = base64.b64decode(blk["data"])
        except Exception:
            pass
        if not audio or len(audio) < 20000:
            errors.append(f"{model}: no audio in the answer")
            continue
        with open(out_path, "wb") as f:
            f.write(audio)
        return model
    raise RuntimeError(" | ".join(errors)[:400])
