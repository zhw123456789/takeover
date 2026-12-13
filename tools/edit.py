"""Edit layer: an automatic rough cut from compiled coverage, continuity checks, and the animatic.

python3 tools/edit.py projects/<p> cut         write edit.json (rough cut) unless a hand-edited one exists (use --force)
python3 tools/edit.py projects/<p> check       continuity + pacing report (edit_report.md, verify entry)
python3 tools/edit.py projects/<p> animatic    render the cut's frames and encode out/edit/animatic.mp4

edit.json = {"target_asl": s, "segments": [{"shot": id, "in": story_f, "out": story_f, "why": "..."}]}
Segments are in story time and must tile the story without gaps or overlaps; each shot's own time skills (slow_mo)
decide how long its segment plays on screen. Cutting is done the editor's way: cut on action (into the action shot a
few frames before contact), hold the anchor wide between beats, reaction after the hit."""
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.runtime import BLENDER  # noqa: E402
from verify.log import record  # noqa: E402

PRE = 4  # cut into the action this many story frames before contact


def load(pdir, skip_styled=False):
    """skip_styled: leave out shots written by an edit style (skills/edit, "style" key) so the automatic rough cut never
    picks them up on its own."""
    stale = set((pdir / "shots/STALE.txt").read_text().split()) if (pdir / "shots/STALE.txt").exists() else set()
    shots = {}
    for p in sorted((pdir / "shots").glob("*.json")):
        if p.stem in stale or not (pdir / "out" / p.stem / "report.json").exists():
            continue
        spec = json.loads(p.read_text())
        if skip_styled and spec.get("style"):
            continue
        shots[p.stem] = {"spec": spec, "rep": json.loads((pdir / "out" / p.stem / "report.json").read_text())}
    return shots


