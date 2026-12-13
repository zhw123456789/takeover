"""path: a camera flown along a smooth spline through hand-placed waypoints, with a separate aim table (a one-take /
fly-through: over a roof, in through a window, past the actors, into a painting).

args
  points  [[time, x, y, z], ...]       the camera passes exactly through each point at its time. time: story seconds (number)
                                       or a time ref string ("event:x3_contact-0.4s", "f120" = story frame 120).
  aims    [[time, target(, opts)], ...] where the lens points; between two keys the direction turns smoothly (slerp, smoothstep).
          target: [x, y, z] | "ahead" (down the path, `ahead_s` seconds ahead) | "<subject>" | "<subject>.<part>"
          (hero.tip, assassin.head ...) | "pair:a,b" | an object or group id. opts: {"lead_s": s} look where the target will be.
  focal   mm, or [[time, mm], ...] (smoothstep between keys)
  roll    [[time, deg], ...] extra lens roll (optional); bank (0–1): lean into turns like a drone (from the path's lateral
          acceleration, coordinated-turn angle × bank, capped at bank_max_deg, smoothed over 0.4 s)
  ahead_s 0.4; aim_smooth_s 0.4 (subject targets are averaged over this window so a flailing arm does not shake the lens)
  clearance_m 0.3: every frame the camera must stay this far from all geometry (static set, hinged props, bodies, blades);
          checks() reports the closest approach per class and any frame-to-frame segment that passes through a box (✗).

Geometry: centripetal Catmull–Rom through the points (no cusps or loops between close points); timing: a monotone cubic
(Fritsch–Carlson) from time to arc length through the keys (the camera never backs up, speed is continuous).
`clearance(world, frames)` is importable for numbers / reports (per frame distances + the closest objects)."""
import bisect
import math

from core.mat import add, norm, scale, sub
from core.subjects import subject_point, torso_box

VERSION = "0.1"
G = 9.81


def _time(world, v):
    """story frame from seconds (number) or a ref string (event:..., f123)."""
    if isinstance(v, (int, float)):
        return float(v) * world.fps
    if isinstance(v, str) and v.startswith("f") and v[1:].replace(".", "", 1).isdigit():
        return float(v[1:])
    return world.t(v)


# ---- spline ----------------------------------------------------------------------------------------------------------
def _cr(p0, p1, p2, p3, u, alpha=0.5):
    """Centripetal Catmull-Rom point between p1 and p2 at u in [0, 1] (Barry-Goldman)."""
    def tj(ti, a, b):
        return ti + max(math.dist(a, b), 1e-4) ** alpha
    t0 = 0.0
    t1 = tj(t0, p0, p1)
    t2 = tj(t1, p1, p2)
    t3 = tj(t2, p2, p3)
    t = t1 + (t2 - t1) * u

    def lerp(a, b, ta, tb):
        k = (t - ta) / (tb - ta)
        return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))
    a1, a2, a3 = lerp(p0, p1, t0, t1), lerp(p1, p2, t1, t2), lerp(p2, p3, t2, t3)
    b1, b2 = lerp(a1, a2, t0, t2), lerp(a2, a3, t1, t3)
    return lerp(b1, b2, t1, t2)


def _pchip(xs, ys):
    """Monotone cubic interpolant (Fritsch–Carlson) -> f(x), clamped outside."""
    n = len(xs)
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, n - 1):
        if d[i - 1] * d[i] <= 0:
            m[i] = 0.0
        else:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])

    def f(x):
        if x <= xs[0]:
            return ys[0] + m[0] * (x - xs[0])
        if x >= xs[-1]:
            return ys[-1] + m[-1] * (x - xs[-1])
        i = min(bisect.bisect_right(xs, x) - 1, n - 2)
        t = (x - xs[i]) / h[i]
        h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
        return h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1]
    return f


class Spline:
    """Waypoints [(frame, (x, y, z))] -> pos(frame): exact at the keys, smooth between, arc length monotone in time."""

    def __init__(self, keys, dense=120):
        self.keys = sorted(keys)
        P = [p for _, p in self.keys]
        ext = [tuple(2 * P[0][i] - P[1][i] for i in range(3))] + P + [tuple(2 * P[-1][i] - P[-2][i] for i in range(3))]
        self.pts, self.s, knots = [P[0]], [0.0], [0.0]
        for k in range(len(P) - 1):
            for j in range(1, dense + 1):
                q = _cr(ext[k], ext[k + 1], ext[k + 2], ext[k + 3], j / dense)
                self.s.append(self.s[-1] + math.dist(self.pts[-1], q))
                self.pts.append(q)
            knots.append(self.s[-1])
        self.length = self.s[-1]
        self.knots = knots
        self.s_of_t = _pchip([f for f, _ in self.keys], knots)

    def at_s(self, s):
        s = min(max(s, 0.0), self.length)
        i = min(bisect.bisect_right(self.s, s) - 1, len(self.s) - 2)
        k = (s - self.s[i]) / max(self.s[i + 1] - self.s[i], 1e-9)
        return tuple(self.pts[i][j] + (self.pts[i + 1][j] - self.pts[i][j]) * k for j in range(3))

    def pos(self, f):
        return self.at_s(self.s_of_t(f))


