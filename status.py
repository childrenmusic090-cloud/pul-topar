"""status.py - writes status.json: ready-made Uzbek texts for every Telegram command.
The instant Cloudflare Worker (worker/worker.js) just reads this file, so replies need no Python and no waiting."""
import json, os
import control, tgbot, llm

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "status.json")

def _body(text):
    return text.split("\n", 1)[1] if "\n" in text else ""

def build():
    return {"generated": control.now_iso(), "status": _body(tgbot.cmd_status()), "next": tgbot.cmd_next(),
            "stats": tgbot.cmd_stats(), "last": tgbot.cmd_last(), "ai": llm.status_text(), "help": tgbot.HELP}

def write():
    with open(PATH, "w") as f:
        json.dump(build(), f, ensure_ascii=False, indent=1)
