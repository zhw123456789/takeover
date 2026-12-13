"""cctv_jump (from demo_cctv / demo_cctv2): the range is seen only through fixed high-corner security cameras, jump-cutting
between them on a fixed beat, every picture with a CCTV look and HUD (camera name, wall clock, frame counter, REC).
Shots S<n>_cctv_<k> (camera skill `fixed`); the segments carry "style": "cctv_jump" + "hud" so the preview / animatic
post-pass draws the HUD (tools/demo_cctv.py cctv_look + hud)."""
VERSION = "0.1"
SUMMARY = "fixed security cameras with a timecode HUD, jump-cutting between them on a beat"
PARAMS = {
    "range": {"type": "range", "default": None, "help": "[start, end] seen through the cameras; default the whole story"},
    "cams": {"type": "any", "default": 4,
             "help": "a number 2–6 (cameras placed in the top corners automatically) or a list of {\"cam\": [x,y,z], \"look\": [x,y,z] (optional), \"label\": \"CAM 01 · door\"}"},
    "every_s": {"type": "number", "min": 0.3, "max": 6, "default": 1.0, "help": "seconds between jumps (story time)"},
    "focal": {"type": "number", "min": 8, "max": 50, "default": 17, "help": "lens in mm (security cameras are wide)"},
    "clock": {"type": "string", "default": "23:41:07", "help": "wall-clock time on the HUD at the start of the story (HH:MM:SS)"},
    "date": {"type": "string", "default": "2026-12-11", "help": "date on the HUD"},
}
EXAMPLE = {"style": "cctv_jump", "range": ["event:runner_turn1-1s", "event:police_turn1+1s"], "cams": 3, "every_s": 1.2}
NAMES = ["entrance", "far corner", "back wall", "side wall", "gallery", "bar"]
NAMES_OUT = ["street pole", "shop front", "corner", "lamp post", "bus stop", "rooftop"]


def validate(a, world, pdir):
    from core.styles import StyleError
    c = a["cams"]
    if isinstance(c, bool) or not (isinstance(c, int) and 2 <= c <= 6 or isinstance(c, list) and len(c) >= 2):
        raise StyleError(f"cctv_jump: 'cams' must be a number from 2 to 6 or a list of at least 2 cameras, got {c!r}")
    if isinstance(c, list):
        for k, x in enumerate(c):
            if not (isinstance(x, dict) and isinstance(x.get("cam"), list) and len(x["cam"]) == 3):
                raise StyleError(f"cctv_jump: camera {k + 1} must look like {{\"cam\": [x, y, z], \"label\": \"CAM 0{k + 1}\"}}, got {x!r}")
    parts = a["clock"].split(":")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise StyleError(f"cctv_jump: 'clock' must be HH:MM:SS like \"23:41:07\", got {a['clock']!r}")


def _range(a, C):
    return (C.t(a["range"][0]), C.t(a["range"][1])) if a.get("range") else (0.0, C.end)


def placements(a, C, w0, w1):
    n = 6
    cs = [C.pair_centre(w0 + (w1 - w0) * k / (n - 1)) for k in range(n)]
    centre = [sum(c[i] for c in cs) / n for i in range(3)]
    if not C.world.interior:  # outdoors the average of a path round a corner can sit inside a block: use the nearest real point
        centre = list(min(cs, key=lambda c: (c[0] - centre[0]) ** 2 + (c[2] - centre[2]) ** 2))
    centre[1] = 0.9
    if isinstance(a["cams"], list):
        return [(x.get("label") or f"CAM {k + 1:02d}", x["cam"], x.get("look") or centre) for k, x in enumerate(a["cams"])]
    if C.world.interior:  # top corners, just under the ceiling (or 3.5 m up in a tall hall), then mid-walls
        lo, hi = C.world.interior
        y, m = min(hi[1] - 0.4, lo[1] + 3.5), 0.45
        spots = [(lo[0] + m, lo[2] + m), (hi[0] - m, hi[2] - m), (hi[0] - m, lo[2] + m), (lo[0] + m, hi[2] - m),
                 ((lo[0] + hi[0]) / 2, lo[2] + m), ((lo[0] + hi[0]) / 2, hi[2] - m)]
        pos = [[x, y, z] for x, z in spots]
    else:  # outdoors: wall / pole mounts round the action, clear of buildings, with a line of sight, spread out
        pos = outdoor_spots(C, centre, a["cams"])
    out = []
    for k in range(a["cams"]):
        p = pos[k]
        look = [centre[0] + (p[0] - centre[0]) * 0.08, centre[1], centre[2] + (p[2] - centre[2]) * 0.08]
        out.append((f"CAM {k + 1:02d} · {(NAMES if C.world.interior else NAMES_OUT)[k]}", p, look))
    return out


