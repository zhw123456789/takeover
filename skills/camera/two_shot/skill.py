"""two_shot: both fighters, square to their line of action on one side of the axis, following the pair
(intent / exchange coverage). The camera angle is locked for the shot (the mean line), only the framing follows:
a camera that swings with every step reads as handheld chaos. az_offset favours one fighter."""
import math

from core.camlib import box_from_centre, choose, ladder, line_angle, mean_angle, pair_of, side_az, smoothed, solve, subject_box

VERSION = "0.3"


def compile(args, world, ctx):
    a, b = pair = pair_of(world, args.get("pair"))
    side = args.get("side", "L")
    line = mean_angle([line_angle(st, a, b) for st in ctx.sample(8)])

    def measure(st):
        lo, hi = subject_box(world, st, [a, b])
        return tuple((lo[i] + hi[i]) / 2 for i in range(3)) + tuple((hi[i] - lo[i]) / 2 for i in range(3))

    def build(focal, az_off, elev):
        def at(u, w, st):
            m = smoothed(ctx, w, measure, args.get("smooth_s", 0.8))
            cam, look = solve(box_from_centre(m[:3], m[3:]), args.get("fill", 0.8), side_az(line, side) + args.get("az_offset", 0) + az_off,
                              elev, focal)
            return {"cam": cam, "look": look, "focal": focal}
        return at

    e0 = args.get("elevation", 8)
    cands = [{"focal": f, "az_off": o, "elev": e} for e in (e0, e0 + 18) for f in ladder(args.get("focal_mm", 35)) for o in (0, 20, -20, 40, -40)]
    # tight against a wall: swing further along the line (still this side of it), or go high and look down
    cands += [{"focal": f, "az_off": o, "elev": e} for e in (e0 + 18, 50) for f in ladder(args.get("focal_mm", 35))[-2:] for o in (60, -60, 75, -75)]
    cands += [{"focal": f, "az_off": o, "elev": 65} for f in (20, 24) for o in (0, 30, -30)]
    return choose(world, ctx, build, cands, side=side, pair=pair, see=list(pair))
