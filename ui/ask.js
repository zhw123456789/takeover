// "AI 助手" drawer: select something, say what you want, hand Claude the context, paste its answer back.
// Same drawer on every page; the scope says what was selected (project | beat:<id> | shot:<id> | seg:<n>).
// No model is called from here yet: step 1 copies request + context for Claude Code / claude.ai, step 2 takes the
// answer's {"ops":[...]} back, previews it in plain words and applies it through the same pipeline as the buttons.
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const CHIPS = {
  project: ["整场节奏太拖", "高潮不够突出", "开头太慢，想直接进入打斗", "整体更紧张一点"],
  beat: ["这一句再狠一点", "这一句放慢，让观众看清", "这一句不要了", "这一句后面加个停顿"],
  shot: ["这一下不够狠", "看不清谁打谁", "太晃了 / 太乱", "想要更有压迫感的角度"],
  seg: ["这一刀太跳了", "这里换个镜头", "这段太长", "这里太快了看不清"],
};
let el = null;

function parseAnswer(txt) {
  const blocks = [...txt.matchAll(/```(?:json)?\s*([\s\S]*?)```/g)].map((m) => m[1]);
  for (const b of [...blocks, txt]) {
    const i = b.indexOf("{"), j = b.lastIndexOf("}");
    if (i < 0 || j < i) continue;
    try { const o = JSON.parse(b.slice(i, j + 1)); if (Array.isArray(o.ops)) return o.ops; } catch (e) { /* try next */ }
  }
  throw new Error("回答里没找到 {\"ops\": [...]}，把 AI 的整段回答原样贴进来就行");
}

export async function askClaude({ pid, scope, label, t = null, onApplied }) {
  el?.remove();
  el = document.createElement("aside");
  el.className = "ask";
  const kind = scope.split(":")[0];
  el.innerHTML = `<div class="ask-h"><b>AI 助手</b><span class="ask-scope">${esc(label)}</span><button class="ask-x" title="关闭">✕</button></div>
    <div class="ask-b">
      <label>你想怎么改？<span class="dim">（说人话就行）</span></label>
      <textarea id="askReq" rows="3" placeholder="例：${esc(CHIPS[kind][0])}"></textarea>
      <div class="chips">${CHIPS[kind].map((c) => `<button class="chip">${esc(c)}</button>`).join("")}</div>
      <div class="ask-step"><span class="n">1</span><div><button class="primary" id="askCopy">复制给 AI</button>
        <div class="dim">会连同选中部分的上下文一起复制。粘到 Claude 或 ChatGPT。</div>
        <details><summary id="askCtxSum">将复制哪些内容</summary><pre id="askCtx">加载中…</pre></details></div></div>
      <div class="ask-step"><span class="n">2</span><div><label>把 AI 的回答贴回来</label>
        <textarea id="askAns" rows="5" placeholder="整段贴进来，里面要有 {&quot;ops&quot;: [...]}"></textarea>
        <button id="askPrev">预览改动</button><div id="askPlan"></div></div></div>
      <div class="dim small">仅在本地预览操作。确认应用后才会改动项目。</div>
    </div>`;
  document.body.append(el);
  const $ = (s) => el.querySelector(s);
  $(".ask-x").onclick = () => el.remove();
  el.querySelectorAll(".chip").forEach((b) => (b.onclick = () => { $("#askReq").value = b.textContent; }));
  const q = new URLSearchParams({ scope });
  if (t != null) q.set("t", t);
  const ctx = await fetch(`/api/p/${pid}/context?${q}`, { cache: "no-store" }).then((r) => r.json());
  if (ctx.error) { $("#askCtx").textContent = ctx.error; return; }
  $("#askCtx").textContent = ctx.md;
  $("#askCtxSum").textContent = `将复制哪些内容（${ctx.md.length} 字${ctx.data.files?.length ? `，${ctx.data.files.length} 张关键帧` : ""}）`;
  $("#askCopy").onclick = async () => {
    const req = $("#askReq").value.trim();
    if (!req) { $("#askReq").focus(); $("#askReq").placeholder = "先写一句你想怎么改"; return; }
    const text = `# 导演的要求\n${req}\n\n${ctx.md}`;
    try { await navigator.clipboard.writeText(text); } catch (e) {
      const ta = document.createElement("textarea"); ta.value = text; document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove();
    }
    $("#askCopy").textContent = "已复制 ✓（再点一次重新复制）";
  };
  let ops = null;
  $("#askPrev").onclick = async () => {
    const plan = $("#askPlan");
    try { ops = parseAnswer($("#askAns").value); } catch (e) { plan.innerHTML = `<div class="issue bad">${esc(e.message)}</div>`; return; }
    const r = await fetch(`/api/p/${pid}/ops`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ops, dry: true }) }).then((x) => x.json());
    if (r.error) { plan.innerHTML = `<div class="issue bad">这个回答不能执行：${esc(r.error)}<div class="fix">把这句错误贴回给 AI，让它改</div></div>`; return; }
    plan.innerHTML = `<ol class="plan">${r.plan.map((p) => `<li>${esc(p)}</li>`).join("")}</ol>
      <div class="dim">应用前会存快照（projects/${esc(pid)}/history/），之后自动跑检查、重渲受影响的关键帧。</div><button class="primary" id="askGo">应用这 ${r.plan.length} 步</button>`;
    $("#askGo").onclick = async () => {
      const g = await fetch(`/api/p/${pid}/ops`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ops, source: "Claude（粘贴）" }) }).then((x) => x.json());
      if (g.error) { plan.innerHTML += `<div class="issue bad">${esc(g.error)}</div>`; return; }
      plan.innerHTML = `<div class="passed">已开始执行，完成后页面会自动刷新。</div>`;
      onApplied && onApplied();
    };
  };
}

// a small "AI 助手" button; returns the element
export function askBtn(opts, text = "AI 助手") {
  const b = document.createElement("button");
  b.className = "askbtn";
  b.textContent = "✦ " + text;
  b.title = `选中：${opts.label || "当前"}`;
  b.onclick = (e) => { e.preventDefault(); e.stopPropagation(); askClaude(typeof opts.get === "function" ? opts.get() : opts); };
  return b;
}
