"""vehicles: plausible vehicle motion for any road scene (chases, convoys, traffic, near-misses).

spec = {
  "end_s": 11.5, "axis": ["runner", "police"],
  "vehicles": {
    "runner": {"kind": "car", "color": "#..", "route": [[x, z], ...], "corner_r": 13, "v0": 22, "v_max": 30,
               "grip_g": 0.95, "accel": 4.0, "brake": 8.0, "start_s": 0},
    "police": {"kind": "police", "follow": "runner", "gap": [[t_s, gap_s], ...]},        # same route, time-gapped
              # optional "brake": {"at_s": 2.6, "decel": 9, "to": 6, "hold_s": 0.3, "accel": 4.5} (stop-and-go)
    "truck":  {"kind": "truck", "route": [...], "v0": 11, "near_miss": ["runner", "police"], "target_m": 1.5}
              # timing auto-solved: runner clears it by ≈ target_m, police stays ≥ 1 m clear;
              # "at": [x, z] names the crossing when the runner's route meets this street more than once
              # "between": true -> it crosses after the runner (runner slips past its nose) and blocks the police
    "slowcar": {"kind": "car", "route": [...], "v0": 6, "v_max": 6, "meet": {"who": "runner", "at": [x, z]}}
              # timing auto-solved: it is at `at` when `who` passes there (overtakes, oncoming traffic)
    # opt-ins (2026-12-11), any vehicle except crossing traffic:
    #   "lane": [[t_s, offset_m], ...]   sideways offset from the route (+ = driver's left), eased between keys (lane changes,
    #                                    two trucks closing a gap); the heading follows the drift
    #   "slide": {"at_s", "yaw_deg", "dur_s"}   the body swings sideways (skid) while the path stays put (a cop car
    #                                    braking and going sideways); applied after the grip/g checks, before the clearances
    #   "squeeze": {"between": [left_vid, right_vid], "max_m": 0.5}   threads the gap between two vehicles: exact box-to-box
    #                                    side gaps every frame, events squeeze_in / squeeze_min / squeeze_out, ✗ on contact
    #   "mirrors": true                  door mirrors (0.2 m past the body); in a squeeze a side gap under that clips the mirror:
    #                                    it folds back and throws baked sparks (glowing specks + an orange light)
    #   "tape": true                     red/white reflective tape along the flanks (trucks; motion reads in side views)
    #   "cargo_color": "#.."             paint a truck's box too (default grey: from above a truck would read grey)
    #   "dash_watts": 25                 dashboard glow on the driver (turn down for a camera inside the car)
    #   "beam_watts": 9000               headlight spot (turn down when a camera stares into it or sits right behind a wall)
    # opt-ins (2026-12-11, demo_chase2):
    #   "brush": {"who": "runner", "target_m": 0.35, "max_m": 0.5, "at": "mid"}   on a `meet` (oncoming / overtaken) vehicle:
    #                                    shifted sideways so its closest side-by-side box gap to `who` is target_m (exact,
    #                                    box-to-box); event brush_<vid> on the first / mid / last frame within 1 cm of the
    #                                    minimum; the pair is left out of the 0.5 m clearance check (planned)
    #   "slide": {..., "hold_s": 0.2, "back_s": 0.6}   the skid swings back to straight (a drift through a corner);
    #                                    a list of slides is allowed (events <vid>_slide, <vid>_slide2, ...)
    # opt-in (2026-12-11, demo_fpv): a vehicle with no route but a "flight" flies a full 3D path (kind "fpv": racing quad)
    #   "fpv": {"kind": "fpv", "color": "#..", "led": "#..", "flight": {"keys": [[t_s, "world" | <vid>, [x, y, z]], ...],
    #           "rolls": [[t0_s, dur_s, deg], ...], "gaps": [{"id": "slot", "between": [obj_a, obj_b], "width_m": 2.6}],
    #           "events": [[t_s, id, label], ...], "drag": 0.28}}
    #           keys anchored to a vehicle are offsets in its frame (+x left, +y up, +z fwd) and ride with it; a C1 spline
    #           passes every key at its time. Attitude from physics: thrust ∥ a + g + drag·v (banks into turns, nose down at
    #           speed) + scripted barrel rolls; baked "fly": [[height, pitch, roll], ...] per frame (roll unwrapped), so the
    #           track gets a roll channel. Checks: speed, thrust g, lowest height, prop-tip clearance to the set and to every
    #           car (oriented boxes), side clearances in each named gap (events <vid>_<gap>_in/min/out), <vid>_roll events.
    #   "convertible": true (car / police)   top down: no roof, no rear pillars (a camera in the car can look up and back)
  }}
"end_s": "auto" ends the story when the first axis vehicle is 25 m from the end of its route.
Waypoint corners are filleted with the corner radius; speed is limited by grip (v ≤ √(g·grip·R)), acceleration and
braking (forward/backward passes), so nothing moves faster than the road allows. Checks: speed, lateral g, staying on
road surfaces, clear of buildings and parked cars, vehicle clearances, near-miss margins."""
import math

from core.vehicle import KINDS

VERSION = "0.3"  # opt-ins lane/slide/squeeze/mirrors, then brush + slide back_s / lists (demo_chase2), all 2026-12-11; kept at 0.3 so existing bakes stay byte-identical
G = 9.81
DS = 0.25


class Path:
    def __init__(self, pts, r):
        self.samples = []  # (x, z, heading_deg, curvature)
        P = [tuple(p) for p in pts]
        segs = [P[0]]
        arcs = []
        for i in range(1, len(P) - 1):
            a, b, c = P[i - 1], P[i], P[i + 1]
            u = _unit(b[0] - a[0], b[1] - a[1])
            v = _unit(c[0] - b[0], c[1] - b[1])
            turn = math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])
            t = r * math.tan(abs(turn) / 2)
            t = min(t, math.dist(a, b) / 2, math.dist(b, c) / 2)
            rr = t / math.tan(abs(turn) / 2) if abs(turn) > 1e-6 else 0
            arcs.append((b, u, v, t, rr, turn))
        cur = P[0]
        for k in range(len(P) - 1):
            b = P[k + 1]
            end = b
            if k < len(arcs):
                (bb, u, v, t, rr, turn) = arcs[k]
                end = (bb[0] - u[0] * t, bb[1] - u[1] * t)
            self._line(cur, end)
            if k < len(arcs):
                self._arc(end, u, rr, turn)
                bb, u, v, t, rr, turn = arcs[k]
                cur = (bb[0] + v[0] * t, bb[1] + v[1] * t)
        self.s = [i * DS for i in range(len(self.samples))]
        self.length = self.s[-1]

    def _line(self, a, b):
        L = math.dist(a, b)
        n = max(1, int(L / DS))
        h = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
        for i in range(n):
            u = i / n
            self.samples.append((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, h, 0.0))

    def _arc(self, start, u, rr, turn):
        """Arc from `start` leaving along u; heading convention h = atan2(x, z) (0 = +Z, 90 = +X)."""
        if rr <= 0:
            return
        h = math.atan2(u[0], u[1])
        v_turn = -turn  # cross-product sign is opposite to the heading convention
        sgn = 1 if v_turn > 0 else -1
        cx, cz = start[0] + sgn * rr * math.cos(h), start[1] - sgn * rr * math.sin(h)
        L = rr * abs(turn)
        n = max(1, int(L / DS))
        for i in range(n):
            ph = h + v_turn * i / n
            x, z = cx - sgn * rr * math.cos(ph), cz + sgn * rr * math.sin(ph)
            self.samples.append((x, z, math.degrees(ph), 1.0 / rr))

    def at(self, s):
        """Position/heading at arc length s; beyond the ends, extend straight."""
        if s <= 0:
            x, z, h, _ = self.samples[0]
            r = math.radians(h)
            return x + math.sin(r) * s, z + math.cos(r) * s, h, 0.0
        if s >= self.length:
            x, z, h, _ = self.samples[-1]
            r = math.radians(h)
            d = s - self.length
            return x + math.sin(r) * d, z + math.cos(r) * d, h, 0.0
        i = min(int(s / DS), len(self.samples) - 2)
        u = s / DS - i
        a, b = self.samples[i], self.samples[i + 1]
        dh = (b[2] - a[2] + 180) % 360 - 180
        return a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + dh * u, max(a[3], b[3])


