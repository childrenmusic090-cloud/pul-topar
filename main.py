"""Fully automatic music Shorts/Reels bot.   python main.py --count 2
   python main.py --demo      (offline test: synthetic music, no uploads)"""
import argparse, os, subprocess, traceback, random
import config, db, trends, captions, music, render, uploaders

TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tmp")

def refresh_stats():
    try:
        posts = db.stale_posts()
        yt = [p for p in posts if p["platform"] == "youtube"]
        res = uploaders.yt_stats([p["remote_id"] for p in yt])
        for p in yt:
            if p["remote_id"] in res:
                db.update_stats(p["id"], *res[p["remote_id"]])
        if config.ig_enabled():
            for p in [p for p in posts if p["platform"] == "instagram"][:20]:
                try:
                    v, l = uploaders.ig_stats(p["remote_id"])
                    db.update_stats(p["id"], v, l)
                except Exception:
                    pass
    except Exception as e:
        print("[stats] skipped:", e)

def make_demo_track():
    os.makedirs(TMP, exist_ok=True)
    p = os.path.join(TMP, "demo.mp3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=110:d=40",
                    "-f", "lavfi", "-i", "anoisesrc=color=pink:d=40:a=0.15",
                    "-filter_complex", "[0][1]amix=inputs=2,tremolo=f=2:d=0.9", p], check=True)
    return {"id": "demo", "source": "demo", "title": "Demo", "artist": "", "license": "", "page": ""}, p

def run(count, demo=False):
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
            for _try in range(4):                       # quality gate: skip weak audio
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
                    db.add_post(track["id"], "youtube", vid, cap["title"], genre, template)
                    posted += 1
                    print("   YouTube OK", vid)
                except Exception as e:
                    print("   YouTube failed:", e)
            if ig_ok:
                try:
                    mid = uploaders.upload_instagram(out, desc)
                    db.add_post(track["id"], "instagram", mid, cap["title"], genre, template)
                    posted += 1
                    print("   Instagram OK", mid)
                except Exception as e:
                    print("   Instagram failed:", e)
            if posted == 0:
                db.bump_use(track["id"], -1)     # nothing published -> track is not "used"
            else:
                made += 1
        except Exception:
            traceback.print_exc()
        finally:
            if out and os.path.exists(out):
                os.remove(out)
    print(f"Done. Published videos this run: {made}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=2)
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    run(a.count, a.demo)
