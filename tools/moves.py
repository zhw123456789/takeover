"""Shot-technique catalog for directors (human or LLM): every camera move, angle, shooting style, transition and photo look
named in Motion Prompt (github.com/showheyohtaki/motion-prompt, MIT, (c) 2026 Shohei Ohtaki), with how to get it on this
platform and a complete example that compiles.

  python3 tools/moves.py list [--pack camera|camera2|photo] [--status ready|handoff|na]   one line per technique
  python3 tools/moves.py search <words...>                                               best matches for a few words
  python3 tools/moves.py get <id|name> [...]                                             meaning + how + example JSON
  python3 tools/moves.py check                                                           compile / validate every example
  python3 tools/moves.py index                                                           rewrite skills/moves/INDEX.md

Data: skills/moves/upstream/catalog.json (names and meanings, copied from Motion Prompt) + skills/moves/use.json (ours).
An example is a shot JSON (put it in projects/<p>/shots/ with your own subjects, events and range), a style object
(python3 tools/director.py style projects/<p> '<json>'), or a story patch ({"light": ...} / {"look": ...}: merge it into
projects/<p>/story.json — it lights the whole film, every camera). "style:<name>" means the style's own EXAMPLE."""
import copy
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
D = ROOT / "skills/moves"
PACK_TITLE = {"camera": "镜头运动、拍法、转场（一）", "camera2": "镜头运动、机位景别、剪辑（二）", "photo": "灯光、镜头效果、色调"}
STATUS_MARK = {"ready": "✓", "handoff": "→视频模型", "na": "—"}


def load():
    up = json.loads((D / "upstream/catalog.json").read_text())["entries"]
    use = json.loads((D / "use.json").read_text())
    out = []
    for e in up:
        u = use.get(e["id"], {"status": "na", "layer": "none", "how": "(not mapped yet)"})
        out.append({**e, **{k: v for k, v in u.items()}})
    return out


def example(e):
    """The concrete example: a shot dict, a style dict, or None."""
    ex = e.get("example")
    if isinstance(ex, str) and ex.startswith("style:"):
        from core import styles as S
        parts = ex.split(":")
        m = S.module(parts[1])
        if len(parts) > 2:  # style:<name>:<variant>, e.g. transition:dissolve
            exs = getattr(m, "EXAMPLES", {})
            if parts[2] in exs:
                return copy.deepcopy(exs[parts[2]])
            return {**copy.deepcopy(m.EXAMPLE), "kind": parts[2]}
        return copy.deepcopy(m.EXAMPLE)
    return copy.deepcopy(ex) if ex else None


def find(key):
    es = load()
    k = str(key).lstrip("#").lower()
    if k.isdigit():
        return [e for e in es if e["id"] == f"{int(k):03d}"]
    return ([e for e in es if k in (e["name"].lower(), e["ja"].lower(), e.get("zh", "").lower())]
            or [e for e in es if k in e["name"].lower() or k in e.get("zh", "")])


def score(e, words):
    hay = " ".join([e["name"], e["ja"], e.get("zh", ""), e["tags"], e["what"], e["summary"], e.get("how", "")]).lower()
    return sum((3 if w in (e["name"] + " " + e.get("zh", "")).lower() else 1) for w in words if w in hay)


def line(e):
    return f"#{e['id']}  {e['name']} / {e.get('zh', '')} / {e['ja']}  [{STATUS_MARK[e['status']]} {e['layer']}]  {e['what']} — {e['how']}"


def show(e):
    ex = example(e)
    lines = [f"#{e['id']} {e['name']} · {e.get('zh', '')} · {e['ja']}  ·  {e['pack']} / {e['category']}",
             f"  what it is: {e['what']}", f"  looks like: {e['summary']}", f"  demo: {e['demo']}",
             f"  here: {STATUS_MARK[e['status']]} ({e['layer']}) {e['how']}"]
    if ex:
        how = ("python3 tools/director.py style projects/<p> '<json>'" if e["layer"] == "style"
               else "merge into projects/<p>/story.json (whole film; keep the other keys), then render" if e["layer"] == "story"
               else "save as projects/<p>/shots/<id>.json, then python3 -m core.compile projects/<p>/shots/<id>.json")
        lines += [f"  example (tested on projects/{e.get('project')}; swap in your own subjects / events / range), use: {how}",
                  "  " + json.dumps(ex, ensure_ascii=False)]
    return "\n".join(lines)


