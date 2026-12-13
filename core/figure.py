"""Mannequin figure: a 17-part box body, a pose library, forward kinematics and ground contact.

Local frame: forward +Z, up +Y, the figure's left +X. Pose params are degrees with readable meanings
(raise = swing forward, out = swing sideways away from the body, bend = flex). Root: x, z, yaw (world, deg),
lift (metres above ground contact, for jumps), tilt (whole-body lean forward, deg; -90 = lying on the back).
FK runs here only; Blender receives part matrices, so checks and pictures always agree.
"""
import math

from core.mat import I3, add, apply, ease, flat, mul, rx, ry, rz

# part: (parent joint, joint offset in parent frame, box size (w, h, d), box centre offset in own frame)
SEG = {
    "pelvis": (None, (0, 0, 0), (0.30, 0.18, 0.18), (0, 0.02, 0)),
    "torso": ("pelvis", (0, 0.08, 0), (0.34, 0.42, 0.20), (0, 0.21, 0)),
    "head": ("torso", (0, 0.42, 0), (0.19, 0.24, 0.21), (0, 0.14, 0.01)),
    "face": ("head", (0, 0, 0), (0.15, 0.05, 0.03), (0, 0.16, 0.12)),  # dark visor: shows where a figure looks
    "upper_arm_L": ("torso", (0.21, 0.38, 0), (0.09, 0.29, 0.09), (0, -0.145, 0)),
    "forearm_L": ("upper_arm_L", (0, -0.29, 0), (0.08, 0.26, 0.08), (0, -0.13, 0)),
    "hand_L": ("forearm_L", (0, -0.26, 0), (0.07, 0.09, 0.07), (0, -0.045, 0)),
    "upper_arm_R": ("torso", (-0.21, 0.38, 0), (0.09, 0.29, 0.09), (0, -0.145, 0)),
    "forearm_R": ("upper_arm_R", (0, -0.29, 0), (0.08, 0.26, 0.08), (0, -0.13, 0)),
    "hand_R": ("forearm_R", (0, -0.26, 0), (0.07, 0.09, 0.07), (0, -0.045, 0)),
    "thigh_L": ("pelvis", (0.10, -0.03, 0), (0.13, 0.45, 0.13), (0, -0.225, 0)),
    "shin_L": ("thigh_L", (0, -0.45, 0), (0.11, 0.44, 0.11), (0, -0.22, 0)),
    "foot_L": ("shin_L", (0, -0.44, 0), (0.10, 0.07, 0.25), (0, -0.035, 0.06)),
    "thigh_R": ("pelvis", (-0.10, -0.03, 0), (0.13, 0.45, 0.13), (0, -0.225, 0)),
    "shin_R": ("thigh_R", (0, -0.45, 0), (0.11, 0.44, 0.11), (0, -0.22, 0)),
    "foot_R": ("shin_R", (0, -0.44, 0), (0.10, 0.07, 0.25), (0, -0.035, 0.06)),
    "blade": ("hand_R", (0, -0.06, 0), (0.035, 0.85, 0.012), (0, -0.425, 0)),
    "guard": ("hand_R", (0, -0.06, 0), (0.12, 0.025, 0.04), (0, 0, 0)),
}
ORDER = list(SEG)  # parents come before children
PELVIS_H = 0.99
SHEATH_AT, SHEATH_DEG = (-0.13, 0.47, -0.155), 35.0  # opt-in "sheathed": hilt position in the torso frame, blade tilt
UNARMED_DROP = 3.0  # opt-in "unarmed" >= 0.5 (demo_brawl): blade + guard parked this far below the hand (under the floor)


