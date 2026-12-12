#!/usr/bin/env python3
"""Anime une image fixe : caméra fluide (sub-pixel) + particules (feuilles, neige, pluie, poussière) + scintillement.

python3 fx.py in.png out.mp4 --dur 3.5 --fx leaves --move in [--zoom 1.0:1.15] [--focus 0.5:0.5]
"""
import argparse, math, random, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

W, H, FPS = 1080, 1920, 30


def ease(t):
    return 0.5 - 0.5 * math.cos(math.pi * t)


class Particles:
    def __init__(self, kind, seed=1):
        self.kind = kind
        r = random.Random(seed)
        n = {"leaves": 26, "snow": 160, "rain": 260, "dust": 70}.get(kind, 0)
        self.p = []
        for _ in range(n):
            self.p.append({
                "x": r.uniform(-100, W + 100), "y": r.uniform(-200, H),
                "s": r.uniform(0.5, 1.4), "ph": r.uniform(0, 6.28),
                "rot": r.uniform(0, 360), "vr": r.uniform(-120, 120),
                "c": r.choice([(214, 112, 38), (196, 78, 32), (232, 160, 50), (170, 70, 30)]),
            })

    def draw(self, t):
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        k = self.kind
        for q in self.p:
            if k == "leaves":
                y = (q["y"] + t * 170 * q["s"]) % (H + 300) - 150
                x = q["x"] + math.sin(t * 1.6 + q["ph"]) * 70 + t * 30
                sz = 26 * q["s"]
                leaf = Image.new("RGBA", (int(sz * 2), int(sz)), (0, 0, 0, 0))
                ImageDraw.Draw(leaf).ellipse([0, 0, sz * 2 - 1, sz - 1], fill=q["c"] + (235,),
                                             outline=(60, 30, 15, 255), width=2)
                leaf = leaf.rotate(q["rot"] + q["vr"] * t, expand=True, resample=Image.BICUBIC)
                layer.alpha_composite(leaf, (int(x) % (W + 200) - 100, int(y)))
            elif k == "snow":
                y = (q["y"] + t * 90 * q["s"]) % (H + 40) - 20
                x = q["x"] + math.sin(t * 1.2 + q["ph"]) * 25
                rr = 3 + 5 * q["s"]
                d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 255, 255, int(150 + 90 * q["s"] / 1.4)))
            elif k == "rain":
                y = (q["y"] + t * 1900 * q["s"]) % (H + 200) - 100
                x = (q["x"] - t * 300 * q["s"]) % (W + 100)
                ln = 40 * q["s"]
                d.line([x, y, x - ln * 0.18, y + ln], fill=(200, 215, 235, int(70 + 60 * q["s"])), width=2)
            elif k == "dust":
                y = q["y"] - t * 18 * q["s"] + math.sin(t * 0.8 + q["ph"]) * 15
                x = q["x"] + math.cos(t * 0.6 + q["ph"]) * 20
                rr = 2 + 3 * q["s"]
                a = int(90 + 80 * (0.5 + 0.5 * math.sin(t * 2 + q["ph"])))
                d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 236, 190, a))
        if k in ("snow", "dust"):
            layer = layer.filter(ImageFilter.GaussianBlur(1.2))
        return layer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("out")
    ap.add_argument("--dur", type=float, default=3.0)
    ap.add_argument("--fx", default="none")
    ap.add_argument("--move", default="in")
    ap.add_argument("--zoom", default=None)
    ap.add_argument("--focus", default="0.5:0.5")
    ap.add_argument("--flicker", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    img = Image.open(a.src).convert("RGB")
    # base 2x pour un rendu net
    base = img.resize((W * 2, int(W * 2 * img.height / img.width)), Image.LANCZOS)
    if base.height < H * 2:
        base = img.resize((int(H * 2 * img.width / img.height), H * 2), Image.LANCZOS)
    bw, bh = base.size
    fx, fy = map(float, a.focus.split(":"))
    if a.zoom:
        z0, z1 = map(float, a.zoom.split(":"))
    else:
        z0, z1 = {"in": (1.0, 1.15), "out": (1.15, 1.0)}.get(a.move, (1.08, 1.08))
    parts = Particles(a.fx, a.seed) if a.fx != "none" else None
    n = max(1, round(a.dur * FPS))
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                          "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", a.out],
                         stdin=subprocess.PIPE)
    for i in range(n):
        t = i / FPS
        e = ease(i / max(1, n - 1))
        z = z0 + (z1 - z0) * e
        cw, ch = W * 2 / z, H * 2 / z
        cx, cy = fx * bw, fy * bh
        if a.move == "left":
            cx = bw * (0.58 - 0.16 * e)
        elif a.move == "right":
            cx = bw * (0.42 + 0.16 * e)
        elif a.move == "up":
            cy = bh * (0.6 - 0.2 * e)
        elif a.move == "down":
            cy = bh * (0.4 + 0.2 * e)
        x0 = min(max(cx - cw / 2, 0), bw - cw)
        y0 = min(max(cy - ch / 2, 0), bh - ch)
        fr = base.transform((W, H), Image.EXTENT, (x0, y0, x0 + cw, y0 + ch), Image.BICUBIC)
        if a.flicker:
            f = 1 + a.flicker * (math.sin(t * 9) * 0.5 + math.sin(t * 23 + 1) * 0.3 + math.sin(t * 3.7) * 0.2)
            fr = ImageEnhance.Brightness(fr).enhance(f)
        if parts:
            fr = fr.convert("RGBA")
            fr.alpha_composite(parts.draw(t))
            fr = fr.convert("RGB")
        p.stdin.write(fr.tobytes())
    p.stdin.close(); p.wait()


if __name__ == "__main__":
    main()
