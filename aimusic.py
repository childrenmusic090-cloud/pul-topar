"""aimusic.py - ORIGINAL music composed by code (no samples, nothing copyrighted, free, CPU only).
An LLM (Gemini/Groq, free tiers) may choose the 'spec' (style, tempo, key, chords) from today's trends;
this module turns the spec into a finished stereo track. Styles: lofi, chillhop, ambient, phonk, synthwave."""
import numpy as np, random, wave, json, re, math

SR = 44100
SCALES = {"minor": [0, 2, 3, 5, 7, 8, 10], "major": [0, 2, 4, 5, 7, 9, 11]}
STYLES = {
    "lofi":      dict(bpm=(68, 84),   modes=["minor", "minor", "major"], swing=(0.10, 0.22), lp=3800, rev=1.7, crackle=1.0, wobble=1),
    "chillhop":  dict(bpm=(86, 98),   modes=["minor", "major"],          swing=(0.08, 0.16), lp=7000, rev=1.4, crackle=0.5, wobble=1),
    "ambient":   dict(bpm=(58, 70),   modes=["minor", "major"],          swing=(0.0, 0.0),   lp=7500, rev=3.8, crackle=0.0, wobble=0),
    "phonk":     dict(bpm=(128, 146), modes=["minor"],                   swing=(0.0, 0.05),  lp=10000, rev=1.3, crackle=0.0, wobble=0),
    "synthwave": dict(bpm=(98, 116),  modes=["minor", "minor", "major"], swing=(0.0, 0.0),   lp=9000, rev=2.4, crackle=0.0, wobble=0),
}
PROGS = {"minor": [[0, 5, 2, 6], [0, 3, 5, 4], [0, 6, 5, 6], [5, 6, 0, 0], [0, 2, 5, 6]],
         "major": [[0, 5, 3, 4], [0, 4, 5, 3], [1, 4, 0, 5], [3, 4, 2, 5]]}
SECTIONS = {  # chords, bass, drums(1 full, .5 hats only), melody(1 full, .5 sparse)
    "intro": (1, 0, 0, 0), "A": (1, 1, 1, 0), "B": (1, 1, 1, 1),
    "break": (1, 0, 0.5, 1), "B2": (1, 1, 1, 1), "outro": (1, 0, 0, 0.5)}

def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)

# ------------------------------------------------------------------ spec
def normalize_spec(spec, genre, rng):
    spec = dict(spec or {})
    style = spec.get("style") if spec.get("style") in STYLES else (genre if genre in STYLES else "lofi")
    st = STYLES[style]
    def num(k, lo, hi, default, cast=float):
        try:
            return min(hi, max(lo, cast(spec.get(k, default))))
        except Exception:
            return default
    bpm = int(num("bpm", st["bpm"][0], st["bpm"][1], rng.randint(*st["bpm"]), float))
    mode = spec.get("mode") if spec.get("mode") in SCALES else rng.choice(st["modes"])
    key = int(num("key", 0, 11, rng.randint(0, 11), float))
    prog = spec.get("progression")
    if not (isinstance(prog, list) and len(prog) == 4 and all(isinstance(x, int) and 0 <= x <= 6 for x in prog)):
        prog = rng.choice(PROGS[mode])
    swing = num("swing", 0.0, 0.3, rng.uniform(*st["swing"]) if st["swing"][1] else 0.0)
    return dict(style=style, bpm=bpm, mode=mode, key=key, progression=prog, swing=swing)

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
SCENE_NAMES = ["skyline", "sunset", "aurora", "glitch", "synthwave"]
STYLE_DESC = {
    "lofi": "lo-fi hip hop beat with dusty vinyl crackle, warm Fender Rhodes chords, soft boom-bap drums, a mellow upright bass and a gentle plucked melody",
    "chillhop": "chillhop instrumental with bright jazzy electric piano, tight swung drums, warm bass, light guitar licks and airy pads",
    "ambient": "ambient cinematic soundscape with evolving pads, soft bell textures, a deep sub drone and long reverb tails, no drums",
    "phonk": "dark drift phonk with heavy distorted 808 bass, a Memphis-style cowbell melody, snappy claps, fast hi-hat rolls and eerie pads",
    "synthwave": "retro synthwave with pulsing arpeggiated bass, gated-reverb snare, lush analog pads and a soaring lead synth"}

