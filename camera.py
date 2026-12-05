"""camera.py - a virtual camera + cinematic post-processing, so the picture is never static:
   * several 'camera moves' (push-in, pull-out, pans, tilts, roll, orbit, follow-the-ball)
   * HARD CUTS between moves on strong beats, each cut with a quick whip-zoom + flash
   * bass 'punch' zoom, optional shake (phonk/glitch)
   * bloom (bright parts glow), chromatic aberration on hits, drifting light leaks."""
import math
import numpy as np, cv2

def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)

PRESETS = {
    "push":    dict(z=(1.08, 1.26), p=((0, 0), (0, 0)), roll=(0, 0)),
    "pull":    dict(z=(1.28, 1.09), p=((0, 0), (0, 0)), roll=(0, 0)),
    "pan_l":   dict(z=(1.17, 1.17), p=((0.040, 0.0), (-0.040, 0.0)), roll=(0, 0)),
    "pan_r":   dict(z=(1.17, 1.17), p=((-0.040, 0.0), (0.040, 0.0)), roll=(0, 0)),
    "tilt_up": dict(z=(1.17, 1.20), p=((0, 0.040), (0, -0.040)), roll=(0, 0)),
    "tilt_dn": dict(z=(1.20, 1.17), p=((0, -0.040), (0, 0.040)), roll=(0, 0)),
    "roll_l":  dict(z=(1.20, 1.22), p=((0, 0), (0, 0)), roll=(-3.0, 3.0)),
    "roll_r":  dict(z=(1.22, 1.20), p=((0, 0), (0, 0)), roll=(3.0, -3.0)),
    "orbit":   dict(z=(1.15, 1.15), p="orbit", roll=(-1.5, 1.5)),
}

class Camera:
    def __init__(self, W, H, dur, rnd, cut_candidates=None, shake=0.0, can_follow=False, calm=False):
        self.W, self.H, self.rnd, self.shake, self.calm = W, H, rnd, shake, calm
        names = list(PRESETS) + (["follow", "follow"] if can_follow else [])
        cuts = [0.0]
        cands = sorted(cut_candidates or [])
        t = 0.0
        while True:
            lo, hi = (4.0, 7.0) if calm else (2.6, 4.8)
            target = t + rnd.uniform(lo, hi)
            if target > dur - 1.5:
                break
            near = [c for c in cands if target - 0.8 <= c <= target + 0.8]
            t = near[0] if near else target
            cuts.append(t)
        self.cuts = cuts + [dur + 10]
        self.segs, prev = [], None
        for _ in cuts:
            pick = rnd.choice([n for n in names if n != prev])
            self.segs.append(pick); prev = pick
        self.fx, self.fy = W / 2, H / 2          # follow state (low-passed)

    def _seg(self, ts):
        for k in range(len(self.segs)):
            if self.cuts[k] <= ts < self.cuts[k + 1]:
                return k
        return len(self.segs) - 1

    def apply(self, img, ts, bass, focus=None):
        """Returns (warped image, cut_flash 0..1)."""
        W, H = self.W, self.H
        k = self._seg(ts)
        t0, t1 = self.cuts[k], self.cuts[k + 1]
        u = smooth((ts - t0) / max(0.5, t1 - t0))
        name = self.segs[k]
        cx, cy, roll = W / 2, H / 2, 0.0
        if name == "follow" and focus is not None:
            z = 1.38 + 0.04 * u
            self.fx += (focus[0] - self.fx) * 0.12
            self.fy += (focus[1] - self.fy) * 0.12
            lim_x, lim_y = W * (1 - 1 / z) / 2, H * (1 - 1 / z) / 2
            cx = min(W / 2 + lim_x, max(W / 2 - lim_x, self.fx))
            cy = min(H / 2 + lim_y, max(H / 2 - lim_y, self.fy))
        else:
            p = PRESETS.get(name, PRESETS["push"])
            z = p["z"][0] + (p["z"][1] - p["z"][0]) * u
            roll = p["roll"][0] + (p["roll"][1] - p["roll"][0]) * u
            if p["p"] == "orbit":
                ang = ts * 0.6
                cx += math.cos(ang) * W * 0.025; cy += math.sin(ang) * H * 0.025
            else:
                (ax, ay), (bx, by) = p["p"]
                cx += (ax + (bx - ax) * u) * W; cy += (ay + (by - ay) * u) * H
        tt = ts - t0
        flash = 0.0
        if k > 0 and tt < 0.25:                       # whip-zoom on every hard cut
            f = (1 - tt / 0.25) ** 2
            z += 0.13 * f; flash = f
        z += 0.045 * bass                              # bass punch
        if self.shake:
            cx += self.shake * W * (math.sin(ts * 41) + 0.7 * math.sin(ts * 23 + 1.3)) * (0.3 + bass)
            cy += self.shake * H * (math.sin(ts * 37 + 0.4) + 0.7 * math.sin(ts * 19)) * (0.3 + bass)
            roll += 1.2 * self.shake * 100 * math.sin(ts * 29) * bass
        M = cv2.getRotationMatrix2D((cx, cy), roll, z)
        M[0, 2] += W / 2 - cx
        M[1, 2] += H / 2 - cy
        return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT), flash

def bloom(img, k=0.55):
    H, W = img.shape[:2]
    small = cv2.resize(img, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    glow = cv2.GaussianBlur(np.maximum(small - 140, 0), (0, 0), 5)
    return img + cv2.resize(glow, (W, H)) * k

def leak(img, ts, phase, color, k):
    """Soft moving light leak (screen-like additive blob)."""
    H, W = img.shape[:2]
    hw, hh = W // 4, H // 4
    yy, xx = np.mgrid[0:hh, 0:hw].astype(np.float32)
    cx = hw * (0.5 + 0.45 * math.sin(0.31 * ts + phase)); cy = hh * (0.5 + 0.35 * math.cos(0.23 * ts + phase))
    blob = np.exp(-(((xx - cx) / (hw * 0.42)) ** 2 + ((yy - cy) / (hh * 0.50)) ** 2))
    amp = k * (0.55 + 0.45 * math.sin(0.9 * ts + phase))
    return img + cv2.resize(blob.astype(np.float32), (W, H))[..., None] * color[None, None, :] * amp * 0.35

def aberration(img, bass):
    s = int(round(1 + 5 * max(0.0, bass - 0.30)))
    if s <= 1:
        return img
    out = img.copy()
    out[:, :, 0] = np.roll(img[:, :, 0], s, 1)
    out[:, :, 2] = np.roll(img[:, :, 2], -s, 1)
    return out
