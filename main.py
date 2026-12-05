"""PUL TOPAR.
   python main.py --mode auto --count 1     (default: AI-composed original track -> 1 long video + 1 Short)
   python main.py --mode long --count 1     (full-length song videos from CC music, 16:9, scheduled)
   python main.py --mode short --count 1    (Shorts / Reels)
   python main.py --mode long --demo        (offline test, synthetic music, no uploads)"""
import argparse, os, subprocess, traceback, random
import time
import config, db, trends, captions, music, render, uploaders, schedule, aimusic, control, notify, lyria, stock, marble

TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tmp")
REPORT = []          # human-readable lines for the Telegram summary

class _Skip(Exception):
    pass

def long_due():
    """Shorts are the main product; only ONE long video per week (on LONG_WEEKDAY, if none was made in the last 6 days)."""
    import datetime
    return datetime.datetime.utcnow().weekday() == config.LONG_WEEKDAY and db.longs_in_last_days(6) == 0

def note(text):
    print(text)
    REPORT.append(text)

def refresh_stats():
    try:
        posts = db.stale_posts()
        yt = [p for p in posts if p["platform"] == "youtube"]
        res = uploaders.yt_status([p["remote_id"] for p in yt])
        for p in yt:
            s = res.get(p["remote_id"])
            if s:
                db.update_stats(p["id"], s["views"], s["likes"])
    except Exception as e:
        print("[stats] youtube skipped:", str(e)[:150])
    try:
        if config.ig_enabled():
            for p in [p for p in db.stale_posts() if p["platform"] == "instagram"][:20]:
                try:
                    v, l = uploaders.ig_stats(p["remote_id"])
                    db.update_stats(p["id"], v, l)
                except Exception:
                    pass
    except Exception as e:
        print("[stats] instagram skipped:", e)

def make_demo_track():
    os.makedirs(TMP, exist_ok=True)
    p = os.path.join(TMP, "demo.mp3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=110:d=40",
                    "-f", "lavfi", "-i", "anoisesrc=color=pink:d=40:a=0.15",
                    "-filter_complex", "[0][1]amix=inputs=2,tremolo=f=2:d=0.9", p], check=True)
    return {"id": "demo", "source": "demo", "title": "Demo Song", "artist": "Tester",
            "license": "CC0", "page": ""}, p

# ----------------------------------------------------------------------------- LONG
def pick_best_track(genre, tries=6, demo=False):
    """Look at several candidates and keep the most 'likeable' one (loud + lively)."""
    best, seen = None, set()
    for _ in range(tries):
        track, audio = make_demo_track() if demo else music.pick_track(genre)
        if not track:
            break
        if track["id"] in seen:
            continue
        seen.add(track["id"])
        y = render.decode_audio(audio)
        secs = len(y) / render.SR
        if not demo and (secs < config.LONG_MIN_SEC or not render.audio_ok(y)):
            print(f"   skip '{track['title']}' ({secs:.0f}s, short or weak)")
            db.bump_use(track["id"], 2)
            continue
        score = render.track_score(y)
        if best is None or score > best[0]:
            best = (score, track, audio, secs)
        if demo or len(seen) >= 4:
            break
    return best

def run_long(count, demo=False):
    db.init()
    trend = trends.get_trends()
    if not demo:
        refresh_stats()
    made = 0
    for n in range(count):
        if not demo and not (config.yt_enabled() and db.count_today("youtube") < config.YT_DAILY_CAP):
            print("YouTube not configured or daily cap reached - stopping.")
            break
        out = thumb = track = None
        bumped = uploaded = False
        try:
            genre = trends.choose_genre(trend)
            best = pick_best_track(genre, demo=demo)
            if not best:
                print(f"[{n}] no usable track for genre {genre}, skipping")
                continue
            _, track, audio, secs = best
            cap = captions.make_caption(track, genre, trend)
            cap["hashtags"] = [h for h in cap["hashtags"] if h.lower() != "#shorts"]
            title = captions.long_title(cap, track)
            if title.lower() in db.recent_titles():
                title = (title[:92] + f" #{random.randint(2, 99)}")
            desc = captions.build_description_long(cap, track)
            when, when_iso = schedule.pick_publish_time()
            os.makedirs(TMP, exist_ok=True)
            out = os.path.join(TMP, f"long_{os.getpid()}_{n}.mp4")
            thumb = out[:-4] + ".jpg"
            db.bump_use(track["id"])
            bumped = True
            footer = f"{track['title']} - {track['artist']}"[:60] if track.get("artist") else ""
            template, dur = render.render(
                audio, out, hook=cap["hook"], footer=footer, size=(1280, 720), fps=24, full=True,
                dur=12 if demo else config.LONG_MAX_SEC, thumb_path=thumb, thumb_text=cap["hook"])
            print(f"[{n}] rendered {dur/60:.1f} min | {genre} | {template} | {title} | goes public {when_iso}")
            if demo:
                print("demo files:", out, thumb)
                print(desc)
                out = thumb = None
                continue
            vid = uploaders.upload_youtube(out, title, desc, cap["hashtags"], shorts=False, publish_at=when_iso)
            uploaded = True
            print("   YouTube OK", vid)
            try:
                uploaders.set_thumbnail(vid, thumb)
                print("   thumbnail set")
            except Exception as e:
                print("   thumbnail skipped:", e)
            db.add_post(track["id"], "youtube", vid, title, genre, template,
                        pub_hour=when.hour, kind="long", pub_at=when_iso)
            made += 1
        except Exception:
            traceback.print_exc()
            if bumped and not uploaded and track:
                db.bump_use(track["id"], -1)
        finally:
            for f in (out, thumb):
                if f and os.path.exists(f):
                    os.remove(f)
    print(f"Done. Long videos uploaded this run: {made}")
    return made


