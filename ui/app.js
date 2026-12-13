// ③ 剪辑: shot list | 布景(top-down plan) + 镜头画面 in a chosen layout | inspector; the edit plays end to end.
// One-click-plus-small-tweaks: per shot only 更紧/更松/换角度/换侧 + 换一个镜头 + 问 Claude; the whole cut only
// Export uses the director compositor for edits with split shots or grades.
// Two modes on one transport: "shot" scrubs one shot's own track; "cut" plays the edit like the finished film,
// switching shots at the cuts (Unreal's "lock viewport to camera cuts").
import * as THREE from "three";
import { beamMesh } from "./beam.js";
import { api, topbar, toast } from "/ui/nav.js";
import { askBtn } from "/ui/ask.js";

const $ = (s) => document.querySelector(s);
const post = (p, b) => fetch(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) }).then((r) => r.json());
const VERB_ZH = { tight: "更近", loose: "更远", side: "换到另一侧", angle: "换个角度" };
const ROLE_ZH = { intent: "意图", action: "动作", reaction: "反应", anchor: "全景", orientation: "开场" };
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const S = { pid: null, P: null, W: null, shot: null, track: null, t: 0, playing: false, filter: "all", skills: [], partMeshes: {}, glowMats: [],
  mode: "shot", tracks: {}, cut: [], ct: 0, seg: -1, planShot: null, nav: null };

// ---------- three.js: one scene, two views -------------------------------------------------------------------------
const scene = new THREE.Scene();
const camCanvas = $("#camView"), planCanvas = $("#planView");
const rCam = new THREE.WebGLRenderer({ canvas: camCanvas, antialias: true });
const rPlan = new THREE.WebGLRenderer({ canvas: planCanvas, antialias: true });
const shotCam = new THREE.PerspectiveCamera(30, 16 / 9, 0.05, 3000);
const planCam = new THREE.OrthographicCamera(-10, 10, 10, -10, 0.1, 2000);
planCam.up.set(0, 0, -1);
shotCam.layers.enable(2); // the shot camera sees everything; the plan camera skips layer 2 (above the cut)
const overlay = new THREE.Group();
scene.add(overlay);
scene.add(new THREE.HemisphereLight(0xdfe6ff, 0x3a3328, 1.7));
const sun = new THREE.DirectionalLight(0xffffff, 0.7);
sun.position.set(20, 40, 10);
scene.add(sun);

