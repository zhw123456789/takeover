"""mount: a camera rigidly fixed to a moving subject (car rigs, helmet / shoulder rigs). It inherits every bump and
turn of the subject, which is what sells speed. Presets (subject frame: +Z forward, +X left, +Y up):
  hood          on the hood, looking forward past the bonnet          (vehicles)
  bumper_back   on the front bumper, looking back at the windshield / driver
  door          on the driver door, looking forward along the flank
  rear          behind and low, looking forward over the roof (the "chasing" view)
  shoulder      behind a figure's shoulder, looking where they look   (figures)
  face          in front of a figure's face, looking back at them
or give offset [x, y, z] + aim [x, y, z] in the subject frame. focal_mm defaults per preset.
`look_at`: <subject> keeps the lens on another subject (heli cam; a figure's chest); a list [subject, ...] or
[[subject, weight], ...] aims at their weighted centre (a heli camera holding both cars of a chase). `frame: "line"` (with look_at) orients the
offset along the line to that subject instead of the body's yaw: a steady over-the-shoulder that does not spin with every step. `shake` (0–2): deterministic rig vibration (bumps, sub-degree jitter, a little roll) that sells speed.
Opt-in (demo_ambush): `look_at_seq` [[time ref, subject], ...] switches the look_at subject over time (with frame "line"
the smoothing window blends one target into the next: an over-the-shoulder that turns to each attacker in turn);
`eye: true` puts the rig on the figure's head instead of its ground point, so it rises, falls and crouches with the body
(a point-of-view camera that jumps off a roof with its owner)."""
import math

from core.camlib import smoothed
from core.mat import add, apply, ry

VERSION = "0.2"
PRESETS = {  # offset, aim (both in subject frame, metres), focal; vehicle offsets scale with length
    "hood": ((0.0, 1.25, 1.3), (0.0, 1.1, 20.0), 24),
    "bumper_back": ((0.3, 1.25, 3.5), (0.38, 1.3, -0.6), 22),
    "door": ((1.35, 1.0, -0.5), (-0.4, 0.9, 7.0), 16),
    "rear": ((0.0, 1.9, -7.5), (0.0, 1.0, 6.0), 28),
    "shoulder": ((-0.25, 1.65, -0.45), (0.0, 1.45, 3.0), 35),
    "face": ((0.0, 1.6, 0.9), (0.0, 1.6, 0.0), 40),
}


def compile(args, world, ctx):
    who = args["subject"]
    off, aim, f0 = PRESETS[args.get("preset", "hood")] if "offset" not in args else (args["offset"], args["aim"], 35)
    focal = args.get("focal_mm", f0)
    roll = args.get("roll", 0.0)

    seq = sorted((world.t(r), s_) for r, s_ in args["look_at_seq"]) if args.get("look_at_seq") else None

    def who_at(w):  # the look_at subject at story frame w (opt-in sequence; else the fixed look_at)
        if not seq:
            return args.get("look_at")
        cur = seq[0][1]
        for t_, s_ in seq:
            if w >= t_:
                cur = s_
        return cur

    def at(u, w, st):
        p = st["points"][who]
        if "centre" in p:
            base = (p["centre"][0], p.get("base_y", 0.0), p["centre"][2])
        elif args.get("eye"):
            base = tuple(p["head"])
        else:
            base = (p["pelvis"][0], 0.0, p["pelvis"][2])
        R = ry(p.get("yaw", 0.0))
        la = who_at(w)
        if isinstance(la, list):  # opt-in: weighted centre of several subjects
            ws = [(x, 1.0) if isinstance(x, str) else (x[0], x[1]) for x in la]
            cs = [((st["points"][x].get("centre") or st["points"][x].get("chest")), k) for x, k in ws]
            tw = sum(k for _, k in cs) or 1.0
            tgt = tuple(sum(c[i] * k for c, k in cs) / tw for i in range(3))
        else:
            tgt = st["points"][la] if la else None
            tgt = (tgt.get("centre") or tgt.get("chest")) if tgt else None  # vehicles: centre; figures: chest
        if tgt and args.get("frame") == "line":  # over-the-shoulder: subject frame turned toward the other subject,
            # not the body's own (busy) yaw; held like an operator would: base, line and target averaged over smooth_s
            def m(s2):
                a_, b_ = s2["points"][who], s2["points"][who_at(s2["w"])]
                pa, pb = a_.get("centre") or a_["pelvis"], b_.get("centre") or b_["chest"]
                d_ = math.hypot(pb[0] - pa[0], pb[2] - pa[2]) or 1.0
                return (pa[0], pa[2], (pb[0] - pa[0]) / d_, (pb[2] - pa[2]) / d_, *pb)
            v = smoothed(ctx, w, m, args.get("smooth_s", 0.8), 9)
            base, tgt = ((v[0], base[1], v[1]) if not args.get("eye") else (base[0], base[1], base[2])), v[4:7]
            R = ry(math.degrees(math.atan2(v[2], v[3])))
            if seq:  # switching targets can flip the line by ~180°: average the unwrapped angle, not the unit vectors
                half, n_ = args.get("smooth_s", 0.8) * ctx.world.fps / 2, 9
                angs, prev = [], None
                for i in range(n_):
                    q = m(ctx.state(min(max(ctx.w0, w + half * (2 * i / (n_ - 1) - 1)), ctx.w1)))
                    a_ = math.atan2(q[2], q[3])
                    if prev is not None:
                        a_ = prev + (a_ - prev + math.pi) % (2 * math.pi) - math.pi
                    angs.append(a_)
                    prev = a_
                R = ry(math.degrees(sum(angs) / n_))
        cam = add(base, apply(R, off))
        look = add(base, apply(R, aim))
        if tgt:  # rig on one subject, lens locked on another (a heli camera on the car below)
            look = add(tgt, tuple(args.get("aim_offset", (0.0, 0.0, 0.0))))
        sh = args.get("shake", 0.0)  # rig vibration, deterministic: cm-scale bumps + a fraction of a degree of jitter
        if sh:
            s = w / 24.0
            n = lambda a, b, c: math.sin(s * a + b) + 0.5 * math.sin(s * a * 2.7 + c) + 0.25 * math.sin(s * a * 6.1 + b + c)  # noqa: E731
            d = math.dist(cam, look)
            cam = (cam[0], cam[1] + 0.012 * sh * n(23, 0.3, 1.7), cam[2])
            k = math.radians(0.35 * sh) * d
            look = add(look, apply(R, (k * n(17, 1.1, 0.4), k * n(29, 2.2, 0.9), 0.0)))
            return {"cam": cam, "look": look, "focal": focal, "roll": roll + 0.4 * sh * n(13, 0.7, 2.9)}
        return {"cam": cam, "look": look, "focal": focal, "roll": roll}

    return at


def checks(args, world, ctx, frames):
    """Mounted cameras are inside the subject's own box by design: report it as info, not a collision."""
    return [("ℹ", f"rigidly mounted on {args['subject']} ({args.get('preset', 'custom')}); collision with {args['subject']} is expected")]