# ----------------------------------------------------------------------------- AUTO
def deliver(path, title, desc, kind):
    """Safety net while YouTube may keep API uploads private: send the finished video to Telegram."""
    if config.TG_SEND_VIDEOS != "1":
        return
    r = notify.send_video(path, f"{'📱 Short' if kind == 'short' else '▶️ Uzun video'} tayyor: {title}\n(YouTube'da ochiq ko'rinmasa, shuni qo'lda joylang)")
    if r is True:
        if kind == "short":
            notify.send(f"Tavsif (nusxalab qo'ying):\n{desc}")
    elif r == "too_big":
        REPORT.append(f"ℹ️ {kind} video Telegram uchun juda katta (50 MB+), yuborilmadi.")

def run_marble_short(trend, demo=False):
    """The marble-run Short: original marimba/xylophone tune + ball that hits the bars exactly on every note (12-15 s)."""
    files, made = [], 0
    try:
        seed = random.randrange(10 ** 9)
        os.makedirs(TMP, exist_ok=True)
        wav = os.path.join(TMP, f"marble_{seed}.wav"); files.append(wav)
        events, info = marble.compose(wav, seconds=random.uniform(12.5, 15.0), seed=seed)
        cap = captions.make_caption_marble(trend)
        track = {"id": f"marble:{seed}", "source": "ai", "title": cap["hook"], "artist": config.ARTIST_NAME,
                 "license": "original", "page": "", "audio_url": wav, "genre": "marble"}
        db.add_track(track)
        db.bump_use(track["id"], 2)
        rank = dict(title=random.choice(["Instruments in this tune", "Sounds in this tune"]),
                    labels=render.RANK_LABELS["marble"]) if random.random() < 0.4 else None
        when, when_iso = schedule.pick_publish_time("short")
        out = os.path.join(TMP, f"marble_{seed}.mp4"); files.append(out)
        label, dur = render.render(wav, out, hook=cap["hook"], footer="", crf=24, style="bounce", hue=random.random(),
                                   full=True, dur=info["seconds"], events=events, exact_events=True, rank=rank,
                                   cta="Follow for more sound experiments", cta_windows=[(info["seconds"] - 4.0, info["seconds"] - 0.5)])
        print(f"   marble Short: {info['bpm']} bpm {info['mode']}, {info['notes']} notes, {dur:.0f}s | goes public {when_iso}")
        if demo:
            print("   demo marble:", out); files.remove(out)
            return 0
        desc = captions.build_description(cap, track)
        deliver(out, cap["title"], desc, "short")
        vid = uploaders.upload_youtube(out, cap["title"], desc, cap["hashtags"], shorts=True, publish_at=when_iso)
        REPORT.append(f"🎯 Marble Short ({info['bpm']} bpm): {cap['title']}\nhttps://youtube.com/shorts/{vid}\n⏰ Ochiladi: {control.fmt_local(when_iso)}")
        db.add_post(track["id"], "youtube", vid, cap["title"], "marble", label, pub_hour=when.hour, kind="short", pub_at=when_iso)
        if config.ig_enabled() and db.count_today("instagram") < config.IG_DAILY_CAP:
            try:
                mid = uploaders.upload_instagram(out, desc)
                db.add_post(track["id"], "instagram", mid, cap["title"], "marble", label, kind="short")
            except Exception as e:
                print("   Instagram failed:", str(e)[:100])
        made = 1
    except Exception as e:
        traceback.print_exc()
        REPORT.append(f"❌ Marble Short xatosi: {str(e)[:250]}")
    finally:
        for f in files:
            if f and os.path.exists(f):
                os.remove(f)
    return made

