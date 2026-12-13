"""slow_mo: slow story time down around an event. Returns a rate function r(w): story frames per screen frame.
Freeze (time stops, only the camera moves): factor 0, or hold > 0 — story stands still at `at` for `hold` screen seconds
(default 2 s when factor is 0); around it the story still slows by `approach` (factor 0) or `factor`."""
from core.story import resolve_time, smooth

VERSION = "0.2"
DEFAULTS = {"factor": 4, "before": 0.25, "after": 0.5, "ramp": 0.3, "hold": 0.0, "approach": 4}


def compile(args, scene):
    a = {**DEFAULTS, **args}
    fps = scene["fps"]
    at = resolve_time(scene, a["at"])
    lo, hi, ramp = at - a["before"] * fps, at + a["after"] * fps, max(a["ramp"] * fps, 1e-6)
    freeze = not a["factor"]
    hold = a["hold"] or (2.0 if freeze else 0.0)
    slow = 1.0 / (a["approach"] if freeze else a["factor"])

    def rate(w):
        if w < lo:
            env = smooth((w - (lo - ramp)) / ramp)
        elif w > hi:
            env = 1 - smooth((w - hi) / ramp)
        else:
            env = 1.0
        return 1.0 - (1.0 - slow) * env

    rate.holds = [(at, hold * fps)] if hold > 0 else []
    rate.summary = (f"slow_mo ×{a['approach'] if freeze else a['factor']} around {a['at']} (story f{lo:.0f}–f{hi:.0f}, ramps {a['ramp']} s)"
                    + (f", FREEZE {hold:.2f} s at story f{at:.1f}" if hold > 0 else ""))
    return rate
