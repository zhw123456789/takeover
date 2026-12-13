"""rig: a camera carried alongside a moving subject on a steady rig (a camera car / a running steadicam / a drone): it
travels with the subject's ground point and smoothed heading, but not with its bobbing body, so feet hit the ground in a
steady frame. The rig's placement can change over time:
  keys [[time ref, offset [x, y, z], aim [x, y, z], focal_mm], ...]   subject frame (+X left, +Y up, +Z forward); between
       keys the rig glides (smoothstep), so a low tracking camera can tuck in behind the runner before a narrow gap
  axes "world"     offset / aim in world axes instead (an overhead that keeps north up while the subject turns)
  smooth_s         heading smoothing window (default 0.5 s): corners turn the rig, single steps don't
  park_at          time ref: from then on the camera stays where it is and only pans to keep `park_look` (default the
                   subject's chest) in frame (a low camera that stops at the edge while the runner leaps away)
  shake            0–2 rig vibration (as mount)
Needs a subject with points (figures: pelvis / chest; vehicles: centre)."""
import math

from core.camlib import smoothed

VERSION = "0.1"


def _smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def compile(args, world, ctx):
    who = args["subject"]
    keys = sorted(([world.t(k[0]), tuple(k[1]), tuple(k[2]), k[3]] for k in args["keys"]), key=lambda k: k[0])
    axes = args.get("axes", "subject")
    park = world.t(args["park_at"]) if args.get("park_at") is not None else None
    sm = args.get("smooth_s", 0.5)

    def ground(st):
        p = st["points"][who]
        c = p.get("centre") or p["pelvis"]
        return (c[0], c[2])

    def heading(w):
        """Unwrapped mean of the subject's yaw over the smoothing window."""
        n = 9
        half = sm * world.fps / 2
        prev, acc = None, []
        for i in range(n):
            st = ctx.state(min(max(ctx.w0, w + half * (2 * i / (n - 1) - 1)), ctx.w1))
            a = st["points"][who].get("yaw", 0.0)
            if prev is not None:
                a = prev + (a - prev + 180) % 360 - 180
            acc.append(a)
            prev = a
        return sum(acc) / n

    def placement(w):
        if w <= keys[0][0]:
            return keys[0][1:]
        for a, b in zip(keys, keys[1:]):
            if a[0] <= w <= b[0]:
                e = _smooth((w - a[0]) / max(b[0] - a[0], 1e-6))
                lerp = lambda u, v: tuple(u[i] + (v[i] - u[i]) * e for i in range(3))  # noqa: E731
                return lerp(a[1], b[1]), lerp(a[2], b[2]), a[3] + (b[3] - a[3]) * e
        return keys[-1][1:]

    def rig(w):
        gx, gz = ground(ctx.state(w)) if sm <= 0 else smoothed(ctx, w, ground, min(sm, 0.25), 5)
        off, aim, focal = placement(w)
        if axes == "world":
            return (gx + off[0], off[1], gz + off[2]), (gx + aim[0], aim[1], gz + aim[2]), focal
        y = math.radians(heading(w))
        fx, fz = math.sin(y), math.cos(y)
        lx, lz = math.cos(y), -math.sin(y)  # local +X (left)
        cam = (gx + lx * off[0] + fx * off[2], off[1], gz + lz * off[0] + fz * off[2])
        look = (gx + lx * aim[0] + fx * aim[2], aim[1], gz + lz * aim[0] + fz * aim[2])
        return cam, look, focal

    def at(u, w, st):
        if park is not None and w >= park:
            cam, look0, focal = rig(park)
            p = st["points"][who]
            tgt = p.get(args.get("park_look", "chest")) or p.get("centre")
            # glide from the rig's own aim onto the subject over 0.3 s, then hold it
            e = _smooth((w - park) / (0.3 * world.fps))
            look = tuple(look0[i] + (tgt[i] - look0[i]) * e for i in range(3))
        else:
            cam, look, focal = rig(w)
        sh = args.get("shake", 0.0)
        if sh:
            s = w / 24.0
            n = lambda a, b, c: math.sin(s * a + b) + 0.5 * math.sin(s * a * 2.7 + c) + 0.25 * math.sin(s * a * 6.1 + b + c)  # noqa: E731
            d = math.dist(cam, look)
            cam = (cam[0], cam[1] + 0.012 * sh * n(23, 0.3, 1.7), cam[2])
            k = math.radians(0.35 * sh) * d
            look = (look[0] + k * n(17, 1.1, 0.4), look[1] + k * n(29, 2.2, 0.9), look[2] + k * n(11, 0.5, 2.0))
            return {"cam": cam, "look": look, "focal": focal, "roll": 0.4 * sh * n(13, 0.7, 2.9)}
        return {"cam": cam, "look": look, "focal": focal}

    return at


def checks(args, world, ctx, frames):
    return [("ℹ", f"rig on {args['subject']}: {len(args['keys'])} placement key(s)" + (f", parks at {args['park_at']}" if args.get("park_at") else ""))]