def _unit(x, z):
    n = math.hypot(x, z) or 1.0
    return x / n, z / n


def profile(path, V):
    vmax, v0 = V.get("v_max", 28.0), V.get("v0", 15.0)
    grip, acc, brk = V.get("grip_g", 0.95), V.get("accel", 4.0), V.get("brake", 8.0)
    lim = [min(vmax, math.sqrt(grip * G / k)) if k > 0 else vmax for (_, _, _, k) in path.samples]
    v = lim[:]
    v[0] = min(v0, lim[0])
    for i in range(1, len(v)):
        v[i] = min(v[i], math.sqrt(v[i - 1] ** 2 + 2 * acc * DS))
    for i in range(len(v) - 2, -1, -1):
        v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 2 * brk * DS))
    t = [0.0]
    for i in range(1, len(v)):
        t.append(t[-1] + DS / max((v[i] + v[i - 1]) / 2, 0.5))
    return v, t


def s_at_time(path, v, t, T, v_end):
    """Arc length at time T (seconds since start); before start / after end extrapolate at the end speeds."""
    if T <= 0:
        return v[0] * T
    if T >= t[-1]:
        return path.length + v_end * (T - t[-1])
    lo, hi = 0, len(t) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if t[mid] <= T:
            lo = mid
        else:
            hi = mid
    u = (T - t[lo]) / max(t[hi] - t[lo], 1e-9)
    return path.s[lo] + DS * u


def _brake(out, B, vlim, path, lead, fps, rows, vid):
    """Replace a follower's track after B["at_s"] by physical braking: decel (m/s²) down to `to` m/s, hold `hold_s`,
    then accelerate at `accel` m/s², capped by the road's speed envelope and kept ≥ `min_gap_m` behind the leader."""
    f0 = max(1, int(round(B["at_s"] * fps)))
    if f0 >= len(out) - 1:
        return out
    dec, vmin, acc = B.get("decel", 9.0), B.get("to", 6.0), B.get("accel", 4.5)
    hold, dmin = B.get("hold_s", 0.3), B.get("min_gap_m", 8.0)
    s, v = out[f0][3], (out[f0][3] - out[f0 - 1][3]) * fps
    phase, t_hold, vlow = "brake", 0.0, v
    res = out[:f0 + 1]
    for f in range(f0 + 1, len(out)):
        dt = 1.0 / fps
        if phase == "brake":
            v = max(vmin, v - dec * dt)
            if v <= vmin + 1e-6:
                phase = "hold"
        elif phase == "hold":
            t_hold += dt
            if t_hold >= hold:
                phase = "go"
        else:
            v += acc * dt
        cap = vlim[min(len(vlim) - 1, max(0, int(s / DS)))]
        v = min(v, cap)
        vlow = min(vlow, v)
        s = min(s + v * dt, lead[f][3] - dmin)
        x, z, h, _ = path.at(s)
        res.append([x, z, h, s])
    rows.append(("✓", f"{vid} brakes at {B['at_s']:.1f} s: {dec:.1f} m/s² ({dec / G:.2f} g) down to {vlow * 3.6:.0f} km/h, then back on it"))
    return res


def _interp(keys, T):
    if T <= keys[0][0]:
        return keys[0][1]
    for (a, va), (b, vb) in zip(keys, keys[1:]):
        if T <= b:
            u = (T - a) / (b - a)
            u = u * u * (3 - 2 * u)
            return va + (vb - va) * u
    return keys[-1][1]


def _lane(out, keys, fps):
    """Shift a track sideways by an eased offset (+ = left of travel); the heading turns with the drift."""
    res = []
    n = len(out)
    for f, (x, z, h, s) in enumerate(out):
        off = _interp(keys, f / fps)
        a, b = max(0, f - 1), min(n - 1, f + 1)
        ds = out[b][3] - out[a][3]
        doff = _interp(keys, b / fps) - _interp(keys, a / fps)
        r = math.radians(h)
        res.append([x + off * math.cos(r), z - off * math.sin(r), h + (math.degrees(math.atan2(doff, ds)) if abs(ds) > 1e-6 else 0.0), s])
    return res


def box(x, z, yaw, kind):
    """The vehicle's footprint as 4 corners (x, z), counter-clockwise or not (only distances are used)."""
    K = KINDS[kind]
    hw, hl = K["w"] / 2, K["l"] / 2
    r = math.radians(yaw)
    c, s = math.cos(r), math.sin(r)
    return [(x + px * c + pz * s, z - px * s + pz * c) for px, pz in ((hw, hl), (-hw, hl), (-hw, -hl), (hw, -hl))]


def _seg_d(p, a, b):
    ax, az = b[0] - a[0], b[1] - a[1]
    L = ax * ax + az * az or 1e-12
    u = max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * az) / L))
    return math.hypot(p[0] - a[0] - u * ax, p[1] - a[1] - u * az)


def box_gap(A, B):
    """Exact distance between two convex footprints (0 when they touch or overlap: separating-axis test)."""
    for P in (A, B):
        for i in range(len(P)):
            e = (P[(i + 1) % len(P)][0] - P[i][0], P[(i + 1) % len(P)][1] - P[i][1])
            n = (-e[1], e[0])
            pa = [q[0] * n[0] + q[1] * n[1] for q in A]
            pb = [q[0] * n[0] + q[1] * n[1] for q in B]
            if max(pa) < min(pb) or max(pb) < min(pa):
                break
        else:
            continue
        break
    else:
        return 0.0
    return min(min(_seg_d(p, Q[i], Q[(i + 1) % len(Q)]) for i in range(len(Q))) for P, Q in ((A, B), (B, A)) for p in P)


