import * as THREE from "three";
import { Bird, BirdLibrary } from "./model";

/* /?birds — all twelve species at full detail. Drag to turn them, click one to see it open its wings. */
export async function startGallery(host: HTMLElement, signal: AbortSignal) {
  let renderer: THREE.WebGLRenderer;
  try { renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" }); } catch { return; }
  renderer.setClearColor(0xffffff);
  const lib = await BirdLibrary.create(renderer);
  const birds: { b: Bird; el: HTMLElement; open: number; left: number }[] = [];
  let raf = 0;
  const end = () => { cancelAnimationFrame(raf); birds.forEach((x) => x.b.dispose()); lib.dispose(); renderer.dispose(); renderer.forceContextLoss(); host.replaceChildren(); host.classList.remove("is-gallery"); };
  if (signal.aborted) { end(); return; }
  signal.addEventListener("abort", end, { once: true });
  host.classList.add("is-gallery"); host.append(renderer.domElement);
  const close = document.createElement("a"); close.href = window.location.pathname; close.textContent = "×"; close.className = "bird-gallery-close"; close.setAttribute("aria-label", "Close"); host.append(close);

  const scene = new THREE.Scene(), camera = new THREE.OrthographicCamera(); camera.position.set(0, 5, 20); camera.lookAt(0, 0, 0);
  const up = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion), list = lib.info.species, GX = 1.72, GY = 1.24, PAD = 0.5;                 // PAD: room for the long tails in the first column
  let yaw = 0, vel = 0, cols = 4, px = 100, H = 0, W = 0, dirty = true, moving = 0;
  const place = () => {
    W = host.clientWidth; cols = W > 1000 ? 4 : W > 640 ? 3 : W > 420 ? 2 : 1; const rows = Math.ceil(list.length / cols);
    px = W / (cols * GX + PAD); H = Math.max(host.clientHeight, rows * GY * px + 40);
    if (W > 1000 && H > host.clientHeight) { H = host.clientHeight; px = H / (rows * GY + 0.2); }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, W > 1000 ? 2 : 1.5)); renderer.setSize(W, H);
    Object.assign(camera, { left: -W / px / 2, right: W / px / 2, top: H / px / 2, bottom: -H / px / 2 }); camera.updateProjectionMatrix();
    birds.forEach(({ b, el }, i) => {
      const c = (i % cols) - (cols - 1) / 2, r = (rows - 1) / 2 - Math.floor(i / cols); b.root.position.set(c * GX + PAD / 2, 0, 0).addScaledVector(up, r * GY - 0.32);
      el.style.cssText = `left:${W / 2 + (c * GX + PAD / 2) * px}px;top:${H / 2 - (r * GY - 0.40) * px}px`;
    });
    dirty = true;
  };
  await Promise.all(list.map(async (s, i) => {
    const b = await lib.load(s.id, 0, 1024); if (signal.aborted) { b.dispose(); return; }
    const el = document.createElement("p"); el.className = "bird-gallery-label"; el.append(s.ko); const it = document.createElement("i"); it.textContent = s.sci; el.append(it);
    birds[i] = { b, el, open: 0, left: 0 }; scene.add(b.root); host.append(el);
  }));
  if (signal.aborted) return;
  place(); window.addEventListener("resize", place, { signal });

  let drag: { x: number; moved: number } | null = null;
  host.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, moved: 0 }; }, { signal });
  window.addEventListener("pointermove", (e) => { if (!drag) return; const d = e.clientX - drag.x; drag.x = e.clientX; drag.moved += Math.abs(d); yaw += d * 0.009; vel = d * 0.009; dirty = true; }, { signal });
  window.addEventListener("pointerup", (e) => {
    if (drag && drag.moved < 5) {
      const y = e.clientY + host.scrollTop, rows = Math.ceil(list.length / cols), c = Math.floor(((e.clientX - W / 2) / px - PAD / 2) / GX + cols / 2), r = Math.floor((y - H / 2) / (GY * px) + rows / 2), hit = birds[r * cols + c];
      if (hit && c >= 0 && c < cols) { hit.left = 2.4; dirty = true; }
    }
    drag = null;
  }, { signal });

  let prev = performance.now();
  const loop = (now: number) => {
    raf = requestAnimationFrame(loop); const dt = Math.min((now - prev) / 1000, 0.12); prev = now;
    if (!drag && Math.abs(vel) > 0.0004) { yaw += vel; vel *= Math.exp(-4 * dt); dirty = true; }
    for (const x of birds) {
      x.left -= dt; const want = x.left > 0 ? 1 : 0;                 // counted in drawn time, so slow devices see all of it
      if (!want && x.open < 0.002) { if (x.open) { x.open = 0; x.b.wings(0); x.b.tailFan(0); x.b.pitch(0); dirty = true; } continue; }
      x.open += (want - x.open) * (1 - Math.exp(-9 * dt)); const w = x.left * 11, f = Math.sin(w); x.b.wings(x.open, x.open * (0.35 + f * 0.55), x.open * Math.sin(w - 0.9) * 0.35); x.b.tailFan(x.open * 0.9); x.b.pitch(x.open * 0.06); dirty = true;
    }
    if (dirty) moving = now;
    const still = now - moving > 160;                                 // render on demand; fewer fur shells while turning
    if (!dirty && !(still && moving)) return;
    if (still) moving = 0;
    for (const x of birds) { x.b.root.rotation.y = yaw; if (x.b.fur) x.b.fur.geo.instanceCount = still ? 14 : 9; }
    dirty = false; renderer.render(scene, camera);
  };
  raf = requestAnimationFrame(loop);
}
