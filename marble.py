"""marble.py - the 'marble run' music Shorts format (what is breaking out on YouTube right now):
a ball bounces over colourful instruments and EVERY hit is the sound you hear. Here the music and the picture come from the
SAME list of note events, so the sync is perfect. Original tunes: marimba / xylophone / glockenspiel + woodblock + soft kick.
compose() -> (events, info); events = [(time_s, strength, bar_position 0..1, is_low)], bar k <-> note k (left = low, right = high)."""
import random, wave
import numpy as np
import aimusic
from aimusic import SR, _t, _fade, put, make_ir, fft_conv, lowpass

def marimba(f, dur=1.0):
    t = _t(dur)
    y = np.sin(2 * np.pi * f * t) * np.exp(-4.2 * t) + 0.35 * np.sin(2 * np.pi * 4 * f * t) * np.exp(-14 * t) \
        + 0.08 * np.sin(2 * np.pi * 10 * f * t) * np.exp(-40 * t)
    return _fade(y, 0.001, 0.05)

def xylophone(f, dur=0.8):
    t = _t(dur)
    y = np.sin(2 * np.pi * f * t) * np.exp(-7 * t) + 0.5 * np.sin(2 * np.pi * 3.0 * f * t) * np.exp(-18 * t) \
        + 0.25 * np.sin(2 * np.pi * 6.0 * f * t) * np.exp(-34 * t)
    return _fade(y, 0.0008, 0.04)

def glock(f, dur=1.4):
    t = _t(dur)
    y = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-d * t) for r, a, d in ((1, 1.0, 3.0), (2.76, 0.5, 5.5), (5.4, 0.3, 9), (8.9, 0.15, 14)))
    return _fade(y * 0.8, 0.0008, 0.08)

def woodblock(rng):
    t = _t(0.12)
    return _fade((np.sin(2 * np.pi * 1180 * t) * 0.8 + rng.standard_normal(len(t)) * 0.15) * np.exp(-t * 55), 0.0005, 0.01)

def compose(out_wav, seconds=13.0, seed=None, n_bars=8):
    seed = seed if seed is not None else random.randrange(10 ** 9)
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    bpm = rng.randint(98, 124)
    step = 60.0 / bpm / 2                                   # one eighth note
    major = rng.random() < 0.6
    pent = [0, 2, 4, 7, 9] if major else [0, 3, 5, 7, 10]
    root = 57 + rng.randint(0, 11)
    midi = [root + pent[i % 5] + 12 * (i // 5) for i in range(n_bars)]
    insts = [marimba if k < 3 else (xylophone if k < 6 else glock) for k in range(n_bars)]

    def phrase(start):
        idx, seq = start, []
        for s in range(8):
            if rng.random() < (0.92 if s % 2 == 0 else 0.45):
                idx = min(n_bars - 1, max(0, idx + rng.choice([-2, -1, -1, 0, 1, 1, 2])))
                seq.append((s, idx))
        if not seq or seq[0][0] != 0:
            seq.insert(0, (0, min(n_bars - 1, max(0, start))))
        return seq
    def mutate(seq):
        out = list(seq)
        if len(out) > 2:
            j = rng.randrange(1, len(out)); s, i = out[j]
            out[j] = (s, min(n_bars - 1, max(0, i + rng.choice([-1, 1]))))
        return out
    p1, p2 = phrase(rng.randint(1, 4)), phrase(rng.randint(2, 5))
    bars = [p1, p1, p2, mutate(p1), mutate(p2)]
    while len(bars) * 8 * step < seconds - 1.0:
        bars.append(mutate(rng.choice([p1, p2])))
    bars.append([(0, 0 if major else 0)])                    # end on the tonic
    t0 = 0.95                                                 # the ball falls in first
    events, total = [], t0
    N = int((t0 + len(bars) * 8 * step + 2.4) * SR)
    bus = np.zeros(N, np.float32)
    for b, seq in enumerate(bars):
        bt = t0 + b * 8 * step
        if b < len(bars) - 1:
            put(bus, aimusic.kick(True, nrng), bt, 0.55); events.append((bt, 1.0, 0.5, True))
            put(bus, aimusic.kick(True, nrng), bt + 4 * step, 0.3); events.append((bt + 4 * step, 0.6, 0.5, True))
            put(bus, woodblock(nrng), bt + 2 * step, 0.22); put(bus, woodblock(nrng), bt + 6 * step, 0.22)
        for s, k in seq:
            t = bt + s * step + rng.uniform(-0.004, 0.004)
            vel = 0.85 if s % 4 == 0 else 0.62
            put(bus, insts[k](440.0 * 2 ** ((midi[k] - 69) / 12)), t, vel * 0.8)
            events.append((t, vel, (k + 0.5) / n_bars, False))
            total = max(total, t)
    wet = fft_conv(bus, make_ir(1.1, nrng)) * 0.22
    mix = lowpass(bus + wet, 9000)
    mix = mix[: int((total + 1.6) * SR)]
    n = len(mix)
    mix[-int(0.5 * SR):] *= np.linspace(1, 0, int(0.5 * SR), dtype=np.float32)
    mix = np.tanh(mix / (np.percentile(np.abs(mix), 99.5) + 1e-9) * 0.9)
    mix *= 0.89 / (np.abs(mix).max() + 1e-9)
    pcm = (np.repeat(mix[:, None], 2, 1) * 32767).astype(np.int16)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    events.sort(key=lambda e: e[0])
    return events, dict(bpm=bpm, mode="major" if major else "minor", seconds=n / SR, notes=sum(1 for e in events if not e[3]), seed=seed)
