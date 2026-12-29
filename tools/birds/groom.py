"""Feather groom → texture bake.

~6,000 individual contour feathers are laid on the sculpt tail-to-head (so each tip covers
the next feather's base, as on a real bird) and rasterised with barbs, rachis and soft edges
into colour + height.  Wing and tail feathers are painted one by one in their own strips.
"""
import numpy as np, numba as nb
from anatomy import smooth as S
import mesh as M
from plumage import SP, coords, Canvas, hx3

@nb.njit(cache=True, fastmath=True)
def _h(n):
    n = np.uint32(n) * np.uint32(2654435761); n ^= n >> np.uint32(15); n *= np.uint32(2246822519); n ^= n >> np.uint32(13); return (n & np.uint32(0xffffff)) / 16777215.0
@nb.njit(cache=True, fastmath=True)
def _n1(x, seed):
    i = int(np.floor(x)); f = x - i; f = f * f * (3 - 2 * f); return _h(i * 73 + seed * 9176 + 7) * (1 - f) + _h((i + 1) * 73 + seed * 9176 + 7) * f
@nb.njit(cache=True, fastmath=True)
def _ss(a, b, x):
    t = (x - a) / (b - a); t = 0. if t < 0 else 1. if t > 1 else t; return t * t * (3 - 2 * t)

@nb.njit(cache=True, fastmath=True)
def stamp(rgb, hgt, src, sk, skc, fr, frc, F, x0, y0, W, H, mirror):
    """F: cx cy ppux ppuy ang L Wd soft relief seed quant"""
    sh, sw = src.shape[:2]
    for k in range(F.shape[0]):
        cx, cy, px, py, ang, L, Wd, soft, rel, seed, qn = F[k]; sd = int(seed); ca, sa = np.cos(ang), np.sin(ang); R = max(L, Wd) * 1.1
        ax0, ax1 = int(cx - Wd * px), int(cx + R * px) + 1; ay0, ay1 = int(cy - R * py), int(cy + R * py) + 1
        mx, my = cx + .66 * L * ca * px, cy + .66 * L * sa * py; jit = 1 + (_h(sd * 3 + 1) - .5) * .085; hue = (_h(sd * 5 + 2) - .5) * .03
        for j in range(ay0, ay1):
            jj = j
            if mirror:
                if jj < 0: jj = -jj - 1
                if jj >= H: jj = 2 * H - 1 - jj
            if jj < 0 or jj >= H: continue
            for i in range(max(ax0, 0), min(ax1, W)):
                dx, dy = (i + .5 - cx) / px, (j + .5 - cy) / py; a = (dx * ca + dy * sa) / L
                if a < 0 or a > 1.04: continue
                b = (-dx * sa + dy * ca) / (Wd * .5); ab = abs(b)
                if ab > 1.1: continue
                prof = min(1., np.sqrt(a / .18 + .02)) if a < .55 else np.sqrt(max(0., 1 - ((a - .55) / .47)**2))
                bt = (a * L - ab * Wd * .34) / .0021                                # barb index: barbs sweep toward the tip
                bn = _n1(bt + 40, sd * 2 + (1 if b > 0 else 0)); prof *= 1 - soft * (.10 + .34 * bn)
                al = _ss(0., .16 + .20 * soft, prof - ab) 
                if al <= .003: continue
                si, sj = qn * mx + (1 - qn) * (i + .5), qn * my + (1 - qn) * (j + .5)
                if mirror:
                    if sj < 0: sj = -sj
                    if sj >= H: sj = 2 * H - 1 - sj
                u = min(max(si / W * sw - .5, 0.), sw - 1.001); v = min(max(sj / H * sh - .5, 0.), sh - 1.001); iu, iv = int(u), int(v); fu, fv = u - iu, v - iv
                edge = prof - ab; barb = (_n1(bt * 1.0 + 11, sd + 500) - .5); rach = np.exp(-(b / .07)**2)
                shade = jit * (1 + barb * .10) * (.90 + .13 * a) * (1 - .06 * _ss(.22, .0, edge)) * (1 + .035 * rach)
                skv = sk[iv, iu]; st = skv * _ss(.50, .22, ab + .25 * barb) * _ss(.16, .42, a) * _ss(1.0, .84, a); frv = fr[iv, iu] * _ss(.34, .10, edge) * _ss(.3, .6, a)
                for c in range(3):
                    col = (src[iv, iu, c] * (1 - fu) + src[iv, iu + 1, c] * fu) * (1 - fv) + (src[iv + 1, iu, c] * (1 - fu) + src[iv + 1, iu + 1, c] * fu) * fv
                    col = col * (1 - frv) + frc[iv, iu, c] * frv; col = col * (1 - st) + skc[iv, iu, c] * st
                    col *= shade * (1 + hue * (1 - c)); o = rgb[y0 + jj, x0 + i, c]; rgb[y0 + jj, x0 + i, c] = o * (1 - al) + col * al
                hh = rel * (.55 * a + .30 * (1 - b * b) + .10 * barb + .10 * rach); o = hgt[y0 + jj, x0 + i]; hgt[y0 + jj, x0 + i] = o * (1 - al) + hh * al

