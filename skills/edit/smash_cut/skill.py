"""smash_cut: from slow, still, far to suddenly fast, close, loud. The outgoing shot is the widest / calmest angle that
covers the run-up, the incoming one the tightest / fastest that covers the moment. Pair with speed_ramp (slow the
run-up) or put it right on an impact."""
VERSION = "0.1"
SUMMARY = "cut from a calm, wide, slow shot straight into a fast, close one on the moment"
PARAMS = {
    "at": {"type": "time", "required": True, "help": "the moment the cut slams in"},
    "from_shot": {"type": "shot", "default": None, "help": "the calm outgoing shot; default the widest, stillest covering shot"},
    "to_shot": {"type": "shot", "default": None, "help": "the hard incoming shot; default the closest, fastest covering shot"},
    "before_s": {"type": "number", "min": 0.3, "max": 5, "default": 1.2, "help": "story seconds of calm before"},
    "after_s": {"type": "number", "min": 0.2, "max": 3, "default": 0.6, "help": "story seconds of the hit after"},
}
EXAMPLE = {"style": "smash_cut", "at": "event:near_miss_truck"}


def energy(C, sid, a, b):
    """(size factor k, camera + view speed) of shot sid over story [a, b]."""
    import math
    from core.styles import frame_at, shot_scale
    fr = [f for f in C.track(sid) if a <= f["w"] <= b] or [frame_at(C.track(sid), a)]
    k = shot_scale(C, sid, (a + b) / 2)[1]
    mv = sum(math.dist(f0["cam"], f1["cam"]) + 0.05 * math.dist(f0["look"], f1["look"]) for f0, f1 in zip(fr, fr[1:])) / max(len(fr) - 1, 1)
    return k, mv * C.fps


def expand(a, C):
    from core.styles import covering
    w = C.t(a["at"])
    lo, hi = max(0.0, w - a["before_s"] * C.fps), min(C.end, w + a["after_s"] * C.fps)
    A = a["from_shot"]
    if not A:
        c = covering(C, lo, w)
        if not c:
            raise ValueError(f"smash_cut: no shot covers the run-up to {a['at']}; set from_shot or shorten before_s")
        A = min(c, key=lambda s: energy(C, s, lo, w)[0] * (1 + energy(C, s, lo, w)[1]))
    B = a["to_shot"]
    if not B:
        c = [s for s in covering(C, w, hi) if s != A]
        if not c:
            raise ValueError(f"smash_cut: no other shot covers {a['at']}; set to_shot")
        B = max(c, key=lambda s: energy(C, s, w, hi)[0] * (1 + energy(C, s, w, hi)[1]))
    C.splice(lo, hi, [{"shot": A, "in": round(lo, 3), "out": w, "style": "smash_cut", "why": "smash cut: the calm before"},
                      {"shot": B, "in": w, "out": round(hi, 3), "style": "smash_cut", "why": "smash cut: slam in"}])


def checks(a, C, timeline):
    w = C.t(a["at"])
    i = next((k for k, s in enumerate(timeline) if abs(s["in"] - w) < 0.01 and s.get("style") == "smash_cut"), None)
    if not i:
        return [("✗", f"no smash cut at {a['at']}")]
    A, B = timeline[i - 1], timeline[i]
    ka, va = energy(C, A["shot"], A["in"], A["out"])
    kb, vb = energy(C, B["shot"], B["in"], B["out"])
    rows = [("✓" if kb >= 1.8 * ka else "⚠", f"size jump ×{kb / max(ka, 1e-6):.1f} ({A['shot']} → {B['shot']}; ≥ ×1.8 reads as a smash)")]
    rows.append(("✓" if vb >= va else "⚠", f"motion {va:.1f} → {vb:.1f} m/s (the incoming shot should be the faster one)"))
    rows.append(("✓" if A["screen_s"] >= B["screen_s"] else "ℹ", f"calm {A['screen_s']:.2f} s, then hit {B['screen_s']:.2f} s"))
    return rows
