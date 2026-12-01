"""Send a Telegram message. Used by the bot (run summaries, errors) and by the workflow (failure alert).
Secrets are redacted from every message before it is sent."""
import os, sys, requests

SECRET_VARS = ("TELEGRAM_BOT_TOKEN", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN", "YT_CLIENT_ID", "IG_ACCESS_TOKEN",
               "YOUTUBE_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY", "JAMENDO_CLIENT_ID", "GH_TOKEN")

def redact(text):
    for k in SECRET_VARS:
        v = os.environ.get(k, "").strip()
        if len(v) > 6:
            text = text.replace(v, "***")
    return text

def send(text, chat_id=None):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = (chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not chat:
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=20,
                          data={"chat_id": chat, "text": redact(str(text))[:4000], "disable_web_page_preview": "true"})
        return r.status_code == 200
    except Exception:
        return False          # never print the exception: its text can contain the bot token

def send_video(path, caption="", chat_id=None):
    """True = sent, 'too_big' = over Telegram's 50 MB bot limit, False = failed."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = (chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not chat:
        return False
    try:
        if os.path.getsize(path) > 49 * 1024 * 1024:
            return "too_big"
        with open(path, "rb") as f:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendVideo", timeout=300,
                              data={"chat_id": chat, "caption": redact(caption)[:1000], "supports_streaming": "true"},
                              files={"video": f})
        return r.status_code == 200
    except Exception:
        return False

if __name__ == "__main__":
    send(" ".join(sys.argv[1:]))
