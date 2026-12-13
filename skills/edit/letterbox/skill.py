"""letterbox: cinema bars (2.39:1 scope by default) over the whole cut or a stretch — the 'now it is a movie' switch,
e.g. for the climax. Marks the segments; preview / sample draw the bars."""
VERSION = "0.1"
SUMMARY = "cinema letterbox bars (2.39:1) over the whole cut or a stretch"
PARAMS = {
    "ratio": {"type": "number", "min": 1.85, "max": 2.76, "default": 2.39, "help": "picture aspect inside the bars"},
    "from": {"type": "time", "default": None, "help": "start (default the whole cut)"},
    "to": {"type": "time", "default": None, "help": "end"},
}
EXAMPLE = {"style": "letterbox", "ratio": 2.39, "from": "event:near_miss_truck-2s"}


def _rng(a, C):
    return (C.t(a["from"]) if a["from"] is not None else 0.0), (C.t(a["to"]) if a["to"] is not None else C.end + 1)


def expand(a, C):
    w0, w1 = _rng(a, C)
    out = []
    for s in C.segs:
        cuts = sorted({s["in"], s["out"], *[x for x in (w0, w1) if s["in"] < x < s["out"]]})
        for x0, x1 in zip(cuts, cuts[1:]):
            p = {**s, "in": x0, "out": x1}
            if x0 >= w0 - 1e-6 and x1 <= w1 + 1e-6:
                p["letterbox"] = a["ratio"]
                p["style"] = p.get("style") or "letterbox"
            out.append(p)
    C.segs = out


def checks(a, C, timeline):
    w0, w1 = _rng(a, C)
    inside = [s for s in timeline if s["in"] >= w0 - 0.01 and s["out"] <= w1 + 0.01]
    ok = inside and all(s.get("letterbox") == a["ratio"] for s in inside)
    return [("✓" if ok else "⚠", f"{len(inside)} segments under {a['ratio']}:1 bars ({sum(s['screen_s'] for s in inside):.1f} s)")]