def metrics(frames):
    """What a compiled track actually does, in the units the `expect` checks of use.json use."""
    import math
    a, b = frames[0], frames[-1]
    def dirv(f):
        d = [f["look"][i] - f["cam"][i] for i in range(3)]
        n = math.hypot(*d) or 1e-9
        return [x / n for x in d], n
    (da, na), (db, nb) = dirv(a), dirv(b)
    pitch = lambda d: math.degrees(math.asin(max(-1.0, min(1.0, d[1]))))  # noqa: E731
    run, best = 1, 1
    for x, y in zip(frames, frames[1:]):
        run = run + 1 if abs(y["w"] - x["w"]) < 1e-6 else 1
        best = max(best, run)
    foc = [f["dof"]["focus_m"] for f in frames if f.get("dof")]
    lit = [f for f in frames if f.get("rig")]
    lm = {"lamps": 0, "light_az_abs": 0.0, "light_el": 0.0, "ev_min": min((f.get("ev", 0.0) for f in frames), default=0.0)}
    if lit:  # the first lamp, at the middle of the frames it is on (core/lighting.py angles: 0 = by the lens, 180 = behind)
        from core.lighting import light_angles
        fm = lit[len(lit) // 2]
        R = next(iter(fm["rig"].values()))
        az, el = light_angles(fm["cam"], R["target"], R["pos"])
        lm.update({"lamps": len(fm["rig"]), "light_az_abs": abs(az), "light_el": el})
    return {**lm, "move_m": math.dist(a["cam"], b["cam"]), "rise_m": b["cam"][1] - a["cam"][1],
            "turn_deg": math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(da, db)))))),
            "pitch_first": pitch(da), "pitch_change": pitch(db) - pitch(da), "pitch_change_abs": abs(pitch(db) - pitch(da)),
            "focal_x": b["focal"] / a["focal"], "dist_x": nb / na, "roll_max": max(abs(f.get("roll", 0.0)) for f in frames),
            "speed_x": (b["w"] - a["w"]) / max(len(frames) - 1, 1), "hold_frames": best,
            "focus_frames": len(foc), "focus_change_m": (max(foc) - min(foc)) if foc else 0.0}


AGX = ["AgX - Very Low Contrast", "AgX - Low Contrast", "AgX - Medium Low Contrast", "AgX - Base Contrast",
       "AgX - Medium High Contrast", "AgX - High Contrast", "AgX - Very High Contrast"]


def story_metrics(rw, base):
    """What a story patch does to the render world (core/lighting.dress), in expect units."""
    lp = rw.get("light_preset") or {}
    look = rw.get("look") or {}
    return {"sun_el": lp.get("sun_el") if lp.get("sun_el") is not None else -90.0,
            "practicals": lp.get("practicals", 1.0), "sky_strength": rw["world"]["strength"],
            "exposure_shift": rw.get("exposure", 0.0) - base.get("exposure", 0.0),
            "contrast": AGX.index(rw.get("view_look", "AgX - Medium High Contrast")),
            "flare": 1.0 if look.get("flare") else 0.0, "motion_blur": float(look.get("motion_blur", 0.0))}


def expect_rows(e, frames=None, m=None):
    m, out = m if m is not None else metrics(frames), []
    ops = {"<": float.__lt__, ">": float.__gt__, ">=": float.__ge__, "<=": float.__le__}
    for k, (op, v) in e.get("expect", {}).items():
        ok = ops[op](float(m[k]), float(v))
        out.append(("✓" if ok else "✗", f"moves #{e['id']} {e['name']}: {k} {m[k]:.2f} {op} {v}" + ("" if ok else " — the example does not do what the name says")))
    return out


def _proj_copy(name, td):
    src, dst = ROOT / "projects" / name, Path(td) / name
    dst.parent.mkdir(parents=True, exist_ok=True)
    (dst / "shots").mkdir(parents=True)
    for f in ("world.json", "story.json", "edit.json", "beats.json", "coverage.json"):
        if (src / f).exists():
            shutil.copy(src / f, dst / f)
    for p in list((src / "shots").glob("*.json")) + list((src / "shots").glob("STALE.txt")):
        shutil.copy(p, dst / "shots" / p.name)
    if (src / "out").exists():  # styles read compiled reports of the shots they use
        shutil.copytree(src / "out", dst / "out", ignore=shutil.ignore_patterns("*.png", "*.mp4", "keys", "frames", "styles"))
    return dst


