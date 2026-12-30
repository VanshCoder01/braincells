"""Grow brain folds with Gray-Scott reaction-diffusion inside a brain silhouette, export as SVG path."""
import json, sys
import numpy as np
from PIL import Image, ImageDraw
OUT = sys.argv[1]
W, H, G = 1000, 800, 2.8
CEREBRUM = [(118,400),(126,318),(163,234),(232,160),(320,108),(425,78),(540,66),(655,78),(760,116),(845,178),(903,262),(931,350),(925,425),(890,478),(830,503),(760,514),(700,530),(640,560),(560,598),(470,618),(385,612),(315,582),(272,535),(272,498),(256,482),(212,486),(160,470),(127,440)]
CEREBELLUM = [(690,560),(740,533),(810,521),(875,527),(915,560),(916,612),(880,655),(820,680),(755,676),(705,645),(682,602)]
STEM = [(600,592),(655,575),(690,600),(702,660),(716,730),(706,782),(656,786),(638,720),(616,660)]
def smooth(pts, n=16):
    pts = np.array(pts, float); out = []
    for i in range(len(pts)):
        p0, p1, p2, p3 = pts[i-1], pts[i], pts[(i+1) % len(pts)], pts[(i+2) % len(pts)]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(.5*((2*p1)+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t*t+(-p0+3*p1-3*p2+p3)*t**3))
    return np.array(out)
def mask(pts):
    im = Image.new("L", (int(W/G), int(H/G))); ImageDraw.Draw(im).polygon([tuple(p/G) for p in smooth(pts)], fill=255)
    return np.array(im) > 0
def grow(m, F, k, steps, seed, stretch=1.0):
    ys, xs = np.where(m); y0, y1, x0, x1 = ys.min()-2, ys.max()+3, xs.min()-2, xs.max()+3
    full, m = np.zeros(m.shape, "float32"), m[y0:y1, x0:x1]          # only simulate the box around the shape
    rng = np.random.default_rng(seed)
    u = np.ones(m.shape, "float32"); v = np.zeros(m.shape, "float32")
    seeds = rng.random(m.shape) > .93
    v[seeds & m] = .5; u[seeds & m] = .5
    cy, cx, d = np.float32(.2*stretch), np.float32(.2*(2-stretch)), np.float32(.05)
    def lap(p):
        n, s = np.roll(p,1,0), np.roll(p,-1,0)
        return (n+s)*cy+(np.roll(p,1,1)+np.roll(p,-1,1))*cx+(np.roll(n,1,1)+np.roll(n,-1,1)+np.roll(s,1,1)+np.roll(s,-1,1))*d-p
    out = ~m
    for _ in range(steps):
        r = u*v*v
        u += lap(u) - r + F*(1-u); v += .5*lap(v) + r - (F+k)*v
        u[out] = 1; v[out] = 0
    full[y0:y1, x0:x1] = v
    return full
mc, mb = mask(CEREBRUM), mask(CEREBELLUM)
F, k, tag = float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
a = grow(mc, F, k, 3000, int(sys.argv[5]))
b = mb*0.0
f = np.maximum(a, b)
np.save(OUT + "/folds-%s.npy" % tag, f)
im = Image.fromarray((np.clip(f/f.max(),0,1)*255).astype("uint8")).resize((W,H), Image.BICUBIC); im.save(OUT + "/folds-%s.png" % tag)
json.dump({"cerebrum":CEREBRUM,"cerebellum":CEREBELLUM,"stem":STEM}, open(OUT+"/shape.json","w"))
print(f.max(), (f>.2).mean())
