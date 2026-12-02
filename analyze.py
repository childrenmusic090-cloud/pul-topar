"""analyze.py - a small music analyser (numpy only): tempo, key/mode, energy, brightness and note ONSETS.
It is used (1) to measure what is sounding 'trending', and (2) to drive event-based video formats
(a ball that hits an instrument exactly when a note sounds)."""
import subprocess
import numpy as np

SR = 22050
N_FFT, HOP = 1024, 256
FPS = SR / HOP
MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

def decode(path, max_sec=None):
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR)]
    if max_sec:
        cmd += ["-t", str(max_sec)]
    raw = subprocess.run(cmd + ["-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()

def stft_mag(y):
    if len(y) < N_FFT * 2:
        y = np.pad(y, (0, N_FFT * 2 - len(y)))
    n = 1 + (len(y) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n)[:, None]
    return np.abs(np.fft.rfft(y[idx] * np.hanning(N_FFT).astype(np.float32), axis=1))

def onset_env(mag):
    f = np.fft.rfftfreq(N_FFT, 1 / SR)
    band = (f > 40) & (f < 6000)
    lm = np.log1p(mag[:, band] * 30)
    flux = np.maximum(0, np.diff(lm, axis=0, prepend=lm[:1])).sum(1)
    flux = np.convolve(flux, np.ones(3) / 3, mode="same")
    return flux / (flux.max() + 1e-9)

def tempo(env):
    e = env - np.convolve(env, np.ones(int(FPS)) / FPS, mode="same")
    e = np.maximum(e, 0)
    n = len(e)
    if n < FPS * 4:
        return 0.0, 0.0
    ac = np.correlate(e, e, mode="full")[n - 1:]
    ac = ac / (ac[0] + 1e-9)
    best, best_score = 0.0, -1.0
    for bpm in np.arange(60, 200, 0.5):
        lag = FPS * 60.0 / bpm
        def at(l):
            i = int(l)
            if i + 1 >= len(ac):
                return 0.0
            return ac[i] * (1 - (l - i)) + ac[i + 1] * (l - i)
        score = at(lag) + 0.7 * at(2 * lag) + 0.4 * at(4 * lag)
        score *= np.exp(-0.5 * (np.log2(bpm / 110) / 1.2) ** 2)
        if score > best_score:
            best, best_score = bpm, score
    return float(best), float(best_score)

def key_mode(y, mag=None):
    """Krumhansl-Schmuckler on a chroma built from a long-window (2.7 Hz resolution) averaged spectrum."""
    n_fft, hop = 8192, 4096
    if len(y) < n_fft * 2:
        y = np.pad(y, (0, n_fft * 2 - len(y)))
    n = 1 + (len(y) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n)[:, None]
    power = (np.abs(np.fft.rfft(y[idx] * np.hanning(n_fft).astype(np.float32), axis=1)) ** 2).mean(0)
    f = np.fft.rfftfreq(n_fft, 1 / SR)
    chroma = np.zeros(12)
    for m in range(40, 92):                      # E2 .. G6
        fc = 440.0 * 2 ** ((m - 69) / 12)
        sel = (f > fc * 2 ** (-1 / 24)) & (f < fc * 2 ** (1 / 24))
        if sel.any():
            chroma[m % 12] += np.log1p(power[sel].max() / (power.max() + 1e-12) * 1e4)
    chroma = chroma - chroma.mean()
    best = (-9, 0, "minor")
    for k in range(12):
        for mode, prof in (("major", MAJOR), ("minor", MINOR)):
            c = np.corrcoef(chroma, np.roll(prof, k))[0, 1]
            if c > best[0]:
                best = (c, k, mode)
    return best[1], best[2], float(best[0])

def onsets(y, min_gap=0.12, max_events=400):
    """[(time_s, strength 0..1, pitch_pos 0..1, is_low)] - pitch_pos = log-frequency of the dominant tone."""
    mag = stft_mag(y)
    env = onset_env(mag)
    f = np.fft.rfftfreq(N_FFT, 1 / SR)
    win = int(FPS * 0.5)
    local = np.convolve(env, np.ones(2 * win + 1) / (2 * win + 1), mode="same")
    out, last = [], -9.0
    for i in range(1, len(env) - 2):
        if env[i] >= env[i - 1] and env[i] > env[i + 1] and env[i] > local[i] * 1.25 + 0.06:
            t = i / FPS
            if t - last < min_gap:
                if out and env[i] > out[-1][1]:
                    out[-1] = (t, float(env[i]), out[-1][2], out[-1][3])
                    last = t
                continue
            fr = mag[min(i + 2, len(mag) - 1)]
            band = (f > 130) & (f < 2600)
            low = fr[(f > 30) & (f < 130)].sum() > 0.8 * fr[band].sum()
            fp = f[band][np.argmax(fr[band])]
            pos = float(np.clip((np.log2(fp / 130.0)) / np.log2(2600 / 130.0), 0, 1))
            out.append((t, float(env[i]), pos, bool(low)))
            last = t
    return out[:max_events]

def profile(y):
    mag = stft_mag(y)
    env = onset_env(mag)
    bpm, conf = tempo(env)
    key, mode, kconf = key_mode(y, mag)
    hop = SR // 2
    n = max(1, len(y) // hop)
    rms = np.array([np.sqrt(np.mean(y[i * hop:(i + 1) * hop] ** 2)) for i in range(n)])
    f = np.fft.rfftfreq(N_FFT, 1 / SR)
    cent = float((f[None, :] * mag).sum() / (mag.sum() + 1e-9))
    return dict(bpm=round(bpm, 1), key=NOTES[key], key_idx=key, mode=mode, key_conf=round(kconf, 2),
                energy=round(float(rms.mean()), 3), dynamics=round(float(rms.std() / (rms.mean() + 1e-9)), 2),
                brightness=round(cent), onset_rate=round(len(onsets(y)) / (len(y) / SR), 2))

if __name__ == "__main__":
    import sys
    print(profile(decode(sys.argv[1], 60)))
