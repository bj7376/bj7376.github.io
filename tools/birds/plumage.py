"""Field marks of the twelve species, painted in anatomical coordinates.

hx, hy, hz : head-local, in head radii (bill at hx≈1, crown hy≈1)
ax, up     : body-local, in body radii (breast ax≈1, back up≈1)
v          : 0 dorsal midline → 1 ventral midline,  t : distance along the neck (head > 0)
Colours are sRGB hex.
"""
import numpy as np
from anatomy import smooth as S

def hx3(c): return np.array([(c >> 16) & 255, (c >> 8) & 255, c & 255], float) / 255
class Canvas:
    def __init__(s, shape, base):
        s.c = np.broadcast_to(hx3(base), shape + (3,)).copy(); s.shape = shape
        s.streak = np.zeros(shape); s.streak_c = s.c.copy() * 0; s.fringe = np.zeros(shape); s.fringe_c = s.c.copy() * 0
    def over(s, col, m):
        m = np.clip(np.broadcast_to(m, s.shape), 0, 1)[..., None]; s.c = s.c * (1 - m) + hx3(col) * m; return s
    def streaks(s, col, m): 
        m = np.clip(np.broadcast_to(m, s.shape), 0, 1); s.streak = np.maximum(s.streak, m); s.streak_c = np.where((m > .01)[..., None], hx3(col), s.streak_c)
    def fringes(s, col, m):
        m = np.clip(np.broadcast_to(m, s.shape), 0, 1); s.fringe = np.maximum(s.fringe, m); s.fringe_c = np.where((m > .01)[..., None], hx3(col), s.fringe_c)

def coords(body, P, u, v):
    H, R, C = body.H, body.R, body.C; br = body.f["body"]["r"]
    from anatomy import A, U
    # gentle organic warp so no boundary is ever a ruled line
    q = P * 23; w = .035 * np.stack([np.sin(q[..., 1] * 1.3 + 2 * np.sin(q[..., 2])), np.sin(q[..., 0] * 1.1 + q[..., 2] * 1.7 + 1), 0 * q[..., 0]], -1)
    h = np.stack([(P[..., 0] - H[0]) / R[0], (P[..., 1] - H[1]) / R[1], P[..., 2] / R[2]], -1) + w
    d = P[..., :2] - C
    class g: pass
    g.hx, g.hy, g.hz = h[..., 0], h[..., 1], h[..., 2]; g.ax = d @ A / br[0] + w[..., 0]; g.up = d @ U / br[1] + w[..., 1]
    g.v, g.u, g.z, g.x, g.y = v, u, P[..., 2], P[..., 0], P[..., 1]
    g.t = (P[..., :2] - [.155, .515]) @ np.array([.62, .785]) + w[..., 0] * .12; g.body = body
    e = body.f["eye"]; g.ex, g.ey = e["at"]
    g.eye = np.sqrt((g.hx - g.ex)**2 + ((g.hy - g.ey) * 1.0)**2) + 9 * (g.hz < 0)
    return g

def E(g, cx, cy, rx, ry, rot=0, soft=.12):
    """soft ellipse in head space, lateral side only"""
    a = np.deg2rad(rot); x, y = g.hx - cx, g.hy - cy; x, y = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
    r = np.sqrt((x / rx)**2 + (y / ry)**2); return S(1 + soft, 1 - soft, r)

HEAD = lambda g, nape=.045, throat=.022, k=.012: S(-k, k, g.t - (nape + (throat - nape) * S(0, 1, g.v)))
BACK = lambda g, edge=.40, k=.06: S(edge + k, edge - k, g.v) * S(.03, -.03, g.t - .06)          # upperparts of the body

def wing(lesser, median, greater, tert, sec, prim, alula=None): return dict(lesser=lesser, median=median, greater=greater, tert=tert, sec=sec, prim=prim, alula=alula or prim)
# feather group: (base, edge colour, edge width, tip colour, tip fraction)
def G(base, edge=None, ew=.18, tip=None, tw=.0, **k): return dict(base=base, edge=edge if edge is not None else base, ew=ew if edge is not None else 0, tip=tip if tip is not None else base, tw=tw, **k)

