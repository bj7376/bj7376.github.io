import * as THREE from "three";

/*
  Runtime side of the bird pipeline (assets are baked by tools/birds).

  One bird = one skinned mesh = one draw call. Body, eyes, bill, legs, tail and wings
  share a texture atlas; every wing/tail vertex also stores its spread position, and
  the vertex shader blends folded → open. LOD0 (24k triangles, normal map, fur shells)
  is for the gallery, LOD1/2 (3.2k / 1k triangles, one texture fetch) for the page.
*/

const BASE = "/birds/";
export type SpeciesInfo = {
  id: string; ko: string; en: string; sci: string; bill: number;
  joints: { neck: number[]; head: number[]; jaw: number[]; arm: number[]; hand: number[]; tail: number[]; hip: number[]; bodyc: number[]; tibia: number; tarsus: number };
};
type Manifest = { v: string; q: number; bones: string[]; species: SpeciesInfo[] };
export type Lod = 0 | 1 | 2;

const once = <T,>(cache: Map<string, Promise<T>>, key: string, make: () => Promise<T>) => {
  let p = cache.get(key);
  if (!p) { p = make(); p.catch(() => cache.delete(key)); cache.set(key, p); }
  return p;
};
let version = "";
const get = async (f: string) => {
  const r = await fetch(BASE + f + (version && `?v=${version}`));       // content hash → cached forever
  if (!r.ok) throw new Error(`${f}: ${r.status}`);
  return r;
};

let manifest: Promise<Manifest> | null = null;
export const loadManifest = () => (manifest ??= get("birds.json").then((r) => r.json()).then((m: Manifest) => { version = m.v; return m; }));

type Shared = { n: number; bodyIdx: number; uv: THREE.BufferAttribute; si: THREE.BufferAttribute; sw: THREE.BufferAttribute; d: THREE.BufferAttribute; index: THREE.BufferAttribute };

/** Owns every GPU resource, so one dispose() releases it all when the garden unmounts. */
export class BirdLibrary {
  private shared = new Map<string, Promise<Shared>>();
  private geo = new Map<string, Promise<THREE.BufferGeometry>>();
  private tex = new Map<string, Promise<THREE.Texture>>();
  private disposables: { dispose(): void }[] = [];
  constructor(public info: Manifest, private anisotropy: number) {}

  static async create(renderer: THREE.WebGLRenderer) {
    return new BirdLibrary(await loadManifest(), Math.min(4, renderer.capabilities.getMaxAnisotropy()));
  }

  private loadShared(lod: Lod) {
    return once(this.shared, String(lod), async () => {
      const b = await (await get(`shared.l${lod}.bin`)).arrayBuffer();
      const [n, ni, bodyIdx] = new Uint32Array(b, 0, 4);
      const vb = new THREE.InterleavedBuffer(new Uint8Array(b, 16, n * 16), 16);
      const uvb = new THREE.InterleavedBuffer(new Uint16Array(b, 16, n * 8), 8);
      const at = (o: number, norm: boolean) => new THREE.InterleavedBufferAttribute(vb, 4, o, norm) as unknown as THREE.BufferAttribute;
      return {
        n, bodyIdx, uv: new THREE.InterleavedBufferAttribute(uvb, 2, 0, true) as unknown as THREE.BufferAttribute,
        si: at(4, false), sw: at(8, true), d: at(12, true), index: new THREE.BufferAttribute(new Uint16Array(b, 16 + n * 16, ni), 1),
      };
    });
  }