def alongside(a, b):
    """Do two footprints overlap along a's heading (one is beside the other, not ahead/behind)?"""
    (x0, z0), (x1, z1) = a[0], a[3]  # front-left, back-left corners of a: its length axis
    ux, uz = x0 - x1, z0 - z1
    L = math.hypot(ux, uz) or 1.0
    ux, uz = ux / L, uz / L
    pa = [q[0] * ux + q[1] * uz for q in a]
    pb = [q[0] * ux + q[1] * uz for q in b]
    return min(max(pa), max(pb)) - max(min(pa), min(pb)) > 0


def _squeeze(vid, V, Vs, pos, fps, rows, events):
    """Side gaps of `vid` threading between two vehicles; mirror clips -> fold frame + baked sparks."""
    import random
    from core.vehicle import MIRROR
    Q = V["squeeze"]
    L, R = Q["between"]
    mx = Q.get("max_m", 0.5)
    N = len(pos[vid])
    gaps = []
    for f in range(N):
        me = box(*pos[vid][f][:3], Vs[vid]["kind"])
        row = []
        for o in (L, R):
            ob = box(*pos[o][f][:3], Vs[o]["kind"])
            row.append(round(box_gap(me, ob), 3) if alongside(me, ob) else None)
        gaps.append(row)
    fr = [f for f in range(N) if any(g is not None for g in gaps[f])]
    out = {"between": [L, R], "gaps": gaps}
    if not fr:
        rows.append(("✗", f"squeeze {vid}: never alongside {L} / {R} → retime the vehicles"))
        return out, None, None
    mins = []
    for k, o in enumerate((L, R)):
        g = [(gaps[f][k], f) for f in fr if gaps[f][k] is not None]
        mins.append(min(g) if g else (None, None))
    (gl, fl), (gr, frr) = mins
    ok = all(m is not None and 0 < m <= mx for m in (gl, gr))
    rows.append(("✓" if ok else "✗" if (gl == 0 or gr == 0) else "⚠",
                 f"squeeze {vid} between {L} (left) and {R} (right): closest {gl:.2f} m left at {fl / fps:.2f} s, {gr:.2f} m right at "
                 f"{frr / fps:.2f} s (want 0 < gap ≤ {mx} m; exact box-to-box)"))
    rows.append(("ℹ", f"squeeze {vid}: alongside from {fr[0] / fps:.2f} s to {fr[-1] / fps:.2f} s ({(fr[-1] - fr[0] + 1) / fps:.2f} s between the two)"))
    fmin = fl if gl <= gr else frr
    events += [{"id": "squeeze_in", "f": fr[0], "kind": "squeeze", "actor": vid, "subject": L},
               {"id": "squeeze_min", "f": fmin, "kind": "squeeze", "actor": vid, "subject": L if gl <= gr else R, "clearance": min(gl, gr)},
               {"id": "squeeze_out", "f": fr[-1], "kind": "squeeze", "actor": vid, "subject": R}]
    fold, sparks = {}, []
    if V.get("mirrors"):
        rnd = random.Random(Q.get("seed", 7))
        K = KINDS[Vs[vid]["kind"]]
        for k, side in enumerate("LR"):
            hit = [f for f in fr if gaps[f][k] is not None and gaps[f][k] < MIRROR]
            if not hit:
                rows.append(("ℹ", f"squeeze {vid}: {side} mirror clear ({mins[k][0]:.2f} m ≥ {MIRROR} m reach)"))
                continue
            fold[side] = hit[0]
            sx = 1 if side == "L" else -1
            span = hit[:Q.get("spark_frames", 10)]
            for f in span:
                x, z, h = pos[vid][f][:3]
                v = (pos[vid][min(f + 1, N - 1)][3] - pos[vid][max(f - 1, 0)][3]) * fps / 2
                r = math.radians(h)
                fx, fz, lx, lz = math.sin(r), math.cos(r), math.cos(r), -math.sin(r)
                d = K["l"] * K["cabin"][3] + K["l"] * K["cabin"][2] / 2 - 0.08  # the A-pillar, where the mirror sits (core/vehicle.py)
                px, pz = x + fx * d + lx * sx * (K["w"] / 2 + MIRROR * 0.8), z + fz * d + lz * sx * (K["w"] / 2 + MIRROR * 0.8)
                for j in range(Q.get("sparks_per_frame", 5)):
                    keep = rnd.uniform(0.35, 0.85)  # sparks lag behind the car (they fly backwards past the door)
                    side_v = rnd.uniform(-1.5, 0.6) * sx
                    sparks.append([round(f + j / 5.0, 3), round(px, 3), round(rnd.uniform(0.75, 1.15), 3), round(pz, 3),
                                   round(fx * v * keep + lx * side_v, 3), round(rnd.uniform(0.4, 3.2), 3), round(fz * v * keep + lz * side_v, 3),
                                   round(rnd.uniform(0.18, 0.42), 3)])
            rows.append(("ℹ", f"squeeze {vid}: {side} mirror clipped at {hit[0] / fps:.2f} s (gap {gaps[hit[0]][k]:.3f} m < {MIRROR} m reach): "
                               f"folds back, {len(span) * Q.get('sparks_per_frame', 5)} sparks over {len(span)} frames"))
            events.append({"id": f"mirror_{side}", "f": hit[0], "kind": "contact", "actor": vid, "subject": L if side == "L" else R,
                           "outcome": "scrape", "label": f"{vid}'s {side} mirror clips the {L if side == 'L' else R}"})
    return out, fold, sparks


