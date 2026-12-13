"""Vehicles: proxy geometry + per-frame evaluation from a baked track.

world["vehicles"][id] = {"kind": car|police|truck, "color": "#..", "track": [[x, z, yaw_deg, speed_mps, wheel_spin_deg], ...]}
one row per story frame (baked by skills/story/vehicles). Local frame: +Z forward, +X left... (same as figures:
yaw 0 faces +Z), origin on the ground at the vehicle centre. Like figures, Python computes every matrix; Blender
only applies them, so checks and renders agree."""
import math

from core.mat import add, apply, flat, mul, rx, ry

KINDS = {  # width, length, body height, cabin (w frac, h, l frac, z offset), wheel radius
    "car": {"w": 1.85, "l": 4.6, "body_h": 0.75, "cabin": (0.88, 0.55, 0.48, -0.25), "wheel": 0.33},
    "police": {"w": 1.9, "l": 4.9, "body_h": 0.75, "cabin": (0.88, 0.55, 0.48, -0.25), "wheel": 0.34, "lightbar": True},
    "truck": {"w": 2.5, "l": 9.0, "body_h": 1.1, "cabin": (1.0, 1.4, 0.24, 0.36), "wheel": 0.5, "cargo": (1.0, 2.6, 0.7, -0.14)},
    # flies over a road path at a keyed altitude ("alt": [[t_s, m], ...]); a searchlight follows "searchlight": <vid>
    "heli": {"w": 2.2, "l": 12.0, "body_h": 1.8, "cabin": (1.0, 0.0, 0.35, 0.2), "wheel": 0.3, "air": True},
    # FPV racing quad flown on a full 3D path (skills/story/vehicles "flight"): per-frame height, pitch and roll in "fly"
    # (2026-12-11 demo_fpv). w/l = prop tip to prop tip (m); the origin is the body centre, not the ground.
    "fpv": {"w": 0.56, "l": 0.42, "body_h": 0.08, "cabin": (1.0, 0.0, 0.3, 0.0), "wheel": 0.085, "air": True, "fly3d": True},
}


def fpv_geometry(color, led="#38ff5a", led_strength=40.0):
    """H-frame quad, ~0.56 m prop tip to prop tip: green body and arms, dark motors, spinning prop discs, LED strips under
    the arms and along the body (the identity colour at night), a dark camera pod on the nose."""
    g = {"body": ((0.11, 0.05, 0.27), (0, 0, 0), color, None, False),
         "battery": ((0.08, 0.05, 0.14), (0, 0.05, -0.03), "#1a1a1a", None, False),
         "arm_F": ((0.40, 0.02, 0.035), (0, -0.005, 0.11), color, None, False),
         "arm_B": ((0.40, 0.02, 0.035), (0, -0.005, -0.11), color, None, False),
         "campod": ((0.045, 0.045, 0.035), (0, 0.025, 0.15), "#0e0e0e", None, False),
         "antenna": ((0.01, 0.09, 0.01), (0, 0.07, -0.13), "#202020", None, False)}
    for sx, nm in ((1, "L"), (-1, "R")):
        for sz, fb in ((1, "F"), (-1, "B")):
            g[f"motor_{fb}{nm}"] = ((0.04, 0.035, 0.04), (sx * 0.19, 0.015, sz * 0.11), "#1c1c1c", None, False)
            g[f"prop_{fb}{nm}"] = ((0.17, 0.004, 0.17), (sx * 0.19, 0.04, sz * 0.11), "#303030", None, "y")
        g[f"led_side_{nm}"] = ((0.012, 0.012, 0.25), (sx * 0.062, -0.03, 0.0), led, {"color": led, "strength": led_strength}, False)
    for sz, fb in ((1, "F"), (-1, "B")):
        g[f"led_arm_{fb}"] = ((0.36, 0.01, 0.014), (0, -0.02, sz * 0.11), led, {"color": led, "strength": led_strength}, False)
    g["led_nose"] = ((0.05, 0.012, 0.012), (0, -0.005, 0.17), "#f4fbff", {"color": "#f4fbff", "strength": led_strength * 0.6}, False)
    return g