def default_prompt(spec):
    return (f"A 2-minute {STYLE_DESC[spec['style']]}. Tempo {spec['bpm']} BPM, in {NOTE_NAMES[spec['key']]} {spec['mode']}. "
            "Clear structure: intro, build-up, main section with a memorable hook, short breakdown, final main section, outro. "
            "Instrumental only, no vocals. Original composition.")

def make_brief(genre, trend, rng):
    """One LLM call returns BOTH the music brief and the matching visual theme (scene + colour),
    so picture and sound always belong together. Falls back to templates without any key."""
    raw = {}
    try:
        import captions, config
        p = ("You are the creative director of a YouTube music channel. Today's chosen genre: %s. Trending hashtags: %s. "
             "Trending keywords in popular music Shorts: %s. Popular title styles (do NOT copy): %s.\n"
             "Design ONE original instrumental that matches what is trending right now in this genre, plus the visual theme for its video. "
             "Never name real artists or songs. Return ONLY JSON: "
             '{"style":"lofi|chillhop|ambient|phonk|synthwave","scene":"skyline|sunset|aurora|glitch|synthwave",'
             '"bpm":int,"key":0-11,"mode":"minor|major","progression":[4 ints 0-6],"swing":0.0-0.25,'
             '"flavor":"normal|slowed|sped_up","hue":0.0-1.0,"mood":"max 6 words",'
             '"music_prompt":"one paragraph for an AI music model: genre blend, specific instruments, BPM, key, mood, '
             'structure with sections, about 2 minutes, instrumental only, original, no artist names"}') % (
            genre, ", ".join(trend.get("hashtags", [])[:10]),
            ", ".join(f"{k}({v})" for k, v in list(trend.get("keywords", {}).items())[:10]) or "none",
            " | ".join(trend.get("title_samples", [])[:5]))
        snd = trend.get("sound")
        if snd:
            p += ("\nMEASURED sound of today's top charts (analysis of real tracks): median tempo %s BPM, energy %s (0-1), "
                  "brightness %s Hz, %d%% minor keys. Listener descriptions of the top tracks: %s. "
                  "Steer the brief toward a similar tempo, energy and production feel, but keep it ORIGINAL." % (
                      snd["bpm"], snd["energy"], snd["brightness"], int(snd["minor_share"] * 100), " | ".join(snd.get("descriptions", [])) or "n/a"))
        for fn, ok in ((captions._gemini, config.GEMINI_API_KEY), (captions._groq, config.GROQ_API_KEY)):
            if not ok:
                continue
            try:
                txt = re.sub(r"^```json|```$", "", fn(p).strip(), flags=re.M).strip()
                raw = json.loads(txt)
                break
            except Exception as e:
                print(f"[aimusic] {fn.__name__} brief failed: {e}")
    except Exception as e:
        print("[aimusic] LLM brief skipped:", e)
    raw = raw if isinstance(raw, dict) else {}
    brief = normalize_spec(raw, genre, rng)
    brief["scene"] = raw.get("scene") if raw.get("scene") in SCENE_NAMES else None
    try:
        h = float(raw.get("hue"))
        brief["hue"] = h % 1.0
    except Exception:
        brief["hue"] = None
    brief["flavor"] = raw.get("flavor") if raw.get("flavor") in ("normal", "slowed", "sped_up") else "normal"
    if brief["style"] not in ("lofi", "chillhop") and brief["flavor"] == "slowed" and rng.random() < 0.5:
        brief["flavor"] = "normal"
    brief["mood"] = str(raw.get("mood", ""))[:40]
    mp = str(raw.get("music_prompt", "")).strip()
    if len(mp) < 40:
        mp = default_prompt(brief)
    if "instrumental" not in mp.lower():
        mp += " Instrumental only, no vocals."
    brief["music_prompt"] = mp[:1500] + " Original composition; do not imitate any existing song or artist."
    return brief