SP = {}
def sp(name, ko, en, sci, **k):
    def deco(fn): SP[name] = dict(ko=ko, en=en, sci=sci, paint=fn, **k); return fn
    return deco

# ------------------------------------------------------------------ long-tailed tits & allies
@sp("long-tailed-tit", "오목눈이", "Long-tailed Tit", "Aegithalos caudatus",
    wing=wing(G(0x2a2524), G(0x2b2625), G(0x2e2927, 0x6b605c, .12), G(0x3a3330, 0xf1ece6, .42), G(0x332d2b, 0xe9e2db, .30), G(0x2c2726, 0x6d6460, .10)),
    tail=[G(0x1b1a1b)] * 3 + [G(0x1d1c1d, 0xf4f1ec, .5, 0xf6f3ee, .16), G(0x1d1c1d, 0xf6f3ee, .72, 0xf8f5f0, .26), G(0x201f20, 0xf8f5f0, .95, 0xf8f5f0, .38)],
    bill=dict(base=0x24211f, tip=0x141312), leg=0x3b322e, eye=dict(iris=0x2a1a12, ring=0xc98a3c, r=.70))
def _(g):
    c = Canvas(g.v.shape, 0xf3ede6)
    c.over(0xe9d0c8, S(.20, -.60, g.ax) * S(.30, .55, g.v)).over(0xd8aca6, S(-.45, -.95, g.ax) * S(.35, .6, g.v))        # vinous wash to the vent
    c.over(0x26211f, S(.33, .26, g.v) * S(.085, .055, g.t)); c.over(0xc69a94, S(.19, .25, g.v) * S(.46, .39, g.v) * S(.03, -.02, g.t))   # scapulars
    c.over(0xcda49d, S(.33, .26, g.v) * S(-.62, -.80, g.ax)); c.over(0x1c1a1a, S(-1.12, -1.22, g.ax) * S(.4, .3, g.v))
    head = HEAD(g, .03, .0); c.over(0xfaf7f2, head)
    band = S(.12, .22, g.hy + .06 * g.hx) * S(.66, .54, g.hy + .22 * g.hx) * S(.70, .48, g.hx) * S(.22, .38, g.hz + .30 * np.clip(-g.hx, 0, 1))
    c.over(0x1f1b1b, band * S(-.02, .02, g.t)); c.over(0x1f1b1b, S(-.62, -.82, g.hx) * S(-.10, .10, g.hy) * S(.35, .28, g.v) * S(.0, .03, g.t))
    c.over(0xddd3cb, .35 * E(g, .05, -.30, .42, .26)); return c

@sp("parrotbill", "붉은머리오목눈이", "Vinous-throated Parrotbill", "Sinosuthora webbiana",
    wing=wing(G(0x8f5c3c), G(0x935838), G(0x97532f, 0xad6a40, .2), G(0x6d4a36, 0x9a6040, .4), G(0x55402f, 0xa8562f, .46), G(0x4d3c30, 0xa35a36, .36)),
    tail=[G(0x5a4636, 0x76593f, .3)] * 6, bill=dict(base=0x6d625a, tip=0xd8cbb8), leg=0x9b8578, eye=dict(iris=0x3a2417, ring=0x5e4030))
def _(g):
    c = Canvas(g.v.shape, 0xcfae93)
    c.over(0xdcbfa8, S(.70, .92, g.v) * S(.2, -.4, g.ax)); c.over(0x8b6a50, BACK(g, .42, .08)); c.over(0x957050, S(.4, .3, g.v) * S(-.6, -.9, g.ax))
    head = HEAD(g, .02, .02, .035); c.over(0xb0754f, head)
    c.over(0x9e5733, head * S(.05, .42, g.hy + .15 * g.hx)); c.over(0xac6845, head * S(-.45, .05, g.hy) * .7)
    c.over(0xd9ab93, S(-.30, -.62, g.hy) * S(-.35, .15, g.hx) * S(-.045, .0, g.t)); c.over(0xd4a68e, S(-.10, .0, g.t) * S(.055, .02, g.t) * S(.55, .75, g.v))
    c.streaks(0xa86f56, .38 * S(-.30, -.6, g.hy) * S(-.1, .2, g.hx) * S(-.06, .0, g.t)); return c