def cut(pdir, force=False, pace=None, pre=None, out=None):
    """pace / pre / out (opt-in, used by the cut_on_action edit style): target average shot length in seconds, story
    frames to cut in before contact (default PRE), and where to write the cut (default edit.json). Unset = unchanged."""
    pre = PRE if pre is None else pre
    ef = pdir / "edit.json"
    prev = json.loads(ef.read_text()) if ef.exists() else {}
    if out is None and ef.exists() and not prev.get("generated") and not force:
        print("edit.json was hand-edited; keeping it (use --force to regenerate)")
        return json.loads(ef.read_text())
    world = json.loads((pdir / "world.json").read_text())
    fps, end = world["fps"], world["frames"] - 1
    shots = load(pdir, skip_styled=True)
    by_role = lambda role: [s for s in shots.values() if s["rep"]["role"] == role]  # noqa: E731
    keys = [e for e in world["events"] if e.get("kind") == "contact" and e.get("subject")]
    anchors = sorted(by_role("anchor"), key=lambda s: s["rep"]["story"][0])

    def covering(cands, a, b):
        c = [s for s in cands if s["rep"]["story"][0] <= a + 0.5 and s["rep"]["story"][1] >= b - 0.5]
        return min(c, key=lambda s: sum(1 for x, _ in s["rep"]["checks"] if x in ("✗", "⚠"))) if c else None

    pace = pace or (prev.get("target_asl") if prev.get("pace_set") else None)  # the director (or Claude via {"op":"pace"}) chose a pace
    tgt_s = pace or (1.6 if not world.get("vehicles") else 1.8)
    tgt = tgt_s * fps
    used = {}
    last_anchor = [0.0]

    def fill(a, b, why):  # story [a, b): rotate through coverage in ~1.5× target-length chunks, anchors every ~6 s
        out = []
        t = a
        pool = [x for x in shots.values() if x["rep"]["role"] not in ("action", "reaction") or x["spec"]["skill"] == "mount"]
        while t < b - 0.5:
            hi = min(b, t + 1.5 * tgt)
            if b - hi < 0.6 * tgt:
                hi = b
            c = [x for x in pool if x["rep"]["story"][0] <= t + 0.5 and x["rep"]["story"][1] >= hi - 0.5]
            if not c:  # nothing spans the whole chunk: take what covers the start, as far as it goes
                c = [x for x in pool if x["rep"]["story"][0] <= t + 0.5 and x["rep"]["story"][1] > t + 6]
                if not c:
                    c = [max(shots.values(), key=lambda x: min(x["rep"]["story"][1], b) - max(x["rep"]["story"][0], t))]
                hi = min(hi, max(x["rep"]["story"][1] for x in c))
            prev = out[-1]["shot"] if out else (segs[-1]["shot"] if segs else None)
            need_anchor = (t - last_anchor[0]) / fps > 6
            def rank(x):
                r = x["rep"]
                bad = sum(1 for k, _ in r["checks"] if k in ("✗", "⚠"))
                return ((r["shot"] == prev) * 10 + (need_anchor and r["role"] != "anchor") * 5 + used.get(r["shot"], 0) * 2 + bad
                        - (r["role"] == "anchor") * 0.5)
            pick = min(c, key=rank)
            used[pick["rep"]["shot"]] = used.get(pick["rep"]["shot"], 0) + 1
            if pick["rep"]["role"] == "anchor":
                last_anchor[0] = hi
            out.append({"shot": pick["rep"]["shot"], "in": round(t, 1), "out": round(hi, 1), "why": why if pick["rep"]["role"] == "anchor" else "coverage: vary the angle"})
            t = hi
        return out

    segs, t = [], 0.0
    # turns with a corner shot are beats too
    for e in world["events"]:
        if e.get("kind") == "turn" and f"T_{e['id']}" in shots:
            keys.append({**e, "_turn": True})
    keys.sort(key=lambda e: e["f"])
    opening = by_role("orientation")
    if opening:
        o = opening[0]["rep"]
        hi = min(o["story"][1], keys[0]["f"] - 1.0 * fps if keys else o["story"][1])
        segs.append({"shot": o["shot"], "in": 0.0, "out": round(hi, 1), "why": "opening: who and where"})
        t = hi
    holds = [s for s in by_role("intent") if s["spec"]["skill"] == "orbit"]
    for e in keys:
        if e.get("_turn"):
            T = shots[f"T_{e['id']}"]["rep"]
            if T["story"][0] > t + 1:
                segs += fill(t, T["story"][0], "anchor between beats")
                t = T["story"][0]
            if T["story"][1] > t + 6:
                segs.append({"shot": T["shot"], "in": round(t, 1), "out": round(T["story"][1], 1), "why": "the corner: planted pan, let it whip past"})
                t = T["story"][1]
            continue
        tag = e["id"].replace("_contact", "")
        intent, action, react = (shots.get(f"{tag}_{k}") for k in ("1_intent", "2_action", "3_react"))
        key_beat = bool(e.get("label")) or e.get("outcome") in ("hit", "down", "prop", "near_miss") or bool(action and action["spec"].get("time"))
        if not key_beat:  # ordinary exchange: let it play in one shot (the two-shot), no triplet
            action = react = None
        runup = shots.get(f"{tag}_0_runup")
        c = e["f"]
        start_intent = intent["rep"]["story"][0] if intent else c - fps
        for h in holds:  # stand-offs before this beat
            if t <= h["rep"]["story"][0] < start_intent:
                if h["rep"]["story"][0] > t + 1:
                    segs += fill(t, h["rep"]["story"][0], "anchor: keep the geography")
                segs.append({"shot": h["rep"]["shot"], "in": h["rep"]["story"][0], "out": h["rep"]["story"][1], "why": "hold: tension before the clash"})
                t = h["rep"]["story"][1]
        if runup and runup["rep"]["story"][0] >= t - 0.5:
            if runup["rep"]["story"][0] > t + 1:
                segs += fill(t, runup["rep"]["story"][0], "anchor between beats")
                t = runup["rep"]["story"][0]
            hi = min(runup["rep"]["story"][1], c - pre - 6)
            if hi > t + 6:
                segs.append({"shot": runup["rep"]["shot"], "in": round(t, 1), "out": round(hi, 1), "why": "run-up: carry the energy in"})
                t = hi
        if intent and intent["rep"]["story"][1] > t + 4:
            a = max(t, intent["rep"]["story"][0])
            if a > t + 1:
                segs += fill(t, a, "anchor between beats")
            hi = c - pre if action else min(intent["rep"]["story"][1], c + 0.5 * fps)
            if hi > a + 3:
                segs.append({"shot": intent["rep"]["shot"], "in": round(a, 1), "out": round(hi, 1), "why": "intent: show what's about to happen"})
                t = hi
        elif c - pre > t + 1:
            segs += fill(t, c - pre, "anchor between beats")
            t = c - pre
        if action:
            hi = min(action["rep"]["story"][1], c + 0.35 * fps)
            segs.append({"shot": action["rep"]["shot"], "in": round(max(t, action["rep"]["story"][0]), 1), "out": round(hi, 1),
                         "why": "action: cut on action into the hit"})
            t = hi
        if react and react["rep"]["story"][1] > t + 4:
            hi = react["rep"]["story"][1]
            segs.append({"shot": react["rep"]["shot"], "in": round(max(t, react["rep"]["story"][0]), 1), "out": round(hi, 1),
                         "why": "reaction: let it land"})
            t = hi
    if t < end - 1:
        segs += fill(t, end, "anchor: the aftermath")
    # make segments contiguous and drop slivers (< 4 frames) by merging into the previous one
    clean = []
    for s in segs:
        if clean:
            s["in"] = clean[-1]["out"]
        if s["out"] - s["in"] < 4 and clean:
            if shots[clean[-1]["shot"]]["rep"]["story"][1] >= s["out"] - 0.5:  # the previous shot still covers it: absorb
                clean[-1]["out"] = s["out"]
                continue
            # it doesn't: start this shot earlier instead (as far as it covers), so no segment runs past its shot
            a = max(shots[s["shot"]]["rep"]["story"][0], s["out"] - 6, clean[-1]["in"] + 4)
            if a < s["in"]:
                clean[-1]["out"] = s["in"] = round(a, 1)
        clean.append(s)
    clean = polish(pdir, shots, clean, anchors, fps)
    ed = {"generated": True, "target_asl": tgt_s, "segments": clean, **({"pace_set": True} if pace else {})}
    ef = Path(out) if out else ef
    ef.write_text(json.dumps(ed, ensure_ascii=False, indent=1))
    print(f"rough cut: {len(clean)} segments → {ef.relative_to(ROOT) if ef.resolve().is_relative_to(ROOT) else ef}")
    return ed


