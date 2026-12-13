"""oner (from demo_oner / demo_pathline): one unbroken take over a story range, flown by the `path` camera skill.
Give `points` (+ `aims`) yourself, or leave them out and an automatic arc is flown round the axis pair (radius, height,
turns), starting on the side with the most room. The path skill checks clearance to every wall, prop, body and blade."""
import math

VERSION = "0.1"
SUMMARY = "one unbroken take over a range: a camera flown along waypoints (path skill), no cuts inside"
PARAMS = {
    "range": {"type": "range", "default": None, "help": "[start, end] of the take; default the whole story"},
    "points": {"type": "list", "default": None,
               "help": "[[seconds, x, y, z], ...] waypoints (plain numbers are story SECONDS here, or \"event:..\" / \"f120\"); leave out for an automatic arc"},
    "aims": {"type": "list", "default": None, "help": "[[seconds, target], ...] target = [x,y,z] | \"ahead\" | \"hero\" | \"hero.head\" | \"pair:a,b\"; default the axis pair"},
    "radius": {"type": "number", "min": 1.0, "max": 30, "default": 3.0, "help": "automatic arc: metres from the pair"},
    "height": {"type": "number", "min": 0.3, "max": 30, "default": 1.7, "help": "automatic arc: camera height in metres"},
    "turns": {"type": "number", "min": -2, "max": 2, "default": 0.35, "help": "automatic arc: how far round the pair (1 = full circle)"},
    "focal": {"type": "number", "min": 10, "max": 135, "default": 24, "help": "lens in mm"},
    "bank": {"type": "number", "min": 0, "max": 1, "default": 0, "help": "lean into turns like a drone (0–1)"},
    "clearance_m": {"type": "number", "min": 0.05, "max": 2, "default": 0.3, "help": "minimum distance to any geometry on every frame"},
    "outside_ok": {"type": "bool", "default": False, "help": "true if the path deliberately leaves the indoor set (through a window)"},
    "max_speed": {"type": "number", "min": 1, "max": 60, "default": 16, "help": "camera speed limit m/s for the checks"},
}
EXAMPLE = {"style": "oner", "range": [0, "event:near_miss_truck+1s"], "radius": 9, "height": 4, "turns": 0.25, "outside_ok": True}


def _range(a, C):
    if a.get("range"):
        return C.t(a["range"][0]), C.t(a["range"][1])
    return 0.0, C.end


def auto_points(a, C, w0, w1):
    """An arc round the moving pair, one waypoint per story second; start angle = the one with the most room."""
    from skills.camera.path.skill import _box_dist
    statics = C.world.static_boxes()
    n = max(3, int((w1 - w0) / C.fps) + 1)
    ws = [w0 + (w1 - w0) * k / (n - 1) for k in range(n)]
    cs = [C.pair_centre(w) for w in ws]
    best = None
    for k in range(16):
        a0 = k * 22.5
        pts = []
        for j, (w, c) in enumerate(zip(ws, cs)):
            ang = math.radians(a0 + 360 * a["turns"] * j / (n - 1))
            pts.append((w, (c[0] + a["radius"] * math.sin(ang), a["height"], c[2] + a["radius"] * math.cos(ang))))
        room = min(_box_dist(p, lo, hi) for _, p in pts for _, lo, hi in statics) if statics else 9.0
        if C.world.interior:
            lo, hi = C.world.interior
            room = min(room, *(min(p[i] - lo[i], hi[i] - p[i]) for _, p in pts for i in (0, 2)))
        if best is None or room > best[0] + 1e-6:
            best = (room, pts)
    return [[round(w / C.fps, 3), *[round(v, 3) for v in p]] for w, p in best[1]]


def expand(a, C):
    w0, w1 = _range(a, C)
    pts = a["points"] or auto_points(a, C, w0, w1)
    axis = list(C.world.axis)
    aims = a["aims"] or [[round(w0 / C.fps, 3), f"pair:{axis[0]},{axis[1]}" if len(axis) >= 2 else axis[0]]]
    sid = f"S{C.index}_oner"
    C.write_shot({"id": sid, "beat": f"ONE TAKE · story f{w0:.0f}–f{w1:.0f}", "role": "anchor", "skill": "path", "style": "oner",
                  "args": {"points": pts, "aims": aims, "focal": a["focal"], "bank": a["bank"], "clearance_m": a["clearance_m"]},
                  "range": [round(w0, 3), round(w1, 3)], "time": [], "outside_ok": a["outside_ok"],
                  "max_speed": a["max_speed"], "max_turn": 140})
    C.splice(w0, w1, [{"shot": sid, "in": round(w0, 3), "out": round(w1, 3), "why": "one take: no cut, the camera carries the scene",
                       "style": "oner"}])


def checks(a, C, timeline):
    w0, w1 = _range(a, C)
    sid = f"S{C.index}_oner"
    rows = []
    inside = [s for s in timeline if s["out"] > w0 + 0.5 and s["in"] < w1 - 0.5]
    ok = len(inside) >= 1 and all(s["shot"].startswith(sid) for s in inside)
    rows.append(("✓" if ok else "✗", f"story f{w0:.0f}–f{w1:.0f} plays as one take ({sum(s['screen_s'] for s in inside):.1f} s on screen)"
                 if ok else f"the one-take range is cut by other shots: {[s['shot'] for s in inside]} → put oner after styles that cut inside it"))
    rep = C.rep(sid)
    for s, m in rep["checks"]:
        if "clearance" in m or "passes through" in m or "camera inside" in m or "outside the set" in m:
            rows.append((s, m + ("" if s != "✗" else " → raise height / shrink radius or move the waypoints away from it")))
    vis = [(s, m) for s, m in rep["checks"] if "visible" in m or "out of frame" in m or "hidden" in m]
    seen = sum(1 for s, _ in vis if s == "✓")
    rows.append(("✓" if seen == len(vis) else "⚠", f"{seen}/{len(vis)} contacts inside the take are visible on their frame"))
    return rows