def placement(ref):
    """feather roots on the reference bird, in body-atlas pixels (shared by every species)"""
    P = ref.P; ns, nphi = P.shape[:2]; _, _, W, H = M.BODY; rng = np.random.default_rng(7)
    du = np.linalg.norm(np.gradient(P, axis=0), axis=-1) * (ns - 1); dv = np.linalg.norm(np.gradient(P, axis=1), axis=-1) * (nphi - 1)
    ppx = lambda u, v: W / max(M.bilerp(du, np.array(u), np.array(v)), .25); ppy = lambda u, v: H / max(M.bilerp(dv, np.array(u), np.array(v)), .06)
    out = []; u = -.01; row = 0
    Lk = [0, .05, .16, .30, .40, .52, .70, .88, 1.0]; Lv = [.016, .019, .027, .038, .052, .066, .080, .095, .10]
    while u < 1.0:
        L0 = np.interp(u, Lk, Lv); v = -.02 + (row % 2) * .5 * .01
        while v < 1.02:
            uc, vc = np.clip(u, 0, 1), np.clip(v, 0, 1); py = ppy(uc, vc); px = ppx(uc, vc)
            belly = S(.5, .8, vc) * S(.4, .6, uc); L = L0 * (1 + .30 * belly) * rng.uniform(.88, 1.12); Wd = L * (.70 - .10 * belly) * rng.uniform(.9, 1.1)
            ang = .10 * np.sin(vc * np.pi * 2) * S(.35, .6, uc) + rng.normal(0, .07)
            out.append([(u + rng.uniform(-.25, .25) * L * .3 * px / W) * W, (v + rng.uniform(-.2, .2) * Wd * .5 * py / H) * H, px, py, ang, L, Wd,
                        .55 + .45 * belly, .0032 * (L / .06)**.5, rng.integers(1, 1 << 20), np.interp(uc, [0, .3, .5], [.35, .45, .62])])
            v += Wd * .46 * py / H
        u += L0 * .30 * ppx(np.clip(u, 0, 1), .45) / W; row += 1
    F = np.array(out); return F[np.argsort(-F[:, 0])]

