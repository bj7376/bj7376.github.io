"""Sculpt: smooth-blended anatomical volumes → one continuous body surface P(s, phi)."""
import numpy as np
from forms import AX

A = np.array([np.cos(AX), np.sin(AX)]); U = np.array([-np.sin(AX), np.cos(AX)])

def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 + 1e-12), 0, 1); return t * t * (3 - 2 * t)

def ell(p, c, r, rot=0.0):
    a = np.deg2rad(rot); ca, sa = np.cos(a), np.sin(a)
    dx, dy, dz = p[..., 0] - c[0], p[..., 1] - c[1], p[..., 2] - (c[2] if len(c) > 2 else 0)
    x, y = ca * dx + sa * dy, -sa * dx + ca * dy
    k0 = np.sqrt((x / r[0])**2 + (y / r[1])**2 + (dz / r[2])**2)
    k1 = np.sqrt((x / r[0]**2)**2 + (y / r[1]**2)**2 + (dz / r[2]**2)**2) + 1e-9
    return k0 * (k0 - 1) / k1

def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * h * k / 6

class Body:
    def __init__(self, f):
        self.f = f
        C = np.array(f["body"]["c"]); self.C = C
        self.breast = C + f["breast"]["at"] * A + f["breast"]["up"] * U
        self.rump = C + f["rump"]["at"] * A + f["rump"]["up"] * U
        self.H = np.array(f["head"]["c"]); self.R = np.array(f["head"]["r"])
        self.tail_root = C - (f["body"]["r"][0] + 0.055) * A + f.get("rise", 0.058) * U
        self.eye = None
        e = f["eye"]["at"]
        d = np.array([e[0], e[1], 0.0]); d[2] = np.sqrt(max(0.0, 1 - d[0]**2 - d[1]**2))
        d = d * self.R; d /= np.linalg.norm(d)
        o = np.array([self.H[0], self.H[1], 0.0])
        t = self.march(o[None], d[None])[0]
        self.eye_n = d; self.eye = o + d * t

    def sdf(self, p):
        p = np.array(p, float); p[..., 2] = np.abs(p[..., 2]); f = self.f
        ax = np.rad2deg(AX); k = f["k"]
        d = ell(p, self.C, f["body"]["r"], ax)
        d = smin(d, ell(p, self.breast, f["breast"]["r"], ax), k)
        d = smin(d, ell(p, self.rump, f["rump"]["r"], ax - 5), k * 1.35)
        # under/upper tail coverts running onto the tail base
        d = smin(d, ell(p, self.tail_root - 0.01 * A, (0.13, 0.031, 0.05), ax - 6), k * 1.2)
        # thighs: feathered tibia bulge out of the lower flank
        hx = self.C[0] + f["leg"]["hipx"] + 0.012
        d = smin(d, ell(p, (hx - .012, self.C[1] - 0.118, 0.082), (0.075, 0.066, 0.052), 24), 0.10)
        d = smin(d, ell(p, f["neck"]["c"], f["neck"]["r"], f["neck"]["rot"]), k * 1.5)
        h = ell(p, f["head"]["c"], f["head"]["r"], f["head"]["rot"])
        h = smin(h, ell(p, f["brow"]["c"], f["brow"]["r"], f["brow"]["rot"]), 0.05)
        # ear coverts give the cheek its fullness
        H, R = self.H, self.R
        h = smin(h, ell(p, (H[0] - 0.01, H[1] - 0.035, 0.062), (0.075, 0.062, 0.062)), 0.05)
        if f["crest"] is not None and f.get("tuft"):
            c = f["crest"]
            h = smin(h, ell(p, (H[0] - 0.074, H[1] + 0.094), (0.066, 0.025, 0.04), 146), 0.075)
        d = smin(d, h, k)
        if self.eye is not None:                       # orbit + soft brow above it
            q = p - self.eye; r2 = (q**2).sum(-1); er = f["eye"]["r"]
            d = d + 0.0085 * np.exp(-r2 / (1.5 * er)**2)
            b = p - (self.eye + np.array([0.004, er * 1.45, 0.0]))
            d = d - 0.0045 * np.exp(-(b**2).sum(-1) / (1.1 * er)**2)
        return d

    def march(self, o, d, tmax=1.0, n=140):
        """First exit along rays starting inside the volume."""
        o = np.broadcast_to(o, d.shape).astype(float)
        ts = np.linspace(0, tmax, n); lo = np.zeros(d.shape[:-1]); found = np.zeros(d.shape[:-1], bool)
        hi = np.full(d.shape[:-1], tmax)
        for i in range(1, n):
            v = self.sdf(o + d * ts[i])
            new = (~found) & (v > 0); hi[new] = ts[i]; lo[new] = ts[i - 1]; found |= new
            if found.all(): break
        for _ in range(26):
            m = (lo + hi) / 2; v = self.sdf(o + d * m[..., None]); ins = v <= 0
            lo = np.where(ins, m, lo); hi = np.where(ins, hi, m)
        return (lo + hi) / 2

    def _frames(self, s):
        """Ray origin, section axis F and cone angle alpha along the bird, bill (0) → tail (1)."""
        H, C = self.H, self.C; f = self.f
        keyS = np.array([0, .10, .22, .34, .46, .62, .78, .90, 1.0])
        org = np.array([H + (.045, -.006), H + (.02, 0), H + (-.005, -.012), H + (-.062, -.075), C + .17 * A + .055 * U,
                        C + .03 * A, C - .13 * A + .004 * U, C - .25 * A + .012 * U, self.tail_root + .03 * A])
        ang = np.array([-6, 6, 30, 50, 44, 26, 22, 22, 22.])           # direction of F, degrees
        alp = np.array([5, 42, 84, 90, 90, 90, 96, 112, 171.])
        from scipy.interpolate import PchipInterpolator as PI
        o = np.stack([PI(keyS, org[:, i])(s) for i in range(2)], -1)
        return o, np.deg2rad(PI(keyS, ang)(s)), np.deg2rad(PI(keyS, alp)(s))

    def surface(self, s, phi):
        """s: (n,), phi: (m,) with 0 dorsal → pi ventral (right side)."""
        o, a, al = self._frames(s)
        F2 = np.stack([np.cos(a), np.sin(a)], -1); U2 = np.stack([-np.sin(a), np.cos(a)], -1)
        cp, sp = np.cos(phi)[None], np.sin(phi)[None]
        ca, sa = np.cos(al)[:, None], np.sin(al)[:, None]
        d = np.zeros((len(s), len(phi), 3))
        for i in range(2): d[..., i] = ca * F2[:, None, i] + sa * cp * U2[:, None, i]
        d[..., 2] = sa * sp
        O = np.zeros_like(d); O[..., 0] = o[:, None, 0]; O[..., 1] = o[:, None, 1]
        t = self.march(O, d)
        return O + d * t[..., None]

    def build(self, ns=385, nphi=193):
        """Arc-length re-parametrised surface grid (heads get extra texels)."""
        phi = np.linspace(0, np.pi, nphi)
        s = np.linspace(0, 1, 600); pc = np.linspace(0, np.pi, 7)
        P = self.surface(s, pc)
        L = np.linalg.norm(np.diff(P, axis=0), axis=-1).mean(1)
        mid = (s[1:] + s[:-1]) / 2
        w = 1 + 0.55 * (1 - smooth(.30, .46, mid))
        cum = np.concatenate([[0], np.cumsum(L * w)]); cum /= cum[-1]
        self.s_grid = np.interp(np.linspace(0, 1, ns), cum, s)
        # equalise phi spacing too
        P = self.surface(self.s_grid, phi)
        dphi = np.linalg.norm(np.diff(P, axis=1), axis=-1)
        cum = np.concatenate([np.zeros((ns, 1)), np.cumsum(dphi, 1)], 1); cum /= cum[:, -1:]
        lin = np.linspace(0, 1, nphi); out = np.zeros_like(P)
        for i in range(ns):
            for c in range(3): out[i, :, c] = np.interp(lin, cum[i], P[i, :, c])
        self.P = out; self.ns, self.nphi = ns, nphi
        return out

    def normal(self, p, e=1e-3):
        g = np.stack([self.sdf(p + np.eye(3)[i] * e) - self.sdf(p - np.eye(3)[i] * e) for i in range(3)], -1)
        return g / (np.linalg.norm(g, axis=-1, keepdims=True) + 1e-12)

    def side_z(self, x, y):
        """z of the outer surface seen from the side (0 outside the outline)."""
        o = np.stack([x, y, np.zeros_like(x)], -1); ins = self.sdf(o) < -0.002
        d = np.zeros_like(o); d[..., 2] = 1
        t = self.march(o, d, .4, 100); return np.where(ins, t, 0.0)

