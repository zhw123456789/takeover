"""Compile a shot against a baked world: time map + camera skill -> per-frame track, checks, report.

Usage: python3 -m core.compile projects/<p>/shots/<shot>.json
Writes projects/<p>/out/<shot>/{track.json, report.json, report.md}; appends a verify entry.
"""
import importlib.util
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.camlib import side_of  # noqa: E402
from core.framing import project  # noqa: E402
from core.subjects import inside, occluders, subject_point, torso_box  # noqa: E402
from core.timemap import TimeMap  # noqa: E402
from core.camfx import apply_fx, focus_point  # noqa: E402
from core.world import World  # noqa: E402
from verify.log import record  # noqa: E402

PROFILE = {"name": "V2V profile (estimates until probes measure them)", "max_clip_s": 10, "max_cam_speed": 12.0,
           "max_cam_turn": 60, "min_subject_fill": 0.08}
_skills = {}


def load_skill(kind, name):
    key = (kind, name)
    if key not in _skills:
        path = ROOT / "skills" / kind / name / "skill.py"
        if not path.exists():
            have = sorted(p.name for p in (ROOT / "skills" / kind).iterdir() if p.is_dir())
            raise FileNotFoundError(f"no {kind} skill {name!r}; have {have}")
        spec = importlib.util.spec_from_file_location(f"skills.{kind}.{name}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _skills[key] = mod
    return _skills[key]


class Ctx:
    """What a camera skill may use: the world, the story range, cached states and sampling."""

    def __init__(self, world, w0, w1, max_speed=12.0, max_turn=60.0):
        self.world, self.w0, self.w1, self._cache, self.max_speed, self.max_turn = world, w0, w1, {}, max_speed, max_turn

    def state(self, w):
        k = round(w, 3)
        if k not in self._cache:
            self._cache[k] = self.world.state_at(k)
        return self._cache[k]

    def sample(self, n=12):
        return [self.state(self.w0 + (self.w1 - self.w0) * i / (n - 1)) for i in range(n)]

    def t(self, ref):
        return self.world.t(ref)


def body_boxes(world, st, skip=()):
    out = []
    for fid, pts in st["points"].items():
        if fid in skip:
            continue
        if "box" in pts:
            out.append((fid, *pts["box"]))
        else:
            out.append((fid, *torso_box(pts)))
    return out


def fx_checks(fx, world, ctx, tm, frames, w0, w1):
    """Report rows for the opt-in lens fx: the focus subject must be in frame when it is sharp; a dolly zoom inside the shot."""
    rows = []
    fps = world.fps

    def screen(wf):
        return min(max(int(round(tm.screen_at(min(max(wf, w0), w1)))), 0), len(frames) - 1)

    def seen(ref, wf, what):
        tf = screen(wf)
        fr = frames[tf]
        p = project(fr["cam"], fr["look"], fr["focal"], focus_point(world, ctx.state(fr["w"]), ref))
        dof = fr.get("dof", {})
        tail = f"(screen f{tf}, focus {dof.get('focus_m', 0):.2f} m at f/{dof.get('fstop', 0):g})"
        if not p or abs(p[0]) > 0.92 or abs(p[1]) > 0.92:
            where = "behind the camera" if not p else f"screen x {p[0]:+.2f} y {p[1]:+.2f}"
            return ("⚠", f"{what}: {ref} out of frame ({where}) {tail} → sharp on nothing; reframe or pick a subject in shot")
        return ("✓", f"{what}: {ref} in frame x {p[0]:+.2f} y {p[1]:+.2f} {tail}")

    for f in fx:
        k = f["kind"]
        if k == "focus":
            for wf, when in ((w0, "start"), ((w0 + w1) / 2, "middle"), (w1, "end")):
                rows.append(seen(f["on"], wf, f"focus on {f['on']} ({when})"))
        elif k in ("rack_focus", "dolly_zoom"):
            at = world.t(f["at"])
            if not (w0 <= at <= w1):
                when = "after the shot ends: it never plays" if at > w1 else "before the shot starts: only its end state is seen"
                rows.append(("⚠", f"{k} at {f['at']} (story f{at:.0f}) is {when} (story f{w0:.0f}–f{w1:.0f}) → move `at` into the shot"))
                continue
            if k == "rack_focus":
                half = f.get("dur_s", 0.6) * fps / 2
                rows.append(seen(f["from"], at - half, f"rack focus from {f['from']} (before the pull)"))
                rows.append(seen(f["to"], at + half, f"rack focus to {f['to']} at {f['at']} (after the pull)"))
            else:
                a, b = frames[screen(at)], frames[screen(at + f.get("dur_s", 2.0) * fps)]
                rows.append(("ℹ", f"dolly zoom ×{f.get('amount', 1.0):g} at {f['at']}: camera to look point {math.dist(a['cam'], a['look']):.1f} → "
                                  f"{math.dist(b['cam'], b['look']):.1f} m, focal {a['focal']:.0f} → {b['focal']:.0f} mm"))
    return rows


def compile_shot(shot_path, profile=None):
    shot_path = Path(shot_path)
    pdir = shot_path.parent.parent
    shot = json.loads(shot_path.read_text())
    prof = {**PROFILE, **(profile or {})}
    world = World.load(pdir / "world.json")
    fps = world.fps
    w0, w1 = (world.t(r) for r in shot["range"])
    w0, w1 = max(0.0, w0), min(world.d["frames"] - 1.0, w1)
    time_skills = [(t["skill"], load_skill("time", t["skill"]).compile(t.get("args", {}), world.scene)) for t in shot.get("time", [])]
    tm = TimeMap(w0, w1, [fn for _, fn in time_skills])
    tlim = shot.get("max_turn", prof["max_cam_turn"])  # a deliberate whip-pan may raise it per shot
    ctx = Ctx(world, w0, w1, shot.get("max_speed", prof["max_cam_speed"]), tlim)
    cam_mod = load_skill("camera", shot["skill"])
    cam_at = cam_mod.compile(shot.get("args", {}), world, ctx)
    clock = shot.get("camera_clock", "story")
    statics = world.static_boxes()
    if shot.get("see_through"):  # opt-in: objects this camera's render hides (roof for a true overhead) block nothing
        statics = [b for b in statics if not b[0].startswith(tuple(shot["see_through"]))]

    frames = []
    for t, w in tm.frames():
        st = ctx.state(w)
        u = (w - w0) / max(w1 - w0, 1e-6) if clock == "story" else t / max(tm.screen_frames - 1, 1)
        c = cam_at(u, w, st)
        if shot.get("fx"):  # whip / crash zoom / Dutch roll / dolly zoom / focus on story events (core/camfx.py)
            c = apply_fx(c, shot["fx"], w, world, st)
        fr = {"t": t, "w": round(w, 3), "cam": [round(v, 4) for v in c["cam"]], "look": [round(v, 4) for v in c["look"]],
              "focal": round(c["focal"], 2), "roll": round(c.get("roll", 0.0), 2)}
        if "dof" in c:  # opt-in shallow focus (fx focus / rack_focus); frames without it render deep focus
            fr["dof"] = c["dof"]
        fr.update(world.frame_for_render(st))
        frames.append(fr)
    if shot.get("light"):  # opt-in shot lamps (core/lighting.py): key / rim / back / silhouette ... around a subject
        from core.lighting import Rig

        def mid_cam(on, a, b):
            fm = min(frames, key=lambda f: abs(f["w"] - (a + b) / 2))
            return fm["w"], fm["cam"], focus_point(world, ctx.state(fm["w"]), on)
        rig = Rig(shot, world, mid_cam)
        for fr in frames:
            lamps, ev = rig.place(fr, fr["w"], ctx.state(fr["w"]), w0, w1)
            if lamps:
                fr["rig"] = lamps
            if ev:
                fr["ev"] = ev

    rows = [("ℹ", n) for n in getattr(cam_at, "notes", [])]
    # ---- visibility of what must be seen (explicit + every contact inside the shot) -------------------------------
    musts = list(shot.get("must_see", []))
    if shot.get("role") != "reaction":
        for e in world.d["events"]:
            if e.get("kind") == "contact" and e.get("subject") and w0 <= e["f"] <= w1:
                part = "head" if e.get("target") == "head" else "chest"
                # intent = anticipation: the subject must read just before the event; action: at the event itself
                at = f"event:{e['id']}-0.5s" if shot.get("role") == "intent" and e["f"] - 0.5 * fps >= w0 else f"event:{e['id']}"
                musts.append({"target": e["subject"], "part": part if e["subject"] in world.figures else None, "at": at, "auto": True})
    for ms in musts:
        wf = world.t(ms["at"])
        if not (w0 <= wf <= w1):
            rows.append(("✗", f"{ms['target']} at {ms['at']}: outside this shot (story f{w0:.0f}–f{w1:.0f})"))
            continue
        tf = min(int(round(tm.screen_at(wf))), len(frames) - 1)
        fr, st = frames[tf], ctx.state(frames[tf]["w"])
        pt = subject_point(world, st, ms["target"], ms.get("part"))
        p = project(fr["cam"], fr["look"], fr["focal"], pt)
        label = f"{ms['target']}{'.' + ms['part'] if ms.get('part') else ''} at {ms['at']}"
        if not p or abs(p[0]) > 0.92 or abs(p[1]) > 0.92:
            where = "behind the camera" if not p else f"screen x {p[0]:+.2f} y {p[1]:+.2f}"
            rows.append(("⚠" if ms.get("auto") else "✗", f"{label} out of frame ({where}) → reframe, or mark the shot role 'reaction'"))
            continue
        blockers = occluders(fr["cam"], pt, statics + body_boxes(world, st, skip=(ms["target"],)), skip=(ms["target"],))
        if blockers:
            rows.append(("⚠" if ms.get("auto") else "✗", f"{label} hidden behind {', '.join(blockers[:3])} (screen f{tf})"))
        else:
            rows.append(("✓", f"{label} visible (screen f{tf}, x {p[0]:+.2f} y {p[1]:+.2f})"))
    rows += fx_checks(shot.get("fx") or [], world, ctx, tm, frames, w0, w1)
    if shot.get("light"):
        from core.lighting import checks as light_checks
        rows += light_checks(shot, world, ctx, frames, statics, w0, w1)
    # ---- camera collisions -------------------------------------------------------------------------------------
    hits = {}
    for fr in frames[::2]:
        st = ctx.state(fr["w"])
        rider = shot.get("args", {}).get("subject") if shot["skill"] == "mount" or (shot["skill"] == "fly" and shot.get("args", {}).get("mode", "body") == "body") else None
        for name, lo, hi in statics + body_boxes(world, st, skip=(rider,) if rider else ()):
            if inside(fr["cam"], lo, hi, pad=0.12):
                hits.setdefault(name, fr["t"])
        if world.interior and not inside(fr["cam"], *world.interior) and not shot.get("outside_ok"):
            hits.setdefault("OUTSIDE", fr["t"])  # outside_ok: a deliberate outside camera (through a window / doorway)
    rows += [("✗", (f"camera outside the set from screen f{v}" if k == "OUTSIDE" else f"camera inside or within 0.12 m of {k} from screen f{v}") + " → move the camera or change the lens")
             for k, v in list(hits.items())[:4]] or [("✓", "camera clear of set, cast and vehicles")]
    # ---- motion limits, duration ---------------------------------------------------------------------------------
    vmax = amax = 0.0
    for a, b in zip(frames, frames[1:]):
        vmax = max(vmax, math.dist(a["cam"], b["cam"]) * fps)
        da = [a["look"][i] - a["cam"][i] for i in range(3)]
        db = [b["look"][i] - b["cam"][i] for i in range(3)]
        cosang = sum(x * y for x, y in zip(da, db)) / (math.hypot(*da) * math.hypot(*db))
        amax = max(amax, math.degrees(math.acos(max(-1.0, min(1.0, cosang)))) * fps)
    vlim = shot.get("max_speed", prof["max_cam_speed"])
    rows.append(("⚠" if vmax > vlim else "✓", f"camera speed max {vmax:.1f} m/s ({vmax * 3.6:.0f} km/h; limit {vlim})"))
    rows.append(("⚠" if amax > tlim else "✓", f"camera turn max {amax:.0f}°/s (limit {tlim})"))
    dur = tm.screen_frames / fps
    rows.append(("⚠" if dur > prof["max_clip_s"] else "✓", f"screen duration {dur:.2f} s (story {(w1 - w0) / fps:.2f} s; V2V clip limit {prof['max_clip_s']} s)"))
    extra = getattr(cam_mod, "checks", None)
    if extra:
        rows += extra(shot.get("args", {}), world, ctx, frames)

    # ---- axis / screen direction (for edit continuity) -------------------------------------------------------------
    mid = frames[len(frames) // 2]
    st = ctx.state(mid["w"])
    axis_side, screen_dir = None, None
    figs = list(world.axis)
    if len(figs) >= 2:
        g = lambda sid: st["points"][sid].get("pelvis") or st["points"][sid]["centre"]  # noqa: E731
        a, b = g(figs[0]), g(figs[1])
        axis_side = side_of(st, figs[0], figs[1], mid["cam"])
        pa, pb = project(mid["cam"], mid["look"], mid["focal"], a), project(mid["cam"], mid["look"], mid["focal"], b)
        if pa and pb:
            screen_dir = f"{figs[0]} {'left' if pa[0] < pb[0] else 'right'} of {figs[1]}"
    if world.vehicles:
        lead = shot.get("args", {}).get("subject") or next(iter(world.vehicles))
        if lead in world.vehicles:
            sa, sb = ctx.state(max(w0, mid["w"] - 2)), ctx.state(min(w1, mid["w"] + 2))
            pa = project(mid["cam"], mid["look"], mid["focal"], sa["points"][lead]["centre"])
            pb = project(mid["cam"], mid["look"], mid["focal"], sb["points"][lead]["centre"])
            if pa and pb and abs(pb[0] - pa[0]) > 0.01:
                screen_dir = "L→R" if pb[0] > pa[0] else "R→L"
            elif pa and pb:
                screen_dir = "toward/away"

    events = []
    for e in world.d["events"]:
        if w0 <= e["f"] <= w1:
            ts = tm.screen_at(e["f"])
            events.append({"id": e["id"], "kind": e.get("kind", ""), "story_f": e["f"], "screen_f": round(ts, 1), "screen_s": round(ts / fps, 2)})
    key_t = min(next((round(e["screen_f"]) for e in events if e["kind"] == "contact"), len(frames) // 2), len(frames) - 1)
    out = pdir / "out" / shot["id"]
    out.mkdir(parents=True, exist_ok=True)
    versions = {f"camera/{shot['skill']}": cam_mod.VERSION, **{f"time/{n}": load_skill('time', n).VERSION for n, _ in time_skills}}
    (out / "track.json").write_text(json.dumps({"shot": shot["id"], "fps": fps, "frames": frames, "versions": versions}))
    rep = {"shot": shot["id"], "beat": shot.get("beat", ""), "role": shot.get("role", ""), "skill": shot["skill"],
           "story": [w0, w1], "screen_frames": tm.screen_frames, "duration": round(dur, 2), "fps": fps,
           "time": [fn.summary for _, fn in time_skills], "checks": rows, "events": events, "axis_side": axis_side,
           "screen_dir": screen_dir, "key_frames": [0, key_t, len(frames) - 1], "versions": versions,
           "focal": [frames[0]["focal"], frames[-1]["focal"]]}
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    md = [f"# {shot['id']} — {shot.get('beat', '')}", "",
          f"- story f{w0:.0f}–f{w1:.0f} → {tm.screen_frames} frames ({dur:.2f} s); camera `{shot['skill']}`; role {shot.get('role', '-')}"]
    md += [f"- time: {s}" for s in rep["time"]] + [f"- axis side {axis_side}, screen direction {screen_dir}", "", "## checks"]
    md += [f"{s} {m}" for s, m in rows] + ["", "## events (screen time)"] + [f"- {e['screen_s']:.2f} s {e['id']}" for e in events]
    (out / "report.md").write_text("\n".join(md) + "\n")
    record(f"compile {pdir.name}/{shot['id']}", inputs=[shot_path, pdir / "world.json"], outputs=[out / "track.json", out / "report.json"], checks=rows)
    return rep, out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        rep, out = compile_shot(p)
        print((out / "report.md").read_text())
