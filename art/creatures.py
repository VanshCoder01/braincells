"""Glossy neuron creatures from signed distance fields. creatures.py ID [size] -> c-ID.png"""
import sys, math
import numpy as np
from PIL import Image
ID = sys.argv[1]; T = int(sys.argv[2]) if len(sys.argv) > 2 else 460
yy, xx = np.mgrid[0:T, 0:T].astype("float32"); X, Y = xx/T*100, yy/T*100; px = 100/T
F1, F2 = np.fft.rfftfreq(T), np.fft.fftfreq(T)
def gauss(a, s):
    k = np.exp(-2*np.pi**2*(s/px)**2*(F1[None]**2+F2[:, None]**2)); return np.fft.irfft2(np.fft.rfft2(a)*k, s=a.shape).astype("float32")
def ball(x, y, r, sx=1, sy=1): return (np.hypot((X-x)/sx, (Y-y)/sy)-r)*min(sx, sy)
def smin(a, b, k): h = np.clip(.5+.5*(b-a)/k, 0, 1); return b*(1-h)+a*h-k*h*(1-h)
def seg(a, b, r):
    ax, ay = a; dx, dy = b[0]-ax, b[1]-ay; t = np.clip(((X-ax)*dx+(Y-ay)*dy)/(dx*dx+dy*dy+1e-9), 0, 1); return np.hypot(X-ax-t*dx, Y-ay-t*dy)-r
def path(pts, r0, r1, n=26):
    pts = np.array(pts, float); m = len(pts)-1; d = np.full_like(X, 1e9)
    for i, u in enumerate(np.linspace(0, 1, n)):
        c = sum(math.comb(m, j)*(1-u)**(m-j)*u**j*pts[j] for j in range(m+1)); d = np.minimum(d, np.hypot(X-c[0], Y-c[1])-(r0+(r1-r0)*u))
    return d
def box(x, y, w, h, r, a=0):
    c, s = math.cos(a), math.sin(a); u, v = (X-x)*c+(Y-y)*s, -(X-x)*s+(Y-y)*c; qx, qy = np.abs(u)-w+r, np.abs(v)-h+r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0))+np.minimum(np.maximum(qx, qy), 0)-r