# ------------------------------------------------------------------ tits
def tit_head(c, g, black, cheek=0xfbfaf7, nape=None, bib_t=.02, cheek_c=(-.10, -.37, .86, .42), nape_w=.16):
    c.over(black, HEAD(g, .048, bib_t)); cx, cy, rx, ry = cheek_c
    c.over(cheek, E(g, cx, cy, rx, ry, 4) * S(.86, .78, g.v) * S(.60, .5, g.hx - .25 * S(-.1, -.5, g.hy)))
    if nape is not None: c.over(nape, S(nape_w + .02, nape_w - .10, g.v) * S(-.62, -.84, g.hx) * S(.028, .055, g.t) * S(.60, .36, g.hy))

BW = lambda col: G(col)
@sp("japanese-tit", "박새", "Japanese Tit", "Parus minor",
    wing=wing(G(0x7c8d9b), G(0x76879a), G(0x4d5a68, 0x8b9dae, .3, 0xf6f6f2, .20), G(0x3e464f, 0xe9ebe8, .34, 0xf2f2ee, .10), G(0x37404a, 0x9fb4c6, .36), G(0x333b44, 0x8fa3b5, .24)),
    tail=[G(0x3a4552, 0x71859a, .4)] * 4 + [G(0x39434e, 0xdfe4e6, .4, 0xf2f3f1, .12), G(0x5a646d, 0xf7f7f4, .95, 0xf7f7f4, .5)],
    bill=dict(base=0x1c1b1d, tip=0x121113), leg=0x5f6c7a, eye=dict(iris=0x24150f, ring=0x141212))
def _(g):
    c = Canvas(g.v.shape, 0xefece4); c.over(0xe0d9cd, S(.50, .60, g.v) * S(.86, .72, g.v) * S(.35, -.3, g.ax) * .8)
    c.over(0x8593a0, BACK(g, .43)); c.over(0x8d9c62, S(.43, .37, g.v) * S(.02, .40, g.ax) * S(.07, .045, g.t)); c.over(0xa9b071, S(.40, .30, g.v) * S(.52, .72, g.ax) * S(.075, .05, g.t) * .8)
    c.over(0x8697a6, S(.4, .33, g.v) * S(-.65, -.85, g.ax)); c.over(0xf3f2ee, S(.75, .85, g.v) * S(-.95, -1.15, g.ax))
    tit_head(c, g, 0x15161b, nape=0xf2f1df)
    w = .036 + .020 * S(.4, -.5, g.ax) * S(-1.0, -.6, g.ax); c.over(0x16161a, S(w + .010, w - .010, np.abs(g.z)) * S(.6, .66, g.v) * S(-.98, -.86, g.ax)); return c

@sp("varied-tit", "곤줄박이", "Varied Tit", "Sittiparus varius",
    wing=wing(G(0x77838f), G(0x73808d), G(0x66727e, 0x8391a0, .3), G(0x59646f, 0x8a98a6, .35), G(0x47515b, 0x8e9fb0, .36), G(0x3e4750, 0x7f8f9f, .26)),
    tail=[G(0x4b5661, 0x7b8a99, .4)] * 5 + [G(0x55606a, 0xc9d0d5, .35)], bill=dict(base=0x1c1b1d, tip=0x121113), leg=0x616e7b, eye=dict(iris=0x24150f, ring=0x141212))
