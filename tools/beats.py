"""Beats pipeline: cards (layer 1) -> story -> world -> coverage -> shots -> edit, recomputing only what changed.

python3 tools/beats.py projects/<p> derive [--force]          back-infer beats.json from story.json (cards marked 推断)
python3 tools/beats.py projects/<p> apply [--no-render]       beats.json -> story.json -> ... ; renders key frames of the
                                                              shots whose camera track actually changed
python3 tools/beats.py new <name> <inn|city> "<one line>"     a new project from one line (template beats), then apply
python3 tools/beats.py projects/<p> idea "<one line>"         regenerate the row from one line, keeping locked and
                                                              hand-edited cards, then apply

Before every apply the previous story.json / beats.json are copied to projects/<p>/history/ (nothing is deleted).
Each apply writes projects/<p>/beats_report.json (which beats changed, which shots changed / stayed / are new) and a
verify/ entry."""
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import beats as B  # noqa: E402
from verify.log import record  # noqa: E402

SCENES = {"inn": ("scenes/inn/scene_fight.json", "figures"), "city": ("scenes/city/scene.json", "vehicles")}
TEMPLATE_STORY = {
    "figures": {"spec": {"fighters": {"hero": {"start": [0.0, 3.9], "color": "#7f93ad", "height": 1.75},
                                      "assassin": {"start": [-0.7, 0.1], "color": "#4a3434", "head_color": "#2a2020", "height": 1.8}},
                         "extras": {"innkeeper": {"at": [3.4, -2.7], "yaw": 0, "pose": "crouch_hide", "color": "#8a7a5a"}},
                         "phrase": [], "tail": 1.5},
                "events_override": [{"id": "door_open", "f": 0, "dur": 10, "sets": {"doorL": [0, 85], "doorR": [0, -85]}}]},
    "vehicles": {"spec": {"end_s": "auto", "axis": ["runner", "police"], "vehicles": {}}},
}


def h(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12] if Path(p).exists() else None


def load(pdir):
    story = json.loads((pdir / "story.json").read_text())
    scene = json.loads((ROOT / story["scene"]).read_text())
    if story.get("events_override") is not None:
        keep = {e["id"] for e in story["events_override"]}
        scene["events"] = [e for e in scene.get("events", []) if e["id"] not in keep] + story["events_override"]
    return story, scene


def slow_of(pdir):
    f = pdir / "coverage.json"
    return json.loads(f.read_text()).get("slowmo", []) if f.exists() else []


def derive(pdir, force=False):
    f = pdir / "beats.json"
    if f.exists() and not force:
        return json.loads(f.read_text())
    story, scene = load(pdir)
    cards = B.derive(story, scene, slow_of(pdir))
    doc = {"title": story.get("title", pdir.name), "skill": story["skill"], "cards": cards}
    f.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
    record(f"beats derive {pdir.name}", inputs=[pdir / "story.json"], outputs=[f],
           checks=[("✓", f"{len(cards)} beats back-inferred (marked 推断)")])
    return doc


def snapshot(pdir):
    d = pdir / "history" / time.strftime("%Y%m%d-%H%M%S")
    d.mkdir(parents=True, exist_ok=True)
    for n in ("story.json", "beats.json", "coverage.json", "edit.json"):
        if (pdir / n).exists():
            shutil.copy2(pdir / n, d / n)
    return d


