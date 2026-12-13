"""linger: after an event, don't cut — let the shot that shows it keep running for a beat so the moment lands."""
VERSION = "0.1"
SUMMARY = "after an event, hold the shot a beat longer instead of cutting away"
PARAMS = {
    "after": {"type": "event", "required": True, "help": "the event to let land"},
    "hold_s": {"type": "number", "min": 0.3, "max": 4, "default": 1.0, "help": "story seconds the shot keeps running after the event"},
}
EXAMPLE = {"style": "linger", "after": "event:near_miss_truck", "hold_s": 1.2}


def expand(a, C):
    w = C.t(a["after"])
    i = C.seg_at(w)
    s = C.segs[i]
    want = min(C.end, w + a["hold_s"] * C.fps)
    if C.rep(s["shot"])["story"][1] < want - 0.5:  # this shot stops too soon: another angle that runs through the whole moment
        from core.styles import covering
        alt = [x for x in covering(C, s["in"], want) if x != s["shot"]]
        if alt:
            s = {**s, "shot": alt[0], "why": f"linger: {alt[0]} runs through the moment ({s['shot']} stops too soon)"}
    end = min(C.rep(s["shot"])["story"][1], want)
    if end <= s["out"] + 0.5:
        C.segs[i] = {**s, "style": "linger", "why": s.get("why", "") + " · linger"}
        return
    C.splice(s["in"], end, [{**s, "out": round(end, 3), "style": "linger", "why": s.get("why", "") + f" · linger {a['hold_s']} s after {a['after']}"}])


def checks(a, C, timeline):
    w = C.t(a["after"])
    seg = next((s for s in timeline if s["in"] <= w < s["out"]), None)
    if not seg:
        return [("✗", f"{a['after']} is not in the cut")]
    held = (seg["out"] - w) / C.fps
    return [("✓" if held >= a["hold_s"] - 0.05 else "⚠", f"{seg['shot']} keeps running {held:.2f} s after {a['after']} (asked {a['hold_s']} s)"
             + ("" if held >= a["hold_s"] - 0.05 else "; the shot ends sooner")) ]