def outdoor_spots(C, centre, n):
    import math
    from skills.camera.path.skill import _box_dist, _seg_hits
    boxes = C.world.static_boxes()
    good = []
    for r in (10.0, 14.0, 7.0, 18.0):
        for h in (6.0, 4.5, 8.0):
            for k in range(24):
                az = math.radians(15 * k)
                p = (centre[0] + r * math.sin(az), h, centre[2] + r * math.cos(az))
                if boxes and min(_box_dist(p, lo, hi) for _, lo, hi in boxes) < 0.8:
                    continue
                if any(_seg_hits(p, (centre[0], 1.0, centre[2]), lo, hi) for _, lo, hi in boxes):
                    continue
                good.append((15 * k, list(p)))
        if len(good) >= n:
            break
    if not good:
        return [[centre[0] + 12 * math.sin(math.radians(45 + 60 * k)), 6.0, centre[2] + 12 * math.cos(math.radians(45 + 60 * k))] for k in range(n)]
    pick = [good[0]]
    while len(pick) < n:  # farthest-point sampling on the azimuth
        gap = lambda c: min(min(abs(c[0] - q[0]), 360 - abs(c[0] - q[0])) for q in pick)  # noqa: E731
        pick.append(max(good, key=gap))
    return [p for _, p in pick]


def expand(a, C):
    w0, w1 = _range(a, C)
    hh, mm, ss = (int(v) for v in a["clock"].split(":"))
    cams = []
    for k, (label, pos, look) in enumerate(placements(a, C, w0, w1), 1):
        sid = f"S{C.index}_cctv_{k}"
        C.write_shot({"id": sid, "beat": label, "role": "anchor", "skill": "fixed", "style": "cctv_jump",
                      "args": {"cam": [round(v, 3) for v in pos], "look": [round(v, 3) for v in look], "focal_mm": a["focal"]},
                      "range": [round(w0, 3), round(w1, 3)], "time": []})
        cams.append((sid, label))
    step = a["every_s"] * C.fps
    segs, t, k = [], w0, 0
    hud = {"clock_start_s": hh * 3600 + mm * 60 + ss, "date": a["date"]}
    while t < w1 - 0.5:
        hi = min(w1, t + step)
        if w1 - hi < 0.4 * step:
            hi = w1
        sid, label = cams[k % len(cams)]
        segs.append({"shot": sid, "in": round(t, 3), "out": round(hi, 3), "why": f"security feed {label.split(' · ')[0]}",
                     "style": "cctv_jump", "hud": {**hud, "label": label}})
        t, k = hi, k + 1
    C.splice(w0, w1, segs)


def checks(a, C, timeline):
    w0, w1 = _range(a, C)
    rows = []
    inside = [s for s in timeline if s["out"] > w0 + 0.5 and s["in"] < w1 - 0.5]
    mine = [s for s in inside if s.get("style") == "cctv_jump" and s["shot"].startswith(f"S{C.index}_cctv_")]
    rows.append(("✓" if inside and len(mine) == len(inside) else "⚠",
                 f"{len(mine)}/{len(inside)} segments in story f{w0:.0f}–f{w1:.0f} are security feeds"))
    rep_same = [s["shot"] for a_, s in zip(mine, mine[1:]) if a_["shot"] == s["shot"]]
    rows.append(("✓" if not rep_same else "⚠", "every jump changes camera" if not rep_same else f"same camera twice in a row: {rep_same[:3]}"))
    lens = [s["screen_s"] for s in mine[:-1]]
    if lens:
        rows.append(("✓" if max(lens) - min(lens) < 0.3 else "ℹ", f"jump every {min(lens):.2f}–{max(lens):.2f} s (asked {a['every_s']} s)"))
    rows.append(("✓" if all(s.get("hud") for s in mine) else "✗", "HUD (camera name, wall clock, frame counter, REC) on every feed"))
    for k in range(1, (len(a["cams"]) if isinstance(a["cams"], list) else a["cams"]) + 1):
        rep = C.rep(f"S{C.index}_cctv_{k}")
        bad = [m for s, m in rep["checks"] if s == "✗"]
        rows += [("✗", f"S{C.index}_cctv_{k}: {m} → give 'cams' as a list and move that camera") for m in bad[:2]]
        hid = [m for s, m in rep["checks"] if s == "⚠" and ("hidden" in m or "out of frame" in m)]
        rows += [("ℹ", f"S{C.index}_cctv_{k}: {m}") for m in hid[:1]]
    return rows