_mid = {}


def view(pdir, sid, w, cam=False):
    """Camera direction + lens of a shot near story frame w (and its position if cam=True)."""
    if sid not in _mid:
        _mid[sid] = json.loads((pdir / "out" / sid / "track.json").read_text())["frames"]
    fr = min(_mid[sid], key=lambda f: abs(f["w"] - w))
    out = [fr["look"][i] - fr["cam"][i] for i in range(3)], fr["focal"]
    return out + (fr["cam"],) if cam else out


def seamless(pdir, a, b):
    """Two shots of the same move (e.g. consecutive chunks of one drone rig): at the cut the camera is in the same
    place with the same lens, so the join is invisible. Not a cut, so not a jump cut."""
    da, fa, ca = view(pdir, a["shot"], a["out"], cam=True)
    db, fb, cb = view(pdir, b["shot"], b["in"], cam=True)
    cosang = sum(x * y for x, y in zip(da, db)) / (math.hypot(*da) * math.hypot(*db))
    return math.dist(ca, cb) < 1.0 and abs(fa - fb) < 1 and cosang > math.cos(math.radians(3))


def jump(pdir, a, b):
    if seamless(pdir, a, b):
        return False
    da, fa = view(pdir, a["shot"], a["out"])
    db, fb = view(pdir, b["shot"], b["in"])
    cosang = sum(x * y for x, y in zip(da, db)) / (math.hypot(*da) * math.hypot(*db))
    size = (fb / math.hypot(*db)) / (fa / math.hypot(*da))  # apparent size ∝ focal / distance to what we look at
    return math.degrees(math.acos(max(-1, min(1, cosang)))) < 30 and 0.67 < size < 1.5 and a["shot"] != b["shot"]


