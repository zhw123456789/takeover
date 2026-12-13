// Top-down blocking view (from the 布景 page, set.js): the set cut at 2.5 m, every person / car's route over the
// whole story, named spots, and — new for ② 构建 — where everyone is at the current story frame. Data: /api/p/<pid>/set.
import * as THREE from "three";
import { esc } from "/ui/nav.js";

export const COLORS = ["#ffd166", "#7fb3ff", "#ef476f", "#06d6a0", "#f78c6b", "#c77dff", "#e9ecef"];
export const colorOf = (i) => COLORS[i % COLORS.length];

const geom = ([sx, sy, sz], kind) => (kind === "cylinder" ? new THREE.CylinderGeometry(sx / 2, sx / 2, sy, 16)
  : kind === "sphere" ? new THREE.SphereGeometry(0.5, 12, 8).scale(sx, sy, sz) : new THREE.BoxGeometry(sx, sy, sz));

export function posAt(path, f) {
  if (!path.length) return null;
  for (let k = 1; k < path.length; k++) if (path[k][0] >= f) {
    const [fa, xa, za] = path[k - 1], [fb, xb, zb] = path[k], t = (f - fa) / Math.max(1e-6, fb - fa);
    return [xa + (xb - xa) * t, za + (zb - za) * t];
  }
  return path.at(-1).slice(1);
}

