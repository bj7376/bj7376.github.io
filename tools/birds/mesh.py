"""Game mesh: body, eyes, bill, legs, tail and wings merged into ONE skinned mesh per bird.

Wing and tail feathers carry a second position ("open"): the vertex shader blends the
folded wing into the spread one, so no geometry is ever swapped or hidden.
"""
import numpy as np
from scipy.spatial import cKDTree
from anatomy import Body, A, U, smooth

# atlas layout in the 2048 master
AT = 2048
BODY = (0, 0, 2048, 1152)
def FLIGHT(i): return (0, 1160 + i * 48, 1000, 46)           # 0-2 tertials, 3-8 secondaries, 9-17 primaries
def RECT(i): return (1024, 1160 + i * 56, 1016, 54)          # 0 central … 5 outer
COVERT = (1024, 1504, 636, 536)
BILL_U = (1680, 1504, 360, 126); BILL_L = (1680, 1634, 360, 126)
LEG = (1680, 1770, 360, 90); EYE = (1680, 1868, 172, 172); TIBIA = (1868, 1868, 172, 172)

BONES = ["body", "neck", "head", "jaw", "armR", "handR", "armL", "handL", "tail",
         "hipR", "ankleR", "footR", "hipL", "ankleL", "footL"]
BI = {b: i for i, b in enumerate(BONES)}
# part ids drive the open/closed blend in the shader
P_BODY, P_WINGR, P_WINGL, P_TAIL, P_GLOSS = 0, 1, 2, 3, 4

LODS = [
    dict(ns=112, nr=72, fl=12, fw=5, cp=(14, 12), tl=14, bill=(14, 12), leg=(7, 10), toe=(7, 7), eye=(18, 12), claws=True),
    dict(ns=40, nr=24, fl=5, fw=3, cp=(6, 6), tl=6, bill=(6, 7), leg=(3, 5), toe=(3, 4), eye=(9, 5), claws=False),
    dict(ns=22, nr=14, fl=3, fw=3, cp=(4, 4), tl=3, bill=(4, 5), leg=(2, 3), toe=(2, 3), eye=(6, 3), claws=False),
]

class MB:
    """mesh builder"""
    def __init__(s): s.v, s.o, s.uv, s.bi, s.bw, s.part, s.gloss, s.fur, s.f, s.n = [], [], [], [], [], [], [], [], [], 0
    def add(s, P, uv, faces, bones, part=P_BODY, gloss=0.0, fur=0.0, open_=None):
        P = np.asarray(P, float).reshape(-1, 3); n = len(P)
        s.v.append(P); s.o.append(P if open_ is None else np.asarray(open_).reshape(-1, 3)); s.uv.append(np.asarray(uv, float).reshape(-1, 2))
        idx, w = bones; idx = np.broadcast_to(np.asarray(idx), (n, 2)); w = np.broadcast_to(np.asarray(w, float), (n, 2))
        s.bi.append(idx); s.bw.append(w); s.part.append(np.full(n, part)); s.gloss.append(np.broadcast_to(np.asarray(gloss, float), n))
        s.fur.append(np.broadcast_to(np.asarray(fur, float), n)); s.f.append(np.asarray(faces).reshape(-1, 3) + s.n); s.n += n
    def done(s):
        c = np.concatenate
        return dict(pos=c(s.v), open=c(s.o), uv=c(s.uv), bi=c(s.bi), bw=c(s.bw), part=c(s.part), gloss=c(s.gloss), fur=c(s.fur), f=c(s.f))

def grid_faces(a, b, wrap=False, flip=False):
    f = []
    for i in range(a - 1):
        for j in range(b if wrap else b - 1):
            p, q, r, t = i * b + j, i * b + (j + 1) % b, (i + 1) * b + j, (i + 1) * b + (j + 1) % b
            f += [(p, r, q), (q, r, t)] if not flip else [(p, q, r), (q, t, r)]
    return np.array(f)