def _local(part, p):
    g = lambda k: p.get(k, 0.0)
    if part == "pelvis":
        return mul(ry(g("yaw")), mul(rx(g("tilt")), rz(g("roll"))))
    if part == "torso":
        return mul(ry(g("spine_twist")), mul(rx(g("spine_bend")), rz(g("spine_side"))))
    if part == "head":
        return mul(ry(g("neck_twist")), rx(g("neck_bend")))
    side = part[-1]
    sgn = 1 if side == "L" else -1
    if part.startswith("upper_arm"):
        return mul(rx(-g(f"shoulder_raise_{side}")), mul(rz(sgn * g(f"shoulder_out_{side}")), ry(g(f"shoulder_twist_{side}"))))
    if part.startswith("forearm"):
        return rx(-g(f"elbow_{side}"))
    if part.startswith("hand"):
        return rx(-g(f"wrist_{side}"))
    if part.startswith("thigh"):
        return mul(rx(-g(f"hip_raise_{side}")), rz(sgn * g(f"hip_out_{side}")))
    if part.startswith("shin"):
        return rx(g(f"knee_{side}"))
    if part.startswith("foot"):
        # keep the sole flat unless an ankle angle is given
        auto = g(f"hip_raise_{side}") - g(f"knee_{side}")
        return rx(p.get(f"ankle_{side}", auto) - g("tilt"))
    if part == "blade":
        return rx(-90)  # blade leaves the fist pointing forward when the wrist is straight
    return I3


def fk(p, weapon=True):
    """Pose params -> {part: (R, box centre)} plus named points, before ground contact."""
    R, P, out = {}, {}, {}
    for part in ORDER:
        if not weapon and part in ("blade", "guard"):
            continue
        parent, off, size, centre = SEG[part]
        if parent is None:
            R[part], P[part] = _local(part, p), (p.get("x", 0.0), PELVIS_H, p.get("z", 0.0))
        else:
            R[part] = mul(R[parent], _local(part, p))
            P[part] = add(P[parent], apply(R[parent], off))
        if part in ("blade", "guard") and p.get("sheathed", 0.0) >= 0.5:  # opt-in (demo_rooftop): sword slung on the back,
            # hilt over the right shoulder, blade down to the left hip (drawn the frame `sheathed` drops below 0.5)
            R[part] = mul(R["torso"], rz(SHEATH_DEG))
            P[part] = add(P["torso"], apply(R["torso"], SHEATH_AT))
        if part in ("blade", "guard") and p.get("unarmed", 0.0) >= 0.5:  # opt-in (demo_brawl): empty-handed (not armed yet /
            # disarmed): the sword is parked UNARMED_DROP m straight below the hand, under the floor (a short drop keeps the
            # one-frame motion-blur streak of the swap below the floor too)
            P[part] = add(P[part], (0.0, -UNARMED_DROP, 0.0))
        out[part] = (R[part], add(P[part], apply(R[part], centre)))
    return out, P, R


def _corners(R, c, size):
    w, h, d = (s / 2 for s in size)
    return [add(c, apply(R, (sx * w, sy * h, sz * d))) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]


def pose_world(p, weapon=True, height=1.75):
    """Full world pose: parts on the ground (lowest body corner at y = lift), scaled to height."""
    parts, joints, R = fk(p, weapon)
    low = min(v[1] for name, (r, c) in parts.items() if name not in ("blade", "guard")
              for v in _corners(r, c, SEG[name][2]))
    k = height / 1.75
    dy = p.get("lift", 0.0) - low * k
    root = (p.get("x", 0.0), 0.0, p.get("z", 0.0))

    def place(v):  # scale about the root on the ground, then lift
        return (root[0] + (v[0] - root[0]) * k, v[1] * k + dy, root[2] + (v[2] - root[2]) * k)

    world = {name: (r, place(c)) for name, (r, c) in parts.items()}
    pts = {"pelvis": place(joints["pelvis"]), "chest": place(add(joints["torso"], apply(R["torso"], (0, 0.3, 0)))),
           "head": world["head"][1], "hand_R": world["hand_R"][1], "hand_L": world["hand_L"][1],
           "foot_L": world["foot_L"][1], "foot_R": world["foot_R"][1]}
    if weapon:
        pts["tip"] = place(add(joints["blade"], apply(R["blade"], (0, -0.85, 0))))
    return world, pts


def part_sizes(height=1.75, weapon=True):
    k = height / 1.75
    return {n: [s * k for s in SEG[n][2]] for n in ORDER if weapon or n not in ("blade", "guard")}


def flat_parts(world):
    return {n: flat(r, c) for n, (r, c) in world.items()}


# ---- pose library (sword in the right hand; the opponent is in front, +Z) ------------------------------------
def _guard_legs(d=1.0):
    return {"hip_raise_L": 28 * d, "knee_L": 34 * d, "hip_raise_R": -14 * d, "knee_R": 26 * d, "hip_out_L": 6, "hip_out_R": 6}