  geometry(id: string, lod: Lod) {
    return once(this.geo, `${id}.${lod}`, async () => {
      const [sh, b] = await Promise.all([this.loadShared(lod), get(`${id}.l${lod}.bin`).then((r) => r.arrayBuffer())]);
      const i16 = new THREE.InterleavedBuffer(new Int16Array(b), 10), i8 = new THREE.InterleavedBuffer(new Int8Array(b), 20);
      const g = new THREE.BufferGeometry();
      g.setIndex(sh.index);
      g.setAttribute("position", new THREE.InterleavedBufferAttribute(i16, 3, 0, true));
      g.setAttribute("aPose", new THREE.InterleavedBufferAttribute(i16, 4, 0, true));
      g.setAttribute("aOpen", new THREE.InterleavedBufferAttribute(i16, 4, 4, true));
      g.setAttribute("normal", new THREE.InterleavedBufferAttribute(i8, 3, 16, true));
      g.setAttribute("aCover", new THREE.InterleavedBufferAttribute(i8, 1, 19, true));
      g.setAttribute("uv", sh.uv); g.setAttribute("skinIndex", sh.si); g.setAttribute("skinWeight", sh.sw); g.setAttribute("aData", sh.d);
      g.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0.4, 0), 1.6);
      g.userData.bodyIdx = sh.bodyIdx;
      this.disposables.push(g);
      return g;
    });
  }

  texture(file: string, srgb = true) {
    return once(this.tex, file, async () => {
      const bmp = await createImageBitmap(await (await get(file)).blob(), { colorSpaceConversion: "none", premultiplyAlpha: "none" });
      const t = new THREE.Texture(bmp as unknown as HTMLImageElement);
      t.flipY = false; t.anisotropy = this.anisotropy; t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      t.minFilter = THREE.LinearMipmapLinearFilter; t.needsUpdate = true;
      this.disposables.push(t);
      return t;
    });
  }

  async load(id: string, lod: Lod, size: 256 | 512 | 1024) {
    const [geo, map, relief] = await Promise.all([this.geometry(id, lod), this.texture(`${id}.${size}.webp`), lod === 0 ? this.texture("relief.webp", false) : null]);
    const bird = new Bird(this.info, this.info.species.find((s) => s.id === id)!, geo, map, relief);
    if (lod === 0) bird.addFur(await this.geometry(id, 1));
    return bird;
  }

  dispose() { this.disposables.forEach((d) => d.dispose()); this.disposables = []; this.geo.clear(); this.tex.clear(); this.shared.clear(); }
}

// ---------------------------------------------------------------- shading
const SUN = new THREE.Vector3(-0.42, 0.78, 0.55).normalize();
const VERT = /* glsl */ `
#include <common>
#include <skinning_pars_vertex>
attribute vec4 aPose; attribute vec4 aOpen; attribute vec4 aData;   // xyz + ambient occlusion, folded and open
uniform vec3 uSpread; uniform float uQ;           // wingR, wingL, tail
varying vec2 vUv; varying vec3 vN; varying vec4 vD; // ao, gloss, wing flag, shell height
#ifdef SHELLS
attribute float aCover; uniform float uFur;
#else
varying vec3 vP;
#endif
void main() {
  float part = floor(aData.x * 255.0 + .5);
  float open = part == 1.0 ? uSpread.x : part == 2.0 ? uSpread.y : part == 3.0 ? uSpread.z : 0.0;
  vec3 p = mix(aPose.xyz, aOpen.xyz, open) * uQ;
  float wing = part == 1.0 || part == 2.0 ? 1.0 : 0.0;
  vec3 objectNormal = normalize(mix(normal, vec3(0., 1., 0.), wing * open));
  float ao = mix(aPose.w, aOpen.w, max(uSpread.x, uSpread.y));
  vD = vec4(ao, aData.y, wing + (part == 3.0 ? .5 : 0.), 0.);
#ifdef SHELLS
  float h = (float(gl_InstanceID) + 1.0) / float(SHELLS);
  vec3 flow = vec3(-.90, -.38, 0.); flow -= objectNormal * dot(flow, objectNormal);
  float len = aData.z * mix(1. - aCover, 1., uSpread.x);
  p += (objectNormal * h + flow * h * h * 1.35) * uFur * len; vD.w = h; vD.z = len;
#endif
  vec3 transformed = p;
  #include <skinbase_vertex>
  #include <skinnormal_vertex>
  #include <skinning_vertex>
  vUv = uv; vN = mat3(modelMatrix) * objectNormal;
  vec4 w = modelMatrix * vec4(transformed, 1.0);
#ifndef SHELLS
  vP = w.xyz;
#endif
  gl_Position = projectionMatrix * viewMatrix * w;
}`;

