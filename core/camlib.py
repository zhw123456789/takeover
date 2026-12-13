"""Helpers shared by camera skills."""
import os
import math

from core.framing import solve
from core.subjects import centre, subject_box, subject_point, union


def pair_of(world, ref=None):
    if ref:
        return ref.replace("pair:", "").split(",")
    return list(world.axis)


def ground(st, sid):
    """A subject's ground anchor: figure pelvis or vehicle centre."""
    p = st["points"][sid]
    return p.get("pelvis") or p.get("centre")


def line_angle(st, a, b):
    """Angle (deg) of the line from a to b in the ground plane: 0 = +Z, 90 = +X."""
    pa, pb = ground(st, a), ground(st, b)
    return math.degrees(math.atan2(pb[0] - pa[0], pb[2] - pa[2]))


def side_az(line_deg, side):
    """Camera azimuth perpendicular to the line, on side L or R (matches compile's axis_side)."""
    return line_deg - 90 if side == "L" else line_deg + 90


def smoothed(ctx, w, fn, window_s=0.6, n=5):
    """Average fn(state) over a window around w (fn returns a tuple of floats; angles handled by caller)."""
    half = window_s * ctx.world.fps / 2
    vals = [fn(ctx.state(min(max(ctx.w0, w + half * (2 * i / (n - 1) - 1)), ctx.w1))) for i in range(n)]
    return tuple(sum(v[i] for v in vals) / n for i in range(len(vals[0])))


def mean_angle(angles):
    s = sum(math.sin(math.radians(a)) for a in angles)
    c = sum(math.cos(math.radians(a)) for a in angles)
    return math.degrees(math.atan2(s, c))


def box_from_centre(c, half):
    return tuple(c[i] - half[i] for i in range(3)), tuple(c[i] + half[i] for i in range(3))


__all__ = ["solve", "centre", "subject_box", "subject_point", "union", "pair_of", "line_angle", "side_az", "smoothed",
           "mean_angle", "box_from_centre"]


def axis_line(st, a, b):
    """The line of action as (origin, direction) in the ground plane. Two figures: the line through them.
    Two vehicles: the road, i.e. a's heading through a (pointing back towards a follower), because a pursuer
    two seconds behind is not on a straight line with the lead through a corner or a lane change."""
    pa, pb = ground(st, a), ground(st, b)
    va, vb = st["points"][a], st["points"][b]
    if "fwd" in va and "fwd" in vb:
        f = va["fwd"]
        return pa, (-f[0], -f[2])
    return pa, (pb[0] - pa[0], pb[2] - pa[2])


def side_of(st, a, b, cam):
    """Which side of the a→b line of action the camera is on (compile's axis_side uses this too)."""
    o, d = axis_line(st, a, b)
    cr = d[0] * (cam[2] - o[2]) - d[1] * (cam[0] - o[0])
    return "L" if cr > 0 else "R"


# ---- candidate search: every solve-based skill proposes ordered variants; the first clean one wins -------------------
from core.subjects import inside, occluders, torso_box  # noqa: E402


def body_boxes(st, skip=()):
    out = []
    for fid, pts in st["points"].items():
        if fid in skip:
            continue
        out.append((fid, *(pts["box"] if "box" in pts else torso_box(pts))))
    return out


def score(world, ctx, at, n=13, pad=0.3, side=None, pair=None, see=None, max_turn=60.0, max_speed=12.0, wipe=()):
    """Penalty for a candidate camera: inside geometry (10), outside the interior (10), view of the aim point blocked
    by the set (3) or, if `see` lists subjects, by bodies (2), wrong axis side (6). Sampled over the shot.
    `wipe`: subjects allowed to pass in front of the lens (a planned foreground wipe, e.g. the crossing truck)."""
    statics = world.static_boxes()
    bad, why = 0, set()
    prev = None
    for i in range(n):
        u = i / (n - 1)
        w = ctx.w0 + (ctx.w1 - ctx.w0) * u
        st = ctx.state(w)
        c = at(u, w, st)
        cam = c["cam"]
        if prev:
            dt = max((w - prev[0]) / world.fps, 1e-6)
            d0 = [prev[2][k] - prev[1][k] for k in range(3)]
            d1 = [c["look"][k] - cam[k] for k in range(3)]
            cosang = sum(x * y for x, y in zip(d0, d1)) / (math.hypot(*d0) * math.hypot(*d1) or 1)
            turn = math.degrees(math.acos(max(-1.0, min(1.0, cosang)))) / dt
            if turn > max_turn:
                bad += 5
                why.add(f"turns {turn:.0f}°/s")
            if math.dist(prev[1], cam) / dt > max_speed:
                bad += 5
                why.add("too fast")
        prev = (w, cam, c["look"])
        for name, lo, hi in statics + body_boxes(st):
            if inside(cam, lo, hi, pad):
                bad += 10
                why.add(f"inside {name}")
        if world.interior and not inside(cam, *world.interior, pad=-pad):
            bad += 10
            why.add("outside the room")
        blk = occluders(cam, c["look"], statics)
        if blk:
            bad += 3
            why.add(f"view blocked by {blk[0]}")
        for s in see or ():
            from core.subjects import visible_fraction
            vf = visible_fraction(world, st, cam, s, statics + body_boxes(st, skip=(s, *wipe)))
            if vf < 0.7:
                bad += 4 * (1 - vf)
                why.add(f"{s} {round(100 * (1 - vf))}% hidden")
        if side and pair and i == n // 2 and side_of(st, pair[0], pair[1], cam) != side:
            bad += 6
            why.add(f"wrong side of the axis")
    return bad, sorted(why)


def choose(world, ctx, build, candidates, side=None, pair=None, see=None, wipe=()):
    """build(**cand) -> at(u, w, st). Returns the first zero-penalty candidate (or the least bad), with .notes."""
    best = None
    for i, cand in enumerate(candidates):
        at = build(**cand)
        s, why = score(world, ctx, at, side=side, pair=pair, see=see, max_speed=getattr(ctx, "max_speed", 12.0),
                       max_turn=getattr(ctx, "max_turn", 60.0), wipe=wipe)
        if os.environ.get("CHOOSE_DEBUG"):
            print(f"  cand {i + 1}: {cand} penalty {s:.2f} {why}")
        if best is None or s < best[0]:
            best = (s, i, cand, at, why)
        if s == 0:
            break
    s, i, cand, at, why = best
    label = ", ".join(f"{k}={v}" for k, v in cand.items())
    at.notes = [f"framing candidate {i + 1}/{len(candidates)} ({label})" + (f"; unresolved: {'; '.join(why)}" if why else " clean")]
    return at


def ladder(focal, steps=(1.0, 0.8, 0.68, 0.57)):
    """Focal lengths to try, widest last (wider lens = camera closer = fits small rooms)."""
    return [round(focal * k) for k in steps]
