"""Running gait for the mannequin (figures `run` beat, demo_runner): a sprint along a ground path with real flight
phases, planted feet, arm swing, and three opt-in moves: `vault` (tuck over an obstacle), `leap` (split leap over a gap)
and `squeeze` (arms in, shoulders turned, through a narrow gap). Everything is planned on integer story frames:

  steps     a list of foot contacts {f, foot L|R, s (arc length of the pelvis at touchdown), pos [x, z] of the foot}
  stance    `stance_frames` frames the foot stays planted (no sliding: two-bone IK keeps the ankle on its spot)
  flight    the rest of the step: both feet off the ground, pelvis on a ballistic arc (apex = g T^2 / 8)
  swing     the free foot travels heel-kick -> knee drive -> reach, in the pelvis frame, from its toe-off spot to its next
            contact; IK turns that into hip / knee angles
  arms      opposite arm to the leg, elbows ~90 deg; torso leans forward, counter-twists, leans into corners

`plan()` returns the steps + per-frame poses (figures.key dicts) + events (one `footfall` per contact, takeoff / apex /
land for vault and leap, a mark when the pelvis passes given arc lengths). `footfalls()` recomputes the contact frames
from the baked keys alone (foot height crossing the ground), which is how tests and numbers.md check them.
"""
import math

from core import figure
from core.figure import PELVIS_H, SEG

FPS = 24
G = 9.81
THIGH, SHIN = SEG["thigh_L"][2][1], SEG["shin_L"][2][1]  # 0.45, 0.44 (unscaled)
FOOT_H = SEG["foot_L"][2][1]  # 0.07: ankle joint to sole
HIP_X, HIP_Y = SEG["thigh_L"][1][0], SEG["thigh_L"][1][1]  # 0.10, -0.03 from the pelvis joint
Y_CONTACT = 0.835  # pelvis height (unscaled) at touchdown / toe-off: the stance leg can just reach
DIP = 0.05  # pelvis drop at mid-stance (unscaled)
LAND_FWD = 0.27  # the foot lands this far ahead of the pelvis (unscaled)

# swing foot via points in the pelvis frame, hip-relative (fwd, down), unscaled; knots in swing phase 0..1
SWING = [(0.30, (-0.40, 0.50)), (0.58, (0.10, 0.42)), (0.82, (0.40, 0.58))]

# whole-body shapes for the opt-in moves, in lead/trail terms (lead leg = the one that lands next; lead arm = opposite)
MOVE_POSE = {
    "vault": {"hip_raise_lead": 96, "knee_lead": 128, "hip_raise_trail": 80, "knee_trail": 132, "hip_out_lead": 10,
              "hip_out_trail": 14, "spine_bend": 34, "neck_bend": -28, "shoulder_raise_lead": 62, "elbow_lead": 12,
              "shoulder_raise_trail": 70, "elbow_trail": 18, "shoulder_out_lead": 12, "shoulder_out_trail": 12},
    "leap": {"hip_raise_lead": 82, "knee_lead": 22, "hip_raise_trail": -38, "knee_trail": 62, "spine_bend": 16,
             "neck_bend": -14, "shoulder_raise_lead": 150, "elbow_lead": 25, "shoulder_out_lead": 10,
             "shoulder_raise_trail": -45, "elbow_trail": 35, "shoulder_out_trail": 28},
}


