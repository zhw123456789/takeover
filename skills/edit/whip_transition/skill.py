"""whip_transition: the outgoing shot whips away (camfx whip), the cut lands at the peak of the blur, and the incoming
shot whips in and settles on its framing — one continuous pan across the cut. Both shots are copied with the whip
(<shot>__S<n>wo / __S<n>wi); originals untouched."""
VERSION = "0.1"
SUMMARY = "whip-pan out of one shot and into the next, cut hidden at the peak of the whip (core/camfx whip)"
PARAMS = {
    "at": {"type": "time", "required": True, "help": "the cut (the peak of the whip)"},
    "dir": {"type": "choice", "choices": ["left", "right"], "default": "right", "help": "which way the pan goes"},
    "dur_s": {"type": "number", "min": 0.1, "max": 0.6, "default": 0.25, "help": "seconds the whip takes on each side"},
    "from_shot": {"type": "shot", "default": None, "help": "outgoing shot; default the cut's shot there"},
    "to_shot": {"type": "shot", "default": None, "help": "incoming shot; default the cut's next shot, or another covering angle"},
    "before_s": {"type": "number", "min": 0.3, "max": 4, "default": 0.8, "help": "story seconds of the outgoing shot"},
    "after_s": {"type": "number", "min": 0.3, "max": 4, "default": 0.8, "help": "story seconds of the incoming shot"},
}
EXAMPLE = {"style": "whip_transition", "at": "event:runner_turn1", "dir": "right"}
AMOUNT = 70


def expand(a, C):
    from core.styles import covering
    w = C.t(a["at"])
    i = C.seg_at(w - 0.01)
    A = a["from_shot"] or C.segs[i]["shot"]
    lo = max(C.rep(A)["story"][0], w - a["before_s"] * C.fps)
    hi = min(C.end, w + a["after_s"] * C.fps)
    B = a["to_shot"]
    if not B:
        nxt = C.segs[i + 1]["shot"] if i + 1 < len(C.segs) and C.covers(C.segs[i + 1]["shot"], w, hi) else None
        B = nxt if nxt and nxt != A else next((x for x in covering(C, w, hi) if x != A), None)
        if not B:
            raise ValueError(f"whip_transition: no other shot covers {a['at']}; set to_shot")
    hi = min(hi, C.rep(B)["story"][1])
    sg = 1 if a["dir"] == "left" else -1
    d = a["dur_s"]
    # outgoing: a long whip whose fast rise (¼ of its length) ends exactly on the cut; incoming: starts at the peak, lands after d
    wo = C.variant(A, "wo", style="whip_transition", fx=[{"kind": "whip", "at": f"{w + 4 * d * C.fps:.3f}", "dur_s": 4 * d, "amount": sg * AMOUNT}],
                   max_turn=5000)
    wi = C.variant(B, "wi", style="whip_transition", fx=[{"kind": "whip", "at": f"{w + d * C.fps:.3f}", "dur_s": d, "amount": -sg * AMOUNT}],
                   max_turn=5000)
    C.splice(lo, hi, [{"shot": wo, "in": round(lo, 3), "out": w, "style": "whip_transition", "why": f"whip out ({a['dir']})"},
                      {"shot": wi, "in": w, "out": round(hi, 3), "style": "whip_transition", "why": f"whip in ({a['dir']}), lands on the framing"}])


def _yaw_rate(fr0, fr1):
    import math
    y0 = math.degrees(math.atan2(fr0["look"][0] - fr0["cam"][0], fr0["look"][2] - fr0["cam"][2]))
    y1 = math.degrees(math.atan2(fr1["look"][0] - fr1["cam"][0], fr1["look"][2] - fr1["cam"][2]))
    return (y1 - y0 + 180) % 360 - 180


def checks(a, C, timeline):
    w = C.t(a["at"])
    i = next((k for k, s in enumerate(timeline) if abs(s["in"] - w) < 0.01 and s.get("style") == "whip_transition"), None)
    if not i:
        return [("✗", f"no whip cut at {a['at']}")]
    A, B = timeline[i - 1], timeline[i]
    fa = [f for f in C.track(A["shot"]) if A["in"] <= f["w"] < A["out"]]
    fb = [f for f in C.track(B["shot"]) if B["in"] <= f["w"] < B["out"]]
    ra = max((_yaw_rate(x, y) for x, y in zip(fa[-4:], fa[-3:])), key=abs)  # fastest pan in the 3 frames each side of the cut
    rb = max((_yaw_rate(x, y) for x, y in zip(fb[:4], fb[1:4])), key=abs)
    fast = abs(ra) >= 8 and abs(rb) >= 8
    same = ra * rb > 0
    return [("✓" if fast else "⚠", f"pan speed at the cut: out {ra:+.0f}°/frame, in {rb:+.0f}°/frame (≥ 8°/frame blurs the join)"),
            ("✓" if same else "⚠", "both halves pan the same way" if same else "the two halves pan in opposite directions")]