def _brush(vid, V, Vs, pos, fps, rows, events):
    """Shift `vid` sideways (per-frame lane shift, toward or away from `who`) until its closest side-by-side box gap
    to `who` is target_m. Returns {"who", "gaps": [[f, gap], ...]} (frames where the two are alongside)."""
    B = V["brush"]
    who, tgt, mx = B["who"], B.get("target_m", 0.35), B.get("max_m", 0.5)
    N = len(pos[vid])

    def side_gaps():  # the closest side-by-side pass (one contiguous run of frames)
        out = []
        for f in range(N):
            a, b = box(*pos[who][f][:3], Vs[who]["kind"]), box(*pos[vid][f][:3], Vs[vid]["kind"])
            if alongside(a, b):
                out.append((box_gap(a, b), f))
        if not out:
            return out
        k = out.index(min(out))
        lo, hi = k, k
        while lo > 0 and out[lo - 1][1] == out[lo][1] - 1:
            lo -= 1
        while hi < len(out) - 1 and out[hi + 1][1] == out[hi][1] + 1:
            hi += 1
        return out[lo:hi + 1]
    for _ in range(8):
        g = side_gaps()
        if not g:
            rows.append(("✗", f"brush {vid}↔{who}: never side by side → retime (meet) or move the lanes"))
            return None
        gmin, f = min(g)
        x, z, h = pos[vid][f][:3]
        r = math.radians(h)
        s = 1 if (pos[who][f][0] - x) * math.cos(r) - (pos[who][f][1] - z) * math.sin(r) > 0 else -1  # who on vid's left?
        d = (gmin - tgt) * s if gmin > 0 else -0.6 * s  # overlapping: back off and measure again
        if abs(gmin - tgt) < 1e-4:
            break
        for row in pos[vid]:
            rr = math.radians(row[2])
            row[0], row[1] = row[0] + d * math.cos(rr), row[1] - d * math.sin(rr)
    g = side_gaps()
    gmin = min(v for v, _ in g)
    near = [f for v, f in g if v <= gmin + 0.01]
    f_ev = {"first": near[0], "last": near[-1]}.get(B.get("at", "mid"), near[len(near) // 2])
    rel = math.hypot(pos[who][f_ev][0] - pos[who][max(f_ev - 1, 0)][0] - (pos[vid][f_ev][0] - pos[vid][max(f_ev - 1, 0)][0]),
                     pos[who][f_ev][1] - pos[who][max(f_ev - 1, 0)][1] - (pos[vid][f_ev][1] - pos[vid][max(f_ev - 1, 0)][1])) * fps
    rows.append(("✓" if 0 < gmin <= mx else "✗" if gmin == 0 else "⚠",
                 f"brush {vid}↔{who}: closest {gmin:.2f} m side by side at {f_ev / fps:.2f} s (want 0 < gap ≤ {mx} m; exact box-to-box; "
                 f"closing speed {rel * 3.6:.0f} km/h)"))
    rows.append(("ℹ", f"brush {vid}↔{who}: alongside {g[0][1] / fps:.2f}–{g[-1][1] / fps:.2f} s ({len(g)} frames)"))
    events.append({"id": f"brush_{vid}", "f": f_ev, "kind": "contact", "actor": who, "subject": vid, "outcome": "near_miss",
                   "label": f"{who} brushes past the {vid}", "clearance": round(gmin, 3)})
    return {"who": who, "gaps": [[f, round(v, 3)] for v, f in g]}


def key_point(key, Vs, pos, fps, f):
    """A flight key's position at story frame f: "world" keys stay put, vehicle-anchored keys ride with that vehicle
    (offset in its frame: +x left, +y up, +z forward), so a spline through them follows the car."""
    _, anchor, (a, b, c) = key[:3]
    if anchor == "world":
        return (a, b, c)
    P = pos[anchor]
    k = max(0.0, min(f, len(P) - 1.0))
    i = min(int(k), len(P) - 2)
    u = k - i
    x = P[i][0] + (P[i + 1][0] - P[i][0]) * u
    z = P[i][1] + (P[i + 1][1] - P[i][1]) * u
    h = P[i][2] + ((P[i + 1][2] - P[i][2] + 180) % 360 - 180) * u
    r = math.radians(h)
    return (x + a * math.cos(r) + c * math.sin(r), b, z - a * math.sin(r) + c * math.cos(r))


def flight_path(keys, Vs, pos, fps, N, smooth_s=0.1):
    """Position per story frame through time-stamped keys: each key is placed where its anchor is at the key's time,
    then a non-uniform Catmull-Rom (Hermite) spline in time through them (passes every key at its time), then a Gaussian
    of sigma smooth_s seconds so the acceleration (and with it the attitude) has no jumps at the keys."""
    K = sorted(keys, key=lambda k: k[0])
    ts = [k[0] for k in K]
    pts = [key_point(k, Vs, pos, fps, k[0] * fps) for k in K]
    out = []
    for f in range(N):
        t = f / fps
        if t <= ts[0] or len(K) == 1:
            m = [(pts[1][j] - pts[0][j]) / (ts[1] - ts[0]) for j in range(3)] if len(K) > 1 else [0, 0, 0]
            out.append(tuple(pts[0][j] + m[j] * (t - ts[0]) for j in range(3)))
            continue
        if t >= ts[-1]:
            m = [(pts[-1][j] - pts[-2][j]) / (ts[-1] - ts[-2]) for j in range(3)]
            out.append(tuple(pts[-1][j] + m[j] * (t - ts[-1]) for j in range(3)))
            continue
        i = max(k for k in range(len(ts) - 1) if ts[k] <= t)

        def tan(k):
            if k == 0:
                return [(pts[1][j] - pts[0][j]) / (ts[1] - ts[0]) for j in range(3)]
            if k == len(ts) - 1:
                return [(pts[k][j] - pts[k - 1][j]) / (ts[k] - ts[k - 1]) for j in range(3)]
            d0, d1 = ts[k] - ts[k - 1], ts[k + 1] - ts[k]
            return [((pts[k][j] - pts[k - 1][j]) / d0 * d1 + (pts[k + 1][j] - pts[k][j]) / d1 * d0) / (d0 + d1) for j in range(3)]
        D = ts[i + 1] - ts[i]
        u = (t - ts[i]) / D
        h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
        m0, m1 = tan(i), tan(i + 1)
        out.append(tuple(h00 * pts[i][j] + h10 * D * m0[j] + h01 * pts[i + 1][j] + h11 * D * m1[j] for j in range(3)))
    sg = smooth_s * fps
    if sg > 0.3:
        r = int(3 * sg) + 1
        wk = [math.exp(-0.5 * (d / sg) ** 2) for d in range(-r, r + 1)]
        ext = lambda f: out[f] if 0 <= f < N else tuple(2 * out[0 if f < 0 else N - 1][j] - out[min(max(-f, 0), N - 1) if f < 0 else max(2 * (N - 1) - f, 0)][j] for j in range(3))  # noqa: E731,E501  (point-mirrored ends keep the end velocity)
        out = [tuple(sum(w_ * ext(f + d)[j] for w_, d in zip(wk, range(-r, r + 1))) / sum(wk) for j in range(3)) for f in range(N)]
    return out


def attitude(P, fps, drag=0.28, rolls=(), min_lift=0.25):
    """Quad attitude per frame from its path: the thrust axis is m(a + g + drag·v) (so it banks into turns and leans
    nose-down at speed, like a real quad), the nose follows the horizontal velocity; scripted barrel rolls add on top.
    Returns [(yaw, pitch, roll_unwrapped, speed, thrust_g)] — pitch + = nose down, roll + = right side down."""
    from core.mat import dot, norm, rx as _rx, ry as _ry, apply as _ap, mul as _mul
    N = len(P)
    V = [tuple((P[min(f + 1, N - 1)][j] - P[max(f - 1, 0)][j]) * fps / (min(f + 1, N - 1) - max(f - 1, 0)) for j in range(3)) for f in range(N)]
    A = [tuple((V[min(f + 1, N - 1)][j] - V[max(f - 1, 0)][j]) * fps / max(1, min(f + 1, N - 1) - max(f - 1, 0)) for j in range(3)) for f in range(N)]
    A = [tuple(sum(A[min(max(f + d, 0), N - 1)][j] for d in (-2, -1, 0, 1, 2)) / 5 for j in range(3)) for f in range(N)]  # 5-frame box: steady horizon
    out, head = [], None
    for f in range(N):
        v, a = V[f], A[f]
        wr = 0.0  # inside a scripted roll the roll is the script's, not the path's bank (eased at the window edges)
        for t0, dur, _ in rolls:
            u = (f / fps - t0) / dur
            if 0.0 <= u <= 1.0:
                e = min(1.0, u / 0.2, (1.0 - u) / 0.2)
                wr = max(wr, e * e * (3 - 2 * e))
        tg = math.sqrt((a[0] + drag * v[0]) ** 2 + (a[1] + G + drag * v[1]) ** 2 + (a[2] + drag * v[2]) ** 2) / G  # true load
        a = tuple(x * (1.0 - wr) for x in a)
        T = [a[0] + drag * v[0], a[1] + G + drag * v[1], a[2] + drag * v[2]]
        T[1] = max(T[1], min_lift * G)
        up = norm(T)
        if math.hypot(v[0], v[2]) > 1.5 or head is None:
            head = norm((v[0], 0.0, v[2])) if math.hypot(v[0], v[2]) > 1e-6 else (0.0, 0.0, 1.0)
        fw = norm(tuple(head[j] - dot(head, up) * up[j] for j in range(3)))
        pitch = math.degrees(math.asin(max(-1.0, min(1.0, -fw[1]))))
        yaw = math.degrees(math.atan2(fw[0], fw[2]))
        R0 = _mul(_ry(yaw), _rx(pitch))
        up0, left0 = _ap(R0, (0, 1, 0)), _ap(R0, (1, 0, 0))
        roll = math.degrees(math.atan2(-dot(up, left0), dot(up, up0)))
        t = f / fps
        for t0, dur, deg in rolls:  # scripted barrel roll: +deg rolls to the right, eased in/out
            u = min(1.0, max(0.0, (t - t0) / dur))
            roll += deg * u * u * (3 - 2 * u)
        out.append((yaw, pitch, roll, math.sqrt(sum(x * x for x in v)), tg))
    return out


def point_box(p, lo, hi):
    """Distance from a point to an axis-aligned box (0 inside)."""
    return math.sqrt(sum(max(lo[j] - p[j], 0.0, p[j] - hi[j]) ** 2 for j in range(3)))


def point_obb(p, x, z, yaw, w, l, h):
    """Distance from a point to a vehicle's oriented box (footprint w × l at yaw, from the ground up to h)."""
    r = math.radians(yaw)
    dx, dz = p[0] - x, p[2] - z
    lx, lz = dx * math.cos(r) - dz * math.sin(r), dx * math.sin(r) + dz * math.cos(r)  # into the vehicle frame (x left, z fwd)
    return point_box((lx, p[1], lz), (-w / 2, 0.0, -l / 2), (w / 2, h, l / 2))


def _flight(vid, V, Vs, pos, N, fps, scene, rows, events):
    """3D flight of an air vehicle (kind fpv): path, attitude, prop spin; checks against the set and the cars.
    V["flight"] = {"keys": [[t_s, "world" | vid, [x, y, z]], ...], "rolls": [[t0_s, dur_s, deg], ...], "drag": 0.28,
                   "gaps": [{"id": "passage", "between": [obj_a, obj_b]}], "events": [[t_s, id, label], ...]}"""
    from core.vehicle import KINDS as _K
    Fl = V["flight"]
    P = flight_path(Fl["keys"], Vs, pos, fps, N, Fl.get("smooth_s", 0.1))
    att = attitude(P, fps, Fl.get("drag", 0.28), Fl.get("rolls", ()))
    rad = _K[V["kind"]]["w"] / 2
    track, fly, spin = [], [], 0.0
    for f in range(N):
        yaw, pitch, roll, sp, _ = att[f]
        spin = (spin + 67.0) % 360
        track.append([round(P[f][0], 3), round(P[f][2], 3), round(yaw, 2), round(sp, 2), round(spin, 1), 1])
        fly.append([round(P[f][1], 3), round(pitch, 2), round(roll, 2)])
    info = {"radius_m": rad}
    vmax = max(a[3] for a in att)
    fmax = max(range(N), key=lambda f: att[f][4])
    rows.append(("✓" if vmax <= 45 else "⚠", f"{vid}: top speed {vmax * 3.6:.0f} km/h ({vmax:.1f} m/s)"))
    rows.append(("✓" if att[fmax][4] <= 8 else "⚠", f"{vid}: peak thrust {att[fmax][4]:.1f} g at {fmax / fps:.2f} s (racing quads pull 6–8 g)"))
    hmin = min(range(N), key=lambda f: P[f][1])
    rows.append(("✓" if P[hmin][1] - rad * 0.3 > 0.3 else "✗", f"{vid}: lowest {P[hmin][1]:.2f} m above the road (body centre) at {hmin / fps:.2f} s"))
    statics = [o for o in scene["objects"] if not o.get("no_collide") and o["id"] != "Floor"]
    boxes = [(o["id"], (o["pos"][0] - o["size"][0] / 2, o["pos"][1], o["pos"][2] - o["size"][2] / 2),
              (o["pos"][0] + o["size"][0] / 2, o["pos"][1] + o["size"][1], o["pos"][2] + o["size"][2] / 2)) for o in statics]
    best = (1e9, None, None)
    near = []
    for f in range(N):
        cand = [(point_box(P[f], lo, hi), oid) for oid, lo, hi in boxes if lo[0] - 8 < P[f][0] < hi[0] + 8 and lo[2] - 8 < P[f][2] < hi[2] + 8]
        if cand:
            d, oid = min(cand)
            near.append((f, d - rad, oid))
            if d - rad < best[0]:
                best = (d - rad, oid, f)
    info["closest_static"] = {"m": round(best[0], 3), "object": best[1], "f": best[2]}
    rows.append(("✓" if best[0] > 0.25 else "⚠" if best[0] > 0 else "✗",
                 f"{vid}: closest to the set {best[0]:.2f} m (prop tip to {best[1]}) at {best[2] / fps:.2f} s" if best[1] else f"{vid}: nothing near"))
    info["vehicles"] = {}
    for o, VO in Vs.items():
        if o == vid or o not in pos or _K[VO["kind"]].get("air"):
            continue
        KO = _K[VO["kind"]]
        hgt = 1.62 if VO["kind"] in ("car", "police") else 3.9
        d, fc = min((point_obb(P[f], pos[o][f][0], pos[o][f][1], pos[o][f][2], KO["w"], KO["l"], hgt) - rad, f) for f in range(N))
        info["vehicles"][o] = {"m": round(d, 3), "f": fc}
        rows.append(("✓" if d > 0.3 else "⚠" if d > 0 else "✗", f"{vid} ↔ {o}: closest {d:.2f} m (prop tip to body box) at {fc / fps:.2f} s"))
    info["gaps"] = {}
    for G_ in Fl.get("gaps", []):
        a, b = G_["between"]
        ob = {o["id"]: o for o in scene["objects"]}
        bx = []
        for oid in (a, b):
            o = ob[oid]
            bx.append(((o["pos"][0] - o["size"][0] / 2, o["pos"][1], o["pos"][2] - o["size"][2] / 2),
                       (o["pos"][0] + o["size"][0] / 2, o["pos"][1] + o["size"][1], o["pos"][2] + o["size"][2] / 2)))
        width = G_.get("width_m")
        inside = []
        for f in range(N):
            da, db = point_box(P[f], *bx[0]), point_box(P[f], *bx[1])
            between = all(lo[j] - 0.01 <= P[f][j] <= hi[j] + 0.01 for j in (0, 2) for lo, hi in [(tuple(min(bx[0][0][k], bx[1][0][k]) for k in range(3)),
                                                                                                    tuple(max(bx[0][1][k], bx[1][1][k]) for k in range(3)))])
            if between and da + db < (width or 4.0) + 0.05:
                inside.append((f, da - rad, db - rad))
        if not inside:
            rows.append(("✗", f"{vid}: never threads {G_['id']} between {a} and {b}"))
            continue
        fa = min(inside, key=lambda r: r[1])
        fb = min(inside, key=lambda r: r[2])
        fm = min(inside, key=lambda r: min(r[1], r[2]))
        info["gaps"][G_["id"]] = {"in_f": inside[0][0], "out_f": inside[-1][0], "min_a_m": round(fa[1], 3), "min_b_m": round(fb[2], 3),
                                  "min_f": fm[0], "a": a, "b": b, "frames": len(inside)}
        rows.append(("✓" if min(fa[1], fb[2]) > 0 else "✗",
                     f"{vid} threads {G_['id']} ({inside[0][0] / fps:.2f}–{inside[-1][0] / fps:.2f} s): prop tips {fa[1]:.2f} m from {a}, "
                     f"{fb[2]:.2f} m from {b} (closest each side)"))
        events += [{"id": f"{vid}_{G_['id']}_in", "f": inside[0][0], "kind": "gap", "actor": vid},
                   {"id": f"{vid}_{G_['id']}_min", "f": fm[0], "kind": "gap", "actor": vid},
                   {"id": f"{vid}_{G_['id']}_out", "f": inside[-1][0], "kind": "gap", "actor": vid}]
    for k, (t0, dur, deg) in enumerate(Fl.get("rolls", [])):
        fm = int(round((t0 + dur / 2) * fps))
        events.append({"id": f"{vid}_roll{k + 1}" if k else f"{vid}_roll", "f": fm, "kind": "roll", "actor": vid, "deg": deg})
        rows.append(("✓", f"{vid}: barrel roll {deg:+.0f}° from {t0:.2f} s over {dur:.2f} s (inverted at {fm / fps:.2f} s)"))
    for t, eid, lab in Fl.get("events", []):
        events.append({"id": eid, "f": int(round(t * fps)), "kind": "flight", "actor": vid, "label": lab})
    pitches = [a[1] for a in att]
    banks = [abs(((a[2] + 180) % 360) - 180) for a in att]
    info.update({"top_speed_mps": round(vmax, 2), "peak_thrust_g": round(att[fmax][4], 2), "peak_thrust_f": fmax,
                 "lowest_m": round(P[hmin][1], 3), "lowest_f": hmin, "max_nose_down_deg": round(max(pitches), 1),
                 "max_bank_deg_excl_rolls": round(max(b for f, b in enumerate(banks) if not any(t0 <= f / fps <= t0 + d for t0, d, _ in Fl.get("rolls", []))), 1)})
    rows.append(("ℹ", f"{vid}: nose down up to {max(pitches):.0f}°, bank up to {info['max_bank_deg_excl_rolls']:.0f}° outside the rolls"))
    out = {"kind": V["kind"], "color": V.get("color", "#38ff5a"), "track": track, "fly": fly, "flight_info": info}
    for k in ("led", "led_watts", "led_strength", "led_volume"):
        if k in V:
            out[k] = V[k]
    return out


def circles(x, z, yaw, kind):
    K = KINDS[kind]
    r = K["w"] / 2
    n = max(2, int(K["l"] / K["w"]) + 1)
    h = math.radians(yaw)
    out = []
    for i in range(n):
        d = -K["l"] / 2 + r + (K["l"] - 2 * r) * i / (n - 1)
        out.append((x + math.sin(h) * d, z + math.cos(h) * d))
    return out, r


def gap(a, b):
    (ca, ra), (cb, rb) = a, b
    return min(math.dist(p, q) for p in ca for q in cb) - ra - rb


def compile(spec, scene):
    fps = scene["fps"]
    Vs = spec["vehicles"]
    paths, prof, rows, events = {}, {}, [], []
    pos = {}  # vid -> list per frame (x, z, yaw, v)
    leaders = [k for k, V in Vs.items() if "route" in V and "near_miss" not in V and "meet" not in V]
    for vid in leaders:
        paths[vid] = Path(Vs[vid]["route"], Vs[vid].get("corner_r", 12))
        prof[vid] = profile(paths[vid], Vs[vid])
    if spec.get("end_s", 10) == "auto":
        lead = (spec.get("axis") or leaders)[0]
        p_, (v_, t_) = paths[lead], prof[lead]
        i_end = next((i for i in range(len(p_.s)) if p_.s[i] >= p_.length - 25), len(t_) - 1)
        end_s = round(t_[i_end] + Vs[lead].get("start_s", 0.0), 1)
        rows.append(("✓", f"story length auto: {end_s} s ({lead} is 25 m from the end of its route)"))
    else:
        end_s = spec.get("end_s", 10)
    N = int(round(end_s * fps)) + 1

    def run(vid, start_s=0.0):
        V = Vs[vid]
        p, (v, t) = paths[vid], prof[vid]
        out = []
        for f in range(N):
            s = s_at_time(p, v, t, f / fps - start_s, v[-1])
            x, z, h, _ = p.at(s)
            out.append([x, z, h, s])
        return out

    for vid in leaders:
        pos[vid] = run(vid, Vs[vid].get("start_s", 0.0))
    for vid, V in Vs.items():  # met traffic: be at `at` when `who` passes there
        if "meet" not in V:
            continue
        paths[vid] = Path(V["route"], V.get("corner_r", 12))
        prof[vid] = profile(paths[vid], V)
        who, at = V["meet"]["who"], tuple(V["meet"]["at"])
        f_meet = min(range(N), key=lambda f: math.dist(at, (pos[who][f][0], pos[who][f][1])))
        i_at = min(range(len(paths[vid].samples)), key=lambda i: math.dist(at, paths[vid].samples[i][:2]))
        st = f_meet / fps - prof[vid][1][i_at]
        V["_start"] = round(st, 2)
        pos[vid] = run(vid, st)
        rows.append(("✓", f"{vid} meets {who} at ({at[0]:.0f}, {at[1]:.0f}) at {f_meet / fps:.1f} s (start {st:+.1f} s, solved)"))
    for vid, V in Vs.items():  # followers ride the leader's path, delayed by a gap profile
        if "follow" in V:
            L = V["follow"]
            paths[vid], prof[vid] = paths[L], prof[L]
            v, t = prof[L]
            out = []
            for f in range(N):
                T = f / fps - Vs[L].get("start_s", 0.0) - _interp(V["gap"], f / fps)
                s = s_at_time(paths[L], v, t, T, v[-1])
                x, z, h, _ = paths[L].at(s)
                out.append([x, z, h, s])
            if V.get("brake"):  # a real stop-and-go: brake hard at at_s, hold, then accelerate back (never past the road's limits)
                out = _brake(out, V["brake"], prof[L][0], paths[L], pos[L], fps, rows, vid)
            pos[vid] = out
    for vid, V in Vs.items():  # opt-in lane offsets (lane changes, a gap opening or closing)
        if V.get("lane") and vid in pos:
            pos[vid] = _lane(pos[vid], V["lane"], fps)
            offs = [_interp(V["lane"], f / fps) for f in range(N)]
            rows.append(("✓", f"{vid}: lane offset {min(offs):+.2f}…{max(offs):+.2f} m (+ = left)"))
    brushed, brush_pairs = {}, []
    for vid, V in Vs.items():  # opt-in brush: traffic passing `who` side by side at an exact gap
        if V.get("brush") and vid in pos:
            brushed[vid] = _brush(vid, V, Vs, pos, fps, rows, events)
            brush_pairs.append({vid, V["brush"]["who"]})
    # crossing traffic: solve its start time for the near-miss
    for vid, V in Vs.items():
        if "near_miss" not in V:
            continue
        paths[vid] = Path(V["route"], V.get("corner_r", 12))
        prof[vid] = profile(paths[vid], {**V, "v_max": V.get("v0", 11)})
        a, b = V["near_miss"]
        # where the crossing path meets the leader's, and when each named vehicle passes that point
        tp = paths[vid]
        if V.get("at"):  # the crossing is named (a path can cross the same street twice)
            P_hit = tuple(V["at"])
        else:
            P_hit = min(((x, z) for (x, z, _, _) in tp.samples), key=lambda q: min(math.dist(q, (r[0], r[1])) for r in pos[a][::3]))
        t_pass = {w: min(range(N), key=lambda f: math.dist(P_hit, (pos[w][f][0], pos[w][f][1]))) / fps for w in (a, b) if w}
        s_hit = min(range(len(tp.samples)), key=lambda i: math.dist(P_hit, tp.samples[i][:2])) * DS
        v_t, t_t = prof[vid]
        t_reach = next(t_t[i] for i in range(len(t_t)) if tp.s[i] >= s_hit)
        lo_t, hi_t = t_pass[a] - 3.0, t_pass.get(b, t_pass[a] + 3)  # cross ahead of the first vehicle or between the two
        if V.get("between") and b:  # cut in between the two: the first slips past its nose, it blocks the second
            lo_t = t_pass[a]
        best = None
        target = V.get("target_m", 1.5)
        for k in range(81):  # truck centre crosses the path somewhere between the two passes
            T = lo_t + (hi_t - lo_t) * k / 80
            st = T - t_reach
            trial = run(vid, st)
            ca = min(gap(circles(*trial[f][:3], V["kind"]), circles(*pos[a][f][:3], Vs[a]["kind"])) for f in range(N))
            cb = min(gap(circles(*trial[f][:3], V["kind"]), circles(*pos[b][f][:3], Vs[b]["kind"])) for f in range(N)) if b else ca
            # the first named vehicle gets the scare (clearance near target), the second must stay safely clear
            ahead = 0.3 if T < t_pass[a] else 0.0  # crossing in front of it reads better than behind (it sees it coming)
            sc = -abs(ca - target) + ahead if (ca >= 0.6 and cb >= 1.0) else -100 + min(ca, cb)
            if best is None or sc > best[0]:
                best = (sc, st, trial, ca, cb)
        if best[0] <= -99:
            need = (KINDS[V["kind"]]["l"] + 14 + 2 * 1.2) / max(V.get("v0", 10), 1) + 0.3
            rows.append(("✗", f"{vid} cannot cross between {a} and {b}: they pass {hi_t - lo_t:.1f} s apart, crossing needs ≈{need:.1f} s "
                               f"→ widen {b}'s gap around {lo_t:.1f} s or speed the {V['kind']} up"))
        sc, st, trial, ca, cb = best
        pos[vid] = trial
        V["_start"] = st
        for who, c in ((a, ca), (b, cb)):
            if not who:
                continue
            if who == a:
                ok = "✓" if 0.6 <= c <= 4.0 else ("✗" if c < 0.6 else "⚠")
                rows.append((ok, f"near miss {who}↔{vid}: closest {c:.2f} m (want 0.6–4 m, target {target}; {vid} start {st:+.1f} s, solved)"))
            else:
                rows.append(("✓" if c >= 1.0 else "✗", f"{who} stays clear of {vid}: closest {c:.2f} m (≥ 1 m)"))
            fmin = min(range(N), key=lambda f: gap(circles(*trial[f][:3], V["kind"]), circles(*pos[who][f][:3], Vs[who]["kind"])))
            if who != a and c > 4.0:
                continue  # comfortably clear: not a story event
            events.append({"id": f"near_miss_{vid}" if who == a else f"near_miss_{vid}_{who}", "f": fmin, "kind": "contact", "actor": who, "subject": vid,
                           "outcome": "near_miss", "label": f"{who} just misses the {vid}", "clearance": round(c, 2)})

    # ---- bake: per frame [x, z, yaw, speed, wheel spin] ------------------------------------------------------------
    baked = {}
    for vid, P in pos.items():
        K = KINDS[Vs[vid]["kind"]]
        spin, tr = 0.0, []
        for f in range(N):
            x, z, h, s = P[f]
            s1 = P[min(f + 1, N - 1)][3] if f < N - 1 else s + (s - P[f - 1][3])
            v = (s1 - s) * fps
            spin = (spin + math.degrees(v / fps / K["wheel"])) % 360
            on = 1 if not (Vs[vid].get("near_miss") or Vs[vid].get("meet") or Vs[vid].get("stage")) or -1e-6 <= s <= paths[vid].length + 1e-6 else 0
            tr.append([round(x, 3), round(z, 3), round(h, 2), round(v, 2), round(spin, 1), on])
        baked[vid] = {"kind": Vs[vid]["kind"], "color": Vs[vid].get("color", "#777777"), "track": tr,
                      **{k: Vs[vid][k] for k in ("alt", "searchlight", "search_watts", "search_deg", "strobe_hz", "beam_card", "search_volume", "tape", "cargo_color", "dash_watts", "beam_watts") if k in Vs[vid]}}
        if brushed.get(vid):
            baked[vid]["brush"] = brushed[vid]
        if Vs[vid].get("convertible"):  # opt-in (demo_fpv): top down, see core/vehicle.py
            baked[vid]["convertible"] = True
        # turn events at arc apexes (first frame of max curvature on each arc)
        p = paths[vid]
        in_arc, apex, nturn = False, None, 0
        for f in range(N):
            k = p.at(P[f][3])[3]
            if k > 0 and not in_arc:
                in_arc, apex = True, f
            if in_arc and k == 0:
                mid = (apex + f) // 2
                nturn += 1
                events.append({"id": f"{vid}_turn{nturn}", "f": mid, "kind": "turn", "actor": vid, "subject": vid})
                in_arc = False
        # ---- plausibility guard --------------------------------------------------------------------------------
        vmax = max(r[3] for r in tr)
        latg = 0.0
        for f in range(1, N - 1):
            dh = math.radians((tr[f + 1][2] - tr[f - 1][2] + 180) % 360 - 180) * fps / 2
            latg = max(latg, abs(dh * tr[f][3]) / G)
        acc = max(abs(tr[f + 1][3] - tr[f][3]) * fps for f in range(1, N - 2)) / G
        rows.append(("✓" if vmax <= 45 else "⚠", f"{vid}: top speed {vmax * 3.6:.0f} km/h"))
        rows.append(("✓" if latg <= 1.0 else "⚠" if latg <= 1.3 else "✗",
                     f"{vid}: peak lateral {latg:.2f} g" + (" (drifting)" if 1.0 < latg <= 1.3 else " (impossible: slow the corner)" if latg > 1.3 else "")))
        rows.append(("✓" if acc <= 1.1 else "⚠", f"{vid}: peak longitudinal {acc:.2f} g"))
        roads = scene.get("roads", {})
        off = [f for f in range(N) if tr[f][5] and not any(R["x"][0] + 0.9 <= tr[f][0] <= R["x"][1] - 0.9 and R["z"][0] <= tr[f][1] <= R["z"][1] for R in roads.values())]
        rows.append(("✓" if not off else "✗", f"{vid}: stays on the road" if not off else f"{vid}: leaves the road at f{off[0]} ({tr[off[0]][0]:.1f}, {tr[off[0]][1]:.1f})"))
        statics = [o for o in scene["objects"] if not o.get("no_collide") and o["id"] != "Floor"]
        hit = None
        for f in range(0, N, 2):
            if not tr[f][5]:
                continue
            cs, r = circles(tr[f][0], tr[f][1], tr[f][2], Vs[vid]["kind"])
            for o in statics:
                (sx, sy, sz), (ox, oy, oz) = o["size"], o["pos"]
                if any(abs(c[0] - ox) < sx / 2 + r and abs(c[1] - oz) < sz / 2 + r for c in cs):
                    hit = (f, o["id"])
                    break
            if hit:
                break
        rows.append(("✓", f"{vid}: clear of buildings and parked cars") if not hit else ("✗", f"{vid}: hits {hit[1]} at f{hit[0]}"))
    for vid, V in Vs.items():  # opt-in skid: the body swings sideways, the path stays (after the grip checks above)
        SS = V.get("slide")
        if not SS:
            continue
        for k, S in enumerate(SS if isinstance(SS, list) else [SS]):
            for f in range(N):
                e = min(1.0, max(0.0, (f / fps - S["at_s"]) / max(S.get("dur_s", 0.6), 1e-3)))
                dy = S["yaw_deg"] * e * e * (3 - 2 * e)
                if S.get("back_s"):  # a drift: swings back to straight after hold_s
                    b = min(1.0, max(0.0, (f / fps - S["at_s"] - S.get("dur_s", 0.6) - S.get("hold_s", 0.0)) / S["back_s"]))
                    dy *= 1 - b * b * (3 - 2 * b)
                pos[vid][f] = [pos[vid][f][0], pos[vid][f][1], pos[vid][f][2] + dy, pos[vid][f][3]]
                baked[vid]["track"][f][2] = round(baked[vid]["track"][f][2] + dy, 2)
            back = f", back to straight over {S['back_s']:.2f} s after {S.get('hold_s', 0.0):.2f} s (drift)" if S.get("back_s") else ""
            rows.append(("✓", f"{vid} goes sideways from {S['at_s']:.2f} s: body yaw {S['yaw_deg']:+.0f}° over {S.get('dur_s', 0.6):.2f} s (skid; the path itself stays straight){back}"))
            events.append({"id": f"{vid}_slide" + (str(k + 1) if k else ""), "f": int(round(S["at_s"] * fps)), "kind": "slide", "actor": vid, "subject": vid})
    for vid, V in Vs.items():  # opt-in 3D flight (an FPV quad chasing the cars, demo_fpv): after every ground vehicle is final
        if V.get("flight"):
            baked[vid] = _flight(vid, V, Vs, pos, N, fps, scene, rows, events)
    sq_pairs = []
    for vid, V in Vs.items():
        if V.get("squeeze"):
            info, fold, sparks = _squeeze(vid, V, Vs, pos, fps, rows, events)
            baked[vid]["squeeze"] = info
            if V.get("mirrors"):
                baked[vid]["mirrors"] = True
            if fold:
                baked[vid]["mirror_fold"] = fold
            if sparks:
                baked[vid]["sparks"] = sparks
            sq_pairs += [{vid, o} for o in V["squeeze"]["between"]]
    # pairwise clearances (excluding planned near-misses already reported)
    ids = list(pos)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            if "near_miss" in Vs[a] or "near_miss" in Vs[b] or {a, b} in sq_pairs or {a, b} in brush_pairs:
                continue
            if KINDS[Vs[a]["kind"]].get("air") or KINDS[Vs[b]["kind"]].get("air"):  # flies over the road: no ground clearance
                continue
            c, fc = min((gap(circles(*pos[a][f][:3], Vs[a]["kind"]), circles(*pos[b][f][:3], Vs[b]["kind"])), f) for f in range(N))
            rows.append(("✓" if c >= 0.5 else "✗", f"{a}↔{b}: closest {c:.1f} m (f{fc})"))
    for vid, V in Vs.items():
        if "follow" in V:
            L = V["follow"]
            ds = [pos[L][f][3] - pos[vid][f][3] for f in range(N)]
            rows.append(("✓", f"{vid} trails {L} by {min(ds):.0f}–{max(ds):.0f} m (gap {V['gap'][0][1]}→{V['gap'][-1][1]} s)"))
            for (t0, g0), (t1, g1) in zip(V["gap"], V["gap"][1:]):
                if g1 != g0:
                    need = math.sqrt(6 * abs(g1 - g0) * 30 / 9.81)
                    if t1 - t0 < need * 0.9:
                        rows.append(("⚠", f"{vid}: gap {g0}→{g1} s over {t1 - t0:.1f} s implies > 1 g; ramp over ≥ {need:.1f} s"))
    events.append({"id": "chase_start", "f": 0, "kind": "start"})
    return {"vehicles": baked, "events": events, "end": N - 1, "axis": spec.get("axis") or ids[:2], "figures": {}}, rows
