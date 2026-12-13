"""fly: cameras for 3D-flown subjects (an FPV quad, skills/story/vehicles "flight") and for smooth aerial coverage.
mode "body"  : the camera IS on the subject's body with its full attitude (pitch + roll): `offset` / `aim` in the body
               frame (+Z forward, +X left, +Y up); the horizon rolls with every bank and barrel roll (an FPV view).
               `uptilt_deg` tilts the lens up on its mount (FPV cameras sit tilted up ~25° because the quad flies nose down).
mode "trail" : rides the subject's own flight path `trail_s` seconds behind it, `lift` m higher, lens on the subject now
               (a chase drone following the FPV through every gap); `bank_follow` (0–1) leans the horizon with its banks.
mode "track" : smooth aerial / tabletop follow of one subject or the weighted centre of several (`subjects`:
               [id, ...] or [[id, w], ...]): camera = smoothed target + `offset`, in world axes (`frame: "world"`, a
               model-like overview whose orientation never changes) or in the first subject's smoothed heading
               (`frame: "heading"`, a helicopter behind the car); `smooth_s` = averaging window, `aim` = offset of the look point.
All modes: focal_mm, roll (extra), shake (0–2, rig vibration)."""
import math

from core.camlib import smoothed
from core.mat import add, apply, cross, dot, norm, rx, ry, sub

VERSION = "0.1"


def lens_roll(cam, look, up):
    """Roll (deg, about the lens axis) that turns the default horizon-level camera so its up vector matches `up`."""
    d = norm(sub(look, cam))
    u0 = sub((0.0, 1.0, 0.0), tuple(d[1] * v for v in d))
    if math.sqrt(dot(u0, u0)) < 1e-6:
        return 0.0
    u0 = norm(u0)
    r0 = cross(d, u0)  # screen right
    return math.degrees(math.atan2(-dot(up, r0), dot(up, u0)))


def _shake(sh, w, cam, look, roll, R=None):
    if not sh:
        return cam, look, roll
    s = w / 24.0
    n = lambda a, b, c: math.sin(s * a + b) + 0.5 * math.sin(s * a * 2.7 + c) + 0.25 * math.sin(s * a * 6.1 + b + c)  # noqa: E731
    d = math.dist(cam, look)
    k = math.radians(0.35 * sh) * d
    look = add(look, (k * n(17, 1.1, 0.4), k * n(29, 2.2, 0.9), k * n(11, 0.5, 2.0)))
    return (cam[0], cam[1] + 0.01 * sh * n(23, 0.3, 1.7), cam[2]), look, roll + 0.5 * sh * n(13, 0.7, 2.9)


def _centre(st, subjects):
    ws = [(x, 1.0) if isinstance(x, str) else (x[0], x[1]) for x in subjects]
    tw = sum(k for _, k in ws) or 1.0
    return tuple(sum((st["points"][x].get("centre") or st["points"][x].get("chest"))[i] * k for x, k in ws) / tw for i in range(3))


def compile(args, world, ctx):
    mode = args.get("mode", "body")
    focal, roll0, sh = args.get("focal_mm", 14 if mode == "body" else 35), args.get("roll", 0.0), args.get("shake", 0.0)
    fps = world.fps

    if mode == "body":
        who = args["subject"]
        off = tuple(args.get("offset", (0.0, 0.03, 0.16)))
        tilt = math.radians(args.get("uptilt_deg", 25.0))
        aim = tuple(args.get("aim", (0.0, off[1] + 10 * math.sin(tilt), off[2] + 10 * math.cos(tilt))))

        def at(u, w, st):
            p = st["points"][who]
            R = p.get("rot") or ry(p.get("yaw", 0.0))
            base = p["centre"]
            cam, look = add(base, apply(R, off)), add(base, apply(R, aim))
            r = lens_roll(cam, look, apply(R, (0.0, 1.0, 0.0))) + roll0
            cam, look, r = _shake(sh, w, cam, look, r)
            return {"cam": cam, "look": look, "focal": focal, "roll": r}
        return at

    if mode == "trail":
        who, ts, lift = args["subject"], args.get("trail_s", 0.3), args.get("lift", 0.6)
        side = args.get("side", 0.0)  # metres to the subject's left (+) / right (-) of its past position
        bank = args.get("bank_follow", 0.0)

        def at(u, w, st):
            past = ctx.state(max(0.0, w - ts * fps))["points"][who]
            p = st["points"][who]
            c = past["centre"]
            yaw = math.radians(past.get("yaw", 0.0))
            cam = (c[0] + side * math.cos(yaw), c[1] + lift, c[2] - side * math.sin(yaw))
            look = add(p["centre"], tuple(args.get("aim", (0.0, 0.0, 0.0))))
            r = roll0 + bank * 40.0 * math.sin(math.radians(past.get("roll", 0.0)))
            cam, look, r = _shake(sh, w, cam, look, r)
            return {"cam": cam, "look": look, "focal": focal, "roll": r}
        return at

    subs = args.get("subjects") or [args["subject"]]
    off, aim = tuple(args.get("offset", (0.0, 30.0, -30.0))), tuple(args.get("aim", (0.0, 0.0, 0.0)))
    win = args.get("smooth_s", 1.5)
    lead = subs[0] if isinstance(subs[0], str) else subs[0][0]

    def m(s2):
        c = _centre(s2, subs)
        y = math.radians(s2["points"][lead].get("yaw", 0.0))
        return (*c, math.sin(y), math.cos(y))

    def at(u, w, st):
        v = smoothed(ctx, w, m, win, 9)
        c = v[:3]
        if args.get("frame", "world") == "heading":
            R = ry(math.degrees(math.atan2(v[3], v[4])))
            cam, look = add(c, apply(R, off)), add(c, apply(R, aim))
        else:
            cam, look = add(c, off), add(c, aim)
        cam, look, r = _shake(sh, w, cam, look, roll0)
        return {"cam": cam, "look": look, "focal": focal, "roll": r}
    return at


def checks(args, world, ctx, frames):
    mode = args.get("mode", "body")
    if mode == "body":
        rs = [f.get("roll", 0.0) for f in frames]
        return [("ℹ", f"on {args['subject']}'s body with its attitude: lens roll {min(rs):+.0f}…{max(rs):+.0f}°; collision with {args['subject']} is expected")]
    if mode == "trail":
        return [("ℹ", f"rides {args['subject']}'s flight path {args.get('trail_s', 0.3)} s behind, {args.get('lift', 0.6)} m higher")]
    return [("ℹ", f"smoothed {args.get('frame', 'world')}-frame follow over {args.get('smooth_s', 1.5)} s")]


__all__ = ["compile", "checks", "lens_roll", "rx"]
