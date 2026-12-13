"""dutch: tilt the horizon (camfx roll) over a stretch — unease, disorientation, a world off balance — easing in and out.
Every shot the cut uses in the stretch is copied with the roll (<shot>__S<n>d)."""
VERSION = "0.1"
SUMMARY = "Dutch tilt: the horizon rolls over a stretch (unease), easing in and back out"
PARAMS = {
    "from": {"type": "time", "required": True, "help": "where the tilt is fully in"},
    "to": {"type": "time", "required": True, "help": "where it starts easing back"},
    "deg": {"type": "number", "min": -30, "max": 30, "default": 12, "help": "roll angle in degrees (negative = the other way)"},
    "ease_s": {"type": "number", "min": 0.1, "max": 2, "default": 0.4, "help": "seconds to roll in and out"},
}
EXAMPLE = {"style": "dutch", "from": "event:near_miss_truck-1s", "to": "event:near_miss_truck+1s", "deg": 12}


def expand(a, C):
    w0, w1 = C.t(a["from"]), C.t(a["to"])
    e = a["ease_s"] * C.fps
    fx = [{"kind": "roll", "at": f"{w0:.3f}", "dur_s": a["ease_s"], "amount": a["deg"], "back_s": max(0.0, (w1 - w0 - e) / C.fps)}]
    done = {}
    for i, s in enumerate(C.segs):
        if s["out"] <= w0 - e or s["in"] >= w1 + e or s.get("split"):
            continue
        if s["shot"] not in done:
            done[s["shot"]] = C.variant(s["shot"], "d", style="dutch", fx=fx)
        C.segs[i] = {**s, "shot": done[s["shot"]], "style": s.get("style") or "dutch", "why": s.get("why", "") + f" · dutch {a['deg']}°"}


def checks(a, C, timeline):
    from core.styles import frame_at
    w0, w1 = C.t(a["from"]), C.t(a["to"])
    mid = (w0 + w1) / 2
    seg = next((s for s in timeline if s["in"] <= mid < s["out"]), None)
    if not seg:
        return [("✗", "the dutch stretch is not in the cut")]
    r = frame_at(C.track(seg["shot"]), mid).get("roll", 0.0)
    return [("✓" if abs(r) >= 0.8 * abs(a["deg"]) else "⚠", f"horizon rolled {r:+.1f}° at the middle of the stretch ({seg['shot']}; asked {a['deg']}°)")]
