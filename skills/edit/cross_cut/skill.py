"""cross_cut (parallel editing): alternate between two lines of action (the runner and the police), each cut shorter than
the last, until the lines meet and one shot holds both. Lines are subject ids (their shots are found) or shot ids."""
VERSION = "0.1"
SUMMARY = "parallel editing: alternate two lines of action, cuts getting shorter, merge into one shot when they meet"
PARAMS = {
    "lines": {"type": "list", "required": True, "help": "two lines, each a list of subject ids or shot ids, e.g. [[\"runner\"], [\"police\"]]"},
    "from": {"type": "time", "required": True, "help": "where the cross-cutting starts"},
    "to": {"type": "time", "required": True, "help": "where it ends"},
    "start_s": {"type": "number", "min": 0.4, "max": 4, "default": 1.6, "help": "length of the first cut (story seconds)"},
    "shorten": {"type": "number", "min": 0.5, "max": 1.0, "default": 0.8, "help": "each round is this fraction of the one before"},
    "min_s": {"type": "number", "min": 0.2, "max": 2, "default": 0.4, "help": "never shorter than this"},
    "merge_at": {"type": "time", "default": None, "help": "where the lines meet and one shot holds both; default 1 s before 'to'"},
}
EXAMPLE = {"style": "cross_cut", "lines": [["runner"], ["police"]], "from": 0, "to": "event:police_turn1", "start_s": 1.2, "shorten": 0.75}


def validate(a, world, pdir):
    from core.styles import StyleError
    L = a["lines"]
    if not (len(L) == 2 and all(isinstance(x, list) and x and all(isinstance(s, str) for s in x) for x in L)):
        raise StyleError("cross_cut: 'lines' must be two lists of subject or shot ids, e.g. [[\"runner\"], [\"police\"]]")
    have = {p.stem for p in (pdir / "shots").glob("*.json")}
    cast = set(world.figures) | set(world.vehicles or [])
    for x in L[0] + L[1]:
        if x not in have and x not in cast:
            raise StyleError(f"cross_cut: {x!r} is neither a subject ({', '.join(sorted(cast))}) nor a shot id")
    if world.t(a["to"]) - world.t(a["from"]) < 24:
        raise StyleError("cross_cut: the window needs at least 1 s to alternate in")


def _line_shots(C, line):
    from core.styles import subjects_of
    out = [x for x in line if (C.pdir / "shots" / f"{x}.json").exists()]
    subs = [x for x in line if x not in out]
    if subs:
        for sid in _all(C):
            if sid not in out and set(subjects_of(C, sid)) & set(subs) and C.rep(sid)["role"] != "anchor":
                out.append(sid)
    return out


def _all(C):
    from tools.edit import load
    return list(load(C.pdir, skip_styled=True))


def _pick(C, cands, a, b, prev):
    def bad(sid):
        return sum(1 for s, _ in C.rep(sid)["checks"] if s in ("✗", "⚠"))
    full = [s for s in cands if C.covers(s, a, b)]
    if full:
        return min(full, key=lambda s: (s == prev, bad(s))), b
    part = [s for s in cands if C.rep(s)["story"][0] <= a + 0.5 and C.rep(s)["story"][1] > a + 4]
    if part:
        s = max(part, key=lambda s: C.rep(s)["story"][1])
        return s, min(b, C.rep(s)["story"][1])
    return None, b


def expand(a, C):
    from core.styles import covering
    w0, w1 = C.t(a["from"]), C.t(a["to"])
    m = C.t(a["merge_at"]) if a["merge_at"] is not None else max(w0 + 12, w1 - C.fps)
    lines = [_line_shots(C, ln) for ln in a["lines"]]
    if not all(lines):
        raise ValueError("cross_cut: one of the lines has no shots; give shot ids or a subject that has shots")
    segs, t, k, L = [], w0, 0, a["start_s"] * C.fps
    prev = [None, None]
    while t < m - 3:
        hi = min(m, t + L)
        if m - hi < 0.5 * a["min_s"] * C.fps:
            hi = m
        sid, hi2 = _pick(C, lines[k % 2], t, hi, prev[k % 2])
        if sid is None:
            sid, hi2 = _pick(C, lines[(k + 1) % 2], t, hi, prev[(k + 1) % 2])
            if sid is None:
                raise ValueError(f"cross_cut: no shot of either line covers story f{t:.0f}; move 'from' or add shots")
        segs.append({"shot": sid, "in": round(t, 3), "out": round(hi2, 3), "style": "cross_cut",
                     "why": f"cross-cut: line {'AB'[k % 2]} ({L / C.fps:.2f} s)"})
        prev[k % 2] = sid
        t, k = hi2, k + 1
        L = max(a["min_s"] * C.fps, L * a["shorten"])
    both = [s for s in covering(C, m, w1) if C.rep(s)["role"] in ("anchor", "orientation")] or covering(C, m, w1)
    if both and w1 - m > 3:
        segs.append({"shot": both[0], "in": round(m, 3), "out": round(w1, 3), "style": "cross_cut", "why": "cross-cut: the lines meet, one shot holds both"})
    elif segs:
        segs[-1]["out"] = round(w1, 3)
    C.splice(w0, w1, segs)


def checks(a, C, timeline):
    w0, w1 = C.t(a["from"]), C.t(a["to"])
    mine = [s for s in timeline if s.get("style") == "cross_cut" and s["in"] >= w0 - 0.5 and s["out"] <= w1 + 0.5]
    if len(mine) < 3:
        return [("✗", f"only {len(mine)} cross-cut segments in the window: each line needs its own shots covering it "
                 f"(widen from/to, lower start_s, or add shots of the line that is missing)")]
    alt = [s for s in mine if s["why"].startswith("cross-cut: line")]
    lines = [s["why"][16] for s in alt]
    switches = sum(1 for x, y in zip(lines, lines[1:]) if x != y)
    rows = [("✓" if switches >= len(alt) - 2 else "⚠", f"{len(alt)} alternating cuts, {switches} switches between the two lines")]
    lens = [s["screen_s"] for s in alt[:-1]]
    down = sum(1 for x, y in zip(lens, lens[1:]) if y <= x * 1.05)
    rows.append(("✓" if lens and down >= len(lens) - 2 else "⚠", "cuts get shorter: " + " → ".join(f"{x:.2f}" for x in lens[:8]) + " s"))
    merged = mine[-1]["why"].startswith("cross-cut: the lines meet")
    rows.append(("✓" if merged else "⚠", "the lines meet in one shot: " + mine[-1]["shot"] if merged else "no shot covers both lines at the end"))
    return rows