def polish(pdir, shots, segs, anchors, fps, min_len=12, max_gap=8.0):
    """Editor passes: merge slivers, remove jump cuts, re-anchor long stretches."""
    def covers(sid, a, b):
        r = shots[sid]["rep"]["story"]
        return r[0] <= a + 0.5 and r[1] >= b - 0.5
    changed = True
    while changed:
        changed = False
        for i in range(1, len(segs)):
            a, b = segs[i - 1], segs[i]
            short = b["out"] - b["in"] < min_len
            if (short or jump(pdir, a, b)) and covers(a["shot"], a["in"], b["out"]):
                a["out"] = b["out"]
                a["why"] += " (held through: " + ("too short to cut" if short else "avoids a jump cut") + ")"
                del segs[i]
                changed = True
                break
            if (short or jump(pdir, a, b)) and covers(b["shot"], a["in"], b["out"]):
                b["in"] = a["in"]
                b["why"] += " (starts earlier: " + ("too short to cut" if short else "avoids a jump cut") + ")"
                del segs[i - 1]
                changed = True
                break
    # jump cuts / line crossings that can't be merged: swap the lead-in shot for an anchor wide
    def side(sid):
        return shots[sid]["rep"]["axis_side"]
    for i in range(1, len(segs)):
        a, b = segs[i - 1], segs[i]
        roles = {shots[a["shot"]]["rep"]["role"], shots[b["shot"]]["rep"]["role"]}
        crosses = side(a["shot"]) and side(b["shot"]) and side(a["shot"]) != side(b["shot"]) and not (roles & {"anchor", "reaction"})
        if (jump(pdir, a, b) or crosses) and shots[a["shot"]]["rep"]["role"] not in ("anchor", "orientation"):
            anc = next((x["rep"]["shot"] for x in anchors if covers(x["rep"]["shot"], a["in"], a["out"])), None)
            if anc and not jump(pdir, {**a, "shot": anc}, b):
                segs[i - 1] = {**a, "shot": anc, "why": f"anchor instead of {a['shot']} ({'jump cut' if not crosses else 'it crossed the line'})"}
    # anchor frequency: break long stretches by swapping the longest intent segment for an anchor wide
    for _ in range(6):
        run, worst = [], None
        for i, sg in enumerate(segs):
            role = shots[sg["shot"]]["rep"]["role"]
            if role in ("anchor", "orientation"):
                run = []
                continue
            run.append(i)
            dur = sum(segs[j]["out"] - segs[j]["in"] for j in run) / fps
            if dur > max_gap:
                worst = list(run)
                break
        if not worst:
            break
        cands = [j for j in worst if shots[segs[j]["shot"]]["rep"]["role"] == "intent"] or worst
        j = max(cands, key=lambda j: segs[j]["out"] - segs[j]["in"])
        anc = next((x["rep"]["shot"] for x in anchors if covers(x["rep"]["shot"], segs[j]["in"], segs[j]["out"])), None)
        if not anc:
            break
        segs[j] = {**segs[j], "shot": anc, "why": "anchor: re-establish the geography"}
    # neighbouring segments of the same shot are one segment
    merged = []
    for sg in segs:
        if merged and merged[-1]["shot"] == sg["shot"]:
            merged[-1]["out"] = sg["out"]
        else:
            merged.append(sg)
    return merged


def screen_len(track, a, b):
    return sum(1 for fr in track["frames"] if a <= fr["w"] < b)


