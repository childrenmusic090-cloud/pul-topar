"""Weekly long-form mix (30-60 min, landscape). Long public videos are what build the
4,000 / 8,000 'qualified watch hours' - Shorts hours do NOT count towards that threshold.
   python longmix.py --minutes 45        python longmix.py --demo"""
import argparse, os, subprocess, random
import config, db, trends, captions, music, render, uploaders

TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tmp")

def dur_of(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                 "-of", "csv=p=0", p], capture_output=True, text=True).stdout.strip() or 0)

def ts(sec):
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"

def demo_tracks(n=3):
    os.makedirs(TMP, exist_ok=True)
    out = []
    for i in range(n):
        p = os.path.join(TMP, f"demo{i}.mp3")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={110 + 40*i}:d=30",
                        "-f", "lavfi", "-i", "anoisesrc=color=pink:d=30:a=0.15",
                        "-filter_complex", "[0][1]amix=inputs=2,tremolo=f=2:d=0.9", p], check=True)
        out.append(({"id": f"demo{i}", "source": "demo", "title": f"Demo {i}", "artist": "Tester",
                     "license": "CC0", "page": ""}, p))
    return out

def run(minutes, demo=False):
    db.init()
    trend = trends.get_trends()
    genre = trends.choose_genre(trend)
    picked, seen, total = [], set(), 0.0
    if demo:
        picked = demo_tracks()
        total = sum(dur_of(p) for _, p in picked)
    else:
        for _ in range(60):
            if total >= minutes * 60 or len(picked) >= 25:
                break
            t, p = music.pick_track(genre)
            if not t:
                break
            if t["id"] in seen:
                db.bump_use(t["id"], 1)       # avoid infinite loop on the same track
                continue
            seen.add(t["id"])
            if not render.audio_ok(render.decode_audio(p)):
                db.bump_use(t["id"], 2); continue
            picked.append((t, p)); total += dur_of(p)
            db.bump_use(t["id"])
    if len(picked) < 3:
        print("Not enough tracks for a mix"); return
    os.makedirs(TMP, exist_ok=True)
    mix, clip, final = (os.path.join(TMP, n) for n in ("mix.mp3", "clip.mp4", "final.mp4"))
    inputs = sum([["-i", p] for _, p in picked], [])
    fc = "".join(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo[a{i}];" for i in range(len(picked)))
    fc += "".join(f"[a{i}]" for i in range(len(picked))) + f"concat=n={len(picked)}:v=0:a=1[out]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[out]",
                    "-c:a", "libmp3lame", "-b:a", "192k", mix], check=True)
    cap = captions.make_caption(picked[0][0], genre, trend)
    cap["hashtags"] = [h for h in cap["hashtags"] if h.lower() != "#shorts"]
    title = f"{cap['title']} | {int(total // 60)} Min {genre.title()} Mix"[:100]
    # one 30 s visual loop, landscape; looped for the whole mix (no countdown -> seamless)
    render.render(picked[0][1], clip, hook=cap["hook"], footer="", size=(1280, 720),
                  countdown=False, dur=30, crf=30)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", clip, "-i", mix,
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-t", f"{total:.1f}", "-shortest", "-movflags", "+faststart", final], check=True)
    # chapters + credits (CC BY requires attribution)
    lines, at = [], 0.0
    for t, p in picked:
        lines.append(f"{ts(at)} {t['title']} - {t['artist']}")
        at += dur_of(p)
    credits = "\n".join(f"\"{t['title']}\" by {t['artist']} | {t['license']} | {t['page']}"
                        for t, _ in picked if t["source"] == "jamendo")
    desc = (f"{title}\n\nTracklist:\n" + "\n".join(lines) +
            f"\n\nMusic credits:\n{credits}\n\n{' '.join(cap['hashtags'])}")
    print(title, f"({total/60:.0f} min, {len(picked)} tracks)")
    if demo:
        print("demo mix:", final); print(desc); return
    if config.yt_enabled() and db.count_today("youtube") < config.YT_DAILY_CAP:
        vid = uploaders.upload_youtube(final, title, desc, cap["hashtags"], shorts=False)
        db.add_post(picked[0][0]["id"], "youtube", vid, title, genre, "longmix")
        print("YouTube OK", vid)
    for f in (mix, clip, final):
        if os.path.exists(f):
            os.remove(f)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=int, default=45)
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    run(a.minutes, a.demo)
