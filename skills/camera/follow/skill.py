"""follow: travel with a moving figure or vehicle. mode lead (in front, backing away), trail (behind), side
(tracking alongside), pan (camera planted beside the path at mid-shot, only turning to follow: calm, readable),
ahead (planted down the road where the subject will be: it comes at the lens and passes; `distance` = lateral offset,
`ahead` = metres beyond its end-of-shot position; the long-lens approach shot of chase coverage).
`wipe_by`: subjects that may cross in front of the lens on purpose (a near-miss crosser), not counted as occlusion. Offsets are in the subject's smoothed heading frame; aim at the subject."""
import math

from core.camlib import choose, pair_of, smoothed, subject_point

VERSION = "0.3"


def compile(args, world, ctx):
    who, mode = args["subject"], args.get("mode", "lead")
    height, focal = args.get("height", 1.6), args.get("focal_mm", 35)
    pair = pair_of(world) if len(pair_of(world)) == 2 else None

    def measure(st):
        p = subject_point(world, st, who, args.get("part"))
        y = math.radians(st["points"][who].get("yaw", 0.0))
        return p + (math.sin(y), math.cos(y))

    def build(dist, sgn, mode, ahead=None, lift=0.0):
        if mode == "ahead":
            m = measure(ctx.state(ctx.w1))
            p, fx, fz = m[:3], m[3], m[4]
            n = math.hypot(fx, fz) or 1.0
            fx, fz = fx / n, fz / n
            a = ahead if ahead is not None else args.get("ahead", 10.0)
            cam = (p[0] + fx * a + fz * dist * sgn, height + lift, p[2] + fz * a - fx * dist * sgn)

            def at(u, w, st):
                q = smoothed(ctx, w, measure, 0.3)
                return {"cam": cam, "look": (q[0], q[1] + args.get("aim_dy", 0.0), q[2]), "focal": focal}
            return at
        if mode == "pan":
            wm = (ctx.w0 + ctx.w1) / 2
            m = smoothed(ctx, wm, measure, args.get("smooth_s", 1.0))
            p, fx, fz = m[:3], m[3], m[4]
            n = math.hypot(fx, fz) or 1.0
            cam = (p[0] + fz / n * dist * sgn, height + lift, p[2] - fx / n * dist * sgn)

            def at(u, w, st):
                q = smoothed(ctx, w, measure, 0.5)
                return {"cam": cam, "look": (q[0], q[1] + args.get("aim_dy", 0.0), q[2]), "focal": focal}
            return at

        def at(u, w, st):
            m = smoothed(ctx, w, measure, args.get("smooth_s", 1.0))
            p, fx, fz = m[:3], m[3], m[4]
            n = math.hypot(fx, fz) or 1.0
            fx, fz = fx / n, fz / n
            lx, lz = fz, -fx  # subject's left
            if mode == "lead":
                off = (fx * dist + lx * 0.4 * sgn, fz * dist + lz * 0.4 * sgn)
            elif mode == "trail":
                off = (-fx * dist + lx * 0.5 * sgn, -fz * dist + lz * 0.5 * sgn)
            else:
                off = (lx * dist * sgn + fx * 0.6, lz * dist * sgn + fz * 0.6)
            cam = (p[0] + off[0], height + lift, p[2] + off[1])
            return {"cam": cam, "look": (p[0], p[1] + args.get("aim_dy", 0.0), p[2]), "focal": focal}
        return at

    d0 = args.get("distance", 3.5)
    s0 = 1 if args.get("side", "L") == "L" else -1
    alt = {"lead": "side", "side": "pan", "trail": "side", "pan": "side", "ahead": "pan"}[mode]
    cands = [{"dist": d0 * k, "sgn": s, "mode": m} for m in (mode, alt) for k in (1, 0.75, 0.55) for s in (s0, -s0)]
    if mode == "ahead":  # also try planting it nearer / further down the road before giving up on the approach shot
        a0 = args.get("ahead", 10.0)
        cands[6:6] = [{"dist": d0 * k, "sgn": s, "mode": mode, "ahead": a0 * m} for m in (1.6, 0.6) for k in (1, 0.6) for s in (s0, -s0)]
    # still blocked by parked cars / low walls: the same set-ups raised 2.5 m (a high-hat on a stand) before switching mode
    cands[6:6] = [{"dist": d0 * k, "sgn": s, "mode": mode, "lift": 2.5} for k in (1, 0.75, 0.55) for s in (s0, -s0)]
    return choose(world, ctx, build, cands, side=args.get("side") if pair else None, pair=pair, see=[who],
                  wipe=tuple(args.get("wipe_by", ())))
