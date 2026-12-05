"""Telegram remote control. Runs in GitHub Actions every ~5 minutes (no computer needed):
reads new messages from YOUR chat only, answers, and can pause/resume or trigger the main bot.
Commands: /status /next /stats /last /run /pause /resume /help"""
import os, sys, time, json, subprocess, datetime, requests
import config, db, control, notify

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
OWNER = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}"

HELP = ("🤖 PUL TOPAR boshqaruvi\n\n"
        "/status - bot holati, bugungi yuklashlar, keyingi rejalar\n"
        "/next - rejalashtirilgan videolar\n"
        "/stats - eng ko'p ko'rilgan videolar, eng yaxshi soat va uslub\n"
        "/last - oxirgi ish natijasi\n"
        "/ai - AI provayderlar holati (yuk qanday taqsimlanmoqda)\n"
        "/report - hisobotni hoziroq olish (har kuni Toshkent 10:00 da o'zi keladi)\n"
        "/run - botni hoziroq ishga tushirish\n"
        "/pause - to'xtatib turish\n"
        "/resume - davom ettirish\n\n"
        "Eslatma: buyruqlarga javob 5-15 daqiqagacha kechikishi mumkin. Videolar chiqqani haqida xabar esa darhol keladi.")

def tg(method, **params):
    try:
        r = requests.post(f"{API}/{method}", data=params, timeout=40)
        j = r.json()
    except Exception:
        print(f"[tg] {method}: request failed")
        return {"ok": False, "result": []}
    if not j.get("ok"):
        print(f"[tg] {method} FAILED: {j.get('error_code')} {j.get('description')}")
    return j

def reply(text):
    notify.send(text, OWNER)

# ------------------------------------------------------------------ commands
def cmd_status():
    lines = ["⏸ Bot PAUZADA" if control.is_paused() else "▶️ Bot ishlayapti (GitHub serverida, kompyuter shart emas)"]
    last = control.load_last()
    if last:
        lines.append(f"Oxirgi ish: {control.fmt_local(last['time'])} - {last['status']}")
    else:
        lines.append("Hali birorta ish bajarilmagan.")
    try:
        lines.append(f"Bugun YouTube'ga yuklandi: {db.count_today('youtube')}/{config.YT_DAILY_CAP}")
        up = db.upcoming_posts(3)
        if up:
            lines.append("Keyingi rejalar:")
            lines += [f"• {'📱' if u['kind'] == 'short' else '▶️'} {control.fmt_local(u['pub_at'])}: {u['title'][:50]}" for u in up]
        else:
            lines.append("Rejalashtirilgan video yo'q.")
    except Exception:
        lines.append("(baza hali yaratilmagan)")
    return "\n".join(lines)

def cmd_next():
    try:
        up = db.upcoming_posts(8)
    except Exception:
        up = []
    if not up:
        return "Rejalashtirilgan video yo'q."
    return "⏰ Rejalashtirilgan videolar:\n" + "\n".join(
        f"• {'📱 Short' if u['kind'] == 'short' else '▶️ Uzun'} - {control.fmt_local(u['pub_at'])}\n  {u['title'][:60]}" for u in up)

def cmd_stats():
    try:
        total = db.total_posts()
        if not total:
            return "Hali statistika yo'q."
        lines = [f"📊 Jami YouTube videolar: {total}", "", "Eng ko'p ko'rilganlar:"]
        for p in db.top_posts(5):
            lines.append(f"• {p['views']} ko'rish, {p['likes']} like - {p['title'][:45]}")
        for kind, label in (("long", "Uzun"), ("short", "Short")):
            hs = db.hour_scores(kind)
            if hs:
                best = max(hs.items(), key=lambda kv: kv[1][0])
                lines.append(f"{label}: eng yaxshi soat {best[0]}:00 UTC (o'rtacha {best[1][0]:.0f} ko'rish)")
        ss = db.style_scores()
        if ss:
            lines.append("Uslublar (o'rtacha ko'rish): " + ", ".join(f"{k} {v:.0f}" for k, v in sorted(ss.items(), key=lambda kv: -kv[1])))
        lines.append("\nRaqamlar videolar chiqqandan 2 kun keyin to'ladi.")
        return "\n".join(lines)
    except Exception:
        return "Statistika hali tayyor emas."

def cmd_last():
    last = control.load_last()
    if not last:
        return "Hali birorta ish bajarilmagan."
    return f"Oxirgi ish: {control.fmt_local(last['time'])}\nHolat: {last['status']}\n\n{last.get('summary', '')}"