def run(cmd):
    r = subprocess.run([sys.executable] + cmd, cwd=ROOT, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def apply(pdir, render=True, changed_beats=None):
    """beats.json -> everything downstream. Returns the report dict."""
    doc = json.loads((pdir / "beats.json").read_text())
    story, scene = load(pdir)
    rows = []
    try:
        spec = B.to_spec(story, scene, doc["cards"])
    except ValueError as e:
        rep = {"ok": False, "error": str(e), "at": time.strftime("%H:%M:%S")}
        (pdir / "beats_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
        record(f"beats apply {pdir.name}", inputs=[pdir / "beats.json"], checks=[("✗", str(e))])
        return rep
    snap = snapshot(pdir)
    t0 = time.time()
    story["spec"] = spec
    (pdir / "story.json").write_text(json.dumps(story, ensure_ascii=False, indent=1))
    slow = B.slowmo(story, doc["cards"])
    before = {p.parent.name: h(p) for p in (pdir / "out").glob("*/track.json")}
    code, log = run(["-m", "core.build_world", str(pdir.relative_to(ROOT))])
    story_rep = (pdir / "story_report.md").read_text() if (pdir / "story_report.md").exists() else ""
    problems = [ln for ln in story_rep.splitlines() if ln.startswith("✗") or ln.startswith("⚠")]
    rows.append(("✓" if code == 0 else "✗", "story bakes" + ("" if code == 0 else ": " + "; ".join(problems[:3]))))
    if code:
        rep = {"ok": False, "error": "故事层检查没通过：" + "；".join(problems[:3]), "story_problems": problems, "at": time.strftime("%H:%M:%S")}
        (pdir / "beats_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
        record(f"beats apply {pdir.name}", inputs=[pdir / "beats.json"], outputs=[pdir / "story.json"], checks=rows)
        return rep
    cov = ["tools/coverage.py", str(pdir.relative_to(ROOT)), "--slowmo", ",".join(slow)]
    code, log = run(cov)
    rows.append(("✓" if code == 0 else "✗", "coverage regenerated (hand-edited shots kept)"))
    stale = set((pdir / "shots/STALE.txt").read_text().split()) if (pdir / "shots/STALE.txt").exists() else set()
    from core.compile import compile_shot
    bad, after = [], {}
    for s in sorted((pdir / "shots").glob("*.json")):
        if s.stem in stale:
            continue
        rep_, _ = compile_shot(s)
        after[s.stem] = h(pdir / "out" / s.stem / "track.json")
        if any(c[0] == "✗" for c in rep_["checks"]):
            bad.append(s.stem)
    changed = sorted(k for k in after if k in before and before[k] != after[k])
    same = sorted(k for k in after if k in before and before[k] == after[k])
    new = sorted(k for k in after if k not in before)
    rows.append(("✓" if not bad else "⚠", f"{len(after)} shots compiled: {len(changed)} changed, {len(new)} new, {len(same)} unchanged"
                 + (f"; ✗ in {bad}" if bad else "")))
    code, log = run(["tools/edit.py", str(pdir.relative_to(ROOT)), "cut"])
    code2, _ = run(["tools/edit.py", str(pdir.relative_to(ROOT)), "check"])
    rows.append(("✓" if code == 0 and code2 == 0 else "⚠", "rough cut + continuity check"))
    todo = changed + new
    rep = {"ok": True, "at": time.strftime("%H:%M:%S"), "seconds": round(time.time() - t0, 1), "changed_beats": changed_beats or [],
           "shots_changed": changed, "shots_new": new, "shots_same": same, "shots_bad": bad, "render": todo if render else [],
           "history": str(snap.relative_to(ROOT)), "slowmo": slow}
    (pdir / "beats_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    record(f"beats apply {pdir.name}", inputs=[pdir / "beats.json"], outputs=[pdir / "story.json", pdir / "world.json", pdir / "edit.json"],
           checks=rows, note=f"beats changed: {changed_beats or '—'}; re-render: {todo if render else 'skipped'}; previous files in {snap.relative_to(ROOT)}")
    if render and todo:
        code, log = run(["tools/render.py", str(pdir.relative_to(ROOT)), "keys"] + todo)
        rep["render_ok"] = code == 0
        if code:
            rep["ok"] = False
            rep["error"] = "镜头已经生成，但关键帧渲染失败。请检查 Blender 安装位置与 BLENDER_BIN。"
        (pdir / "beats_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    return rep


def bakes(story, scene):
    """A validator for template rows: the story skill runs in-process; any ✗ rejects the row."""
    from core.build_world import load_skill
    skill = load_skill("story", story["skill"])

    def ok(cards):
        try:
            spec = B.to_spec(story, scene, cards)
            _, rows = skill.compile(json.loads(json.dumps(spec)), json.loads(json.dumps(scene)))
        except (ValueError, KeyError, StopIteration):
            return False
        return not any(r[0] == "✗" for r in rows)
    return ok


def new_project(name, where, line):
    scene_path, skill = SCENES[where]
    pdir = ROOT / "projects" / name
    if pdir.exists():
        raise SystemExit(f"projects/{name} already exists")
    tpl = json.loads(json.dumps(TEMPLATE_STORY[skill]))
    story = {"title": line[:24], "scene": scene_path, "skill": skill, "idea": line, **tpl}
    scene = json.loads((ROOT / scene_path).read_text())
    if story.get("events_override") is not None:
        keep = {e["id"] for e in story["events_override"]}
        scene["events"] = [e for e in scene.get("events", []) if e["id"] not in keep] + story["events_override"]
    cards = B.from_idea(line, story, scene, ok=bakes(story, scene))
    (pdir / "shots").mkdir(parents=True)
    (pdir / "story.json").write_text(json.dumps(story, ensure_ascii=False, indent=1))
    (pdir / "beats.json").write_text(json.dumps({"title": story["title"], "skill": skill, "idea": line, "cards": cards}, ensure_ascii=False, indent=1))
    record(f"beats new {name}", outputs=[pdir / "beats.json"], checks=[("✓", f"{len(cards)} template beats from: {line}")])
    return pdir


def edit_cards(pdir, ops):
    """ops: [{"op": "text"|"tempo"|"climax"|"lock"|"move"|"insert"|"remove", "id": card id, ...}].
    Text goes through the parser (plain-language error on unknown words); edited cards become 手改.
    Returns (doc, changed ids). Nothing is applied downstream until apply()."""
    doc = derive(pdir)
    story, scene = load(pdir)
    cards = doc["cards"]
    by = lambda cid: next((c for c in cards if c["id"] == cid), None)  # noqa: E731
    changed = []
    for o in ops:
        c = by(o.get("id"))
        if o["op"] == "insert":
            new = {"kind": "?", "params": {}, "tempo": "中", "climax": False, "locked": False, "source": "手改"}
            kind, params, text = B.parse(story, None, o["text"])
            new.update(kind=kind, params=params, text=text)
            at = cards.index(c) + 1 if c else len(cards)
            used = {x["id"] for x in cards}
            new["id"] = next(f"b{i:02d}" for i in range(1, 999) if f"b{i:02d}" not in used)
            cards.insert(at, new)
            changed.append(new["id"])
            continue
        if c is None:
            raise ValueError(f"没有这张卡片：{o.get('id')}")
        if c.get("locked") and o["op"] not in ("lock",):
            raise ValueError(f"「{c['text']}」已锁住，先解锁再改")
        if o["op"] == "text":
            kind, params, text = B.parse(story, c, o["text"])
            c.update(kind=kind, params=params, text=text, source="手改")
        elif o["op"] == "tempo":
            c["tempo"] = o["value"]
        elif o["op"] == "climax":
            c["climax"] = bool(o["value"])
        elif o["op"] == "lock":
            c["locked"] = bool(o["value"])
            continue
        elif o["op"] == "move":
            if story["skill"] == "vehicles" and (cards.index(c) == 0 or o["to"] == 0):
                raise ValueError("第一拍（出发）不能移动")
            cards.remove(c)
            cards.insert(max(0, min(len(cards), o["to"])), c)
        elif o["op"] == "remove":
            if story["skill"] == "vehicles" and cards.index(c) == 0:
                raise ValueError("第一拍（出发）不能删")
            cards.remove(c)
            doc.setdefault("removed", []).append(c)  # kept in the file, not lost
        changed.append(c["id"])
    B.to_spec(story, scene, [json.loads(json.dumps(x)) for x in cards])  # raises a plain error if the row no longer fits
    (pdir / "beats.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1))
    return doc, changed


def idea(pdir, line):
    doc = derive(pdir)
    story, scene = load(pdir)
    cards = B.from_idea(line, story, scene, doc["cards"], ok=bakes(story, scene))
    doc.update(cards=cards, idea=line)
    (pdir / "beats.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1))
    return doc


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "new":
        p = new_project(a[1], a[2], a[3])
        print(json.dumps(apply(p, "--no-render" not in a), ensure_ascii=False, indent=1))
    else:
        p = ROOT / a[0]
        if a[1] == "derive":
            print(json.dumps(derive(p, "--force" in a), ensure_ascii=False, indent=1)[:3000])
        elif a[1] == "apply":
            print(json.dumps(apply(p, "--no-render" not in a), ensure_ascii=False, indent=1))
        elif a[1] == "edit":  # python3 tools/beats.py projects/<p> edit '<json ops>'
            doc, ch = edit_cards(p, json.loads(a[2]))
            print(json.dumps(apply(p, "--no-render" not in a, ch), ensure_ascii=False, indent=1))
        elif a[1] == "idea":
            idea(p, a[2])
            print(json.dumps(apply(p, "--no-render" not in a), ensure_ascii=False, indent=1))
