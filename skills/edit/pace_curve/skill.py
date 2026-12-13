"""pace_curve: the rhythm of the whole cut follows a curve of average shot length over story time, e.g. steady → faster
→ shortest just before the climax → one long breath after it. Works on the plain (unstyled) segments of the cut: long
ones are broken up with other covering angles, short neighbours are joined when one shot can carry both."""
VERSION = "0.1"
SUMMARY = "the cut's rhythm follows a curve: [[story second, average shot length], ...] (calm → faster → shortest → breath)"
PARAMS = {
    "points": {"type": "list", "required": True,
               "help": "[[story seconds, average shot length in seconds], ...], at least 2, times increasing; linear in between"},
}
EXAMPLE = {"style": "pace_curve", "points": [[0, 2.4], [6, 1.2], [9, 0.6], [10, 3.0]]}


def validate(a, world, pdir):
    from core.styles import StyleError
    P = a["points"]
    ok = len(P) >= 2 and all(isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in P)
    if not ok or [p[0] for p in P] != sorted(p[0] for p in P) or any(not 0.25 <= p[1] <= 8 for p in P):
        raise StyleError("pace_curve: 'points' must be [[seconds, shot length 0.25–8 s], ...] with at least 2 points and times in order, "
                         "e.g. [[0, 2.4], [6, 1.2], [9, 0.6], [10, 3.0]]")


def target(a, w, fps):
    s = w / fps
    P = a["points"]
    if s <= P[0][0]:
        return P[0][1] * fps
    for (s0, v0), (s1, v1) in zip(P, P[1:]):
        if s <= s1:
            return (v0 + (v1 - v0) * (s - s0) / max(s1 - s0, 1e-9)) * fps
    return P[-1][1] * fps


def expand(a, C):
    from core.styles import covering
    from tools.edit import jump
    fps = C.fps
    changed = True
    while changed:  # join short plain neighbours where the first shot can carry both (slow parts)
        changed = False
        for i in range(1, len(C.segs)):
            p, s = C.segs[i - 1], C.segs[i]
            if p.get("style") or s.get("style"):
                continue
            tg = target(a, (p["in"] + s["out"]) / 2, fps)
            if s["out"] - p["in"] <= 1.3 * tg and C.covers(p["shot"], p["in"], s["out"]):
                C.segs[i - 1] = {**p, "out": s["out"], "why": p.get("why", "") + " · pace: held longer", "style": "pace_curve"}
                del C.segs[i]
                changed = True
                break
    out = []
    for s in C.segs:  # break long plain segments (fast parts)
        L, tg = s["out"] - s["in"], target(a, (s["in"] + s["out"]) / 2, fps)
        if s.get("style") not in (None, "pace_curve") or L < 1.6 * tg:
            out.append(s)
            continue
        n = max(2, round(L / tg))
        step = L / n
        alts = [x for x in covering(C, s["in"], s["out"]) if x != s["shot"]]
        cur = s["shot"]
        for j in range(n):
            a0, a1 = s["in"] + j * step, s["in"] + (j + 1) * step
            seg = {"shot": cur, "in": round(a0, 3), "out": round(a1, 3), "style": "pace_curve", "why": f"pace: {tg / fps:.2f} s here"}
            if out and j:
                ok = [x for x in alts + [s["shot"]] if x != out[-1]["shot"] and not jump(C.pdir, out[-1], {**seg, "shot": x})]
                cur = ok[0] if ok else s["shot"]
                if ok:
                    alts = alts[1:] + alts[:1] if cur in alts else alts
                seg["shot"] = cur
            out.append(seg)
    # neighbours that ended up on the same shot are one segment
    merged = []
    for s in out:
        if merged and merged[-1]["shot"] == s["shot"] and not (s.get("split") or s.get("hud") or merged[-1].get("split") or merged[-1].get("hud")):
            merged[-1]["out"] = s["out"]
        else:
            merged.append(s)
    C.segs = merged


def checks(a, C, timeline):
    rows = []
    fps = C.fps
    for (s0, v0), (s1, _) in zip(a["points"], a["points"][1:] + [[C.end / fps, None]]):
        seg = [s for s in timeline if s0 * fps <= (s["in"] + s["out"]) / 2 < s1 * fps]
        if not seg:
            continue
        mean = sum(s["screen_s"] for s in seg) / len(seg)
        tg = sum(target(a, (s["in"] + s["out"]) / 2, fps) for s in seg) / len(seg) / fps
        ok = 0.5 * tg <= mean <= 1.8 * tg
        rows.append(("✓" if ok else "⚠", f"{s0:.1f}–{s1:.1f} s: {len(seg)} shots, average {mean:.2f} s (curve asks ≈{tg:.2f} s)"
                     + ("" if ok else " → there are not enough angles here to cut that fast / the styles here fix the length")))
    return rows