def heli_geometry(color):
    g = {"body": ((2.0, 1.8, 4.4), (0, 1.3, 0.6), color, None, False),
         "nose": ((1.6, 1.2, 1.2), (0, 1.1, 3.3), color, None, False),
         "boom": ((0.4, 0.45, 6.0), (0, 1.75, -4.4), color, None, False),
         "fin": ((0.12, 1.6, 0.9), (0, 2.5, -7.2), color, None, False),
         "mast": ((0.3, 0.5, 0.3), (0, 2.45, 0.6), color, None, False),
         "rotor_a": ((11.0, 0.06, 0.35), (0, 2.75, 0.6), "#3a3a3a", None, "y"),
         "rotor_b": ((0.35, 0.06, 11.0), (0, 2.75, 0.6), "#3a3a3a", None, "y"),
         "skid_L": ((0.1, 0.1, 4.0), (0.9, 0.0, 0.6), "#3a3a3a", None, False),
         "skid_R": ((0.1, 0.1, 4.0), (-0.9, 0.0, 0.6), "#3a3a3a", None, False),
         "lamp": ((0.5, 0.35, 0.5), (0, 0.25, 3.2), "#fafcff", {"color": "#fafcff", "strength": 60}, False),
         "nav_red": ((0.18, 0.18, 0.18), (1.05, 1.3, 1.5), "#ff2020", {"color": "#ff2020", "strength": 30}, False),
         "nav_green": ((0.18, 0.18, 0.18), (-1.05, 1.3, 1.5), "#20ff50", {"color": "#20ff50", "strength": 30}, False),
         "strobe": ((0.2, 0.2, 0.2), (0, 2.0, -7.6), "#ffffff", {"color": "#ffffff", "strength": 120, "channel": "{id}_strobe"}, False)}
    return g


def beam_matrix(src, dst, half_deg):
    """Flat 3x3+pos for a unit cone part (axis +y, tip at +0.5) stretched from dst (base) up to src (tip)."""
    import math
    from core.mat import cross, norm, sub
    ax = sub(src, dst)
    L = math.sqrt(sum(a * a for a in ax)) or 1.0
    u = norm(ax)
    p1 = norm(cross(u, (1.0, 0.0, 0.0) if abs(u[0]) < 0.9 else (0.0, 0.0, 1.0)))
    p2 = cross(u, p1)
    d = 2 * L * math.tan(math.radians(half_deg))
    cols = (tuple(v * d for v in p1), ax, tuple(v * d for v in p2))
    R = [cols[j][i] for i in range(3) for j in range(3)]
    return R + [(src[i] + dst[i]) / 2 for i in range(3)]


def alt_at(keys, t):
    if not keys:
        return 30.0
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, a0), (t1, a1) in zip(keys, keys[1:]):
        if t <= t1:
            u = (t - t0) / max(t1 - t0, 1e-6)
            u = u * u * (3 - 2 * u)
            return a0 + (a1 - a0) * u
    return keys[-1][1]
def fpv_rot(yaw, pitch, roll):
    """Body matrix of a 3D-flown vehicle: yaw about +Y (0 = +Z), pitch about the body's left axis (+ = nose down), roll
    about its forward axis (+ = right side down)."""
    from core.mat import rz
    return mul(mul(ry(yaw), rx(pitch)), rz(roll))


GROUND = 0.12  # body clearance


MIRROR = 0.2  # how far an opt-in side mirror ("mirrors": true) sticks out past the body (m)
SPARK = (0.035, 0.035, 0.035)  # one spark: a tiny glowing cube, stretched along its velocity


