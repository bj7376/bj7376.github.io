import * as THREE from "three";
import { Bird, BirdLibrary, CROUCH, STAND, type Lod } from "./model";

/*
  The feeding ground at the bottom of every page.

  Cost control, in order of effect: one draw call per bird, a blob shadow instead of a
  shadow map, a canvas no wider than the content column, 30 fps while nobody moves,
  nothing at all while the tab is hidden, and a governor that lowers resolution and
  LOD when the device cannot hold the frame rate.
*/

const STRIP_H = 240;      // px, matches .bird-garden in CSS
const PX = 34;            // px per world unit (a bird is ~0.76 units tall)
const SCALE = 0.95;
const GROUND_PAD = 0.9;   // world units between screen bottom and ground line
const DEPTH = 0.7;        // ground half-depth (z)
const MARGIN = 84;        // px of canvas beyond the column, for tails and wings
const MAX_SEEDS = 30, MAX_BIRDS = 6;

type Mode = "idle" | "hop" | "peck" | "fly" | "land" | "leave";
type Seed = { x: number; z: number; r: number; c: number; taken: boolean; gone: boolean };
type Actor = {
  b: Bird; mode: Mode; t: number; phase: number; vel: THREE.Vector3; target: THREE.Vector3 | null; seed: Seed | null; pecks: number; stay: number;
  from: THREE.Vector3; to: THREE.Vector3; dur: number; wait: number; next: number; absorb: number; air: number;
  spread: number; yaw: number; yawTo: number; roll: number; rollTo: number; pitch: number; flick: number; tailFlick: number;
};

const { lerp, clamp } = THREE.MathUtils;
const rand = (a: number, b: number) => a + Math.random() * (b - a);
const ease = (x: number) => x * x * (3 - 2 * x);
const damp = (a: number, b: number, rate: number, dt: number) => b + (a - b) * Math.exp(-rate * dt);