# ---- geometry -----------------------------------------------------------------------------------------------------
class GroundPath:
    """Polyline [[x, z], ...] with rounded corners (radius r, or per corner) sampled every 2 cm; pos(s), yaw(s)."""

    def __init__(self, pts, radius=2.0):
        pts = [tuple(p) for p in pts]
        rads = radius if isinstance(radius, (list, tuple)) else [radius] * len(pts)
        dense = [pts[0]]
        for i in range(1, len(pts) - 1):
            a, b, c = pts[i - 1], pts[i], pts[i + 1]
            u = _unit((b[0] - a[0], b[1] - a[1]))
            v = _unit((c[0] - b[0], c[1] - b[1]))
            turn = math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])
            r = rads[i] if i < len(rads) else rads[-1]
            if abs(turn) < 1e-3 or r <= 0:
                dense.append(b)
                continue
            t = r * math.tan(abs(turn) / 2)  # tangent length
            p0 = (b[0] - u[0] * t, b[1] - u[1] * t)
            n = (-u[1], u[0]) if turn > 0 else (u[1], -u[0])  # towards the centre
            cen = (p0[0] + n[0] * r, p0[1] + n[1] * r)
            a0 = math.atan2(p0[1] - cen[1], p0[0] - cen[0])
            k = max(4, int(abs(turn) * r / 0.05))
            dense.append(p0)
            for j in range(1, k + 1):
                ang = a0 + turn * j / k
                dense.append((cen[0] + r * math.cos(ang), cen[1] + r * math.sin(ang)))
        dense.append(pts[-1])
        self.s, self.p = [0.0], [dense[0]]
        for q in dense[1:]:
            d = math.dist(q, self.p[-1])
            if d < 1e-6:
                continue
            n = max(1, int(d / 0.02))
            a = self.p[-1]
            s0 = self.s[-1]
            for j in range(1, n + 1):
                self.p.append((a[0] + (q[0] - a[0]) * j / n, a[1] + (q[1] - a[1]) * j / n))
                self.s.append(s0 + d * j / n)
        self.length = self.s[-1]

    def _i(self, s):
        s = min(max(s, 0.0), self.length)
        lo, hi = 0, len(self.s) - 1
        while hi - lo > 1:
            m = (lo + hi) // 2
            if self.s[m] <= s:
                lo = m
            else:
                hi = m
        return lo, (s - self.s[lo]) / max(self.s[hi] - self.s[lo], 1e-9)

    def pos(self, s):
        """Point at arc length s (extrapolated straight beyond either end)."""
        if s < 0 or s > self.length:
            e = 0.0 if s < 0 else self.length
            x, z = self.pos(e)
            dx, dz = self.dir(e)
            return (x + dx * (s - e), z + dz * (s - e))
        i, k = self._i(s)
        a, b = self.p[i], self.p[min(i + 1, len(self.p) - 1)]
        return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)

    def dir(self, s):
        s = min(max(s, 0.05), self.length - 0.05)
        a, b = self.pos(s - 0.05), self.pos(s + 0.05)
        return _unit((b[0] - a[0], b[1] - a[1]))

    def yaw(self, s):
        d = self.dir(s)
        return math.degrees(math.atan2(d[0], d[1]))

    def s_of(self, x, z):
        """Arc length of the path point nearest to (x, z)."""
        i = min(range(len(self.p)), key=lambda j: (self.p[j][0] - x) ** 2 + (self.p[j][1] - z) ** 2)
        return self.s[i]


def _unit(v):
    n = math.hypot(*v) or 1.0
    return (v[0] / n, v[1] / n)


# ---- inverse kinematics ---------------------------------------------------------------------------------------------
def leg_ik(fwd, down, lat=0.0):
    """Ankle target relative to the hip joint in the pelvis frame (unscaled metres; fwd forward +, down +, lat outward +)
    -> (hip_raise, knee, hip_out) in degrees for core.figure (knee bends backward, hip_raise swings forward). Exact for
    figure's joint order (thigh = rx(-raise) rz(+-out), shin = rx(knee)); targets out of reach get a straight leg."""
    D = math.sqrt(fwd * fwd + down * down + lat * lat)
    D = min(max(D, abs(THIGH - SHIN) + 1e-3), THIGH + SHIN - 1e-4)
    k = math.acos(max(-1.0, min(1.0, (THIGH ** 2 + SHIN ** 2 - D ** 2) / (2 * THIGH * SHIN))))
    knee = math.pi - k  # bend
    reach = THIGH + SHIN * math.cos(knee)  # ankle's distance below the hip along the thigh frame's -y
    out = math.asin(max(-1.0, min(1.0, lat / max(reach, 1e-6))))
    r = math.atan2(fwd, down) - math.atan2(-SHIN * math.sin(knee), math.cos(out) * reach)
    return math.degrees(r), math.degrees(knee), math.degrees(out)