// the shot view is always exactly 16:9 (letterboxed in its pane); the plan view fills its pane
function fitPanes() {
  const cp = $("#camPane").getBoundingClientRect();
  let w = cp.width, h = (w * 9) / 16;
  if (h > cp.height) { h = cp.height; w = (h * 16) / 9; }
  setSize(rCam, camCanvas, Math.floor(w), Math.floor(h));
  const pp = $("#planPane").getBoundingClientRect();
  if (pp.width > 0) { setSize(rPlan, planCanvas, Math.floor(pp.width), Math.floor(pp.height)); framePlan(); }
}
function setSize(r, c, w, h) {
  if (w < 2 || h < 2) return;
  if (c.style.width !== w + "px" || c.style.height !== h + "px") { c.style.width = w + "px"; c.style.height = h + "px"; r.setPixelRatio(devicePixelRatio); r.setSize(w, h, false); }
}
const matCache = {};
function mat(color, glow) {
  const key = color + (glow ? "|" + glow.color + glow.strength + (glow.channel || "") : "");
  if (matCache[key]) return matCache[key];
  const m = new THREE.MeshStandardMaterial({ color, roughness: 0.9 });
  if (glow) { m.emissive = new THREE.Color(glow.color); m.emissiveIntensity = Math.min(glow.strength / 10, 2.5); m.userData.glow = glow; S.glowMats.push(m); }
  return (matCache[key] = m);
}
function geom(kind, size) {
  const [sx, sy, sz] = size;
  if (kind === "cylinder") return new THREE.CylinderGeometry(sx / 2, sx / 2, sy, 16);
  if (kind === "sphere") { const g = new THREE.SphereGeometry(0.5, 16, 10); g.scale(sx, sy, sz); return g; }
  return new THREE.BoxGeometry(sx, sy, sz);
}
function buildWorld(W) {
  for (const c of [...scene.children]) if (c.userData.world) scene.remove(c);
  S.partMeshes = {}; S.glowMats = [];
  const root = new THREE.Group(); root.userData.world = true; scene.add(root);
  scene.background = new THREE.Color(W.world?.color || "#0b0f18");
  for (const o of W.objects) {
    const m = new THREE.Mesh(geom(o.kind, o.size), mat(o.color, o.glow));
    m.position.set(o.pos[0], o.pos[1] + o.size[1] / 2, o.pos[2]);
    if (o.pos[1] >= 2.5) { m.layers.set(2); } // plan cut: ceilings, galleries, lamp heads only in the camera view
    root.add(m);
  }
  for (const [pid, d] of Object.entries(W.parts)) {
    const m = d.glow?.beam ? beamMesh(d) : new THREE.Mesh(geom(d.kind, d.size), mat(d.color, d.glow));
    if (d.glow?.beam) m.layers.set(2);
    m.matrixAutoUpdate = false;
    root.add(m); S.partMeshes[pid] = m;
  }
}
function applyFrame(fr) {
  for (const [pid, m] of Object.entries(fr.parts || {})) {
    const mesh = S.partMeshes[pid]; if (!mesh) continue;
    mesh.matrix.set(m[0], m[1], m[2], m[9], m[3], m[4], m[5], m[10], m[6], m[7], m[8], m[11], 0, 0, 0, 1);
    mesh.matrixWorldNeedsUpdate = true;
  }
  for (const g of S.glowMats) { const ch = g.userData.glow.channel; if (ch) g.emissiveIntensity = Math.min(g.userData.glow.strength / 10, 2.5) * (fr.channels?.[ch] ?? 1); }
  shotCam.fov = (2 * Math.atan(20.25 / 2 / fr.focal) * 180) / Math.PI;
  shotCam.updateProjectionMatrix();
  shotCam.position.set(...fr.cam);
  shotCam.up.set(0, 1, 0);
  shotCam.lookAt(...fr.look);
  if (fr.roll) shotCam.rotateZ((fr.roll * Math.PI) / 180);
}

// ---------- plan overlays ---------------------------------------------------------------------------------------------
function line(pts, color, width = 1) {
  const g = new THREE.BufferGeometry().setFromPoints(pts.map((p) => new THREE.Vector3(p[0], p[1] ?? 0.05, p[2])));
  return new THREE.Line(g, new THREE.LineBasicMaterial({ color, linewidth: width, depthTest: false, transparent: true }));
}
const anchorPart = (sid) => (S.W.parts[`${sid}.pelvis`] ? `${sid}.pelvis` : `${sid}.body`);
function subjectsOf() { return [...S.P.figures, ...S.P.vehicles]; }
function centreAt(fr, sid) { const m = fr.parts?.[anchorPart(sid)]; return m ? [m[9], 0.1, m[11]] : null; }
let frustum = null, axisLine = null, camDot = null;
function buildPlan(track = S.track) {
  overlay.clear();
  const F = track.frames;
  overlay.add(line(F.map((f) => [f.cam[0], 0.2, f.cam[2]]), 0xffd166));
  const pts = F.map((f) => f.cam);
  for (const sid of subjectsOf()) {
    const tr = F.map((f) => centreAt(f, sid)).filter(Boolean);
    if (tr.length) { overlay.add(line(tr, 0x7fb3ff)); pts.push(...tr); }
  }
  camDot = new THREE.Mesh(new THREE.SphereGeometry(0.35, 12, 8), new THREE.MeshBasicMaterial({ color: 0xffd166, depthTest: false }));
  overlay.add(camDot);
  let x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9;
  for (const p of pts) { x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); z0 = Math.min(z0, p[2]); z1 = Math.max(z1, p[2]); }
  S.planBox = { cx: (x0 + x1) / 2, cz: (z0 + z1) / 2, w: x1 - x0, h: z1 - z0 };
  framePlan();
}
function framePlan() {
  const B = S.planBox; if (!B) return;
  const asp = planCanvas.clientWidth / Math.max(1, planCanvas.clientHeight) || 16 / 9;
  const half = Math.max(B.w, B.h * asp) / 2 + 4;
  planCam.left = -half; planCam.right = half; planCam.top = half / asp; planCam.bottom = -half / asp;
  planCam.position.set(B.cx, 400, B.cz); planCam.lookAt(B.cx, 0, B.cz); planCam.updateProjectionMatrix();
}
function updatePlan(fr) {
  if (frustum) overlay.remove(frustum);
  if (axisLine) overlay.remove(axisLine);
  const c = new THREE.Vector3(...fr.cam), l = new THREE.Vector3(...fr.look);
  const f = l.clone().sub(c); const D = f.length(); f.normalize();
  const r = new THREE.Vector3().crossVectors(f, new THREE.Vector3(0, 1, 0)).normalize();
  const hw = (D * 18) / fr.focal;
  const a = c.clone().addScaledVector(f, D).addScaledVector(r, -hw), b = c.clone().addScaledVector(f, D).addScaledVector(r, hw);
  frustum = line([[c.x, 0.3, c.z], [a.x, 0.3, a.z], [b.x, 0.3, b.z], [c.x, 0.3, c.z]], 0xffd166);
  overlay.add(frustum);
  camDot.position.set(c.x, 0.4, c.z);
  const ax = S.P.axis || [];
  if (ax.length === 2) {
    const p = centreAt(fr, ax[0]), q = centreAt(fr, ax[1]);
    if (p && q) { const d = [q[0] - p[0], q[2] - p[2]]; axisLine = line([[p[0] - d[0] * 2, 0.25, p[2] - d[1] * 2], [q[0] + d[0] * 2, 0.25, q[2] + d[1] * 2]], 0xef476f); overlay.add(axisLine); }
  }
}

