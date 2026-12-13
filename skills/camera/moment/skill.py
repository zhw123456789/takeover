"""moment: lock on the instant of an event: a hit, a near-miss, a crash, a prop going over. Long lens (default
85 mm). Frames the actor's business end and the subject together (framing solve, not fixed distances), from over the
actor's shoulder (ots), square to the actor→subject line (profile), or from behind the subject (reverse).
Works for any event that names a subject (and optionally an actor): figures, vehicles, props.
max_distance (30 m): farther candidates are dropped. side: which side of the world axis to stay on; angle, lens and mode are searched to keep the subject clear."""
import math

from core.camlib import choose, ground, line_angle, pair_of
from core.framing import solve
from core.subjects import subject_box, union

VERSION = "0.5"
UPPER = ("head", "chest", "hand_R", "hand_L", "tip")


def compile(args, world, ctx):
    ev = world.event(args["at"].replace("event:", ""))
    st = ctx.state(ev["f"])
    sub = args.get("subject") or ev["subject"]
    actor = args.get("actor") or ev.get("actor")
    pair = pair_of(world, args.get("pair"))
    if sub in world.figures:
        p = st["points"][sub]
        boxes = [_pts_box([p[k] for k in ("head", "chest")], 0.3)]
    else:
        boxes = [subject_box(world, st, sub)]
    ps = ground(st, sub) if sub in st["points"] else tuple((boxes[0][0][i] + boxes[0][1][i]) / 2 for i in range(3))
    if actor:
        pa = st["points"][actor]
        parts = UPPER + (("foot_R", "foot_L") if "kick" in str(ev.get("attack", "")) or sub not in world.figures else ())
        boxes.append(_pts_box([pa[k] for k in parts if k in pa], 0.15) if "box" not in pa else pa["box"])
        g = ground(st, actor)
        to_actor = math.degrees(math.atan2(g[0] - ps[0], g[2] - ps[2]))
    else:
        to_actor = line_angle(st, *pair) + 180
    box = union(boxes)
    fill = args.get("fill", 0.85)

    def build(az, focal, elev):
        cam, look = solve(box, fill, az, elev, focal, 0.0)
        pose = {"cam": cam, "look": look, "focal": focal}
        return lambda u, w, s: pose

    m0, f0, e0 = args.get("mode", "ots"), args.get("focal_mm", 85), args.get("elevation", 4)
    angles = {"ots": [to_actor + 22, to_actor - 22], "profile": [to_actor + 90, to_actor - 90], "reverse": [to_actor + 180 + 25, to_actor + 180 - 25]}
    order = [m0] + [m for m in ("ots", "profile", "reverse") if m != m0]
    cands = [{"az": round(az, 1), "focal": f, "elev": e} for m in order for f in (f0, round(f0 * 0.76), round(f0 * 0.6), round(f0 * 0.41), round(f0 * 0.33)) for az in angles[m]
             for e in (e0, e0 + 15)]
    see = [sub] + ([actor] if actor and actor in world.figures and sub in world.figures else [])
    # beyond ~30 m a "moment" stops reading (specks, and at night, darkness): drop candidates that far out
    maxd = args.get("max_distance", 30.0)
    near = [c for c in cands if math.dist(*(lambda p: (p["cam"], p["look"]))(build(**c)(0, ctx.w0, None))) <= maxd]
    cands = near or cands
    return choose(world, ctx, build, cands, side=args.get("side", "L") if len(pair) == 2 else None, pair=pair, see=see)


def _pts_box(pts, pad):
    lo = tuple(min(p[i] for p in pts) - pad for i in range(3))
    hi = tuple(max(p[i] for p in pts) + pad for i in range(3))
    return lo, hi