def run_auto(count, demo=False):
    """Trend -> creative brief (music + matching visual theme) -> track (Lyria if available, else built-in composer)
    -> scene video -> one long video AND one Short from the same track, each scheduled at a learned hour."""
    db.init()
    trend = trends.get_trends()
    if not demo:
        refresh_stats()
    style_perf = db.style_scores()
    made = 0
    for n in range(count):
        want_long = demo or long_due()
        need = 2 if want_long else 1
        if not demo and not (config.yt_enabled() and db.count_today("youtube") <= config.YT_DAILY_CAP - need):
            print("YouTube not configured or daily cap reached - stopping.")
            break
        if config.FORCE_MARBLE == "1" or (not want_long and random.random() < config.MARBLE_SHARE):
            made += run_marble_short(trend, demo)
            continue
        files = []
        track = None
        try:
            rng = random.Random()
            genre = trends.choose_genre(trend)
            brief = aimusic.make_brief(genre, trend, rng)
            genre = brief["style"]
            os.makedirs(TMP, exist_ok=True)
            seed = random.randrange(10 ** 9)
            audio, engine = None, "built-in composer"
            if not demo and config.USE_LYRIA != "0" and config.GEMINI_API_KEY:
                mp3 = os.path.join(TMP, f"lyria_{seed}.mp3")
                files.append(mp3)
                try:
                    model = lyria.generate(brief["music_prompt"], mp3)
                    if render.audio_ok(render.decode_audio(mp3)):
                        audio, engine = mp3, f"Lyria ({model})"
                    else:
                        print("   Lyria audio too weak, using the built-in composer")
                except Exception as e:
                    print(f"   Lyria unavailable: {notify.redact(str(e))[:200]}")
                    REPORT.append("ℹ️ Lyria ulanmadi (pullik, billing yoqilmagan bo'lishi mumkin): ichki bastakor ishlatildi.")
            if audio is None:
                wav = os.path.join(TMP, f"ai_{seed}.wav")
                files.append(wav)
                for attempt in range(2):
                    aimusic.compose(brief, wav, target_sec=30 if demo else 150, seed=seed + attempt)
                    if demo or render.audio_ok(render.decode_audio(wav)):
                        break
                    print("   generated audio too weak, composing again")
                audio = wav
            secs = len(render.decode_audio(audio)) / render.SR
            cap = captions.make_caption({"title": f"{genre} instrumental, {brief.get('mood', '')}"}, genre, trend)
            track = {"id": f"ai:{seed}", "source": "ai", "title": cap["hook"], "artist": config.ARTIST_NAME,
                     "license": "original", "page": "", "audio_url": audio, "genre": genre}
            db.add_track(track)
            db.bump_use(track["id"], 2)
            recent = db.recent_styles(3)
            style = render.pick_style(genre, style_perf, suggested=brief.get("scene"), recent=recent,
                                      has_footage=bool(config.PEXELS_API_KEY) and not demo)
            fp_short = fp_long = None
            if style == "footage":                                  # free stock video background; falls back to a built-in scene
                fp_short = stock.fetch(genre, True, os.path.join(TMP, f"stock_s_{seed}.mp4"), rng)
                if want_long:
                    fp_long = stock.fetch(genre, False, os.path.join(TMP, f"stock_l_{seed}.mp4"), rng)
                files += [x["path"] for x in (fp_short, fp_long) if x]
                if not fp_short or (want_long and not fp_long):
                    style = render.pick_style(genre, style_perf, suggested=brief.get("scene"), recent=recent)
                    fp_short = fp_long = None
            rank = None
            if rng.random() < (0.7 if style in ("bounce", "notes", "ring") else 0.25):
                rank = dict(title=rng.choice(["Sounds in this track", f"{genre.title()} sounds you know"]),
                            labels=render.RANK_LABELS.get(genre, render.RANK_LABELS["lofi"]))
            snd = trend.get("sound")
            if snd:
                REPORT.append(f"🎧 Trend tovushi (haqiqiy top treklar tahlili): ~{snd['bpm']} BPM, energiya {snd['energy']}, {snd['n']} ta trek")
            print(f"[{n}] track {secs:.0f}s via {engine} | {genre} | {brief['bpm']} bpm | flavor {brief['flavor']} | scene {style}")
            REPORT.append(f"🎼 Yangi trek ({engine}): {genre}, {brief['bpm']} bpm, sahna: {style}" + (f", kayfiyat: {brief['mood']}" if brief.get("mood") else ""))
            footer = f"{track['title']} - {track['artist']}"[:60]

            # ---------- 1) LONG video
            long_url = ""
            try:
                if not want_long:
                    raise _Skip()
                title = captions.long_title(cap, track)
                if title.lower() in db.recent_titles():
                    title = title[:92] + f" #{random.randint(2, 99)}"
                desc = captions.build_description_long(cap, track)
                if fp_long:
                    desc += f"\n\nVideo footage: {fp_long['author']} via Pexels"
                when, when_iso = schedule.pick_publish_time("long")
                out = os.path.join(TMP, f"long_{seed}.mp4"); thumb = out[:-4] + ".jpg"
                files += [out, thumb]
                label, dur = render.render(audio, out, hook=cap["hook"], footer=footer, size=(1280, 720), fps=24, crf=27,
                                           full=True, dur=8 if demo else config.LONG_MAX_SEC, thumb_path=thumb,
                                           thumb_text=cap["hook"], style=style, hue=brief.get("hue"),
                                           footage=fp_long["path"] if fp_long else None,
                                           cta="Subscribe for new music every day")
                print(f"   long  rendered {dur/60:.1f} min | goes public {when_iso}")
                if demo:
                    print("   demo long:", out); files.remove(out); files.remove(thumb)
                else:
                    deliver(out, title, desc, "long")
                    vid = uploaders.upload_youtube(out, title, desc, cap["hashtags"], shorts=False, publish_at=when_iso)
                    long_url = f"https://youtu.be/{vid}"
                    print("   long  YouTube OK", vid)
                    REPORT.append(f"▶️ Uzun video yuklandi: {title}\n{long_url}\n⏰ Ochiladi: {control.fmt_local(when_iso)}")
                    try:
                        uploaders.set_thumbnail(vid, thumb)
                        print("   thumbnail set")
                    except Exception as e:
                        print("   thumbnail skipped:", str(e)[:120])
                    db.add_post(track["id"], "youtube", vid, title, genre, label, pub_hour=when.hour,
                                kind="long", pub_at=when_iso)
                    made += 1
            except _Skip:
                pass
            except Exception as e:
                traceback.print_exc()
                REPORT.append(f"❌ Uzun video xatosi: {str(e)[:250]}")

            # ---------- 2) SHORT (teaser of the same track, points to the long one)
            try:
                when, when_iso = schedule.pick_publish_time("short")
                out = os.path.join(TMP, f"short_{seed}.mp4")
                files.append(out)
                desc = captions.build_description(cap, track, extra=f"Full track: {long_url}" if long_url else "")
                if fp_short:
                    desc += f"\n\nVideo footage: {fp_short['author']} via Pexels"
                label, dur = render.render(audio, out, hook=cap["hook"], footer=footer, crf=24, style=style,
                                           hue=brief.get("hue"), dur=8 if demo else None, rank=rank,
                                           footage=fp_short["path"] if fp_short else None,
                                           cta="Full track + new music daily - subscribe")
                print(f"   short rendered {dur:.0f}s | goes public {when_iso}")
                if demo:
                    print("   demo short:", out); files.remove(out)
                else:
                    deliver(out, cap["title"], desc, "short")
                    vid = uploaders.upload_youtube(out, cap["title"], desc, cap["hashtags"], shorts=True, publish_at=when_iso)
                    print("   short YouTube OK", vid)
                    REPORT.append(f"📱 Short yuklandi: {cap['title']}\nhttps://youtube.com/shorts/{vid}\n⏰ Ochiladi: {control.fmt_local(when_iso)}")
                    db.add_post(track["id"], "youtube", vid, cap["title"], genre, label, pub_hour=when.hour,
                                kind="short", pub_at=when_iso)
                    if config.ig_enabled() and db.count_today("instagram") < config.IG_DAILY_CAP:
                        try:
                            mid = uploaders.upload_instagram(out, desc)
                            db.add_post(track["id"], "instagram", mid, cap["title"], genre, label, kind="short")
                            print("   Instagram OK", mid)
                        except Exception as e:
                            print("   Instagram failed:", e)
                    made += 1
            except Exception as e:
                traceback.print_exc()
                REPORT.append(f"❌ Short xatosi: {str(e)[:250]}")
        except Exception as e:
            traceback.print_exc()
            REPORT.append(f"❌ Xato: {str(e)[:250]}")
        finally:
            for f in files:
                if f and os.path.exists(f):
                    os.remove(f)
    print(f"Done. Videos uploaded this run: {made}")
    return made