def check(pdir):
    world = json.loads((pdir / "world.json").read_text())
    fps = world["fps"]
    ed = json.loads((pdir / "edit.json").read_text())
    shots = load(pdir)
    rows, timeline = [], []
    segs = ed["segments"]
    # coverage of the story
    holes = [(a["out"], b["in"]) for a, b in zip(segs, segs[1:]) if abs(a["out"] - b["in"]) > 0.5]
    rows.append(("✓" if not holes else "✗", "segments tile the story" if not holes else f"gaps/overlaps at {holes[:3]}"))
    total = 0
    for i, s in enumerate(segs):
        sh = shots.get(s["shot"])
        if not sh:
            rows.append(("✗", f"segment {i + 1}: shot {s['shot']} missing or stale"))
            continue
        r0, r1 = sh["rep"]["story"]
        if s["in"] < r0 - 0.5 or s["out"] > r1 + 0.5:
            rows.append(("✗", f"segment {i + 1} {s['shot']}: story f{s['in']:.0f}–f{s['out']:.0f} outside the shot (f{r0:.0f}–f{r1:.0f})"))
        tr = json.loads((pdir / "out" / s["shot"] / "track.json").read_text())
        n = screen_len(tr, s["in"], s["out"])
        mid = next((fr for fr in tr["frames"] if fr["w"] >= (s["in"] + s["out"]) / 2), tr["frames"][-1])
        timeline.append({**s, "screen_frames": n, "screen_s": round(n / fps, 2), "role": sh["rep"]["role"], "skill": sh["rep"]["skill"],
                         "axis_side": sh["rep"]["axis_side"], "screen_dir": sh["rep"]["screen_dir"], "start_s": round(total / fps, 2),
                         "shows_turn": bool(sh["spec"].get("shows_turn")),
                         "cam": mid["cam"], "look": mid["look"], "focal": mid["focal"],
                         "flags": [m for x, m in sh["rep"]["checks"] if x in ("✗", "⚠")]})
        total += n
        if n / fps > 10:
            rows.append(("⚠", f"segment {i + 1} {s['shot']}: {n / fps:.1f} s on screen, over the 10 s V2V clip limit"))
    # continuity between neighbours
    for a, b in zip(timeline, timeline[1:]):
        pair = f"{a['shot']} → {b['shot']} @ {b['start_s']:.2f} s"
        neutral = {"anchor", "reaction"}
        if a.get("style") == b.get("style") == "cctv_jump":  # surveillance jump cuts are the point of the style (skills/edit)
            rows.append(("ℹ", f"cctv jump between security cameras (by design): {pair}"))
            continue
        if a["axis_side"] and b["axis_side"] and a["axis_side"] != b["axis_side"] and not ({a["role"], b["role"]} & neutral) and b["skill"] != "mount":
            rows.append(("⚠", f"crosses the line: {pair} (axis {a['axis_side']}→{b['axis_side']})"))
        if world.get("vehicles") and a["screen_dir"] in ("L→R", "R→L") and b["screen_dir"] in ("L→R", "R→L") and a["screen_dir"] != b["screen_dir"]:
            if a["shows_turn"] or b["shows_turn"]:  # the audience watches it turn, so the new direction is motivated
                rows.append(("ℹ", f"screen direction changes {a['screen_dir']}→{b['screen_dir']} on a visible turn: {pair}"))
            else:
                rows.append(("⚠", f"screen direction flips {a['screen_dir']}→{b['screen_dir']}: {pair}"))
        da = [a["look"][i] - a["cam"][i] for i in range(3)]
        db = [b["look"][i] - b["cam"][i] for i in range(3)]
        cosang = sum(x * y for x, y in zip(da, db)) / (math.hypot(*da) * math.hypot(*db))
        ang = math.degrees(math.acos(max(-1, min(1, cosang))))
        size = (b["focal"] / math.hypot(*db)) / (a["focal"] / math.hypot(*da))
        if ang < 30 and 0.67 < size < 1.5 and a["shot"] != b["shot"] and not seamless(pdir, a, b):
            rows.append(("⚠", f"jump cut (angle {ang:.0f}° < 30°, shot size ×{size:.2f}): {pair}"))
    asl = total / fps / max(len(timeline), 1)
    tgt = ed.get("target_asl", 2.5)
    rows.append(("✓" if 0.6 * tgt <= asl <= 1.6 * tgt else "⚠", f"average shot length {asl:.2f} s (target {tgt} s), {len(timeline)} shots, {total / fps:.1f} s"))
    gap = 0.0
    worst = 0.0
    for s in timeline:
        if s["role"] in ("anchor", "orientation"):
            gap = 0.0
        else:
            gap += s["screen_s"]
            worst = max(worst, gap)
    rows.append(("✓" if worst <= 8 else "⚠", f"longest stretch without a wide/anchor: {worst:.1f} s (≤ 8 s keeps the geography)"))
    flagged = [s["shot"] for s in timeline if s["flags"]]
    rows.append(("✓" if not flagged else "⚠", "every cut shot passes its own checks" if not flagged else f"cut uses flagged shots: {flagged}"))
    (pdir / "edit_timeline.json").write_text(json.dumps({"fps": fps, "total_frames": total, "segments": timeline}, ensure_ascii=False, indent=1))
    md = [f"# edit: {pdir.name}", "", f"{len(timeline)} segments, {total / fps:.1f} s on screen", "", "## checks"] + [f"{a} {m}" for a, m in rows]
    md += ["", "## timeline"] + [f"- {s['start_s']:6.2f} s  {s['screen_s']:4.2f} s  {s['shot']:<28} {s['role']:<11} {s['why'] if 'why' in s else ''}" for s in timeline]
    (pdir / "edit_report.md").write_text("\n".join(md) + "\n")
    record(f"edit check {pdir.name}", inputs=[pdir / "edit.json"], outputs=[pdir / "edit_timeline.json", pdir / "edit_report.md"], checks=rows)
    return rows, timeline


