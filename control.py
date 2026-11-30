"""Small shared state files (committed to the repo): pause switch + last run report."""
import os, json, datetime
import config

BASE = os.path.dirname(os.path.abspath(__file__))
CONTROL_PATH = os.path.join(BASE, "control.json")
LAST_PATH = os.path.join(BASE, "last_run.json")
TG_STATE_PATH = os.path.join(BASE, "tg_state.json")

def _load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default

def _save(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=1)

def is_paused():
    return bool(_load(CONTROL_PATH, {}).get("paused"))

def set_paused(v):
    _save(CONTROL_PATH, {"paused": bool(v), "changed": now_iso()})

def record_run(mode, status, summary=""):
    _save(LAST_PATH, {"time": now_iso(), "mode": mode, "status": status, "summary": summary[:600]})

def load_last():
    return _load(LAST_PATH, None)

def load_tg_state():
    return _load(TG_STATE_PATH, {})

def save_tg_state(d):
    _save(TG_STATE_PATH, d)

def now_iso():
    return datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

def parse_iso(s):
    return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")

def fmt_local(iso):
    """'2026-12-01T15:00:00Z' -> '01.12 20:00 (Toshkent) / 15:00 UTC'"""
    try:
        dt = parse_iso(iso)
    except Exception:
        return str(iso)
    loc = dt + datetime.timedelta(hours=config.LOCAL_UTC_OFFSET)
    return f"{loc:%d.%m %H:%M} (Toshkent) / {dt:%H:%M} UTC"
