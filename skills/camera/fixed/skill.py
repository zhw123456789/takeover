"""fixed: a camera placed by hand in world coordinates: an overview of the whole set ("tabletop model" shot,
establishing wide, surveillance angle). `cam` [x, y, z] + `look` [x, y, z] + focal_mm; optional `drift_deg` swings the
camera around the look point over the range (a slow crane-like reveal) and `dolly` (0–1) moves it that fraction closer;
`crane_deg` lowers the camera's elevation above the look point by that much over the range (negative raises it): with
drift + dolly a descending orbit (bullet time that starts high and lands low); `crane_pow` > 1 keeps it high longer
(the crane happens late in the move, so a tight street orbit does not swing out into the buildings).
`track` (opt-in): [subject, ...] or [[subject, weight], ...] — the whole rig (cam and look) travels with the smoothed,
weighted ground position of those subjects (`track_smooth_s`, default 1.5 s); `cam` / `look` are then offsets from that
point in world axes, so the view never rotates with the cars: a tabletop model sliding under a fixed camera.
`track_fade_m` [near, far]: the 2nd, 3rd ... subjects fade out of the average as they fall from near to far metres behind
the first one (a chase: frame both cars while they are close, stay on the leader once the follower drops away).
`radius_to` + `height_to` (opt-in, replace crane/dolly): the orbit's horizontal radius and height above the look point go
from the start values to these, the radius early (`radius_pow`, default 0.4) and the height late (`height_pow`, default
2.5): the camera closes in while it is still above the roofs, then drops straight down into a narrow street (a bullet time
that starts at a high camera and lands at road level without passing through buildings).
`look_to` (opt-in, demo_ambush): the look point (and the orbit centre with it) glides from `look` to `look_to`, early
(`look_pow`, default 0.5): a bullet time that starts exactly on another camera's frozen framing (its look point) and
settles round the real centre of the action.
`pivot` (opt-in, with `look_to`): the camera itself stays at `cam` and only turns from `look` to `look_to` (`look_pow`
1 for an even move): a pure pan (look points side by side) or tilt (one above the other), no orbit."""
import math

from core.mat import add, apply, ry, scale, sub

VERSION = "0.1"


def compile(args, world, ctx):
    cam0, look, focal = tuple(args["cam"]), tuple(args["look"]), args.get("focal_mm", 35)
    drift, dolly = args.get("drift_deg", 0.0), args.get("dolly", 0.0)

    crane, cpow = args.get("crane_deg", 0.0), args.get("crane_pow", 1.0)
    track = [(t, 1.0) if isinstance(t, str) else (t[0], t[1]) for t in args.get("track") or []]

    fade = args.get("track_fade_m")

    def ground(st2):
        pts = [(st2["points"][s]["centre"] if "centre" in st2["points"][s] else st2["points"][s]["pelvis"], k) for s, k in track]
        if fade:
            a = pts[0][0]
            pts = [pts[0]] + [(p, k * min(1.0, max(0.0, (fade[1] - math.hypot(p[0] - a[0], p[2] - a[2])) / max(fade[1] - fade[0], 1e-6))))
                              for p, k in pts[1:]]
        tw = sum(k for _, k in pts) or 1.0
        return (sum(p[0] * k for p, k in pts) / tw, sum(p[2] * k for p, k in pts) / tw)

    def at(u, w, st):
        e = u * u * (3 - 2 * u)
        if track:
            from core.camlib import smoothed
            gx, gz = smoothed(ctx, w, ground, args.get("track_smooth_s", 1.5), 9)
            c0, lk = add(cam0, (gx, 0.0, gz)), add(look, (gx, 0.0, gz))
        else:
            c0, lk = cam0, look
        v = apply(ry(drift * (e - 0.5)), sub(c0, lk))
        if args.get("look_to"):
            k = e ** args.get("look_pow", 0.5)
            lk = tuple(lk[i] + (args["look_to"][i] - look[i]) * k for i in range(3))
            if args.get("pivot"):  # opt-in: the camera stays put and only turns — a pure pan / tilt from look to look_to
                return {"cam": c0, "look": lk, "focal": focal}
        if "radius_to" in args:
            hd0 = math.hypot(v[0], v[2]) or 1e-6
            hd = hd0 + (args["radius_to"] - hd0) * e ** args.get("radius_pow", 0.4)
            h = v[1] + (args["height_to"] - v[1]) * e ** args.get("height_pow", 2.5)
            return {"cam": add(lk, (v[0] / hd0 * hd, h, v[2] / hd0 * hd)), "look": lk, "focal": focal}
        if crane:
            d, hd = math.sqrt(sum(a * a for a in v)), math.hypot(v[0], v[2])
            el, az = math.atan2(v[1], hd) - math.radians(crane * e ** cpow), math.atan2(v[0], v[2])
            v = (d * math.cos(el) * math.sin(az), d * math.sin(el), d * math.cos(el) * math.cos(az))
        return {"cam": add(lk, scale(v, 1 - dolly * e)), "look": lk, "focal": focal}

    if args.get("ride"):  # opt-in (demo_table): cam + look shift with one figure's smoothed head (seated single -> it stands up)
        from core.camlib import smoothed
        base_at, who, kk = at, args["ride"], args.get("ride_k", [1.0, 1.0, 1.0])
        kl = args.get("ride_look_k", kk)  # look-only following (camera kk = 0): an operator panning / tilting after the actor
        h0 = ctx.state(world.t(args["ride_from"]) if args.get("ride_from") is not None else ctx.w0)["points"][who]["head"]

        def at(u, w, st):  # noqa: F811
            c = base_at(u, w, st)
            h = smoothed(ctx, w, lambda s2: tuple(s2["points"][who]["head"]), args.get("ride_smooth_s", 0.5), 9)
            d = tuple(h[i] - h0[i] for i in range(3))
            return {**c, "cam": add(c["cam"], tuple(d[i] * kk[i] for i in range(3))), "look": add(c["look"], tuple(d[i] * kl[i] for i in range(3)))}

    return at


def checks(args, world, ctx, frames):
    d = math.dist(args["cam"], args["look"])
    tr = f", travelling with {args['track']}" if args.get("track") else ""
    return [("ℹ", f"hand-placed camera {d:.0f} m from its look point, drift {args.get('drift_deg', 0)}°{tr}")]
