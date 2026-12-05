"""Daily report to Telegram (GitHub cron 05:00 UTC = 10:00 Tashkent). Read-only: never changes the repo."""
import datetime
import config, db, control, notify, uploaders

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

def classify(s, pub_at, now):
    if s is None:
        return "❓ YouTube'da topilmadi (o'chirilgan yoki hali ko'rinmayapti)"
    if s.get("reject") or s.get("failure"):
        return f"❌ Yuklash rad etildi: {s.get('reject') or s.get('failure')}"
    if s.get("privacy") == "public":
        return "✅ OCHIQ"
    try:
        pub = control.parse_iso(pub_at) if pub_at else None
    except Exception:
        pub = None
    if s.get("privacy") == "private" and pub and pub > now - datetime.timedelta(hours=1):
        return f"⏰ Rejalashtirilgan: {control.fmt_local(pub_at)}"
    if s.get("privacy") == "private":
        return "🔒 YOPIQ (ochilish vaqti o'tgan, lekin hali private)"
    return f"ℹ️ {s.get('privacy')}"

def build():
    now = utcnow()
    loc = now + datetime.timedelta(hours=config.LOCAL_UTC_OFFSET)
    L = [f"📊 Kunlik hisobot - {loc:%d.%m.%Y} (Toshkent 10:00)", ""]
    # ---- channel
    try:
        ch = uploaders.yt_channel()
        goal = 1000
        L.append(f"📺 Kanal: {ch['title']}")
        L.append(f"👥 Obunachi: {ch['subs']} ({ch['subs'] * 100 // goal}% dan {goal}) | 👁 Jami ko'rish: {ch['views']} | 🎬 Videolar: {ch['videos']}")
    except Exception as e:
        L.append(f"⚠️ Kanal statistikasi olinmadi: {notify.redact(str(e))[:160]}")
    # ---- videos
    locked = public = scheduled = 0
    rows = []
    try:
        posts = db.recent_youtube_posts(10)
        st = uploaders.yt_status([p["remote_id"] for p in posts]) if posts else {}
        for p in posts:
            s = st.get(p["remote_id"])
            c = classify(s, p.get("pub_at"), now)
            public += c.startswith("✅"); locked += c.startswith("🔒"); scheduled += c.startswith("⏰")
            views = f"{s['views']} ko'rish, {s['likes']} like" if s else "-"
            rows.append(f"• {'📱' if p['kind'] == 'short' else '▶️'} {p['title'][:42]}\n  {c} | {views}")
        L.append("")
        L.append(f"🎞 Oxirgi videolar: ochiq {public}, rejalashtirilgan {scheduled}, yopiq {locked}")
        L += rows[:8] or ["Hali video yuklanmagan."]
    except Exception as e:
        L.append(f"⚠️ Video holati olinmadi: {notify.redact(str(e))[:160]}")
    if locked:
        L += ["", "🔒 DIQQAT: YouTube videolarni yopiq ushlab turibdi. Odatdagi sabab: API loyihangiz audit'dan o'tmagan.",
              "Yechim: support.google.com/youtube/contact/yt_api_form (audit arizasi). Shu paytgacha Telegram'ga kelgan videolarni qo'lda joylang."]
    elif posts_old_zero(rows):
        L += ["", "ℹ️ Videolar ochiq, lekin ko'rish juda kam. Yangi kanallarda bu birinchi haftalarda normal; muqova va sarlavha sifati muhim."]
    try:
        import llm
        L += ["", llm.status_text()]
    except Exception:
        pass
    # ---- bot health + plan
    last = control.load_last()
    L.append("")
    L.append("⏸ Bot PAUZADA" if control.is_paused() else "▶️ Bot ishlayapti")
    if last:
        L.append(f"Oxirgi ish: {control.fmt_local(last['time'])} - {last['status']}")
    try:
        up = db.upcoming_posts(4)
        if up:
            L.append("Keyingi rejalar:")
            L += [f"• {'📱' if u['kind'] == 'short' else '▶️'} {control.fmt_local(u['pub_at'])}: {u['title'][:40]}" for u in up]
        tr = db.get_trend(db.today())
        if tr:
            kws = ", ".join(list(tr.get("keywords", {}))[:6]) or ", ".join(tr.get("hashtags", [])[:5])
            L.append(f"🔥 Bugungi trend: {kws}")
            snd = tr.get("sound")
            if snd:
                tops = ", ".join(f"{t['title']} ({t['bpm']:.0f})" for t in snd.get("top", [])[:3])
                L.append(f"🎧 Top treklar tahlili ({snd['n']} ta): o'rtacha ~{snd['bpm']} BPM, energiya {snd['energy']}, minor {int(snd['minor_share'] * 100)}%. Namunalar: {tops}")
    except Exception:
        pass
    return "\n".join(L)

def posts_old_zero(rows):
    return False

if __name__ == "__main__":
    notify.send(build())