def _hermite(knots, u):
    """Catmull-Rom through [(u, (a, b)), ...] (non-uniform knots), evaluated at u."""
    us = [k[0] for k in knots]
    ps = [k[1] for k in knots]
    i = max(0, min(len(us) - 2, next((j for j in range(len(us) - 1) if us[j + 1] >= u), len(us) - 2)))
    h = us[i + 1] - us[i]
    t = (u - us[i]) / h if h > 0 else 0.0

    def m(j):
        a, b = max(j - 1, 0), min(j + 1, len(us) - 1)
        return tuple((ps[b][c] - ps[a][c]) / max(us[b] - us[a], 1e-9) * h for c in range(2))
    m0, m1 = m(i), m(i + 1)
    t2, t3 = t * t, t * t * t
    h00, h10, h01, h11 = 2 * t3 - 3 * t2 + 1, t3 - 2 * t2 + t, -2 * t3 + 3 * t2, t3 - t2
    return tuple(h00 * ps[i][c] + h10 * m0[c] + h01 * ps[i + 1][c] + h11 * m1[c] for c in range(2))


def _smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


# ---- planning ---------------------------------------------------------------------------------------------------------
def plan(beat, f0, height=1.75, key_from=None):
    """beat (figures `run`): path, speed (m/s), cadence_frames (8), stance_frames (3), corner_radius, zones
    [[s0, s1, speed]], moves [{kind vault|leap, at: arc length of the obstacle / gap centre, air_frames, id}],
    squeeze {from, to, at, arms, twist, id}, marks [{id, at}], stop_at (arc length: brake and stand), first_foot.
    f0: story frame of the first contact. Returns dict(steps, keys [(f, params)], events, end_f, path)."""
    k = height / 1.75
    P = GroundPath(beat["path"], beat.get("corner_radius", 2.0))
    v0 = beat.get("speed", 6.0)
    cad = beat.get("cadence_frames", 8)
    S = beat.get("stance_frames", 3)
    zones = beat.get("zones", [])
    moves = sorted(beat.get("moves", []), key=lambda m: m["at"])
    stop = beat.get("stop_at")

    def speed_at(s):
        v = v0
        for a, b, vz in zones:
            if a <= s <= b:
                ramp = min(s - a, b - s, 1.5) / 1.5  # 1.5 m blend at both ends
                v = v0 + (vz - v0) * _smooth(ramp)
        return v

    # steps: [f, s, air_after (frames from toe-off to the next contact), move]
    steps = []
    f0 = float(round(f0))  # contacts sit on whole story frames: a cut or a flash can land exactly on them
    f, s = f0, beat.get("start_s", 0.0)
    lead = 2 * cad  # virtual steps before the first real one: both legs have a history
    s -= sum(speed_at(s) * cad / FPS for _ in range(2))
    f -= lead
    anchors = []
    for m in moves:
        A = m.get("air_frames", 14)
        vm = m.get("speed", speed_at(m["at"]))
        s_to = m["at"] - vm * (S + A / 2) / FPS  # touchdown arc length of the takeoff step: flight centred on `at`
        anchors.append((s_to, A, vm, m))
    BRAKE = ((0.95, cad + 1), (0.6, cad + 2), (0.3, cad + 3))  # three shortening, slower steps
    end_s = stop - sum(d for d, _ in BRAKE) if stop is not None else P.length + beat.get("run_out", 0.0)  # stop_at = where he stands
    for s_to, A, vm, m in anchors + [(None, None, None, None)]:
        target = s_to if s_to is not None else end_s
        # normal steps up to the anchor: count them, then stretch all equally so the last lands exactly on target
        trial, ss = [], s
        while True:
            v = speed_at(ss)
            if ss + v * cad / FPS > target + 0.5 * v * cad / FPS:
                break
            trial.append(v * cad / FPS)
            ss += trial[-1]
        if (s_to is not None or stop is not None) and trial:
            sc = (target - s) / sum(trial)
            trial = [d * sc for d in trial]
        for d in trial:
            steps.append({"f": f, "s": s, "air": cad - S})
            f += cad
            s += d
        if s_to is None:
            break
        # the takeoff step: stance S, then the move's long flight
        steps.append({"f": f, "s": s, "air": A, "move": m, "v": vm})
        f += S + A
        s += vm * (S + A) / FPS
    if stop is not None:  # brake: three shortening, slower steps, then both feet down
        for d, c in BRAKE:
            steps.append({"f": f, "s": s, "air": c - S, "brake": True, "hop": 0.3})
            f += c
            s += d
        steps.append({"f": f, "s": s, "air": 0, "final": True})  # one foot down ...
        steps.append({"f": f + 6, "s": s, "air": 0, "final": True})  # ... the other comes up beside it
    else:
        for _ in range(3):  # virtual steps after the end
            v = speed_at(s)
            steps.append({"f": f, "s": s, "air": cad - S, "virtual_after": True})
            f += cad
            s += v * cad / FPS
        steps.append({"f": f, "s": s, "air": cad - S, "virtual_after": True})
    first = beat.get("first_foot", "L")
    for i, st in enumerate(steps):
        st["foot"] = first if i % 2 == 0 else ("R" if first == "L" else "L")
        st["virtual"] = st["f"] < f0 - 1e-6 or st.get("virtual_after", False)
    # foot spots: a little ahead of the pelvis along the path, each foot under its own hip
    for st in steps:
        sp = st["s"] + LAND_FWD * k
        x, z = P.pos(sp)
        dx, dz = P.dir(sp)
        lx, lz = dz, -dx  # left of the heading: local +X = (cos yaw, -sin yaw)
        side = 1 if st["foot"] == "L" else -1
        lat = 0.085 * k * side
        st["pos"] = (x + lx * lat, z + lz * lat)

    def root_s(fr):
        if fr <= steps[0]["f"]:
            return steps[0]["s"]
        for a, b in zip(steps, steps[1:]):
            if a["f"] <= fr <= b["f"]:
                return a["s"] + (b["s"] - a["s"]) * (fr - a["f"]) / (b["f"] - a["f"])
        return steps[-1]["s"]

    def pelvis_y(fr):
        for a, b in zip(steps, steps[1:]):
            if a["f"] <= fr < b["f"]:
                if a.get("final"):
                    break
                t_off = a["f"] + S
                if fr <= t_off:
                    return (Y_CONTACT - DIP * math.sin(math.pi * (fr - a["f"]) / S)) * k
                T = (b["f"] - t_off) / FPS
                tau = (fr - t_off) / FPS
                return Y_CONTACT * k + a.get("hop", 1.0) * ((G * T / 2) * tau - G * tau * tau / 2)
        return Y_CONTACT * k

    def frame_state(fr):
        s_ = root_s(fr)
        x, z = P.pos(s_)
        return (x, pelvis_y(fr), z), P.yaw(s_)

    def to_local(p_world, fr):
        """World ankle target -> hip-agnostic pelvis-local unscaled coords (x left, y up, z forward)."""
        (px, py, pz), yaw = frame_state(fr)
        c, s_ = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        dx, dy, dz = p_world[0] - px, p_world[1] - py, p_world[2] - pz
        # R = ry(yaw): local x = (c, 0, -s), local z = (s, 0, c)
        return ((dx * c - dz * s_) / k, dy / k, (dx * s_ + dz * c) / k)

    def ankle_world(st):
        return (st["pos"][0], FOOT_H * k, st["pos"][1])

    by_foot = {"L": [st for st in steps if st["foot"] == "L"], "R": [st for st in steps if st["foot"] == "R"]}

    def leg(side, fr):
        """(hip_raise, knee, hip_out, planted) for one leg at frame fr."""
        sg = 1 if side == "L" else -1
        L = by_foot[side]
        prev = max((st for st in L if st["f"] <= fr + 1e-9), key=lambda st: st["f"], default=None)
        nxt = min((st for st in L if st["f"] > fr + 1e-9), key=lambda st: st["f"], default=None)
        hip = (sg * HIP_X, HIP_Y)

        def rel(st, at):
            lx, ly, lz = to_local(ankle_world(st), at)
            return lz, -(ly - hip[1]), sg * (lx - hip[0])  # fwd, down, outward
        if prev is not None and (prev.get("final") or fr <= prev["f"] + S or nxt is None):
            fwd, down, lat = rel(prev, fr)
            return (*leg_ik(fwd, down, lat), True)
        if prev is None:
            fwd, down, lat = rel(nxt, nxt["f"])
            return (*leg_ik(fwd, down, lat), False)
        t0, t1 = prev["f"] + S, nxt["f"]
        u = (fr - t0) / max(t1 - t0, 1e-9)
        a, b = rel(prev, t0), rel(nxt, t1)
        if nxt.get("final"):  # braking into a stand: a short low step
            knots = [(0.0, a[:2]), (0.5, ((a[0] + b[0]) / 2, min(a[1], b[1]) - 0.12)), (1.0, b[:2])]
        else:
            knots = [(0.0, a[:2])] + SWING + [(1.0, b[:2])]
        fwd, down = _hermite(knots, u)
        lat = a[2] + (b[2] - a[2]) * u
        return (*leg_ik(fwd, down, lat), False)

    sq = beat.get("squeeze")
    keys, events = [], []
    f_first = steps[0]["f"]
    real = [st for st in steps if not st["virtual"]]
    if stop is not None:
        f_end = steps[-1]["f"] + beat.get("hold_s", 0.6) * FPS
    else:
        f_end = beat.get("end_f", real[-1]["f"] + beat.get("run_on_frames", 0))  # run_on: keep running past the last planned contact
    fr = int(math.ceil(f0 if key_from is None else key_from))
    while fr <= f_end + 1e-9:
        lr = {sd: leg(sd, fr) for sd in ("L", "R")}
        p = {"hip_raise_L": lr["L"][0], "knee_L": lr["L"][1], "hip_out_L": lr["L"][2],
             "hip_raise_R": lr["R"][0], "knee_R": lr["R"][1], "hip_out_R": lr["R"][2]}
        s_ = root_s(fr)
        v = 0.0
        for a, b in zip(steps, steps[1:]):
            if a["f"] <= fr < b["f"]:
                v = (b["s"] - a["s"]) / ((b["f"] - a["f"]) / FPS)
        vk = min(v / max(v0, 1e-6), 1.2)
        arm = 0.9 * vk
        twist_add = 0.0
        if sq and sq["from"] <= s_ <= sq["to"]:
            e = _smooth(min(s_ - sq["from"], sq["to"] - s_) / 0.8)
            arm *= 1 - (1 - sq.get("arms", 0.35)) * e
            twist_add = sq.get("twist", 0.0) * e
        p["shoulder_raise_L"] = 8 + arm * (p["hip_raise_R"] - 20)
        p["shoulder_raise_R"] = 8 + arm * (p["hip_raise_L"] - 20)
        for sd in ("L", "R"):
            p[f"elbow_{sd}"] = 88 + 0.25 * max(0.0, p[f"shoulder_raise_{sd}"])
            p[f"shoulder_out_{sd}"] = 7 + (1 - min(arm, 0.9) / 0.9) * 4
            p[f"wrist_{sd}"] = 10
        curv = (P.yaw(s_ + 0.6) - P.yaw(s_ - 0.6) + 180) % 360 - 180  # deg per 1.2 m, left turn +
        lean = max(-14.0, min(14.0, -curv / 1.2 * v * v / 30.0))
        p["spine_bend"] = 10 + 6 * vk
        p["spine_twist"] = -0.10 * (p["hip_raise_L"] - p["hip_raise_R"]) + twist_add
        p["spine_side"] = lean
        p["neck_bend"] = -12 - 4 * vk
        p["neck_twist"] = -0.8 * p["spine_twist"] + twist_add * -0.5
        # opt-in moves: blend the gait into the move's shape over its flight
        cur = next((st for st, nx in zip(steps, steps[1:]) if st["f"] <= fr < nx["f"]), None)
        if cur is not None and cur.get("move"):
            m = cur["move"]
            A = cur["air"]
            t_off = cur["f"] + S
            ramp_in, ramp_out = m.get("ramp_in", 4), m.get("ramp_out", 5)
            if fr > t_off:
                w = min(_smooth((fr - t_off) / ramp_in), _smooth((t_off + A - fr) / ramp_out))
                leadf = "R" if cur["foot"] == "L" else "L"  # the leg that lands next leads
                trailf = cur["foot"]
                shape = {}
                for kk, vv in MOVE_POSE[m["kind"]].items():
                    base, role = kk.rsplit("_", 1) if kk.endswith(("_lead", "_trail")) else (kk, None)
                    if role is None:
                        shape[kk] = vv
                    elif base.startswith(("shoulder", "elbow")):  # the lead ARM is opposite to the lead leg
                        shape[f"{base}_{trailf if role == 'lead' else leadf}"] = vv
                    else:
                        shape[f"{base}_{leadf if role == 'lead' else trailf}"] = vv
                for kk, vv in shape.items():
                    p[kk] = p.get(kk, 0.0) + (vv - p.get(kk, 0.0)) * w
        final = steps[-1]
        if final.get("final") and fr > final["f"]:  # standing after the brake: settle into a breathing stand
            e = _smooth((fr - final["f"]) / 10)
            stand = {**{kk: 0.0 for kk in p if kk.startswith(("hip_", "knee_"))}, "knee_L": 8, "knee_R": 8, "hip_raise_L": 4,
                     "hip_raise_R": 4, "spine_bend": 22, "neck_bend": -20, "shoulder_raise_L": 25, "shoulder_raise_R": 25,
                     "elbow_L": 40, "elbow_R": 40, "spine_twist": 0, "spine_side": 0, "neck_twist": 0}
            for kk, vv in stand.items():
                p[kk] = p.get(kk, 0.0) + (vv - p.get(kk, 0.0)) * e
        (px, py, pz), yaw = frame_state(fr)
        if final.get("final") and fr > final["f"]:
            py = Y_CONTACT * k + (0.93 - Y_CONTACT) * k * _smooth((fr - final["f"]) / 10)
        # ground the body: lift places the lowest corner; choose it so the pelvis is exactly at py
        parts, _, _ = figure.fk({**p, "x": 0.0, "z": 0.0, "yaw": 0.0}, weapon=False)
        low = min(c[1] for name, (r, cc) in parts.items() for c in figure._corners(r, cc, SEG[name][2]))
        p["lift"] = max(0.0, py - (PELVIS_H - low) * k)
        p.update(x=px, z=pz, yaw=yaw)
        keys.append((fr, {kk: round(vv, 4) for kk, vv in p.items()}))
        fr += 1
    who = beat["who"]
    n = 0
    for st in steps:
        if st.get("final") or not (f0 - 1e-6 <= st["f"] <= f_end + 1e-6):
            continue
        n += 1
        events.append({"id": f"{who}_ff{n:02d}", "f": round(st["f"], 1), "kind": "footfall", "who": who, "foot": st["foot"],
                       "pos": [round(st["pos"][0], 3), round(st["pos"][1], 3)], "n": n})
    for st in real:
        m = st.get("move")
        if not m:
            continue
        mid = m.get("id", m["kind"])
        t_off = st["f"] + S
        A = st["air"]
        events.append({"id": f"{mid}_takeoff", "f": round(t_off, 1), "kind": "takeoff", "who": who, "move": m["kind"]})
        events.append({"id": f"{mid}_apex", "f": round(t_off + A / 2, 1), "kind": "apex", "who": who, "move": m["kind"], "subject": who})
        events.append({"id": f"{mid}_land", "f": round(t_off + A, 1), "kind": "land", "who": who, "move": m["kind"]})
    for mk in beat.get("marks", []) + ([{"id": sq.get("id", "squeeze"), "at": sq["at"]}] if sq and "at" in sq else []):
        fm = next((fr_ for fr_ in range(int(f_first), int(f_end) + 1) if root_s(fr_) >= mk["at"]), None)
        if fm is not None:
            a_, b_ = root_s(fm - 1), root_s(fm)
            fm = fm - 1 + (mk["at"] - a_) / max(b_ - a_, 1e-9)
            events.append({"id": mk["id"], "f": round(fm, 1), "kind": mk.get("kind", "mark"), "who": who, "s": mk["at"]})
    return {"steps": steps, "keys": keys, "events": events, "end_f": f_end, "path": P, "root_s": root_s}


