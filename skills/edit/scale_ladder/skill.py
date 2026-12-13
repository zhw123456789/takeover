"""scale_ladder: walk the shot size wide → medium → close within each beat (order "in": into the action), or close →
wide ("out": a reveal), and never put two cuts of the same size side by side. Re-picks the plain segments' shots among
the angles that cover them; sizes come from the lens and the distance to the shot's subject (core.styles.shot_scale)."""
VERSION = "0.1"
SUMMARY = "shot sizes step wide → medium → close through each beat (or close → wide for a reveal); no same-size neighbours"
PARAMS = {
    "order": {"type": "choice", "choices": ["in", "out"], "default": "in", "help": "in = wide → close (into the action); out = close → wide (reveal)"},
    "per": {"type": "choice", "choices": ["beat", "segment"], "default": "beat",
            "help": "beat = one ladder between key events; segment = a ladder over every 3 cuts"},
    "from": {"type": "time", "default": None, "help": "start of the stretch (default the whole cut)"},
    "to": {"type": "time", "default": None, "help": "end of the stretch"},
}
EXAMPLE = {"style": "scale_ladder", "order": "in", "per": "beat"}


def expand(a, C):
    from core.styles import SCALES, covering, key_events, shot_scale
    from tools.edit import jump
    w0 = C.t(a["from"]) if a["from"] is not None else 0.0
    w1 = C.t(a["to"]) if a["to"] is not None else C.end
    marks = sorted({e["f"] for e in key_events(C.world)} | {w0, w1})
    idx = [i for i, s in enumerate(C.segs) if not s.get("style") and s["in"] >= w0 - 0.5 and s["out"] <= w1 + 0.5]
    groups = []
    if a["per"] == "beat":
        for m0, m1 in zip(marks, marks[1:]):
            g = [i for i in idx if m0 - 0.5 <= C.segs[i]["in"] < m1]
            if g:
                groups.append(g)
    else:
        groups = [idx[k:k + 3] for k in range(0, len(idx), 3)]
    ladder = list(SCALES) if a["order"] == "in" else list(reversed(SCALES))
    for g in groups:
        for j, i in enumerate(g):
            s = C.segs[i]
            want = ladder[min(2, j * 3 // max(len(g), 1))] if len(g) >= 3 else ladder[min(2, j + (3 - len(g)))]
            mid = (s["in"] + s["out"]) / 2
            prev = C.segs[i - 1] if i else None

            def size(x):
                return shot_scale(C, x, mid)[0]
            cands = [x for x in covering(C, s["in"], s["out"]) if size(x) == want]
            cands = [x for x in cands if not prev or (x != prev["shot"] and not jump(C.pdir, prev, {**s, "shot": x}))]
            if size(s["shot"]) == want and (not prev or size(prev["shot"]) != want or prev.get("style")):
                C.segs[i] = {**s, "style": "scale_ladder", "why": s.get("why", "") + f" · ladder: {want}"}
                continue
            if cands:
                best = min(cands, key=lambda x: sum(1 for st, _ in C.rep(x)["checks"] if st in ("✗", "⚠")))
                C.segs[i] = {**s, "shot": best, "style": "scale_ladder", "why": f"ladder {a['order']}: {want} (was {s['shot']})"}


def checks(a, C, timeline):
    from core.styles import shot_scale
    mine = [s for s in timeline if s.get("style") == "scale_ladder"]
    if not mine:
        return [("⚠", "no plain segments could be re-sized (other styles own this stretch, or no other angles cover it)")]
    sizes = [shot_scale(C, s["shot"], (s["in"] + s["out"]) / 2)[0] for s in timeline]
    same = sum(1 for x, y, s in zip(sizes, sizes[1:], timeline[1:]) if x == y and s.get("style") == "scale_ladder")
    rows = [("✓", f"{len(mine)} cuts placed on the ladder ({a['order']}): " + " → ".join(
        shot_scale(C, s['shot'], (s['in'] + s['out']) / 2)[0] for s in mine[:9]))]
    rows.append(("✓" if same == 0 else "⚠", f"{same} ladder cut(s) keep the same size as the cut before"))
    return rows