def make_spec(genre, trend, rng):
    """Ask the free LLM for trend-aware parameters; always falls back to random."""
    raw = {}
    try:
        import captions, config
        p = ("You are a music producer for a YouTube music channel. Genre today: %s. Trending hashtags: %s. "
             "Popular title styles (do not copy): %s. Choose parameters for an ORIGINAL instrumental that fits what is "
             "trending in this genre. Never reference real songs or artists. Return ONLY JSON: "
             '{"style":"lofi|chillhop|ambient|phonk|synthwave","bpm":int,"key":0-11,"mode":"minor|major",'
             '"progression":[4 ints each 0-6],"swing":0.0-0.25}') % (
            genre, ", ".join(trend.get("hashtags", [])[:10]), " | ".join(trend.get("title_samples", [])[:5]))
        for fn, ok in ((captions._gemini, config.GEMINI_API_KEY), (captions._groq, config.GROQ_API_KEY)):
            if not ok:
                continue
            try:
                txt = re.sub(r"^```json|```$", "", fn(p).strip(), flags=re.M).strip()
                raw = json.loads(txt)
                break
            except Exception as e:
                print(f"[aimusic] {fn.__name__} spec failed: {e}")
    except Exception as e:
        print("[aimusic] LLM spec skipped:", e)
    return normalize_spec(raw if isinstance(raw, dict) else {}, genre, rng)

# ------------------------------------------------------------- instruments
def _t(dur):
    return np.arange(int(dur * SR), dtype=np.float64) / SR

def _fade(y, a=0.004, r=0.03):
    y = y.astype(np.float32)
    na, nr = int(a * SR), int(r * SR)
    if na > 0 and len(y) > na:
        y[:na] *= np.linspace(0, 1, na, dtype=np.float32)
    if nr > 0 and len(y) > nr:
        y[-nr:] *= np.linspace(1, 0, nr, dtype=np.float32)
    return y

def epiano(f, dur):
    t = _t(dur + 0.1)
    idx = 1.4 * np.exp(-5 * t) + 0.15
    y = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t))
    y += 0.3 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-9 * t)
    return _fade(y * np.exp(-1.3 * t), 0.003, 0.06)

def pad(f, dur):
    t = _t(dur + 1.0)
    y = sum(2 * ((f * (1 + d) * t) % 1) - 1 for d in (-0.006, 0.0, 0.007)) / 3
    env = np.minimum(1, t / 0.5) * np.clip((dur + 1.0 - t) / 1.0, 0, 1)
    return (y * env).astype(np.float32)

def bell(f, dur):
    t = _t(dur + 0.2)
    y = np.sin(2 * np.pi * f * t + 1.8 * np.sin(2 * np.pi * 3.5 * f * t) * np.exp(-6 * t)) * np.exp(-2.2 * t)
    return _fade(y, 0.002, 0.08)

def pluck(f, dur):
    t = _t(dur + 0.1)
    y = (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-8 * t)) * np.exp(-4.5 * t)
    return _fade(y, 0.002, 0.05)

def lead(f, dur):
    t = _t(dur + 0.15)
    fv = f * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t / 0.3))
    ph = 2 * np.pi * np.cumsum(fv) / SR
    saw = 2 * ((ph / (2 * np.pi)) % 1) - 1
    y = 0.6 * saw + 0.4 * np.sign(np.sin(ph * 1.003))
    env = np.minimum(1, t / 0.01) * (0.65 + 0.35 * np.exp(-3 * t))
    return _fade(y * env * 0.7, 0.005, 0.1)

def sub(f, dur):
    t = _t(dur + 0.05)
    y = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * 2 * f * t)
    return _fade(y * np.exp(-0.8 * t), 0.01, 0.05)

def b808(f, dur):
    t = _t(dur)
    ph = 2 * np.pi * np.cumsum(f * (1 + 1.2 * np.exp(-t * 30))) / SR
    return _fade(np.tanh(2.2 * np.sin(ph)) * np.exp(-t * 1.6), 0.003, 0.05)

def arp_bass(f, dur):
    t = _t(dur)
    saw = 2 * ((f * t) % 1) - 1
    return _fade(saw * np.exp(-6 * t) * 0.8, 0.002, 0.02)

def kick(soft, rng):
    t = _t(0.35)
    ph = 2 * np.pi * np.cumsum(46 + 95 * np.exp(-t * 30)) / SR
    y = np.sin(ph) * np.exp(-t * (11 if soft else 8))
    y += 0.25 * rng.standard_normal(len(t)) * np.exp(-t * 220)
    return _fade(y, 0.001, 0.02)

