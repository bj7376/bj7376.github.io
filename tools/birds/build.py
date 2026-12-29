"""python3 build.py [species …]   → public/birds/*

  shared.l{0,1,2}.bin      topology, uv, skin weights (identical for all species)
  {species}.l{0,1,2}.bin   quantised positions / normals / AO, 20 bytes per vertex
  {species}.{1024,512,256}.webp   baked plumage    relief.webp   shared feather normal map
"""
import sys, json, os, time, glob, hashlib
import numpy as np, cv2
import bpy  # noqa: F401  (provides mathutils' BVH)
from mathutils.bvhtree import BVHTree
from PIL import Image
from forms import FORMS, ORDER
from anatomy import Body, smooth
import mesh as M, groom
from plumage import SP

OUT = os.path.join(os.path.dirname(__file__), "../../public/birds"); os.makedirs(OUT, exist_ok=True); Q = 1.75
rng = np.random.default_rng(1); k = np.arange(56) + .5; r_ = np.sqrt(k / 56); th = k * 2.399963
HEMI = np.stack([r_ * np.cos(th), r_ * np.sin(th), np.sqrt(1 - r_**2)], -1)

def ao(hi, faces, P, N, dist=.30):
    bvh = BVHTree.FromPolygons(hi.tolist(), faces.tolist()); out = np.ones(len(P))
    for i, (p, n) in enumerate(zip(P, N)):
        t = np.cross(n, [0, 0, 1.] if abs(n[2]) < .9 else [1., 0, 0]); t /= np.linalg.norm(t) + 1e-9; b = np.cross(n, t); D = HEMI @ np.stack([t, b, n]); o = (p + n * .006).tolist(); s = 0.
        for d in D:
            h = bvh.ray_cast(o, d.tolist(), dist)
            if h[0] is not None: s += 1 - (h[3] / dist)**.7
        out[i] = 1 - s / len(D)
    return out

def export(name, F, geo=True, tex=True):
    f = FORMS[name]; t = time.time(); info = None
    if geo:
        hi, body = M.build(f, 0)
        wing = (hi["part"] == 1) | (hi["part"] == 2); nowing = hi["f"][~wing[hi["f"][:, 0]]]
        for l in range(3):
            m = hi if l == 0 else M.build(f, l)[0]; n = len(m["pos"])
            a = ao(hi["pos"], hi["f"], m["pos"], m["n"]); a = np.clip(a, 0, 1)**.9; a[m["gloss"] > .9] = 1
            w = (m["part"] == 1) | (m["part"] == 2); ao2 = a.copy(); bd = np.arange(n) < m["bodyn"]
            ao2[bd] = ao(hi["pos"], nowing, m["pos"][bd], m["n"][bd]); ao2[w] = 1
            # how much the folded wing covers each body vertex (hides the down underneath it)
            cover = np.zeros(n); wb = BVHTree.FromPolygons(hi["pos"].tolist(), hi["f"][wing[hi["f"][:, 0]]].tolist())
            for i in np.nonzero(bd)[0]:
                h_ = wb.find_nearest(m["pos"][i].tolist(), .06); cover[i] = 0 if h_[0] is None else 1 - smooth(.022, .05, h_[3])
            buf = np.zeros(n, dtype=[("p", "<i2", 4), ("o", "<i2", 4), ("n", "i1", 4)])
            buf["p"][:, :3] = np.round(m["pos"] / Q * 32767); buf["p"][:, 3] = a * 32767; buf["o"][:, :3] = np.round(m["open"] / Q * 32767); buf["o"][:, 3] = np.clip(ao2, 0, 1) * 32767; buf["n"][:, :3] = np.round(m["n"] * 127); buf["n"][:, 3] = np.round(cover * 127)
            buf.tofile(f"{OUT}/{name}.l{l}.bin")
            if name == ORDER[0] or not os.path.exists(f"{OUT}/shared.l{l}.bin"):
                sh = np.zeros(n, dtype=[("uv", "<u2", 2), ("i", "u1", 4), ("w", "u1", 4), ("d", "u1", 4)]); sh["uv"] = np.round(np.clip(m["uv"], 0, 1) * 65535)
                w0 = np.round(m["bw"][:, 0] * 255); sh["i"][:, :2] = m["bi"]; sh["w"][:, 0] = w0; sh["w"][:, 1] = 255 - w0; sh["d"][:, 0] = m["part"]; sh["d"][:, 1] = np.round(m["gloss"] * 255); sh["d"][:, 2] = np.round(m["fur"] * 255)
                idx = m["f"].astype("<u2").ravel(); bodyf = int((m["f"].max(1) < m["bodyn"]).sum() * 3)
                with open(f"{OUT}/shared.l{l}.bin", "wb") as fh: np.array([n, len(idx), bodyf, m["bodyn"]], "<u4").tofile(fh); sh.tofile(fh); idx.tofile(fh)
        s = SP[name]; info = dict(id=name, ko=s["ko"], en=s["en"], sci=s["sci"], joints=hi["joints"], bill=f["bill"]["len"])
    if tex:
        body = Body(f); body.build(); a, h = groom.bake(name, body, F); im = (a * 255 + .5).astype(np.uint8)
        for r in (1024, 512, 256):
            q = cv2.resize(im, (r, r), interpolation=cv2.INTER_AREA)
            if r < 1024: b = cv2.GaussianBlur(q, (0, 0), .8); q = cv2.addWeighted(q, 1.35, b, -.35, 0)      # keep barbs crisp after reduction
            Image.fromarray(q).save(f"{OUT}/{name}.{r}.webp", quality=84 if r > 256 else 88, method=6)
        if name == "japanese-tit":
            h = cv2.GaussianBlur(h, (0, 0), 1.0); gx = cv2.Sobel(h, cv2.CV_64F, 1, 0, ksize=3) / 8 * 1800; gy = cv2.Sobel(h, cv2.CV_64F, 0, 1, ksize=3) / 8 * 1800
            n = np.stack([-gx, -gy, np.ones_like(gx)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True); n = cv2.resize(n, (1024, 1024), interpolation=cv2.INTER_AREA)
            Image.fromarray(np.clip((n * .5 + .5) * 255, 0, 255).astype(np.uint8)).save(f"{OUT}/relief.webp", quality=90, method=6)
    print(f"{name:26s} {time.time() - t:5.1f}s", flush=True); return info

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")] or ORDER; geo, tex = "--tex" not in sys.argv, "--geo" not in sys.argv
    ref = Body(FORMS["japanese-tit"]); ref.build(); F = groom.placement(ref); mp = f"{OUT}/birds.json"
    man = json.load(open(mp)) if os.path.exists(mp) else dict(q=Q, bones=M.BONES, species=[]); by = {s["id"]: s for s in man["species"]}
    for n in args:
        i = export(n, F, geo, tex)
        if i: by[n] = i
    man["species"] = [by[n] for n in ORDER if n in by]; hs = hashlib.md5()
    for p in sorted(glob.glob(f"{OUT}/*.bin") + glob.glob(f"{OUT}/*.webp")): hs.update(open(p, "rb").read())
    man["v"] = hs.hexdigest()[:8]; json.dump(man, open(mp, "w"), ensure_ascii=False, separators=(",", ":"), default=float)
