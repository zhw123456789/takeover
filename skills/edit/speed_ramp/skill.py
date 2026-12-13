"""speed_ramp: slow story time down around one event (time skill slow_mo) on every segment that plays inside the ramp, so
a cut inside the ramp keeps the same speed on both sides. The cut's shots are copied (<shot>__S<n>r) — originals untouched."""
VERSION = "0.1"
SUMMARY = "ease into slow motion before an event and back out after it (time/slow_mo on every shot in the window)"
PARAMS = {
    "at": {"type": "event", "required": True, "help": "the event to slow down around"},
    "factor": {"type": "number", "min": 1.5, "max": 12, "default": 3, "help": "how many times slower at the peak"},
    "before": {"type": "number", "min": 0, "max": 3, "default": 0.3, "help": "story seconds of full slow motion before the event"},
    "after": {"type": "number", "min": 0, "max": 3, "default": 0.5, "help": "story seconds of full slow motion after the event"},
    "ramp": {"type": "number", "min": 0.05, "max": 2, "default": 0.3, "help": "story seconds to ease in and out"},
}
EXAMPLE = {"style": "speed_ramp", "at": "event:near_miss_truck", "factor": 4}


def window(a, C):
    w = C.t(a["at"])
    return w, w - (a["before"] + a["ramp"]) * C.fps, w + (a["after"] + a["ramp"]) * C.fps


def expand(a, C):
    w, lo, hi = window(a, C)
    tm = {"skill": "slow_mo", "args": {k: a[k] for k in ("at", "factor", "before", "after", "ramp")}}
    done = {}
    for i, s in enumerate(C.segs):
        if s["out"] <= lo or s["in"] >= hi or s.get("style") in ("bullet_time",):
            continue
        if s["shot"] not in done:
            done[s["shot"]] = C.variant(s["shot"], "r", [tm], style="speed_ramp", drop_time_at=w)
        new = {**s, "shot": done[s["shot"]], "style": s.get("style") or "speed_ramp",
               "why": s.get("why", "") + f" · speed ramp ×{a['factor']} on {a['at']}"}
        if s.get("split"):  # both panels get the same ramp, so they stay on the same story frame
            b = s["split"]["shots"][1]
            if b not in done:
                done[b] = C.variant(b, "r", [tm], style="speed_ramp", drop_time_at=w)
            new["split"] = {**s["split"], "shots": [done[s["shot"]], done[b]]}
        C.segs[i] = new


def checks(a, C, timeline):
    w, lo, hi = window(a, C)
    rows = []
    segs = [s for s in timeline if s["out"] > lo and s["in"] < hi and s["shot"].endswith(f"__S{C.index}r")]
    if not segs:
        return [("✗", f"no segment of the cut plays {a['at']} slowed down; is the event inside the cut?")]
    hit = [s for s in segs if s["in"] <= w < s["out"]]
    if not hit:
        rows.append(("⚠", f"the ramp's centre {a['at']} is not on screen in any ramped segment (a bullet time may own it)"))
    rep = C.rep(segs[0]["shot"])
    ok = any("slow_mo" in t for t in rep["time"])
    rows.append(("✓" if ok else "✗", f"{len(segs)} segment(s) carry the ramp: {', '.join(s['shot'] for s in segs)}"))
    story = sum(s["out"] - s["in"] for s in segs) / C.fps
    screen = sum(s["screen_s"] for s in segs)
    rows.append(("✓" if screen > story * 1.2 else "⚠", f"ramp window: {story:.2f} s of story plays in {screen:.2f} s on screen"))
    return rows