def _slerp(a, b, e):
    dot = max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))
    om = math.acos(dot)
    if om < 1e-5:
        return a
    if math.pi - om < 1e-3:  # opposite: turn through a horizontal perpendicular
        mid = norm((-a[2], 0.0, a[0])) if abs(a[1]) < 0.99 else (1.0, 0.0, 0.0)
        return _slerp(a, mid, e * 2) if e < 0.5 else _slerp(mid, b, e * 2 - 1)
    s = math.sin(om)
    return tuple(math.sin((1 - e) * om) / s * x + math.sin(e * om) / s * y for x, y in zip(a, b))


def _ss(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _keyed(keys, f, default):
    """[(frame, value)] -> smoothstep-interpolated value at f."""
    if not keys:
        return default
    if f <= keys[0][0]:
        return keys[0][1]
    for (f0, v0), (f1, v1) in zip(keys, keys[1:]):
        if f <= f1:
            return v0 + (v1 - v0) * _ss((f - f0) / max(f1 - f0, 1e-6))
    return keys[-1][1]


def compile(args, world, ctx):
    fps = world.fps
    sp = Spline([(_time(world, k[0]), tuple(k[1:4])) for k in args["points"]])
    aims = sorted(((_time(world, a[0]), a[1], (a[2] if len(a) > 2 else {})) for a in args["aims"]), key=lambda a: a[0])
    focal = args.get("focal_mm", args.get("focal", 24))
    fkeys = [(_time(world, t), v) for t, v in focal] if isinstance(focal, list) else []
    rkeys = [(_time(world, t), v) for t, v in args.get("roll", [])]
    ahead = args.get("ahead_s", 0.4) * fps
    sm = args.get("aim_smooth_s", 0.4) * fps
    bank, bmax = args.get("bank", 0.0), args.get("bank_max_deg", 35.0)

    def target(tg, f, opts):
        """(point, distance hint) of an aim key at story frame f."""
        cam = sp.pos(f)
        if tg == "ahead":
            q = sp.pos(f + ahead)
            if math.dist(q, cam) < 1e-3:
                q = add(cam, sub(cam, sp.pos(f - ahead)))
            return add(cam, scale(norm(sub(q, cam)), 6.0))
        if isinstance(tg, (list, tuple)):
            return tuple(tg)
        lead = opts.get("lead_s", 0.0) * fps
        sid, _, part = tg.partition(".") if not tg.startswith("pair:") else (tg, "", "")
        pts = []
        for k in range(5):
            w = min(max(f + lead + sm * (k / 4 - 0.5), 0.0), world.d["frames"] - 1.0)
            pts.append(subject_point(world, ctx.state(w), sid, part or None))
        return tuple(sum(p[i] for p in pts) / 5 for i in range(3))

    def direction(f):
        cam = sp.pos(f)
        if f <= aims[0][0]:
            k0 = k1 = 0
            e = 0.0
        elif f >= aims[-1][0]:
            k0 = k1 = len(aims) - 1
            e = 0.0
        else:
            k0 = max(i for i, a in enumerate(aims) if a[0] <= f)
            k1 = k0 + 1
            e = _ss((f - aims[k0][0]) / max(aims[k1][0] - aims[k0][0], 1e-6))
        p0 = target(aims[k0][1], f, aims[k0][2])
        d0 = norm(sub(p0, cam))
        if k1 == k0 or e <= 0:
            return d0, math.dist(p0, cam)
        p1 = target(aims[k1][1], f, aims[k1][2])
        d1 = norm(sub(p1, cam))
        return norm(_slerp(d0, d1, e)), math.dist(p0, cam) * (1 - e) + math.dist(p1, cam) * e

    def lateral(f):
        h = 2.0
        a, b, c = sp.pos(f - h), sp.pos(f), sp.pos(f + h)
        v = tuple((c[i] - a[i]) / (2 * h / fps) for i in range(3))
        acc = tuple((c[i] - 2 * b[i] + a[i]) / ((h / fps) ** 2) for i in range(3))
        vn = norm(v) if math.sqrt(sum(x * x for x in v)) > 0.3 else (0.0, 0.0, 1.0)
        return vn[2] * acc[0] - vn[0] * acc[2]  # (v̂ × a)·ŷ: > 0 turning left

    def roll_at(f):
        r = _keyed(rkeys, f, 0.0)
        if bank:
            n = 5
            al = sum(lateral(f + 0.2 * fps * (2 * k / (n - 1) - 1)) for k in range(n)) / n
            r += max(-bmax, min(bmax, bank * math.degrees(math.atan2(al, G))))
        return r

    def at(u, w, st):
        cam = sp.pos(w)
        d, dist = direction(w)
        return {"cam": cam, "look": add(cam, scale(d, max(dist, 0.5))), "focal": _keyed(fkeys, w, focal if not fkeys else fkeys[0][1]),
                "roll": roll_at(w)}

    at.notes = [f"path: {len(sp.keys)} waypoints, {len(aims)} aim keys, spline length {sp.length:.1f} m"]
    at.spline = sp
    return at


# ---- clearance --------------------------------------------------------------------------------------------------------
def _box_dist(p, lo, hi):
    """Distance from p to an axis-aligned box (negative inside: depth to the nearest face)."""
    d = [max(lo[i] - p[i], 0.0, p[i] - hi[i]) for i in range(3)]
    out = math.sqrt(sum(v * v for v in d))
    if out > 0:
        return out
    return -min(min(p[i] - lo[i], hi[i] - p[i]) for i in range(3))


def _seg_dist(p, a, b):
    ab = sub(b, a)
    L2 = sum(v * v for v in ab) or 1e-9
    k = max(0.0, min(1.0, sum((p[i] - a[i]) * ab[i] for i in range(3)) / L2))
    return math.dist(p, tuple(a[i] + ab[i] * k for i in range(3)))


def _seg_hits(a, b, lo, hi):
    """Does the segment a->b pass through the box (slab test)?"""
    t0, t1 = 0.0, 1.0
    for i in range(3):
        d = b[i] - a[i]
        if abs(d) < 1e-12:
            if a[i] < lo[i] or a[i] > hi[i]:
                return False
            continue
        u0, u1 = (lo[i] - a[i]) / d, (hi[i] - a[i]) / d
        t0, t1 = max(t0, min(u0, u1)), min(t1, max(u0, u1))
        if t0 > t1:
            return False
    return True


def rotated_statics(world, include_floor=True):
    """Static objects with a full rotation `R` (row-major 3x3, about the box centre, scene axes) or a `yaw` (degrees about
    +Y), as oriented boxes: (id, R, centre, half sizes, world-bounds lo, world-bounds hi). Included even when marked
    `no_collide`: that flag keeps actors from colliding with decoration, but a camera passing through a pitched roof or a
    tile row is still a visible clip. Pivot and axes match backends/blender/build.py."""
    out = []
    for oid, o in world.objects.items():
        if oid in world.dynamic or (not include_floor and oid == "Floor"):
            continue
        if o.get("R"):
            m = o["R"]
            R = ((m[0], m[1], m[2]), (m[3], m[4], m[5]), (m[6], m[7], m[8]))
        elif o.get("yaw"):
            a = math.radians(o["yaw"])
            R = ((math.cos(a), 0.0, math.sin(a)), (0.0, 1.0, 0.0), (-math.sin(a), 0.0, math.cos(a)))
        else:
            continue
        (sx, sy, sz), (x, y, z) = o["size"], o["pos"]
        c, hs = (x, y + sy / 2, z), (sx / 2, sy / 2, sz / 2)
        ext = [sum(abs(R[i][j]) * hs[j] for j in range(3)) for i in range(3)]
        out.append((oid, R, c, hs, tuple(c[i] - ext[i] for i in range(3)), tuple(c[i] + ext[i] for i in range(3))))
    return out


def _to_local(R, c, p):
    """R^T (p - c): a world point in the box's own frame."""
    q = [p[i] - c[i] for i in range(3)]
    return tuple(sum(R[i][j] * q[i] for i in range(3)) for j in range(3))


def clearance(world, frames, include_floor=True):
    """Per frame: the camera's distance to the static set (AABBs), hinged props (oriented boxes), bodies (torso boxes) and
    blades (hand -> tip segments), plus any frame-to-frame segment that passes through a static box."""
    from core.mat import apply
    rotated = rotated_statics(world, include_floor)  # 2026-12-11 fix: pitched roofs etc. were invisible to this check
    rot_ids = {r[0] for r in rotated}
    statics = world.static_boxes(skip=() if include_floor else ("Floor",))
    statics = [b for b in statics if not world.objects[b[0]].get("no_collide") and b[0] not in rot_ids]
    rows = []
    prev = None
    for fr in frames:
        p = tuple(fr["cam"])
        st = world.state_at(fr["w"])
        best = (1e9, None)
        for name, lo, hi in statics:
            d = _box_dist(p, lo, hi)
            if d < best[0]:
                best = (d, name)
        for name, R, c, hs, lo, hi in rotated:
            if best[0] < 1e8 and any(p[i] < lo[i] - best[0] or p[i] > hi[i] + best[0] for i in range(3)):
                continue  # its bounding box is already farther than the best so far
            d = _box_dist(_to_local(R, c, p), tuple(-v for v in hs), hs)
            if d < best[0]:
                best = (d, name)
        dyn = (1e9, None)
        for oid in world.dynamic:
            o = world.objects[oid]
            R, c = world.object_pose(oid, st["channels"])
            q = sub(p, c)
            loc = tuple(sum(R[j][i] * q[j] for j in range(3)) for i in range(3))  # R^T (p - c)
            hs = [v / 2 for v in o["size"]]
            d = _box_dist(loc, tuple(-v for v in hs), tuple(hs))
            if d < dyn[0]:
                dyn = (d, oid)
        body, blade = (1e9, None), (1e9, None)
        for fid, pts in st["points"].items():
            if "box" in pts:
                d = _box_dist(p, *pts["box"])
            else:
                d = _box_dist(p, *torso_box(pts, pad=0.12))
                if "tip" in pts:
                    db = _seg_dist(p, pts["hand_R"], pts["tip"])
                    if db < blade[0]:
                        blade = (db, fid)
            if d < body[0]:
                body = (d, fid)
        cross = []
        if prev is not None:
            cross = [n for n, lo, hi in statics if _seg_hits(prev, p, lo, hi)]
            cross += [n for n, R, c, hs, lo, hi in rotated
                      if _seg_hits(prev, p, lo, hi)  # broad phase on the world bounds, then exact in the box frame
                      and _seg_hits(_to_local(R, c, prev), _to_local(R, c, p), tuple(-v for v in hs), hs)]
        prev = p
        allmin = min((best, dyn, body, blade), key=lambda x: x[0])
        rows.append({"t": fr["t"], "w": fr["w"], "static": round(best[0], 4), "static_what": best[1], "dynamic": round(dyn[0], 4),
                     "dynamic_what": dyn[1], "body": round(body[0], 4), "body_what": body[1], "blade": round(blade[0], 4),
                     "blade_what": blade[1], "min": round(allmin[0], 4), "min_what": allmin[1], "cross": cross})
    return rows


def checks(args, world, ctx, frames):
    lim = args.get("clearance_m", 0.3)
    fps = world.fps
    C = clearance(world, frames)
    rows = []
    worst = min(C, key=lambda r: r["min"])
    bad = [r for r in C if r["min"] < lim]
    cross = [r for r in C if r["cross"]]
    rows.append(("✗" if bad else "✓", f"clearance ≥ {lim} m on every frame: closest {worst['min']:.2f} m to {worst['min_what']} at screen f{worst['t']}"
                 f" ({worst['w'] / fps:.2f} s)" + (f"; {len(bad)} frames under, first f{bad[0]['t']} ({bad[0]['min_what']})" if bad else "")))
    rows.append(("✗" if cross else "✓", "no frame-to-frame step passes through a wall" if not cross else
                 f"step into f{cross[0]['t']} passes through {', '.join(cross[0]['cross'][:3])}"))
    for key, label in (("static", "set (walls, roof, window frame, furniture)"), ("dynamic", "moving props"), ("body", "bodies"), ("blade", "blades")):
        r = min(C, key=lambda x: x[key])
        if r[key] < 1e8:
            rows.append(("ℹ", f"closest to {label}: {r[key]:.2f} m ({r[key + '_what']}) at {r['w'] / fps:.2f} s"))
    L = sum(math.dist(a["cam"], b["cam"]) for a, b in zip(frames, frames[1:]))
    v = [math.dist(a["cam"], b["cam"]) * fps for a, b in zip(frames, frames[1:])]
    rows.append(("ℹ", f"path length {L:.1f} m, speed {min(v):.2f}–{max(v):.2f} m/s"))
    return rows