export async function startGarden(host: HTMLElement, signal: AbortSignal) {
  let renderer: THREE.WebGLRenderer;
  try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" }); } catch { return; }
  const canvas = renderer.domElement;
  let lib: BirdLibrary | null = null;
  const cleanup: (() => void)[] = [() => { lib?.dispose(); renderer.dispose(); renderer.forceContextLoss(); canvas.remove(); }];
  signal.addEventListener("abort", () => cleanup.forEach((f) => f()), { once: true });
  lib = await BirdLibrary.create(renderer);
  if (signal.aborted) { lib.dispose(); return; }
  host.appendChild(canvas);

  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 60);
  camera.position.set(0, 5, 20); camera.lookAt(0, 0, 0);

  // ---------- quality tiers: [pixel ratio cap, lod, texture]
  const TIERS: [number, Lod, 256 | 512][] = [[2, 1, 512], [1.5, 1, 512], [1.25, 2, 512], [1, 2, 256]];
  const weak = (navigator.hardwareConcurrency ?? 8) <= 2;
  let tier = weak ? 2 : 0;

  // ---------- layout: canvas covers the content column only
  const B = { lo: -10, hi: 10, skyTop: 4 };
  let left = 0, width = 0;
  const layout = () => {
    const w = window.innerWidth, shell = document.querySelector(".shell");
    let l = 0, r = w;
    if (shell) { const q = shell.getBoundingClientRect(), cs = getComputedStyle(shell); l = q.left + parseFloat(cs.paddingLeft); r = q.right - parseFloat(cs.paddingRight); }
    left = Math.max(0, Math.floor(l - MARGIN)); width = Math.min(w, Math.ceil(r + MARGIN)) - left;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, TIERS[tier][0]));
    renderer.setSize(width, STRIP_H, false);
    canvas.style.cssText = `position:absolute;left:${left}px;bottom:0;width:${width}px;height:${STRIP_H}px`;
    const hw = width / PX / 2;
    Object.assign(camera, { left: -hw, right: hw, bottom: -GROUND_PAD, top: STRIP_H / PX - GROUND_PAD }); camera.updateProjectionMatrix();
    B.lo = (l - left) / PX - hw + 0.5; B.hi = (r - left) / PX - hw - 0.5;
    if (B.hi < B.lo) B.lo = B.hi = (B.lo + B.hi) / 2;
    B.skyTop = STRIP_H / PX - GROUND_PAD - 0.8;
  };
  layout();
  const clampX = (x: number) => clamp(x, B.lo, B.hi), clampZ = (z: number) => clamp(z, -DEPTH, DEPTH);

  // ---------- seeds: one instanced draw, shading baked into vertex colours
  const seedGeo = new THREE.SphereGeometry(0.042, 7, 5); seedGeo.scale(1.5, 0.72, 1);
  const sp = seedGeo.attributes.position, sc = new Float32Array(sp.count * 3);
  for (let i = 0; i < sp.count; i++) sc.fill(0.78 + (sp.getY(i) / 0.03) * 0.26, i * 3, i * 3 + 3);
  seedGeo.setAttribute("color", new THREE.BufferAttribute(sc, 3));
  const seedMesh = new THREE.InstancedMesh(seedGeo, new THREE.MeshBasicMaterial({ vertexColors: true }), MAX_SEEDS);
  const seedCols = [0xc9a66b, 0x9a7440, 0x4a423c].map((c) => new THREE.Color(c));
  seedMesh.frustumCulled = false; scene.add(seedMesh);
  let seeds: Seed[] = [];
  const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0), P = new THREE.Vector3(), S = new THREE.Vector3(1, 1, 1);
  const drawSeeds = () => {
    seeds = seeds.filter((s) => !s.gone);
    seeds.forEach((s, i) => { seedMesh.setMatrixAt(i, M.compose(P.set(s.x, 0.03, s.z), Q.setFromAxisAngle(Y, s.r), S.setScalar(1))); seedMesh.setColorAt(i, seedCols[s.c]); });
    seedMesh.count = seeds.length; seedMesh.instanceMatrix.needsUpdate = true; if (seedMesh.instanceColor) seedMesh.instanceColor.needsUpdate = true;
  };
  const scatter = (cx: number, n: number, r: number) => {
    for (let i = 0; i < n && seeds.length < MAX_SEEDS; i++) seeds.push({ x: clampX(cx + rand(-r, r)), z: rand(-DEPTH, DEPTH), r: rand(0, 3.14), c: (Math.random() * 3) | 0, taken: false, gone: false });
    drawSeeds();
  };

  // ---------- soft contact shadows: one instanced quad per bird
  const shadowGeo = new THREE.PlaneGeometry(2.4, 1.3); shadowGeo.rotateX(-Math.PI / 2);
  const shadowK = new THREE.InstancedBufferAttribute(new Float32Array(MAX_BIRDS + 2), 1); shadowGeo.setAttribute("k", shadowK);
  const shadowMat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    vertexShader: "attribute float k; varying vec2 v; varying float a; void main(){ v = uv * 2. - 1.; a = k; gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.); }",
    fragmentShader: "varying vec2 v; varying float a; void main(){ vec2 b = v * vec2(3.6, 3.7) - vec2(.15, 0.), t = (v - vec2(-.42, 0.)) * vec2(4.2, 9.); float s = exp(-dot(b, b)) * .34 + exp(-dot(t, t)) * .10; gl_FragColor = vec4(.13, .12, .16, s * a); }",
  });
  const shadows = new THREE.InstancedMesh(shadowGeo, shadowMat, MAX_BIRDS + 2); shadows.frustumCulled = false; shadows.renderOrder = -1; scene.add(shadows);
  cleanup.unshift(() => { [seedGeo, seedMesh.material as THREE.Material, seedMesh, shadowGeo, shadowMat, shadows].forEach((d) => d.dispose()); });

  // ---------- birds
  const actors: Actor[] = [];
  const population = Math.round(clamp(((B.hi - B.lo) * PX) / 150, 4, MAX_BIRDS));
  let expected = 0;                                                   // on stage + still loading
  const pick = () => {
    const here = new Set(actors.map((a) => a.b.info.id)), free = lib!.info.species.filter((s) => !here.has(s.id) && !loading.has(s.id));
    return free[(Math.random() * free.length) | 0].id;
  };
  const loading = new Set<string>();
  const spawn = async (arriving: boolean, slot = 0) => {
    const id = pick(); loading.add(id); expected++;
    let b: Bird;
    try { b = await lib!.load(id, TIERS[tier][1], TIERS[tier][2]); } catch { expected--; loading.delete(id); return; }
    loading.delete(id);
    if (signal.aborted) { b.dispose(); return; }
    b.root.scale.setScalar(SCALE); b.root.rotation.y = Math.random() < 0.5 ? rand(-0.35, 0.35) : Math.PI + rand(-0.35, 0.35);
    const a: Actor = {
      b, mode: "idle", t: rand(0, 1), phase: rand(0, 10), vel: new THREE.Vector3(), target: null, seed: null, pecks: 0, stay: 3, from: new THREE.Vector3(), to: new THREE.Vector3(),
      dur: 0.15, wait: 0, next: rand(0.4, 1.4), absorb: 0, air: 0, spread: 0, yaw: 0, yawTo: 0, roll: 0, rollTo: 0, pitch: 0, flick: 0, tailFlick: 0,
    };
    if (arriving) { b.root.position.set(rand(B.lo, B.hi), B.skyTop + 1.2, rand(-DEPTH, DEPTH)); b.alpha = 0.001; a.spread = 1; a.vel.set(rand(-2, 2), -1, 0); beginLanding(a); }
    else b.root.position.set(lerp(B.lo, B.hi, clamp((slot + rand(0.25, 0.75)) / population, 0, 1)), 0, rand(-DEPTH, DEPTH));   // spread out, never stacked
    scene.add(b.root); actors.push(a);
  };
  const drop = (a: Actor) => { release(a); scene.remove(a.b.root); a.b.dispose(); actors.splice(actors.indexOf(a), 1); expected--; };
  cleanup.unshift(() => [...actors].forEach(drop));

  const v = new THREE.Vector3(), v2 = new THREE.Vector3();
  const grounded = (a: Actor) => a.mode === "idle" || a.mode === "hop" || a.mode === "peck";
  const release = (a: Actor) => { if (a.seed) { a.seed.taken = false; a.seed = null; } };
  const face = (a: Actor, d: THREE.Vector3, k: number) => {
    const r = a.b.root.rotation, yaw = Math.atan2(-d.z, d.x), e = Math.atan2(Math.sin(yaw - r.y), Math.cos(yaw - r.y)); r.y += e * Math.min(1, k); return Math.abs(e);
  };
  const nearestSeed = (p: THREE.Vector3) => { let best: Seed | null = null, bd = Infinity; for (const s of seeds) { if (s.taken) continue; const d = (s.x - p.x) ** 2 + (s.z - p.z) ** 2; if (d < bd) { bd = d; best = s; } } return best; };
  function beginLanding(a: Actor) { const s = nearestSeed(a.b.root.position); a.target = new THREE.Vector3(clampX(s ? s.x + rand(-0.7, 0.7) : rand(B.lo, B.hi)), 0, rand(-DEPTH, DEPTH)); a.mode = "land"; a.t = 0; }
  const takeOff = (a: Actor, leave: boolean, burst = 1) => {
    release(a); a.mode = leave ? "leave" : "fly"; a.t = 0; a.target = null; a.air = rand(1.3, 2.8);
    const dir = Math.cos(a.b.root.rotation.y) >= 0 ? 1 : -1; a.vel.set(dir * rand(1, 2.6) * burst, 3.4 * burst, 0); a.b.gape(0);
  };
  /** one two-footed hop toward `to` */
  const hop = (a: Actor, to: THREE.Vector3) => {
    a.from.copy(a.b.root.position).setY(0); v.subVectors(to, a.from).setY(0);
    a.to.copy(a.from).addScaledVector(v.normalize(), Math.min(v.length() ? to.distanceTo(a.from) : 0, rand(0.12, 0.21)));
    for (const o of actors) {                                          // personal space
      if (o === a || !grounded(o)) continue;
      v2.subVectors(a.to, o.b.root.position).setY(0); const d = v2.length(); if (d > 0 && d < 0.62) a.to.addScaledVector(v2.normalize(), (0.62 - d) * 0.5);
    }
    a.to.set(clampX(a.to.x), 0, clampZ(a.to.z)); a.dur = rand(0.135, 0.175); a.mode = "hop"; a.t = 0; a.yawTo = 0; a.rollTo = 0;
  };
  const REACH = 0.36 * SCALE;                                          // bill touches down this far ahead of the feet

  const update = (a: Actor, dt: number) => {
    const b = a.b, p = b.root.position; a.t += dt; a.phase += dt;
    let pitch = -0.05, headPitch = 0, tail = 0, spread = 0, flap = 0, wrist = 0, fan = 0;

    switch (a.mode) {
      case "idle": {
        a.absorb = Math.max(0, a.absorb - dt); const k = ease(a.absorb / 0.22), br = Math.sin(a.phase * 2.3) * 0.02;
        b.legs(lerp(STAND[0], CROUCH[0], k) + br, lerp(STAND[1], CROUCH[1], k) - br);
        pitch = -0.05 - k * 0.12 + br * 0.5; tail = Math.sin(a.phase * 1.7) * 0.02;
        // small birds look around in quick saccades, then hold dead still
        if (Math.random() < dt * 1.9) { a.yawTo = rand(-1, 1); a.rollTo = Math.random() < 0.35 ? rand(-0.35, 0.35) : 0; headPitch = rand(-0.1, 0.1); }
        if (Math.random() < dt * 0.35) a.flick = 0.16;
        if (Math.random() < dt * 0.8) a.tailFlick = 0.18;
        if (a.target && a.wait > 0) { a.wait -= dt; if (a.wait <= 0) hop(a, a.target); break; }
        if (a.t > a.next) {
          a.next = rand(0.5, 1.5); a.t = 0; const s = nearestSeed(p), r = Math.random();
          if (r < 0.03) takeOff(a, true); else if (r < 0.055) takeOff(a, false);
          else if (s && r < 0.76) { a.seed = s; s.taken = true; v.set(p.x - s.x, 0, p.z - s.z); if (v.lengthSq() < 0.01) v.set(-Math.cos(b.root.rotation.y), 0, Math.sin(b.root.rotation.y)); v.normalize().multiplyScalar(REACH); a.target = new THREE.Vector3(clampX(s.x + v.x), 0, clampZ(s.z + v.z)); hop(a, a.target); }
          else if (r < 0.9) { a.target = new THREE.Vector3(clampX(p.x + rand(-1.6, 1.6)), 0, rand(-DEPTH, DEPTH)); hop(a, a.target); }
        }
        break;
      }
      case "hop": {
        v.subVectors(a.to, a.from); if (v.lengthSq() > 1e-6) face(a, v, dt * 20);
        const u = Math.min(1, a.t / a.dur);
        if (u < 0.2) { const k = ease(u / 0.2); b.legs(lerp(STAND[0], CROUCH[0], k), lerp(STAND[1], CROUCH[1], k)); pitch = -0.12 - 0.08 * k; tail = 0.08 * k; }
        else if (u < 0.82) {
          const q = (u - 0.2) / 0.62, up = Math.sin(q * Math.PI);
          p.lerpVectors(a.from, a.to, q); p.y = 0.07 * 4 * q * (1 - q);
          // push straight back, swing both feet through, reach forward for the ground
          if (q < 0.3) { const k = q / 0.3; b.legs(lerp(CROUCH[0], -0.42, k), lerp(CROUCH[1], -0.10, k)); } else { const k = ease((q - 0.3) / 0.7); b.legs(lerp(-0.42, -0.70, k), lerp(-0.10, 0.62, k)); }
          pitch = -0.20 + 0.10 * up; tail = 0.08 - 0.14 * up; a.flick = Math.max(a.flick, 0.05 * up);
        } else { p.copy(a.to); const c = Math.sin(((u - 0.82) / 0.18) * Math.PI); b.legs(lerp(STAND[0], CROUCH[0], c * 0.7), lerp(STAND[1], CROUCH[1], c * 0.7)); pitch = -0.12; tail = 0.16 * c; }
        if (u >= 1) {
          p.copy(a.to); a.mode = "idle"; a.t = 0; if (!a.target) break;
          if (p.distanceTo(a.target) < 0.09) { a.target = null; if (a.seed) { a.mode = "peck"; a.pecks = 0; } }
          else if (a.seed?.gone) { a.seed = null; a.target = null; }
          else { const pause = Math.random() < 0.28; a.wait = pause ? rand(0.18, 0.6) : rand(0.005, 0.045); if (pause) a.yawTo = rand(-0.9, 0.9); }
        }
        break;
      }
      case "peck": {
        const s = a.seed; if (s && a.pecks === 0) { v.set(s.x - p.x, 0, s.z - p.z); if (face(a, v, dt * 16) > 0.25) { a.t = 0; b.legs(...STAND); break; } }
        const w = a.t * 10.5, k = Math.max(0, Math.sin(w)), kk = k * k * (3 - 2 * k);
        b.legs(lerp(STAND[0], -0.95, kk), lerp(STAND[1], 0.8, kk)); pitch = -0.05 - 0.68 * kk; headPitch = -0.80 * kk; tail = 0.12 * kk; a.yawTo = 0; a.rollTo = 0;
        b.gape(clamp(Math.sin(w + 0.5), 0, 1) * 0.55 * (kk < 0.93 ? 1 : 0));
        if (w > Math.PI * 2 * (a.pecks + 1)) {
          a.pecks++;
          if (s && a.pecks >= 1) { s.gone = true; a.seed = null; drawSeeds(); }
          if (a.pecks >= a.stay) { a.mode = "idle"; a.t = 0; a.stay = 1 + ((Math.random() * 3) | 0); b.gape(0); }
        }
        break;
      }
      case "fly": case "leave": {
        a.air -= dt; b.tuck(Math.min(1, a.t / 0.18));
        // bounding flight: a burst of wingbeats, then a short bound with the wings shut
        const cyc = a.t % 0.62, bound = a.t > 0.55 && cyc > 0.46 && a.vel.y < 2.2, w = a.t * Math.PI * 2 * 11;
        spread = bound ? 0.12 : 1; flap = bound ? 0 : 0.28 + Math.sin(w) * 0.95; wrist = bound ? 0 : Math.sin(w - 0.9) * 0.5; fan = bound ? 0 : 0.18;
        if (a.mode === "leave") { v.set(a.vel.x >= 0 ? 4.4 : -4.4, 6, 0); a.vel.lerp(v, Math.min(1, dt * 1.6)); if (p.y > B.skyTop - 0.7) b.alpha = Math.max(0, b.alpha - dt * 1.9); }
        else {
          if (!a.target) a.target = new THREE.Vector3(clampX(p.x + rand(-3, 3)), rand(1.5, B.skyTop - 0.3), clampZ(p.z));
          v.subVectors(a.target, p); if (v.length() < 0.5) a.target = null; a.vel.lerp(v.normalize().multiplyScalar(4.2), Math.min(1, dt * 2.2)); if (bound) a.vel.y -= dt * 5;
          if (a.air <= 0) beginLanding(a);
        }
        p.addScaledVector(a.vel, dt); if (a.mode === "fly") p.x = clampX(p.x); p.z = clampZ(p.z);
        v.copy(a.vel).setY(0); if (v.lengthSq() > 0.01) face(a, v, dt * 7);
        pitch = -0.42 + clamp(a.vel.y * 0.11, -0.2, 0.55); headPitch = -pitch * 0.85 - 0.12; tail = -0.05; a.yawTo = 0; a.rollTo = 0;
        break;
      }
      case "land": {
        if (b.alpha < 1) b.alpha = Math.min(1, b.alpha + dt * 1.8);
        v.subVectors(a.target!, p); const d = v.length(), near = ease(clamp(1 - d / 1.5, 0, 1)), w = a.t * Math.PI * 2 * lerp(11, 8.5, near);
        // flare: body reared up, wings high, tail fanned, feet thrown forward
        spread = 1; flap = lerp(0.28, 0.55, near) + Math.sin(w) * lerp(0.95, 0.6, near); wrist = Math.sin(w - 0.9) * 0.45; fan = lerp(0.18, 0.85, near);
        if (near > 0.05) b.legs(lerp(0.5, -0.25, near), lerp(-0.9, 0.55, near), false); else b.tuck(1);
        a.vel.lerp(v.normalize().multiplyScalar(Math.min(4, 0.7 + d * 0.95)), Math.min(1, dt * 3.2)); p.addScaledVector(a.vel, dt); p.x = clampX(p.x); p.z = clampZ(p.z);
        v.copy(a.vel).setY(0); if (v.lengthSq() > 0.02) face(a, v, dt * 6);
        pitch = lerp(-0.3, 0.32, near); headPitch = -pitch * 0.9; a.yawTo = 0; a.rollTo = 0;
        if (d < 0.09 || p.y <= 0) { p.y = 0; a.vel.set(0, 0, 0); a.target = null; b.alpha = 1; a.mode = "idle"; a.t = 0; a.absorb = 0.22; a.next = rand(0.4, 1); }
        break;
      }
    }

    // ---------- secondary motion, blended so no pose ever snaps
    a.spread = damp(a.spread, spread, spread > a.spread ? 34 : 17, dt); a.flick = Math.max(0, a.flick - dt); a.tailFlick = Math.max(0, a.tailFlick - dt);
    const flick = a.mode === "idle" || a.mode === "hop" ? Math.sin(Math.min(1, a.flick / 0.16) * Math.PI) * 0.14 : 0;
    b.wings(Math.min(1, a.spread + flick), flap * a.spread, wrist * a.spread); b.tailFan(Math.max(fan, flick * 0.5));
    a.pitch = damp(a.pitch, pitch, a.mode === "peck" ? 60 : 22, dt); b.pitch(a.pitch); b.tail(tail + Math.sin(Math.min(1, a.tailFlick / 0.18) * Math.PI) * 0.22);
    a.yaw = damp(a.yaw, a.yawTo, 24, dt); a.roll = damp(a.roll, a.rollTo, 18, dt); b.look(a.yaw, headPitch + (a.mode === "idle" || a.mode === "hop" ? -a.pitch * 0.7 : 0), a.roll);
  };

  const drawShadows = () => {
    actors.forEach((a, i) => {
      const p = a.b.root.position, h = p.y, s = 1 + h * 0.35; shadows.setMatrixAt(i, M.compose(P.set(p.x + h * 0.25, 0.002, p.z - h * 0.2), Q.setFromAxisAngle(Y, a.b.root.rotation.y), S.setScalar(SCALE * s))); shadowK.setX(i, a.b.alpha * Math.max(0, 1 - h * 0.45));
    });
    shadows.count = actors.length; shadows.instanceMatrix.needsUpdate = true; shadowK.needsUpdate = true;
  };

  for (let i = 0; i < 3; i++) scatter(rand(B.lo, B.hi), 5, 0.6);
  await Promise.all(Array.from({ length: population }, (_, i) => spawn(false, i)));
  if (signal.aborted) return;

  // ---------- interaction (window-level; the canvas never intercepts the pointer)
  const worldX = (x: number) => (x - left - width / 2) / PX;
  const inStrip = (y: number) => y > window.innerHeight - STRIP_H * 0.55;
  const interactive = (el: EventTarget | null) => el instanceof Element && !!el.closest("a,button,input,textarea,select,label,summary,video,[role=button],[contenteditable]");
  const birdAt = (e: PointerEvent) => {
    if (e.clientY < window.innerHeight - STRIP_H) return null;
    let best: Actor | null = null, bd = 1;
    for (const a of actors) {
      if (a.b.alpha < 0.5) continue;
      v.copy(a.b.root.position); v.y += 0.38 * SCALE; v.project(camera);
      const x = left + (v.x * 0.5 + 0.5) * width, y = window.innerHeight - STRIP_H * (0.5 + v.y * 0.5), d = Math.hypot((e.clientX - x) / 22, (e.clientY - y) / 20);
      if (d < bd) { bd = d; best = a; }
    }
    return best;
  };
  let hovering = false, last = { x: 0, y: 0, t: 0 };
  const on = (type: string, f: (e: PointerEvent) => void, target: EventTarget = window) => target.addEventListener(type, f as EventListener, { passive: true, signal });
  on("pointerdown", (e) => {
    if (interactive(e.target)) return;
    const hit = birdAt(e);
    if (hit) { if (grounded(hit)) takeOff(hit, true, 1.3); else if (hit.mode !== "leave") { hit.mode = "leave"; hit.t = 0.2; } return; }
    if (!inStrip(e.clientY)) return;
    const x = worldX(e.clientX); let flushed = false;
    for (const a of actors) if (grounded(a) && Math.abs(a.b.root.position.x - x) < 0.7) { takeOff(a, Math.random() < 0.3, 1.2); flushed = true; }
    if (!flushed) scatter(x, 6, 0.4);
  });
  on("pointermove", (e) => {
    const over = !interactive(e.target) && !!birdAt(e);
    if (over !== hovering) { hovering = over; document.documentElement.style.cursor = over ? "pointer" : ""; }
    const now = performance.now(), speed = Math.hypot(e.clientX - last.x, e.clientY - last.y) / Math.max(1, now - last.t); last = { x: e.clientX, y: e.clientY, t: now };
    if (speed < 2.5 || !inStrip(e.clientY)) return;
    const x = worldX(e.clientX); for (const a of actors) if (grounded(a) && Math.abs(a.b.root.position.x - x) < 1.3) takeOff(a, Math.random() < 0.3, 1.1);
  });
  window.addEventListener("resize", layout, { signal });
  cleanup.unshift(() => { document.documentElement.style.cursor = ""; });

  // ---------- frame governor: step down only if it actually helps
  let samples: number[] = [], before = 0, settled = weak;
  const govern = (ms: number) => {
    if (settled || ms > 250) return;
    samples.push(ms); if (samples.length < 90) return;
    const med = samples.sort((x, y) => x - y)[45]; samples = [];
    if (before) { if (med > before * 0.88) { tier--; settled = true; layout(); return; } before = 0; }
    if (med > 22 && tier < TIERS.length - 1) { before = med; tier++; layout(); } else if (med <= 22) settled = performance.now() > 20000;
  };

  // ---------- loop
  let raf = 0, prev = performance.now(), drawn = prev, reseed = 0; const arrivals: number[] = [];
  const loop = (now: number) => {
    raf = requestAnimationFrame(loop); govern(now - prev); prev = now;
    const lively = actors.some((a) => a.mode !== "idle" || a.flick > 0 || a.absorb > 0 || a.wait > 0), since = now - drawn;
    if (since < (lively ? 15 : 31)) return;                          // 60 fps in motion, 30 fps at rest
    drawn = now; const dt = Math.min(since / 1000, 0.05);
    reseed += dt; if (reseed > 7 && seeds.length < 5) { reseed = 0; scatter(rand(B.lo, B.hi), 5, 0.5); }
    for (const a of [...actors]) { update(a, dt); if (a.mode === "leave" && a.b.alpha <= 0) { drop(a); arrivals.push(rand(1.5, 5)); } }
    for (let i = arrivals.length - 1; i >= 0; i--) if ((arrivals[i] -= dt) <= 0) { arrivals.splice(i, 1); if (expected < population) void spawn(true); }
    drawShadows(); renderer.render(scene, camera);
  };
  const visibility = () => { cancelAnimationFrame(raf); if (!document.hidden) { prev = drawn = performance.now(); raf = requestAnimationFrame(loop); } };
  document.addEventListener("visibilitychange", visibility, { signal }); visibility();
  cleanup.unshift(() => cancelAnimationFrame(raf));
}