def footfalls(keys, height=1.75, eps=0.012):
    """Contact frames recomputed from baked figure keys alone: integer frames where a sole reaches the ground after being
    above it (sole height <= eps; lowest corner of the foot box). Returns [(frame, foot)]."""
    from core.mat import apply, add
    out, prev = [], {"L": True, "R": True}
    f0, f1 = int(math.ceil(keys[0]["f"])), int(keys[-1]["f"])
    for fr in range(f0, f1 + 1):
        p = figure.pose_at(keys, fr)
        world, _ = figure.pose_world(p, False, height)
        for sd in ("L", "R"):
            R, c = world[f"foot_{sd}"]
            sz = [v * height / 1.75 for v in SEG[f"foot_{sd}"][2]]
            low = min(add(c, apply(R, (sx * sz[0] / 2, sy * sz[1] / 2, sw * sz[2] / 2)))[1]
                      for sx in (-1, 1) for sy in (-1, 1) for sw in (-1, 1))
            down = low <= eps
            if down and not prev[sd] and fr > f0:
                out.append((fr, sd))
            prev[sd] = down
    return out


# ---- measurements (story report, numbers.md) ------------------------------------------------------------------------
def _samples(world_parts, sizes, n=3):
    """Points spread over every part box (n x n x n per box): (part, (x, y, z))."""
    from core.mat import add, apply
    out = []
    g = [(-1 + 2 * i / (n - 1)) for i in range(n)]
    for name, (R, c) in world_parts.items():
        w, h, d = (v / 2 for v in sizes[name])
        for a in g:
            for b in g:
                for e in g:
                    out.append((name, add(c, apply(R, (a * w, b * h, e * d)))))
    return out


