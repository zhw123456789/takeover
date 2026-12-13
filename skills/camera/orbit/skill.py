"""orbit: circle slowly around the pair or a figure (stand-offs, tension). sweep: degrees over the shot; stays on
`side` of the axis at its midpoint."""
from core.camlib import box_from_centre, choose, ladder, line_angle, pair_of, side_az, smoothed, solve, subject_box
from core.story import smooth

VERSION = "0.2"


def compile(args, world, ctx):
    subs = args.get("subjects") or pair_of(world)
    pair = pair_of(world, args.get("pair"))
    side = args.get("side", "L")
    base = side_az(line_angle(ctx.state((ctx.w0 + ctx.w1) / 2), *pair), side)
    sweep = args.get("sweep", 40)

    def measure(st):
        lo, hi = subject_box(world, st, subs)
        return tuple((lo[i] + hi[i]) / 2 for i in range(3)) + tuple((hi[i] - lo[i]) / 2 for i in range(3))

    def build(focal, centre_off, direction):
        start = base + centre_off - direction * sweep / 2

        def at(u, w, st):
            m = smoothed(ctx, w, measure, 1.0)
            cam, look = solve(box_from_centre(m[:3], m[3:]), args.get("fill", 0.8), start + direction * sweep * smooth(u), args.get("elevation", 10), focal)
            return {"cam": cam, "look": look, "focal": focal}
        return at

    d0 = 1 if args.get("direction", "cw") == "cw" else -1
    cands = [{"focal": f, "centre_off": o, "direction": d} for f in ladder(args.get("focal_mm", 35)) for o in (0, 20, -20, 40, -40) for d in (d0, -d0)]
    return choose(world, ctx, build, cands, side=side, pair=pair, see=list(pair))
