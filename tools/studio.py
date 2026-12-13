"""Director studio: a local web UI over the projects (python3 tools/studio.py [port], default 8777).
Read-only views of worlds, shots, checks, renders and the edit; the only writes are review marks (review.json),
edited shot specs (marked hand-edited, then recompiled), render/edit jobs. Everything it does is logged to verify/."""
import json
import re
import subprocess
import sys
import threading
import time
import traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import importlib.util  # noqa: E402

from core import beats as BT  # noqa: E402
from core import plain  # noqa: E402
from core import context as CTX  # noqa: E402
from core import ops as OPS  # noqa: E402
from core.compile import compile_shot  # noqa: E402
from core.world import World  # noqa: E402
from verify.log import record  # noqa: E402

JOBS = {}
_spec = importlib.util.spec_from_file_location("tools_beats", ROOT / "tools/beats.py")
TB = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(TB)
LOCK = threading.Lock()
_MT = {}


def hot_reload():
    """Pick up edits to the beats / plain-language modules without restarting the server."""
    global TB
    import importlib
    for path, mod in ((ROOT / "core/beats.py", BT), (ROOT / "core/plain.py", plain), (ROOT / "core/ops.py", OPS), (ROOT / "core/context.py", CTX)):
        m = path.stat().st_mtime
        if _MT.setdefault(str(path), m) != m:
            importlib.reload(mod)
            _SET_CACHE.clear()
            _MT[str(path)] = m
    m = (ROOT / "tools/beats.py").stat().st_mtime
    if _MT.setdefault("tb", m) != m:
        sp = importlib.util.spec_from_file_location("tools_beats", ROOT / "tools/beats.py")
        TB = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(TB)
        _SET_CACHE.clear()
        _MT["tb"] = m


def run_apply(pid, changed=None, render=True):
    name = f"重算 {pid}"
    JOBS[name] = {"state": "running", "started": time.time(), "cmd": "beats apply"}

    def go():
        with LOCK:
            try:
                rep = TB.apply(ROOT / "projects" / pid, render, changed)
                JOBS[name].update(state="done" if rep.get("ok") else "failed", log=json.dumps(rep, ensure_ascii=False)[-3000:], ended=time.time())
            except Exception as e:  # noqa: BLE001
                JOBS[name].update(state="failed", log=traceback.format_exc()[-3000:], error=str(e), ended=time.time())
    threading.Thread(target=go, daemon=True).start()


def context_view(pid, scope, frame=None):
    P = project(pid)
    P["_pdir"] = ROOT / "projects" / pid
    return CTX.pack(pid, scope, P, board_view(pid), beats_view(pid), frame)


def ops_check(pid, ops):
    """Validate an ops list (from the buttons or pasted back from Claude) and say in plain words what it will do."""
    pdir = ROOT / "projects" / pid
    doc = TB.derive(pdir)
    P = project(pid)
    segs = len((P["timeline"] or {}).get("segments", []))
    cards = {c["id"]: (i + 1, c["text"]) for i, c in enumerate(doc["cards"])}
    OPS.validate(ops, cards, {s["id"] for s in P["shots"]}, segs)
    locked = [o["id"] for o in ops if o.get("op") in OPS.BEAT_OPS and o.get("id") and next((c for c in doc["cards"] if c["id"] == o["id"]), {}).get("locked")]
    if locked:
        raise ValueError(f"这些节拍锁住了，不能改：{'、'.join(locked)}")
    return [OPS.describe(o, cards) for o in ops]