# ---------------------------------------------------------------------------- SHORT
def run_short(count, demo=False):
    db.init()
    trend = trends.get_trends()
    if not demo:
        refresh_stats()
    made = 0
    for n in range(count):
        yt_ok = demo or (config.yt_enabled() and db.count_today("youtube") < config.YT_DAILY_CAP)
        ig_ok = demo or (config.ig_enabled() and db.count_today("instagram") < config.IG_DAILY_CAP)
        if not (yt_ok or ig_ok):
            print("Daily caps reached or no platform configured - stopping.")
            break
        out = None
        try:
            genre = trends.choose_genre(trend)
            track, audio = None, None
            for _try in range(4):
                track, audio = make_demo_track() if demo else music.pick_track(genre)
                if not track:
                    break
                if demo or render.audio_ok(render.decode_audio(audio)):
                    break
                print(f"   skip low-quality track {track['title']}")
                db.bump_use(track["id"], 2)
                track = None
            if not track:
                print(f"[{n}] no usable track for genre {genre}, skipping")
                continue
            cap = captions.make_caption(track, genre, trend)
            if cap["title"].lower() in db.recent_titles():
                cap["title"] += f" #{random.randint(2, 99)}"
            desc = captions.build_description(cap, track)
            out = os.path.join(TMP, f"video_{os.getpid()}_{n}.mp4")
            os.makedirs(TMP, exist_ok=True)
            db.bump_use(track["id"])
            footer = f"{track['title']} - {track['artist']}"[:46] if track.get("artist") else ""
            template, dur = render.render(audio, out, hook=cap["hook"], footer=footer)
            print(f"[{n}] rendered {dur:.0f}s | {genre} | {template} | {cap['title']}")
            if demo:
                print("demo video:", out)
                out = None
                continue
            posted = 0
            if yt_ok:
                try:
                    vid = uploaders.upload_youtube(out, cap["title"], desc, cap["hashtags"])
                    db.add_post(track["id"], "youtube", vid, cap["title"], genre, template, kind="short")
                    posted += 1
                    print("   YouTube OK", vid)
                except Exception as e:
                    print("   YouTube failed:", e)
            if ig_ok:
                try:
                    mid = uploaders.upload_instagram(out, desc)
                    db.add_post(track["id"], "instagram", mid, cap["title"], genre, template, kind="short")
                    posted += 1
                    print("   Instagram OK", mid)
                except Exception as e:
                    print("   Instagram failed:", e)
            if posted == 0:
                db.bump_use(track["id"], -1)
            else:
                made += 1
        except Exception:
            traceback.print_exc()
        finally:
            if out and os.path.exists(out):
                os.remove(out)
    print(f"Done. Published videos this run: {made}")
    return made

