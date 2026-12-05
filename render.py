"""Audio-reactive video renderer, 4 visual styles (numpy + OpenCV + FFmpeg):
   ring  - concentric rings + centre disc with countdown (the original look)
   bars  - mirrored equaliser bars with reflection
   wave  - glowing oscilloscope lines
   pulse - expanding shock-wave rings + glowing core
Palette, style, ring spacing etc. change from video to video."""
import subprocess, random, math, os, colorsys
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
import scenes, analyze, camera

W, H, FPS = 720, 1280, 30
SR = 22050
NB = 240
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

TEMPLATES = {
    "mono":   ((6, 6, 8),     (235, 235, 240), (255, 255, 255), (255, 60, 120)),
    "ice":    ((10, 12, 24),  (150, 165, 235), (200, 215, 255), (255, 70, 150)),
    "violet": ((10, 5, 20),   (190, 130, 255), (220, 170, 255), (80, 255, 220)),
    "ember":  ((16, 5, 4),    (255, 150, 70),  (255, 190, 110), (80, 200, 255)),
    "mint":   ((4, 14, 12),   (110, 245, 200), (170, 255, 230), (255, 90, 160)),
    "rose":   ((18, 5, 12),   (255, 120, 170), (255, 175, 205), (120, 220, 255)),
}
# hue ranges (0..1) that suit each genre; used so the look follows the music/trend
GENRE_HUES = {"lofi": (0.55, 0.75), "chillhop": (0.0, 0.06), "ambient": (0.38, 0.52),
              "phonk": (0.97, 1.03), "synthwave": (0.72, 0.84)}
RANK_LABELS = {
    "marble": ["Woodblock", "Soft kick", "Marimba", "Xylophone", "Glockenspiel"],
    "lofi": ["Vinyl crackle", "Boom-bap kick", "Warm sub bass", "Rhodes chords", "Dreamy melody"],
    "chillhop": ["Shaker groove", "Swung drums", "Jazzy keys", "Smooth bass", "Airy pads"],
    "ambient": ["Deep drone", "Soft bells", "Slow pads", "Long reverb", "Night air"],
    "phonk": ["Hi-hat roll", "Clap", "Cowbell", "808 bass", "Dark pad"],
    "synthwave": ["Gated snare", "Analog pad", "Pulsing bass", "Neon arp", "Lead synth"]}
FX_CHOICES = [["grain"], ["grain", "vhs"], ["vhs"], []]

def random_palette(rnd, hue_range=(0.0, 1.0)):
    h = rnd.uniform(*hue_range) % 1.0
    sat = rnd.uniform(0.35, 0.85)
    rgb = lambda hh, ss, vv: tuple(int(255 * c) for c in colorsys.hsv_to_rgb(hh % 1, ss, vv))
    return (rgb(h, 0.6, 0.07), rgb(h, sat * 0.6, 1.0), rgb(h + 0.03, sat * 0.4, 1.0),
            rgb(h + 0.5, 0.7, 1.0)), f"hue{int(h * 360)}"

def pick_style(genre, scores, rnd=random, suggested=None, recent=(), has_footage=False):
    """Picks the video FORMAT. Mood scene of the genre, bouncing-ball machine, falling notes or rings.
    Formats used in the last posts are strongly avoided so the channel never looks the same twice."""
    main = suggested if suggested in scenes.SCENES else scenes.SCENE_BY_GENRE.get(genre, "skyline")
    w = {k: 0.35 for k in scenes.SCENES if k != "footage"}
    w.update({"bounce": 3.0, "notes": 2.2, "ring": 1.3})
    if has_footage:
        w["footage"] = 4.0
    w[main] = w.get(main, 0) + 3.0
    for k in list(w):
        w[k] *= 1.0 + (scores.get(k, 0) ** 0.5) / 6
    for k in recent[:2]:
        if k in w:
            w[k] *= 0.1
    names = list(w)
    return rnd.choices(names, weights=[w[k] for k in names], k=1)[0]