def _(g):
    c = Canvas(g.v.shape, 0xb05a2c); c.over(0xbd6c3a, S(.5, .7, g.v) * S(.1, -.5, g.ax) * .6)
    c.over(0xecd3ab, S(.050, .018, np.abs(g.z)) * S(.7, .85, g.v) * S(.75, .35, g.ax) * S(-.75, -.3, g.ax) * .75); c.over(0xe6c79f, S(-.95, -1.2, g.ax) * S(.6, .8, g.v))
    c.over(0x78848f, BACK(g, .43)); c.over(0xa85428, S(.44, .38, g.v) * S(.50, .66, g.ax) * S(.075, .05, g.t))
    c.over(0x17171a, HEAD(g, .05, .035)); c.over(0xf2dfba, E(g, .05, -.30, 1.02, .44, 3, .08) * S(.84, .76, g.v))
    c.over(0xf2dfba, S(.55, .75, g.hx) * S(.62, .46, g.hy) * S(-.22, -.10, g.hy)); c.over(0xf4e6c8, S(.16, .08, g.v) * S(-.35, -.55, g.hx) * S(.03, .05, g.t))
    c.over(0xe4bd8b, S(.034, .018, g.t) * S(-.028, -.005, g.t) * S(.74, .86, g.v)); return c

@sp("marsh-tit", "쇠박새", "Marsh Tit", "Poecile palustris",
    wing=wing(G(0x9a8d7e), G(0x978a7b), G(0x8b7f71, 0xa99c8b, .3), G(0x7b7064, 0xb3a695, .34), G(0x6a6157, 0xb9ad9d, .34), G(0x5c544c, 0xa1968a, .24)),
    tail=[G(0x6a6158, 0x8f8477, .35)] * 5 + [G(0x746b61, 0xc4bbae, .4)], bill=dict(base=0x1e1c1c, tip=0x141213, edge=0xcfc8bf), leg=0x5d6670, eye=dict(iris=0x25160f, ring=0x141212))
def _(g):
    c = Canvas(g.v.shape, 0xefe9df); c.over(0xd9c8b2, S(.42, .56, g.v) * S(.90, .70, g.v) * S(.5, -.3, g.ax)); c.over(0x9c8f7f, BACK(g, .43)); c.over(0xa39582, S(.4, .3, g.v) * S(-.65, -.9, g.ax))
    c.over(0xf6f3ed, HEAD(g, .03, .0) * S(.1, .2, g.v)); c.over(0xe3dacb, S(-.35, -.75, g.hx) * S(.2, -.2, g.hy) * S(-.03, .03, g.t) * .6)
    edge = -.02 - .16 * S(.3, -.7, g.hx); cap = S(edge - .05, edge + .05, g.hy) * S(.035, .055, g.t + .02 * (g.v < .2)); c.over(0x141317, cap); c.over(0x141317, S(.30, .22, g.v) * S(-.45, -.65, g.hx) * S(.025, .045, g.t))
    c.over(0x18171a, E(g, .78, -.62, .34, .34, 0, .15) * S(.80, .87, g.v)); return c

@sp("coal-tit", "진박새", "Coal Tit", "Periparus ater",
    wing=wing(G(0x67737f), G(0x57636f, 0x6d7a87, .2, 0xf8f7f3, .42), G(0x4b545d, 0x7c8a96, .25, 0xf8f7f3, .24), G(0x444b52, 0xb9bfbd, .28, 0xf0efe9, .14), G(0x3b4249, 0x93a097, .32), G(0x363c43, 0x7d8a90, .22)),
    tail=[G(0x424b54, 0x72808c, .4)] * 6, bill=dict(base=0x19181a, tip=0x111012), leg=0x59646f, eye=dict(iris=0x23140e, ring=0x121011))
def _(g):
    c = Canvas(g.v.shape, 0xf1ebdf); c.over(0xe0c7a4, S(.44, .56, g.v) * S(.5, -.4, g.ax) * .95); c.over(0x6f7b86, BACK(g, .43)); c.over(0x7d8278, S(.4, .3, g.v) * S(-.55, -.85, g.ax))
    tit_head(c, g, 0x131318, nape=0xfaf9f6, bib_t=.0, cheek_c=(-.12, -.40, .80, .40), nape_w=.17); return c