def ruv(rect, u, v):
    x, y, w, h = rect
    return np.stack([(x + .5 + u * (w - 1)) / AT, (y + .5 + v * (h - 1)) / AT], -1)

def bilerp(G, a, b):
    """sample grid G[ns,nphi,..] at a,b in [0,1]"""
    n, m = G.shape[:2]; x = np.clip(a * (n - 1), 0, n - 1.001); y = np.clip(b * (m - 1), 0, m - 1.001)
    i, j = x.astype(int), y.astype(int); fx, fy = (x - i), (y - j)
    if G.ndim > 2: fx, fy = fx[..., None], fy[..., None]
    return (G[i, j] * (1 - fx) + G[i + 1, j] * fx) * (1 - fy) + (G[i, j + 1] * (1 - fx) + G[i + 1, j + 1] * fx) * fy

def orient_all(P, f, want):
    """flip a whole sheet at once (feathers must keep one consistent upper side)"""
    f = np.array(f); n = np.cross(P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]); return f if (n * want[f].mean(1)).sum() > 0 else f[:, ::-1]

def orient(P, f, want):
    """flip triangles whose normal disagrees with `want` (per-vertex direction)"""
    f = np.array(f); n = np.cross(P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]])
    w = want[f].mean(1); bad = (n * w).sum(-1) < 0; f[bad] = f[bad][:, ::-1]; return f

# ------------------------------------------------------------------ wing layout
WRIST = np.array([0.168, 0.462]); E1 = np.array([-0.945, -0.327]); E1 /= np.linalg.norm(E1); E2 = np.array([E1[1], -E1[0]])
def pq(p, q, W=WRIST): return W + np.multiply.outer(p, E1) + np.multiply.outer(q, E2)

def flight_layout(ws):
    """(folded base pq, folded tip pq, width, layer, open base xz, open tip xz, open width)"""
    L = []
    for t in range(3):
        k = t / 2
        L.append(dict(b=(.15, .078 - .022 * t), t=((.375 + .07 * t) * ws, .066 - .024 * t), w=.074, lay=.0175 - .0035 * t,
                      ob=(.06 + .01 * t, .125 + .045 * t), ot=(-.17 - .035 * t, .125 + .05 * t), ow=.085))
    for i in range(6):
        k = i / 5
        L.append(dict(b=(.17, .036 - .078 * k), t=((.455 + .045 * k) * ws, .014 - .062 * k), w=.05, lay=.0095 - .005 * k,
                      ob=(.085 + .055 * k, .265 + .15 * k), ot=(-.235 - .035 * k, .275 + .19 * k), ow=.088))
    lens = [.44, .465, .49, .515, .54, .565, .585, .59, .56]
    for i in range(9):
        k = i / 8; th = np.deg2rad(16 + 62 * k**.92); ln = lens[i]
        ob = (.145 + .055 * k, .425 + .055 * k)
        L.append(dict(b=(.17, -.040 - .02 * k), t=((.525 + .165 * k**.8) * ws, -.044 + .034 * k), w=.042, lay=.0040 - .0040 * k,
                      ob=ob, ot=(ob[0] - ln * np.cos(th), ob[1] + ln * np.sin(th)), ow=.082 - .012 * k))
    return L
LOW = lambda p: np.interp(p, [-.03, .03, .10, .20, .30], [-.012, -.052, -.080, -.086, -.080])
UPP = lambda p: np.interp(p, [-.03, .03, .10, .20, .30], [.030, .078, .108, .118, .112])

def drape(body, x, y, lift, thin):
    """put a side-view point onto the flank: body z, softened where the wing leaves the body"""
    z = body.side_z(x, y)
    zmin = np.interp(-(x - WRIST[0]), [0, .25, .42, .60, .75], [.10, .125, .095, .052, .03]) * thin
    k = .045; h = np.clip(.5 + .5 * (z - zmin) / k, 0, 1)
    return zmin * (1 - h) + z * h + k * h * (1 - h) + lift