def run_ops(pid, ops, source="导演台"):
    """Beats first (full recompute), then shot verbs, then the cut; snapshot before, edit check + key frames after."""
    name = f"执行操作 {pid}"
    JOBS[name] = {"state": "running", "started": time.time(), "cmd": f"ops ×{len(ops)} ({source})"}
    pdir = ROOT / "projects" / pid

    def go():
        with LOCK:
            rows, touched = [], set()
            try:
                snap = TB.snapshot(pdir)
                for f in (pdir / "shots").glob("*.json"):
                    (snap / "shots").mkdir(exist_ok=True)
                    (snap / "shots" / f.name).write_bytes(f.read_bytes())
                beat = [o for o in ops if o["op"] in OPS.BEAT_OPS]
                if beat:
                    _, changed = TB.edit_cards(pdir, beat)
                    rep = TB.apply(pdir, True, changed)
                    rows.append(("✓" if rep.get("ok") else "✗", f"节拍 ×{len(beat)} → 重算（变了 {len(rep.get('shots_changed', [])) + len(rep.get('shots_new', []))} 个镜头）"))
                    if not rep.get("ok"):
                        raise RuntimeError(json.dumps(rep, ensure_ascii=False)[-800:])
                for o in [o for o in ops if o["op"] == "shot"]:
                    f = pdir / "shots" / f"{o['shot']}.json"
                    spec = json.loads(f.read_text())
                    rp = pdir / "out" / o["shot"] / "report.json"
                    rep = json.loads(rp.read_text()) if rp.exists() else {}
                    tf = pdir / "out" / o["shot"] / "track.json"
                    path = lambda: [fr["cam"] + fr["look"] + [fr["focal"]] for fr in json.loads(tf.read_text())["frames"]] if tf.exists() else None  # noqa: E731
                    before, cur = path(), {**spec, "id": o["shot"]}
                    # 换个角度 cycles until the camera really moves (the preferred angle may be blocked in a tight set)
                    for _ in range(3 if o["do"] == "angle" else 1):
                        cur = OPS.shot_verb(cur, rep, o["do"], o.get("factor"))
                        new = {k: v for k, v in cur.items() if k != "id" or "id" in spec}
                        f.write_text(json.dumps(new, ensure_ascii=False, indent=1))
                        r, _ = compile_shot(f)
                        if path() != before:
                            break
                    bad = [m for x, m in r.get("checks", []) if x == "✗"]
                    same = before is not None and before == path() and o["do"] != "slowmo"
                    if same:  # nothing changed: put the spec back so the shot isn't marked hand-edited for nothing
                        f.write_text(json.dumps(spec, ensure_ascii=False, indent=1))
                        compile_shot(f)
                    why = "：其他角度都被挡住或会越轴，保留原机位" if o["do"] == "angle" else "：这个拍法在这里已经到头了，保留原样"
                    rows.append(("✗" if bad else "⚠" if same else "✓", f"镜头 {o['shot']} {OPS.VERBS[o['do']]}" + (f"：{bad[0]}" if bad else why if same else "")))
                    touched.add(o["shot"])
                ef = pdir / "edit.json"
                for o in [o for o in ops if o["op"] in ("swap", "pace", "recut")]:
                    ed = json.loads(ef.read_text())
                    if o["op"] == "swap":
                        sg = ed["segments"][o["seg"] - 1]
                        rp = json.loads((pdir / "out" / o["shot"] / "report.json").read_text())
                        a, b = rp["story"]
                        if not (a <= sg["in"] + 0.5 and b >= sg["out"] - 0.5):
                            raise ValueError(f"镜头 {o['shot']} 只拍到故事帧 {a}–{b}，盖不住第 {o['seg']} 段（{sg['in']}–{sg['out']}）")
                        old = sg["shot"]
                        sg.update(shot=o["shot"], why=f"swapped from {old} by the director")
                        ed["generated"] = False
                        ef.write_text(json.dumps(ed, ensure_ascii=False, indent=1))
                        rows.append(("✓", f"第 {o['seg']} 段 {old} → {o['shot']}"))
                    else:
                        if o["op"] == "pace":
                            ed.update(target_asl=o["asl"], pace_set=True)
                        else:
                            ed["generated"] = True
                        ef.write_text(json.dumps(ed, ensure_ascii=False, indent=1))
                        code, log = TB.run(["tools/edit.py", str(pdir.relative_to(ROOT)), "cut", "--force"])
                        rows.append(("✓" if code == 0 else "✗", f"重新粗剪（{OPS.describe(o)}）"))
                code, log = TB.run(["tools/edit.py", str(pdir.relative_to(ROOT)), "check"])
                er = (pdir / "edit_report.md").read_text() if (pdir / "edit_report.md").exists() else ""
                nb, nw = sum(ln.startswith("✗") for ln in er.splitlines()), sum(ln.startswith("⚠") for ln in er.splitlines())
                rows.append(("✗" if code or nb else "✓", f"剪辑检查：✗ {nb} · ⚠ {nw}"))
                if touched:
                    code, log = TB.run(["tools/render.py", str(pdir.relative_to(ROOT)), "keys"] + sorted(touched))
                    rows.append(("✓" if code == 0 else "✗", f"关键帧重渲 {len(touched)} 个镜头"))
                record(f"ops {pid} ({source})", inputs=[pdir / "edit.json"], outputs=[pdir / "edit_timeline.json"], checks=rows + [("ℹ", json.dumps(ops, ensure_ascii=False)[:600]), ("ℹ", f"快照 {snap.relative_to(ROOT)}")])
                JOBS[name].update(state="failed" if any(x == "✗" for x, _ in rows) else "done", log="\n".join(f"{x} {m}" for x, m in rows), ended=time.time())
            except Exception as e:  # noqa: BLE001
                record(f"ops {pid} ({source})", checks=rows + [("✗", str(e)[:400])])
                JOBS[name].update(state="failed", log="\n".join(f"{x} {m}" for x, m in rows) + "\n" + traceback.format_exc()[-1500:], error=str(e), ended=time.time())
    threading.Thread(target=go, daemon=True).start()