def snare(soft, rng):
    t = _t(0.22)
    n = rng.standard_normal(len(t))
    n = np.diff(n, prepend=0)
    y = n * np.exp(-t * (20 if soft else 26)) * 0.7 + 0.45 * np.sin(2 * np.pi * 188 * t) * np.exp(-t * 30)
    return _fade(y, 0.001, 0.02)

def clap(rng):
    t = _t(0.25)
    n = np.diff(rng.standard_normal(len(t)), prepend=0)
    env = sum(np.exp(-np.clip(t - d, 0, None) * 60) * (t >= d) for d in (0, 0.011, 0.022, 0.034))
    return _fade(n * env * np.exp(-t * 9) * 0.35, 0.001, 0.03)

def hat(open_, rng):
    t = _t(0.28 if open_ else 0.06)
    n = np.diff(rng.standard_normal(len(t)), prepend=0)
    return _fade(n * np.exp(-t * (16 if open_ else 80)) * 0.45, 0.0005, 0.01)

def cowbell():
    t = _t(0.3)
    y = (np.sign(np.sin(2 * np.pi * 562 * t)) + np.sign(np.sin(2 * np.pi * 845 * t))) * 0.5
    return _fade(y * np.exp(-t * 14) * 0.35, 0.001, 0.02)

# -------------------------------------------------------------------- DSP
def put(bus, sig, t0, gain=1.0):
    i = int(t0 * SR)
    if i < 0 or i >= len(bus):
        return
    j = min(len(bus), i + len(sig))
    bus[i:j] += sig[:j - i] * gain

def lowpass(x, fc, order=4):
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    return np.fft.irfft(X / (1 + (f / fc) ** order), n).astype(np.float32)

def fft_conv(x, ir):
    n = len(x) + len(ir) - 1
    nf = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(x, nf) * np.fft.rfft(ir, nf), nf)[:len(x)].astype(np.float32)

def make_ir(seconds, nrng):
    m = int(seconds * SR)
    ir = nrng.standard_normal(m) * np.exp(-6.9 * np.arange(m) / (SR * seconds))
    ir = np.convolve(ir, np.ones(10) / 10, mode="same")
    return (ir / np.sqrt(np.sum(ir ** 2))).astype(np.float32)