const FRAG = /* glsl */ `
#include <common>
uniform sampler2D uMap; uniform vec3 uSun, uView; uniform float uAlpha;
varying vec2 vUv; varying vec3 vN; varying vec4 vD;
#ifdef HQ
uniform sampler2D uRelief;
#endif
#ifndef SHELLS
varying vec3 vP;
#endif
#ifdef SHELLS
float h21(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float strand(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(h21(i), h21(i + vec2(1, 0)), f.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), f.x), f.y); }
#endif
void main() {
  vec3 alb = texture2D(uMap, vUv).rgb;
  float ao = vD.x, gloss = vD.y; vec3 N = normalize(vN);
#ifdef SHELLS
  float h = vD.w, s = strand(vUv * vec2(95., 520.)) * .62 + strand(vUv * vec2(210., 1150.) + 7.) * .38;
  float cov = (s - .20 - h * .58) / max(fwidth(s), .04) + .5; if (cov < .05 || vD.z < .04) discard;
  alb *= .86 + .20 * h; ao = mix(ao, 1., h * .35);
#else
  if (!gl_FrontFacing) { N = -N; alb = mix(alb, vec3(dot(alb, vec3(.33))) + .05, .45); }
#endif
#if defined(HQ) && !defined(SHELLS)
  vec3 r = texture2D(uRelief, vUv).xyz * 2. - 1.;
  vec3 dpx = dFdx(vP), dpy = dFdy(vP); vec2 dx = dFdx(vUv), dy = dFdy(vUv);
  vec3 T = cross(dpy, N) * dx.x + cross(N, dpx) * dy.x, B = cross(dpy, N) * dx.y + cross(N, dpx) * dy.y;
  float k = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
  N = normalize(T * k * r.x * .9 + B * k * r.y * .9 + N * r.z);
#endif
  float nl = dot(N, uSun), nv = clamp(dot(N, uView), 0., 1.);
  float wrap = mix(.32, .0, gloss);
  float d = clamp((nl + wrap) / (1. + wrap), 0., 1.); d *= mix(1., d, .35);
  float sky = N.y * .5 + .5; ao = ao * ao * .35 + ao * .65;
  vec3 amb = mix(vec3(.285, .270, .258), vec3(.405, .428, .468), sky) * ao;
  vec3 col = alb * (amb + vec3(.575, .550, .505) * d * mix(.55, 1., ao));
  float rim = 1. - nv; rim *= rim * rim;                                  // light catching the loose barbs
  float pale = dot(alb, vec3(.33));                                       // dark plumage catches a rim, white plumage turns to shade
  col += (alb * .55 + .045) * rim * (1. - gloss) * (.35 + .65 * sky) * ao * (1. - smoothstep(.15, .55, pale)); col *= 1. - .30 * rim * smoothstep(.45, .85, pale);
  vec3 H = normalize(uSun + uView); float nh = clamp(dot(N, H), 0., 1.);
  float wing = vD.z;
#ifndef SHELLS
  col += vec3(1., .97, .92) * (pow(nh, 22.) * .055 * (.5 + wing) * (1. - gloss) + pow(nh, 60.) * .20 * smoothstep(.1, .5, gloss) * (1. - step(.9, gloss))) * d * ao;
  if (gloss > .9) {                                                       // cornea: window highlight + sky reflection
    vec3 R = reflect(-uView, N); float win = smoothstep(.93, .955, dot(R, normalize(vec3(-.30, .74, .60))));
    col = col * .8 + vec3(.95, .98, 1.) * win * .95 + vec3(.40, .46, .54) * (pow(1. - nv, 4.) * .5 + smoothstep(.35, 1., R.y) * .10);
  }
#endif
#ifdef SHELLS
  gl_FragColor = vec4(col, clamp(cov, 0., 1.));
#else
  gl_FragColor = vec4(col, uAlpha);
#endif
  #include <colorspace_fragment>
}`;

