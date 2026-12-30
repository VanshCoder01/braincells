"""Light the grown folds like a sculpture. Pure numpy. Usage: relief.py OUT.png [scale] [fire 0..1] [seed]"""
import json, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
out = sys.argv[1]; S = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0; fire = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
seed = int(sys.argv[4]) if len(sys.argv) > 4 else 3
W, H = int(1000*S), int(840*S)
shape = json.load(open("shape.json")); shape["stem"] = [[588,606],[618,566],[684,560],[704,606],[708,662],[716,716],[722,770],[704,786],[680,784],[668,762],[664,718],[646,678],[606,650]]
def smooth(pts, n=20):
    pts = np.array(pts, float); r = []
    for i in range(len(pts)):
        p0, p1, p2, p3 = pts[i-1], pts[i], pts[(i+1) % len(pts)], pts[(i+2) % len(pts)]
        for t in np.linspace(0, 1, n, endpoint=False):
            r.append(.5*((2*p1)+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t*t+(-p0+3*p1-3*p2+p3)*t**3))
    return np.array(r)
def mask(pts):
    im = Image.new("L", (W, H)); ImageDraw.Draw(im).polygon([tuple(p*S) for p in smooth(pts)], fill=255)
    return np.asarray(im, "float32")/255
def blur(a, s):
    im = Image.fromarray(np.asarray(a, "float32")); return np.asarray(im.filter(ImageFilter.GaussianBlur(s*S)), "float32") if False else gauss(a, s*S)
fx, fy = np.fft.rfftfreq(W+W//4), np.fft.fftfreq(H+H//4)
def gauss(a, s):
    p = np.zeros((H+H//4, W+W//4), "float32"); p[:H, :W] = a
    k = np.exp(-2*np.pi**2*s*s*(fx[None]**2+fy[:, None]**2))
    return np.fft.irfft2(np.fft.rfft2(p)*k, s=p.shape)[:H, :W].astype("float32")
f = np.load("folds-s4.npy").astype("float32"); g = 2.8
im = Image.fromarray(f).resize((int(f.shape[1]*g*S), int(f.shape[0]*g*S)), Image.BICUBIC)
v = np.zeros((H, W), "float32"); a = np.asarray(im); h, w = min(H, a.shape[0]), min(W, a.shape[1]); v[:h, :w] = a[:h, :w]
mc, mb, ms = mask(shape["cerebrum"]), mask(shape["cerebellum"]), mask(shape["stem"])
yy, xx = np.mgrid[0:H, 0:W].astype("float32"); X, Y = xx/S, yy/S
inner = np.clip((gauss(mc, 9*S)-.72)/.2, 0, 1)
groove = np.clip((v-.10)/.22, 0, 1)*inner                                  # the grown lines are the furrows
def surface(m, detail, dome):
    d = np.sqrt(np.clip(gauss(m, 46*S)*2-1, 0, 1)); e = np.sqrt(np.clip(gauss(m, 13*S)*2-1, 0, 1)); return dome*d+26*e+detail
tubes = 34*np.sqrt(np.clip(1-gauss(groove, 4.2*S)*1.25, 0, 1))+14*(1-gauss(groove, 9*S))
hc = surface(mc, tubes*inner+18*(1-inner), 95)
stripes = np.sin((Y-.0011*(X-800)**2*-1)*.62)*.5+.5
hb = surface(mb, 9*gauss(stripes.astype("float32"), 1.2*S), 46)
hs = surface(ms, 0, 30)
def light(hh, m):
    hh = gauss(hh, 1.5*S); gy, gx = np.gradient(hh, 1/S); n = np.stack([-gx, -gy, np.full_like(gx, 1.15)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    def L(d): d = np.array(d, "float32"); d /= np.linalg.norm(d); return np.clip(n@d, 0, 1), np.clip(n@((d+np.array([0, 0, 1]))/np.linalg.norm(d+np.array([0, 0, 1]))), 0, 1)
    c = np.zeros(hh.shape+(3,), "float32")
    for d, col, k, sp, sh in (((-.85, -.42, .42), (1.0, .36, .10), 1.18, .75, 34), ((.9, .10, .30), (.10, .44, 1.0), 1.25, .8, 30), ((.05, -.9, .5), (.75, .30, .85), .34, .25, 20), ((.1, .9, .35), (.0, .72, .62), .30, .2, 18)):
        dif, spe = L(d); c += np.array(col, "float32")*(k*dif[..., None]**1.35)+(np.array(col)*.5+.5).astype("float32")*(sp*spe[..., None]**sh)
    ao = np.clip(.18+(hh-gauss(hh, 11*S))/17+.62, .06, 1.1)
    return c*ao[..., None]*m[..., None]
img = np.zeros((H, W, 3), "float32")
for hh, m in ((hb, mb), (hc, mc)):
    shade = 1-.62*np.clip(gauss(m, 16*S), 0, 1); img = img*shade[..., None]*(1-m[..., None])+light(hh, m)*(.8 if m is not mc else 1)
# cells firing along the furrows
rng = np.random.default_rng(seed); glow = np.zeros_like(img)
ys, xs = np.where((groove > .55) & (mc > .9)); n = int(95*fire)
if n:
    pick = rng.choice(len(xs), n*6, replace=False); P = []
    for i in pick:
        p = np.array([xs[i], ys[i]], float)
        if all(np.hypot(*(p-q)) > 34*S for q in P): P.append(p)
        if len(P) >= n: break
    P = np.array(P); cols = [(1, .5, .16), (.3, .66, 1), (.1, 1, .82), (1, .95, .85)]
    layer = Image.new("RGB", (W, H)); dr = ImageDraw.Draw(layer)
    for i, p in enumerate(P):
        d = np.hypot(*(P-p).T); near = np.argsort(d)[1:3]
        for j in near:
            if d[j] < 120*S and rng.random() < .55:
                q = P[j]; m = (p+q)/2+np.array([-(q-p)[1], (q-p)[0]])*rng.uniform(-.3, .3); t = np.linspace(0, 1, 26)[:, None]
                c = cols[rng.integers(4)]; dr.line([tuple(z) for z in (1-t)**2*p+2*t*(1-t)*m+t*t*q], fill=tuple(int(110*k) for k in c), width=max(1, int(1.5*S)))
    glow += np.asarray(layer, "float32")/255
    dots = Image.new("RGB", (W, H)); dr = ImageDraw.Draw(dots)
    for p in P:
        r = rng.uniform(1.6, 4.6)*S; c = cols[rng.integers(4)]; dr.ellipse([p[0]-r, p[1]-r, p[0]+r, p[1]+r], fill=tuple(int(255*k) for k in c))
    glow += np.asarray(dots, "float32")/255*1.6
def bloom(c, s, k): return np.stack([gauss(c[..., i], s*S) for i in range(3)], -1)*k
img = img+glow+bloom(glow, 5, 2.6)+bloom(glow, 18, 5.0)
hot = np.clip(img-.75, 0, None); img = img+bloom(hot, 7, .5)+bloom(hot, 30, .55)
rgb = 1-np.exp(-img*1.25); al = np.clip(np.maximum(np.maximum(mc, mb), rgb.max(-1)*1.2), 0, 1)
Image.fromarray((np.dstack([np.clip(rgb/np.maximum(al, 1e-3)[..., None], 0, 1), al])*255).astype("uint8"), "RGBA").save(out)
