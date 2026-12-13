"""match_cut: across the cut the subject keeps its place on screen (position) or its direction of travel (direction) —
the car leaves frame left and enters the next shot from the left, the blade's arc continues. The check measures the
subject's screen position / motion on both sides of the cut. Leave to_shot out to let it pick the best-matching angle."""
VERSION = "0.1"
SUMMARY = "cut where the subject's screen position or direction of travel carries over from one shot to the next"
PARAMS = {
    "at": {"type": "time", "required": True, "help": "where the cut lands"},
    "from_shot": {"type": "shot", "default": None, "help": "outgoing shot; default the cut's shot there"},
    "to_shot": {"type": "shot", "default": None, "help": "incoming shot; default the covering shot that matches best"},
    "match": {"type": "choice", "choices": ["position", "direction"], "default": "position", "help": "keep the screen position, or the direction of travel"},
    "subject": {"type": "string", "default": None, "help": "who has to match; default the first axis subject"},
    "before_s": {"type": "number", "min": 0.2, "max": 4, "default": 0.8, "help": "story seconds of the outgoing shot"},
    "after_s": {"type": "number", "min": 0.2, "max": 4, "default": 0.8, "help": "story seconds of the incoming shot"},
}
EXAMPLE = {"style": "match_cut", "at": "event:runner_turn1-0.5s", "from_shot": "M01_drone", "match": "direction", "subject": "runner"}


def _subj(a, C):
    return a["subject"] or list(C.world.axis)[0]


def measure(C, A, B, w, subj, kind):
    """Mismatch across the cut: screen distance (position) or 1 - cos of the screen motion (direction). None if unseen."""
    from core.styles import screen_pos
    pa0, pa1 = screen_pos(C, A, w - 2, subj), screen_pos(C, A, w - 0.01, subj)
    pb0, pb1 = screen_pos(C, B, w, subj), screen_pos(C, B, w + 2, subj)
    if not all((pa0, pa1, pb0, pb1)):
        return None, None
    if kind == "position":
        return ((pa1[0] - pb0[0]) ** 2 + (pa1[1] - pb0[1]) ** 2) ** 0.5, (pa1, pb0)
    va, vb = (pa1[0] - pa0[0], pa1[1] - pa0[1]), (pb1[0] - pb0[0], pb1[1] - pb0[1])
    na, nb = (va[0] ** 2 + va[1] ** 2) ** 0.5, (vb[0] ** 2 + vb[1] ** 2) ** 0.5
    if na < 1e-4 or nb < 1e-4:
        return None, None
    return 1 - (va[0] * vb[0] + va[1] * vb[1]) / (na * nb), (va, vb)


def expand(a, C):
    from core.styles import covering
    w = C.t(a["at"])
    subj = _subj(a, C)
    A = a["from_shot"] or C.segs[C.seg_at(w - 0.01)]["shot"]
    lo = max(C.rep(A)["story"][0], w - a["before_s"] * C.fps)
    if w - lo < 3:
        raise ValueError(f"match_cut: {A} does not run up to {a['at']}; set from_shot")
    hi = min(C.end, w + a["after_s"] * C.fps)
    if a["to_shot"]:
        B = a["to_shot"]
    else:
        best = []
        for x in covering(C, w, hi):
            if x == A:
                continue
            d, _ = measure(C, A, x, w, subj, a["match"])
            if d is not None:
                best.append((d, x))
        if not best:
            raise ValueError(f"match_cut: no other shot sees {subj} at {a['at']}; set to_shot")
        B = min(best)[1]
    hi = min(hi, C.rep(B)["story"][1])
    C.splice(lo, hi, [{"shot": A, "in": round(lo, 3), "out": w, "style": "match_cut", "why": f"match cut out ({a['match']} of {subj})"},
                      {"shot": B, "in": w, "out": round(hi, 3), "style": "match_cut", "why": f"match cut in ({a['match']} of {subj})"}])


def checks(a, C, timeline):
    w = C.t(a["at"])
    i = next((k for k, s in enumerate(timeline) if abs(s["in"] - w) < 0.01 and s.get("style") == "match_cut"), None)
    if not i:
        return [("✗", f"no match cut at {a['at']} (a later style re-cut it?)")]
    A, B = timeline[i - 1]["shot"], timeline[i]["shot"]
    subj = _subj(a, C)
    d, ex = measure(C, A, B, w, subj, a["match"])
    if d is None:
        return [("⚠", f"{subj} is not visible on both sides of the cut {A} → {B}; nothing to match")]
    if a["match"] == "position":
        ok = d <= 0.25
        return [("✓" if ok else "⚠", f"{subj} on screen at ({ex[0][0]:+.2f}, {ex[0][1]:+.2f}) → ({ex[1][0]:+.2f}, {ex[1][1]:+.2f}): "
                 f"{d:.2f} apart (≤ 0.25 of half-frame reads as a match)")]
    ok = d <= 0.3
    return [("✓" if ok else "⚠", f"{subj} moves ({ex[0][0]:+.3f}, {ex[0][1]:+.3f}) → ({ex[1][0]:+.3f}, {ex[1][1]:+.3f}) per frame across the cut: "
             f"direction mismatch {d:.2f} (0 = same direction, ≤ 0.3 reads as a match)")]
