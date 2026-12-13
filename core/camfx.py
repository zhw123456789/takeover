"""Camera moves layered on top of any camera skill, timed on story events (shot JSON "fx": [...]):
  {"kind": "crash_zoom", "at": "event:x", "dur_s": 0.25, "amount": 2.2}   focal × amount, snapped in (amount < 1: snap out)
  {"kind": "whip",       "at": "event:x", "dur_s": 0.3,  "amount": 70}    flicks `amount`° off and lands back on the framing at `at`
                                                                         (peak at at−dur: start a cut segment there for a whip-in)
  {"kind": "roll",       "at": "event:x", "dur_s": 0.5,  "amount": 14, "back_s": 0.8}  Dutch roll in (and back after back_s)
  {"kind": "handheld",   "amount": 1.0, "seed": 0}                         operator shake for the whole shot (no `at`): cm-scale
                                                                         drift + sub-degree jitter + a little roll; story-timed, so
                                                                         it freezes when story time freezes
  {"kind": "dolly_zoom", "at": "event:x", "dur_s": 2.0, "amount": 2.0}    Vertigo: from `at` over dur_s the camera slides along its
                                                                         view line away from the look point while the focal length
                                                                         scales by the same k (smoothstep 1 → amount, then held), so
                                                                         the look point keeps its size and the background warps.
                                                                         amount > 1 pulls back + zooms in, < 1 pushes in + zooms out.
                                                                         Relative to the base skill each frame: cam' = look − (look − cam)·k
  {"kind": "focus",      "on": "hero.head", "fstop": 2.0}                  shallow depth of field for the whole shot, focus held on a
                                                                         subject (figure, figure.part, vehicle, object, group)
  {"kind": "rack_focus", "from": "hero", "to": "assassin.head", "at": "event:x", "dur_s": 0.6, "fstop": 2.0}
                                                                         focus pull: the focus distance eases from `from` to `to`
                                                                         over dur_s centred on `at`
Depth of field is opt-in: focus / rack_focus put "dof": {"focus_m", "fstop"} on the frame (focus_m = depth of the subject
along the lens axis, measured from the final camera after all other fx); frames without it render with everything sharp
(deep focus, the default). Several rack_focus in time order chain (A → B → C); a later one only takes over from its start.
`at` uses the same notation as shot ranges (frame, "event:id", "event:id+0.3s"). Deterministic, pure Python."""
import math

from core.mat import add, apply, ry, sub
from core.subjects import subject_point

FOCUS_KINDS = ("focus", "rack_focus")


def _ease(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def focus_point(world, st, ref):
    """Subject point for focus: "fig", "fig.part" (head, chest, hand_R ...), a vehicle, an object / group id, or a list."""
    if isinstance(ref, str) and ref not in st["points"] and "." in ref:
        sid, part = ref.split(".", 1)
        if sid in st["points"]:
            if part not in st["points"][sid]:
                raise ValueError(f"focus subject {ref!r}: {sid} has no part {part!r}; have {sorted(st['points'][sid])}")
            return subject_point(world, st, sid, part)
    return subject_point(world, st, ref)


def focus_depth(c, p):
    """Distance from the camera to the plane through p, perpendicular to the lens axis (what Blender's focus_distance means)."""
    f = sub(c["look"], c["cam"])
    n = math.sqrt(sum(v * v for v in f)) or 1.0
    d = sum((p[i] - c["cam"][i]) * f[i] for i in range(3)) / n
    return d if d > 0.05 else math.dist(c["cam"], p)  # subject behind / beside the lens: fall back to the straight distance


def apply_fx(c, fx, w, world, st=None):
    c = dict(c)
    fps = world.fps
    focus = []
    for f in fx or []:
        k, a = f["kind"], f.get("amount", 1.0)
        if k in FOCUS_KINDS:  # measured after every camera move below
            focus.append(f)
            continue
        if k == "handheld":
            s, sd = w / fps, f.get("seed", 0) * 1.7
            n = lambda q, b: math.sin(s * q + b + sd) + 0.6 * math.sin(s * q * 2.3 + 2 * b + sd) + 0.3 * math.sin(s * q * 5.1 + b)  # noqa: E731
            d = math.dist(c["cam"], c["look"])
            c["cam"] = add(c["cam"], (0.025 * a * n(1.3, 0.2), 0.02 * a * n(1.7, 1.4), 0.025 * a * n(1.1, 2.6)))
            j = math.radians(0.6 * a) * d
            c["look"] = add(c["look"], (j * n(2.3, 0.9), j * n(2.9, 2.1), j * n(1.9, 3.3)))
            c["roll"] = c.get("roll", 0.0) + 0.8 * a * n(0.9, 1.1)
            continue
        at, dur = world.t(f["at"]), max(1e-3, f.get("dur_s", 0.3) * fps)
        if k == "crash_zoom":  # snap: fast attack, eased only at the very end; back_s: ease back after that long
            u = min(1.0, max(0.0, (w - at) / dur))
            e = 1 - (1 - u) ** 3
            if f.get("back_s") is not None:
                e *= 1 - _ease((w - (at + dur + f["back_s"] * fps)) / (2 * dur))
            c["focal"] = c["focal"] * (1 + (a - 1) * e)
        elif k == "whip":  # flicks `a` degrees off in a few frames, peaks at at-dur (cut in there), lands on the framing at `at`
            pk, rise = at - dur, max(1.0, 0.25 * dur)
            off = a * (_ease((w - (pk - rise)) / rise) if w < pk else 1 - _ease((w - pk) / dur))
            if off:
                c["look"] = add(c["cam"], apply(ry(off), sub(c["look"], c["cam"])))
        elif k == "roll":
            r = a * _ease((w - (at - dur / 2)) / dur)
            if f.get("back_s") is not None:
                r *= 1 - _ease((w - (at + dur / 2 + f["back_s"] * fps)) / dur)
            c["roll"] = c.get("roll", 0.0) + r
        elif k == "dolly_zoom":  # distance to the look point and focal both × s: the look point keeps its size on screen
            s = 1 + (a - 1) * _ease((w - at) / dur)
            if s != 1:
                c["cam"] = tuple(c["look"][i] - (c["look"][i] - c["cam"][i]) * s for i in range(3))
                c["focal"] = c["focal"] * s
        else:
            raise ValueError(f"unknown camera fx: {k}")
    for f in focus:
        if st is None:
            st = world.state_at(w)
        depth = lambda ref: focus_depth(c, focus_point(world, st, ref))  # noqa: E731
        if f["kind"] == "focus":
            d = depth(f["on"])
        else:
            at, dur = world.t(f["at"]), max(1e-3, f.get("dur_s", 0.6) * fps)
            if "dof" in c and w < at - dur / 2:  # an earlier pull still holds: chain A → B → C in time order
                continue
            d0, d1 = depth(f["from"]), depth(f["to"])
            d = d0 + (d1 - d0) * _ease((w - (at - dur / 2)) / dur)
        c["dof"] = {"focus_m": round(d, 3), "fstop": f.get("fstop", 2.0)}
    return c