@sp("yellow-bellied-tit", "노랑배진박새", "Yellow-bellied Tit", "Pardaliparus venustulus",
    wing=wing(G(0x5c6873), G(0x434d57, 0x5b6773, .2, 0xfaf8f0, .44), G(0x3c444c, 0x6d7a86, .25, 0xfaf8f0, .26), G(0x363d44, 0xe3e3d6, .30, 0xf6f5ec, .16), G(0x30373e, 0x8c9a86, .34), G(0x2c3238, 0x798791, .22)),
    tail=[G(0x272c32, 0x55616b, .3)] * 4 + [G(0x272c32, 0xf2f2ec, .55), G(0x2a2f35, 0xf5f5ef, .7)], bill=dict(base=0x24262b, tip=0x141518), leg=0x5d6a78, eye=dict(iris=0x23140e, ring=0x121011))
def _(g):
    c = Canvas(g.v.shape, 0xf3cf2e); c.over(0xe2bd35, S(.44, .55, g.v) * S(.3, -.5, g.ax) * .7); c.over(0xf0dc7a, S(-.85, -1.15, g.ax) * S(.55, .8, g.v)); c.over(0x5d6a77, BACK(g, .42)); c.streaks(0x23272d, .45 * S(.36, .25, g.v) * S(-.2, .3, g.ax) * S(.05, .03, g.t)); c.over(0x79878f, S(.4, .3, g.v) * S(-.55, -.85, g.ax))
    tit_head(c, g, 0x131419, nape=0xfbfaf4, bib_t=.004, cheek_c=(-.12, -.38, .80, .38), nape_w=.17); return c

# ------------------------------------------------------------------ sparrow, buntings, finches
@sp("tree-sparrow", "참새", "Eurasian Tree Sparrow", "Passer montanus",
    wing=wing(G(0x8d5533), G(0x2d2521, 0x8a5a3a, .2, 0xf5efe3, .36), G(0x352b25, 0x9f6b45, .44, 0xf2e9da, .15), G(0x302721, 0xb07a50, .46), G(0x3b3029, 0xa8754f, .40), G(0x3d332c, 0xb08a66, .28)),
    tail=[G(0x54453a, 0x95795f, .34)] * 6, bill=dict(base=0x2b2725, tip=0x171413), leg=0xc2937c, eye=dict(iris=0x2a1810, ring=0x1a1413))
def _(g):
    c = Canvas(g.v.shape, 0xe9e2d6); c.over(0xc9b59b, S(.42, .55, g.v) * S(.90, .72, g.v) * S(.6, -.1, g.ax)); c.over(0xd3c7b5, S(.5, .3, g.ax) * S(.6, .9, g.ax) * .4)
    c.over(0xa87f5b, BACK(g, .44)); c.over(0x9f7c5e, S(.4, .3, g.v) * S(-.35, -.6, g.ax)); c.streaks(0x231c18, .95 * S(.42, .34, g.v) * S(-.32, -.10, g.ax) * S(.045, .02, g.t)); c.fringes(0xc79f74, .5 * S(.42, .34, g.v) * S(-.3, -.1, g.ax))
    c.over(0xf7f4ed, HEAD(g, .036, -.005, .010)); c.over(0xf5f1e9, HEAD(g, .012, .0) * S(.05, .12, g.v) * S(.55, .35, g.v))
    c.over(0x8a4a2c, S(.13, .23, g.hy + .28 * S(-.3, -.9, g.hx)) * S(.03, .055, g.t)); c.over(0x7c4227, S(.32, .24, g.v) * S(-.5, -.7, g.hx) * S(.03, .05, g.t))
    c.over(0x18141a & 0x171414, E(g, -.10, -.22, .235, .215, 0, .14)); c.over(0x171414, S(.52, .62, g.hx) * S(-.16, -.06, g.hy) * S(.21, .11, g.hy)); c.over(0x171414, S(.30, .22, g.eye))
    c.over(0x171414, E(g, .72, -.66, .48, .40, 0, .12) * S(.72, .80, g.v)); return c