def trigger_run(workflow="run.yml"):
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GH_TOKEN", "")
    if not repo or not token:
        return "GitHub ma'lumotlari yo'q (GH_TOKEN/GITHUB_REPOSITORY)."
    r = requests.post(f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches",
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                      json={"ref": "main"}, timeout=30)
    if r.status_code == 204:
        return ("🚀 Bot ishga tushirildi. 20-30 daqiqada natija haqida xabar keladi." if workflow == "run.yml"
                else "📊 Hisobot tayyorlanmoqda, 1-2 daqiqada keladi.")
    return f"❌ Ishga tushmadi (HTTP {r.status_code}): {r.text[:150]}"

def commit_push(paths, message):
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    try:
        subprocess.run(["git", "config", "user.name", "bot"], check=True)
        subprocess.run(["git", "config", "user.email", "bot@users.noreply.github.com"], check=True)
        for p in paths:
            if os.path.exists(p):
                subprocess.run(["git", "add", p], check=True)
        if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode != 0:
            subprocess.run(["git", "commit", "-m", message], check=True)
            subprocess.run(["git", "pull", "--rebase"], check=True)
            subprocess.run(["git", "push"], check=True)
    except Exception as e:
        print("git step failed:", e)

def handle(text):
    """Returns (reply_text, files_to_commit)."""
    cmd = (text or "").strip().split()[0].lower().split("@")[0] if (text or "").strip() else ""
    if cmd == "/status":
        return cmd_status(), []
    if cmd == "/next":
        return cmd_next(), []
    if cmd == "/stats":
        return cmd_stats(), []
    if cmd == "/last":
        return cmd_last(), []
    if cmd == "/run":
        if control.is_paused():
            return "⏸ Bot pauzada. Avval /resume yuboring.", []
        return trigger_run(), []
    if cmd == "/ai":
        import llm
        return llm.status_text(), []
    if cmd == "/report":
        return trigger_run("report.yml"), []
    if cmd == "/pause":
        control.set_paused(True)
        return "⏸ Bot pauzaga qo'yildi. Keyingi rejalashtirilgan ishlar o'tkazib yuboriladi. Qaytarish: /resume", [control.CONTROL_PATH]
    if cmd == "/resume":
        control.set_paused(False)
        return "▶️ Bot davom etadi. Keyingi ish jadvalga ko'ra ishga tushadi.", [control.CONTROL_PATH]
    return HELP, []

def process(updates, state):
    """Handle updates; only the owner chat is obeyed. Returns list of files that changed."""
    changed = []
    for u in updates:
        state["offset"] = u["update_id"] + 1
        msg = u.get("message") or {}
        cid = str(msg.get("chat", {}).get("id", ""))
        if cid != OWNER:
            if cid:
                notify.send("⛔ Ruxsat yo'q. Sizning chat ID'ingiz: " + cid + "\nAgar bu siz bo'lsangiz va bot egasi ham siz bo'lsangiz, "
                            "shu raqamni GitHub'dagi TELEGRAM_CHAT_ID secretiga qo'ying.", cid)
            continue
        text, files = handle(msg.get("text", ""))
        reply(text)
        changed += files
    return changed

def heartbeat(state):
    """Alert if the main bot has not run for 30+ hours (scheduler stopped?)."""
    if control.is_paused():
        return
    last = control.load_last()
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    if not last:
        return
    age_h = (now - control.parse_iso(last["time"])).total_seconds() / 3600
    if age_h > 30 and time.time() - state.get("alert_ts", 0) > 24 * 3600:
        reply(f"⚠️ Bot {age_h:.0f} soatdan beri ishlamagan. GitHub → Actions bo'limini tekshiring (jadval o'chib qolgan bo'lishi mumkin).")
        state["alert_ts"] = time.time()

def main():
    if not TOKEN or not OWNER:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID secrets are not set - nothing to do.")
        return
    state = control.load_tg_state()
    res = tg("getUpdates", offset=state.get("offset", 0), timeout=0, allowed_updates=json.dumps(["message"]))
    updates = res.get("result", []) if res.get("ok") else []
    print(f"[tg] getUpdates ok={res.get('ok')}, new messages: {len(updates)}")
    before = dict(state)
    changed = process(updates, state)
    heartbeat(state)
    if not state.get("menu_ok"):
        r = tg("setMyCommands", commands=json.dumps([{"command": c, "description": d} for c, d in (
            ("status", "Bot holati"), ("next", "Keyingi rejalar"), ("stats", "Statistika"), ("last", "Oxirgi ish"), ("report", "Hisobot"), ("ai", "AI holati"),
            ("run", "Hoziroq ishga tushirish"), ("pause", "To'xtatib turish"), ("resume", "Davom ettirish"))]))
        if r.get("ok"):
            state["menu_ok"] = True
    if state != before:
        control.save_tg_state(state)
        changed.append(control.TG_STATE_PATH)
    if changed:
        commit_push(sorted(set(changed)), "telegram state")

if __name__ == "__main__":
    main()
