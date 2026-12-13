"""master_wide: the anchor shot. A locked-off wide that holds everyone named across the whole range, square to the
average line of action, on the chosen side of the axis. Cut back to it to keep the audience oriented."""
from core.camlib import choose, ladder, line_angle, mean_angle, pair_of, side_az, solve, subject_box, union

VERSION = "0.2"


def compile(args, world, ctx):
    subs = args.get("subjects") or pair_of(world)
    states = ctx.sample(10)
    box = union([subject_box(world, st, s) for st in states for s in subs])
    pair = pair_of(world, args.get("pair"))
    line = mean_angle([line_angle(st, *pair) for st in states])
    side = args.get("side", "L")

    def build(focal, az_off, elev, fill):
        cam, look = solve(box, fill, side_az(line, side) + args.get("az_offset", 0) + az_off, elev, focal, args.get("screen_x", 0))
        pose = {"cam": cam, "look": look, "focal": focal}
        return lambda u, w, st: pose

    f0, e0 = args.get("focal_mm", 24), args.get("elevation", 14)
    fl = args.get("fill", 0.85)
    cands = [{"focal": f, "az_off": o, "elev": e, "fill": fi} for fi in (fl, min(1.0, fl + 0.15)) for f in ladder(f0, (1, 0.83, 0.75, 0.67))
             for e in (e0, max(2, e0 - 8), e0 + 16) for o in (0, 25, -25, 50, -50)]
    return choose(world, ctx, build, cands, side=side, pair=pair, see=list(pair))