def _box(o):
    (sx, sy, sz), (x, y, z) = o["size"], o["pos"]
    return (x - sx / 2, y, z - sz / 2), (x + sx / 2, y + sy, z + sz / 2)


def measure(g, beat, objects, height=1.75):
    """Checks for a planned run: flight centred on each obstacle, feet planted, body clear of `over` objects (vault /
    leap) and of the two sides of a `squeeze` (box-to-body, sampled over every body part). Annotates the events."""
    rows = []
    k = height / 1.75
    keys = [{"f": fr, "pose": p, "ease": "linear"} for fr, p in g["keys"]]
    sizes = figure.part_sizes(height, False)
    S = beat.get("stance_frames", 3)
    ev = {e["id"]: e for e in g["events"]}

    def parts_at(fr):
        world, pts = figure.pose_world(figure.pose_at(keys, fr), False, height)
        return world, pts
    # planted feet: horizontal drift of the stance foot over its stance frames
    slide = 0.0
    for st in g["steps"]:
        if st["virtual"] or st.get("final") or st["f"] + S > keys[-1]["f"] or st["f"] < keys[0]["f"]:
            continue
        a = parts_at(st["f"])[0][f"foot_{st['foot']}"][1]
        b = parts_at(st["f"] + S)[0][f"foot_{st['foot']}"][1]
        slide = max(slide, math.hypot(b[0] - a[0], b[2] - a[2]))
    rows.append(("✓" if slide < 0.04 else "⚠", f"{beat['who']}: planted feet drift at most {slide * 100:.1f} cm over a stance ({S} frames)"))
    for st in g["steps"]:
        m = st.get("move")
        if not m or st["virtual"]:
            continue
        mid = m.get("id", m["kind"])
        t_off, A = st["f"] + S, st["air"]
        centre = g["root_s"](t_off + A / 2)
        rows.append(("✓" if abs(centre - m["at"]) < 0.15 else "⚠", f"{mid}: flight centred {centre - m['at']:+.2f} m from the obstacle centre "
                     f"({A} frames = {A / FPS:.2f} s in the air)"))
        worst, apex_low, top_pelvis = None, 0.0, 0.0
        for fr in range(int(t_off), int(t_off + A) + 1):
            world, pts = parts_at(fr)
            pp = _samples(world, sizes)
            apex_low = max(apex_low, min(q[1] for _, q in pp))
            top_pelvis = max(top_pelvis, pts["pelvis"][1])
            for oid in m.get("over", []):
                lo, hi = _box(objects[oid])
                for name, q in pp:
                    if lo[0] <= q[0] <= hi[0] and lo[2] <= q[2] <= hi[2]:
                        c = q[1] - hi[1]
                        if worst is None or c < worst[0]:
                            worst = (c, fr, name, oid)
        e = ev.get(f"{mid}_apex")
        if e is not None:
            e["lowest_point_m"] = round(apex_low, 3)
            e["pelvis_top_m"] = round(top_pelvis, 3)
        if m.get("over"):
            if worst is None:
                rows.append(("⚠", f"{mid}: the body never passes over {', '.join(m['over'])}"))
            else:
                if e is not None:
                    e["clearance_m"] = round(worst[0], 3)
                    e["clearance_part"] = worst[2]
                rows.append(("✓" if worst[0] > 0.02 else "✗", f"{mid}: lowest body point {worst[0] * 100:+.1f} cm above {worst[3]} "
                             f"({worst[2]}, f{worst[1]}); highest lowest-point {apex_low:.2f} m, pelvis peak {top_pelvis:.2f} m"))
    sq = beat.get("squeeze")
    if sq and sq.get("between"):
        sides = {}
        f_lo = next((fr for fr, _ in g["keys"] if g["root_s"](fr) >= sq["from"]), None)
        f_hi = next((fr for fr, _ in g["keys"] if g["root_s"](fr) >= sq["to"]), g["keys"][-1][0])
        for fr in range(int(f_lo or 0), int(f_hi) + 1):
            world, _ = parts_at(fr)
            pp = _samples(world, sizes)
            for side, ids in sq["between"].items():
                for oid in ids:
                    lo, hi = _box(objects[oid])
                    for name, q in pp:
                        if q[1] > hi[1] or q[1] < lo[1]:
                            continue
                        dx = max(lo[0] - q[0], 0.0, q[0] - hi[0])
                        dz = max(lo[2] - q[2], 0.0, q[2] - hi[2])
                        d = math.hypot(dx, dz)
                        if side not in sides or d < sides[side][0]:
                            sides[side] = (d, fr, name, oid)
        e = ev.get(sq.get("id", "squeeze"))
        for side, (d, fr, name, oid) in sides.items():
            rows.append(("✓" if d > 0.03 else "✗", f"squeeze: {side} side clearance {d * 100:.1f} cm ({name} to {oid}, f{fr})"))
            if e is not None:
                e[f"clearance_{side}_m"] = round(d, 3)
    return rows