def entry(mode, count, demo):
    runners = {"auto": run_auto, "long": run_long, "short": run_short}
    if not demo and control.is_paused():
        msg = "⏸ Bot pauzada, bu safar ish o'tkazib yuborildi. Davom ettirish: /resume"
        print(msg)
        notify.send(msg)
        control.record_run(mode, "paused", msg)
        return
    ok, made = True, 0
    try:
        made = runners[mode](count, demo) or 0
    except Exception as e:
        ok = False
        traceback.print_exc()
        REPORT.append(f"❌ Bot xatosi: {str(e)[:300]}")
    if demo:
        return
    if not REPORT:
        REPORT.append("Bu safar yangi video yuklanmadi (kunlik limit, trek topilmadi yoki sozlama yetishmaydi). Log'ni Actions'da ko'ring.")
    status = "error" if (not ok or any(r.startswith("❌") for r in REPORT)) else ("ok" if made else "empty")
    head = {"ok": "✅ PUL TOPAR ishladi", "error": "❌ PUL TOPAR: xato bor", "empty": "⚠️ PUL TOPAR: video chiqmadi"}[status]
    summary = "\n\n".join(REPORT)
    notify.send(f"{head} ({mode})\n\n{summary}")
    control.record_run(mode, status, summary)
    try:
        import status as status_mod
        status_mod.write()
    except Exception as e:
        print('[status] not written:', str(e)[:100])

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["auto", "long", "short"], default="auto")
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    entry(a.mode, a.count, a.demo)