def track_score(y):
    hop = SR // 2
    n = max(1, len(y) // hop)
    rms = np.array([np.sqrt(np.mean(y[i*hop:(i+1)*hop] ** 2)) for i in range(n)])
    m = float(rms.mean()) + 1e-6
    return m * (1.0 + min(float(rms.std()) / m, 1.0))

def audio_ok(y):
    if len(y) < SR * 25:
        return False
    hop = SR // 2
    n = len(y) // hop
    rms = np.array([np.sqrt(np.mean(y[i*hop:(i+1)*hop] ** 2)) for i in range(n)])
    return bool(rms.mean() > 0.02 and rms.max() > 0.06 and np.percentile(rms, 90) > 0.03)

def _font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:
        return ImageFont.load_default()

def _save_thumb(arr, path, text):
    im = Image.fromarray(arr).convert("RGB")
    w, h = im.size
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([0, int(h * 0.68), w, h], fill=(0, 0, 0, 150))
    txt = (text or "").upper()
    if txt:
        size = int(h * 0.10)
        f = _font(size)
        while size > 20:
            f = _font(size)
            bb = d.textbbox((0, 0), txt, font=f)
            if bb[2] - bb[0] <= w * 0.9:
                break
            size -= 4
        bb = d.textbbox((0, 0), txt, font=f)
        d.text(((w - (bb[2] - bb[0])) / 2 - bb[0], int(h * 0.79) - bb[1]), txt, font=f, fill=(255, 255, 255, 255))
    im.save(path, "JPEG", quality=88)

def decode_audio(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()

def best_start(y, dur):
    hop = SR // 2
    n = len(y) // hop
    w = int(dur * 2)
    if n <= w:
        return 0.0
    rms = np.array([np.sqrt(np.mean(y[i*hop:(i+1)*hop] ** 2)) for i in range(n)])
    cs = np.concatenate([[0], np.cumsum(rms)])
    return float(np.argmax(cs[w:] - cs[:-w])) / 2

def _bands():
    edges = np.geomspace(40, 9000, NB // 2 + 1)
    freqs = np.fft.rfftfreq(2048, 1 / SR)
    return [(np.searchsorted(freqs, edges[i]), max(np.searchsorted(freqs, edges[i + 1]),
             np.searchsorted(freqs, edges[i]) + 1)) for i in range(NB // 2)]

def render(audio_path, out_path, template=None, hook="", footer="", seed=None,
           size=(720, 1280), countdown=None, dur=None, crf=23,
           fps=None, full=False, thumb_path=None, thumb_text="",
           style="ring", hue_range=(0.0, 1.0), cta="", cta_windows=None, hue=None, fx=None, rank=None, cam=True, footage=None, events=None, exact_events=False):
    W, H = size
    FPS = fps or 30
    rnd = random.Random(seed)
    if template is None:
        template = "random" if tuple(hue_range) != (0.0, 1.0) else rnd.choice(list(TEMPLATES) + ["random"] * 4)
    if template in TEMPLATES:
        pal = TEMPLATES[template]
    else:
        pal, template = random_palette(rnd, hue_range)
    bg, ring, glow, comet = [np.array(c, np.float32) for c in pal]
    if countdown is None:
        countdown = rnd.random() < 0.6
    countdown = bool(countdown and style == "ring")
    y = decode_audio(audio_path)
    total = len(y) / SR
    if full:
        dur = min(dur or total, total)
        start = 0.0
    else:
        dur = min(dur or rnd.uniform(20, 34), total)
        start = best_start(y, dur) if total > dur else 0.0
    n_frames = int(dur * FPS)
    scene = None
    ev = events if events is not None else (analyze.onsets(y[int(start * SR):int((start + dur) * SR)]) if (cam or style in scenes.EVENT_SCENES) else None)
    if style in scenes.SCENES:
        scene, hue_used = scenes.build(style, W, H, rnd, hue, events=ev, footage=footage, exact=exact_events)
        template = f"h{int(hue_used * 360)}"
    camera_ = None
    if cam:
        strong = [e[0] for e in (ev or []) if e[1] > 0.55]
        camera_ = camera.Camera(W, H, dur, rnd, strong, shake=0.0035 if style in ("glitch",) else 0.0,
                                can_follow=hasattr(scene, "focus"), calm=style in ("aurora", "sunset"))
    leak_col = np.array(pal[1], np.float32) if scene is None else scenes.hsv((hue_used if scene is not None else 0.1) + 0.05, 0.6, 1.0)
    leak_ph = rnd.random() * 6
    if fx is None:
        fx = rnd.choice(FX_CHOICES) if scene and style not in scenes.EVENT_SCENES else []
    noise_bank = [np.random.default_rng(k).normal(0, 3.2, (H, W, 1)).astype(np.float32) for k in range(5)] if "grain" in fx else []

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = xx - W / 2, yy - H / 2
    R = np.sqrt(dx * dx + dy * dy)
    rmax = float(np.hypot(W / 2, H / 2))
    vign = (1.0 - 0.5 * np.clip(R / rmax, 0, 1) ** 2)[..., None]

    # ---------- per-style setup
    r0 = float(rnd.choice([100, 120, 140]))
    if style == "ring":
        theta = np.arctan2(dy, dx)
        idx = (((theta + math.pi) / (2 * math.pi)) * NB).astype(np.int32) % NB
        maxlen = rmax - r0
        spacing = rnd.choice([5.0, 6.0, 7.0])
        static = ((R % spacing) < spacing * 0.42).astype(np.float32) * (R >= r0).astype(np.float32)
        rot_speed = rnd.choice([-1, 1]) * rnd.choice([1, 2])
    elif style == "bars":
        NBAR = 56 if W > H else 40
        bw = W / NBAR
        bidx = np.minimum((xx / bw).astype(np.int32), NBAR - 1)
        bx = (xx % bw) / bw
        gapm = ((bx > 0.14) & (bx < 0.86)).astype(np.float32)
        base_y = H * 0.64
        map_idx = (np.abs(np.linspace(-1, 1, NBAR)) * (NB // 2 - 1)).astype(int)
    elif style == "pulse":
        hw, hh = W // 2, H // 2
        yh, xh = np.mgrid[0:hh, 0:hw].astype(np.float32)
        Rh = np.sqrt((xh - hw / 2) ** 2 + (yh - hh / 2) ** 2) * 2.0
    speed = rnd.choice([0.22, 0.3, 0.4])

    fonts = {}
    def F(size):
        size = int(size)
        if size not in fonts:
            fonts[size] = _font(size)
        return fonts[size]
    def draw_center(d, txt, size, y, fill=(255, 255, 255), stroke=3):
        f = F(size)
        bb = d.textbbox((0, 0), txt, font=f, stroke_width=stroke)
        d.text(((W - (bb[2] - bb[0])) / 2 - bb[0], y), txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0))
    base_sz = max(30, int(min(W, H) * 0.058))
    if cta and cta_windows is None:
        cta_windows = [(dur * 0.6, dur - 0.5)] if dur < 90 else [(20, 30), (dur - 25, dur - 3)]
    cta_windows = cta_windows or []
    num_start = rnd.randint(900, 9000)
    f_num = _font(64)

    win = np.hanning(2048).astype(np.float32)
    bands = _bands()
    smooth = np.zeros(NB // 2, np.float32)
    peak, bass_s = 1e-6, 0.0

    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-ss", f"{start:.2f}", "-t", f"{dur:.2f}", "-i", audio_path,
         "-map", "0:v", "-map", "1:a", "-af", f"afade=t=in:d=0.5,afade=t=out:st={max(0.1, dur-1.2):.2f}:d=1.2",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path],
        stdin=subprocess.PIPE)

    for i in range(n_frames):
        ts = i / FPS
        t = start + ts
        c = int(t * SR)
        seg = y[c - 1024:c + 1024] if c >= 1024 else y[:2048]
        if len(seg) < 2048:
            seg = np.pad(seg, (0, 2048 - len(seg)))
        mag = np.abs(np.fft.rfft(seg * win))
        spec = np.log1p(np.array([mag[a:b].mean() for a, b in bands], np.float32) * 20)
        peak = max(peak * 0.999, spec.max(), 1e-6)
        spec = np.clip(spec / peak, 0, 1) ** 1.4
        smooth = np.where(spec > smooth, spec, smooth * 0.82 + spec * 0.18)
        bass_s = bass_s * 0.6 + float(smooth[:8].mean()) * 0.4
        base = bg * (0.8 + 1.6 * bass_s)

        if style == "bars":
            h = smooth[map_idx] * H * 0.46 * (0.7 + 0.6 * bass_s) + 4
            hb = h[bidx]
            up = gapm * ((yy <= base_y) & (yy >= base_y - hb))
            grad = np.clip((base_y - yy) / (hb + 1), 0, 1)[..., None]
            img = base[None, None, :] + up[..., None] * (ring * (1 - grad) + comet * grad)
            refl = gapm * ((yy > base_y) & (yy <= base_y + hb * 0.38)) * (0.3 * (1 - (yy - base_y) / (hb * 0.38 + 1)))
            img = img + refl[..., None] * ring
            small = cv2.resize(up.astype(np.float32), (W // 4, H // 4), interpolation=cv2.INTER_AREA)
            img = img + cv2.resize(cv2.GaussianBlur(small, (0, 0), 5), (W, H))[..., None] * glow * (0.4 + 0.9 * bass_s)
        elif style == "wave":
            s = np.convolve(seg, np.ones(6) / 6, mode="same")
            ys = np.interp(np.linspace(0, 2047, W), np.arange(2048), s / max(float(np.abs(s).max()), 0.05))
            img = np.ones((H, W, 3), np.float32) * base
            lines = np.zeros((H, W), np.float32)
            for k, (sc, col, off) in enumerate(((1.0, ring, 0), (0.7, comet, 40), (0.45, glow, 90))):
                ycol = H / 2 + np.roll(ys, off) * sc * H * 0.22 * (0.6 + 0.9 * bass_s)
                ln = np.exp(-(((yy - ycol[None, :]) / (2.2 + k)) ** 2))
                img += ln[..., None] * col * (0.9 if k == 0 else 0.6)
                lines += ln
            small = cv2.resize(lines, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
            img += cv2.resize(cv2.GaussianBlur(small, (0, 0), 5), (W, H))[..., None] * glow * (0.5 + 1.0 * bass_s)
        elif style == "pulse":
            phase = (t * speed) % 1.0
            inten = np.zeros((hh, hw), np.float32)
            wd = 7 + 26 * bass_s
            for k in range(7):
                r = ((phase + k / 7) % 1.0) * rmax
                inten += np.exp(-(((Rh - r) / wd) ** 2)) * (1 - r / rmax) ** 1.5
            core = np.exp(-((Rh / (70 + 150 * bass_s)) ** 2))
            img_h = bg * (0.8 + 1.6 * bass_s) + inten[..., None] * ring * 0.9 + core[..., None] * glow * (0.6 + 1.5 * bass_s)
            img = cv2.resize(img_h.astype(np.float32), (W, H))
        elif scene is not None:
            img = scene.draw(ts, i, smooth, bass_s, seg)
        else:  # ring
            heights = np.concatenate([smooth, smooth[::-1]])
            heights = np.roll(heights, int(i * rot_speed * 0.5))
            L = r0 + 20 + heights * maxlen * (0.55 + 0.45 * bass_s)
            inten = (R <= L[idx]).astype(np.float32) * static
            img = np.ones((H, W, 3), np.float32) * base
            img += inten[..., None] * ring * (0.45 + 0.55 * bass_s)
            small = cv2.resize(inten, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
            img += cv2.resize(cv2.GaussianBlur(small, (0, 0), 6), (W, H))[..., None] * glow * (0.5 + 1.2 * bass_s)
            img += (np.exp(-np.abs(R - r0) / 5.0) * (0.35 + 1.4 * bass_s))[..., None] * glow
        flash = 0.0
        if camera_ is not None:
            img, flash = camera_.apply(np.ascontiguousarray(img, dtype=np.float32), ts, bass_s,
                                       scene.focus(ts) if hasattr(scene, "focus") else None)
            img = camera.bloom(img, 0.45)
            img = camera.leak(img, ts, leak_ph, leak_col, 0.55)
            img = camera.aberration(img, bass_s)
            if flash:
                img = img + 70 * flash
        if scene is None:
            img = img * vign
        if "vhs" in fx:
            img[:, :, 0] = np.roll(img[:, :, 0], 3, 1); img[:, :, 2] = np.roll(img[:, :, 2], -3, 1); img[::3] *= 0.93
        if noise_bank:
            img = img + noise_bank[i % 5]
        if style == "ring":
            img[R < r0] = img[R < r0] * 0.05
            ang = ts * 1.4
            cv2.circle(img, (int(W / 2 + math.cos(ang) * (r0 + 6)), int(H / 2 + math.sin(ang) * (r0 + 6))),
                       5, tuple(float(v) for v in comet), -1, cv2.LINE_AA)
        img = np.clip(img, 0, 255).astype(np.uint8)
        im = Image.fromarray(img)
        if countdown:
            num = max(0, int(num_start * (1 - i / n_frames)))
            d = ImageDraw.Draw(im)
            s_ = str(num)
            bb = d.textbbox((0, 0), s_, font=f_num)
            d.text((W / 2 - (bb[2] - bb[0]) / 2 - bb[0], H / 2 - (bb[3] - bb[1]) / 2 - bb[1]),
                   s_, font=f_num, fill=(255, 255, 255))
        frame = np.asarray(im, np.float32)
        if thumb_path and i == int(n_frames * 0.3):
            _save_thumb(np.clip(frame, 0, 255).astype(np.uint8), thumb_path, thumb_text)
        im = Image.fromarray(np.clip(frame, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        pop = 1 + 0.12 * bass_s
        if hook and not rank:
            draw_center(d, hook, base_sz * pop * (1.35 if ts < 2.5 else 1.0), int(H * (0.085 if H > W else 0.07)))
        show_cta = bool(cta) and any(a_ <= ts <= b_ for a_, b_ in cta_windows)
        yb = H - (150 if H > W else 95)
        if show_cta:
            draw_center(d, cta, base_sz * 0.78, yb, fill=(255, 235, 120))
        elif footer:
            draw_center(d, footer, base_sz * 0.52, yb + 10, fill=(235, 235, 235), stroke=2)
        if rank:
            RANK_COLS = [(70, 160, 255), (60, 220, 110), (255, 200, 40), (170, 110, 255), (255, 90, 170)]
            stage = min(4, int(ts / max(dur, 1) * 5))
            ending = ts > dur - 3.0
            ytop = int(H * 0.045)
            if ending:
                draw_center(d, "How many did you know?", base_sz * 0.95, ytop + int(H * 0.025))
            else:
                draw_center(d, rank["title"], base_sz * 0.80, ytop)
                num = 5 - stage
                label = rank["labels"][stage]
                f = F(base_sz * 1.05)
                txt = f"#{num} {label}"
                x0 = (W - d.textlength(txt, font=f)) / 2
                y0 = ytop + int(H * 0.04)
                d.text((x0, y0), f"#{num}", font=f, fill=RANK_COLS[stage], stroke_width=3, stroke_fill=(0, 0, 0))
                wnum = d.textlength(f"#{num} ", font=f)
                d.text((x0 + wnum, y0), label, font=f, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
                yb2 = y0 + int(base_sz * 1.7)
                for k in range(5):
                    cx = W // 2 + (k - 2) * int(base_sz * 0.9)
                    rad = int(base_sz * (0.30 if k == stage else 0.20))
                    d.ellipse([cx - rad, yb2 - rad, cx + rad, yb2 + rad], fill=RANK_COLS[k] if k <= stage else (70, 70, 80), outline=(0, 0, 0), width=2)
        frame = np.asarray(im, np.float32)
        try:
            ff.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
        except BrokenPipeError:
            break
    ff.stdin.close()
    ff.wait()
    if ff.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError("ffmpeg failed")
    return f"{style}:{template}", dur

if __name__ == "__main__":
    import sys
    print(render(sys.argv[1], sys.argv[2], hook="Late Night Lofi Vibes", footer="new music every day"))