def strip(rgb, hgt, rect, g, outer, rach, seed, asp, tuck=.0):
    """one flight/tail feather: vane, rachis, barbs, pale edge, tip, patch"""
    x, y, w, h = rect; a = (np.arange(w) + .5) / w; b = (np.arange(h) + .5) / h; b = b if outer == 0 else 1 - b    # b=0 at the outer web edge
    A_, B_ = np.meshgrid(a, b); rng = np.random.default_rng(seed)
    d = B_ - rach; bt = A_ * asp * 70 - np.abs(d) * 34; n = np.interp(bt.ravel() % 997, np.arange(998), rng.random(998)).reshape(bt.shape) - .5
    n2 = np.interp((bt * .23).ravel() % 997, np.arange(998), rng.random(998)).reshape(bt.shape) - .5
    c = np.broadcast_to(hx3(g["base"]), A_.shape + (3,)).copy(); c *= (1 + .10 * S(.0, .5, -d) - .14 * S(rach, 1, B_))[..., None]
    def over(col, m): nonlocal c; m = np.clip(m, 0, 1)[..., None]; c = c * (1 - m) + hx3(col) * m
    if g["ew"]: 
        ew = g["ew"] * (.55 + .45 * S(0, .3, A_)); over(g["edge"], S(ew + .10, ew - .06, B_ + .06 * n + .05 * n2)); over(g["edge"], .55 * S(.93, 1.0, B_) * (g["ew"] > .3))
    if "patch" in g: p0, p1, pc = g["patch"]; over(pc, S(p0 - .02, p0 + .02, A_ + .03 * n2) * S(p1 + .04, p1 - .02, A_ + .10 * np.abs(d) + .03 * n2))
    if g["tw"]: tw = g["tw"]; over(g["tip"], S(1 - tw - .035, 1 - tw + .03, A_ - .05 * np.abs(d) * 2 + .02 * n2))
    ra = np.exp(-(d / .035)**2); c *= (1 + .09 * n + .05 * n2)[..., None]; lum = c.mean(-1, keepdims=True); c = c * (1 - .28 * ra[..., None] * (lum > .35)) + .10 * ra[..., None] * (lum <= .35)
    c *= (1 - .13 * S(.10, 0, 1 - B_))[..., None]
    rgb[y:y + h, x:x + w] = c; hgt[y:y + h, x:x + w] = .0022 * (1 - np.clip(np.abs(d) / .75, 0, 1)**2) + .0010 * ra + .00035 * n

def covert_panel(rgb, hgt, w):
    x0, y0, W, H = M.COVERT; rng = np.random.default_rng(3); px, py = W / .30, H / .19; rows = []
    big = lambda gr, n, tipx, L, Wd, sl, rel, soft: [dict(g=gr, cx=(tipx + sl * (j / (n - 1) - .5)) * W - L * px, cy=(j + .5) / n * H, L=L, W=Wd, rel=rel, soft=soft) for j in range(n)]
    # base coat
    rgb[y0:y0 + H, x0:x0 + W] = hx3(w["greater"]["base"]); fe = []
    if w["greater"]["tw"]: rgb[y0:y0 + H, x0 + int(W * .91):x0 + W] = hx3(w["greater"]["tip"]) * .97
    fe += [f for f in big(w["greater"], 9, .985, .175, .036, .0, .0036, .12)]
    fe += [f for f in big(w["median"], 9, .56, .085, .034, .05, .0032, .22)]
    for r in range(7): fe += big(w["lesser"], 11 + r, .40 - .055 * r, .050 - .003 * r, .026, .05, .0024, .45)
    al = w["alula"]; fe += [dict(g=al, cx=.10 * W, cy=.05 * H, L=.12, W=.020, rel=.003, soft=.1), dict(g=al, cx=.03 * W, cy=.10 * H, L=.085, W=.018, rel=.003, soft=.1)]
    one = np.zeros((2, 2)); 
    for k, f in enumerate(fe):
        g = f["g"]; # rasterise through the generic stamper with a tiny per-feather palette
        nx, ny = 64, 32; A_, B_ = np.meshgrid(np.linspace(0, 1, nx), np.linspace(0, 1, ny)); pal = np.broadcast_to(hx3(g["base"]), (ny, nx, 3)).copy() * (.93 + .07 * A_)[..., None]
        e = np.clip(S(g["ew"] + .10, g["ew"] - .04, B_), 0, 1)[..., None] * (g["ew"] > 0); pal = pal * (1 - e) + hx3(g["edge"]) * e
        if g["tw"]: t_ = S(1 - g["tw"] - .06, 1 - g["tw"] + .05, A_ - .12 * np.abs(B_ - .5) * 2 + .06)[..., None]; pal = pal * (1 - t_) + hx3(g["tip"]) * t_
        lw, lh = int(f["L"] * px) + 2, int(f["W"] * 1.25 * py) + 2; loc = np.zeros((lh, lw, 3)); lz = np.zeros((lh, lw)); mk = np.zeros((lh, lw, 3))
        F = np.array([[0., lh / 2, px, py, rng.normal(0, .02), f["L"] * .99, f["W"], f["soft"], f["rel"], 900 + k * 7, 0.]]); z2 = np.zeros((ny, nx)); z3 = np.zeros((ny, nx, 3))
        stamp(loc, lz, np.ascontiguousarray(pal), z2, z3, z2, z3, F, 0, 0, lw, lh, False); z = np.zeros((lh, lw)); stamp(mk, z, np.ones((ny, nx, 3)), z2, z3, z2, z3, F, 0, 0, lw, lh, False)
        a = np.clip(mk[..., 0] / .86, 0, 1); a = np.where(mk[..., 0] > 0, np.minimum(a, 1), 0); cx, cy = int(f["cx"]), int(f["cy"] - lh / 2)
        xs, ys = max(0, -cx), max(0, -cy); xe, ye = min(lw, W - cx), min(lh, H - cy)
        if xe <= xs or ye <= ys: continue
        sl = np.s_[y0 + cy + ys:y0 + cy + ye, x0 + cx + xs:x0 + cx + xe]; aa = a[ys:ye, xs:xe, None]
        rgb[sl] = rgb[sl] * (1 - aa) + np.where(aa > 0, loc[ys:ye, xs:xe] / np.maximum(aa, .05), 0) * aa * .97; hgt[sl] = hgt[sl] * (1 - aa[..., 0]) + lz[ys:ye, xs:xe]

