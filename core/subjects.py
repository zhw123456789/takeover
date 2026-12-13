"""What a camera can point at, resolved against the world state: a figure, a pair, a vehicle, an object or group.
Also ray/box helpers for occlusion and collision checks."""
import math


def figure_box(pts, pad=0.18):
    xs = [p[0] for k, p in pts.items() if k != "yaw" and k != "tip"]
    ys = [p[1] for k, p in pts.items() if k != "yaw" and k != "tip"]
    zs = [p[2] for k, p in pts.items() if k != "yaw" and k != "tip"]
    return (min(xs) - pad, 0.0, min(zs) - pad), (max(xs) + pad, max(ys) + 0.12, max(zs) + pad)


def torso_box(pts, pad=0.2):
    """Solid body volume (pelvis/chest/head column) for occlusion and collisions; limbs are too thin to matter."""
    core = [pts[k] for k in ("pelvis", "chest", "head") if k in pts]
    xs, zs = [p[0] for p in core], [p[2] for p in core]
    return (min(xs) - pad, 0.0, min(zs) - pad), (max(xs) + pad, max(p[1] for p in core) + 0.12, max(zs) + pad)


def union(boxes):
    return tuple(min(b[0][i] for b in boxes) for i in range(3)), tuple(max(b[1][i] for b in boxes) for i in range(3))


def subject_box(world, st, ref):
    if isinstance(ref, list):
        return union([subject_box(world, st, r) for r in ref])
    if ref.startswith("pair:"):
        return union([subject_box(world, st, r) for r in ref[5:].split(",")])
    if ref in st["points"]:
        pts = st["points"][ref]
        if "box" in pts:  # vehicles carry their own box
            return pts["box"]
        return figure_box(pts)
    if ref in world.d.get("groups", {}):
        return union([subject_box(world, st, r) for r in world.d["groups"][ref]])
    if ref in world.objects:
        o = world.objects[ref]
        (sx, sy, sz), (x, y, z) = o["size"], o["pos"]
        return (x - sx / 2, y, z - sz / 2), (x + sx / 2, y + sy, z + sz / 2)
    raise KeyError(f"unknown subject {ref!r}")


def subject_point(world, st, ref, part=None):
    """A point to aim at / check: figure part (head, chest, tip...), vehicle point, or box centre."""
    if ref in st["points"]:
        pts = st["points"][ref]
        return tuple(pts.get(part or "chest") or pts.get("centre"))
    lo, hi = subject_box(world, st, ref)
    return tuple((lo[i] + hi[i]) / 2 for i in range(3))


def centre(box):
    return tuple((box[0][i] + box[1][i]) / 2 for i in range(3))


def ray_box(o, d, lo, hi):
    """Distance along the ray o + t d (|d| = 1) to the box, or None."""
    tmin, tmax = -1e9, 1e9
    for i in range(3):
        if abs(d[i]) < 1e-12:
            if o[i] < lo[i] or o[i] > hi[i]:
                return None
            continue
        t1, t2 = (lo[i] - o[i]) / d[i], (hi[i] - o[i]) / d[i]
        t1, t2 = min(t1, t2), max(t1, t2)
        tmin, tmax = max(tmin, t1), min(tmax, t2)
        if tmin > tmax:
            return None
    return tmin if tmax > 0 else None


def occluders(cam, point, boxes, skip=()):
    """Names of boxes between the camera and the point."""
    d = tuple(point[i] - cam[i] for i in range(3))
    L = math.sqrt(sum(v * v for v in d))
    d = tuple(v / L for v in d)
    hits = []
    for name, lo, hi in boxes:
        if name in skip or inside(point, lo, hi):  # bodies interpenetrating at contact: touching, not hiding
            continue
        t = ray_box(cam, d, lo, hi)
        if t is not None and 0.05 < t < L - 0.12:
            hits.append(name)
    return hits


def inside(p, lo, hi, pad=0.0):
    return all(lo[i] - pad <= p[i] <= hi[i] + pad for i in range(3))


def probe_points(world, st, ref):
    """Several points spread over a subject, to measure how much of it a camera actually sees."""
    if ref in st["points"]:
        pts = st["points"][ref]
        if "box" in pts:
            (lo, hi) = pts["box"]
        else:
            return [tuple(pts[k]) for k in ("head", "chest", "pelvis", "hand_R", "hand_L", "foot_L", "foot_R") if k in pts]
    else:
        lo, hi = subject_box(world, st, ref)
    c = tuple((lo[i] + hi[i]) / 2 for i in range(3))
    out = [c]
    for fx in (0.2, 0.8):
        for fz in (0.2, 0.8):
            out.append((lo[0] + (hi[0] - lo[0]) * fx, lo[1] + (hi[1] - lo[1]) * 0.75, lo[2] + (hi[2] - lo[2]) * fz))
    return out


def visible_fraction(world, st, cam, ref, boxes):
    pts = probe_points(world, st, ref)
    seen = sum(1 for p in pts if not occluders(cam, p, boxes, skip=(ref,)))
    return seen / len(pts)