def check():
    """Every example compiles (shot / fx / time) or validates (style) on its project, without ✗. Projects are copied to a
    temp folder: nothing in projects/ is written."""
    from core.compile import compile_shot
    from core import styles as S
    rows = []
    with tempfile.TemporaryDirectory() as td:
        copies = {}
        for e in load():
            try:
                ex = example(e)
            except Exception as err:  # noqa: BLE001
                rows.append(("✗", f"moves #{e['id']} {e['name']}: example {e.get('example')!r}: {str(err)[:120]}"))
                continue
            if ex is None:
                if e["status"] == "ready" and e["layer"] != "none":
                    rows.append(("✗", f"moves #{e['id']} {e['name']}: marked ready but has no example"))
                continue
            p = e.get("project")
            if p not in copies:
                copies[p] = _proj_copy(p, td)
            pd = copies[p]
            try:
                if e["layer"] == "story":  # merge into story.json, dress the render world, measure what it changed
                    from core.lighting import dress
                    from core.world import World
                    story = json.loads((pd / "story.json").read_text())
                    base = World.load(pd / "world.json").render_world()
                    rw = dress(World.load(pd / "world.json").render_world(), {**story, **ex})
                    rows += expect_rows(e, m=story_metrics(rw, base))
                    rows.append(("✓", f"moves #{e['id']} {e['name']}: story patch {json.dumps(ex)} dresses {p}"))
                    continue
                if e["layer"] == "style":  # apply it alone to a fresh copy of the cut, then run every edit + style check
                    import contextlib
                    import io
                    sd = _proj_copy(p, Path(td) / f"style_{e['id']}")
                    with contextlib.redirect_stdout(io.StringIO()):
                        S.apply(sd, [ex])
                        crows, _ = S.check(sd)
                    bad = [m for s, m in crows if s == "✗"]
                    rows.append(("✗" if bad else "✓", f"moves #{e['id']} {e['name']}: style {ex['style']} applies on {p}"
                                 + (f" with ✗: {bad[0]}" if bad else f" ({sum(s == '⚠' for s, _ in crows)} ⚠)")))
                    continue
                sp = pd / "shots" / f"{ex['id']}.json"
                sp.write_text(json.dumps(ex))
                rep, outd = compile_shot(sp)
                bad = [m for s, m in rep["checks"] if s == "✗"]
                rows += expect_rows(e, json.loads((outd / "track.json").read_text())["frames"])
                rows.append(("✗" if bad else "✓", f"moves #{e['id']} {e['name']}: {ex['skill']} shot on {p} compiles"
                             + (f" with ✗: {bad[0]}" if bad else f" ({rep['screen_frames']} frames, focal {rep['focal'][0]:.0f}→{rep['focal'][1]:.0f} mm)")))
            except Exception as err:  # noqa: BLE001 — report every broken example, not just the first
                rows.append(("✗", f"moves #{e['id']} {e['name']}: {type(err).__name__}: {str(err)[:160]}"))
    return rows


def index():
    es = load()
    n = {s: sum(e["status"] == s for e in es) for s in STATUS_MARK}
    md = ["# 镜头手法目录（给导演查、照着用）", "",
          "名字和含义来自 [Motion Prompt](https://github.com/showheyohtaki/motion-prompt)（MIT，© 2026 Shohei Ohtaki；编号沿用它的），",
          "每条后面是**在这个平台上怎么做**。每个 ✓ 都带一段完整、测过能编译的例子：",
          "", "```bash", "python3 tools/moves.py search dolly zoom      # 用几个词找", "python3 tools/moves.py get 032               # 含义 + 做法 + 例子 JSON",
          "python3 tools/moves.py list --pack camera2    # 一包一行一条", "```", "",
          f"共 {len(es)} 条：✓ 能直接用 {n['ready']}" + (f" · →视频模型 {n['handoff']}（写进给视频模型的 prompt）" if n["handoff"] else "")
          + f" · — 不适用 {n['na']}（J / L 剪辑要声音，变形剪辑、蒙太奇不是单场景）。",
          "层：`shot` 新建一个镜头 JSON；`fx` 加在任意镜头 JSON 的 `\"fx\"` 里；`time` 加在镜头 JSON 的 `\"time\"` 里；"
          "`light` 加在镜头 JSON 的 `\"light\"` 里（这个镜头的布光，灯跟着主体）；`story` 合并进 story.json（整片的光和质感，所有机位一致）；"
          "`style` 剪辑风格（`director.py style`）。", ""]
    for pack in ("camera", "camera2", "photo"):
        md += [f"## {PACK_TITLE[pack]}（{pack}）", ""]
        cats = list(dict.fromkeys(e["category"] for e in es if e["pack"] == pack))
        for c in cats:
            md += [f"### {c}", "", "| # | 名字 | 是什么 | 这里 | 怎么做 |", "|---|---|---|---|---|"]
            for e in es:
                if e["pack"] == pack and e["category"] == c:
                    md.append(f"| {e['id']} | {e['name']} · {e.get('zh', '')} | {e['what']} | {STATUS_MARK[e['status']]} `{e['layer']}` | {e['how']} |")
            md.append("")
    (D / "INDEX.md").write_text("\n".join(md))
    return D / "INDEX.md"


def main(a):
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return
    cmd, rest = a[0], a[1:]
    if cmd == "list":
        o = {rest[i][2:]: rest[i + 1] for i in range(0, len(rest) - 1, 2) if rest[i].startswith("--")}
        for e in load():
            if o.get("pack") and e["pack"] != o["pack"] or o.get("status") and e["status"] != o["status"]:
                continue
            print(line(e))
    elif cmd == "search":
        words = [w.lower() for w in rest]
        hits = sorted(((score(e, words), e) for e in load()), key=lambda x: -x[0])
        for s, e in [h for h in hits if h[0] > 0][:8] or []:
            print(line(e))
        if not any(h[0] > 0 for h in hits):
            print("no match; try: python3 tools/moves.py list")
    elif cmd == "get":
        for k in rest:
            hits = find(k)
            print("\n\n".join(show(e) for e in hits) if hits else f"no technique {k!r}; try: python3 tools/moves.py search {k}")
    elif cmd == "check":
        rows = check()
        for s, m in rows:
            print(s, m)
        print(f"\n{sum(s == '✗' for s, _ in rows)} ✗, {sum(s == '✓' for s, _ in rows)} ✓")
    elif cmd == "index":
        print(index())
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
