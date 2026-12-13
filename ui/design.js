// ① Design: one line in, everything out at once — the 故事 (plain sentences), what the place must offer, the user's
// own words about time / weather / light, and the storyboard the system planned. Tweaks are deliberately few:
// change / delete / add a sentence, or regenerate the whole thing. Everything else is the system's job.
import { $, api, esc, post, toast, topbar } from "/ui/nav.js";
import { askBtn } from "/ui/ask.js";

const EXAMPLES = {
  inn: ["灯灭的客栈里，刺客偷袭，主角接了五招，踢翻桌子，最后一剑反杀，闪电照亮那一击，高潮慢放", "主角和刺客过三招，主角一剑击倒对手"],
  city: ["深夜城市飙车：逃车一路狂奔，卡车从左边横穿差点撞上，拐两个弯，逆行超车甩开警车", "逃车拐三个弯，公交车从右边横穿，擦身而过"],
};
const ROLE = { intent: "先看到要干什么", action: "动作", reaction: "反应", anchor: "全景", orientation: "开场" };
const S = { pid: null, D: null, nav: null };
const status = (h) => ($("#status").innerHTML = h);

async function send(ops, msg) {
  try {
    await post(`/api/p/${S.pid}/beats`, { ops });
    status(`${esc(msg)}，正在重算后面的搭建和镜头…`);
    S.nav.poll();
    await load();
  } catch (e) { toast(e.message, true, 7000); render(); }
}

function storyItem(c, i) {
  const li = document.createElement("li");
  const t = S.D.times?.[i];
  li.innerHTML = `<span class="n">第 ${i + 1} 句</span>
    <div class="text" ${c.locked ? "" : 'contenteditable="plaintext-only"'} spellcheck="false">${esc(c.text)}</div>
    <span class="t">${t != null ? t.toFixed(1) + "s" : ""}</span>
    <span class="acts">${c.locked ? '<button data-a="unlock" title="这一句以前被锁住了，点一下解锁才能改">🔒 解锁</button>' : '<button data-a="rm" title="删掉这一句">✕</button>'}</span>`;
  const ab = askBtn({ pid: S.pid, scope: `beat:${c.id}`, label: `第 ${i + 1} 句「${c.text}」`, onApplied: () => S.nav.poll() }, "问");
  ab.classList.add("mini"); li.querySelector(".acts").prepend(ab);
  const tx = li.querySelector(".text");
  tx.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); tx.blur(); } if (e.key === "Escape") { tx.textContent = c.text; tx.blur(); } };
  tx.onblur = () => { const v = tx.textContent.trim(); if (v && v !== c.text) send([{ op: "text", id: c.id, text: v }], `第 ${i + 1} 句改成「${v}」`); };
  li.querySelector('[data-a="rm"]')?.addEventListener("click", () => send([{ op: "remove", id: c.id }], `删掉第 ${i + 1} 句`));
  li.querySelector('[data-a="unlock"]')?.addEventListener("click", () => send([{ op: "lock", id: c.id, value: false }], `第 ${i + 1} 句解锁了`));
  return li;
}

function render() {
  const D = S.D;
  $("#title").textContent = `${D.title}`;
  const ol = $("#story"); ol.innerHTML = "";
  D.cards.forEach((c, i) => ol.append(storyItem(c, i)));
  $("#storySub").textContent = `${D.cards.length} 句 · ${D.skill === "figures" ? "打斗" : "追车"}`;
  // scene design
  $("#estab").style.backgroundImage = D.establishing ? `url("${D.establishing}")` : "none";
  $("#sname").textContent = D.scene_name || "";
  $("#stmpl").textContent = `用的模板：${D.template_zh}`;
  $("#needs").innerHTML = D.needs.map((n) => `<li>${esc(n)}</li>`).join("") || '<li class="dim">这几句里没有对场地的特别要求</li>';
  $("#look").innerHTML = D.look.length ? `<div class="quotes">${D.look.map((l) => `<span>「${esc(l)}」</span>`).join("")}</div>`
    : `<div class="sub">原话里没写时间、天气、光线；先用模板自带的：<b>${esc(D.scene_name)}</b></div>`;
  // storyboard
  $("#boardSub").textContent = `${D.panels.length} 格 · 约 ${D.total_s ?? "?"} 秒`;
  $("#board").innerHTML = D.panels.map((p, i) => `<a class="dp" href="/cut?p=${S.pid}&shot=${encodeURIComponent(p.shot)}">
      <div class="img">${p.has_img ? `<img loading="lazy" src="${p.img}">` : '<div class="no">还没出图</div>'}<span class="k">${i + 1}</span><span class="ph">白模</span></div>
      <div class="caption"><b>${p.beat != null ? `第 ${p.beat + 1} 句` : "过渡"}</b> · ${esc(ROLE[p.role] || p.role)}<div>${esc(p.why_shot)}</div></div></a>`).join("")
    || '<div class="sub">还没有分镜：生成完成后会自动出现。</div>';
  for (const a of ["#goTop", "#goBottom"]) $(a).href = `/build?p=${S.pid}`;
  if (D.idea && !$("#idea").value) $("#idea").value = D.idea;
  // The custom roadside choreography has no editable template.
  const custom = D.skill === "roadside";
  $("#btnRedo").hidden = $("#addLine").hidden = custom;
  document.querySelectorAll(".story .acts button:not(.askbtn)").forEach(b => b.hidden = custom);
  if (custom) {
    $("#addLine + .help").textContent = "该示例采用手写走位。可新建模板项目，或进入剪辑台调整机位。";
    $("#story").querySelectorAll(".text").forEach(el => el.contentEditable = "false");
  }
  $("#where").value = D.skill === "figures" ? "inn" : "city";
  examples();
  if (!D.running && D.report) {
    const r = D.report, n = (r.shots_changed?.length || 0) + (r.shots_new?.length || 0);
    status(r.ok ? `上一次重算（${esc(r.at)}，${r.seconds}s）：${n} 个镜头重算，${r.shots_same?.length || 0} 个没变。` : `<span style="color:var(--bad)">上一次重算没通过：${esc(r.error)}</span>`);
  }
}