function material(map: THREE.Texture, relief: THREE.Texture | null, q: number, shells = 0) {
  const defines: Record<string, unknown> = {};
  if (relief) defines.HQ = 1;
  if (shells) defines.SHELLS = shells;
  // shells: MSAA coverage gives soft barbs without sorting; the colour buffer's alpha is left alone
  const soft = shells ? { alphaToCoverage: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.ZeroFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor } as const : {};
  return new THREE.ShaderMaterial({ ...soft,
    vertexShader: VERT, fragmentShader: FRAG, defines, side: shells ? THREE.FrontSide : THREE.DoubleSide, forceSinglePass: true,
    uniforms: { uMap: { value: map }, uRelief: { value: relief }, uQ: { value: q }, uSpread: { value: new THREE.Vector3() }, uSun: { value: SUN }, uView: { value: new THREE.Vector3(0, 0.24, 0.97).normalize() }, uAlpha: { value: 1 }, uFur: { value: 0.026 } },
  });
}

// ---------------------------------------------------------------- rig
export class Bird {
  readonly root = new THREE.Group();
  readonly mesh: THREE.SkinnedMesh;
  readonly mat: THREE.ShaderMaterial;
  readonly bone: Record<string, THREE.Bone> = {};
  fur?: { mesh: THREE.SkinnedMesh; mat: THREE.ShaderMaterial; geo: THREE.InstancedBufferGeometry };
  private hipY: number; private bodyY: number; readonly l1: number; readonly l2: number;

  constructor(man: Manifest, readonly info: SpeciesInfo, geo: THREE.BufferGeometry, map: THREE.Texture, relief: THREE.Texture | null) {
    const j = info.joints, mirror = (p: number[]) => [p[0], p[1], -p[2]];
    this.l1 = j.tibia; this.l2 = j.tarsus;
    const C = j.bodyc, at: Record<string, [string | null, number[]]> = {
      body: [null, C], neck: ["body", j.neck], head: ["neck", j.head], jaw: ["head", j.jaw], tail: ["body", j.tail],
      armR: ["body", j.arm], handR: ["armR", j.hand], armL: ["body", mirror(j.arm)], handL: ["armL", mirror(j.hand)],
      hipR: [null, j.hip], ankleR: ["hipR", [j.hip[0], j.hip[1] - this.l1, j.hip[2]]], footR: ["ankleR", [j.hip[0], j.hip[1] - this.l1 - this.l2, j.hip[2]]],
      hipL: [null, mirror(j.hip)], ankleL: ["hipL", [j.hip[0], j.hip[1] - this.l1, -j.hip[2]]], footL: ["ankleL", [j.hip[0], j.hip[1] - this.l1 - this.l2, -j.hip[2]]],
    };
    const bones = man.bones.map((n) => { const b = new THREE.Bone(); b.name = n; this.bone[n] = b; return b; });
    this.mat = material(map, relief, man.q);
    this.mesh = new THREE.SkinnedMesh(geo, this.mat);
    for (const n of man.bones) {
      const [par, p] = at[n], o = par ? at[par][1] : [0, 0, 0];
      this.bone[n].position.set(p[0] - o[0], p[1] - o[1], p[2] - o[2]); this.bone[n].rotation.order = "YZX";
      (par ? this.bone[par] : this.mesh).add(this.bone[n]);
    }
    this.mesh.updateMatrixWorld(true);
    this.mesh.bind(new THREE.Skeleton(bones), new THREE.Matrix4());
    this.mesh.frustumCulled = false;
    this.hipY = j.hip[1]; this.bodyY = C[1];
    this.root.add(this.mesh);
    this.legs(...STAND);
  }

