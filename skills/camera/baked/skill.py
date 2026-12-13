"""baked: a camera whose placement a project script has already computed, sampled in story time:
  frames  [[w, [cx, cy, cz], [lx, ly, lz], focal_mm, roll_deg], ...] sorted by story frame w (any spacing; roll optional)
Between samples everything is linear in w (a slowed-down shot samples fractional w); outside, the first / last sample holds.
Use it when the project has geometry a generic skill does not know (demo_rooftop: figures running on roofs 7 m up, where
`pair:` aims, built on ground-standing boxes, point 4 m low): the project aims at what it wants and the compiler still runs
every check (visibility, collisions, speed, turn rate) on the result."""
import bisect

VERSION = "0.1"


def compile(args, world, ctx):
    F = [(float(r[0]), r[1], r[2], r[3], r[4] if len(r) > 4 else 0.0) for r in args["frames"]]
    ws = [r[0] for r in F]

    def at(u, w, st):
        if w <= ws[0]:
            a = b = F[0]
            k = 0.0
        elif w >= ws[-1]:
            a = b = F[-1]
            k = 0.0
        else:
            i = bisect.bisect_right(ws, w) - 1
            a, b = F[i], F[i + 1]
            k = (w - a[0]) / max(b[0] - a[0], 1e-9)
        lerp = lambda p, q: [p[j] + (q[j] - p[j]) * k for j in range(3)]  # noqa: E731
        return {"cam": lerp(a[1], b[1]), "look": lerp(a[2], b[2]), "focal": a[3] + (b[3] - a[3]) * k, "roll": a[4] + (b[4] - a[4]) * k}

    return at


def checks(args, world, ctx, frames):
    return [("ℹ", f"baked camera: {len(args['frames'])} samples from the project script")]