@sp("brambling", "되새", "Brambling", "Fringilla montifringilla",
    wing=wing(G(0xe08a38), G(0xe8954a, 0xf2b878, .2, 0xf7ead6, .32), G(0x1f1b1a, 0x4b3a2e, .14, 0xeda868, .24), G(0x24201e, 0xd48e52, .42), G(0x211d1c, 0xc7a06f, .20, patch=(.10, .34, 0xf3efe6)), G(0x1f1b1b, 0xd8c59a, .16)),
    tail=[G(0x1d1a1a, 0x4d4239, .16)] * 5 + [G(0x232020, 0xe9e2d6, .4)], bill=dict(base=0xe9b843, tip=0x2a2522), leg=0xa77a62, eye=dict(iris=0x23140e, ring=0x14100f))
def _(g):
    c = Canvas(g.v.shape, 0xf6f2ea); c.over(0xe48d3c, S(-.02, .30, g.ax - .10 * S(.9, .6, g.v)) * S(.36, .46, g.v)); c.over(0xeaa863, S(.42, .52, g.v) * S(.86, .70, g.v) * S(.22, .0, g.ax) * S(-.9, -.3, g.ax) * .8)
    c.streaks(0x2c2421, .55 * S(.50, .56, g.v) * S(.72, .64, g.v) * S(-.15, -.4, g.ax) * S(-1.0, -.6, g.ax))
    c.over(0x2b2422, BACK(g, .40)); c.fringes(0xb98457, .85 * S(.42, .34, g.v) * S(.08, .05, g.t)); c.over(0xf4f1ea, S(.30, .18, g.v) * S(-.48, -.62, g.ax) * S(-1.1, -.95, g.ax))
    c.over(0x1f1b1c, HEAD(g, .03, .075, .016)); c.fringes(0x9a6c49, .55 * S(.0, .03, g.t) * S(-.1, .3, g.hy)); c.over(0xe59244, S(-.50, -.72, g.hy + .35 * S(.2, -.6, g.hx)) * S(.45, .60, g.v)); c.over(0x6d5a4c, S(.13, .05, g.v) * S(-.6, -.8, g.hx) * S(.0, .04, g.t) * .6); return c

@sp("chinese-grosbeak", "밀화부리", "Chinese Grosbeak", "Eophona migratoria",
    wing=wing(G(0x24262d), G(0x1c1d24), G(0x17181f, 0x2b3040, .25), G(0x1a1b22, 0x30354a, .3, 0xf6f4ef, .07), G(0x15161d, 0x2a3148, .3, 0xf6f4ef, .09), G(0x15161c, 0x272c3e, .25, 0xf8f6f1, .16), alula=G(0x15161c, None, 0, 0xf8f6f1, .5)),
    tail=[G(0x14151c, 0x2a3044, .3)] * 6, bill=dict(base=0xf0b429, tip=0x23201f, base2=0x7f8aa0), leg=0xcf9f8c, eye=dict(iris=0x3a1d14, ring=0x0f0f12))
def _(g):
    c = Canvas(g.v.shape, 0xa8a097); c.over(0xd68a43, S(.50, .57, g.v) * S(.84, .70, g.v) * S(.30, .0, g.ax) * S(-.95, -.55, g.ax)); c.over(0xf3f0ea, S(.72, .84, g.v) * S(-.05, -.45, g.ax)); c.over(0xf4f1ec, S(-.9, -1.1, g.ax) * S(.5, .65, g.v))
    c.over(0x8b7f73, BACK(g, .44, .08)); c.over(0xbab4ab, S(.42, .30, g.v) * S(-.50, -.75, g.ax)); c.over(0xa39b92, S(-.02, .03, g.t) * S(.2, .5, g.v) * .8)
    c.over(0x121319, S(1.06, .96, np.hypot((g.hx - .28) / .98, (g.hy - .02) / 1.02)) * S(.040, .060, g.t))
    c.over(0x121319, S(.62, .74, g.v) * S(.036, .052, g.t)); return c

