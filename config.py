import os

def env(key, default=""):
    return os.environ.get(key, default).strip()

# --- Limits ---------------------------------------------------------------
MAX_TRACK_USES = 2                         # one track -> at most 2 videos
YT_DAILY_CAP = int(env("YT_DAILY_CAP", "4"))     # 3 Shorts + 1 long mix slot; quality > quantity
IG_DAILY_CAP = int(env("IG_DAILY_CAP", "3"))     # Instagram allows 100/day; 3 good ones beat 25 weak ones
VIDEO_MIN_SEC = 20
VIDEO_MAX_SEC = 40

# --- Keys (set as GitHub Secrets) -------------------------------------------
JAMENDO_CLIENT_ID = env("JAMENDO_CLIENT_ID")
YOUTUBE_API_KEY = env("YOUTUBE_API_KEY")          # for trend research + stats (read-only)
YT_CLIENT_ID = env("YT_CLIENT_ID")
YT_CLIENT_SECRET = env("YT_CLIENT_SECRET")
YT_REFRESH_TOKEN = env("YT_REFRESH_TOKEN")
IG_USER_ID = env("IG_USER_ID")
IG_ACCESS_TOKEN = env("IG_ACCESS_TOKEN")
GEMINI_API_KEY = env("GEMINI_API_KEY")
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-2.0-flash")
GROQ_API_KEY = env("GROQ_API_KEY")
GROQ_MODEL = env("GROQ_MODEL", "llama-3.3-70b-versatile")

GRAPH = "https://graph.facebook.com/v21.0"

# ONE niche per channel builds a loyal audience (YouTube recommends by audience, not by random mix).
# Change via env NICHE_GENRES, e.g. "phonk,trap" or "lofi,chillout,ambient,piano".
GENRES = [g.strip() for g in env("NICHE_GENRES", "lofi,chillhop,ambient,phonk,synthwave").split(",") if g.strip()]

def yt_enabled():
    return bool(YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN)

def ig_enabled():
    return bool(IG_USER_ID and IG_ACCESS_TOKEN)

# --- Long-video mode -----------------------------------------------------------
LONG_MIN_SEC = 90          # shorter tracks are skipped in long mode
LONG_MAX_SEC = 360         # longer tracks are cut (with fade-out) at 6 minutes
# Candidate publish hours (UTC). The bot learns which hour gets the most views.
PUBLISH_HOURS_UTC = [13, 15, 17, 19, 21, 23]

ARTIST_NAME = env("ARTIST_NAME", "PUL TOPAR")     # shown as the artist of the original (AI-composed) tracks

LOCAL_UTC_OFFSET = int(env("LOCAL_UTC_OFFSET", "5"))   # only for showing times in Telegram (Tashkent = UTC+5)

# --- Music engine / delivery --------------------------------------------------------
LYRIA_MODEL = env("LYRIA_MODEL", "lyria-3.5")      # Gemini API music model (paid: ~$0.08 per full song, no free tier)
USE_LYRIA = env("USE_LYRIA", "auto")               # "auto": try Lyria when a Gemini key exists, else built-in composer; "0": never
TG_SEND_VIDEOS = env("TG_SEND_VIDEOS", "1")        # "1": also send the finished videos to Telegram (manual-upload safety net)

LONG_WEEKDAY = int(env("LONG_WEEKDAY", "6"))        # 0=Mon ... 6=Sun: the ONE long video per week is made on this day (UTC)

# --- extra free AI providers (all optional; the more keys, the more reliable and the lighter the load on each) ---
MISTRAL_API_KEY = env("MISTRAL_API_KEY")
MISTRAL_MODEL = env("MISTRAL_MODEL", "mistral-small-latest")
OPENROUTER_API_KEY = env("OPENROUTER_API_KEY")
OPENROUTER_MODEL = env("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
CEREBRAS_API_KEY = env("CEREBRAS_API_KEY")
CEREBRAS_MODEL = env("CEREBRAS_MODEL", "llama-3.3-70b")
PEXELS_API_KEY = env("PEXELS_API_KEY")             # free stock footage for richer backgrounds (optional)

MARBLE_SHARE = float(env("MARBLE_SHARE", "0.7"))     # share of weekday Shorts made in the marble-run format (vidIQ: it is breaking out now)
FORCE_MARBLE = env("FORCE_MARBLE", "0")              # "1" = always (tests)