def beats_view(pid):
    pdir = ROOT / "projects" / pid
    doc = TB.derive(pdir)
    story, scene = TB.load(pdir)
    rep = json.loads((pdir / "beats_report.json").read_text()) if (pdir / "beats_report.json").exists() else None
    times = None
    if (pdir / "world.json").exists():
        w = json.loads((pdir / "world.json").read_text())
        try:
            times = [None if f is None else round(f / w["fps"], 2) for f in BT.beat_times(story, w, doc["cards"], scene)]
        except Exception:  # noqa: BLE001
            times = None
    return {"doc": doc, "report": rep, "skill": story["skill"], "names": BT.names_of(story), "times": times, "idea": doc.get("idea") or story.get("idea"),
            "help": BT.FIGHT_HELP if story["skill"] == "figures" else BT.CHASE_HELP,
            "running": any(k == f"重算 {pid}" and j["state"] == "running" for k, j in JOBS.items())}


def board_view(pid):
    """Storyboard: one panel per segment of the cut, grouped under the beat it belongs to, with plain-language whys."""
    pdir = ROOT / "projects" / pid
    P = project(pid)
    story, scene = TB.load(pdir)
    names = BT.names_of(story)
    doc = TB.derive(pdir)
    w = json.loads((pdir / "world.json").read_text())
    fps = w["fps"]
    bt = BT.beat_times(story, w, doc["cards"], scene)
    shots = {s["id"]: s for s in P["shots"]}
    tl = P["timeline"] or {"segments": []}
    panels = []
    for sg in tl["segments"]:
        sh = shots.get(sg["shot"])
        if not sh or not sh["rep"]:
            continue
        a, b = sg["in"], sg["out"]
        best = min(((0 if a <= f <= b else min(abs(f - a), abs(f - b)), i) for i, f in enumerate(bt) if f is not None), default=(0, None))[1]
        rep = sh["rep"]
        kf = rep.get("key_frames") or [0]
        # the key frame inside this segment's story span, else the middle one
        tr = json.loads((pdir / "out" / sg["shot"] / "track.json").read_text())["frames"]
        inside = [t for t in kf if a - 0.5 <= tr[min(t, len(tr) - 1)]["w"] <= b + 0.5]
        key = inside[len(inside) // 2] if inside else kf[len(kf) // 2]
        img = thumbnail(pid, sg["shot"], key)
        panels.append({"shot": sg["shot"], "beat": best, "start_s": sg.get("start_s"), "screen_s": sg.get("screen_s"), "role": rep.get("role"),
                       "img": img, "has_img": bool(img),
                       "why_shot": plain.why_shot({**sh["spec"], "id": sg["shot"]}, rep, names), "why_cut": plain.why_cut(sg.get("why", ""), sg["shot"]),
                       "flags": [plain.check(x, m, names) for x, m in rep.get("checks", []) if x in ("✗", "⚠")] + [plain.check("⚠", f) for f in sg.get("flags", [])],
                       "slow": any(t.get("skill") == "slow_mo" for t in sh["spec"].get("time", []))})
    edit_checks = [plain.check(ln[0], ln[2:].strip(), names) for ln in P["edit_report"].splitlines() if ln[:1] in ("✗", "⚠")]
    return {"title": P["title"], "cards": doc["cards"], "times": [None if f is None else round(f / fps, 2) for f in bt], "panels": panels,
            "edit_checks": edit_checks, "total_s": round(tl.get("total_frames", 0) / fps, 1) if tl.get("total_frames") else None,
            "animatic": P["animatic"]}


ANCHOR_ZH = {"door": "大门", "counter": "柜台", "stair_top": "二楼楼梯口", "kitchen": "后厨门口"}
_SET_CACHE = {}


def set_view(pid):
    """布景 page (read-only): the set as it is now (objects, what's usable in it, roads), where everyone/every car goes
    over the whole scene (sampled from the baked world), and the key moment of each beat. Nothing here is invented:
    it is read from world.json + the beat cards, the same data the previs page plays."""
    pdir = ROOT / "projects" / pid
    wf = pdir / "world.json"
    key = (pid, wf.stat().st_mtime, (pdir / "beats.json").stat().st_mtime if (pdir / "beats.json").exists() else 0)
    cached = _SET_CACHE.get(key)
    if cached is not None:
        return cached
    story, scene = TB.load(pdir)
    w = json.loads(wf.read_text())
    W = World(w)
    names = {"innkeeper": "掌柜", **BT.names_of(story)}
    fps, frames = w["fps"], w["frames"]
    st0 = W.state_at(0.0)
    rw = W.render_world()
    dyn = [{"id": oid, **{k: rw["parts"][oid][k] for k in ("kind", "size", "color")}, "m": st0["parts"][oid]} for oid in W.dynamic if oid in rw["parts"] and not (rw["parts"][oid].get("glow") or {}).get("beam")]
    subjects = list(w.get("figures", {})) + list(w.get("vehicles", {}))
    step = max(1, frames // 240)
    fs = list(range(0, frames, step)) + [frames - 1]
    paths = {s: [] for s in subjects}
    for f in fs:
        st = W.state_at(float(f))
        for s in subjects:
            m = st["parts"].get(f"{s}.pelvis") or st["parts"].get(f"{s}.body")
            if m:
                paths[s].append([f, round(m[9], 3), round(m[11], 3)])
    who = []
    for s in subjects:
        src = w.get("figures", {}).get(s) or w.get("vehicles", {}).get(s) or {}
        p = paths[s]
        span = max((abs(a[1] - p[0][1]) + abs(a[2] - p[0][2]) for a in p), default=0) if p else 0
        who.append({"id": s, "name": names.get(s, s), "kind": "车" if s in w.get("vehicles", {}) else "人", "color": src.get("color", "#999"),
                    "start": p[0][1:] if p else None, "moves": span > 0.3, "path": p})
    usable = []
    if w.get("interior"):
        (x0, y0, z0), (x1, y1, z1) = w["interior"]
        usable.append(f"室内 {x1 - x0:.0f} × {z1 - z0:.0f} 米，层高 {y1 - y0:.1f} 米")
    groups = w.get("groups", {})
    tables = [g for g in groups if g.startswith("TableSet")]
    if tables:
        usable.append(f"{len(tables)} 张桌子（每张配两条长凳和一支蜡烛，可以被踢翻）")
    other = [g for g in groups if not g.startswith("TableSet")]
    if other:
        usable.append("成组的物件：" + "、".join(other))
    anchors = [{"id": a, "name": ANCHOR_ZH.get(a, a), "pos": p} for a, p in (w.get("anchors") or {}).items()]
    if anchors:
        usable.append("标好的位置：" + "、".join(a["name"] for a in anchors))
    ch = list(w.get("channels", {}))
    can = []
    if any(c.startswith("door") for c in ch):
        can.append("大门能开关")
    if "flash" in ch:
        can.append("能打闪电")
    if "lanterns" in ch:
        can.append("灯笼能灭")
    nc = sum(c.startswith("candle") for c in ch)
    if nc:
        can.append(f"{nc} 支蜡烛能灭")
    rest = [c for c in ch if not (c.startswith("door") or c.startswith("candle") or c.endswith("_tip") or c in ("flash", "lanterns"))]
    if can or rest:
        usable.append("会变化的东西：" + "、".join(can + rest))
    roads = w.get("roads") or {}
    road_info = None
    if roads:
        av = {k: v for k, v in roads.items() if (v["z"][1] - v["z"][0]) > (v["x"][1] - v["x"][0])}
        cr = {k: v for k, v in roads.items() if k not in av}
        cross = sum(1 for a in av.values() for c in cr.values() if a["x"][0] < c["x"][1] and c["x"][0] < a["x"][1] and c["z"][0] < a["z"][1] and a["z"][0] < c["z"][1])
        wid = round(min(v["x"][1] - v["x"][0] for v in av.values()), 1) if av else None
        road_info = {"avenues": len(av), "cross": len(cr), "crossings": cross, "width": wid}
        usable.append(f"{len(av)} 条纵向大街、{len(cr)} 条横街，共 {cross} 个路口；路宽 {wid} 米")
        xs = [x for v in roads.values() for x in v["x"]]
        zs = [z for v in roads.values() for z in v["z"]]
        usable.append(f"整片街区约 {max(xs) - min(xs):.0f} × {max(zs) - min(zs):.0f} 米")
    doc = TB.derive(pdir)
    try:
        bt = BT.beat_times(story, w, doc["cards"], scene)
    except Exception:  # noqa: BLE001
        bt = [None] * len(doc["cards"])
    beats = [{"id": c["id"], "text": c["text"], "kind": c.get("kind"), "tempo": c.get("tempo"), "climax": c.get("climax"),
              "f": None if f is None else round(f, 1), "s": None if f is None else round(f / fps, 2)} for c, f in zip(doc["cards"], bt)]
    out = {"id": pid, "title": w.get("title", pid), "skill": story["skill"], "scene_name": w.get("name", ""), "template": story.get("scene"),
           "fps": fps, "frames": frames, "objects": rw["objects"], "dyn": dyn, "anchors": anchors, "roads": roads, "road_info": road_info,
           "usable": usable, "who": who, "beats": beats, "events": [{"id": e["id"], "f": e.get("f")} for e in w.get("events", [])]}
    _SET_CACHE.clear()
    _SET_CACHE[key] = out
    return out


TEMPLATE_ZH = {"scenes/inn/scene_fight.json": "客栈模板（打斗用，大堂中间留出空地）", "scenes/inn/scene.json": "客栈模板（夜景版）",
               "scenes/city/scene.json": "城市街区模板（可调几条街、几个路口）", "scenes/street/scene.json": "城市街区模板（小）"}
LOOK_WORDS = ("夜", "晚", "黄昏", "傍晚", "清晨", "早上", "白天", "正午", "雨", "雪", "雾", "风", "雷", "闪电", "灯", "烛", "火", "月", "暗", "黑", "光", "阳")


def design_view(pid):
    """① Design: the Story (plain sentences), what the place must offer for it (read off the story's own cards and
    the set, never guessed), the user's own words about time / weather / light, and the storyboard the system planned
    (grey key frames stand in until an image model draws them)."""
    pdir = ROOT / "projects" / pid
    V = beats_view(pid)
    B = board_view(pid)
    S = set_view(pid)
    cards = V["doc"]["cards"]
    kinds = [c.get("kind") for c in cards]
    ri = S.get("road_info") or {}
    needs = []
    if S["skill"] == "figures":
        n = kinds.count("exchange")
        if n:
            needs.append(f"一块能打 {n} 招的空地" + ("（模板的大堂中间留出了空地）" if S["template"].endswith("scene_fight.json") else ""))
        k = kinds.count("kick_table")
        if k:
            tabs = sum(1 for g in json.loads((pdir / "world.json").read_text()).get("groups", {}) if g.startswith("TableSet"))
            needs.append(f"{k} 张能被踢翻的桌子（场景里有 {tabs} 张）")
        if "walk" in kinds:
            needs.append("一个让人走进来的入口（大门）" if any(a["id"] == "door" for a in S["anchors"]) else "一个让人走进来的入口")
        ev = [c["params"].get("event", {}).get("channel") for c in cards if c.get("kind") == "event"]
        if "flash" in ev:
            needs.append("能打进闪电的窗户（场景支持闪电）")
    else:
        t = kinds.count("turn")
        if t:
            needs.append(f"路线上至少 {t} 个能拐弯的路口（场景里一共 {ri.get('crossings', '?')} 个）")
        nm = kinds.count("near_miss")
        if nm:
            needs.append(f"{nm} 个能让车从侧面横穿的路口")
        if "overtake" in kinds:
            needs.append("一段有对向车道、能逆行超车的直路")
        if "start" in kinds:
            needs.append("一条能一路狂奔的长直大道" + (f"（路宽 {ri['width']} 米）" if ri.get("width") else ""))
    idea = V.get("idea") or ""
    import re
    look = [p.strip() for p in re.split(r"[，,。；;！!？?、：:]", idea) if p.strip() and any(w in p for w in LOOK_WORDS)]
    panels = [{k: p[k] for k in ("shot", "beat", "screen_s", "role", "img", "has_img", "why_shot", "slow")} for p in B["panels"]]
    est = next((p for p in panels if p["role"] in ("orientation", "anchor") and p["has_img"]), next((p for p in panels if p["has_img"]), None))
    return {"id": pid, "title": B["title"], "skill": S["skill"], "idea": idea, "scene_name": S["scene_name"], "template": S["template"],
            "template_zh": TEMPLATE_ZH.get(S["template"], S["template"]), "usable": S["usable"], "needs": needs, "look": look,
            "cards": [{"id": c["id"], "text": c["text"], "locked": bool(c.get("locked"))} for c in cards], "times": V["times"],
            "panels": panels, "establishing": est["img"] if est else None, "total_s": B["total_s"], "running": V["running"],
            "report": V["report"]}


_MOTION_CACHE = {}


def motion_view(pid):
    """② 构建: the whole story in motion for the free 3D view — every moving part's matrix at sampled story frames
    (the same World.state_at the shots and the renderer use) plus light channels, so the build page can scrub story
    time without any camera."""
    pdir = ROOT / "projects" / pid
    wf = pdir / "world.json"
    key = (pid, wf.stat().st_mtime)
    if key in _MOTION_CACHE:
        return _MOTION_CACHE[key]
    w = json.loads(wf.read_text())
    W = World(w)
    frames = w["frames"]
    step = 1 if frames <= 400 else 2
    fs = list(range(0, frames, step))
    if fs[-1] != frames - 1:
        fs.append(frames - 1)
    samples = []
    for f in fs:
        st = W.state_at(float(f))
        samples.append({"w": f, "parts": {k: [round(x, 3) for x in m] for k, m in st["parts"].items()},
                        "channels": {k: round(v, 3) for k, v in st["channels"].items()}})
    out = {"fps": w["fps"], "frames": frames, "step": step, "samples": samples}
    _MOTION_CACHE.clear()
    _MOTION_CACHE[key] = out
    return out


DEMO = ROOT / "out/local-comparison.mp4"


def thumbnail(pid, sid, frame=None):
    out = ROOT / "projects" / pid / "out"
    for folder in (out / sid / "keys", out / "styles/keys" / sid):
        images = sorted(path for path in folder.glob("*.png") if path.stem.isdigit())
        if images:
            best = images[len(images) // 2] if frame is None else min(images, key=lambda path: abs(int(path.stem) - frame))
            return "/" + best.relative_to(ROOT).as_posix()
    return None


def summary(pid):
    folder = ROOT / "projects" / pid
    world = json.loads((folder / "world.json").read_text())
    timeline = folder / "edit_timeline.json"
    tl = json.loads(timeline.read_text()) if timeline.is_file() else {}
    segments = tl.get("segments", [])
    poster = next(filter(None, (thumbnail(pid, x["shot"]) for x in segments)), None)
    return {"id": pid, "title": world.get("title", pid), "poster": poster,
            "fps": world["fps"], "seconds": round(tl.get("total_frames", 0) / world["fps"], 1),
            "cuts": len(segments), "splits": sum(bool(x.get("split")) for x in segments),
            "demo": pid == "chase" and DEMO.is_file()}


def projects():
    if not (ROOT / "projects").is_dir():
        return []
    return sorted(p.name for p in (ROOT / "projects").iterdir() if not p.is_symlink() and re.fullmatch(r"[a-zA-Z0-9_-]+", p.name) and (p / "world.json").is_file())


def project(pid):
    pdir = ROOT / "projects" / pid
    w = json.loads((pdir / "world.json").read_text())
    stale = set((pdir / "shots/STALE.txt").read_text().split()) if (pdir / "shots/STALE.txt").exists() else set()
    shots = []
    for p in sorted((pdir / "shots").glob("*.json")):
        if p.stem in stale:
            continue
        rp = pdir / "out" / p.stem / "report.json"
        out = pdir / "out" / p.stem
        spec = json.loads(p.read_text())
        rep = json.loads(rp.read_text()) if rp.exists() else None
        shots.append({"id": p.stem, "thumbnail": thumbnail(pid, p.stem), "spec": spec, "rep": rep,
                      "why": plain.why_shot({**spec, "id": p.stem}, rep or {}) if rep else "",
                      "plain": [plain.check(x, m) for x, m in (rep or {}).get("checks", []) if x in ("✗", "⚠")], "verbs": OPS.verbs_for(spec),
                      "keys": sorted(x.name for x in (out / "keys").glob("*.png")) if (out / "keys").exists() else [],
                      "mp4": (out / f"{p.stem}.mp4").exists()})
    if not (pdir / "world_render.json").exists():
        (pdir / "world_render.json").write_text(json.dumps(World.load(pdir / "world.json").render_world()))
    rev = json.loads((pdir / "review.json").read_text()) if (pdir / "review.json").exists() else {}
    tl = json.loads((pdir / "edit_timeline.json").read_text()) if (pdir / "edit_timeline.json").exists() else None
    # Reuse the compositor geometry so WebGL and offline split timing agree.
    for segment in (tl or {}).get("segments", []):
        if segment.get("split"):
            from core import styles
            split = styles.module("split")
            spec = segment["split"]
            end, start = split._rects(spec, 960, 540)
            count = segment["screen_frames"]
            segment["panels"] = {"start": start, "end": end,
                                 "progress": [split.progress(spec, k, count) for k in range(count)]}
    erep = (pdir / "edit_report.md").read_text() if (pdir / "edit_report.md").exists() else ""
    srep = (pdir / "story_report.md").read_text() if (pdir / "story_report.md").exists() else ""
    try:  # group label in plain Chinese: the beat card a shot belongs to (anchors that span several beats say so)
        story, scene = TB.load(pdir)
        cards = TB.derive(pdir)["cards"]
        bt = BT.beat_times(story, w, cards, scene)
        for sh in shots:
            a, b = (sh["rep"] or {}).get("story") or (None, None)
            if a is None:
                continue
            inside = [i for i, f in enumerate(bt) if f is not None and a - 1 <= f <= b + 1]
            if (sh["rep"].get("role") in ("anchor", "orientation") and len(inside) > 2) or sh["rep"].get("role") == "orientation":
                sh["group"] = "开场 / 全景（贯穿好几句）"
            else:
                mid = (a + b) / 2
                i = min((abs(f - mid), i) for i, f in enumerate(bt) if f is not None)[1]
                sh["group"] = f"第 {i + 1} 句 · {cards[i]['text']}"
    except Exception:  # noqa: BLE001
        pass
    return {"id": pid, "title": w.get("title", pid), "fps": w["fps"], "frames": w["frames"], "axis": w.get("axis"),
            "events": w["events"], "figures": list(w.get("figures", {})), "vehicles": list(w.get("vehicles", {})),
            "story_skill": w.get("story_skill"), "shots": shots, "review": rev, "timeline": tl, "edit_report": erep,
            "story_report": srep, "edit_plain": [plain.check(ln[0], ln[2:].strip()) for ln in erep.splitlines() if ln[:1] in ("✗", "⚠")],
            "animatic": (pdir / "out/edit/animatic.mp4").exists(),
            "sample": (pdir / "out/styles/sample_recut.mp4").is_file(),
            "contact_sheet": (pdir / "out/contact_sheet.png").exists()}


def skills():
    out = []
    for kind in ("camera", "time", "story"):
        for d in sorted((ROOT / "skills" / kind).iterdir()):
            if (d / "skill.py").exists():
                ver = next((ln.split("=")[1].strip().strip('"') for ln in (d / "skill.py").read_text().splitlines() if ln.startswith("VERSION")), "?")
                doc = (d / "SKILL.md").read_text() if (d / "SKILL.md").exists() else ""
                out.append({"kind": kind, "name": d.name, "version": ver, "doc": doc})
    return out


def run_job(name, cmd):
    JOBS[name] = {"state": "running", "started": time.time(), "cmd": " ".join(cmd[1:])}

    def go():
        with LOCK:
            try:
                r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
                JOBS[name].update(state="done" if r.returncode == 0 else "failed", log=(r.stdout + r.stderr)[-3000:], ended=time.time())
            except OSError as e:
                JOBS[name].update(state="failed", log=str(e), ended=time.time())
    threading.Thread(target=go, daemon=True).start()


PAGES = {"/design": "/ui/design.html", "/build": "/ui/build.html", "/cut": "/ui/index.html",
         "/index.html": "/ui/index.html", "/": "/ui/home.html", "/home": "/ui/home.html", "/guide": "/ui/home.html"}
OLD_PAGES = {"/story": "/design", "/board": "/design", "/set": "/build", "/edit": "/cut"}


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(ROOT), **k)

    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def end_headers(self):
        if self.path.startswith("/projects/"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def local_request(self):
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if host not in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
            return False
        if origin and origin != "http://" + host:
            return False
        if self.headers.get("Sec-Fetch-Site") != "cross-site":
            return True
        # A README link can open a top-level studio page. Keep cross-site
        # API requests, frames, file reads and writes blocked.
        return (self.command == "GET" and not origin
                and self.headers.get("Sec-Fetch-Mode") == "navigate"
                and self.headers.get("Sec-Fetch-Dest") == "document"
                and urlparse(self.path).path in PAGES)

    def static_file(self, url, head=False):
        from urllib.parse import parse_qs
        route = "/cut" if url.path == "/" and "p" in parse_qs(url.query) else url.path
        path = unquote(PAGES.get(route, route))
        parts = path.lstrip("/").split("/")
        if any(not item or item.startswith(".") or "\x00" in item for item in parts):
            return self.send_error(404)
        file = ROOT.joinpath(*parts)
        if path == "/demo/chase.mp4":
            file = DEMO
        elif parts[0] in ("ui", "site"):
            if file.suffix not in (".css", ".html", ".js", ".png", ".jpg", ".webp", ".svg", ".woff2", ".ico", ".mp4"):
                return self.send_error(404)
        elif len(parts) >= 3 and parts[0] == "projects" and parts[1] in projects():
            if parts[2:] != ["world_render.json"] and not (
                parts[2] == "out" and (file.name == "track.json" or file.suffix in (".png", ".mp4"))):
                return self.send_error(404)
        else:
            return self.send_error(404)
        if file.resolve() != file or not file.is_file():
            return self.send_error(404)
        size = file.stat().st_size
        start, end = 0, size - 1
        span = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        if span:
            start = int(span[1])
            end = min(end, int(span[2] or end))
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
        self.send_response(206 if span else 200)
        self.send_header("Content-Type", self.guess_type(str(file)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("X-Content-Type-Options", "nosniff")
        if not self.path.startswith("/projects/"):
            self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(end - start + 1))
        if span:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if not head:
            with file.open("rb") as stream:
                stream.seek(start)
                try:
                    while stream.tell() <= end:
                        chunk = stream.read(min(128 * 1024, end + 1 - stream.tell()))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # video scrubbed or tab closed

    def do_HEAD(self):
        if not self.local_request():
            return self.send_error(403)
        self.static_file(urlparse(self.path), head=True)

    def do_GET(self):
        if not self.local_request():
            return self.send_error(403)
        u = urlparse(self.path)
        parts = [unquote(x) for x in u.path.strip("/").split("/")]
        try:
            if u.path in OLD_PAGES:  # the five-step pages of earlier tonight now live inside the three pages
                self.send_response(302)
                self.send_header("Location", OLD_PAGES[u.path] + (f"?{u.query}" if u.query else ""))
                self.end_headers()
                return
            if parts[0] == "api":
                if len(parts) < 2 or (parts[1] == "p" and (len(parts) < 3 or parts[2] not in projects())):
                    return self.send_json({"error": "项目不存在"}, 404)
                hot_reload()
                if parts[1] == "projects":
                    return self.send_json([summary(p) for p in projects()])
                if parts[1] == "p" and len(parts) > 3 and parts[3] == "beats":
                    return self.send_json(beats_view(parts[2]))
                if parts[1] == "p" and len(parts) > 3 and parts[3] == "context":
                    from urllib.parse import parse_qs
                    q = parse_qs(u.query)
                    try:
                        return self.send_json(context_view(parts[2], q.get("scope", ["project"])[0], q.get("t", [None])[0]))
                    except ValueError as e:
                        return self.send_json({"error": str(e)}, 400)
                if parts[1] == "p" and len(parts) > 3 and parts[3] == "set":
                    return self.send_json(set_view(parts[2]))
                if parts[1] == "p" and len(parts) > 3 and parts[3] == "design":
                    return self.send_json(design_view(parts[2]))
                if parts[1] == "p" and len(parts) > 3 and parts[3] == "motion":
                    return self.send_json(motion_view(parts[2]))
                if parts[1] == "p" and len(parts) > 3 and parts[3] == "board":
                    return self.send_json(board_view(parts[2]))
                if parts[1] == "p":
                    return self.send_json(project(parts[2]))
                if parts[1] == "skills":
                    return self.send_json(skills())
                if parts[1] == "jobs":
                    return self.send_json(JOBS)
                return self.send_json({"error": "unknown"}, 404)
            return self.static_file(u)
        except Exception as e:
            traceback.print_exc()
            return self.send_json({"error": str(e)}, 500)

    def do_POST(self):
        if not self.local_request():
            return self.send_json({"error": "仅限本机同源访问"}, 403)
        parts = [unquote(x) for x in urlparse(self.path).path.strip("/").split("/")]
        if parts != ["api", "new"] and not (len(parts) == 4 and parts[:2] == ["api", "p"] and parts[2] in projects()):
            return self.send_json({"error": "无效请求或项目不存在"}, 404)
        if self.headers.get_content_type() != "application/json":
            return self.send_json({"error": "需要 JSON 请求"}, 415)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 2_000_000:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self.send_json({"error": "请求内容无效或过大"}, 400)
        try:
            hot_reload()
            if parts[1] == "new":  # a new project from one line
                name = body["name"].strip()
                if not name.replace("_", "").isalnum() or not name.isascii():
                    return self.send_json({"error": "项目名只能用英文字母、数字和下划线"}, 400)
                if body.get("where") not in TB.SCENES:
                    return self.send_json({"error": "场景只能是 inn 或 city"}, 400)
                try:
                    TB.new_project(name, body["where"], body["text"].strip())
                except (ValueError, SystemExit) as e:
                    return self.send_json({"error": str(e)}, 400)
                run_apply(name)
                return self.send_json({"ok": True, "id": name})
            pid = parts[2]
            pdir = ROOT / "projects" / pid
            if parts[3] in ("beats", "idea") and (pdir / "story.json").exists():
                try:
                    if parts[3] == "beats":
                        doc, changed = TB.edit_cards(pdir, body.get("ops", []))
                    else:
                        doc, changed = TB.idea(pdir, body["text"].strip()), ["*"]
                except ValueError as e:
                    return self.send_json({"error": str(e)}, 400)
                if body.get("apply", True) and any(o.get("op") != "lock" for o in body.get("ops", [{"op": "idea"}])):
                    run_apply(pid, changed)
                return self.send_json({"ok": True, "changed": changed, **beats_view(pid)})
            if pid not in projects():
                return self.send_json({"error": "no such project"}, 404)
            if parts[3] == "ops":
                ops = body.get("ops")
                try:
                    plan = ops_check(pid, ops)
                except (ValueError, KeyError, TypeError) as e:
                    return self.send_json({"error": str(e)}, 400)
                if not body.get("dry"):
                    run_ops(pid, ops, body.get("source", "导演台"))
                return self.send_json({"ok": True, "plan": plan, "applied": not body.get("dry")})
            what = parts[3]
            if what == "review":
                f = pdir / "review.json"
                rev = json.loads(f.read_text()) if f.exists() else {}
                rev[body["shot"]] = {"status": body["status"], "note": body.get("note", ""), "at": time.strftime("%Y-%m-%d %H:%M:%S")}
                f.write_text(json.dumps(rev, ensure_ascii=False, indent=1))
                record(f"review {pid}/{body['shot']}", inputs=[], outputs=[f], checks=[("ℹ", f"{body['status']}: {body.get('note', '')}")])
                return self.send_json(rev)
            if what == "shot":
                spec = body["spec"]
                sid = spec["id"]
                if not sid.replace("_", "").isalnum():
                    return self.send_json({"error": "bad shot id"}, 400)
                spec["generated"] = False  # hand-edited: coverage regeneration will keep it
                (pdir / "shots" / f"{sid}.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1))
                rep, _ = compile_shot(pdir / "shots" / f"{sid}.json")
                return self.send_json(rep)
            if what == "render":
                sid = body["shot"]
                if not re.fullmatch(r"[A-Za-z0-9_-]+", sid) or not (pdir / "shots" / f"{sid}.json").is_file():
                    return self.send_json({"error": "镜头不存在"}, 404)
                mode = "full" if body.get("mode") == "full" else "keys"
                run_job(f"render {pid}/{sid} {mode}", [sys.executable, "tools/render.py", f"projects/{pid}", mode, sid])
                return self.send_json({"ok": True})
            if what == "edit":
                act = body["action"]
                if act not in ("cut", "check", "animatic"):
                    return self.send_json({"error": "bad action"}, 400)
                cmd = [sys.executable, "tools/edit.py", f"projects/{pid}", act] + (["--force"] if body.get("force") else [])
                if act == "animatic":
                    run_job(f"animatic {pid}", cmd)
                    return self.send_json({"ok": True})
                r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
                return self.send_json({"ok": r.returncode == 0, "log": (r.stdout + r.stderr)[-3000:]})
            return self.send_json({"error": "unknown"}, 404)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self.send_json({"error": str(e)}, 500)


if __name__ == "__main__":
    import os
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", 8777))
    print(f"studio on http://localhost:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
