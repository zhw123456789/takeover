import { $, api, esc, toast } from "./nav.js";

// One video clock keeps both halves frame-locked, including after a seek.
// Each 960 × 540 plate follows a 60 px caption in the saved comparison.
function showcase(project) {
  const v = $("video"), ctx = $("canvas").getContext("2d");
  const wipe = $("#wipe"), seek = $("#seek"), toggle = $("#toggle");
  const stamp = t => "00:" + t.toFixed(2).padStart(5, "0");
  $("#showcase").hidden = false;
  $("#showcase h1").textContent = project.title;
  $("#stats").textContent = "白模与成片对照  /  已保存的示例";
  function draw() {
    const fraction = Number(wipe.value) / 100;
    $("#screen").style.setProperty("--x", wipe.value + "%");
    if (v.readyState < 2) return;
    const x = Math.round(960 * fraction);
    ctx.drawImage(v, 0, 660, 960, 540, 0, 0, 960, 540);
    if (x) ctx.drawImage(v, 0, 60, x, 540, 0, 0, x, 540);
    seek.value = v.currentTime;
    $("#time").value = stamp(v.currentTime);
  }
  function jump(t) {
    if (v.readyState < 1) return;
    v.pause();
    v.currentTime = t;
  }
  v.onloadedmetadata = () => {
    $("#duration").value = stamp(v.duration);
    seek.max = v.duration;
    jump(11.35);
  };
  v.onloadeddata = () => { toggle.disabled = seek.disabled = false; draw(); };
  v.onseeked = draw;
  v.onerror = () => { $("#showcase").hidden = true; toast("无法播放示例，请从项目卡片进入工作台", true); };
  let raf;
  function tick() { draw(); if (!v.paused) raf = requestAnimationFrame(tick); }
  v.onplay = () => { toggle.textContent = "Ⅱ"; toggle.setAttribute("aria-label", "暂停对比"); tick(); };
  v.onpause = () => { cancelAnimationFrame(raf); toggle.textContent = "▶"; toggle.setAttribute("aria-label", "播放对比"); draw(); };
  let first = true;
  toggle.onclick = async () => {
    if (!v.paused) return v.pause();
    if (first || v.ended) v.currentTime = 0;
    first = false;
    try { await v.play(); } catch { toast("播放失败，请重试", true); }
  };
  wipe.oninput = draw;
  seek.oninput = () => { first = false; jump(+seek.value); };
  for (const b of document.querySelectorAll("[data-t]")) b.onclick = () => { first = false; jump(+b.dataset.t); };
  $("#full").hidden = !document.fullscreenEnabled;
  $("#full").onclick = () => document.fullscreenElement ? document.exitFullscreen() : $(".monitor").requestFullscreen();
  v.src = "/demo/chase.mp4";
}
try {
  const projects = await api("/api/projects");
  const demo = projects.find(p => p.demo);
  $("#count").textContent = projects.length;
  $("#new").href = "/design?new=1";
  $("#new").hidden = false;
  $("#projects").innerHTML = projects.map((p, i) => `
    <article>
      <a href="/cut?p=${p.id}" class="poster" aria-label="剪辑 ${esc(p.title)}">
        ${p.poster ? `<img alt="" src="${esc(p.poster)}">` : "待渲染"}
        <span>${p.seconds.toFixed(1)} s</span>
      </a>
      <div class="cardBody">
        <h3><em>0${i+1}</em> ${esc(p.title)}</h3>
        <div>${p.cuts} 段剪辑 · ${p.fps} fps${p.splits ? " · " + p.splits + " 段分屏" : ""}</div>
        <nav>${[["design","编排"],["build","调度"],["cut","剪辑 ↗"]].map(([path,title]) => `<a href="/${path}?p=${p.id}">${title}</a>`).join("")}</nav>
      </div>
    </article>`).join("") || "还没有本地项目。点击右上角「新建项目」开始编排。";
  if (demo) showcase(demo);
  else if (projects.some(p => p.id === "chase")) $("#intro").hidden = false;
} catch (error) { $("#projects").textContent = "项目读取失败 · " + error.message; }
