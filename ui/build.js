// ② 构建: the set and the movement, before any camera. Left: a free 3D view you orbit around (the same objects and
// moving parts the shots and the renderer use, played on story time). Right: the top-down blocking (routes, named
// spots, where everyone is now). One story-time transport drives both; the Story list jumps to a sentence; the
// Design storyboard sits underneath for comparison. Read-only for now.
import * as THREE from "three";
import { beamMesh } from "./beam.js";
import { OrbitControls } from "/ui/vendor/OrbitControls.js";
import { $, api, esc, topbar } from "/ui/nav.js";
import { Plan, colorOf } from "/ui/plan2d.js";

const S = { pid: null, D: null, M: null, W: null, f: 0, playing: false, sel: -1, xray: true };

// ---------- 3D: free orbit view -------------------------------------------------------------------------------------
const c3 = $("#v3d");
const R3 = new THREE.WebGLRenderer({ canvas: c3, antialias: true });
const scene = new THREE.Scene();
const cam = new THREE.PerspectiveCamera(40, 16 / 9, 0.1, 5000);
const ctl = new OrbitControls(cam, c3);
ctl.enableDamping = true; ctl.dampingFactor = 0.12; ctl.maxPolarAngle = Math.PI * 0.49;
ctl.addEventListener("change", () => draw3());
scene.add(new THREE.HemisphereLight(0xe8ecff, 0x40382c, 1.9));
const sun = new THREE.DirectionalLight(0xffffff, 0.9); sun.position.set(30, 60, 20); scene.add(sun);
const root = new THREE.Group(), routes = new THREE.Group();
scene.add(root, routes);
const parts = {}, glow = [], walls = [], roofs = [];

const geom = (kind, [sx, sy, sz]) => (kind === "cylinder" ? new THREE.CylinderGeometry(sx / 2, sx / 2, sy, 16)
  : kind === "sphere" ? new THREE.SphereGeometry(0.5, 16, 10).scale(sx, sy, sz) : new THREE.BoxGeometry(sx, sy, sz));
function mat(o) {
  const m = new THREE.MeshStandardMaterial({ color: o.color, roughness: 0.9 });
  if (o.glow) { m.emissive = new THREE.Color(o.glow.color); m.emissiveIntensity = Math.min(o.glow.strength / 10, 2.5); m.userData.glow = o.glow; glow.push(m); }
  return m;
}
function buildWorld(W, D) {
  root.clear(); routes.clear(); walls.length = 0; roofs.length = 0; glow.length = 0;
  for (const k in parts) delete parts[k];
  scene.background = new THREE.Color(W.world?.color || "#0b0f18");
  for (const o of W.objects) {
    const m = new THREE.Mesh(geom(o.kind, o.size), mat(o));
    m.position.set(o.pos[0], o.pos[1] + o.size[1] / 2, o.pos[2]);
    root.add(m);
    if (/ceiling|roof/i.test(o.id)) roofs.push(m);
    // indoor walls: tall and thin; see-through so you can look into the room from any side
    else if (D.skill === "figures" && o.size[1] >= 3 && Math.min(o.size[0], o.size[2]) <= 0.4) walls.push(m);
  }
  for (const [id, d] of Object.entries(W.parts)) {
    const m = d.glow?.beam ? beamMesh(d) : new THREE.Mesh(geom(d.kind, d.size), mat(d));
    m.matrixAutoUpdate = false; root.add(m); parts[id] = m;
  }
  D.who.forEach((w, i) => {  // the whole-story route of everyone who moves, on the floor
    if (!w.moves || w.path.length < 2) return;
    const y = D.skill === "figures" ? 0.04 : 0.4;
    const g = new THREE.BufferGeometry().setFromPoints(w.path.map(([, x, z]) => new THREE.Vector3(x, y, z)));
    routes.add(new THREE.Line(g, new THREE.LineBasicMaterial({ color: colorOf(i), transparent: true, opacity: 0.8 })));
  });
  setXray(S.xray);
  reset3();
}
function setXray(on) {
  S.xray = on; $("#xray").classList.toggle("on", on);
  roofs.forEach((m) => (m.visible = !on));
  walls.forEach((m) => { m.material.transparent = on; m.material.opacity = on ? 0.16 : 1; m.material.depthWrite = !on; m.material.needsUpdate = true; });
  draw3();
}
function reset3() {
  // indoors: the whole room; outdoors: where the cars go. Seen from high up at an angle, from the door side.
  let x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9;
  const grow = (x, z) => { x0 = Math.min(x0, x); x1 = Math.max(x1, x); z0 = Math.min(z0, z); z1 = Math.max(z1, z); };
  if (S.D.skill === "figures") { for (const o of S.D.objects) if (o.pos[1] < 2.5 && o.id !== "Floor") { grow(o.pos[0] - o.size[0] / 2, o.pos[2] - o.size[2] / 2); grow(o.pos[0] + o.size[0] / 2, o.pos[2] + o.size[2] / 2); } }
  else for (const [, x, z] of S.D.who.filter((w) => w.moves).flatMap((w) => w.path)) grow(x, z);
  if (x0 > x1) { x0 = z0 = -5; x1 = z1 = 5; }
  const cx = (x0 + x1) / 2, cz = (z0 + z1) / 2, size = Math.max(6, x1 - x0, z1 - z0);
  const d = size * (S.D.skill === "figures" ? 1.05 : 0.8);
  ctl.target.set(cx, 0.8, cz);
  if (S.D.skill === "figures") cam.position.set(cx + d * 0.3, d * 1.0, cz + d * 0.72);
  else cam.position.set(cx + d * 0.12, d * 1.25, cz + d * 0.5);  // streets: steeper, so the roads show between buildings
  cam.near = Math.max(0.05, d / 400); cam.far = d * 40; cam.updateProjectionMatrix();
  ctl.update(); draw3();
}
function applyFrame() {
  const M = S.M; if (!M) return;
  const fr = M.samples[Math.max(0, Math.min(M.samples.length - 1, Math.round(S.f / M.step)))];
  for (const [id, a] of Object.entries(fr.parts)) {
    const m = parts[id]; if (!m) continue;
    m.matrix.set(a[0], a[1], a[2], a[9], a[3], a[4], a[5], a[10], a[6], a[7], a[8], a[11], 0, 0, 0, 1);
    m.matrixWorldNeedsUpdate = true;
  }
  for (const g of glow) { const ch = g.userData.glow.channel; if (ch) g.emissiveIntensity = Math.min(g.userData.glow.strength / 10, 2.5) * (fr.channels?.[ch] ?? 1); }
}
function size3() {
  const w = c3.clientWidth, h = c3.clientHeight;
  if (w < 2 || h < 2) return false;
  if (c3.width !== Math.floor(w * devicePixelRatio) || c3.height !== Math.floor(h * devicePixelRatio)) { R3.setPixelRatio(devicePixelRatio); R3.setSize(w, h, false); }
  cam.aspect = w / h; cam.updateProjectionMatrix(); return true;
}
function draw3() { if (size3()) R3.render(scene, cam); }