function examples() {
  $("#examples").innerHTML = EXAMPLES[$("#where").value].map((x) => `<button class="chip">${esc(x)}</button>`).join("");
  $("#examples").querySelectorAll(".chip").forEach((b) => (b.onclick = () => ($("#idea").value = b.textContent)));
}

async function load() {
  const D = await api(`/api/p/${S.pid}/design`);
  if (D.error) { status(`<span style="color:var(--bad)">${esc(D.error)}</span>`); return; }
  S.D = D; render();
}

(async function init() {
  $("#where").onchange = examples;
  if (new URLSearchParams(location.search).has("new")) {
    document.body.insertAdjacentHTML("afterbegin", '<header class="topbar"><a class="brand" href="/"><i></i>TAKE//OVER</a><span class="spacer"></span><a href="/">返回项目库</a></header>');
    $("#where").value = "city";
    examples();
    $("#idea").value = "";
    $("#idea").focus();
    $("#title").textContent = "新建项目";
    for (const selector of ["#btnRedo",".gobuild",".dgrid",".dboard",".dfoot",".wrap > h2",".wrap > .note"]) {
      document.querySelectorAll(selector).forEach(el => el.hidden = true);
    }
    status("选择场景并写下故事，生成后会自动打开新项目。");
  } else {
    S.nav = await topbar("design", () => load());
    S.pid = S.nav.pid;
    await load();
  }
  $("#addLine").onclick = () => {
    const li = document.createElement("li");
    li.innerHTML = `<span class="n">新的一句</span><div class="text" contenteditable="plaintext-only"></div><span class="t"></span><span class="acts"></span>`;
    $("#story").append(li);
    const tx = li.querySelector(".text"); tx.focus();
    tx.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); tx.blur(); } };
    tx.onblur = () => { const v = tx.textContent.trim(); if (v) send([{ op: "insert", id: S.D.cards.at(-1).id, text: v }], `加了一句「${v}」`); else li.remove(); };
  };
  $("#btnNew").onclick = async () => {
    const text = $("#idea").value.trim(); if (!text) return toast("先写一句话", true);
    const where = $("#where").value;
    const d = new Date(), pad = (n) => String(n).padStart(2, "0");
    const name = `${where === "inn" ? "fight" : "chase"}_${pad(d.getMonth() + 1)}${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`;
    try {
      $("#btnNew").disabled = true;
      await post("/api/new", { name, where, text });
      status(`正在生成 <b>${name}</b> 的分镜，渲染完成后将自动打开。`);
      S.nav?.poll();
      const wait = setInterval(async () => {
        let jobs;
        try { jobs = await api("/api/jobs"); }
        catch { status("暂时无法连接工作台，正在重试…"); return; }
        const job = jobs["重算 " + name];
        if (!job || job.state === "running") return;
        clearInterval(wait);
        if (job.state === "done") location.search = "?p=" + name;
        else {
          $("#btnNew").disabled = false;
          status("项目生成未完成。请查看本地运行日志并检查渲染环境。");
        }
      }, 1500);
    } catch (e) { $("#btnNew").disabled = false; toast(e.message, true, 8000); }
  };
  $("#btnRedo").onclick = async () => {
    const text = $("#idea").value.trim(); if (!text) return toast("先写一句话", true);
    if (!confirm("将按新描述重新生成当前项目。要保留原版，请改用新建项目。继续吗？")) return;
    try { await post(`/api/p/${S.pid}/idea`, { text }); status("按这句话重新生成了 故事，正在重算后面的搭建和镜头…"); S.nav.poll(); await load(); }
    catch (e) { toast(e.message, true, 8000); }
  };
})();
