"""Mood scenes: a real 'picture' per music genre instead of abstract rings.
   skyline   (lofi)       rainy night city, parallax buildings, glowing windows, moon
   sunset    (chillhop)   dusk sky, sun on the sea, drifting clouds, palms
   aurora    (ambient)    northern lights over mountains, stars, fireflies
   glitch    (phonk)      pulsing hex rings, speed lines, RGB-split + glitch slices
   synthwave (synthwave)  striped sun, neon grid road, mountains, horizon equaliser
Every scene exposes draw(t, i, smooth, bass, seg) -> float32 HxWx3 (0..255)."""
import math, colorsys
import numpy as np, cv2

def hsv(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0, min(1, s)), max(0, min(1, v)))
    return np.array([r * 255, g * 255, b * 255], np.float32)

def vgrad(H, W, stops):
    ys = np.linspace(0, 1, H)
    pos = [p for p, _ in stops]
    cols = np.stack([np.interp(ys, pos, [c[k] for _, c in stops]) for k in range(3)], 1).astype(np.float32)
    return np.repeat(cols[:, None, :], W, axis=1)

def glow_of(layer, W, H, sigma=5, scale=4):
    small = cv2.resize(layer, (max(2, W // scale), max(2, H // scale)), interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(small, (0, 0), sigma), (W, H))

def bars_idx(n, nb):
    return (np.abs(np.linspace(-1, 1, n)) * (nb - 1)).astype(int)


class Skyline:
    def __init__(s, W, H, rnd, hue, **kw):
        s.W, s.H, s.rnd = W, H, rnd
        hor = hsv(hue + 0.06, 0.45, 0.80)
        s.sky = vgrad(H, W, [(0, hsv(hue, 0.6, 0.09)), (0.55, hsv(hue + 0.03, 0.5, 0.33)), (1, hor)])
        s.stars = [(rnd.randrange(W), rnd.randrange(int(H * 0.45)), rnd.random() * 6) for _ in range(80)]
        mx, my, s.mr = int(W * rnd.uniform(0.2, 0.8)), int(H * 0.2), int(H * 0.065)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.hypot(xx - mx, yy - my)
        s.moon_glow = np.exp(-(d / (s.mr * 2.6)) ** 2).astype(np.float32)[..., None]
        s.moon = (d <= s.mr).astype(np.float32)[..., None]
        s.moon_col = hsv(hue + 0.12, 0.12, 1.0)
        s.wcol = hsv(0.10, 0.55, 1.0)
        s.layers = []
        for hmin, hmax, dark, speed, win_p in ((0.28, 0.48, 0.50, 4, 0.0), (0.36, 0.60, 0.72, 11, 0.30), (0.46, 0.78, 0.90, 24, 0.36)):
            mask = np.zeros((H, W), np.uint8)
            em = np.zeros((H, W), np.uint8)
            x = 0
            while x < W:
                bw = rnd.randint(int(W * 0.05), int(W * 0.13))
                bh = int(H * rnd.uniform(hmin, hmax))
                cv2.rectangle(mask, (x, H - bh), (x + bw, H), 255, -1)
                if rnd.random() < 0.25:
                    cv2.line(mask, (x + bw // 2, H - bh), (x + bw // 2, H - bh - int(H * 0.05)), 255, 2)
                if win_p:
                    ww, wh = max(4, int(bw * 0.08)), max(6, int(H * 0.018))
                    for wx in range(x + int(bw * 0.12), x + bw - ww, int(ww * 2.3)):
                        for wy in range(H - bh + int(H * 0.03), H - int(H * 0.02), int(wh * 2.3)):
                            if rnd.random() < win_p:
                                cv2.rectangle(em, (wx, wy), (wx + ww, wy + wh), 255, -1)
                x += bw + rnd.randint(0, int(W * 0.01))
            col = hor * (1 - dark) + hsv(hue, 0.5, 0.05) * dark
            s.layers.append(dict(mask=np.tile(mask.astype(np.float32) / 255, (1, 2))[..., None],
                                 em=np.tile(em.astype(np.float32) / 255, (1, 2))[..., None], col=col, speed=speed))
        n = 110
        s.rx = np.array([rnd.random() * W for _ in range(n)]); s.ry = np.array([rnd.random() * (H + 40) for _ in range(n)])
        s.rv = np.array([rnd.uniform(500, 900) * H / 720 for _ in range(n)])
        s.map_idx = bars_idx(56, 120)

    def draw(s, t, i, smooth, bass, seg):
        W, H = s.W, s.H
        img = s.sky.copy()
        for x, y, ph in s.stars:
            img[y:y + 2, x:x + 2] += 70 + 70 * math.sin(t * 1.6 + ph)
        img += s.moon_glow * s.moon_col * (0.10 + 0.22 * bass)
        img = img * (1 - s.moon) + s.moon * s.moon_col
        for L in s.layers:
            off = int((t * L["speed"]) % W)
            a = L["mask"][:, off:off + W]
            img = img * (1 - a) + a * L["col"]
            if L["speed"] > 5:
                img += L["em"][:, off:off + W] * s.wcol * (0.55 + 0.8 * bass + 0.12 * math.sin(t * 2.1))
        ov = np.zeros((H, W), np.uint8)
        y = (s.ry + t * s.rv) % (H + 40) - 20
        x = (s.rx - y * 0.22) % W
        for k in range(len(x)):
            cv2.line(ov, (int(x[k]), int(y[k])), (int(x[k] - 3), int(y[k] + H * 0.03)), 255, 1)
        img += ov[..., None].astype(np.float32) / 255.0 * np.array([150, 175, 215], np.float32) * 0.45
        bw = W / 56
        bars = np.zeros((H, W), np.float32)
        hh = smooth[s.map_idx] * H * 0.11 + 2
        for k in range(56):
            cv2.rectangle(bars, (int(k * bw + 2), int(H - hh[k])), (int((k + 1) * bw - 2), H), 1.0, -1)
        img += bars[..., None] * s.moon_col * 0.22
        img += glow_of(bars, W, H, 4)[..., None] * s.moon_col * 0.35
        return img


class Sunset:
    def __init__(s, W, H, rnd, hue, **kw):
        s.W, s.H, s.rnd = W, H, rnd
        hz = s.hz = int(H * 0.60)
        top, mid, hor = hsv(hue, 0.6, 0.18), hsv(hue + 0.9, 0.65, 0.65), hsv(hue + 0.08, 0.75, 1.0)
        sky = vgrad(H, W, [(0, top), (hz / H * 0.55, mid), (hz / H, hor), (1, hor)])
        sea = vgrad(H, W, [(0, hsv(hue + 0.02, 0.6, 0.55)), (hz / H, hsv(hue + 0.02, 0.6, 0.55)), (1, hsv(hue + 0.7, 0.7, 0.10))])
        s.base = sky.copy(); s.base[hz:] = sea[hz:]
        s.sx, s.sr = int(W * rnd.uniform(0.35, 0.65)), int(H * 0.11)
        s.sun_col = hsv(hue + 0.10, 0.35, 1.0)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.hypot(xx - s.sx, yy - hz)
        s.sun = ((d <= s.sr) & (yy <= hz)).astype(np.float32)[..., None]
        s.halo = np.exp(-(d / (s.sr * 2.4)) ** 2).astype(np.float32)[..., None]
        c = np.zeros((H, W), np.uint8)
        for _ in range(9):
            cv2.ellipse(c, (rnd.randrange(W), rnd.randrange(int(H * 0.08), int(hz * 0.8))),
                        (rnd.randint(int(W * 0.08), int(W * 0.2)), rnd.randint(int(H * 0.012), int(H * 0.03))), 0, 0, 360, 255, -1)
        s.clouds = np.tile(cv2.GaussianBlur(c, (0, 0), 9).astype(np.float32) / 255, (1, 2))[..., None]
        s.cloud_col = hsv(hue + 0.02, 0.35, 0.95)
        sil = np.zeros((H, W), np.uint8)
        for px in (int(W * rnd.uniform(0.08, 0.2)), int(W * rnd.uniform(0.8, 0.93))):
            cv2.ellipse(sil, (px, hz + 6), (int(W * 0.12), int(H * 0.035)), 0, 180, 360, 255, -1)
            top_ = (px, hz - int(H * 0.2))
            cv2.polylines(sil, [np.array([(px, hz), (px + int(W * 0.012), hz - int(H * 0.1)), top_], np.int32)], False, 255, max(5, W // 90))
            for ang in (-150, -115, -80, -45, -10, 20, 160):
                a = math.radians(ang)
                p1 = (int(top_[0] + math.cos(a) * W * 0.07), int(top_[1] + math.sin(a) * H * 0.07 + H * 0.03))
                cv2.polylines(sil, [np.array([top_, ((top_[0] + p1[0]) // 2, top_[1] - int(H * 0.03)), p1], np.int32)], False, 255, max(3, W // 170))
        s.sil = (sil.astype(np.float32) / 255)[..., None]
        s.sil_col = hsv(hue, 0.5, 0.06)
        s.map_idx = bars_idx(40, 120)

    def draw(s, t, i, smooth, bass, seg):
        W, H, hz = s.W, s.H, s.hz
        img = s.base.copy()
        off = int((t * 6) % W)
        img += s.clouds[:, off:off + W] * s.cloud_col * 0.30
        img += s.halo * s.sun_col * (0.18 + 0.40 * bass)
        img = img * (1 - s.sun) + s.sun * s.sun_col
        rng = np.random.default_rng(i // 3)
        ov = np.zeros((H, W), np.float32)
        for k in range(46):
            yy = hz + 4 + int((k / 46) ** 1.6 * (H - hz))
            ln = int(s.sr * (1.7 - k / 46) * rng.uniform(0.3, 1.0) * (0.7 + 0.8 * bass))
            cx = s.sx + int(rng.normal(0, 6 + k * 0.5))
            cv2.line(ov, (cx - ln, yy), (cx + ln, yy), 1.0, 1 + k // 18)
        img += ov[..., None] * s.sun_col * 0.75
        rows = (0.5 + 0.5 * np.sin(np.arange(H) * 0.9 - t * 2.4))[hz:, None, None] * 14
        img[hz:] += rows
        img = img * (1 - s.sil) + s.sil * s.sil_col
        return img


class Aurora:
    def __init__(s, W, H, rnd, hue, **kw):
        s.W, s.H, s.rnd = W, H, rnd
        s.sky = vgrad(H, W, [(0, hsv(hue + 0.55, 0.7, 0.04)), (0.7, hsv(hue + 0.6, 0.6, 0.16)), (1, hsv(hue + 0.58, 0.5, 0.26))])
        s.stars = [(rnd.randrange(W), rnd.randrange(int(H * 0.7)), rnd.random() * 6) for _ in range(160)]
        hw, hh = W // 2, H // 2
        s.hw, s.hh = hw, hh
        s.yh, s.xh = np.mgrid[0:hh, 0:hw].astype(np.float32)
        s.cols = [hsv(hue, 0.7, 1.0), hsv(hue + 0.12, 0.65, 1.0), hsv(hue - 0.1, 0.7, 1.0)]
        s.ph = [rnd.random() * 6 for _ in range(3)]
        m = np.zeros((H, W), np.uint8)
        for base, amp, col in ((0.80, 0.10, 255), (0.88, 0.07, 255)):
            xs = np.linspace(0, W, 14)
            ys = [H * (base - rnd.random() * amp) for _ in xs]
            pts = np.array(list(zip(xs, ys)) + [(W, H), (0, H)], np.int32)
            cv2.fillPoly(m, [pts], col)
        s.mount = (m.astype(np.float32) / 255)[..., None]
        s.mcol = hsv(hue + 0.6, 0.6, 0.03)
        s.fx = np.array([rnd.random() * W for _ in range(55)]); s.fy = np.array([rnd.uniform(0.55, 0.95) * H for _ in range(55)])
        s.fp = np.array([rnd.random() * 6 for _ in range(55)])
        s.map_idx = bars_idx(48, 120)

    def draw(s, t, i, smooth, bass, seg):
        W, H = s.W, s.H
        img = s.sky.copy()
        for x, y, ph in s.stars:
            img[y:y + 2, x:x + 2] += 60 + 60 * math.sin(t * 0.9 + ph)
        au = np.zeros((s.hh, s.hw, 3), np.float32)
        thick = s.hh * (0.075 + 0.04 * bass)
        for b in range(3):
            yc = s.hh * (0.30 + 0.08 * b) + s.hh * 0.08 * np.sin(s.xh[0] / s.hw * (3.5 + 1.5 * b) + t * (0.35 + 0.12 * b) + s.ph[b]) \
                + s.hh * 0.03 * np.sin(s.xh[0] / s.hw * 9 + t * 0.8 + b)
            d = s.yh - yc[None, :]
            band = np.where(d < 0, np.exp(-((d / (thick * 0.45)) ** 2)), np.exp(-((d / (thick * 2.2)) ** 2)))
            rays = 0.8 + 0.2 * np.sin(s.xh[0] / 14.0 + t * 0.5 + b * 2) + 0.1 * np.sin(s.xh[0] / 5.0 - t * 0.9)
            au += (band * rays[None, :])[..., None] * s.cols[b] * (0.22 + 0.38 * bass)
        img += cv2.resize(au, (W, H))
        for k in range(len(s.fx)):
            y = (s.fy[k] - t * 14) % H
            if y > H * 0.5:
                cv2.circle(img, (int(s.fx[k] + 18 * math.sin(t * 0.7 + s.fp[k])), int(y)), 2, (160 + 80 * bass, 200 + 40 * bass, 120), -1)
        img = img * (1 - s.mount) + s.mount * s.mcol
        return img


class Glitch:
    def __init__(s, W, H, rnd, hue, **kw):
        s.W, s.H, s.rnd = W, H, rnd
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.hypot(xx - W / 2, yy - H * 0.45) / np.hypot(W / 2, H / 2)
        s.bg = (hsv(hue, 0.9, 0.10)[None, None, :] * (1.1 - d[..., None])).astype(np.float32)
        s.ring = hsv(hue, 0.85, 1.0); s.white = np.array([255, 235, 235], np.float32)
        s.m = min(W, H)
        s.map_idx = bars_idx(32, 120)
        s.np = np.random.default_rng(rnd.randrange(10 ** 6))

    def draw(s, t, i, smooth, bass, seg):
        W, H = s.W, s.H
        cx, cy = W // 2, int(H * 0.45)
        img = s.bg * (0.8 + 1.8 * bass)
        ov = np.zeros((H, W, 3), np.uint8)
        for k in range(4):
            r = s.m * (0.13 + 0.09 * k) * (1 + 0.14 * bass)
            rot = t * (0.7 - 0.25 * k) * (-1) ** k
            pts = np.array([(cx + r * math.cos(rot + a * math.pi / 3), cy + r * math.sin(rot + a * math.pi / 3)) for a in range(6)], np.int32)
            cv2.polylines(ov, [pts], True, tuple(int(v) for v in (s.ring if k % 2 == 0 else s.white)), 3 if k % 2 == 0 else 2, cv2.LINE_AA)
        for k, a in enumerate(range(0, 360, 12)):
            r1 = s.m * 0.34
            r2 = r1 + (0.04 + 0.5 * smooth[(k * 3) % 120]) * s.m
            ang = math.radians(a) + t * 0.1
            cv2.line(ov, (int(cx + r1 * math.cos(ang)), int(cy + r1 * math.sin(ang))),
                     (int(cx + r2 * math.cos(ang)), int(cy + r2 * math.sin(ang))), tuple(int(v) for v in s.white * 0.75), 1, cv2.LINE_AA)
        bw = W / 32
        hh = smooth[s.map_idx] * H * 0.22 + 3
        for k in range(32):
            cv2.rectangle(ov, (int(k * bw + 3), int(H - hh[k])), (int((k + 1) * bw - 3), H), tuple(int(v) for v in s.ring * 0.9), -1)
        f = ov.astype(np.float32)
        img = img + f + glow_of(f, W, H, 5) * (0.35 + 0.7 * bass)
        sh = int(2 + 12 * bass)
        img[:, :, 0] = np.roll(img[:, :, 0], sh, 1); img[:, :, 2] = np.roll(img[:, :, 2], -sh, 1)
        if bass > 0.5 and s.np.random() < 0.7:
            for _ in range(3):
                y0 = int(s.np.integers(0, H - 40)); hgt = int(s.np.integers(8, 40))
                img[y0:y0 + hgt] = np.roll(img[y0:y0 + hgt], int(s.np.integers(-90, 90)), 1)
        img[::3] *= 0.88
        d = np.hypot(np.arange(W)[None, :] - W / 2, np.arange(H)[:, None] - H / 2) / np.hypot(W / 2, H / 2)
        return img * (1.05 - 0.6 * d[..., None] ** 2)


class Synthwave:
    def __init__(s, W, H, rnd, hue, **kw):
        s.W, s.H, s.rnd = W, H, rnd
        hz = s.hz = int(H * 0.58)
        sky = vgrad(H, W, [(0, hsv(hue, 0.9, 0.08)), (0.33, hsv(hue + 0.10, 0.9, 0.42)), (hz / H, hsv(hue + 0.26, 0.85, 1.0)), (1, hsv(hue + 0.26, 0.85, 1.0))])
        floor = vgrad(H, W, [(0, hsv(hue, 0.9, 0.05)), (hz / H, hsv(hue, 0.9, 0.05)), (1, hsv(hue, 0.9, 0.16))])
        s.base = sky.copy(); s.base[hz:] = floor[hz:]
        s.stars = [(rnd.randrange(W), rnd.randrange(int(hz * 0.6)), rnd.random() * 6) for _ in range(90)]
        s.cx, s.R = W // 2, int(H * 0.22)
        cy = s.cy = hz - int(s.R * 0.45)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.hypot(xx - s.cx, yy - cy)
        u = np.clip((yy - cy) / max(1, hz - cy), 0, 1)
        cut = (np.sin((yy - cy) * 0.55) > (0.35 - 1.1 * u)) & (yy > cy + s.R * 0.1)
        disc = (d <= s.R) & (yy <= hz) & (~cut)
        s.sun = disc.astype(np.float32)[..., None]
        g = np.clip((yy - (cy - s.R)) / (2 * s.R), 0, 1)[..., None]
        s.sun_rgb = hsv(hue + 0.30, 0.9, 1.0) * (1 - g) + hsv(hue + 0.12, 0.85, 1.0) * g
        s.halo = np.exp(-(d / (s.R * 1.7)) ** 2).astype(np.float32)[..., None]
        m = np.zeros((H, W), np.uint8)
        ln = np.zeros((H, W), np.uint8)
        for k, (hmin, hmax) in enumerate(((0.06, 0.16), (0.03, 0.10))):
            xs = np.linspace(-20, W + 20, 16)
            ys = [hz - H * rnd.uniform(hmin, hmax) for _ in xs]
            pts = np.array(list(zip(xs, ys)) + [(W + 20, hz), (-20, hz)], np.int32)
            cv2.fillPoly(m, [pts], 255)
            cv2.polylines(ln, [np.array(list(zip(xs, ys)), np.int32)], False, 255, 2, cv2.LINE_AA)
        s.mount = (m.astype(np.float32) / 255)[..., None]; s.mline = (ln.astype(np.float32) / 255)[..., None]
        s.mcol = hsv(hue, 0.9, 0.05); s.neon = hsv(hue + 0.55, 0.8, 1.0); s.grid = hsv(hue + 0.12, 0.9, 1.0)
        s.phase, s.last = 0.0, 0.0
        s.map_idx = bars_idx(64, 120)

    def draw(s, t, i, smooth, bass, seg):
        W, H, hz = s.W, s.H, s.hz
        img = s.base.copy()
        for x, y, ph in s.stars:
            img[y:y + 2, x:x + 2] += 80 + 80 * math.sin(t * 1.4 + ph)
        img += s.halo * s.sun_rgb * (0.10 + 0.30 * bass)
        img = img * (1 - s.sun) + s.sun * s.sun_rgb
        img = img * (1 - s.mount) + s.mount * s.mcol + s.mline * s.neon * 0.9
        dt = max(0.0, t - s.last); s.last = t
        s.phase = (s.phase + dt * (0.35 + 0.9 * bass)) % 1.0
        ov = np.zeros((H, W, 3), np.uint8)
        gc = tuple(int(v) for v in s.grid)
        n = 14
        for k in range(n):
            z = ((k + s.phase) / n) % 1.0
            y = int(hz + (H - hz) * z ** 2.2)
            b = 0.25 + 0.75 * z
            cv2.line(ov, (0, y), (W, y), tuple(int(c * b) for c in gc), 1 if z < 0.5 else 2, cv2.LINE_AA)
        for j in range(-14, 15):
            cv2.line(ov, (int(W / 2 + j * W * 0.012), hz), (int(W / 2 + j * W * 0.13), H), tuple(int(c * 0.8) for c in gc), 1, cv2.LINE_AA)
        bw = W / 64
        hh = smooth[s.map_idx] * H * 0.16 + 2
        for k in range(64):
            cv2.rectangle(ov, (int(k * bw + 1), int(hz - hh[k])), (int((k + 1) * bw - 1), hz), tuple(int(v) for v in s.neon), -1)
        f = ov.astype(np.float32)
        return img + f * 0.9 + glow_of(f, W, H, 5) * (0.45 + 0.8 * bass)


class Bounce:
    """A glossy ball hits colourful 'instruments' EXACTLY when a note sounds (event-driven from analyze.onsets),
    kicks make the big pad pulse. The marble-run / xylophone Shorts format."""
    def __init__(s, W, H, rnd, hue, events=None, t0=0.0, exact=False, **kw):
        s.W, s.H, s.rnd = W, H, rnd
        portrait = H > W
        s.dark = rnd.random() < 0.45
        if s.dark:
            s.bg = vgrad(H, W, [(0, hsv(hue, 0.55, 0.10)), (1, hsv(hue + 0.05, 0.6, 0.24))])
        else:
            s.bg = vgrad(H, W, [(0, hsv(hue, 0.14, 0.97)), (1, hsv(hue + 0.04, 0.30, 0.82))])
            sh = np.zeros((H, W), np.uint8)
            for k in range(4):
                x0 = int(W * (0.1 + 0.28 * k))
                cv2.fillPoly(sh, [np.array([(x0, 0), (x0 + int(W * 0.18), 0), (x0 + int(W * 0.55), H), (x0 + int(W * 0.37), H)], np.int32)], 255)
            s.bg *= (1 - 0.13 * cv2.GaussianBlur(sh, (0, 0), 22).astype(np.float32) / 255)[..., None]
        N = 8 if portrait else 11
        s.N = N
        m = W * 0.09
        s.xs = np.linspace(m, W - m, N)
        base = H * (0.70 if portrait else 0.68)
        lo_y, hi_y = H * 0.80, H * (0.40 if portrait else 0.30)
        s.ys = np.array([lo_y + (hi_y - lo_y) * k / (N - 1) + H * 0.03 * (1 if k % 2 else -1) for k in range(N)])
        s.bw, s.bh = (s.xs[1] - s.xs[0]) * 0.82, H * 0.032
        s.cols = [hsv(hue + 0.06 + 0.72 * k / N, 0.75 if s.dark else 0.80, 1.0) for k in range(N)]
        s.r = int(min(W, H) * 0.040)
        s.bokeh = [(rnd.random() * W, rnd.random() * H, rnd.uniform(0.03, 0.09) * min(W, H), rnd.uniform(6, 22), rnd.random() * 6) for _ in range(14)]
        shadow = np.zeros((H, W), np.uint8)
        for x, y in zip(s.xs, s.ys):
            cv2.rectangle(shadow, (int(x - s.bw / 2 + W * 0.012), int(y + H * 0.018)), (int(x + s.bw / 2 + W * 0.012), int(y + H * 0.05)), 255, -1)
        s.shadow = (cv2.GaussianBlur(shadow, (0, 0), 9).astype(np.float32) / 255)[..., None]
        s.shadow_k = 0.35 if not s.dark else 0.55
        hits, kicks = [], []
        for t, st, pos, low in (events or []):
            if low:
                kicks.append(t); continue
            if hits and t - hits[-1][0] < 0.17:
                if st > hits[-1][1]:
                    hits[-1] = (t, st, pos)
                continue
            hits.append((t, st, pos))
        s.ht = np.array([h[0] for h in hits]) if hits else np.array([])
        if hits:
            ps = np.array([h[2] for h in hits])
            posn = ps if exact else 0.5 * (ps - ps.min()) / (np.ptp(ps) + 1e-9) + 0.5 * ps.argsort().argsort() / max(1, len(ps) - 1)
            s.hk = np.minimum(N - 1, (posn * N).astype(int))
        else:
            s.hk = np.array([], int)
        s.bar_hits = [s.ht[s.hk == k] if len(hits) else np.array([]) for k in range(N)]
        s.kicks = np.array(kicks)
        s.sparks, s.trail, s.last_rel = [], [], -1.0
        s.rng = np.random.default_rng(rnd.randrange(10 ** 6))

    def _ball(s, rel):
        W, H = s.W, s.H
        pt = lambda k: (s.xs[k], s.ys[k] - s.bh / 2 - s.r)
        if not len(s.ht):
            return W / 2, -50
        if rel < s.ht[0]:
            ax, ay = pt(s.hk[0])[0], -s.r * 3
            t_a, i = s.ht[0] - 0.9, -1
            xa, ya = ax, ay
            xb, yb = pt(s.hk[0])
            t_b = s.ht[0]
        else:
            i = int(np.searchsorted(s.ht, rel, side="right") - 1)
            xa, ya = pt(s.hk[i]); t_a = s.ht[i]
            if i + 1 < len(s.ht):
                xb, yb = pt(s.hk[i + 1]); t_b = s.ht[i + 1]
            else:
                xb, yb = xa, H * 1.15; t_b = t_a + 0.9
        d = max(0.05, t_b - t_a)
        u = min(1.0, max(0.0, (rel - t_a) / d))
        apex = min(H * 0.40, H * 0.34 * d * d) if i >= 0 else 0
        if i >= 0 and i + 1 >= len(s.ht):
            apex = 0
        return xa + (xb - xa) * u, ya + (yb - ya) * u - 4 * apex * u * (1 - u)

    def focus(s, t):
        return s._ball(t)

    def draw(s, t, i, smooth, bass, seg):
        W, H = s.W, s.H
        rel = t
        img = s.bg.copy()
        img = img * (1 - s.shadow * s.shadow_k)
        glow = np.zeros((H, W, 3), np.float32)
        for bx_, by_, br_, bs_, bp_ in s.bokeh:
            cv2.circle(glow, (int((bx_ + 14 * math.sin(t * 0.4 + bp_)) % W), int((by_ - t * bs_) % H)), int(br_), tuple(float(v) * 0.05 for v in s.cols[int(bp_) % s.N]), -1, cv2.LINE_AA)
        # big kick pad at the bottom centre
        ke = 0.0
        if len(s.kicks):
            j = int(np.searchsorted(s.kicks, rel, side="right") - 1)
            if j >= 0:
                ke = math.exp(-(rel - s.kicks[j]) / 0.16)
        pc = (int(W / 2), int(H * 0.93))
        padc = hsv(0.0 if not s.dark else 0.62, 0.15, 0.96 if not s.dark else 0.55)
        cv2.ellipse(img, pc, (int(W * (0.20 + 0.03 * ke)), int(H * (0.032 + 0.006 * ke))), 0, 0, 360, tuple(float(v) for v in padc), -1, cv2.LINE_AA)
        cv2.ellipse(glow, pc, (int(W * (0.24 + 0.1 * ke)), int(H * (0.04 + 0.02 * ke))), 0, 0, 360, tuple(float(v) * 0.5 * ke for v in s.cols[0]), 2, cv2.LINE_AA)
        # bars
        for k in range(s.N):
            e = 0.0
            hk = s.bar_hits[k]
            if len(hk):
                j = int(np.searchsorted(hk, rel, side="right") - 1)
                if j >= 0:
                    e = math.exp(-(rel - hk[j]) / 0.26)
            x, y = s.xs[k], s.ys[k] + 7 * e
            col = np.clip(s.cols[k] * (0.88 + 0.25 * e) + 120 * e, 0, 255)
            c = tuple(float(v) for v in col)
            x0, x1, hh = int(x - s.bw / 2), int(x + s.bw / 2), s.bh / 2
            cv2.rectangle(img, (x0, int(y - hh)), (x1, int(y + hh)), c, -1, cv2.LINE_AA)
            cv2.circle(img, (x0, int(y)), int(hh), c, -1, cv2.LINE_AA)
            cv2.circle(img, (x1, int(y)), int(hh), c, -1, cv2.LINE_AA)
            cv2.line(img, (x0 + 4, int(y - hh * 0.55)), (x1 - 4, int(y - hh * 0.55)), (255, 255, 255), 2, cv2.LINE_AA)
            if e > 0.05:
                cv2.rectangle(glow, (x0, int(y - hh)), (x1, int(y + hh)), tuple(float(v) * e for v in s.cols[k]), -1)
                cv2.circle(glow, (int(x), int(y)), int(s.bw * (0.55 + 0.9 * (1 - e))), tuple(float(v) * 0.35 * e for v in s.cols[k]), 2, cv2.LINE_AA)
        # spawn sparks for hits that happened since the last frame
        if len(s.ht):
            for idx in np.where((s.ht > s.last_rel) & (s.ht <= rel))[0]:
                k = s.hk[idx]
                for _ in range(10):
                    ang = s.rng.uniform(math.pi * 1.05, math.pi * 1.95)
                    sp = s.rng.uniform(120, 420) * H / 720
                    s.sparks.append([s.xs[k], s.ys[k] - s.bh / 2, math.cos(ang) * sp, math.sin(ang) * sp, 1.0, k])
        s.last_rel = rel
        # ball + trail
        bx, by = s._ball(rel)
        s.trail = (s.trail + [(bx, by)])[-8:]
        for n_, (px, py) in enumerate(s.trail[:-1]):
            cv2.circle(glow, (int(px), int(py)), max(2, int(s.r * (n_ + 1) / 9)), (90 * (n_ + 1) / 8,) * 3, -1, cv2.LINE_AA)
        bc = (60, 60, 70) if not s.dark else (235, 235, 245)
        cv2.circle(img, (int(bx + 3), int(by + 5)), s.r, (0, 0, 0), -1, cv2.LINE_AA) if not s.dark else None
        cv2.circle(img, (int(bx), int(by)), s.r, (235, 70, 80) if not s.dark else bc, -1, cv2.LINE_AA)
        cv2.circle(img, (int(bx - s.r * 0.35), int(by - s.r * 0.38)), max(2, int(s.r * 0.32)), (255, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(glow, (int(bx), int(by)), int(s.r * 1.8), (60 + 60 * bass,) * 3, -1, cv2.LINE_AA)
        # sparks
        dt = 1 / 30.0
        alive = []
        for p in s.sparks:
            p[0] += p[2] * dt; p[1] += p[3] * dt; p[3] += 900 * H / 720 * dt; p[4] -= dt * 2.2
            if p[4] > 0:
                alive.append(p)
                cv2.circle(glow, (int(p[0]), int(p[1])), max(1, int(4 * p[4])), tuple(float(v) * p[4] for v in s.cols[p[5]]), -1, cv2.LINE_AA)
        s.sparks = alive[-200:]
        img = img + glow_of(glow, W, H, 7) * 1.1 + glow * 0.9
        return img


class Notes:
    """Falling-notes piano roll (Synthesia style): every onset becomes a glowing note that lands on a key."""
    def __init__(s, W, H, rnd, hue, events=None, t0=0.0, **kw):
        s.W, s.H = W, H
        portrait = H > W
        s.N = 14 if portrait else 22
        s.kw = W / s.N
        s.ky = int(H * 0.82)
        s.lead = 1.9
        s.speed = s.ky / s.lead
        s.bg = vgrad(H, W, [(0, hsv(hue, 0.6, 0.05)), (1, hsv(hue + 0.06, 0.6, 0.20))])
        lanes = np.zeros((H, W), np.float32)
        for k in range(1, s.N):
            lanes[:s.ky, int(k * s.kw)] = 1
        s.bg += lanes[..., None] * 14
        s.cols = [hsv(hue + 0.05 + 0.75 * k / s.N, 0.7, 1.0) for k in range(s.N)]
        notes, kicks = [], []
        evs = list(events or [])
        pp = np.array([e[2] for e in evs if not e[3]])
        posn = (0.5 * (pp - pp.min()) / (np.ptp(pp) + 1e-9) + 0.5 * pp.argsort().argsort() / max(1, len(pp) - 1)) if len(pp) else pp
        q = 0
        for n_, (t, st, pos, low) in enumerate(evs):
            if low:
                kicks.append(t); continue
            nxt = next((e[0] for e in evs[n_ + 1:] if not e[3]), t + 0.4)
            notes.append((t, float(np.clip(nxt - t - 0.03, 0.12, 0.7)), min(s.N - 1, int(posn[q] * s.N)), st))
            q += 1
        s.notes = notes
        s.nt = np.array([n[0] for n in notes]) if notes else np.array([])
        s.kicks = np.array(kicks)
        s.sparks, s.last_rel = [], -1.0
        s.rng = np.random.default_rng(rnd.randrange(10 ** 6))

    def draw(s, t, i, smooth, bass, seg):
        W, H = s.W, s.H
        rel = t
        img = s.bg.copy()
        glow = np.zeros((H, W, 3), np.float32)
        ke = 0.0
        if len(s.kicks):
            j = int(np.searchsorted(s.kicks, rel, side="right") - 1)
            if j >= 0:
                ke = math.exp(-(rel - s.kicks[j]) / 0.15)
        img += ke * 18
        active = set()
        if len(s.nt):
            lo = int(np.searchsorted(s.nt, rel - 0.8)); hi = int(np.searchsorted(s.nt, rel + s.lead))
            for (th, d, k, st) in s.notes[lo:hi]:
                bottom = s.ky - (th - rel) * s.speed
                top = bottom - d * s.speed
                if bottom > s.ky:
                    bottom = s.ky
                if top >= s.ky or bottom <= 0:
                    continue
                x0, x1 = int(k * s.kw + 4), int((k + 1) * s.kw - 4)
                c = tuple(float(v) for v in s.cols[k])
                cv2.rectangle(img, (x0, int(max(0, top))), (x1, int(bottom)), c, -1, cv2.LINE_AA)
                cv2.rectangle(img, (x0 + 3, int(max(0, top)) + 3), (x1 - 3, int(bottom) - 3), tuple(min(255.0, v + 70) for v in c), 1, cv2.LINE_AA)
                cv2.rectangle(glow, (x0, int(max(0, top))), (x1, int(bottom)), tuple(float(v) * 0.7 for v in s.cols[k]), -1)
                if th <= rel <= th + d:
                    active.add(k)
            for idx in np.where((s.nt > s.last_rel) & (s.nt <= rel))[0]:
                k = s.notes[idx][2]
                for _ in range(8):
                    s.sparks.append([(k + 0.5) * s.kw, s.ky, s.rng.uniform(-90, 90), s.rng.uniform(-420, -120), 1.0, k])
        s.last_rel = rel
        # keyboard
        for k in range(s.N):
            x0, x1 = int(k * s.kw), int((k + 1) * s.kw)
            on = k in active
            col = tuple(float(v) for v in s.cols[k]) if on else (236.0, 236.0, 240.0)
            cv2.rectangle(img, (x0 + 1, s.ky), (x1 - 1, H), col, -1)
            cv2.rectangle(img, (x0 + 1, s.ky), (x1 - 1, H), (30, 30, 40), 1)
            if on:
                cv2.rectangle(glow, (x0, s.ky - 6), (x1, s.ky + 30), tuple(float(v) for v in s.cols[k]), -1)
        dt = 1 / 30.0
        alive = []
        for p in s.sparks:
            p[0] += p[2] * dt; p[1] += p[3] * dt; p[3] += 700 * dt; p[4] -= dt * 2.4
            if p[4] > 0:
                alive.append(p)
                cv2.circle(glow, (int(p[0]), int(p[1])), max(1, int(4 * p[4])), tuple(float(v) * p[4] for v in s.cols[p[5]]), -1, cv2.LINE_AA)
        s.sparks = alive[-250:]
        return img + glow_of(glow, W, H, 7) * 1.0 + glow * 0.55


class Footage:
    """Real stock video as the background: cached at ~60% size, played ping-pong (no visible loop jump),
    graded to the track's colour, brightened by the bass, with a soft equaliser on top."""
    def __init__(s, W, H, rnd, hue, footage=None, **kw):
        s.W, s.H = W, H
        cap = cv2.VideoCapture(footage)
        s.fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        w0, h0 = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        sc_ = max(W / w0, H / h0) * 0.6
        cw, ch = int(w0 * sc_) + 1, int(h0 * sc_) + 1
        frames, n = [], 0
        while len(frames) < 420:
            ok, f = cap.read()
            if not ok:
                break
            n += 1
            f = cv2.cvtColor(cv2.resize(f, (cw, ch), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            y0, x0 = max(0, (ch - int(H * 0.6)) // 2), max(0, (cw - int(W * 0.6)) // 2)
            frames.append(f[y0:y0 + int(H * 0.6), x0:x0 + int(W * 0.6)])
        cap.release()
        if not frames:
            raise RuntimeError("empty footage")
        s.frames = frames
        t = hsv(hue, 0.55, 1.0) / 255.0
        s.mul = (0.50 + 0.55 * t).astype(np.float32)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        s.vign = (1.0 - 0.55 * np.clip(np.hypot(xx - W / 2, yy - H / 2) / np.hypot(W / 2, H / 2), 0, 1) ** 2)[..., None]
        s.bar_col = hsv(hue + 0.05, 0.25, 1.0)
        s.map_idx = bars_idx(48, 120)

    def draw(s, t, i, smooth, bass, seg):
        W, H, n = s.W, s.H, len(s.frames)
        p = int(t * s.fps) % (2 * n)
        f = s.frames[p if p < n else 2 * n - p - 1]
        img = cv2.resize(f, (W, H), interpolation=cv2.INTER_CUBIC).astype(np.float32)
        img = img * s.mul * (0.78 + 0.5 * bass) * s.vign
        bw = W / 48
        hh = smooth[s.map_idx] * H * 0.09 + 2
        bars = np.zeros((H, W), np.float32)
        for k in range(48):
            cv2.rectangle(bars, (int(k * bw + 2), int(H - hh[k])), (int((k + 1) * bw - 2), H), 1.0, -1)
        return img + bars[..., None] * s.bar_col * 0.55 + glow_of(bars, W, H, 4)[..., None] * s.bar_col * 0.35


SCENES = {"skyline": Skyline, "sunset": Sunset, "aurora": Aurora, "glitch": Glitch, "synthwave": Synthwave, "bounce": Bounce, "notes": Notes, "footage": Footage}
EVENT_SCENES = ("bounce", "notes")
SCENE_BY_GENRE = {"lofi": "skyline", "chillhop": "sunset", "ambient": "aurora", "phonk": "glitch", "synthwave": "synthwave"}
SCENE_HUES = {"footage": (0.0, 1.0), "bounce": (0.0, 1.0), "notes": (0.55, 0.9), "skyline": (0.55, 0.75), "sunset": (0.0, 0.06), "aurora": (0.38, 0.52), "glitch": (0.97, 1.03), "synthwave": (0.72, 0.84)}

def build(name, W, H, rnd, hue=None, events=None, footage=None, exact=False):
    lo, hi = SCENE_HUES.get(name, (0, 1))
    hue = hue if hue is not None else rnd.uniform(lo, hi)
    return SCENES[name](W, H, rnd, hue % 1.0, events=events or [], t0=0.0, footage=footage, exact=exact), hue