// ---------- top-down plan --------------------------------------------------------------------------------------------
const plan = new Plan($("#plan"), $("#tags"));
document.querySelectorAll("#paneP .tools button").forEach((b) => (b.onclick = () => {
  document.querySelectorAll("#paneP .tools button").forEach((x) => x.classList.toggle("on", x === b)); plan.frame(b.dataset.v);
}));

// ---------- story time transport -------------------------------------------------------------------------------------
// the sentence being acted now: the first one whose key moment is still ahead (or just happened)
function curBeat() { const i = S.D.beats.findIndex((b) => b.f != null && b.f >= S.f - 0.5); return i >= 0 ? i : S.D.beats.findLastIndex((b) => b.f != null); }
function show() {
  applyFrame(); draw3(); plan.setFrame(S.f);
  const fps = S.D.fps, k = curBeat();
  $("#scrub").value = Math.round(S.f);
  $("#tc").textContent = `故事 ${(S.f / fps).toFixed(2)}s / ${(S.D.frames / fps).toFixed(1)}s` + (k >= 0 ? ` · 第 ${k + 1} 句` : "");
  document.querySelectorAll("#blist li").forEach((li) => li.classList.toggle("now", +li.dataset.i === k));
}
let last = 0;
function loop(ts) {
  if (S.playing && S.D) {
    const dt = last ? (ts - last) / 1000 : 0;
    S.f += dt * S.D.fps;
    if (S.f >= S.D.frames - 1) { S.f = S.D.frames - 1; pause(); }
    show();
  }
  if (ctl.enableDamping) ctl.update();
  last = ts;
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
function play() { if (S.f >= S.D.frames - 1.5) S.f = 0; S.playing = true; $("#play").textContent = "❚❚ 暂停"; }
function pause() { S.playing = false; $("#play").textContent = "▶ 播放"; }
$("#play").onclick = () => (S.playing ? pause() : play());
$("#scrub").oninput = (e) => { pause(); S.f = +e.target.value; show(); };
window.addEventListener("keydown", (e) => {
  if (e.target.closest("input,textarea,select,button,dialog") || !S.D) return;
  if (e.code === "Space") { e.preventDefault(); $("#play").click(); }
});
function jumpTo(i, frame = null) {
  const B = S.D.beats; if (B[i]?.f == null) return;
  pause(); S.sel = i; plan.select(i);
  S.f = frame ?? B[i].f;
  document.querySelectorAll("#blist li").forEach((li) => li.classList.toggle("on", +li.dataset.i === i));
  show();
}

// ---------- layout + side panels ---------------------------------------------------------------------------------------
function setLayout(l) {
  $("#views").className = "bviews lay-" + l;
  document.querySelectorAll("#layout button").forEach((b) => b.classList.toggle("on", b.dataset.l === l));
  localStorage.setItem("buildLayout", l);
  requestAnimationFrame(() => { draw3(); plan.frame(plan.view); });
}
document.querySelectorAll("#layout button").forEach((b) => (b.onclick = () => setLayout(b.dataset.l)));
$("#xray").onclick = () => setXray(!S.xray);
$("#reset3").onclick = reset3;
function setRef(on) {
  $("#ref").hidden = !on; $("#refToggle").classList.toggle("on", on); localStorage.setItem("buildRef", on ? "1" : "0");
  requestAnimationFrame(() => { draw3(); plan.draw(); });
}
$("#refToggle").onclick = () => setRef($("#ref").hidden);
new ResizeObserver(() => { draw3(); plan.draw(); }).observe($("#views"));

function side(D, G) {
  $("#title").textContent = `调度 · ${D.scene_name}`;
  $("#sub").textContent = `${D.title} · 故事 ${(D.frames / D.fps).toFixed(1)} 秒`;
  $("#summary").innerHTML = `<b>${esc(D.title)}</b> · ${esc(D.scene_name)} · ${D.who.filter((w) => w.moves).length} 个在动的人/车 · ${D.beats.length} 个动作节拍`;
  $("#blist").innerHTML = D.beats.map((b, i) => `<li data-i="${i}" class="${b.f == null ? "none" : ""}" title="${b.f == null ? "这一句没有一个明确的“关键那一下”" : "跳到该句的关键动作"}">
    <span class="n">${i + 1}</span><span>${esc(b.text)}</span><span class="t">${b.s != null ? b.s.toFixed(1) + "s" : "—"}</span></li>`).join("");
  document.querySelectorAll("#blist li").forEach((li) => { if (!li.classList.contains("none")) li.onclick = () => jumpTo(+li.dataset.i); });
  $("#usable").innerHTML = D.usable.map((u) => `<li>${esc(u)}</li>`).join("");
  $("#who").innerHTML = D.who.map((w, i) => `<span><i style="background:${colorOf(i)}"></i>${esc(w.name)} · ${w.kind}${w.moves ? "" : "（不动）"}</span>`).join("");
  $("#toDesign").href = `/design?p=${S.pid}`; $("#toCut").href = `/cut?p=${S.pid}`;
  const segments = S.timeline?.segments || [];
  $("#refstrip").innerHTML = (G?.panels || []).map((p, i) => `<figure data-b="${p.beat ?? ""}" title="${esc(p.why_shot)}">
      ${p.has_img ? `<img src="${p.img}">` : '<div class="no"></div>'}<figcaption>${i + 1} · ${p.beat != null ? `第 ${p.beat + 1} 句` : "过渡"}</figcaption></figure>`).join("")
    || '<div class="sub">还没有分镜。</div>';
  document.querySelectorAll("#refstrip figure").forEach((f, i) => { if (f.dataset.b !== "") f.onclick = () => jumpTo(+f.dataset.b, segments[i]?.in); });
}

async function load(pid) {
  const [project, D, W, M, G] = await Promise.all([api(`/api/p/${pid}`), api(`/api/p/${pid}/set`), api(`/projects/${pid}/world_render.json?${Date.now()}`), api(`/api/p/${pid}/motion`), api(`/api/p/${pid}/design`).catch(() => null)]);

  S.timeline = project.timeline; S.D = D; S.W = W; S.M = M; S.f = 0;
  $("#scrub").max = D.frames - 1;
  side(D, G);
  plan.build(D);
  buildWorld(W, D);
  show();
}

(async function init() {
  const nav = await topbar("build", () => load(nav.pid));
  S.pid = nav.pid;
  const q = new URLSearchParams(location.search);  // deep link: ?layout=tb&beat=6
  setLayout(["lr", "tb", "3d", "plan"].includes(q.get("layout")) ? q.get("layout") : localStorage.getItem("buildLayout") || "lr");
  setRef(localStorage.getItem("buildRef") !== "0");
  await load(S.pid);
  if (q.get("beat")) jumpTo(+q.get("beat") - 1);
})();