def geometry(kind, color, opts=None):
    """{part: (size, local centre, colour, glow, spins)} in the vehicle frame. opts: the baked vehicle dict (opt-ins)."""
    if kind == "heli":
        return heli_geometry(color)
    if kind == "fpv":
        return fpv_geometry(color, (opts or {}).get("led", "#38ff5a"), (opts or {}).get("led_strength", 40.0))
    K = KINDS[kind]
    w, l, bh, r = K["w"], K["l"], K["body_h"], K["wheel"]
    g = {"body": ((w, bh, l), (0, GROUND + r * 0.6 + bh / 2, 0), color, None, False)}
    top = GROUND + r * 0.6 + bh
    cw, ch, cl, cz = K["cabin"]
    if kind == "truck":  # solid cab
        g["cabin"] = ((w * cw, ch, l * cl), (0, top + ch / 2, l * cz), color, None, False)
        g["glass"] = ((w * cw * 0.9, ch * 0.5, 0.04), (0, top + ch * 0.6, l * cz + l * cl / 2 + 0.01), "#101418", None, False)
    else:  # open greenhouse: roof on four pillars, a driver inside (reaction shots need a face behind the glass)
        cx, czl = w * cw / 2 - 0.05, l * cl / 2 - 0.05
        g["roof"] = ((w * cw, 0.08, l * cl), (0, top + ch - 0.04, l * cz), color, None, False)
        for px, pn in ((1, "L"), (-1, "R")):
            for pz, fb in ((1, "F"), (-1, "B")):
                g[f"pillar_{fb}{pn}"] = ((0.08, ch, 0.1), (px * cx, top + ch / 2, l * cz + pz * czl), color, None, False)
        g["seat"] = ((w * cw * 0.85, 0.55, 0.15), (0, top + 0.1, l * cz - 0.15), "#1c1c1c", None, False)
        g["driver_body"] = ((0.42, 0.5, 0.26), (0.38, top + 0.1, l * cz + 0.1), "#3a4a5e", None, False)
        g["driver_head"] = ((0.2, 0.24, 0.22), (0.38, top + 0.48, l * cz + 0.12), "#c8a888", None, False)
        g["driver_eyes"] = ((0.14, 0.04, 0.02), (0.38, top + 0.5, l * cz + 0.235), "#141414", None, False)
        if opts and opts.get("convertible"):  # opt-in (demo_fpv): top down — only the windshield frame stays ("roof" = its header)
            for pn in ("pillar_BL", "pillar_BR"):
                g.pop(pn)
            g["roof"] = ((w * cw, 0.07, 0.09), (0, top + ch - 0.035, l * cz + czl), color, None, False)
    if "cargo" in K:
        aw, ah, al, az = K["cargo"]
        g["cargo"] = ((w * aw, ah, l * al), (0, top + ah / 2 - 0.2, l * az), (opts or {}).get("cargo_color", "#8a8f96"), None, False)
    for sx, nm in ((1, "L"), (-1, "R")):
        for sz, fb in ((1, "F"), (-1, "B")):
            g[f"wheel_{fb}{nm}"] = ((0.26, 2 * r, 2 * r), (sx * (w / 2 - 0.12), r, sz * l * 0.32), "#151515", None, True)
        g[f"head_{nm}"] = ((0.3, 0.14, 0.05), (sx * w * 0.33, GROUND + r + bh * 0.45, l / 2 + 0.02), "#fff4dc", {"color": "#fff4dc", "strength": 25}, False)
        g[f"tail_{nm}"] = ((0.3, 0.12, 0.05), (sx * w * 0.36, GROUND + r + bh * 0.5, -l / 2 - 0.02), "#ff2010", {"color": "#ff2010", "strength": 8}, False)
    if K.get("lightbar"):
        g["bar_red"] = ((0.55, 0.12, 0.25), (0.3, top + ch + 0.06, l * cz), "#ff1a1a", {"color": "#ff1a1a", "strength": 40, "channel": "{id}_red"}, False)
        g["bar_blue"] = ((0.55, 0.12, 0.25), (-0.3, top + ch + 0.06, l * cz), "#1a4dff", {"color": "#1a4dff", "strength": 40, "channel": "{id}_blue"}, False)
    if opts and opts.get("mirrors") and kind != "truck":  # door mirrors at the A-pillars (they can be clipped and fold back)
        for sx, nm in ((1, "L"), (-1, "R")):
            g[f"mirror_{nm}"] = ((MIRROR, 0.13, 0.09), (sx * (w / 2 + MIRROR / 2), top + 0.1, l * cz + l * cl / 2 - 0.08), color, None, False)
    if opts and opts.get("tape"):  # conspicuity tape: red/white reflective blocks along both flanks (sells speed in a side view)
        n = int(l / 0.6)
        for sx, nm in ((1, "L"), (-1, "R")):
            for k in range(n):
                col = "#ff2a1a" if k % 2 else "#f2f2f2"
                g[f"tape_{nm}{k}"] = ((0.03, 0.09, 0.5), (sx * (w / 2 + 0.01), GROUND + r * 0.6 + 0.16, -l / 2 + 0.3 + k * l / n), col,
                                      {"color": col, "strength": 0.9}, False)
    return g


def mirror_pose(c, sx, deg):
    """A door mirror folded back by deg about its hinge on the body side (local frame): (rotation, centre)."""
    a = sx * deg
    hinge = (sx * (abs(c[0]) - MIRROR / 2), c[1], c[2])
    R = ry(a)
    return R, add(hinge, apply(R, (c[0] - hinge[0], 0.0, 0.0)))