def bare_parts(rgb, hgt, s):
    b = s["bill"]; rng = np.random.default_rng(5)
    for rect, up in ((M.BILL_U, 1), (M.BILL_L, 0)):
        x, y, w, h = rect; u, v = np.meshgrid((np.arange(w) + .5) / w, (np.arange(h) + .5) / h); base = b["base"] if up else b.get("lower", b["base"])
        c = np.broadcast_to(hx3(base), u.shape + (3,)).copy(); o = lambda c, col, m: c * (1 - m[..., None]) + hx3(col) * m[..., None]
        if "base2" in b: c = o(c, b["base2"], S(.30, .16, u) * .85)
        c = o(c, b["tip"], S(.66, .92, u + .05 * (v - .5)) * (1 if up or "lower" not in b else .5)); 
        if "edge" in b: c = o(c, b["edge"], S(.22, .06, v) * S(.75, .4, u) * .7)
        n = np.repeat(rng.random((h, 1)) - .5, w, 1); c *= (1 + .07 * n + .05 * (v - .5))[..., None]; c *= (1 - .45 * S(.09, .0, v))[..., None]
        if up: nos = S(1.2, .7, np.hypot((u - .27) / .040, (v - .55) / .10)); c *= (1 - .75 * nos)[..., None]; hgt[y:y + h, x:x + w] = -.003 * nos
        c = o(c, 0x1d1918, .35 * S(.13, .08, u)); rgb[y:y + h, x:x + w] = c
    x, y, w, h = M.LEG; u, v = np.meshgrid((np.arange(w) + .5) / w, (np.arange(h) + .5) / h); sc = np.abs(((u * 11) % 1) - .5) * 2; ln = S(.86, 1.0, sc) * S(.15, .4, v)
    c = np.broadcast_to(hx3(s["leg"]), u.shape + (3,)).copy(); c *= (1 - .30 * ln + .08 * (v - .5) - .55 * S(.975, .99, u))[..., None]; rgb[y:y + h, x:x + w] = c; hgt[y:y + h, x:x + w] = .0014 * (1 - ln)
    x, y, w, h = M.EYE; u, v = np.meshgrid((np.arange(w) + .5) / w * 2 - 1, (np.arange(h) + .5) / h * 2 - 1); r = np.hypot(u, v); th = np.arctan2(v, u); e = s["eye"]
    ir = hx3(e["iris"]) * (1 + .35 * np.sin(th * 23 + 3 * np.sin(th * 7)) * .5 + .5 * S(.55, .36, r))[..., None]; c = ir * S(.33, .37, r)[..., None] + np.array([.008, .007, .008]) * (1 - S(.33, .37, r))[..., None]
    k = S(e.get("r", .60), e.get("r", .60) + .05, r)[..., None]; c = c * (1 - k) + hx3(e["ring"]) * k; rgb[y:y + h, x:x + w] = np.clip(c, 0, 1)