  /** Soft down on the silhouette (gallery only): instanced shells over the body triangles. */
  addFur(src: THREE.BufferGeometry, shells = 14) {
    const g = new THREE.InstancedBufferGeometry();
    g.index = src.index; for (const k in src.attributes) g.setAttribute(k, src.attributes[k]);
    g.setDrawRange(0, src.userData.bodyIdx); g.instanceCount = shells; g.boundingSphere = src.boundingSphere;
    const mat = material(this.mat.uniforms.uMap.value, null, this.mat.uniforms.uQ.value, shells);
    mat.uniforms.uSpread = this.mat.uniforms.uSpread;
    const m = new THREE.SkinnedMesh(g, mat); m.bind(this.mesh.skeleton, new THREE.Matrix4()); m.frustumCulled = false; this.root.add(m);
    this.fur = { mesh: m, mat, geo: g };
  }

  /** Tibia angle a and tarsus angle b from vertical; + is forward. Real birds: tibia back, tarsus forward. */
  legs(a: number, b: number, grounded = true, side?: "L" | "R") {
    for (const s of side ? [side] : ["L", "R"]) {
      this.bone["hip" + s].rotation.z = a; this.bone["ankle" + s].rotation.z = b - a; this.bone["foot" + s].rotation.z = -b;
    }
    if (side) return;
    const reach = this.l1 * Math.cos(a) + this.l2 * Math.cos(b) + 0.010;
    const y = grounded ? reach - this.hipY : 0;                     // drop the body until the soles touch the ground
    this.lift(y);
  }
  /** Feet drawn up into the belly feathers for flight (k: 0 standing … 1 tucked). */
  tuck(k: number) {
    const m = THREE.MathUtils.lerp;
    this.legs(m(STAND[0], 0.9, k), m(STAND[1], -1.7, k), false);
    this.bone.hipL.position.y = this.bone.hipR.position.y = this.hipY + 0.11 * k;
    this.bone.footL.rotation.z = this.bone.footR.rotation.z = m(-STAND[1], -1.25, k);
  }
  lift(y: number) {
    this.bone.body.position.y = this.bodyY + y;
    this.bone.hipR.position.y = this.bone.hipL.position.y = this.hipY + y;
  }
  /** spread 0 folded … 1 open; flap = shoulder angle (+ up); wrist follows with its own angle */
  wings(spread: number, flap = 0, wrist = 0) {
    const u = this.mat.uniforms.uSpread.value as THREE.Vector3; u.x = u.y = spread;
    this.bone.armR.rotation.x = -flap; this.bone.armL.rotation.x = flap; this.bone.handR.rotation.x = -wrist; this.bone.handL.rotation.x = wrist;
  }
  pitch(z: number, roll = 0) { this.bone.body.rotation.z = z; this.bone.body.rotation.x = roll; }
  tail(z: number) { this.bone.tail.rotation.z = z; }
  gape(k: number) { this.bone.jaw.rotation.z = -k * 0.42; }
  tailFan(k: number) { this.mat.uniforms.uSpread.value.z = k; }
  look(yaw: number, pitch = 0, roll = 0) {
    const { neck, head } = this.bone;
    neck.rotation.y = yaw * 0.38; head.rotation.y = yaw * 0.62; neck.rotation.z = pitch * 0.45; head.rotation.z = pitch * 0.55; head.rotation.x = roll;
  }
  set alpha(a: number) { this.mat.uniforms.uAlpha.value = a; this.mat.transparent = a < 1; }
  get alpha() { return this.mat.uniforms.uAlpha.value; }

  dispose() { this.mat.dispose(); this.mesh.skeleton.dispose(); if (this.fur) { this.fur.mat.dispose(); this.fur.geo.dispose(); } }
}
export const STAND: [number, number] = [-0.62, 0.42];
export const CROUCH: [number, number] = [-1.05, 0.95];