def camber_y(x, z, base=0.0):
    """spread wing: arched chord, slight dihedral and tip droop"""
    c = (0.2 - x) / .5
    return .50 + .035 * np.sin(np.clip(c, 0, 1.2) * 2.2) - .02 * c + .05 * smooth(.08, .45, z) - .10 * smooth(.5, 1.15, z)

def span_bones(z, sd):
    a, h = ("armR", "handR") if sd > 0 else ("armL", "handL")
    w = smooth(.33, .52, z); return np.stack([np.full(z.shape, BI[a]), np.full(z.shape, BI[h])], -1), np.stack([1 - w, w], -1)

def build(form, lod):
    f = form; L = LODS[lod]; body = Body(f); G = body.build(); m = MB(); m_eye = body.eye; H, R = body.H, body.R
    neck_p = np.array([.155, .515]); nd = np.array([.62, .785])
    # ---- body: closed ring, texture mirrored left/right
    ns, nr = L["ns"], L["nr"]
    a = np.linspace(0, 1, ns); a = a - .035 * np.sin(2 * np.pi * a) / (2 * np.pi) * 2 if lod else a   # a few more rings on the head
    ang = np.arange(nr) / nr * 2; v = np.where(ang <= 1, ang, 2 - ang); sgn = np.where(ang <= 1, 1, -1)
    aa, vv = np.meshgrid(a, v, indexing="ij"); P = bilerp(G, aa, vv); P = P.copy(); P[..., 2] *= sgn[None]
    t = ((P[..., :2] - neck_p) @ nd); wn = smooth(-.10, .02, t); wh = smooth(.0, .10, t)
    wt = smooth(.90, .985, aa)
    bi = np.zeros(P.shape[:2] + (2,), int); bw = np.zeros(P.shape[:2] + (2,))
    hd = t > .01
    bi[..., 0] = np.where(hd, BI["neck"], BI["body"]); bi[..., 1] = np.where(hd, BI["head"], np.where(aa > .85, BI["tail"], BI["neck"]))
    # continuous body→neck→head chain
    w1 = np.where(hd, wh, np.where(aa > .85, wt, wn)); 
    lim = smooth(-.10, .01, t)
    w1 = np.where(hd, smooth(.01, .10, t), np.where(aa > .85, wt, lim)); bw[..., 0] = 1 - w1; bw[..., 1] = w1
    eye_d = np.linalg.norm(np.concatenate([P[..., :2], np.abs(P[..., 2:])], -1) - m_eye, axis=-1)
    bill_d = np.linalg.norm(P - np.array([H[0] + R[0], H[1], 0]), axis=-1)
    fur = (.25 + .75 * smooth(.30, .55, aa)) * smooth(.03, .06, eye_d) * smooth(.05, .14, bill_d)
    fur = fur * (1 + .5 * smooth(.5, 1, vv) * smooth(.5, .8, aa))
    m.add(P, ruv(BODY, aa, vv), orient(P.reshape(-1, 3), grid_faces(ns, nr, True), (P - np.array([0, .36, 0])).reshape(-1, 3) * [.3, 1, 1.5]),
          (bi.reshape(-1, 2), bw.reshape(-1, 2)), fur=np.clip(fur, 0, 1.5).ravel() / 1.5)
    # robust outward orientation for the body: use the SDF normal
    N = body.normal(P.reshape(-1, 3)); m.f[-1] = orient(P.reshape(-1, 3), m.f[-1], N)
    # ---- eyes
    er = f["eye"]["r"]; ne, me = L["eye"]
    for sd in (1, -1):
        n = body.eye_n * [1, 1, sd]; n = n + np.array([.16, .02, 0]); n /= np.linalg.norm(n)
        c = m_eye * [1, 1, sd] - n * er * .50
        x = np.cross([0, 1, 0], n); x /= np.linalg.norm(x); y = np.cross(n, x)
        th = np.linspace(0, np.deg2rad(100), me); ph = np.arange(ne) / ne * 2 * np.pi
        T, Ph = np.meshgrid(th, ph, indexing="ij"); d = np.sin(T)[..., None] * (np.cos(Ph)[..., None] * x + np.sin(Ph)[..., None] * y) + np.cos(T)[..., None] * n
        P = c + d * er; r = T / th[-1] * .5
        m.add(P, ruv(EYE, .5 + r * np.cos(Ph), .5 + r * np.sin(Ph)), orient(P.reshape(-1, 3), grid_faces(me, ne, True), d.reshape(-1, 3)), ((BI["head"], 0), (1, 0)), gloss=1.0)
    # ---- bill: two lofted mandibles meeting at the tomium
    b = f["bill"]; nb, mb = L["bill"]; tl = np.deg2rad(b["tilt"]); dx = np.array([np.cos(tl), np.sin(tl)]); dy = np.array([-np.sin(tl), np.cos(tl)])
    front = body.march(np.array([[H[0], H[1] - .1 * R[1], 0.]]), np.array([[1., -.08, 0.]]) / np.hypot(1, .08))[0]
    base = np.array([H[0], H[1] - .1 * R[1]]) + np.array([1, -.08]) / np.hypot(1, .08) * front
    inset = .16 * b["depth"] + .012; tt = np.linspace(0, 1, nb); LT = b["len"] + inset
    q = np.clip((tt * LT - 0) / LT, 0, 1)
    dec = -b["hook"] * b["len"] * q**2.6 * .6                                  # decurvature of the whole bill
    hu = b["depth"] * .56 * np.clip(1 - q**b["culmen"], 0, 1)**.82
    hl = b["depth"] * .44 * np.clip(1 - q**(b["gonys"]), 0, 1)**.9 
    wd = b["width"] * .5 * np.clip(1 - q**1.25, 0, 1)**.85
    tip = .0012
    for up, h, rect, bone in ((1, hu, BILL_U, "head"), (-1, hl, BILL_L, "jaw")):
        ph = np.linspace(0, np.pi, mb)                                          # right tomium → ridge → left tomium
        Lx = LT if up > 0 else LT * .955
        P = np.zeros((nb, mb, 3)); ww = np.maximum(wd * (1 if up > 0 else .93), tip); hh = np.maximum(h, tip)
        rid = np.sin(ph)**(.80 if up > 0 else .95)
        lat = np.sign(np.cos(ph)) * np.abs(np.cos(ph))**.85
        X = q * Lx; Y = dec[:, None] + up * hh[:, None] * rid[None] + (.0008 * up)
        ctr = base - dx * inset + dy * (.06 * b["depth"])
        P[..., 0] = ctr[0] + X[:, None] * dx[0] + Y * dy[0]; P[..., 1] = ctr[1] + X[:, None] * dx[1] + Y * dy[1]; P[..., 2] = ww[:, None] * lat[None]
        qq, pp = np.meshgrid(q, 1 - np.abs(ph / np.pi * 2 - 1), indexing="ij")
        want = np.zeros_like(P); want[..., 0] = up * dy[0] * rid; want[..., 1] = up * dy[1] * rid; want[..., 2] = lat
        m.add(P, ruv(rect, qq, pp), orient(P.reshape(-1, 3), grid_faces(nb, mb), want.reshape(-1, 3)), ((BI[bone], 0), (1, 0)), gloss=.45)
    # ---- legs, built hanging straight down in bone space; the runtime poses them
    lg = f["leg"]; hx = body.C[0] + lg["hipx"] + .045; hy = body.C[1] - .095; l1, l2 = lg["tibia"], lg["tarsus"]; r0 = lg["r"]
    nl, ml = L["leg"]; nt, mt = L["toe"]
    for sd, sfx in ((1, "R"), (-1, "L")):
        hip = np.array([hx, hy, .082 * sd])
        def tube(pts, rad, ring, rect, bone, gloss, u=(0, 1), w2=None, sx=1.0, fur=0):
            pts, rad = np.asarray(pts, float), np.asarray(rad, float); n = len(pts); T = np.gradient(pts, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9
            s1 = np.cross(T, [0, 0, 1.]); s1 /= np.linalg.norm(s1, axis=1, keepdims=True) + 1e-9; s2 = np.cross(T, s1)
            ph = np.arange(ring) / ring * 2 * np.pi
            d = s1[:, None] * np.cos(ph)[None, :, None] + s2[:, None] * np.sin(ph)[None, :, None] * sx
            P = pts[:, None] + d * rad[:, None, None]; uu, vv = np.meshgrid(np.linspace(u[0], u[1], n), np.abs(ph / np.pi - 1), indexing="ij")
            m.add(P, ruv(rect, uu, vv), orient(P.reshape(-1, 3), grid_faces(n, ring, True), d.reshape(-1, 3)), bone if w2 is None else w2, gloss=gloss, fur=fur)
        one = lambda b_: ((BI[b_ + sfx], 0), (1, 0))
        # feathered tibia
        k = np.linspace(0, 1, max(3, nl)); rr = np.interp(k, [0, .35, .75, 1], [.036, .036, .020, r0 * 1.15])
        tube(hip + np.outer(k, [0, -l1, 0]), rr, max(ml, 5), TIBIA, one("hip"), 0, sx=.85, fur=.3 * 0)
        ank = hip - [0, l1, 0]; k = np.linspace(0, 1, max(3, nl))
        rr = np.interp(k, [0, .10, .5, .88, 1], [1.28, 1.05, .92, 1.0, 1.22]) * r0
        tube(ank + np.outer(k, [0, -l2, 0]), rr, ml, LEG, one("ankle"), .22, sx=.8)
        foot = ank - [0, l2, 0]
        for ang_, ln, w in ((-.42, .84, 1), (0, 1, 1), (.42, .84, 1), (np.pi, .78, 1.12)):
            ln *= lg["toe"]; d = np.array([np.cos(ang_), 0, np.sin(ang_) * sd]); k = np.linspace(0, 1, nt)
            arch = .006 * np.sin(np.clip(k * 1.25, 0, 1) * np.pi) - .003
            pts = foot + np.outer(k * ln, d) + np.outer(arch + .002, [0, 1, 0]) 
            rr = r0 * w * (.80 - .22 * k) * (1 + (.09 * np.cos(k * 3 * 2 * np.pi) if nt > 5 else 0))
            if not L["claws"]: rr = rr * np.interp(k, [0, .8, 1], [1, 1, .35])
            tube(pts, rr, mt, LEG, one("foot"), .22, u=(.0, 1))
            if L["claws"]:
                k2 = np.linspace(0, 1, 7); cl = (.021 if ang_ != np.pi else .029); th = k2 * 1.25
                cx = np.sin(th) / 1.25 * cl; cy = -(1 - np.cos(th)) / 1.25 * cl * 1.1
                pts2 = pts[-1] + np.outer(cx, d) + np.outer(cy + .003, [0, 1, 0]); tube(pts2, r0 * .62 * (1 - k2 * .93), 7, LEG, one("foot"), .5, u=(.985, 1))
    # ---- tail
    t = f["tail"]; an = np.deg2rad(180 + t["angle"]); td = np.array([np.cos(an), np.sin(an)]); tn = np.array([np.sin(an), -np.cos(an)]); T0 = body.tail_root + .045 * A
    for i in range(6):
        k = i / 5; sh = t["shape"]
        ln = t["len"] * {"square": 1 - .05 * k**2, "notched": .94 + .06 * np.sin(k * 2.2), "forked": .87 + .13 * k**1.1, "graduated": 1 - .46 * k**1.5}[sh] + .045
        nw, nl_ = (5 if lod == 0 else 2 if lod == 2 else 3), L["tl"]
        if lod == 2 and i in (1, 3): continue
        for sd in (1, -1):
            al, ac = np.meshgrid(np.linspace(0, 1, nl_), np.linspace(-1, 1, nw), indexing="ij")
            wid = t["width"] * (1.5 if lod == 2 else 1) * .5 * np.interp(al, [0, .25, .8, 1], [.35, .8, 1, .98])
            endc = 1 - (.028 if sh != "graduated" else .05) * np.abs(ac + .15)**2.2 * smooth(.6, 1, al)
            along = al * ln * endc; lat = ac * wid + .0062 * i * smooth(0, .4, al) + .004
            lift = .0075 - .0024 * i + .0045 * (1 - ac**2) * al - .010 * al**2
            def place(fan, roof):
                z = lat * np.cos(fan) + along * np.sin(fan); x_ = along * np.cos(fan) - lat * np.sin(fan)
                P = np.zeros(al.shape + (3,)); lf = lift - roof * np.abs(z) * smooth(0, .3, al); P[..., 0] = T0[0] + td[0] * x_ + tn[0] * lf; P[..., 1] = T0[1] + td[1] * x_ + tn[1] * lf; P[..., 2] = z * sd
                return P
            P = place(k * .035 + .004, .62); O = place(k * t["spread"] * 2.4 + .02, .12)
            m.add(P, ruv(RECT(i), al, (ac + 1) / 2), orient_all(P.reshape(-1, 3), grid_faces(nl_, nw), np.tile([tn[0], tn[1], 0], (al.size, 1))), ((BI["tail"], 0), (1, 0)), part=P_TAIL, open_=O)
    # ---- wings
    ws = f["wing"]
    for sd in (1, -1):
        part = P_WINGR if sd > 0 else P_WINGL; S = np.array([1, 1, sd])
        # flight feathers, primaries first so inner feathers lie on top
        lay = flight_layout(ws)
        for i in range(17, -1, -1):
            if lod == 2 and i in (4, 6, 8, 10, 12, 14, 16): continue
            if lod == 1 and i in (5, 7): continue
            q_ = lay[i]; nl_, nw = L["fl"], L["fw"]; al, ac = np.meshgrid(np.linspace(0, 1, nl_), np.linspace(-1, 1, nw), indexing="ij")
            prim = i > 8; prof = np.interp(al, [0, .2, .6, .85, 1], [.55, .95, 1, .86 if prim else .95, .34 if prim else .62])
            endc = 1 - .05 * ac**2 * smooth(.6, 1, al)
            b0, t0 = np.array(q_["b"]), np.array(q_["t"]); dv = t0 - b0; ln = np.hypot(*dv); dv /= ln; pv = np.array([-dv[1], dv[0]])
            wmul = 1.5 if lod == 2 else 1.15 if lod == 1 else 1
            bow = -.012 * np.sin(al * np.pi) * (1 if prim else .4)
            p = b0[0] + dv[0] * al * ln * endc + pv[0] * (ac * q_["w"] * .5 * prof * wmul + bow); q2 = b0[1] + dv[1] * al * ln * endc + pv[1] * (ac * q_["w"] * .5 * prof * wmul + bow)
            xy = pq(p, q2); thin = 1.0
            root = 1 - smooth(.02, .38, al); z = drape(body, xy[..., 0], xy[..., 1], q_["lay"] * (1 - root) - .012 * root + .002 * (1 - ac**2), thin)
            P = np.stack([xy[..., 0], xy[..., 1], z], -1)
            ob, ot = np.array(q_["ob"]), np.array(q_["ot"]); dv = ot - ob; ln = np.hypot(*dv); dv /= ln; pv = np.array([dv[1], -dv[0]]); pv = pv if pv[1] > 0 else -pv
            # outer web faces the wing tip / leading edge
            curve = .05 * al**2 * (1 if prim else .2) * ln
            ox = ob[0] + dv[0] * al * ln * endc - pv[0] * ac * q_["ow"] * .5 * prof - curve * (1 if prim else 0); oz = ob[1] + dv[1] * al * ln * endc - pv[1] * ac * q_["ow"] * .5 * prof
            oy = camber_y(ox, oz) - .004 * (i % 2) - .010 * al + .0006 * (17 - i) + .004 * (1 - ac**2)
            O = np.stack([ox, oy, oz], -1)
            bi_, bw_ = span_bones(np.full(oz.shape, ob[1]) * .5 + oz * .5 if not prim else np.full(oz.shape, .6), sd)
            Pp, Oo = P * S, O * S
            m.add(Pp, ruv(FLIGHT(i), al, (ac + 1) / 2), orient_all(Pp.reshape(-1, 3), grid_faces(nl_, nw), np.tile([0, .15, sd], (al.size, 1))),
                  (bi_.reshape(-1, 2), bw_.reshape(-1, 2)), part=part, open_=Oo)
        # covert panel: one cambered sheet whose rim sinks under the body feathers
        cp, cj = L["cp"]; uu, jj = np.meshgrid(np.linspace(0, 1, cp), np.linspace(0, 1, cj), indexing="ij")
        pmax = (.205 + .095 * jj - .05 * np.clip(1 - jj / .22, 0, 1)**2) * (.6 + .4 * ws); p = -.03 + uu * (pmax + .03); q2 = LOW(p) + (UPP(p) - LOW(p)) * jj
        xy = pq(p, q2); rim = np.minimum(smooth(0, .22, uu), smooth(1.0, .80, jj) if False else 1 - smooth(.80, 1.0, jj))
        lift = -.012 + .035 * rim * 1.0
        lift = np.where(jj < .12, lift * (.45 + .55 * jj / .12), lift)
        z = drape(body, xy[..., 0], xy[..., 1], lift, 1.0); P = np.stack([xy[..., 0], xy[..., 1], z], -1)
        zz = .47 - .37 * jj; le = .20 - .09 * jj**1.4; ch = .15 + .02 * jj; ox = le + .012 - uu * (ch + .012); oy = camber_y(ox, zz) + .012 * np.sin(uu * np.pi)**.7 + .003
        O = np.stack([ox, oy, zz + .015 * uu], -1); bi_, bw_ = span_bones(zz, sd)
        m.add(P * S, ruv(COVERT, uu, jj), orient_all((P * S).reshape(-1, 3), grid_faces(cp, cj), np.tile([0, .15, sd], (uu.size, 1))), (bi_.reshape(-1, 2), bw_.reshape(-1, 2)), part=part, open_=O * S)
    M = m.done()
    # ---- normals: area weighted per vertex, folded and open
    def normals(P):
        n = np.zeros_like(P); fn = np.cross(P[M["f"][:, 1]] - P[M["f"][:, 0]], P[M["f"][:, 2]] - P[M["f"][:, 0]])
        for c in range(3): np.add.at(n, M["f"][:, c], fn)
        return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)
    M["n"] = normals(M["pos"])
    nb_ = ns * nr; M["n"][:nb_] = body.normal(M["pos"][:nb_])                    # sculpt normals on the body, at every LOD
    M["joints"] = dict(neck=[neck_p[0], neck_p[1], 0], head=[float(H[0] - .035), float(H[1] - .055), 0], jaw=[float(base[0] - .02), float(base[1] - .006), 0],
        arm=[.13, .50, .095], hand=[.18, .53, .44], tail=[float(T0[0]), float(T0[1]), 0], hip=[float(hx), float(hy), .082], tibia=l1, tarsus=l2, bodyc=[float(body.C[0]), float(body.C[1]), 0])
    M["bodyn"] = nb_; return M, body

if __name__ == "__main__":
    from forms import FORMS
    for l in range(3):
        M, _ = build(FORMS["japanese-tit"], l); print(l, len(M["pos"]), "verts", len(M["f"]), "tris")
