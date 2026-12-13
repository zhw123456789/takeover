"""push_in: from one framing of a subject to a tighter one, interpolated in framing space (fill, angle, screen
position), never in world coordinates. The subject may move; its box is read every frame (smoothed).
azimuth is relative to the fighters' axis side when side is given, else absolute (0 = camera on +Z)."""
from core.camlib import box_from_centre, choose, ladder, line_angle, pair_of, side_az, smoothed, solve, subject_box
from core.story import smooth

VERSION = "0.3"
DEFAULTS = {"from": {"fill": 0.55}, "to": {"fill": 0.8}, "azimuth": 30, "elevation": 10, "screen_x": 0.0, "focal_mm": 24}


def compile(args, world, ctx):
    a = {**DEFAULTS, **args}
    keys = ("fill", "elevation", "screen_x")
    s0 = {k: a["from"].get(k, a.get(k)) for k in keys}
    s1 = {k: a["to"].get(k, a.get(k)) for k in keys}
    pair = pair_of(world, a.get("pair")) if len(pair_of(world)) == 2 else None
    side = a.get("side") if pair else None
    base = side_az(line_angle(ctx.state((ctx.w0 + ctx.w1) / 2), *pair), side) if side else 0.0

    def measure(st):
        lo, hi = subject_box(world, st, a["subject"])
        return tuple((lo[i] + hi[i]) / 2 for i in range(3)) + tuple((hi[i] - lo[i]) / 2 for i in range(3))

    def build(focal, az_off):
        az0 = base + a["from"].get("azimuth", a["azimuth"]) + az_off
        az1 = base + a["to"].get("azimuth", a["azimuth"]) + az_off

        def at(u, w, st):
            k = smooth(u)
            f = {key: s0[key] + (s1[key] - s0[key]) * k for key in keys}
            m = smoothed(ctx, w, measure, 0.8)
            cam, look = solve(box_from_centre(m[:3], m[3:]), f["fill"], az0 + (az1 - az0) * k, f["elevation"], focal, f["screen_x"])
            return {"cam": cam, "look": look, "focal": focal}
        return at

    cands = [{"focal": f, "az_off": o} for f in ladder(a["focal_mm"]) for o in (0, 25, -25, 50, -50, 90, -90)]
    return choose(world, ctx, build, cands, side=side, pair=pair)
