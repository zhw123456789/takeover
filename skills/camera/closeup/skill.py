"""closeup: a tight shot of one subject at a moment, the 'reaction' in intent/action/reaction, or an insert.
Figures: head-and-shoulders (MCU) relative to where they face. Vehicles/props: their box, tight.
angle: degrees off the facing direction (never beyond 80°: the face must read); sign and size are searched to stay on `side` of the world axis."""
from core.camlib import choose, pair_of
from core.framing import solve
from core.subjects import subject_box

VERSION = "0.4"


def compile(args, world, ctx):
    who = args["who"]
    wf = world.t(args["at"]) if args.get("at") else (ctx.w0 + ctx.w1) / 2
    st = ctx.state(wf)
    pts = st["points"].get(who, {})
    if "head" in pts:
        head, chest = pts["head"], pts["chest"]
        lo = (min(head[0], chest[0]) - 0.2, min(head[1], chest[1]) - 0.15, min(head[2], chest[2]) - 0.2)
        hi = (max(head[0], chest[0]) + 0.2, max(head[1], chest[1]) + 0.16, max(head[2], chest[2]) + 0.2)
        anchor, facing = head, pts["yaw"]
    else:
        lo, hi = subject_box(world, st, who)
        anchor = tuple((lo[i] + hi[i]) / 2 for i in range(3))
        facing = pts.get("yaw", 0.0)
    focal = args.get("focal_mm", 50)
    pair = pair_of(world, args.get("pair"))

    def build(angle, elev):
        cam, look = solve((lo, hi), args.get("fill", 0.75), facing + angle, elev, focal, args.get("screen_x", 0.0))

        def at(u, w, s):  # ride along if the subject moves
            p = s["points"].get(who, {})
            h = p.get("head") or p.get("centre") or anchor
            d = tuple(h[i] - anchor[i] for i in range(3))
            return {"cam": tuple(cam[i] + d[i] for i in range(3)), "look": tuple(look[i] + d[i] for i in range(3)), "focal": focal}
        return at

    a0, e0 = abs(args.get("angle", 35)), args.get("elevation", 2)
    cands = [{"angle": s * a, "elev": e} for a in sorted({a0, min(a0 + 20, 80), 60, 80}) for s in (1, -1) for e in (e0, e0 + 20)]
    return choose(world, ctx, build, cands, side=args.get("side", "L") if len(pair) == 2 else None, pair=pair, see=[who])