def animatic(pdir, res="640x360", samples="12"):
    edit = json.loads((pdir / "edit.json").read_text())
    if edit.get("styles") or any(s.get("split") or s.get("transitions") or s.get("grade") for s in edit["segments"]):
        # Styled projects must render both cameras, including slide-in frames.
        from tools.director import cmd_sample
        result = cmd_sample(pdir, ["--name", "studio", "--res", res, "--samples", str(samples)],
                            output=pdir / "out/edit/animatic.mp4")
        if result:
            raise SystemExit(result)
        return
    rows, timeline = check(pdir)
    world = json.loads((pdir / "world.json").read_text())
    jobs, order = [], []
    for s in timeline:
        tr = json.loads((pdir / "out" / s["shot"] / "track.json").read_text())
        ts = [fr["t"] for fr in tr["frames"] if s["in"] <= fr["w"] < s["out"]]
        jobs.append({"track": str(pdir / "out" / s["shot"] / "track.json"), "out": str(pdir / "out" / s["shot"] / "frames"), "frames": ts})
        order += [(pdir / "out" / s["shot"] / "frames" / f"{t:06d}.png") for t in ts]
    from core.world import World
    wr = pdir / "world_render.json"
    wr.write_text(json.dumps(World.load(pdir / "world.json").render_world()))
    jf = pdir / "out" / "render_edit.json"
    w, h = (int(v) for v in res.split("x"))
    jf.write_text(json.dumps({"world": str(wr), "res": [w, h], "samples": int(samples), "jobs": jobs}))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1",
                        "-P", str(ROOT / "backends/blender/batch.py"), "--", str(jf)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stdout[-1500:] + r.stderr[-1500:])
    from tools.demo_grid import fresh
    seq = fresh(pdir / "out" / "edit" / "seq")
    missing = [p for p in order if not p.exists()]
    if missing or not order:
        raise SystemExit("No complete frame sequence to encode")
    for i, p in enumerate(order):
        shutil.copyfile(p, seq / f"{i:06d}.png")
    mp4 = pdir / "out" / "edit" / "animatic.mp4"
    e = subprocess.run(["swift", str(ROOT / "tools/frames2mp4.swift"), str(seq), str(mp4), str(world["fps"])], capture_output=True, text=True)
    rows2 = [("✓" if not missing else "✗", f"{len(order) - len(missing)}/{len(order)} animatic frames"),
             ("✓" if e.returncode == 0 and mp4.exists() else "✗", f"{mp4.relative_to(ROOT)} ({len(order) / world['fps']:.1f} s) {e.stderr[-200:] if e.returncode else ''}")]
    record(f"animatic {pdir.name}", inputs=[pdir / "edit.json"], outputs=[mp4], checks=rows2)
    for a, m in rows2:
        print(a, m)
    if e.returncode or not mp4.is_file():
        raise SystemExit("MP4 encoding failed")


if __name__ == "__main__":
    pdir = ROOT / sys.argv[1]
    cmd = sys.argv[2]
    if cmd == "cut":
        cut(pdir, "--force" in sys.argv)
        rows, _ = check(pdir)
    elif cmd == "check":
        rows, _ = check(pdir)
    elif cmd == "animatic":
        animatic(pdir)
        sys.exit(0)
    print((pdir / "edit_report.md").read_text())