// ---------- drawing / transport -----------------------------------------------------------------------------------------
const planOn = () => !$("#views").classList.contains("lay-cam");
function frameNow() {
  if (S.mode === "cut" && S.cut.length) {
    const [si, fi] = S.cut[Math.min(S.ct, S.cut.length - 1)];
    const sg = S.P.timeline.segments[si], tr = S.tracks[sg.shot];
    return { fr: tr.frames[fi], track: tr, shot: sg.shot, si };
  }
  return S.track ? { fr: S.track.frames[S.t], track: S.track, shot: S.shot?.id, si: -1 } : null;
}
function renderCamera(now) {
  const segment = S.P.timeline?.segments[now.si];
  if (!segment?.panels) {
    rCam.render(scene, shotCam);
    return;
  }
  const {start, end, progress} = segment.panels;
  const p = progress[S.ct - cutStartOf(now.si)] ?? 1;
  const {x: w, y: h} = rCam.getSize(new THREE.Vector2());
  rCam.setClearColor(0x000000);
  rCam.clear();
  rCam.setScissorTest(true);
  try {
    segment.split.shots.forEach((sid, i) => {
      const fr = S.tracks[sid].frames[S.cut[S.ct][1]];
      if (!fr) return;
      applyFrame(fr);
      const [x, y, width, height] = start[i].map((v, j) => v + p * (end[i][j] - v));
      const box = [x*w/960, (540-y-height)*h/540, width*w/960, height*h/540];
      rCam.setViewport(...box);
      rCam.setScissor(...box);
      rCam.render(scene, shotCam);
    });
  } finally {
    rCam.setScissorTest(false);
    rCam.setViewport(0, 0, w, h);
    applyFrame(now.fr);
  }
}
function draw() {
  const now = frameNow(); if (!now) return;
  fitPanes();
  const { fr, track } = now;
  if (S.planShot !== now.shot || S.planTrack !== track) { buildPlan(track); S.planShot = now.shot; S.planTrack = track; }
  applyFrame(fr);
  overlay.visible = false; renderCamera(now);
  if (planOn()) { overlay.visible = true; updatePlan(fr); rPlan.render(scene, planCam); }
  const fps = track.fps;
  $("#camInfo").textContent = `${fr.focal}mm`;
  if (S.mode === "cut") {
    const segs = S.P.timeline.segments, sg = segs[now.si], total = S.cut.length / fps;
    $("#tc").textContent = `${(S.ct / fps).toFixed(2)}s / ${total.toFixed(1)}s`;
    $("#modeTag").innerHTML = `剪辑 · 第 ${now.si + 1}/${segs.length} 段 · ${sg.split ? "分屏 · " + esc(sg.split.labels?.join(" / ") || sg.split.shots.join(" / ")) : esc(sg.shot)}`;
    $("#scrub").value = S.ct;
    const ph = $("#playhead"); ph.style.display = "block"; ph.style.left = `${(100 * S.ct) / Math.max(1, S.cut.length - 1)}%`;
    if (S.seg !== now.si) { S.seg = now.si; markSeg(now.si); if (!S.playing) syncInspectorToCut(); }
  } else {
    const prev = track.frames[Math.max(0, S.t - 1)], rate = S.t ? fr.w - prev.w : 1;
    $("#tc").textContent = `${(S.t / fps).toFixed(2)}s · 故事 ${(fr.w / fps).toFixed(2)}s · ${rate < 0.95 ? "慢放 ×" + (1 / rate).toFixed(1) : "常速"}`;
    $("#modeTag").textContent = `单个镜头 · ${S.shot?.id || ""}`;
    $("#scrub").value = S.t;
  }
  $("#modeTag").classList.toggle("cut", S.mode === "cut");
}
let last = 0;
function loop(ts) {
  const fps = (S.mode === "cut" ? S.tracks[S.P?.timeline?.segments[0]?.shot] : S.track)?.fps || 24;
  const elapsed = Math.floor((ts - last) * fps / 1000);
  if (S.playing && elapsed > 0) {
    last += elapsed * 1000 / fps;
    if (S.mode === "cut") { if (S.ct >= S.cut.length - 1) { pause(); syncInspectorToCut(); } else S.ct = Math.min(S.ct + elapsed, S.cut.length - 1); }
    else S.t = (S.t + elapsed) % S.track.frames.length;
    draw();
  }
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
function pause() { S.playing = false; $("#play").textContent = "▶"; $("#playCut").textContent = "▶ 播放整条剪辑"; }
function play() {
  if (!S.track && !S.cut.length) return;
  last = performance.now();
  S.playing = true; $("#play").textContent = "❚❚";
  if (S.mode === "cut") { if (S.ct >= S.cut.length - 1) S.ct = 0; $("#playCut").textContent = "❚❚ 暂停"; }
}
$("#play").onclick = () => { if (S.playing) { pause(); if (S.mode === "cut") syncInspectorToCut(); } else play(); };
$("#scrub").oninput = (e) => { if (S.mode === "cut") S.ct = +e.target.value; else S.t = +e.target.value; draw(); };
$("#scrub").onchange = () => { if (S.mode === "cut") syncInspectorToCut(); };
new ResizeObserver(() => draw()).observe($("#views"));
window.addEventListener("keydown", (e) => {
  if (!S.track || e.target.closest("input,textarea,select,button,dialog") || e.target.isContentEditable) return;
  if (e.code === "Space") { e.preventDefault(); $("#play").click(); }
  const step = (d) => { if (S.mode === "cut") S.ct = Math.max(0, Math.min(S.cut.length - 1, S.ct + d)); else S.t = Math.max(0, Math.min(S.track.frames.length - 1, S.t + d)); draw(); };
  if (e.key === "ArrowRight") step(1);
  if (e.key === "ArrowLeft") step(-1);
});

// ---------- layout --------------------------------------------------------------------------------------------------------
function setLayout(l) {
  $("#views").className = "views lay-" + l;
  document.querySelectorAll("#layout button").forEach((b) => b.classList.toggle("on", b.dataset.l === l));
  localStorage.setItem("previsLayout", l);
  S.planTrack = null; draw();
}
document.querySelectorAll("#layout button").forEach((b) => (b.onclick = () => setLayout(b.dataset.l)));
$("#listToggle").onclick = () => { const off = $("#main").classList.toggle("nolist"); localStorage.setItem("previsNoList", off ? "1" : ""); $("#listToggle").classList.toggle("on", !off); draw(); };

// ---------- shot list -------------------------------------------------------------------------------------------------------
const flagsOf = (sh) => (sh.rep?.checks || []).filter(([s]) => s === "✗" || s === "⚠");
const inCut = (sid) => (S.P.timeline?.segments || []).some((s) => s.shot === sid || s.split?.shots.includes(sid));
const thumb = sh => sh?.thumbnail ? `<img alt="" loading="lazy" src="${esc(sh.thumbnail)}">` : '<span class="emptyImage">待出图</span>';
function shotCard(sh) {
  const rep = sh.rep || {}, fl = flagsOf(sh), bad = fl.some(([s]) => s === "✗");
  const el = document.createElement("button");
  el.className = "shot" + (S.shot?.id === sh.id ? " sel" : "");
  el.title = sh.why || sh.id;
  el.innerHTML = `<div class="thumbs">${thumb(sh)}</div>
    <div class="meta"><div class="nm"><span class="dot ${bad ? "bad" : fl.length ? "warn" : ""}"></span><span class="role-${rep.role}">${ROLE_ZH[rep.role] || rep.role || "?"}</span> · ${rep.duration ?? "?"}s${inCut(sh.id) ? " · 剪辑中" : ""}</div>
    <div class="sub2">${esc(sh.id)}${fl.length ? " · " + esc((sh.plain?.[0]?.what || fl[0][1]).slice(0, 24)) : ""}</div></div>`;
  el.onclick = () => { S.mode = "shot"; pause(); hidePlayhead(); selectShot(sh.id); };
  return el;
}
function renderList() {
  const list = $("#shotList"); list.innerHTML = "";
  const f = S.filter;
  const shown = S.P.shots.filter((sh) => f === "all" || (f === "flag" && flagsOf(sh).length) || (f === "cut" && inCut(sh.id)));
  const query = $("#findShot").value.toLowerCase().trim();
  const matches = shown.filter(sh => [sh.id, sh.group, sh.why, ROLE_ZH[sh.rep?.role]].join(" ").toLowerCase().includes(query));
  if (!matches.length) list.innerHTML = '<div class="emptyList">没有符合条件的镜头</div>';
  const order = (sh) => (sh.group?.startsWith("开场") ? -1 : +(sh.group?.match(/第 (\d+) 句/)?.[1] ?? 999));
  matches.sort((a, b) => order(a) - order(b) || (a.rep?.story?.[0] ?? 0) - (b.rep?.story?.[0] ?? 0));
  let beat = null;
  for (const sh of matches) {
    const b = sh.group || (sh.rep?.beat || "").split(":")[0];
    if (b !== beat) { beat = b; const h = document.createElement("div"); h.className = "beat"; h.textContent = b; list.append(h); }
    list.append(shotCard(sh));
  }
}
$("#findShot").oninput = renderList;
document.querySelectorAll(".filters button").forEach((b) => (b.onclick = () => {
  document.querySelectorAll(".filters button").forEach((x) => x.classList.remove("on")); b.classList.add("on"); S.filter = b.dataset.f; renderList();
}));

// ---------- selection, inspector -------------------------------------------------------------------------------------------
async function getTrack(sid) {
  if (!S.tracks[sid]) S.tracks[sid] = await api(`/projects/${S.pid}/out/${sid}/track.json?${Date.now()}`);
  return S.tracks[sid];
}
async function selectShot(sid, atStory = null) {
  const sh = S.P.shots.find((s) => s.id === sid); if (!sh || !sh.rep) return;
  S.shot = sh;
  const track = await getTrack(sid);
  if (S.shot !== sh) return;
  S.track = track;
  if (S.mode === "shot") {
    $("#scrub").max = S.track.frames.length - 1;
    S.t = atStory == null ? (sh.rep.key_frames?.[1] ?? 0) : Math.max(0, S.track.frames.findIndex((f) => f.w >= atStory));
    $("#ticks").innerHTML = (sh.rep.events || []).map((e) => `<span class="k-${e.kind}" title="${e.id} @ ${e.screen_s}s" style="left:${(100 * e.screen_f) / Math.max(1, S.track.frames.length - 1)}%"></span>`).join("");
  }
  renderList(); renderInspector(); draw();
  document.querySelectorAll(".sg").forEach((s, i) => s.classList.toggle("sel", S.mode === "cut" ? i === S.seg : s.dataset.shot === sid));
}
function segOfShot(sid) {  // the cut segment the inspector talks about: the one playing, else the first using this shot
  const segs = S.P.timeline?.segments || [];
  if (S.mode === "cut" && S.seg >= 0 && segs[S.seg]?.shot === sid) return S.seg;
  return segs.findIndex((s) => s.shot === sid);
}
function renderInspector() {
  const sh = S.shot, rep = sh.rep, ins = $("#inspector");
  const cls = { "✗": "bad", "⚠": "warn", "ℹ": "info", "✓": "" };
  const skill = S.skills.find((k) => k.kind === "camera" && k.name === sh.spec.skill);
  const passed = rep.checks.filter(([x]) => x === "✓").length;
  const segs = S.P.timeline?.segments || [], si = segOfShot(sh.id), seg = segs[si];
  const cands = seg ? S.P.shots.filter((x) => x.rep && x.id !== seg.shot && x.rep.story && x.rep.story[0] <= seg.in + 0.5 && x.rep.story[1] >= seg.out - 0.5) : [];
  ins.innerHTML = `<div class="hrow"><h2>${esc(sh.id)}</h2></div>
    <div class="sub">${esc(sh.group || rep.beat)} · <span class="role-${rep.role}">${ROLE_ZH[rep.role] || rep.role}</span> · ${rep.duration}s${sh.spec.generated === false ? " · <b>手改过</b>" : ""}</div>
    <div class="whyline">为什么这么拍：${esc(sh.why || "")}</div>
    <ul class="plain">${(sh.plain || []).map((f) => `<li class="${f.level === "✗" ? "bad" : ""}"><div>${esc(f.what)}</div>${f.fix ? `<div class="fix">${esc(f.fix)}</div>` : ""}</li>`).join("")}</ul>
    <div class="passed">✓ ${passed} 项检查通过</div>
    <div class="ins-h">调这个镜头</div>
    <div class="verbs">${(sh.verbs || ["tight", "loose", "side", "angle"]).map((v) => `<button data-v="${v}">${VERB_ZH[v]}</button>`).join("")}</div>
    <div class="ins-h">${seg ? `剪辑第 ${si + 1} 段换一个镜头` : "换一个镜头"}</div>
    ${!seg ? '<div class="sub">这个镜头现在没用在剪辑里（是备选）。</div>'
      : cands.length ? `<div class="swaprow"><select id="swapSel">${cands.map((x) => `<option value="${esc(x.id)}">${esc(ROLE_ZH[x.rep.role] || x.rep.role)} · ${esc(x.id)}</option>`).join("")}</select><button id="swapGo">换上</button></div>`
      : '<div class="sub">没有别的镜头拍到这一段时间，换不了。</div>'}
    <div id="insMsg" class="sub">${S.lastOps?.shot === sh.id ? esc(S.lastOps.msg) : "点击即应用，自动检查并重渲关键帧。旧版保存在 history/。"}</div>
    <div class="ins-h">整条剪辑</div>
    <div class="wholecut"><div class="btnrow"><button id="btnRecut" title="按现在的镜头重新自动剪一遍（会先存快照，手改过的剪辑也会重排）">重新粗剪</button>
      <button id="btnAnimatic" title="把整条剪辑用 3D 白模渲染成 mp4">导出样片 mp4</button></div>
      ${S.P.animatic ? `<div class="sub">已有样片：<a href="/projects/${S.pid}/out/edit/animatic.mp4" target="_blank">animatic.mp4 ▶</a></div>` : ""}
    </div>
    <details><summary>详情</summary>
      <div class="ins-h">这个镜头的全部检查（原文）</div><ul class="checks">${rep.checks.map(([x, m]) => `<li class="${cls[x] || ""}">${x} ${esc(m)}</li>`).join("")}</ul>
      <div class="ins-h">拍法说明：${esc(sh.spec.skill)} v${skill?.version || "?"}</div><div class="doc">${esc(skill?.doc || "")}</div>
      <div class="ins-h">剪辑报告（原文）</div><pre class="doc">${esc(S.P.edit_report || "（还没有剪辑报告）")}</pre></details>`;
  ins.querySelector(".hrow").append(askBtn({ get: () => ({ pid: S.pid, scope: `shot:${sh.id}`, t: S.mode === "shot" ? S.t : null,
    label: `镜头 ${sh.id}` + (S.mode === "shot" ? `（停在 ${(S.t / S.P.fps).toFixed(2)}s）` : ""), onApplied: () => S.nav.poll() }), label: `镜头 ${sh.id}` }, "AI · 本镜头"));
  const run = async (op, label, shotId = sh.id) => {
    $("#insMsg").textContent = `${label}：正在重算、检查、重渲关键帧…`;
    const r = await post(`/api/p/${S.pid}/ops`, { ops: [op], source: "剪辑页按钮" });
    if (r.error) return ($("#insMsg").textContent = "没执行：" + r.error);
    S.pendingShot = shotId; S.nav.poll();
  };
  ins.querySelectorAll("[data-v]").forEach((b) => (b.onclick = () => run({ op: "shot", shot: sh.id, do: b.dataset.v }, b.textContent)));
  $("#swapGo")?.addEventListener("click", () => { const to = $("#swapSel").value; run({ op: "swap", seg: si + 1, shot: to }, `第 ${si + 1} 段换成 ${to}`, to); });
  $("#btnRecut").onclick = () => { if (confirm("重新粗剪会重排当前时间线，保留历史快照。继续吗？")) run({ op: "recut" }, "重新粗剪"); };
  $("#btnAnimatic").onclick = async e => {
    const button = e.currentTarget;
    button.disabled = true;
    try {
      await job(`/api/p/${S.pid}/edit`, { action: "animatic" });
      $("#insMsg").textContent = "正在渲染样片，完成后可从「导出」下载。";
    } catch (error) { button.disabled = false; toast(error.message, true); }
  };
}

// ---------- the edit: strip + play the whole cut -------------------------------------------------------------------------
function hidePlayhead() { $("#playhead") && ($("#playhead").style.display = "none"); }
async function buildCut() {
  const segs = S.P.timeline?.segments || [];
  await Promise.all([...new Set(segs.flatMap(s => s.split?.shots || [s.shot]))].map(getTrack));
  S.cut = [];
  segs.forEach((s, si) => {
    S.tracks[s.shot].frames.forEach((f, fi) => { if (s.in <= f.w && f.w < s.out) S.cut.push([si, fi]); });
  });
}
function cutStartOf(si) { const i = S.cut.findIndex(([s]) => s === si); return i < 0 ? 0 : i; }
async function enterCut(si = null) {
  if (!S.cut.length) await buildCut();
  if (!S.cut.length) return toast("还没有剪辑，点右边的“重新粗剪”", true);
  S.mode = "cut";
  $("#scrub").max = S.cut.length - 1;
  const segs = S.P.timeline.segments;
  $("#ticks").innerHTML = segs.map((s, i) => `<span class="seg" style="left:${(100 * cutStartOf(i)) / Math.max(1, S.cut.length - 1)}%"></span>`).join("");
  if (si != null) S.ct = cutStartOf(si);
  S.seg = -1; draw();
}
function markSeg(si) {
  document.querySelectorAll(".sg").forEach((s, i) => s.classList.toggle("sel", i === si));
  const seg = S.P.timeline.segments[si];
  const box = $("#segAsk"); box.innerHTML = "";
  box.append(askBtn({ pid: S.pid, scope: `seg:${si + 1}`, label: `剪辑第 ${si + 1} 段 · ${seg.shot}`, onApplied: () => S.nav.poll() }, `AI · 第 ${si + 1} 段这一刀`));
}
function syncInspectorToCut() {
  const [si, fi] = S.cut[S.ct] || [];
  if (si == null) return;
  const sid = S.P.timeline.segments[si].shot;
  S.t = fi;
  if (S.shot?.id !== sid) selectShot(sid); else renderInspector();
}
$("#playCut").onclick = async () => {
  if (S.mode === "cut" && S.playing) { pause(); syncInspectorToCut(); return; }
  if (S.mode !== "cut") await enterCut(S.seg >= 0 ? S.seg : 0);
  play();
};
function renderStrip() {
  const tl = S.P.timeline, strip = $("#strip"); strip.innerHTML = '<div id="playhead"></div>';
  if (!tl?.segments?.length) { $("#editSummary").textContent = "还没有剪辑，点右边的“重新粗剪”"; $("#playCut").disabled = true; return; }
  $("#playCut").disabled = false;
  const total = tl.total_frames / tl.fps;
  $("#editSummary").innerHTML = `${tl.segments.length} 段 · ${total.toFixed(1)}s · 平均 ${(total / tl.segments.length).toFixed(2)}s 一个镜头` +
    (S.P.animatic ? ` · <a href="/projects/${S.pid}/out/edit/animatic.mp4" target="_blank">样片 mp4</a>` : "");
  tl.segments.forEach((s, i) => {
    const sh = S.P.shots.find((x) => x.id === s.shot);
    const el = document.createElement("button");
    el.className = "sg" + (s.flags?.length ? " flag" : "");
    el.dataset.shot = s.shot;
    el.setAttribute("aria-label", `第 ${i + 1} 段 ${s.split ? "分屏" : ""} ${s.shot}`);
    el.style.flex = `${s.screen_frames} 0 0`;
    el.style.borderTopColor = getComputedStyle(document.documentElement).getPropertyValue(`--${s.role}`) || "#999";
    el.title = `第 ${i + 1} 段 · ${s.start_s}s 起 · ${s.shot}（${s.screen_s}s）\n${s.why}`;
    el.innerHTML = `${thumb(sh)}<span class="lbl">${i + 1}${s.split ? " ◫" : ""}</span>`;
    el.onclick = async () => { pause(); await enterCut(i); syncInspectorToCut(); };
    strip.append(el);
  });
  }

// ---------- jobs + project --------------------------------------------------------------------------------------------------
async function job(url, body) { const r = await post(url, body); if (r.error) throw new Error(r.error); S.nav.poll(); }
async function loadProject(keepShot = null) {
  pause();
  S.P = await api(`/api/p/${S.pid}`);
  if (!S.W) { S.W = await api(`/projects/${S.pid}/world_render.json?${Date.now()}`); buildWorld(S.W); }
  S.tracks = {}; S.cut = []; S.planShot = null;
  const flags = S.P.shots.reduce((n, s) => n + (flagsOf(s).some(([x]) => x === "✗") ? 1 : 0), 0);
  const warns = S.P.shots.reduce((n, s) => n + (flagsOf(s).length && !flagsOf(s).some(([x]) => x === "✗") ? 1 : 0), 0);
  $("#summary").innerHTML = `<b>${esc(S.P.title)}</b> · 故事 ${(S.P.frames / S.P.fps).toFixed(1)}s · ${S.P.shots.length} 个镜头 · <span class="f-bad">✗ ${flags}</span> <span class="f-warn">⚠ ${warns}</span>`;
  renderStrip();
  if (!S.P.shots.length) {
    $("#inspector").textContent = "还没有镜头，请先编排故事。";
    return;
  }
  const was = S.mode;
  S.mode = "shot";
  await selectShot(keepShot && S.P.shots.some((s) => s.id === keepShot) ? keepShot : (S.P.timeline?.segments[0]?.shot || S.P.shots[0]?.id));
  if (was === "cut") await enterCut(Math.max(0, S.seg));
}
(async function init() {
  S.nav = await topbar("cut", async (J) => {
    const j = J?.[`执行操作 ${S.pid}`];
    if (j && S.pendingShot) S.lastOps = { shot: S.pendingShot, msg: (j.log || "").split("\n").filter((l) => /^[✓⚠✗]/.test(l)).slice(0, 2).join("；") };
    const keep = S.pendingShot || S.shot?.id;  // after "换上", show the shot that went in, with the result line
    S.pendingShot = null;
    await loadProject(keep);
  });
  S.pid = S.nav.pid;
  S.skills = await api("/api/skills");
  setLayout(localStorage.getItem("previsLayout") || "lr");
  if (localStorage.getItem("previsNoList")) $("#main").classList.add("nolist"); else $("#listToggle").classList.add("on");
  const q = new URLSearchParams(location.search);
  await loadProject(q.get("shot"));
  if (q.get("play") === "cut") {
    await enterCut(0);
    const frame = Number(q.get("frame"));
    if (Number.isInteger(frame) && frame > 0 && frame < S.cut.length) {
      S.ct = frame;
      draw();
      syncInspectorToCut();
    }
  }
})();
