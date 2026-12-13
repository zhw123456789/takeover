import { askBtn } from "/ui/ask.js";
export const STEPS = [["design", "/design", "编排"], ["build", "/build", "调度"], ["cut", "/cut", "剪辑"]];
export const $ = (s, el = document) => el.querySelector(s);
export async function api(p) {
  const response = await fetch(p, {cache: "no-store"});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || response.statusText);
  return data;
}
window.addEventListener("unhandledrejection", e => toast(e.reason?.message || "操作失败，请刷新页面重试", true));
export async function post(p, b) {
  const r = await fetch(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });
  const j = await r.json();
  if (!r.ok || j.error) throw new Error(j.error || r.statusText);
  return j;
}
export function toast(msg, err = false, ms = 4200) {
  const t = document.createElement("div");
  t.className = "toast" + (err ? " err" : "");
  t.textContent = msg;
  document.body.append(t);
  setTimeout(() => t.remove(), ms);
}
export const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

export async function topbar(active, onJobsDone) {
  const P = await api("/api/projects");
  const want = new URLSearchParams(location.search).get("p") || localStorage.getItem("pid") || P[0]?.id;
  const pid = P.some((p) => p.id === want) ? want : P[0]?.id;
  if (!pid) {
    location.replace("/design?new=1");
    throw new Error("请先新建项目");
  }
  localStorage.setItem("pid", pid);
  const bar = document.createElement("div");
  bar.className = "topbar";
  const step = ([k, href, label], i) => `<a ${active === k ? 'class="on" aria-current="page"' : ""} href="${href}?p=${pid}"><small>0${i+1}</small> ${label}</a>`;
  bar.innerHTML = `<a href="/" class="brand" title="返回项目库"><i></i>TAKE//OVER</a>
    <select id="proj" aria-label="切换项目">${P.map((p) => `<option value="${p.id}" ${p.id === pid ? "selected" : ""}>${esc(p.title)}</option>`).join("")}</select>
    <nav class="steps">${STEPS.map(step).join("")}</nav>
    <span class="spacer"></span><span class="jobline" id="jobline" role="status"></span>
    <button id="delivery" class="primary">导出 ↗</button>`;
  document.body.prepend(bar);
  $("#delivery").onclick = () => delivery(pid);
  $("#delivery").before(askBtn({ pid, scope: "project", label: "整场", onApplied: () => poll() }, "AI 助手"));
  $("#proj").onchange = (e) => { localStorage.setItem("pid", e.target.value); location.search = "?p=" + e.target.value; };
  const pending = new Set();
  async function poll() {
    const J = await api("/api/jobs");
    const run = Object.entries(J).filter(([, j]) => j.state === "running").map(([k]) => k);
    $("#jobline").textContent = run.length ? `正在：${run.join("，")}…` : "";
    run.forEach(name => pending.add(name));
    if (run.length) return setTimeout(poll, 1500);
    if (!pending.size) return;
    for (const name of pending) {
      if (J[name]?.state === "failed") toast(name + " 失败，请检查 Blender、Swift 和任务日志。", true, 9000);
    }
    pending.clear();
    onJobsDone?.(J);
  }
  poll();
  return { pid, projects: P, poll };
}

async function delivery(pid) {
  const project = await api("/api/p/" + pid);
  const tl = project.timeline;
  const d = document.createElement("dialog");
  d.className = "delivery";
  const media = [
    project.animatic && ["工作台样片 · 已保存", "edit/animatic.mp4"],
    project.sample && ["导演版白模 · 已保存", "styles/sample_recut.mp4"]
  ].filter(Boolean);
  d.innerHTML = `<form method="dialog"><button aria-label="关闭">✕</button></form>
    <h2>${esc(project.title)} · 导出</h2>
    ${media.length ? `<video controls preload="metadata" playsinline src="/projects/${pid}/out/${media[0][1]}"></video>
      <p>${media.map(([title, file]) => `<a href="/projects/${pid}/out/${file}" download>↓ ${title} MP4</a>`).join("　")}</p>
      <p>上方为已渲染文件。修改剪辑后需重新渲染，才能更新画面。</p>` :
      `<p>暂无已渲染文件。请到 <a href="/cut?p=${pid}">剪辑台</a>，在右侧选择「导出样片 mp4」。</p>`}
    <h3>当前镜头表</h3>
    <textarea readonly rows="5" aria-label="镜头表"></textarea>
    <button class="primary" id="copyList">复制镜头表</button>
    <p>仅导出本地素材。可将白模带到视频生成工具中重绘。</p>`;
  document.body.append(d);
  d.onclose = () => { $("video", d)?.pause(); d.remove(); };
  const field = $("textarea", d);
  field.value = (tl?.segments || []).map((s,i) =>
    `${i+1}. ${s.start_s}s – ${(+s.start_s + +s.screen_s).toFixed(2)}s  ${s.split ? "分屏 " + s.split.shots.join(" + ") : s.shot}  ${s.focal ? s.focal + "mm" : ""}`).join("\n");
  field.placeholder = "还没有剪辑";
  $("#copyList", d).disabled = !field.value;
  $("#copyList", d).onclick = async e => {
    try { await navigator.clipboard.writeText(field.value); e.target.textContent = "已复制 ✓"; }
    catch { field.select(); e.target.textContent = "已选中，请手动复制"; }
  };
  d.showModal();
}
