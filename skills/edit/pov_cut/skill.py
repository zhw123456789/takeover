"""pov_cut: the classic three-shot point of view — someone looks → what they see, from where they are → back to them.
The looker shot is the project's reaction / close shot of `who` (written if there is none); the POV is a windscreen
(hood) mount for a vehicle, or a camera at the person's eyes aimed at the target."""
VERSION = "0.1"
SUMMARY = "who looks → what they see (from their eyes / windscreen) → back to them"
PARAMS = {
    "who": {"type": "string", "required": True, "help": "the subject who looks (a person or a vehicle's driver)"},
    "target": {"type": "string", "required": True, "help": "what they look at (a subject or object id)"},
    "at": {"type": "time", "required": True, "help": "the moment they see it (the POV starts here)"},
    "look_s": {"type": "number", "min": 0.3, "max": 3, "default": 0.7, "help": "story seconds on the looker before the POV"},
    "see_s": {"type": "number", "min": 0.3, "max": 4, "default": 1.0, "help": "story seconds of the POV"},
    "back_s": {"type": "number", "min": 0, "max": 3, "default": 0.6, "help": "story seconds back on the looker (0 = no return)"},
}
EXAMPLE = {"style": "pov_cut", "who": "police", "target": "runner", "at": "event:near_miss_truck-1s"}


def validate(a, world, pdir):
    from core.styles import StyleError
    cast = set(world.figures) | set(world.vehicles or [])
    if a["who"] not in cast:
        raise StyleError(f"pov_cut: 'who' must be one of {', '.join(sorted(cast))}; got {a['who']!r}")
    if a["target"] not in cast and a["target"] not in world.objects:
        raise StyleError(f"pov_cut: 'target' must be a subject ({', '.join(sorted(cast))}) or an object id; got {a['target']!r}")


def expand(a, C):
    from core.styles import covering, subjects_of
    from core.subjects import subject_point
    w = C.t(a["at"])
    t0, t2 = max(0.0, w - a["look_s"] * C.fps), min(C.end, w + a["see_s"] * C.fps)
    t3 = min(C.end, t2 + a["back_s"] * C.fps)
    who, veh = a["who"], a["who"] not in C.world.figures
    look = [s for s in covering(C, t0, t3) if who in subjects_of(C, s) and (C.rep(s)["role"] == "reaction" or C.spec(s)["skill"] == "closeup")]
    if look:
        L = look[0]
    else:
        L = f"S{C.index}_pov_looker"
        args, skill = ({"subject": who, "preset": "bumper_back"}, "mount") if veh else ({"who": who, "at": a["at"], "focal_mm": 50}, "closeup")
        C.write_shot({"id": L, "beat": f"POV · {who} looks", "role": "reaction", "skill": skill, "args": args,
                      "range": [round(t0, 3), round(t3, 3)], "time": [], "style": "pov_cut", "max_speed": 60, "max_turn": 200})
    V = f"S{C.index}_pov_{who}"
    if veh:
        spec = {"skill": "mount", "args": {"subject": who, "preset": "hood"}}
    else:
        st = C.world.state_at(w)
        eye = subject_point(C.world, st, who, "head")
        tg = subject_point(C.world, st, a["target"], "chest")
        d = [tg[i] - eye[i] for i in range(3)]
        n = sum(x * x for x in d) ** 0.5 or 1.0
        cam = [round(eye[i] + 0.25 * d[i] / n, 3) for i in range(3)]
        spec = {"skill": "fixed", "args": {"cam": cam, "look": [round(v, 3) for v in tg], "focal_mm": 32}}
    C.write_shot({"id": V, "beat": f"POV · what {who} sees: {a['target']}", "role": "action", **spec, "range": [round(w, 3), round(t2, 3)],
                  "time": [], "style": "pov_cut", "max_speed": 60, "max_turn": 200, "outside_ok": True})
    segs = [{"shot": L, "in": round(t0, 3), "out": w, "style": "pov_cut", "why": f"POV: {who} looks"},
            {"shot": V, "in": w, "out": round(t2, 3), "style": "pov_cut", "why": f"POV: what {who} sees ({a['target']})"}]
    if t3 > t2 + 3:
        segs.append({"shot": L, "in": round(t2, 3), "out": round(t3, 3), "style": "pov_cut", "why": f"POV: back on {who}"})
    C.splice(t0, t3, segs)


def checks(a, C, timeline):
    from core.styles import screen_pos
    from core.subjects import subject_point
    w = C.t(a["at"])
    i = next((k for k, s in enumerate(timeline) if abs(s["in"] - w) < 0.01 and s.get("style") == "pov_cut"), None)
    if not i:
        return [("✗", f"no POV shot at {a['at']}")]
    V = timeline[i]["shot"]
    fr = min(C.track(V), key=lambda f: abs(f["w"] - w))
    st = C.world.state_at(fr["w"])
    who = subject_point(C.world, st, a["who"], "head")
    d = sum((fr["cam"][k] - who[k]) ** 2 for k in range(3)) ** 0.5
    rows = [("✓" if d <= 3.0 else "⚠", f"POV camera {d:.2f} m from {a['who']} (it should sit where they are)")]
    p = screen_pos(C, V, w, a["target"])
    seen = p is not None and abs(p[0]) <= 0.9 and abs(p[1]) <= 0.9
    rows.append(("✓" if seen else "⚠", f"{a['target']} in the POV frame at ({p[0]:+.2f}, {p[1]:+.2f})" if p else f"{a['target']} is behind the POV camera"))
    order = [timeline[i - 1]["why"], timeline[i]["why"]] + ([timeline[i + 1]["why"]] if i + 1 < len(timeline) else [])
    rows.append(("✓" if "looks" in order[0] else "⚠", "looker → POV" + (" → back to the looker" if len(order) > 2 and "back on" in order[2] else "")))
    return rows