def spark_matrix(S, t):
    """A baked spark [f_emit, x, y, z, vx, vy, vz, life_s] at t seconds after emission: flat matrix + alive?"""
    from core.mat import cross, norm
    _, x, y, z, vx, vy, vz, life = S
    tc = min(max(t, 0.0), life)
    p = (x + vx * tc, max(0.02, y + vy * tc - 4.9 * tc * tc), z + vz * tc)
    if not 0.0 <= t <= life:  # unborn / dead: a speck at its birth or death point (motion blur then streaks from there)
        return [1e-4, 0, 0, 0, 1e-4, 0, 0, 0, 1e-4, *[round(v, 4) for v in p]], False
    v = (vx, vy - 9.8 * tc, vz)
    sp = math.sqrt(sum(a * a for a in v)) or 1.0
    u = norm(v)
    p1 = norm(cross(u, (0.0, 1.0, 0.0) if abs(u[1]) < 0.9 else (1.0, 0.0, 0.0)))
    p2 = cross(u, p1)
    k = max(1.0, sp * 0.03 / SPARK[2])  # a 30 ms streak
    cols = (p1, p2, tuple(a * k for a in u))
    R = [round(cols[j][i], 5) for i in range(3) for j in range(3)]
    return R + [round(v, 4) for v in p], True