if __name__ == "__main__":
    import cv2
    from forms import FORMS
    W = 420; sheet = np.full((3 * 330, 4 * W, 3), 255, np.uint8)
    for i, (n, f) in enumerate(FORMS.items()):
        b = Body(f); s = np.linspace(0, 1, 60); P = b.build(121, 41)
        N = b.normal(P); li = np.clip((N * np.array([-.35, .75, .55])).sum(-1) * .5 + .5, 0, 1)
        img = np.full((330, W, 3), 255, np.uint8); T = lambda p: (np.stack([230 + p[..., 0] * 360, 310 - p[..., 1] * 360], -1)).astype(int)
        q = T(P)
        for a in range(120):
            for c in range(40):
                poly = np.array([q[a, c], q[a + 1, c], q[a + 1, c + 1], q[a, c + 1]]); g = int(230 * li[a, c])
                cv2.fillConvexPoly(img, poly, (g, g, g))
        for a in range(0, 121, 6): cv2.polylines(img, [q[a].reshape(-1, 1, 2)], False, (200, 120, 60), 1)
        cv2.circle(img, tuple(T(b.eye)), 9, (0, 0, 0), -1); cv2.putText(img, n, (8, 20), 0, .5, (0, 0, 0))
        r, c = divmod(i, 4); sheet[r * 330:(r + 1) * 330, c * W:(c + 1) * W] = img
    cv2.imwrite("/tmp/sculpt.png", sheet)