export class Plan {
  constructor(canvas, tagsEl) {
    this.canvas = canvas; this.tagsEl = tagsEl;
    this.R = new THREE.WebGLRenderer({ canvas, antialias: true });
    this.scene = new THREE.Scene();
    this.cam = new THREE.OrthographicCamera(-10, 10, 10, -10, 0.1, 3000);
    this.cam.up.set(0, 0, -1);
    this.scene.add(new THREE.HemisphereLight(0xdfe6ff, 0x3a3328, 1.8));
    this.world = new THREE.Group(); this.paths = new THREE.Group(); this.hi = new THREE.Group(); this.now = new THREE.Group();
    this.scene.add(this.world, this.paths, this.hi, this.now);
    this.mats = {}; this.view = "act"; this.sel = -1; this.f = 0; this.cx = 0; this.cz = 0; this.half = 10;
    canvas.addEventListener("wheel", (e) => { e.preventDefault(); this.half *= e.deltaY > 0 ? 1.12 : 1 / 1.12; this.draw(); }, { passive: false });
    let drag = null;
    canvas.addEventListener("mousedown", (e) => (drag = [e.clientX, e.clientY]));
    window.addEventListener("mouseup", () => (drag = null));
    window.addEventListener("mousemove", (e) => {
      if (!drag) return;
      const k = (2 * this.half) / canvas.clientWidth;
      this.cx -= (e.clientX - drag[0]) * k; this.cz -= (e.clientY - drag[1]) * k; drag = [e.clientX, e.clientY]; this.draw();
    });
  }
  mat(c) { return (this.mats[c] ||= new THREE.MeshStandardMaterial({ color: c, roughness: 0.9 })); }
  line(pts, color, y, opacity = 1) {
    return new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts.map(([, x, z]) => new THREE.Vector3(x, y, z))),
      new THREE.LineBasicMaterial({ color, transparent: true, opacity, depthTest: false }));
  }
  dot(x, z, r, color, y = 3) { const m = new THREE.Mesh(new THREE.SphereGeometry(r, 14, 10), new THREE.MeshBasicMaterial({ color, depthTest: false })); m.position.set(x, y, z); m.renderOrder = 5; return m; }

  build(D) {
    this.D = D; this.world.clear(); this.paths.clear(); this.hi.clear(); this.sel = -1;
    let x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9;
    for (const o of D.objects) {
      if (o.pos[1] >= 2.5) continue; // plan cut: no ceilings / upper gallery
      const m = new THREE.Mesh(geom(o.size, o.kind), this.mat(o.color));
      m.position.set(o.pos[0], o.pos[1] + o.size[1] / 2, o.pos[2]);
      this.world.add(m);
      if (o.id !== "Floor" || D.skill === "figures") { x0 = Math.min(x0, o.pos[0] - o.size[0] / 2); x1 = Math.max(x1, o.pos[0] + o.size[0] / 2); z0 = Math.min(z0, o.pos[2] - o.size[2] / 2); z1 = Math.max(z1, o.pos[2] + o.size[2] / 2); }
    }
    for (const d of D.dyn) {
      const m = new THREE.Mesh(geom(d.size, d.kind), this.mat(d.color)), a = d.m;
      m.matrixAutoUpdate = false;
      m.matrix.set(a[0], a[1], a[2], a[9], a[3], a[4], a[5], a[10], a[6], a[7], a[8], a[11], 0, 0, 0, 1);
      this.world.add(m);
    }
    this.boxAll = { cx: (x0 + x1) / 2, cz: (z0 + z1) / 2, w: x1 - x0, h: z1 - z0 };
    let a0 = 1e9, a1 = -1e9, b0 = 1e9, b1 = -1e9;
    D.who.forEach((w, i) => {
      if (!w.path.length) return;
      this.paths.add(this.line(w.path, colorOf(i), 2.5, w.moves ? 0.9 : 0.5));
      for (const [, x, z] of w.path) { a0 = Math.min(a0, x); a1 = Math.max(a1, x); b0 = Math.min(b0, z); b1 = Math.max(b1, z); }
    });
    const pad = Math.max(1, Math.max(a1 - a0, b1 - b0) * 0.15);
    this.boxAct = { cx: (a0 + a1) / 2, cz: (b0 + b1) / 2, w: a1 - a0 + pad * 2, h: b1 - b0 + pad * 2 };
    this.unit = Math.max(this.boxAll.w, this.boxAll.h) / 220;
    this.frame(this.view);
  }
  frame(v) {
    this.view = v;
    const B = v === "act" ? this.boxAct : this.boxAll;
    if (!B) return; // Layout can change before scene data arrives.
    const asp = this.canvas.clientWidth / Math.max(1, this.canvas.clientHeight) || 16 / 9;
    this.cx = B.cx; this.cz = B.cz; this.half = Math.max(B.w, B.h * asp) / 2 * 1.06 + 0.5;
    this.draw();
  }
  // where everyone is at story frame f (big dots), redrawn every tick
  setFrame(f) {
    this.f = f; this.now.clear();
    if (!this.D) return;
    this.D.who.forEach((p, k) => { const q = posAt(p.path, f); if (q) this.now.add(this.dot(q[0], q[1], this.unit * (p.moves ? 2.2 : 1.5), colorOf(k), 3.4)); });
    this.draw();
  }
  // highlight what happens between the previous beat's key moment and this one's
  select(i) {
    this.sel = i; this.hi.clear();
    this.paths.children.forEach((c) => c.material && (c.material.opacity = i >= 0 ? 0.25 : 1));
    if (i >= 0 && this.D.beats[i]?.f != null) {
      const B = this.D.beats, f1 = B[i].f;
      const prev = B.slice(0, i).reverse().find((b) => b.f != null);
      const f0 = prev ? prev.f : 0, tail = this.D.fps * 0.4;
      this.D.who.forEach((p, k) => {
        if (!p.moves) return;
        const seg = p.path.filter(([f]) => f >= f0 && f <= f1 + tail).filter((q, j, A) => !j || Math.hypot(q[1] - A[j - 1][1], q[2] - A[j - 1][2]) > this.unit * 0.05);
        if (seg.length > 1) {
          const curve = new THREE.CatmullRomCurve3(seg.map(([, x, z]) => new THREE.Vector3(x, 2.8, z)));
          const m = new THREE.Mesh(new THREE.TubeGeometry(curve, Math.min(200, seg.length * 3), this.unit * 1.3, 8, false), new THREE.MeshBasicMaterial({ color: colorOf(k), depthTest: false, transparent: true, opacity: 0.85 }));
          m.renderOrder = 4; this.hi.add(m);
        }
      });
    }
    this.draw();
  }
  draw() {
    const c = this.canvas, w = c.clientWidth, h = c.clientHeight;
    if (w < 2 || h < 2 || !this.D) return;
    this.R.setPixelRatio(devicePixelRatio); this.R.setSize(w, h, false);
    const asp = w / h, cam = this.cam;
    cam.left = -this.half; cam.right = this.half; cam.top = this.half / asp; cam.bottom = -this.half / asp;
    cam.position.set(this.cx, 500, this.cz); cam.lookAt(this.cx, 0, this.cz); cam.updateProjectionMatrix();
    this.scene.background = new THREE.Color("#16181c");
    this.R.render(this.scene, cam);
    this.tags();
  }
  tags() {
    if (!this.tagsEl) return;
    const D = this.D, w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    const at = (x, z) => { const v = new THREE.Vector3(x, 0, z).project(this.cam); return [((v.x + 1) / 2) * w, ((1 - v.y) / 2) * h]; };
    const out = [];
    for (const a of D.anchors) { const [x, y] = at(a.pos[0], a.pos[2]); out.push(`<span class="tag anchor" style="left:${x}px;top:${y}px">${esc(a.name)}</span>`); }
    D.who.forEach((p, i) => {
      const q = posAt(p.path, this.f); if (!q) return;
      const [x, y] = at(q[0], q[1]);
      out.push(`<span class="tag" style="left:${x}px;top:${y}px;background:${colorOf(i)};color:#111">${esc(p.name)}</span>`);
    });
    this.tagsEl.innerHTML = out.join("");
  }
}