class VehicleEval:
    def __init__(self, world):
        self.world = world
        self.geo = {vid: geometry(V["kind"], V.get("color", "#777777"), V) for vid, V in world.vehicles.items()}

    def sample(self, vid, w):
        tr = self.world.vehicles[vid]["track"]
        w = max(0.0, min(w, len(tr) - 1.0))
        i = min(int(w), len(tr) - 2)
        u = w - i
        a, b = tr[i], tr[i + 1]
        dy = (b[2] - a[2] + 180) % 360 - 180
        on = (a[5] if len(a) > 5 else 1) if u < 0.5 else (b[5] if len(b) > 5 else 1)
        return [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + dy * u, a[3] + (b[3] - a[3]) * u, a[4] + (b[4] - a[4]) * u, on]

    def fill(self, st, w):
        fps = self.world.fps
        for vid, V in self.world.vehicles.items():
            x, z, yaw, v, spin, on = self.sample(vid, w)
            R = ry(yaw)
            K = KINDS[V["kind"]]
            if K.get("fly3d"):
                self._fill_fpv(st, w, vid, V, x, z, yaw, v, spin)
                continue
            if K.get("air"):
                self._fill_air(st, w, vid, V, x, z, yaw, v)
                continue
            base = (x, 0.0 if on else -200.0, z)  # off stage: parked far below the floor (not rendered, not in checks)
            fold = V.get("mirror_fold") or {}
            for pn, (size, c, col, glow, spins) in self.geo[vid].items():
                Rp = mul(R, rx(spin)) if spins else R
                if pn.startswith("mirror_") and pn[-1] in fold:  # clipped: snaps back against the door over 3 frames
                    Rm, c = mirror_pose(c, 1 if pn[-1] == "L" else -1, 75.0 * min(1.0, max(0.0, (w - fold[pn[-1]]) / 3.0)))
                    Rp = mul(R, Rm)
                st["parts"][f"{vid}.{pn}"] = flat(Rp, add(base, apply(R, c)))
            if V.get("sparks"):  # baked spark particles + one orange light at their centre
                live = []
                for k, S in enumerate(V["sparks"]):
                    m, alive = spark_matrix(S, (w - S[0]) / fps)
                    st["parts"][f"{vid}.spark_{k}"] = m
                    if alive:
                        live.append(m[9:12])
                if live:
                    st["dyn_lights"][f"{vid}.spark"] = {"pos": [sum(p[i] for p in live) / len(live) for i in range(3)], "level": min(1.0, len(live) / 6)}
                else:
                    st["dyn_lights"][f"{vid}.spark"] = {"pos": [x, -50.0, z], "level": 0.0}
            hw, hl = K["w"] / 2, K["l"] / 2
            corners = [add(base, apply(R, (sx * hw, 0, sz * hl))) for sx in (-1, 1) for sz in (-1, 1)]
            cab = self.geo[vid].get("cabin") or self.geo[vid]["roof"]
            height = cab[1][1] + cab[0][1] / 2
            if "cargo" in self.geo[vid]:
                height = max(height, self.geo[vid]["cargo"][1][1] + self.geo[vid]["cargo"][0][1] / 2)
            lo = (min(p[0] for p in corners), 0.0, min(p[2] for p in corners))
            hi = (max(p[0] for p in corners), height, max(p[2] for p in corners))
            fwd = apply(R, (0, 0, 1))
            st["points"][vid] = {
                "centre": (x, height * 0.5, z), "box": (lo, hi), "yaw": yaw, "speed": v, "fwd": fwd,
                "front": add(base, apply(R, (0, GROUND + K["wheel"] + K["body_h"] * 0.5, hl))),
                "rear": add(base, apply(R, (0, GROUND + K["wheel"] + K["body_h"] * 0.5, -hl))),
                "driver": add(base, apply(R, self.geo[vid]["driver_head"][1] if "driver_head" in self.geo[vid] else (0.4, height - 0.3, cab[1][2]))),
                "roof": add(base, apply(R, (0, height + 0.05, 0))),
            }
            # headlights: one spot per vehicle, slightly down the road
            d = apply(R, (0, -0.08, 1))
            st["dyn_lights"][f"{vid}.beam"] = {"pos": list(add(base, apply(R, (0, 0.8, hl + 0.3)))), "dir": list(d), "level": 1.0}
            if "driver_head" in self.geo[vid]:  # dashboard glow: the practical that lights a driver's face at night
                dh = self.geo[vid]["driver_head"][1]
                st["dyn_lights"][f"{vid}.dash"] = {"pos": list(add(base, apply(R, (dh[0], dh[1] - 0.25, dh[2] + 0.55)))), "level": 1.0}
            if K.get("lightbar"):  # alternating red/blue (default 2.5 Hz), hard on/off like real strobes
                ph = (w / fps * V.get("strobe_hz", 2.5)) % 1.0
                red, blue = (1.0, 0.0) if ph < 0.5 else (0.0, 1.0)
                st["channels"][f"{vid}_red"], st["channels"][f"{vid}_blue"] = red, blue
                roof = st["points"][vid]["roof"]
                st["dyn_lights"][f"{vid}.red"] = {"pos": list(add(roof, (0, 0.2, 0))), "level": red}
                st["dyn_lights"][f"{vid}.blue"] = {"pos": list(add(roof, (0, 0.2, 0))), "level": blue}

        for vid, V in self.world.vehicles.items():  # searchlights aim at their target once every vehicle is placed
            tgt = V.get("searchlight")
            if tgt and vid in st["points"] and tgt in st["points"]:
                src, aim = st["points"][vid]["lamp"], st["points"][tgt]["centre"]
                gnd = (aim[0], 0.05, aim[2])
                st["dyn_lights"][f"{vid}.search"] = {"pos": list(src), "dir": [gnd[i] - src[i] for i in range(3)], "level": 1.0}
                st["parts"][f"{vid}.beam"] = beam_matrix(src, gnd, V.get("search_deg", 6) * 0.42)

    def _fill_air(self, st, w, vid, V, x, z, yaw, v):
        """Aircraft: the road path in plan, a keyed altitude, a nose-down pitch with speed, a spinning rotor, blinking strobe."""
        from core.mat import rz
        fps = self.world.fps
        y = alt_at(V.get("alt"), w / fps)
        R = mul(ry(yaw), rx(min(10.0, v * 0.35)))  # nose down when moving
        base = (x, y, z)
        rot = (w / fps * 360 * 4.3) % 360
        for pn, (size, c, col, glow, spins) in self.geo[vid].items():
            Rp = mul(R, ry(rot)) if spins == "y" else R
            st["parts"][f"{vid}.{pn}"] = flat(Rp, add(base, apply(R, c)))
        st["channels"][f"{vid}_strobe"] = 1.0 if (w / fps) % 1.0 < 0.08 else 0.0
        hw, hl = 1.2, 6.0
        lo, hi = (x - hl, y, z - hl), (x + hl, y + 3.0, z + hl)
        st["points"][vid] = {"centre": (x, y + 1.2, z), "box": (lo, hi), "yaw": yaw, "speed": v, "fwd": apply(R, (0, 0, 1)),
                             "base_y": y, "lamp": add(base, apply(R, (0, 0.1, 3.2))), "roof": (x, y + 3.0, z),
                             "front": add(base, apply(R, (0, 1.2, 3.8))), "rear": add(base, apply(R, (0, 1.6, -7.5))),
                             "driver": add(base, apply(R, (0.4, 1.6, 2.6)))}

    def _fill_fpv(self, st, w, vid, V, x, z, yaw, v, spin):
        """3D-flown quad: height / pitch / roll from the baked "fly" rows (roll unwrapped: a barrel roll runs 0→360),
        body matrix ry(yaw)·rx(pitch)·rz(roll) (pitch + = nose down, roll + = right side down), props spin, LED light."""
        fl = V["fly"]
        k = max(0.0, min(w, len(fl) - 1.0))
        i = min(int(k), len(fl) - 2)
        u = k - i
        y, pitch, roll = (fl[i][j] + (fl[i + 1][j] - fl[i][j]) * u for j in range(3))
        R = fpv_rot(yaw, pitch, roll)
        base = (x, y, z)
        for pn, (size, c, col, glow, spins) in self.geo[vid].items():
            Rp = mul(R, ry(spin)) if spins == "y" else R
            st["parts"][f"{vid}.{pn}"] = flat(Rp, add(base, apply(R, c)))
        r = KINDS[V["kind"]]["w"] / 2
        up, fwd = apply(R, (0, 1, 0)), apply(R, (0, 0, 1))
        st["points"][vid] = {"centre": base, "box": ((x - r, y - r, z - r), (x + r, y + r, z + r)), "yaw": yaw, "speed": v, "fwd": fwd,
                             "base_y": y, "rot": R, "up": up, "pitch": pitch, "roll": roll, "front": add(base, apply(R, (0, 0, 0.2))),
                             "rear": add(base, apply(R, (0, 0, -0.2))), "roof": add(base, apply(R, (0, 0.08, 0))), "driver": base}
        if V.get("led"):
            st["dyn_lights"][f"{vid}.led"] = {"pos": list(add(base, apply(R, (0, -0.08, 0)))), "level": 1.0}

    def part_defs(self):
        out = {}
        for vid, g in self.geo.items():
            for pn, (size, c, col, glow, spins) in g.items():
                gl = dict(glow, channel=glow["channel"].format(id=vid)) if glow and glow.get("channel") else glow
                out[f"{vid}.{pn}"] = {"kind": "box", "size": list(size), "color": col, "glow": gl}
            for k in range(len(self.world.vehicles[vid].get("sparks") or [])):
                out[f"{vid}.spark_{k}"] = {"kind": "box", "size": list(SPARK), "color": "#ffc46a", "glow": {"color": "#ffb24a", "strength": 90}}
        for vid, V in self.world.vehicles.items():  # searchlight shaft: an additive cone card (cheap stand-in for volumetrics)
            if KINDS[V["kind"]].get("air") and V.get("searchlight"):
                out[f"{vid}.beam"] = {"kind": "cone", "size": [1, 1, 1], "color": "#f2f5ff",
                                      "glow": {"color": "#f2f5ff", "strength": V.get("beam_card", 0.5), "beam": True}}
        return out

    def light_defs(self):
        out = {}
        for vid, V in self.world.vehicles.items():
            if KINDS[V["kind"]].get("air"):
                if V.get("led"):  # an FPV quad's LEDs: a small coloured point light that paints the road / walls it skims
                    out[f"{vid}.led"] = {"type": "point", "color": V["led"], "watts": V.get("led_watts", 60), "radius": 0.06, "shadow": False}
                    if "led_volume" in V:  # opt-in: how much the LED lights the fog (an on-board camera sits inside that glow)
                        out[f"{vid}.led"]["volume"] = V["led_volume"]
                if V.get("searchlight"):
                    out[f"{vid}.search"] = {"type": "spot", "color": "#f2f5ff", "watts": V.get("search_watts", 600000), "spot_deg": V.get("search_deg", 6),
                                            "radius": 0.25, "shadow": True, "volume": V.get("search_volume", 0.05)}
                continue
            out[f"{vid}.beam"] = {"type": "spot", "color": "#fff1d6", "watts": V.get("beam_watts", 9000 if V["kind"] != "truck" else 12000), "spot_deg": 55,
                                  "radius": 0.2, "shadow": True}
            if V["kind"] != "truck":
                out[f"{vid}.dash"] = {"type": "point", "color": "#9fc4ff", "watts": V.get("dash_watts", 25), "radius": 0.1, "shadow": False}
            if V.get("sparks"):
                out[f"{vid}.spark"] = {"type": "point", "color": "#ff9a3a", "watts": 30, "radius": 0.3, "shadow": False, "volume": 0.02}
            if KINDS[V["kind"]].get("lightbar"):
                out[f"{vid}.red"] = {"type": "point", "color": "#ff2020", "watts": 900, "radius": 0.15, "shadow": False}
                out[f"{vid}.blue"] = {"type": "point", "color": "#2050ff", "watts": 1100, "radius": 0.15, "shadow": False}
        return out