def bake(name, body, F, refbody=None):
    """→ (albedo float sRGB 2048², height)"""
    s = SP[name]; T = M.AT; rgb = np.zeros((T, T, 3)); hgt = np.zeros((T, T)); x0, y0, W, H = M.BODY
    gw, gh = 1024, 576; uu, vv = np.meshgrid((np.arange(gw) + .5) / gw, (np.arange(gh) + .5) / gh); P = M.bilerp(body.P, uu, vv); g = coords(body, P, uu, vv); c = s["paint"](g)
    import cv2; up = cv2.resize(c.c, (W, H), interpolation=cv2.INTER_LINEAR); rgb[y0:y0 + H, x0:x0 + W] = up * .9
    ca = np.ascontiguousarray; stamp(rgb, hgt, ca(c.c), ca(c.streak), ca(c.streak_c), ca(c.fringe), ca(c.fringe_c), F, x0, y0, W, H, True)
    w = s["wing"]
    for i in range(18): gr = w["tert"] if i < 3 else w["sec"] if i < 9 else w["prim"]; strip(rgb, hgt, M.FLIGHT(i), gr, 0, .46 if i < 3 else .36 if i < 9 else .24, 100 + i, 6 if i < 3 else 8)
    for i in range(6): strip(rgb, hgt, M.RECT(i), s["tail"][i], 1, [.5, .42, .36, .32, .28, .22][i], 200 + i, 8)
    covert_panel(rgb, hgt, w); bare_parts(rgb, hgt, s)
    x, y, tw, th = M.TIBIA; patch = rgb[int(H * .80):int(H * .80) + th, int(W * .60):int(W * .60) + tw]; rgb[y:y + th, x:x + tw] = patch; hgt[y:y + th, x:x + tw] = hgt[int(H * .80):int(H * .80) + th, int(W * .60):int(W * .60) + tw]
    # bleed colours into the gutters so mip-maps never pull in black
    from scipy.ndimage import distance_transform_edt
    m = np.zeros((T, T), bool)
    for r in [M.BODY] + [M.FLIGHT(i) for i in range(18)] + [M.RECT(i) for i in range(6)] + [M.COVERT, M.BILL_U, M.BILL_L, M.LEG, M.EYE, M.TIBIA]: m[r[1]:r[1] + r[3], r[0]:r[0] + r[2]] = True
    idx = distance_transform_edt(~m, return_distances=False, return_indices=True); return np.clip(rgb[idx[0], idx[1]], 0, 1), hgt[idx[0], idx[1]]

if __name__ == "__main__":
    import cv2, time
    from forms import FORMS; from anatomy import Body
    ref = Body(FORMS["japanese-tit"]); ref.build(); t = time.time(); F = placement(ref); print(len(F), "feathers", time.time() - t)
    a, h = bake("japanese-tit", ref, F); print(time.time() - t); cv2.imwrite("/tmp/atlas.png", (a[..., ::-1] * 255).astype(np.uint8))
