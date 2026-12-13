"""Auto coverage from a baked world's events, for any scene (fights, chases, prop gags), the way a director shoots
coverage before the edit: anchors, then for each key event an intent / action / reaction triplet, a run-up shot when the
actor travels into it, and an orbit on holds. Everything stays on one side of the world axis.
Usage: python3 tools/coverage.py projects/<p> [--side L] [--slowmo x3_contact,x7_contact]
(options are remembered in projects/<p>/coverage.json; `--slowmo ""` clears them)
Writes projects/<p>/shots/*.json, overwriting same-named generated shots only; never deletes. Generated shots that are no
longer produced are listed in shots/STALE.txt (the UI hides them) so a human can remove them."""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.world import World  # noqa: E402

CLIP = 9.5  # anchor wides are split to stay under the V2V clip limit


def main(pdir, side="L", slow=()):
    pdir = ROOT / pdir
    world = World.load(pdir / "world.json")
    fps, end = world.fps, world.d["frames"] - 1
    events = world.d["events"]
    ev = {e["id"]: e for e in events}
    vehicles = bool(world.vehicles)
    scale = 2.5 if vehicles else 1.0
    shots = []

    def add(sid, beat, role, skill, args, rng, time=None):
        s = {"id": sid, "beat": beat, "role": role, "skill": skill, "args": args, "range": rng, "generated": True}
        if time:
            s["time"] = time
        shots.append(s)

    keys = [e for e in events if e.get("kind") == "contact" and e.get("subject")]
    # anchors tiling the whole story: a locked-off master if the action stays put, a high trailing "drone" if it travels
    n = max(1, math.ceil(end / fps / CLIP))
    lead = world.axis[0]
    g = lambda s, sid: s["points"][sid].get("pelvis") or s["points"][sid]["centre"]  # noqa: E731
    for i in range(n):
        a, b = max(0, end * i / n - 12 * (i > 0)), min(end, end * (i + 1) / n + 12)
        travel = math.dist(g(world.state_at(a), lead), g(world.state_at(b), lead))
        if travel < 25:
            add(f"M{i + 1:02d}_master", f"anchor wide {i + 1}/{n}", "anchor", "master_wide", {"side": side}, [round(a), round(b)])
        else:
            add(f"M{i + 1:02d}_drone", f"travelling anchor {i + 1}/{n} ({travel:.0f} m)", "anchor", "follow",
                # alternate a chasing drone (28° down) with a near top-down one (68° down) so neighbouring chunks never jump-cut
                {"subject": lead, "mode": "trail", "distance": 30 if i % 2 == 0 else 12, "height": 16 if i % 2 == 0 else 30,
                 "focal_mm": 35 if i % 2 == 0 else 24, "side": side, "smooth_s": 1.5},
                [round(a), round(b)])
            shots[-1]["max_speed"] = 50
    # opening: push in on the first mover
    first = keys[0]["f"] if keys else end
    add("A01_opening", "opening", "orientation", "push_in", {"subject": world.axis[0], "azimuth": 165, "elevation": 6, "focal_mm": 35,
                                                          "from": {"fill": 0.35}, "to": {"fill": 0.6}}, [0, round(min(first, 4 * fps))])
    for e in events:
        if e.get("kind") == "hold" and e.get("dur", 0) > 0.5 * fps:
            add(f"H_{e['id']}", f"hold: {e['id']}", "intent", "orbit", {"side": side, "sweep": 35, "focal_mm": 35},
                [f"event:{e['id']}", f"event:{e['id']}+{e['dur']:.0f}"])
    for k, e in enumerate(keys):
        x = e["id"]
        prev_f = keys[k - 1]["f"] + 3 if k else 0
        label = e.get("label") or (f"{e.get('attack')}→{e.get('defense')}" if e.get("attack") else x)
        tag = x.replace("_contact", "")
        wind = ev.get(f"{tag}_windup")
        start = f"event:{wind['id']}-0.4s" if wind else f"event:{x}-1.0s"
        pr = f"{e['actor']},{e['subject']}" if e.get("actor") and e["subject"] in (*world.figures, *world.vehicles) else None
        if e.get("actor") in world.vehicles:  # a driver's intent is what's ahead of them: hood rig
            add(f"{tag}_1_intent", f"{tag} {label}: intent (driver's view)", "intent", "mount", {"subject": e["actor"], "preset": "hood"},
                [f"event:{x}-2.0s", f"event:{x}+0.3s"])
        else:
            add(f"{tag}_1_intent", f"{tag} {label}: intent", "intent", "two_shot", {"side": side, **({"pair": pr} if pr else {})}, [start, f"event:{x}+2"])
        time = [{"skill": "slow_mo", "args": {"at": f"event:{x}", "factor": 4, "before": 0.15, "after": 0.35}}] if x in slow else None
        add(f"{tag}_2_action", f"{tag} {label}: action", "action", "moment",
            {"at": f"event:{x}", "side": side,
             "mode": "profile" if (e.get("outcome") == "down" or e["subject"] not in world.figures) else "ots"},
            [f"event:{x}-0.5s", f"event:{x}+0.4s"], time)
        sub = e["subject"]
        scared = e.get("outcome") in ("miss", "near_miss", "prop")
        who = e.get("actor") if (scared or not (sub in world.figures or sub in world.vehicles)) else sub
        if who in world.vehicles:  # a car's reaction is its driver, through the windshield
            add(f"{tag}_3_react", f"{tag} {label}: reaction (driver)", "reaction", "mount", {"subject": who, "preset": "bumper_back"},
                [f"event:{x}", f"event:{x}+1.0s"])
        elif who:
            add(f"{tag}_3_react", f"{tag} {label}: reaction", "reaction", "closeup", {"who": who, "at": f"event:{x}", "side": side},
                [f"event:{x}", f"event:{x}+0.8s"])
        actor = e.get("actor")
        if actor:  # run-up: actor travels > 1.5 m in the 1.5 s before the event
            r0 = max(e["f"] - 1.5 * fps, prev_f)
            s0, s1 = world.state_at(r0), world.state_at(e["f"])
            g = lambda s: s["points"][actor].get("pelvis") or s["points"][actor]["centre"]  # noqa: E731
            if math.dist(g(s0), g(s1)) > 1.5 and e["f"] - r0 > 0.6 * fps:
                rig = {"mode": "ahead", "distance": 3.0, "ahead": 12, "height": 0.9, "focal_mm": 50} if actor in world.vehicles else \
                    {"mode": "pan", "distance": 4.5, "focal_mm": 28}
                if e.get("outcome") == "near_miss":  # the thing it just misses may sweep across the lens: a wipe, not a blocked view
                    rig["wipe_by"] = [e["subject"]]
                add(f"{tag}_0_runup", f"{tag} {label}: run-up", "action", "follow", {"subject": actor, "side": side, **rig},
                    [round(r0), f"event:{x}-3"])
    # vehicles: corners get a planted whip-pan from outside the turn; the pursuit gets rig coverage
    # turns closer than 2.5 s (a chicane, a lane change and back) are one manoeuvre: one shot, not two near-identical ones
    turns, groups = [e for e in events if e.get("kind") == "turn" and e.get("actor") == world.axis[0]], []
    for e in turns:
        if groups and e["f"] - groups[-1][-1]["f"] < 2.5 * fps:
            groups[-1].append(e)
        else:
            groups.append([e])
    for g in groups:
        a, b = g[0]["id"], g[-1]["id"]
        add(f"T_{a}", f"{g[0]['actor']} takes the corner" if len(g) == 1 else f"{g[0]['actor']} swerves ({len(g)} turns)", "action",
            "follow", {"subject": g[0]["actor"], "mode": "pan", "distance": 14, "height": 1.2, "focal_mm": 40, "side": side},
            [f"event:{a}-1.2s", f"event:{b}+1.0s"])
        shots[-1]["max_turn"] = 100  # a planted camera whipping round with a car through a corner is a whip-pan on purpose
        shots[-1]["shows_turn"] = True  # the subject visibly changes direction on screen: the edit may change screen direction here
    if vehicles and len(world.axis) == 2:
        a, b = world.axis
        for k, (who, preset, rng) in enumerate(((b, "hood", [0, round(min(end, 6 * fps))]),
                                                (a, "bumper_back", [round(end * 0.35), round(min(end, end * 0.35 + 4 * fps))]),
                                                (a, "door", [round(end * 0.6), round(min(end, end * 0.6 + 3 * fps))]),
                                                (b, "rear", [round(end * 0.7), end])), 1):
            add(f"R{k}_{who}_{preset}", f"rig: {preset} on {who}", "intent" if preset in ("hood", "rear") else "reaction", "mount",
                {"subject": who, "preset": preset}, rng)
            shots[-1]["max_speed"] = 60
    if vehicles:
        for s in shots:
            s["max_speed"] = max(s.get("max_speed", 0), 50)
    out = pdir / "shots"
    out.mkdir(exist_ok=True)
    made = {s["id"] for s in shots}
    for s in shots:
        f = out / f"{s['id']}.json"
        if f.exists() and not json.loads(f.read_text()).get("generated"):
            print(f"kept hand-edited {f.name}")
            continue
        f.write_text(json.dumps(s, ensure_ascii=False, indent=1))
    stale = sorted(f.stem for f in out.glob("*.json") if f.stem not in made and json.loads(f.read_text()).get("generated"))
    (out / "STALE.txt").write_text("\n".join(stale) + ("\n" if stale else ""))
    if stale:
        print(f"stale generated shots (not deleted): {stale}")
    print(f"{len(shots)} shots → {out.relative_to(ROOT)}")
    return shots


if __name__ == "__main__":
    a = sys.argv[1:]
    # the director's choices live in the project (coverage.json), so a plain re-run never silently drops them
    opt_f = Path(a[0]) / "coverage.json"
    opts = json.loads(opt_f.read_text()) if opt_f.exists() else {}
    if "--side" in a:
        opts["side"] = a[a.index("--side") + 1]
    if "--slowmo" in a:
        opts["slowmo"] = [x for x in a[a.index("--slowmo") + 1].split(",") if x]
    opt_f.write_text(json.dumps(opts, ensure_ascii=False, indent=1) + "\n")
    print(f"options {opts} (from {opt_f.name}; pass --side / --slowmo to change)")
    main(a[0], opts.get("side", "L"), tuple(opts.get("slowmo", ())))