# ------------------------------------------------------------------ compose
def chord_notes(root, mode, degree, sevenths, ninth):
    sc = SCALES[mode]
    idxs = [degree, degree + 2, degree + 4] + ([degree + 6] if sevenths else []) + ([degree + 8] if ninth else [])
    notes = [root + sc[i % 7] + 12 * (i // 7) for i in idxs]
    shift = round((62 - float(np.mean(notes))) / 12) * 12
    return sorted(n + shift for n in notes)

def bass_note(root, mode, degree, lo, hi):
    n = root + SCALES[mode][degree % 7]
    while n > hi:
        n -= 12
    while n < lo:
        n += 12
    return n

def compose(spec, out_wav, target_sec=150, seed=None):
    seed = seed if seed is not None else random.randrange(10 ** 9)
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    spec = dict(spec)
    style, bpm, mode, key, prog, swing = (spec[k] for k in ("style", "bpm", "mode", "key", "progression", "swing"))
    st = STYLES[style]
    beat = 60.0 / bpm
    step = beat / 4
    bar = beat * 4
    plan = ["intro", "A", "A", "B", "B", "break", "B2", "B2", "outro"]
    while bar * 4 * len(plan) < target_sec:
        plan.insert(-1, "B2")
    nbars = 4 * len(plan)
    total = nbars * bar
    N = int((total + 4.0) * SR)
    chords_b, bass_b, drums_b, mel_b, duck = (np.zeros(N, np.float32) for _ in range(5))
    root = 48 + key
    soft = style in ("lofi", "chillhop")
    sev = style in ("lofi", "chillhop", "ambient")
    pent = [0, 2, 4, 7, 9] if mode == "major" else [0, 3, 5, 7, 10]
    kick_pats = {"lofi": [[0, 10], [0, 7, 10], [0, 6, 10]], "chillhop": [[0, 10], [0, 6, 10, 14]],
                 "phonk": [[0, 6, 10], [0, 3, 6, 10], [0, 6, 10, 13]], "synthwave": [[0, 4, 8, 12]], "ambient": [[]]}
    kpat = rng.choice(kick_pats[style])
    cow_steps = sorted(rng.sample([0, 2, 3, 6, 8, 10, 11, 14], 5))
    motif_rhythm = [sorted(rng.sample([0, 2, 3, 4, 6, 7, 8, 10, 11, 12, 14], rng.randint(3, 5))) for _ in range(2)]
    prev_m = 72

    def hit(bus, sig, t0, gain):
        put(bus, sig, t0 + rng.uniform(-0.006, 0.006), gain * rng.uniform(0.88, 1.0))

    for u, sec in enumerate(plan):
        ch, bs, dr, me = SECTIONS[sec]
        for b in range(4):
            gb = u * 4 + b
            deg = prog[b % 4]
            t0 = gb * bar
            notes = chord_notes(root, mode, deg, sev, style == "lofi" and rng.random() < 0.5)
            bnote = bass_note(root, mode, deg, 28 if style == "phonk" else 33, 40 if style == "phonk" else 46)
            # ---- chords
            if ch:
                if style in ("lofi", "chillhop"):
                    for k, n in enumerate(notes):
                        put(chords_b, epiano(hz(n), bar * 0.9), t0 + k * 0.012, 0.5)
                    if rng.random() < 0.6 and sec != "intro":
                        for k, n in enumerate(notes):
                            put(chords_b, epiano(hz(n), beat * 0.7), t0 + 10 * step + swing * step + k * 0.01, 0.28)
                else:
                    for n in notes:
                        put(chords_b, pad(hz(n), bar), t0, 0.22 if style != "ambient" else 0.3)
            # ---- drums
            for s in range(16):
                ts = t0 + s * step + (swing * step if s % 2 else 0.0)
                if dr == 1 and s in kpat:
                    hit(drums_b, kick(soft, nrng), ts, 0.95 if s == 0 else 0.7)
                    put(duck, np.exp(-_t(0.25) / 0.09).astype(np.float32), ts)
                if dr >= 1 and style != "ambient" and s in (4, 12):
                    hit(drums_b, snare(soft, nrng), ts, 0.55 if soft else 0.8)
                    if style in ("phonk", "synthwave"):
                        hit(drums_b, clap(nrng), ts, 0.7)
                if dr and style != "ambient":
                    if style == "synthwave":
                        if s in (2, 6, 10, 14):
                            hit(drums_b, hat(True, nrng), ts, 0.45)
                    elif style == "phonk":
                        v = 0.5 if s % 2 == 0 else 0.25
                        if b % 2 == 1 and s >= 13:
                            v = 0.55
                        hit(drums_b, hat(False, nrng), ts, v)
                        if dr == 1 and s in cow_steps:
                            hit(drums_b, cowbell(), ts, 0.55)
                    else:
                        if s % 2 == 0:
                            hit(drums_b, hat(s % 8 == 6 and sec == "B2", nrng), ts, 0.42 if s % 4 else 0.55)
                        elif rng.random() < 0.22:
                            hit(drums_b, hat(False, nrng), ts, 0.18)
            # ---- bass
            if bs:
                if style in ("lofi", "chillhop"):
                    put(bass_b, sub(hz(bnote), step * 6), t0, 0.9)
                    if rng.random() < 0.65:
                        put(bass_b, sub(hz(bnote + 7), step * 3), t0 + 10 * step + swing * step, 0.65)
                elif style == "phonk":
                    for s in kpat:
                        put(bass_b, b808(hz(bnote), step * 5), t0 + s * step, 0.95)
                    if rng.random() < 0.5:
                        put(bass_b, b808(hz(bnote + 7), step * 2.5), t0 + 13 * step, 0.7)
                elif style == "synthwave":
                    for s in range(16):
                        put(bass_b, arp_bass(hz(bnote + (12 if s % 4 == 2 else 0)), step * 0.9), t0 + s * step, 0.55)
            elif style == "ambient" and ch:
                put(bass_b, sub(hz(bnote - 12 if bnote > 36 else bnote), bar), t0, 0.5)
            # ---- melody
            if me:
                rhythm = motif_rhythm[b % 2]
                if me == 0.5:
                    rhythm = rhythm[:1]
                if style == "ambient":
                    rhythm = [0, 8] if b % 2 == 0 else [4]
                for k, s in enumerate(rhythm):
                    strong = s in (0, 4, 8, 12)
                    allowed = {n % 12 for n in notes} if strong else {(root + p) % 12 for p in pent}
                    cands = [m for m in range(60, 85) if m % 12 in allowed]
                    cands = [m for m in cands if abs(m - prev_m) <= 5] or cands
                    m = rng.choice(cands)
                    prev_m = m
                    ln = step * rng.choice([1.5, 2, 3, 4]) if style != "ambient" else beat * 4
                    ts = t0 + s * step + (swing * step if s % 2 else 0.0)
                    inst = {"lofi": pluck, "chillhop": epiano, "ambient": bell, "phonk": bell, "synthwave": lead}[style]
                    put(mel_b, inst(hz(m), ln), ts, 0.5 if style != "synthwave" else 0.4)

    # ------------------------------------------------------------ mix
    if style in ("synthwave", "phonk"):
        chords_b *= (1 - 0.55 * np.clip(duck, 0, 1))
    wet_src = chords_b * 0.7 + mel_b * 1.0
    ir_l, ir_r = make_ir(st["rev"], nrng), make_ir(st["rev"], nrng)
    wet_l, wet_r = fft_conv(wet_src, ir_l), fft_conv(wet_src, ir_r)
    bgain = {"lofi": 0.55, "chillhop": 0.6, "ambient": 0.7}.get(style, 0.9)
    dry = chords_b * 0.9 + bass_b * bgain + drums_b * 0.9 + mel_b * 0.8
    wet_gain = 0.55 if style == "ambient" else 0.35
    left = dry + wet_gain * wet_l
    right = dry + wet_gain * wet_r
    left, right = lowpass(left, st["lp"]), lowpass(right, st["lp"])
    if st["crackle"]:
        imp = (nrng.random(N) < (16 / SR)) * nrng.standard_normal(N) * 0.18
        crack = np.convolve(imp, np.array([1, -0.6, 0.2]), mode="same") * st["crackle"]
        hiss = np.diff(nrng.standard_normal(N), prepend=0) * 0.004 * st["crackle"]
        left = left + crack + hiss
        right = right + np.roll(crack, 3) + hiss * 0.8
    if st["wobble"]:
        tt = np.arange(N) / SR
        d = 22 * np.sin(2 * np.pi * 0.35 * tt) + 9 * np.sin(2 * np.pi * 1.1 * tt + 1.0)
        idx = np.clip(np.arange(N) + d, 0, N - 1)
        left, right = np.interp(idx, np.arange(N), left), np.interp(idx, np.arange(N), right)
    cut = int((total + 2.5) * SR)
    left, right = left[:cut].astype(np.float32), right[:cut].astype(np.float32)
    flavor = spec.get("flavor", "normal")
    if flavor in ("slowed", "sped_up"):               # trending Shorts production styles
        fct = 0.84 if flavor == "slowed" else 1.22
        pos = np.arange(0, len(left) - 1, fct)
        left, right = np.interp(pos, np.arange(len(left)), left).astype(np.float32), np.interp(pos, np.arange(len(right)), right).astype(np.float32)
        if flavor == "slowed":
            ir = make_ir(2.6, nrng)
            left = lowpass(left, 5200) + 0.28 * fft_conv(left, ir)
            right = lowpass(right, 5200) + 0.28 * fft_conv(right, ir[::-1].copy())
    fi, fo = int(0.4 * SR), int(3.0 * SR)
    for arr in (left, right):
        arr[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)
        arr[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)
    peak = float(np.percentile(np.abs(np.concatenate([left[::7], right[::7]])), 99.7)) + 1e-9
    gain = 0.8 / peak
    left, right = np.tanh(left * gain * 1.15), np.tanh(right * gain * 1.15)
    m = max(float(np.abs(left).max()), float(np.abs(right).max()), 1e-9)
    left, right = left * (0.89 / m), right * (0.89 / m)
    pcm = (np.stack([left, right], 1) * 32767).astype(np.int16)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return dict(seconds=len(left) / SR, spec=spec, seed=seed, bpm=bpm)