@sp("yellow-breasted-bunting", "검은머리촉새", "Yellow-breasted Bunting", "Emberiza aureola",
    wing=wing(G(0xf7f4ee), G(0xf9f7f2), G(0x4c372c, 0x8a5a40, .4, 0xf2e8d8, .20), G(0x33271f, 0xa56d48, .44), G(0x40322a, 0x9a6b4b, .34), G(0x43372f, 0xb09a80, .20)),
    tail=[G(0x44362d, 0x7d6351, .3)] * 4 + [G(0x40342c, 0xf0ebe2, .5), G(0x4a3f38, 0xf6f2ea, .75)], bill=dict(base=0x5e5450, tip=0x3f3836, lower=0xd99f8e), leg=0xc7997f, eye=dict(iris=0x2a1810, ring=0x161112))
def _(g):
    c = Canvas(g.v.shape, 0xf6cf30); c.over(0xf3dc78, S(-.6, -1.05, g.ax) * S(.55, .75, g.v)); c.streaks(0x5e4027, .60 * S(.48, .54, g.v) * S(.70, .60, g.v) * S(.35, .10, g.ax) * S(-1.0, -.6, g.ax))
    c.over(0x7a3f27, BACK(g, .42)); c.streaks(0x3a221a, .6 * S(.40, .32, g.v) * S(-.4, -.1, g.ax) * S(.05, .02, g.t)); c.over(0x8a5236, S(.4, .3, g.v) * S(-.5, -.8, g.ax))
    band = S(-.062, -.044, g.t) * S(.006, -.012, g.t); c.over(0x7c3f27, band * S(.36, .42, g.v)); c.over(0x7a3f27, HEAD(g, .02, .055) * S(.62, .50, g.v))
    c.over(0x171213, S(-.40, -.22, g.hx) * S(.44, .34, g.hy - .25 * S(.4, .9, g.hx)) * S(-.88, -.72, g.hy + .22 * S(-.1, -.4, g.hx))); c.over(0xf6cf30, S(-.86, -1.0, g.hy) * S(-.012, .0, g.t) * S(.5, .6, g.v)); return c

@sp("hawfinch", "콩새", "Hawfinch", "Coccothraustes coccothraustes",
    wing=wing(G(0x5d4030), G(0x6e4e3a), G(0x8f6748, 0xb28a63, .3, 0xf0e6d6, .52), G(0x7a5136, 0x9d7048, .35), G(0x1c1f2b, 0x2f3a5e, .4, 0x3c3340, .08, patch=(.0, .22, 0xf4efe6)), G(0x181a24, 0x2c3654, .38, patch=(.30, .42, 0xf2ede4)), alula=G(0x1c1c24, None)),
    tail=[G(0x7c5237, 0x96694a, .3, 0xf3efe8, .26)] * 3 + [G(0x33261f, 0x4c382c, .2, 0xf6f3ed, .34)] * 3, bill=dict(base=0xc9b9b0, tip=0x5b5558, base2=0x8f9db0), leg=0xd1a18e, eye=dict(iris=0xa9764f, ring=0x1a1413))
def _(g):
    c = Canvas(g.v.shape, 0xc79c86); c.over(0xb98a72, S(.42, .55, g.v) * S(.85, .7, g.v) * S(.4, -.2, g.ax) * .7); c.over(0xf3eee7, S(-.55, -.95, g.ax) * S(.55, .72, g.v)); c.over(0x71492f, BACK(g, .43, .07)); c.over(0xa77447, S(.42, .3, g.v) * S(-.45, -.8, g.ax))
    c.over(0xc08a5c, HEAD(g, .03, .01, .02)); c.over(0xb9793f, HEAD(g, .05, .03, .02) * S(-.2, .3, g.hy)); c.over(0x9b9b9f, S(.55, .42, g.v) * S(-.50, -.74, g.hx + .15 * g.hy) * S(.0, .035, g.t) ); c.over(0xa3a1a4, S(.075, .05, g.t) * S(-.01, .02, g.t) * S(.62, .45, g.v))
    c.over(0x161314, S(.62, .74, g.hx) * S(-.42, -.30, g.hy) * S(.26, .16, g.hy)); c.over(0x161314, E(g, .70, -.62, .46, .36, 0, .1) * S(.74, .82, g.v)); c.over(0xd3a56f, S(.75, .9, g.hx) * S(.2, .34, g.hy) * .6); return c
