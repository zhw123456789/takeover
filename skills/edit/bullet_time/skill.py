"""bullet_time (from demo_freeze / demo_squeeze / demo_ambush): the cut's shot slows into an event, story time stops on it,
a camera that starts exactly on that shot's frozen frame swings round (and/or cranes down) while the world stands still,
then story time ramps back to normal speed. Two shots: <from>__S<n>bi (the lead-in, slowing) and S<n>_bullet_time (camera
skill `fixed` with drift/crane, time skill slow_mo with factor 0, camera_clock "screen")."""
import math

from core.mat import add, apply, ry, sub

VERSION = "0.1"
SUMMARY = "freeze on an event, the camera orbits and/or descends round the frozen moment, then time ramps back"
MOVES = {"orbit": (180, 0), "descend": (30, 35), "orbit_descend": (160, 30)}  # default sweep°, crane°
PARAMS = {
    "at": {"type": "event", "required": True, "help": "the event to freeze on (a hit, a jump, a crash)"},
    "from": {"type": "shot", "default": None, "help": "shot whose frozen frame the move starts from; default: the shot the cut shows just before the event"},
    "move": {"type": "choice", "choices": list(MOVES), "default": "orbit", "help": "orbit = swing round; descend = crane down; orbit_descend = both"},
    "sweep_deg": {"type": "number", "min": -360, "max": 360, "default": None, "help": "degrees to swing round (negative = the other way); default by move"},
    "crane_deg": {"type": "number", "min": 0, "max": 60, "default": None, "help": "degrees the camera drops in elevation; default by move"},
    "hold_s": {"type": "number", "min": 0.5, "max": 6, "default": 2.5, "help": "screen seconds time stands still"},
    "approach": {"type": "number", "min": 1, "max": 8, "default": 3, "help": "slow-motion factor going into and out of the freeze"},
    "lead_s": {"type": "number", "min": 0.1, "max": 2, "default": 0.6, "help": "story seconds of the source shot shown slowing into the freeze"},
    "after_s": {"type": "number", "min": 0.2, "max": 3, "default": 0.6, "help": "story seconds after the event while time ramps back to normal"},
    "clearance_m": {"type": "number", "min": 0.05, "max": 2, "default": 0.3, "help": "the moving camera must stay this far from walls, props and people"},
}
EXAMPLE = {"style": "bullet_time", "at": "event:near_miss_truck", "move": "orbit", "sweep_deg": 120}


def expand(a, C):
    w = C.t(a["at"])
    fps = C.fps
    lead, after = a["lead_s"] * fps, a["after_s"] * fps
    src = a["from"] or C.segs[C.seg_at(w - 0.01)]["shot"]
    if C.spec(src).get("style") == "bullet_time":
        raise ValueError(f"bullet_time: the shot before {a['at']} is already a bullet time; pick another event")
    r0, r1 = C.rep(src)["story"]
    a0 = max(r0, w - lead)
    if w > r1 + 0.5 or w - a0 < 4:
        raise ValueError(f"bullet_time: shot {src} does not cover the moment before {a['at']} (it runs story f{r0:.0f}–f{r1:.0f}); "
                         f"set 'from' to a shot that does")
    lead_in = {"skill": "slow_mo", "args": {"at": a["at"], "factor": a["approach"], "before": (w - a0) / fps * 0.5,
                                            "after": 0, "ramp": (w - a0) / fps * 0.5}}
    vin = C.variant(src, "bi", [lead_in], style="bullet_time", drop_time_at=w)
    fr = min(C.track(vin), key=lambda f: abs(f["w"] - w))
    sweep0, crane0 = MOVES[a["move"]]
    sweep = sweep0 if a["sweep_deg"] is None else a["sweep_deg"]
    crane = crane0 if a["crane_deg"] is None else a["crane_deg"]
    look, cam = fr["look"], fr["cam"]
    v = sub(cam, look)
    el = math.degrees(math.atan2(v[1], math.hypot(v[0], v[2])))
    if crane and el - crane < 3:  # never crane through the floor line: land at least 3° above the look point
        C.notes.append(f"bullet_time: crane {crane}° → {max(0.0, el - 3):.0f}° (the source camera is only {el:.0f}° above the action)")
        crane = max(0.0, el - 3)
    sweep, crane, dolly = fit_move(C, w, look, v, sweep, crane, a["clearance_m"])
    cam0 = add(look, apply(ry(sweep / 2), v))  # fixed swings -sweep/2 … +sweep/2 round cam0 → starts exactly on `cam`
    sid = f"S{C.index}_bullet_time"
    tail = min(after, C.end - w)
    C.write_shot({"id": sid, "beat": f"BULLET TIME · {a['move']} {sweep:.0f}° on {a['at']} (starts on {src}'s frozen frame)",
                  "role": "action", "skill": "fixed", "style": "bullet_time", "style_of": src,
                  "args": {"cam": [round(x, 4) for x in cam0], "look": look, "focal_mm": fr["focal"], "drift_deg": sweep,
                           "crane_deg": crane, "crane_pow": 1.0, "dolly": dolly},
                  "range": [round(w, 3), round(w + tail, 3)],
                  "time": [{"skill": "slow_mo", "args": {"at": a["at"], "factor": 0, "hold": a["hold_s"], "approach": a["approach"],
                                                         "before": 0, "after": round(tail / fps * 0.2, 3), "ramp": round(tail / fps * 0.6, 3)}}],
                  "camera_clock": "screen", "max_speed": 30, "max_turn": 200, "outside_ok": True})
    C.splice(a0, w + tail, [
        {"shot": vin, "in": round(a0, 3), "out": round(w, 3), "why": f"bullet time: slowing into {a['at']}", "style": "bullet_time"},
        {"shot": sid, "in": round(w, 3), "out": round(w + tail, 3), "why": f"bullet time: frozen on {a['at']}, {a['move']}, then back to speed",
         "style": "bullet_time"}])


