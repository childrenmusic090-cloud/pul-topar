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

if __name__ == "__main__":
    send(" ".join(sys.argv[1:]))