POSES = {
    "idle": {"shoulder_out_L": 8, "shoulder_out_R": 8, "elbow_L": 10, "elbow_R": 10, "wrist_R": 60},
    "guard": {**_guard_legs(), "spine_bend": 6, "spine_twist": -10, "shoulder_raise_R": 45, "shoulder_out_R": 8,
              "elbow_R": 55, "wrist_R": 45, "shoulder_raise_L": 35, "shoulder_out_L": 10, "elbow_L": 85},
    "windup_high": {**_guard_legs(), "spine_bend": -6, "spine_twist": -25, "shoulder_raise_R": 165, "shoulder_out_R": 15,
                    "elbow_R": 70, "wrist_R": -20, "shoulder_raise_L": 60, "elbow_L": 60, "neck_bend": 5},
    "slash_high": {"hip_raise_L": 55, "knee_L": 70, "hip_raise_R": -30, "knee_R": 12, "spine_bend": 28, "spine_twist": 12,
                   "shoulder_raise_R": 55, "shoulder_out_R": -5, "elbow_R": 8, "wrist_R": 75, "shoulder_raise_L": 10,
                   "shoulder_out_L": 40, "elbow_L": 20, "neck_bend": -15},
    "windup_side": {**_guard_legs(), "spine_twist": -55, "spine_bend": 4, "shoulder_raise_R": 75, "shoulder_out_R": 70,
                    "elbow_R": 40, "wrist_R": 80, "shoulder_raise_L": 40, "elbow_L": 70},
    "slash_side": {**_guard_legs(1.3), "spine_twist": 45, "spine_bend": 10, "shoulder_raise_R": 85, "shoulder_out_R": -35,
                   "elbow_R": 10, "wrist_R": 90, "shoulder_raise_L": 20, "shoulder_out_L": 50, "elbow_L": 30},
    "windup_thrust": {**_guard_legs(), "spine_twist": -30, "shoulder_raise_R": 40, "shoulder_out_R": 25, "elbow_R": 110,
                      "wrist_R": 95, "shoulder_raise_L": 80, "elbow_L": 30},
    "thrust": {"hip_raise_L": 60, "knee_L": 75, "hip_raise_R": -35, "knee_R": 5, "spine_bend": 18, "spine_twist": 15,
               "shoulder_raise_R": 88, "elbow_R": 0, "wrist_R": 90, "shoulder_raise_L": -20, "shoulder_out_L": 45,
               "elbow_L": 10, "neck_bend": -12},
    "parry_high": {**_guard_legs(1.2), "spine_bend": -4, "shoulder_raise_R": 150, "shoulder_out_R": 35, "elbow_R": 75,
                   "wrist_R": 95, "shoulder_twist_R": -30, "shoulder_raise_L": 40, "elbow_L": 80, "neck_bend": -10},
    "parry_mid": {**_guard_legs(1.1), "spine_twist": 20, "shoulder_raise_R": 70, "shoulder_out_R": -15, "elbow_R": 75,
                  "wrist_R": 70, "shoulder_raise_L": 50, "elbow_L": 80},
    "dodge_back": {"hip_raise_L": 10, "knee_L": 20, "hip_raise_R": -30, "knee_R": 50, "spine_bend": -28, "neck_bend": -10,
                   "shoulder_raise_R": 30, "shoulder_out_R": 45, "elbow_R": 30, "wrist_R": 40, "shoulder_out_L": 50,
                   "shoulder_raise_L": 20},
    "duck": {"hip_raise_L": 95, "knee_L": 125, "hip_raise_R": 60, "knee_R": 130, "spine_bend": 35, "neck_bend": -25,
             "shoulder_raise_R": 40, "elbow_R": 60, "wrist_R": 40, "shoulder_raise_L": 30, "elbow_L": 90},
    "kick_front": {"hip_raise_L": 95, "knee_L": 8, "hip_raise_R": 5, "knee_R": 12, "spine_bend": -18, "shoulder_raise_R": 40,
                   "shoulder_out_R": 30, "elbow_R": 40, "wrist_R": 50, "shoulder_out_L": 60, "shoulder_raise_L": 20},
    "chamber_kick": {"hip_raise_L": 85, "knee_L": 100, "hip_raise_R": 5, "knee_R": 15, "spine_bend": -5,
                     "shoulder_raise_R": 45, "elbow_R": 55, "wrist_R": 50, "shoulder_out_L": 40, "shoulder_raise_L": 30},
    "hit_react": {"hip_raise_L": -10, "knee_L": 25, "hip_raise_R": 15, "knee_R": 30, "spine_bend": -25, "spine_side": 12,
                  "neck_bend": -25, "shoulder_raise_R": 50, "shoulder_out_R": 50, "elbow_R": 20, "wrist_R": 30,
                  "shoulder_out_L": 60, "shoulder_raise_L": 40},
    "stagger": {**_guard_legs(0.6), "spine_bend": 30, "spine_side": -8, "neck_bend": 15, "shoulder_raise_R": 20,
                "elbow_R": 30, "wrist_R": 30, "shoulder_raise_L": 30, "elbow_L": 60},
    "fallen": {"tilt": -84, "spine_bend": 8, "neck_bend": 25, "hip_raise_L": 30, "knee_L": 50, "hip_raise_R": 5, "knee_R": 10,
               "shoulder_out_R": 70, "elbow_R": 20, "shoulder_out_L": 60, "elbow_L": 30},
    "step": {"hip_raise_L": 35, "knee_L": 25, "hip_raise_R": -20, "knee_R": 35, "shoulder_raise_R": 40, "elbow_R": 50,
             "wrist_R": 50, "shoulder_raise_L": 25, "elbow_L": 70},
    "crouch_hide": {"hip_raise_L": 100, "knee_L": 130, "hip_raise_R": 100, "knee_R": 130, "spine_bend": 30,
                    "shoulder_raise_L": 60, "elbow_L": 120, "shoulder_raise_R": 60, "elbow_R": 120},
    # a straight-line thrust whose blade really points at the target (the older "thrust" ends with the blade up and back):
    # cocked at the hip with the blade already aimed forward, then the arm extends level -> tip 1.5 m ahead at chest height
    "windup_thrust_long": {**_guard_legs(), "spine_twist": -30, "shoulder_raise_R": 0, "shoulder_out_R": 10, "elbow_R": 100,
                           "wrist_R": -90, "shoulder_raise_L": 80, "elbow_L": 30},
    "thrust_long": {"hip_raise_L": 60, "knee_L": 75, "hip_raise_R": -35, "knee_R": 5, "spine_bend": 18, "spine_twist": 0,
                    "shoulder_raise_R": 98, "shoulder_out_R": -5, "elbow_R": 0, "wrist_R": -68, "shoulder_raise_L": -20,
                    "shoulder_out_L": 45, "elbow_L": 10, "neck_bend": -12},
    # a long cross cut (sword arm fully out, blade sweeping right -> left across the chest): reach like thrust_long, reads as a cut
    "slash_cross": {"hip_raise_L": 60, "knee_L": 75, "hip_raise_R": -35, "knee_R": 5, "spine_bend": 18, "spine_twist": 18,
                    "shoulder_raise_R": 98, "shoulder_out_R": -10, "shoulder_twist_R": -30, "elbow_R": 0, "wrist_R": -70,
                    "shoulder_raise_L": -20, "shoulder_out_L": 45, "elbow_L": 10, "neck_bend": -12},
    # a rising cut straight up in front (cuts a hanging lantern / rope overhead): the tip ends ~2.7 m up, 0.55 m ahead
    "slash_up": {"hip_raise_L": 20, "knee_L": 20, "hip_raise_R": -10, "knee_R": 10, "spine_bend": -12, "neck_bend": -25,
                 "shoulder_raise_R": 150, "shoulder_out_R": 10, "elbow_R": 0, "wrist_R": -100, "shoulder_raise_L": 30,
                 "shoulder_out_L": 50},
    # airborne off a roof (figures `drop` beat): knees tucked, sword raised behind the head, free arm out for balance
    "jump_tuck": {"hip_raise_L": 75, "knee_L": 95, "hip_raise_R": 45, "knee_R": 105, "spine_bend": 18, "neck_bend": -15,
                  "shoulder_raise_R": 140, "shoulder_out_R": 20, "elbow_R": 45, "wrist_R": 20, "shoulder_raise_L": 55,
                  "shoulder_out_L": 55, "elbow_L": 20},
}
# ---- seated (demo_table): thighs level, shins down -> pelvis 0.54 m, thigh undersides 0.445 m (a 0.44 m stool), feet flat.
# Sword hand rests on the hilt at the hip, blade lying back along the right side (sheathed-looking); free (left) hand on
# the table edge. The sit_* variants only change the upper body or the left leg, so the pelvis never moves while talking.
_SIT_LEGS = {"hip_raise_L": 90, "knee_L": 90, "hip_raise_R": 90, "knee_R": 90, "hip_out_L": 5, "hip_out_R": 5}
_SIT_HILT = {"shoulder_out_R": 20, "shoulder_raise_R": 5, "elbow_R": 80, "wrist_R": 100}
POSES.update({
    "sit": {**_SIT_LEGS, **_SIT_HILT, "shoulder_raise_L": 33, "elbow_L": 62},
    "sit_talk": {**_SIT_LEGS, **_SIT_HILT, "spine_bend": 8, "shoulder_raise_L": 60, "shoulder_out_L": 15, "elbow_L": 70},  # open palm
    "sit_point": {**_SIT_LEGS, **_SIT_HILT, "spine_bend": 10, "shoulder_raise_L": 85, "elbow_L": 5},  # arm straight at someone
    "sit_slam": {**_SIT_LEGS, **_SIT_HILT, "spine_bend": 20, "shoulder_raise_L": 70, "elbow_L": 45, "wrist_L": -30},  # palm on the table
    "sit_lean_in": {**_SIT_LEGS, **_SIT_HILT, "spine_bend": 16, "neck_bend": -6, "shoulder_raise_L": 45, "elbow_L": 55},
    "sit_lean_back": {**_SIT_LEGS, **_SIT_HILT, "spine_bend": -15, "neck_bend": -8, "shoulder_raise_L": 10, "elbow_L": 60},
    "sit_chamber": {**_SIT_LEGS, **_SIT_HILT, "spine_bend": -12, "hip_raise_L": 120, "knee_L": 125, "shoulder_raise_L": 10, "elbow_L": 40},
    "sit_kick": {**_SIT_LEGS, **_SIT_HILT, "spine_bend": -22, "hip_raise_L": 100, "knee_L": 5, "shoulder_raise_L": 20,
                 "shoulder_out_L": 40, "elbow_L": 30},  # seated front kick: the foot drives 0.94 m forward at seat height
    "rise_draw": {"hip_raise_L": 45, "knee_L": 55, "hip_raise_R": 30, "knee_R": 60, "spine_bend": 22, "shoulder_raise_R": 70,
                  "shoulder_out_R": 25, "elbow_R": 60, "wrist_R": 20, "shoulder_raise_L": 40, "elbow_L": 70},  # half up, blade coming out
    # on guard with the blade levelled straight at someone (tip ~1.35 m ahead at neck height): a six-way standoff
    "standoff": {**_guard_legs(), "shoulder_raise_R": 88, "shoulder_out_R": -5, "elbow_R": 10, "wrist_R": -88, "shoulder_raise_L": 30,
                 "shoulder_out_L": 25, "elbow_L": 80},
})


def lerp_pose(a, b, k):
    keys = set(a) | set(b)
    out = {}
    for key in keys:
        va, vb = a.get(key, 0.0), b.get(key, 0.0)
        if key == "yaw":  # shortest way round
            d = (vb - va + 180) % 360 - 180
            out[key] = va + d * k
        else:
            out[key] = va + (vb - va) * k
    return out


def pose_at(keys, w):
    """keys: sorted [{f, pose: {...}, ease}] (full param dicts). Pose at story frame w."""
    if w <= keys[0]["f"]:
        return dict(keys[0]["pose"])
    for a, b in zip(keys, keys[1:]):
        if a["f"] <= w <= b["f"]:
            span = max(b["f"] - a["f"], 1e-6)
            return lerp_pose(a["pose"], b["pose"], ease((w - a["f"]) / span, b.get("ease", "smooth")))
    return dict(keys[-1]["pose"])