def _orbit(look, v, sweep, crane, dolly, n=24):
    """Camera positions of the `fixed` skill's drift + crane + dolly move (same formula), sampled over the move."""
    cam0v = apply(ry(sweep / 2), v)
    out = []
    for k in range(n + 1):
        u = k / n
        e = u * u * (3 - 2 * u)
        q = apply(ry(sweep * (e - 0.5)), cam0v)
        if crane:
            d, hd = math.sqrt(sum(x * x for x in q)), math.hypot(q[0], q[2])
            el, az = math.atan2(q[1], hd) - math.radians(crane * e), math.atan2(q[0], q[2])
            q = (d * math.cos(el) * math.sin(az), d * math.sin(el), d * math.cos(el) * math.cos(az))
        out.append(add(look, tuple(x * (1 - dolly * e) for x in q)))
    return out


def fit_move(C, w, look, v, sweep, crane, lim):
    """Keep the requested move if the camera stays clear of the set and the (frozen) cast; otherwise try the other
    direction, then moving in closer (dolly), then a smaller swing. Returns (sweep, crane, dolly); notes what changed."""
    from core.compile import body_boxes
    from skills.camera.path.skill import _box_dist
    boxes = [b[1:] for b in C.world.static_boxes(skip=())] + [b[1:] for b in body_boxes(C.world, C.world.state_at(w))]
    inner = C.world.interior

    def room(sw, cr, do):
        pts = _orbit(look, v, sw, cr, do)
        r = min(_box_dist(p, lo, hi) for p in pts[1:] for lo, hi in boxes) if boxes else 9.0
        if inner:
            r = min(r, *(min(p[i] - inner[0][i], inner[1][i] - p[i]) for p in pts for i in range(3)))
        return r

    need = lim + 0.1
    if room(sweep, crane, 0.0) >= need:
        return sweep, crane, 0.0
    for k in (1.0, 0.75, 0.5, 0.33, 0.2):
        for do in (0.0, 0.35, 0.6):
            for sg in (1, -1):
                sw = sg * sweep * k
                if room(sw, crane, do) >= need:
                    C.notes.append(f"bullet_time: the requested {sweep:.0f}° move would hit the set; using {sw:.0f}°"
                                   + (f", moving {do * 100:.0f}% closer" if do else "") + " to stay clear")
                    return sw, crane, do
    C.notes.append(f"bullet_time: no orbit round this frame stays clear; kept {sweep:.0f}° (see the clearance check)")
    return sweep, crane, 0.0


def checks(a, C, timeline):
    from skills.camera.path.skill import clearance
    rows = []
    w = C.t(a["at"])
    sid = f"S{C.index}_bullet_time"
    seg = next((s for s in timeline if s["shot"] == sid), None)
    if not seg:
        return [("✗", f"the bullet-time shot {sid} is not in the cut; run apply again")]
    rep = C.rep(sid)
    frz = any("FREEZE" in t for t in rep["time"])
    rows.append(("✓" if frz else "✗", f"{a['at']} (story f{w:.1f}) freezes for {a['hold_s']} s on screen; segment plays {seg['screen_s']:.2f} s"))
    before = next((s for s in timeline if s["out"] == seg["in"]), None)
    if before:
        T0 = min(C.track(before["shot"]), key=lambda f: abs(f["w"] - w))
        T1 = C.track(sid)[0]
        d = sum((T0["cam"][i] - T1["cam"][i]) ** 2 for i in range(3)) ** 0.5
        rows.append(("✓" if d < 0.1 else "⚠", f"the move starts on {before['shot']}'s frozen frame (camera {d:.2f} m apart)"))
    frames = C.track(sid)
    cl = clearance(C.world, frames)
    worst = min(cl, key=lambda c: c["min"])
    lim = a["clearance_m"]
    rows.append(("✓" if worst["min"] >= lim else "✗", f"moving camera stays ≥ {lim} m from geometry: closest {worst['min']:.2f} m to "
                 f"{worst['min_what']} at screen f{worst['t']}" + ("" if worst["min"] >= lim else " → smaller sweep_deg, less crane, or another 'from' shot")))
    bad = [m for s, m in rep["checks"] if s == "✗"]
    rows += [("✗", f"{sid}: {m}") for m in bad[:3]]
    return rows