rgb = np.zeros((T, T, 3), "float32"); alpha = np.zeros((T, T), "float32")
def unit(v): v = np.array(v, "float32"); return v/np.linalg.norm(v)
KEY, RIM, TOP = unit((-.62, -.60, .52)), unit((.88, .22, .16)), unit((.1, -.95, .35))
def put(d, col, R=9.0, gloss=1.0, lift=0.0, shadow=.5, wet=.3, flat=1.05, glow=0.0):
    """Lay a shape over the picture: round its edges, light it, drop a soft shadow on what is below."""
    global rgb, alpha
    m = np.clip(.5-d/px, 0, 1); dep = np.clip(-d, 0, R); h = np.sqrt(np.clip(R*R-(R-dep)**2, 0, None)); h = gauss(h+0*m, .55)
    gy, gx = np.gradient(h, px); n = np.stack([-gx, -gy, np.full_like(gx, flat)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    col = np.array(col, "float32"); c = np.zeros((T, T, 3), "float32")
    for L, lc, k, sp, sh in ((KEY, (1, .93, .84), 1.02, .95, 46), (RIM, (.35, .62, 1), .75, .55, 22), (TOP, (1, .6, .75), .24, .18, 14)):
        dif = np.clip(n@L, 0, 1); H = unit(L+np.array([0, 0, 1])); spe = np.clip(n@H, 0, 1)**sh
        c += col*np.array(lc, "float32")*(k*dif[..., None])+np.array(lc, "float32")*(gloss*sp*spe[..., None])
    c += col*(.17+wet*(1-n[..., 2:3])**2)+col*glow
    if shadow: s = np.clip(gauss(np.roll(np.roll(m, int(2.2/px), 0), int(1.0/px), 1), 2.4), 0, 1)*shadow; rgb *= (1-s*(1-m))[..., None]
    rgb = rgb*(1-m[..., None])+c*m[..., None]; alpha = np.maximum(alpha, m)
def eye(x, y, r, look=(0, 0), iris=(.12, .12, .16), lid=0.0, skin=(1, 1, 1), pr=.52):
    e = ball(x, y, r); put(e, (.97, .97, .95), R=r*.95, gloss=.35, shadow=.35, wet=.02)
    p = ball(x+look[0]*r*.38, y+look[1]*r*.38, r*pr); put(np.maximum(p, e+r*.05), iris, R=r*.25, gloss=.15, shadow=0, wet=0)
    if lid: put(np.maximum(ball(x, y, r*1.10), (Y-(y-r*1.1+2.2*r*lid))), skin, R=r*.8, shadow=.45)
    put(ball(x+look[0]*r*.38-r*.20, y+look[1]*r*.38-r*.24, r*.16), (1.6, 1.6, 1.6), R=1, gloss=0, shadow=0, glow=.6)
def tentacles(body, spec, k=7.0, r0=5.2, r1=1.3, seed=1, reach=1.0):
    """Dendrites: tapered curves that melt into the body and end in little bulbs."""
    rng = np.random.default_rng(seed); d = body
    for ang, ln, bend in spec:
        a = math.radians(ang); c = np.array([50, 53.]); u = np.array([math.cos(a), math.sin(a)]); q = np.array([-u[1], u[0]]); ln *= reach
        p = [c+u*13, c+u*(16+ln*.45)+q*bend*.5, c+u*(16+ln*.8)+q*bend*1.25, c+u*(16+ln)+q*bend*rng.uniform(.7, 1.15)]
        d = smin(d, path(p, r0, r1), k); d = smin(d, ball(p[3][0], p[3][1], r1*1.75), 1.6)
    return d
def mouth(x, y, w, curve, th=.95, col=(.10, .05, .09)): put(path([(x-w, y), (x, y+curve*2), (x+w, y)], th, th, 34), col, R=.8, gloss=0, shadow=0, wet=0)
ALL = [(-160, 21, 7), (-118, 19, -7), (-62, 20, 7), (-18, 22, -7), (28, 21, 8), (74, 17, -5), (112, 18, 6), (156, 21, -7)]
C = dict(red=(.98, .27, .20), orange=(1.0, .47, .13), amber=(1.0, .68, .12), lime=(.60, .84, .16), green=(.08, .72, .42), teal=(.02, .68, .66), sky=(.16, .60, 1.0), blue=(.20, .36, .98), violet=(.52, .34, .98), pink=(1.0, .36, .62), bone=(.90, .86, .78), plum=(.70, .22, .60))
INK = (.07, .07, .10); METAL = (.75, .78, .86); GOLD = (1.0, .72, .22)
def rememberer():
    c = C["amber"]; put(tentacles(ball(50, 53, 21), ALL, seed=1), c)
    for x in (41, 59.5): eye(x, 51, 6.6, (.15, .2)); put(np.abs(ball(x, 51, 9.2))-1.05, GOLD, R=1.1, gloss=1.4)
    put(path([(49.4, 50), (50.2, 48.4), (51, 50)], .9, .9), GOLD, R=1); put(seg((32, 50), (28.5, 47.5), .9), GOLD, R=.9); put(seg((68.6, 50), (72, 47.5), .9), GOLD, R=.9); mouth(50, 64.5, 5, 1.6)
def thief():
    c = C["violet"]; b = ball(50, 53, 21); put(tentacles(b, ALL, seed=4), c)
    band = np.maximum(box(50, 49.5, 30, 8.2, 5), b+1.0); put(band, INK, R=3.2, gloss=.9, shadow=.4)
    eye(42, 49.5, 5.2, (.75, .1)); eye(58, 49.5, 5.2, (.75, .1)); mouth(53, 63.5, 5, 1.8)
    put(path([(71, 47), (77, 42), (83, 45)], 3.2, 2.4), INK, R=2.4, gloss=.9); put(path([(70, 50), (77, 52), (82, 57)], 3.0, 1.9), INK, R=2.2, gloss=.9)
def daydreamer():
    c = C["sky"]; put(tentacles(ball(50, 56, 21, 1.06, .97), [(a, l*.95, b) for a, l, b in ALL if a not in (-62, -118)]+[(-104, 13, -6)], seed=6), c)
    for x in (41.5, 58.5): eye(x, 53, 7, (.1, -.55), lid=.56, skin=c)
    mouth(50, 67, 3.6, 1.4)
    for x, y, r in ((63, 29, 2.6), (69, 21.5, 4.4), (80, 11.5, 8.2)): put(ball(x, y, r), (.93, .95, 1.0), R=r*.95, gloss=.9)
def feeler():
    c = C["red"]; a = ball(38.6, 44, 14.2); b = ball(61.4, 44, 14.2); tip = smin(box(50, 53.4, 14.6, 14.6, 2.5, math.pi/4), ball(50, 64, 6), 5)
    heart = smin(smin(a, tip, 5), smin(b, tip, 5), 1.2); d = heart
    for ang, ln, bend, ox in ((200, 9, 5, -13), (-20, 9, -5, 13), (28, 16, 7, 8), (152, 16, -7, -8), (66, 13, -3, 3), (114, 13, 3, -3)):
        r = math.radians(ang); u = np.array([math.cos(r), math.sin(r)]); q = np.array([-u[1], u[0]]); p0 = np.array([50+ox, 52.])
        p = [p0+u*8, p0+u*(12+ln*.45)+q*bend*.5, p0+u*(12+ln*.8)+q*bend*1.2, p0+u*(12+ln)+q*bend]; d = smin(d, path(p, 4.2, 1.3), 3.4); d = smin(d, ball(p[3][0], p[3][1], 2.2), 1.6)
    put(d, c, R=11)
    for x in (41, 59): eye(x, 47, 7.6, (0, -.25), iris=(.10, .06, .10), pr=.66)
    mouth(50, 60, 4, 1.5)
    put(smin(ball(68.6, 58, 2.5), path([(68.6, 57), (68.2, 54), (67.8, 52)], 1.6, .4), 1.4), (.45, .80, 1.0), R=2, gloss=1.5)
def rehearser():
    c = C["lime"]; b = ball(50, 53, 20.5)
    for i, o in ((3, .16), (2, .26), (1, .42)):
        global rgb, alpha
        keep, ka = rgb.copy(), alpha.copy(); put(tentacles(ball(50, 53, 20.5), ALL, seed=9), c, shadow=0); g, ga = np.roll(rgb, -int(i*5.6/px), 1), np.roll(alpha, -int(i*5.6/px), 1)*o
        rgb = keep*(1-ga[..., None])+g*ga[..., None]; alpha = np.maximum(ka, ga)
    put(tentacles(b, ALL, seed=9), c); put(np.maximum(box(50, 40.5, 30, 3.4, 2.4), b+.2), C["red"], R=2.4); put(np.maximum(box(50, 40.5, 30, .75, .5), b+.4), (.96, .96, .96), R=.6, shadow=0, gloss=.3)
    eye(43, 53, 6.4, (.7, .0)); eye(60, 53, 6.4, (.7, .0)); mouth(53, 64.5, 4.4, .2)
def reframer():
    c = C["teal"]; put(tentacles(ball(50, 50, 21), ALL, seed=12), c); mouth(50, 38.5, 5, -1.7); eye(42, 53, 6.4, (0, .55)); eye(58, 53, 6.4, (0, .55))
    o = box(50, 53, 24, 15.5, 1.6, -.14); put(np.maximum(o, -box(50, 53, 19.6, 11.2, .8, -.14)), GOLD, R=2.4, gloss=1.5)
def looper():
    c = C["orange"]; ring = np.abs(ball(50, 55, 17.5))-7.6; d = ring
    for ang, ln, bend in ALL:
        a = math.radians(ang); u = np.array([math.cos(a), math.sin(a)]); q = np.array([-u[1], u[0]]); p0 = np.array([50, 55.])
        p = [p0+u*20, p0+u*(24+ln*.3)+q*bend*.5, p0+u*(24+ln*.45)+q*bend, p0+u*(24+ln*.62)+q*bend*.9]; d = smin(d, path(p, 4.4, 1.2), 5); d = smin(d, ball(p[3][0], p[3][1], 2.1), 1.6)
    put(d, c, R=7.4); eye(43.6, 38.5, 6.2, (.5, .2)); eye(57.6, 38.5, 6.2, (.5, .2))
    for a0 in (20, 140, 260):
        a = math.radians(a0); u = np.array([math.cos(a), math.sin(a)]); q = np.array([-u[1], u[0]]); o = np.array([50, 55.])+u*17.5
        if a0 != 260: put(np.minimum(seg(o-q*2.2-u*2.4, o+q*1.6, .8), seg(o-q*2.2+u*2.4, o+q*1.6, .8)), (1, .93, .80), R=.8, shadow=.2)
def strangler():
    c = C["pink"]; top, bot = ball(50, 41, 15.5, 1.12, 1), ball(50, 68, 15, 1.16, .95); waist = box(50, 55, 4.6, 8, 3)
    put(tentacles(smin(smin(top, waist, 7), bot, 7), [(-165, 19, 6), (-15, 19, -6), (-70, 17, 6), (-112, 17, -6), (30, 19, 8), (150, 19, -8), (62, 17, -4), (118, 17, 4)], k=5, seed=7), c)
    for i, y in enumerate((52.4, 55.6, 58.8)): put(path([(42.6, y+.8), (50, y+2.4), (57.4, y-.4)], 1.75, 1.75), (.90, .72, .44), R=1.7, gloss=.3)
    put(path([(57, 55), (66, 50), (71, 57), (78, 55)], 1.6, 1.3), (.90, .72, .44), R=1.6, gloss=.3); eye(43, 40, 6.6, (0, .1), pr=.34); eye(57.4, 40, 6.6, (0, .1), pr=.34); put(ball(50, 48.4, 1.9, 1.25, 1), INK, R=1, gloss=0, shadow=0)
def seer():
    c = C["green"]; put(tentacles(ball(50, 53, 21), ALL+[(-90, 17, 3), (90, 14, 2)], seed=5), c); x, y, r = 50, 52, 14.5; e = ball(x, y, r); put(e, (.97, .97, .95), R=13, gloss=.4)
    put(ball(x, y, 8.8), (.98, .46, .10), R=3, gloss=.3, shadow=.2, wet=0)
    for k in range(26): a = k/26*2*math.pi; put(np.maximum(seg((x+4.4*math.cos(a), y+4.4*math.sin(a)), (x+8.2*math.cos(a), y+8.2*math.sin(a)), .32), ball(x, y, 8.6)), (1, .80, .30), R=.4, gloss=0, shadow=0)
    put(ball(x, y, 4.7), INK, R=1.4, gloss=.1, shadow=0, wet=0); put(ball(x-4.2, y-4.8, 2.2), (1.6, 1.6, 1.6), R=1, gloss=0, shadow=0, glow=.6); put(ball(x+3.4, y+4, 1.0), (1.4, 1.4, 1.4), R=1, gloss=0, shadow=0)
def impostor():
    c = C["blue"]; put(tentacles(ball(50, 53, 21), ALL, seed=15), c)
    for x in (41, 59): eye(x, 48, 5.6, (-.5, .0)); put(np.abs(ball(x, 48, 8.2))-1.35, INK, R=1.4, gloss=1.2); put(path([(x-7.4, 37.8), (x, 34.6), (x+7.4, 37.4)], 1.9, 1.5), (.20, .13, .10), R=1.7, gloss=.4)
    put(seg((49, 47.4), (51, 47.4), 1.1), INK, R=1.1); put(smin(ball(50, 55.4, 4.9, 1, .92), ball(50, 50.5, 2.9), 4), (1.0, .66, .52), R=4.4, gloss=.9)
    put(smin(path([(50, 61), (44, 58.8), (39.6, 63.4), (35.6, 61.4)], 3.2, .8), path([(50, 61), (56, 58.8), (60.4, 63.4), (64.4, 61.4)], 3.2, .8), 1.4), (.20, .13, .10), R=2.4, gloss=.5)
def picky():
    c = C["plum"]; put(tentacles(ball(50, 53, 21), ALL, seed=18), c); eye(42, 51.5, 6.2, (.4, .35), lid=.42, skin=c); eye(58.6, 50.6, 6.8, (.2, .3))
    put(np.abs(ball(58.6, 50.6, 9.0))-1.0, GOLD, R=1.1, gloss=1.5); put(path([(67, 54), (71, 63), (67, 73), (70, 80)], .62, .62, 40), GOLD, R=.7)
    put(path([(52.6, 37.2), (58, 33.4), (65.6, 36.4)], 1.5, 1.3), INK, R=1.3, gloss=.4); put(path([(36.6, 42.6), (42, 42.2), (47.2, 44.6)], 1.4, 1.4), INK, R=1.3, gloss=.4); mouth(49.4, 66, 5, -1.8)
def explorer():
    c = C["bone"]; put(tentacles(ball(50, 56, 20.5), ALL, seed=21), c); eye(42.5, 56, 6.2, (.1, -.35)); eye(57.5, 56, 6.2, (.1, -.35)); mouth(50, 67.4, 5, 2)
    dome = np.maximum(ball(50, 46, 20, 1.02, .98), Y-43.4); put(dome, C["orange"], R=9); put(box(50, 43.6, 24.5, 2.1, 2.0), (.86, .36, .08), R=2)
    lamp = ball(50, 34, 6); put(lamp, METAL, R=3, gloss=1.4); put(ball(50, 34, 4.3), (1.0, .95, .70), R=2, gloss=.2, shadow=0, glow=1.2)
def gut():
    c = (1.0, .40, .30); put(tentacles(ball(50, 55, 23, 1.05, .98), [(a, l*.8, b) for a, l, b in ALL], seed=31), c)
    eye(41, 41, 5.8, (.1, .35), pr=.42); eye(59, 41, 5.8, (-.1, .35), pr=.42)
    m = smin(ball(50, 57, 12, 1.32, .92), box(50, 54, 14, 5, 4), 3); put(m, (.20, .03, .06), R=1.4, gloss=.1, shadow=0, wet=0)
    put(np.maximum(smin(ball(50, 66, 7.4, 1.25, .8), ball(50, 72, 5.4, 1.1, 1.2), 4), -(Y-59)), (1.0, .46, .55), R=4.5, gloss=1.1, shadow=.5)
    for x in (39.5, 45.8, 52.2, 58.5): put(np.maximum(box(x+1, 48.6, 2.7, 3.4, 1.2), m+.25), (.97, .96, .92), R=1.6, gloss=.7, shadow=.3)
def skeptic():
    c = (.62, .68, .78); put(tentacles(ball(50, 53, 21), ALL, seed=33), c); eye(40.5, 50, 6.0, (.45, .15), lid=.62, skin=c)
    put(path([(34.6, 40.4), (40.4, 41.6), (46.8, 44.8)], 1.7, 1.5), INK, R=1.4, gloss=.4); mouth(47, 66.4, 5.4, -.9)
    eye(60, 49, 10.4, (-.3, .1), iris=(.10, .22, .16), pr=.46); put(path([(67.6, 58), (72, 64), (78.4, 72)], 2.1, 2.7), (.50, .26, .12), R=2.4, gloss=.7)
    put(np.abs(ball(60, 49, 12.2))-1.5, METAL, R=1.6, gloss=1.5); put(path([(51.6, 43.6), (54.6, 39.6), (59.6, 38.8)], .8, .5), (1.3, 1.4, 1.5), R=.8, gloss=0, shadow=0, glow=.3)
def builder():
    c = (1.0, .78, .16); put(tentacles(ball(50, 55, 20.5), ALL, seed=35), c); eye(42.5, 55, 6.2, (.2, .1)); eye(57.5, 55, 6.2, (.2, .1)); mouth(50, 66.6, 5, 1.4)
    dome = np.maximum(ball(50, 46, 19.6, 1.03, 1), Y-43.8); put(dome, (.98, .98, .96), R=9); put(np.maximum(box(50, 33, 2.9, 12, 2.4), dome+.2), (.92, .92, .92), R=2.2, shadow=.25); put(box(50, 44, 25.5, 2.2, 2.0), (.90, .90, .88), R=2)
    put(path([(75.5, 66), (81.5, 55), (86.5, 44.6)], 2.1, 2.1), METAL, R=2, gloss=1.4); h = ball(88.4, 40.4, 5.6); put(np.maximum(h, -box(90.9, 35.4, 2.2, 5.6, .6, .46)), METAL, R=2.2, gloss=1.4)
def sly():
    for x in (36, 64): eye(x, 50, 13, (.85, .1), pr=.50)
    for x in (36, 64): put(np.maximum(ball(x, 50, 14.2), Y-44), (.93, .47, .30), R=8, shadow=.4)
    put(path([(38, 74), (50, 80), (64, 71)], 1.6, 1.6), INK, R=1.3, gloss=0, shadow=0, wet=0)
def wide():
    for x in (34, 66): eye(x, 46, 16.5, (0, 0), pr=.30)
    m = ball(50, 77, 8.2, .86, 1.1); put(m, (.20, .03, .06), R=1.2, gloss=.1, shadow=0, wet=0); put(np.maximum(ball(50, 85.5, 6.4), m+.3), (1.0, .46, .55), R=3.5, gloss=.8, shadow=.3)
    for x, k in ((31, -1), (69, 1)): put(path([(x-7, 24.4-k*1.2), (x, 20), (x+7, 24.4+k*1.2)], 1.7, 1.7), INK, R=1.5, gloss=.4)
def asleep():
    for x in (35, 65):
        put(ball(x, 48, 13.2), (.98, .55, .36), R=12, gloss=.8); put(path([(x-11.4, 51), (x, 62.5), (x+11.4, 51)], 1.25, 1.25, 40), INK, R=1.1, gloss=0, shadow=0, wet=0)
        for d in (-7.4, 0, 7.4): put(seg((x+d*.92, 56.6-abs(d)*.32), (x+d*1.3, 62.4-abs(d)*.34), .8), INK, R=.8, gloss=0, shadow=.2, wet=0)
    put(ball(50, 77, 4.6, .9, 1.05), (.22, .03, .07), R=1.2, gloss=.1, shadow=0, wet=0)
def envelope():
    put(box(50, 52, 34, 22, 3.4), (.97, .93, .84), R=4, gloss=.35)
    for p in (((17.5, 32), (50, 57)), ((82.5, 32), (50, 57))): put(seg(p[0], p[1], .75), (.72, .66, .55), R=.7, gloss=0, shadow=.25)
    w = smin(ball(50, 56, 8.6), ball(56.4, 60.6, 3.6), 3); w = smin(w, ball(43.4, 60, 3.2), 3); w = smin(w, ball(46.6, 49, 3.4), 3); put(w, (.90, .13, .12), R=4, gloss=1.2); put(np.abs(ball(50, 56, 5.8))-.6, (.70, .07, .08), R=.6, shadow=0)
def bubble():
    d = smin(box(50, 44, 40, 26, 14), path([(66, 62), (72, 78), (84, 88)], 7, .8), 5); put(d, (.97, .97, .99), R=9, gloss=.8)
def nightcap():
    c = (.24, .38, .98); hat = smin(path([(26, 78), (40, 30), (62, 14), (88, 44)], 21, 3.4, 60), box(33, 76, 23, 8, 6, -.05), 6); hat = np.maximum(hat, (Y-83)); put(hat, c, R=13)
    put(box(33, 81, 26, 6.4, 6.2, -.05), (.96, .96, 1.0), R=6, gloss=.4); put(ball(88, 48, 7.6), (.96, .96, 1.0), R=7, gloss=.4)
NAMES = dict(rememberer=("amber", rememberer), thief=("violet", thief), daydreamer=("sky", daydreamer), feeler=("red", feeler), rehearser=("lime", rehearser), reframer=("teal", reframer), looper=("orange", looper), strangler=("pink", strangler), seer=("green", seer), impostor=("blue", impostor), picky=("plum", picky), explorer=("amber", explorer), gut=("red", gut), skeptic=("sky", skeptic), builder=("amber", builder), sly=("red", sly), wide=("red", wide), asleep=("red", asleep), envelope=("red", envelope), bubble=("red", bubble), nightcap=("red", nightcap))
tint, fn = NAMES[ID]; fn()
out = 1-np.exp(-rgb*1.45); b = gauss(np.clip(out-.86, 0, None).max(-1), 1.2)*1.6; out = np.clip(out+b[..., None], 0, 1)
if ID == "explorer":
    g = (np.exp(-np.hypot(X-50, Y-34)/7)*.55)[..., None]*np.array([1, .9, .55]); out = np.clip(out+g, 0, 1); alpha = np.maximum(alpha, g.max(-1))
Image.fromarray((np.dstack([out, np.clip(alpha, 0, 1)])*255).astype("uint8"), "RGBA").save("c-%s.png" % ID)
