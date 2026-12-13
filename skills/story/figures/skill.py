"""fight: beat sheet -> choreography. The director writes exchanges (who attacks with what, how it is defended,
rhythm); this compiles poses, footwork, spacing, hit-sell timing (anticipation, hit-stop, recoil), prop chains
(kick a table -> it tips -> its candle goes out) and named contact events that cameras and edits anchor to.
"""
import math

from core import figure
from core.figure import POSES

VERSION = "0.2"
FPS = 24
# attack: (windup pose, strike pose, lunge m, reach m = pelvis distance at contact, target point)
ATTACKS = {
    "slash_high": ("windup_high", "slash_high", 0.35, 1.45, "head"),
    "slash_side": ("windup_side", "slash_side", 0.20, 1.35, "chest"),
    "thrust": ("windup_thrust", "thrust", 0.50, 1.50, "chest"),
    "kick_front": ("chamber_kick", "kick_front", 0.10, 1.00, "chest"),
    "thrust_long": ("windup_thrust_long", "thrust_long", 0.55, 1.30, "chest"),  # blade level and aimed: bodies stay ~1.3 m apart
    "slash_cross": ("windup_side", "slash_cross", 0.45, 1.30, "chest"),  # long right-to-left cut, arm out: bodies stay ~1 m apart
}
# defence: (pose, retreat m, outcome) ; outcome: blocked | miss | hit | down
DEFENCES = {
    "parry_high": ("parry_high", 0.0, "blocked"), "parry_mid": ("parry_mid", 0.0, "blocked"),
    "duck": ("duck", 0.0, "miss"), "dodge_back": ("dodge_back", 0.55, "miss"),
    "hit": ("hit_react", 0.0, "hit"), "down": ("hit_react", 0.0, "down"),
}
RHYTHM = {"fast": dict(windup=5, strike=4, recover=7, gap=3), "normal": dict(windup=8, strike=4, recover=9, gap=6),
          "slow": dict(windup=13, strike=6, recover=12, gap=10)}
HITSTOP = 3


def mirror(p):
    out = {}
    for k, v in p.items():
        if k.endswith("_L"):
            out[k[:-2] + "_R"] = v
        elif k.endswith("_R"):
            out[k[:-2] + "_L"] = v
        elif k in ("spine_twist", "spine_side", "neck_twist", "roll"):
            out[k] = -v
        else:
            out[k] = v
    return out


class Fighter:
    def __init__(self, fid, spec):
        self.id, self.spec = fid, spec
        self.x, self.z = spec["start"]
        self.yaw = spec.get("yaw", 0.0)
        self.lift = spec.get("start_lift", 0.0)  # opt-in: starts perched (roof); kept on every key until a `drop` beat
        self.keys = []

    def key(self, f, pose, ease="smooth", **root):
        if "x" in root:
            self.x, self.z = root["x"], root["z"]
        if "yaw" in root:
            self.yaw = root["yaw"]
        p = dict(POSES[pose]) if isinstance(pose, str) else dict(pose)
        p.update(x=self.x, z=self.z, yaw=self.yaw)
        if self.lift and "lift" not in p:
            p["lift"] = self.lift
        if self.keys and self.keys[-1]["f"] >= f:
            f = self.keys[-1]["f"] + 1
        self.keys.append({"f": round(f, 2), "pose": p, "ease": ease, "name": pose if isinstance(pose, str) else "custom"})
        return f


def _fwd(pose_name, point, weapon=True):
    """Forward (local +Z) and height of a named point of a pose, relative to the pelvis, at the origin facing +Z."""
    _, pts = figure.pose_world({**POSES[pose_name], "x": 0, "z": 0, "yaw": 0}, weapon)
    return pts[point][2], pts[point][1]


def contact_distance(attack, defense):
    """Pelvis-to-pelvis distance at which the attack lands where the defence (or the body, for misses) is."""
    _, sp, lunge, _, target = ATTACKS[attack]
    tip_fwd, _ = _fwd(sp, "foot_L" if attack == "kick_front" else "tip")
    dpose, retreat, outcome = DEFENCES[defense]
    body = "hit_react" if outcome in ("hit", "down") else "guard"  # misses: where the body would have been
    tgt_fwd, _ = _fwd(body if outcome != "blocked" else "guard", target, weapon=True)
    d = tip_fwd + tgt_fwd - 0.08  # a little overlap so the hit reads as contact
    if outcome == "blocked":
        d += 0.30  # blade meets blade in front of the body
    return d


def yaw_to(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))


def compile(spec, scene):
    rows, events, objects = [], [], {o["id"]: o for o in scene["objects"]}
    F = {fid: Fighter(fid, s) for fid, s in spec["fighters"].items()}
    ids = list(F)
    f = 0.0
    a0, b0 = F[ids[0]], F[ids[1]]
    for fi in F.values():
        other = b0 if fi is a0 else a0
        fi.yaw = yaw_to((fi.x, fi.z), (other.x, other.z))
        fi.key(0, fi.spec.get("first_pose", "guard"))
    furniture = [(oid, o) for oid, o in objects.items()
                 if any(oid.startswith(k) for k in ("Table", "Bench", "Counter", "Pillar", "Step", "WineRack", *spec.get("obstacles", ())))
                 and "hinge" not in o]
    bounds = spec.get("bounds")  # opt-in [[xmin, xmax], [zmin, zmax]] for sets other than the inn hall

    def clear(x, z, pad=0.32):
        for oid, o in furniture:
            if "hinge" in o or o["pos"][1] > 0.5:
                continue
            (sx, sy, sz), (ox, oy, oz) = o["size"], o["pos"]
            if abs(x - ox) < sx / 2 + pad and abs(z - oz) < sz / 2 + pad:
                return False
        if bounds:
            return bounds[0][0] < x < bounds[0][1] and bounds[1][0] < z < bounds[1][1]
        return abs(x) < 5.6 and -4.1 < z < 4.1

    def settle(mx, mz, line, d0):
        """Shift the pair's midpoint (never the spacing) until both stand clear of furniture."""
        for r_ in [0, 0.3, 0.6, 0.9, 1.2, 1.6, 2.0]:
            for k in range(8 if r_ else 1):
                ox, oz = mx + r_ * math.cos(k * math.pi / 4), mz + r_ * math.sin(k * math.pi / 4)
                a = (ox - math.sin(line) * d0 / 2, oz - math.cos(line) * d0 / 2)
                d = (ox + math.sin(line) * d0 / 2, oz + math.cos(line) * d0 / 2)
                if clear(*a) and clear(*d):
                    return a, d, r_
        return (mx - math.sin(line) * d0 / 2, mz - math.cos(line) * d0 / 2), (mx + math.sin(line) * d0 / 2, mz + math.cos(line) * d0 / 2), None

    n_ex = 0
    for beat in spec["phrase"]:
        kind = beat["type"]
        if kind == "walk":  # walk to a point, alternating steps
            fi = F[beat["who"]]
            tx, tz = beat["to"]
            dist = math.hypot(tx - fi.x, tz - fi.z)
            steps = max(2, round(dist / 0.7))
            dur = beat.get("dur", steps * 0.45) * FPS
            sx, sz, yaw = fi.x, fi.z, yaw_to((fi.x, fi.z), (tx, tz))
            for i in range(1, steps + 1):
                k = i / steps
                pose = POSES["step"] if i % 2 else mirror(POSES["step"])
                fi.key(f + dur * k, pose if i < steps else beat.get("end_pose", "guard"), "linear" if i < steps else "smooth",
                       x=sx + (tx - sx) * k, z=sz + (tz - sz) * k, yaw=yaw)
            for other in F.values():
                if other is not fi:
                    other.key(f + dur, "guard", yaw=yaw_to((other.x, other.z), (fi.x, fi.z)))
            fi.key(f + dur + 4, beat.get("end_pose", "guard"), yaw=yaw_to((fi.x, fi.z), next((o.x, o.z) for o in F.values() if o is not fi)))
            events.append({"id": beat.get("id", f"{fi.id}_walk"), "f": round(f, 1), "dur": round(dur, 1), "kind": "walk", "who": fi.id})
            f += dur + 4
        elif kind == "standoff":
            dur = beat.get("dur", 1.0) * FPS
            for fi in F.values():
                fi.key(f + dur * 0.3, "guard")
                fi.key(f + dur, "guard")
            events.append({"id": beat.get("id", "standoff"), "f": round(f, 1), "dur": round(dur, 1), "kind": "hold"})
            f += dur
        elif kind == "exchange":
            n_ex += 1
            A, D = F[beat["attacker"]], F[beat.get("defender") or next(i for i in ids if i != beat["attacker"])]
            wp, sp, lunge, reach, target = ATTACKS[beat["attack"]]
            dpose, retreat, outcome = DEFENCES[beat["defense"]]
            r = RHYTHM[beat.get("rhythm", "normal")]
            # spacing: place both on the current line so the contact distance equals reach
            line = math.atan2(D.x - A.x, D.z - A.z) + math.radians(beat.get("circle", 0))
            mx, mz = (A.x + D.x) / 2, (A.z + D.z) / 2
            reach = contact_distance(beat["attack"], beat["defense"])
            d0 = reach + lunge - (0 if outcome == "miss" else retreat) + beat.get("spacing_add", 0.0)  # optional: stop short (m)
            if beat.get("anchor") in ("defender", "attacker"):  # opt-in: one side holds its spot, the other closes the distance
                if beat["anchor"] == "defender":
                    dx, dz = D.x, D.z
                    ax, az = dx - math.sin(line) * d0, dz - math.cos(line) * d0
                else:
                    ax, az = A.x, A.z
                    dx, dz = ax + math.sin(line) * d0, az + math.cos(line) * d0
                moved = 0.0
                if not (clear(ax, az) and clear(dx, dz)):
                    rows.append(("⚠", f"exchange {n_ex}: anchored spacing puts someone near furniture / outside the bounds"))
            else:
                (ax, az), (dx, dz), moved = settle(mx, mz, line, d0 + retreat + 0.3)
                # settle checked the extremes (retreat included); now place at the real start spacing
                cxm, czm = (ax + dx) / 2, (az + dz) / 2
                ax, az = cxm - math.sin(line) * d0 / 2, czm - math.cos(line) * d0 / 2
                dx, dz = cxm + math.sin(line) * d0 / 2, czm + math.cos(line) * d0 / 2
            if moved:
                rows.append(("✓", f"exchange {n_ex}: pair shifted {moved:.1f} m to stay clear of furniture"))
            elif moved is None:
                rows.append(("✗", f"exchange {n_ex}: no clear spot for this spacing near the pair"))
            yaw_a, yaw_d = math.degrees(line), math.degrees(line) + 180
            t_set = f + (beat["approach_s"] * FPS if beat.get("approach_s") else r["gap"])  # opt-in: steps in over approach_s
            if beat.get("approach_s") and math.hypot(ax - A.x, az - A.z) > 0.2:
                A.key((f + t_set) / 2, "step", "linear", x=(A.x + ax) / 2, z=(A.z + az) / 2, yaw=yaw_a)
            A.key(t_set, "guard", x=ax, z=az, yaw=yaw_a)
            D.key(t_set, "guard", x=dx, z=dz, yaw=yaw_d)
            t_wind = t_set + r["windup"]
            t_hit = t_wind + r["strike"]
            A.key(t_wind, wp, "slow")
            cx, cz = ax + math.sin(line) * lunge, az + math.cos(line) * lunge
            A.key(t_hit, sp, "fast", x=cx, z=cz)
            if outcome in ("blocked", "miss"):
                D.key(t_set + r["windup"] * 0.5, "guard")
                rx_, rz_ = dx + math.sin(line) * retreat, dz + math.cos(line) * retreat
                D.key(t_hit - 1, dpose, "fast", x=rx_, z=rz_)
            elif beat.get("defender_pose"):  # optional: the defender is caught mid-move (e.g. raising his own blow), chest open
                D.key(t_set + r["windup"] * 0.4, "guard")
                D.key(t_hit, beat["defender_pose"], "smooth")
            else:
                D.key(t_hit, "guard")
            hold = HITSTOP if outcome in ("blocked", "hit", "down") else 1
            A.key(t_hit + hold, sp, "hold")
            if outcome in ("blocked", "miss"):
                D.key(t_hit + hold, dpose, "hold")
            push = beat.get("push", 0.5 if outcome in ("hit", "down") else 0.0)
            if outcome in ("hit", "down"):
                px, pz = D.x + math.sin(line) * push, D.z + math.cos(line) * push
                D.key(t_hit + hold + 3, "hit_react", "fast", x=D.x + math.sin(line) * push * 0.6, z=D.z + math.cos(line) * push * 0.6)
                if outcome == "down":
                    D.key(t_hit + hold + 14, "fallen", "smooth", x=px + math.sin(line) * 0.5, z=pz + math.cos(line) * 0.5)
                else:
                    D.key(t_hit + hold + 10, "stagger", x=px, z=pz)
            t_end = t_hit + hold + r["recover"]
            A.key(t_end, "guard", "smooth", x=cx - math.sin(line) * lunge * 0.5, z=cz - math.cos(line) * lunge * 0.5)
            if outcome != "down":
                D.key(t_end + 2, "guard", yaw=yaw_d)
            eid = f"x{n_ex}"
            events.append({"id": f"{eid}_windup", "f": round(t_set, 1), "kind": "windup", "actor": A.id, "attacker": A.id, "defender": D.id})
            events.append({"id": f"{eid}_contact", "f": round(t_hit, 1), "kind": "contact", "actor": A.id, "attacker": A.id, "defender": D.id,
                           "attack": beat["attack"], "defense": beat["defense"], "outcome": outcome, "target": target,
                           "subject": D.id, "line_deg": round(math.degrees(line), 1)})
            if beat.get("label"):
                events[-1]["label"] = beat["label"]
            f = t_end
        elif kind == "kick_table":
            n_ex += 1
            A = F[beat["who"]]
            D = F[next(i for i in ids if i != beat["who"])]
            tid = beat["table"]
            t = objects[tid]
            tx, tz = t["pos"][0], t["pos"][2]
            # stand on the table's far side from the defender, kick it toward them
            want = math.atan2(D.x - tx, D.z - tz)
            ang = None
            for dev in (0, 20, -20, 40, -40, 60, -60, 90, -90):
                a_ = want + math.radians(dev)
                sx, sz = tx - math.sin(a_) * 1.05, tz - math.cos(a_) * 1.05
                if clear(sx, sz, 0.25):
                    ang = a_
                    break
            if ang is None:
                ang = want
                sx, sz = tx - math.sin(ang) * 1.05, tz - math.cos(ang) * 1.05
                rows.append(("✗", f"kick_table: no clear standing spot around {tid}"))
            else:
                rows.append(("✓", f"kick_table: kicker stands {math.degrees(ang - want):+.0f}° off the line to {D.id} (clear spot)"))
            r = RHYTHM[beat.get("rhythm", "normal")]
            appr = max(8.0, math.hypot(sx - A.x, sz - A.z) / 2.2 * FPS)  # ~2.2 m/s approach
            mx_, mz_ = (A.x + sx) / 2, (A.z + sz) / 2
            if not clear(mx_, mz_, 0.25):  # route around whatever sits on the straight line
                nx, nz = -(sz - A.z), (sx - A.x)
                nn = math.hypot(nx, nz) or 1.0
                for off in (0.6, -0.6, 1.0, -1.0, 1.4, -1.4):
                    if clear(mx_ + nx / nn * off, mz_ + nz / nn * off, 0.25):
                        mx_, mz_ = mx_ + nx / nn * off, mz_ + nz / nn * off
                        break
            A.key(f + appr * 0.5, "step", "linear", x=mx_, z=mz_, yaw=math.degrees(math.atan2(mx_ - A.x, mz_ - A.z)))
            A.key(f + appr, mirror(POSES["step"]), "linear", x=sx, z=sz, yaw=math.degrees(ang))
            A.key(f + appr + 4, "guard")
            D.key(f + appr, "guard", yaw=math.degrees(ang) + 180)
            events.append({"id": "kick_approach", "f": round(f, 1), "dur": round(appr, 1), "kind": "walk", "who": A.id})
            t_wind = f + appr + 4 + r["windup"]
            t_hit = t_wind + r["strike"]
            A.key(t_wind, "chamber_kick", "slow")
            A.key(t_hit, "kick_front", "fast")
            A.key(t_hit + HITSTOP, "kick_front", "hold")
            A.key(t_hit + HITSTOP + r["recover"], "guard")
            D.key(t_hit + 2, "guard", yaw=math.degrees(ang) + 180)
            D.key(t_hit + 8, "dodge_back", "fast", x=D.x + math.sin(ang) * 0.5, z=D.z + math.cos(ang) * 0.5)
            D.key(t_hit + 20, "guard")
            # hinge the table on its far bottom edge and tip it 85 degrees away from the kicker
            half = t["size"][2] / 2 if abs(math.cos(ang)) > abs(math.sin(ang)) else t["size"][0] / 2
            pivot = [tx + math.sin(ang) * half, 0.0, tz + math.cos(ang) * half]
            axis = [math.cos(ang), 0.0, -math.sin(ang)]
            ch = f"{tid}_tip"
            t["hinge"] = {"pivot": pivot, "axis": axis, "channel": ch}
            scene["channels"][ch] = 0.0
            events.append({"id": "table_kick", "f": round(t_hit, 1), "dur": 9, "sets": {ch: [0, 85]}, "kind": "contact",
                           "actor": A.id, "attacker": A.id, "defender": D.id, "subject": tid, "outcome": "prop"})
            num = tid.replace("Table", "")
            for oid in (f"Candle{num}", f"Bench{num}a", f"Bench{num}b"):
                if oid in objects and oid.startswith("Candle"):
                    objects[oid]["attach"] = tid
            for L in scene["lights"]:
                if L["id"] == f"CandleLight{num}":
                    L["attach"] = tid
            if f"candle{num}" in scene["channels"]:
                events.append({"id": f"candle{num}_out", "f": round(t_hit + 4, 1), "dur": 3, "sets": {f"candle{num}": [1, 0]},
                               "kind": "light_out", "subject": f"Candle{num}", "cause": "table_kick"})
            f = t_hit + HITSTOP + r["recover"]
        elif kind == "drop":  # opt-in: a perched fighter (spec start_lift) springs off the roof, falls, lands crouched
            fi = F[beat["who"]]
            tx, tz = beat["to"]
            T = beat.get("dur", 0.7) * FPS
            sx, sz, h0 = fi.x, fi.z, fi.lift
            face = F[beat["face"]] if beat.get("face") else None
            yaw = yaw_to((tx, tz), (face.x, face.z)) if face else yaw_to((sx, sz), (tx, tz))
            t0 = f + beat.get("delay", 0.0) * FPS
            fi.key(t0, beat.get("perch_pose", "crouch_hide"))
            up = beat.get("hop", 0.35)  # apex above the perch: y(u) = h0 + b u - (h0 + b) u^2, max = h0 + up
            b = 2 * up + math.sqrt(4 * up * up + 4 * up * max(h0, 0.0))
            n = 6
            for i in range(1, n):
                u = i / n
                p = dict(POSES["jump_tuck"])
                p["lift"] = max(0.0, h0 + b * u - (h0 + b) * u * u)
                fi.key(t0 + T * u, p, "linear", x=sx + (tx - sx) * u, z=sz + (tz - sz) * u, yaw=yaw)
            fi.lift = 0.0
            t_land = t0 + T
            fi.key(t_land, "duck", "linear", x=tx, z=tz, yaw=yaw)
            tk = t_land
            for th in beat.get("then", ()):  # opt-in moves straight off the landing: [pose, seconds after the previous, face [x, z]?]
                tk += th[1] * FPS
                fi.key(tk, th[0], "fast", **({"yaw": yaw_to((fi.x, fi.z), tuple(th[2]))} if len(th) > 2 else {}))
            if beat.get("then"):
                events.append({"id": f"{fi.id}_strike", "f": round(tk, 1), "kind": "strike", "who": fi.id})
            fi.key(tk + beat.get("rise_s", 0.35) * FPS, "guard", "smooth", yaw=yaw)
            for wid in beat.get("watch", ()):  # these turn toward the landing
                wf = F[wid]
                wf.key(t0 + T * 0.6, "guard", yaw=yaw_to((wf.x, wf.z), (tx, tz)))
            events.append({"id": f"{fi.id}_jump", "f": round(t0, 1), "kind": "jump", "who": fi.id})
            events.append({"id": beat.get("id", f"{fi.id}_land"), "f": round(t_land, 1), "kind": "land", "who": fi.id, "subject": fi.id})
            f += beat.get("advance", beat.get("delay", 0.0) + beat.get("dur", 0.7) + beat.get("rise_s", 0.35)) * FPS
        elif kind == "move":  # opt-in: several fighters step at once (circling, closing in), each optionally facing someone
            dur = beat.get("dur", 1.0) * FPS
            for who, m in beat["moves"].items():
                fi = F[who]
                tx, tz = m["to"]
                sx, sz = fi.x, fi.z
                face = m.get("face", beat.get("face"))
                yaw_at = (lambda x, z, face=face: yaw_to((x, z), (F[face].x, F[face].z))) if face else (lambda x, z: yaw_to((sx, sz), (tx, tz)))
                dist = math.hypot(tx - sx, tz - sz)
                steps = max(2, round(dist / 0.45)) if dist > 0.05 else 0
                end_pose = m.get("end_pose", "guard")
                if not steps:
                    fi.key(f + dur, end_pose, yaw=yaw_at(sx, sz))
                    continue
                for i in range(1, steps + 1):
                    k = i / steps
                    x, z = sx + (tx - sx) * k, sz + (tz - sz) * k
                    pose = (POSES["step"] if i % 2 else mirror(POSES["step"])) if i < steps else end_pose
                    fi.key(f + dur * k, pose, "linear" if i < steps else "smooth", x=x, z=z, yaw=yaw_at(x, z))
            events.append({"id": beat.get("id", "move"), "f": round(f, 1), "dur": round(dur, 1), "kind": "walk", "who": ",".join(beat["moves"])})
            f += dur
        elif kind == "run":  # opt-in (demo_runner): a sprint along a ground path with flight phases, planted feet, arm swing
            # and vault / leap / squeeze moves (core/gait.py); one `footfall` event per contact, takeoff / apex / land per move
            from core import gait
            fi = F[beat["who"]]
            hgt = fi.spec.get("height", 1.75)
            g = gait.plan(beat, f + beat.get("first_contact_s", 0.0) * FPS, hgt, key_from=f)
            fi.keys = [k_ for k_ in fi.keys if k_["f"] < g["keys"][0][0]]
            for fr_, p_ in g["keys"]:
                fi.key(fr_, p_, "linear", x=p_["x"], z=p_["z"], yaw=p_["yaw"])
            events += g["events"]
            rows += gait.measure(g, beat, objects, hgt)
            f = f + beat["advance"] * FPS if "advance" in beat else g["end_f"]
        elif kind == "keys":  # opt-in (demo_rooftop): keyframes baked by a project script (rooftop gait on several roof heights,
            # a landing roll, a throw, a sword draw), installed as-is; its events and checks come with it
            fi = F[beat["who"]]
            ks = beat["keys"]
            fi.keys = [k_ for k_ in fi.keys if k_["f"] < ks[0][0]]
            for fr_, p_ in ks:
                fi.key(fr_, p_, beat.get("ease", "linear"), x=p_["x"], z=p_["z"], yaw=p_["yaw"])
            events += [dict(e) for e in beat.get("events", [])]
            rows += [tuple(r) for r in beat.get("checks", [])]
            f = f + beat["advance"] * FPS if "advance" in beat else ks[-1][0]
        elif kind == "pause":
            f += beat.get("dur", 0.5) * FPS
            for fi in F.values():
                fi.key(f, fi.keys[-1]["pose"] if fi.keys[-1]["name"] == "fallen" else "guard")
        elif kind == "event":  # a lighting / scene event anchored to a beat, e.g. lightning on the last hit
            at = next(e["f"] for e in events if e["id"] == beat["at"]) + beat.get("offset", 0)
            ev = dict(beat["event"])
            ev["f"] = round(at, 1)
            events.append(ev)
    end = f + spec.get("tail", 1.0) * FPS
    for fi in F.values():
        last = fi.keys[-1]
        fi.key(end, last["pose"], "hold")

    # ---- checks ---------------------------------------------------------------------------------------------------
    figs = {fid: {"height": fi.spec.get("height", 1.75), "color": fi.spec["color"], "weapon": fi.spec.get("weapon", True),
                  "head_color": fi.spec.get("head_color"), "keys": fi.keys} for fid, fi in F.items()}
    for x in spec.get("extras", {}).items():
        eid, e = x
        p = dict(POSES[e.get("pose", "idle")])
        p.update(x=e["at"][0], z=e["at"][1], yaw=e.get("yaw", 0))
        figs[eid] = {"height": e.get("height", 1.7), "color": e["color"], "weapon": False,
                     "keys": [{"f": 0, "pose": p, "ease": "hold"}, {"f": end, "pose": p, "ease": "hold"}]}
    for fid, fi in F.items():
        hits = set()
        for k in fi.keys:
            x, z = k["pose"]["x"], k["pose"]["z"]
            for oid, o in furniture:
                if "hinge" in o:
                    continue
                (sx, sy, sz), (ox, oy, oz) = o["size"], o["pos"]
                if spec.get("airborne_ok") and k["pose"].get("lift", 0.0) >= oy + sy:  # opt-in (demo_brawl): the whole body is
                    continue  # above this piece (lift = lowest body corner): sliding over a table, thrown over it
                if oy < 0.5 and abs(x - ox) < sx / 2 + 0.18 and abs(z - oz) < sz / 2 + 0.18:
                    hits.add(f"{oid}@f{k['f']:.0f}")
        rows.append(("✗" if hits else "✓", f"{fid} clear of furniture" if not hits else f"{fid} stands inside {', '.join(sorted(hits)[:4])} → move the fight centre or add a walk beat"))
    for e in events:
        if e.get("kind") != "contact" or e.get("outcome") == "prop":
            continue
        A, D = figs[e["attacker"]], figs[e["defender"]]
        pa = figure.pose_at(A["keys"], e["f"])
        pd = figure.pose_at(D["keys"], e["f"])
        _, ptsA = figure.pose_world(pa, True, A["height"])
        _, ptsD = figure.pose_world(pd, D["weapon"], D["height"])
        tip = ptsA["foot_L"] if e["attack"] == "kick_front" else ptsA["tip"]
        tgt = ptsD[e["target"]]
        dist = math.dist(tip, tgt)
        e["tip"], e["target_pt"] = [round(v, 3) for v in tip], [round(v, 3) for v in tgt]
        if e["outcome"] in ("hit", "down", "blocked"):
            ok = dist < 0.6
            rows.append(("✓" if ok else "⚠", f"{e['id']} {e['attack']}→{e['defense']}: tip {dist:.2f} m from {e['defender']}'s {e['target']} ({'reads as contact' if ok else 'too far: the hit will not sell; shorten spacing'})"))
        else:
            ok = dist > 0.3
            rows.append(("✓" if ok else "✗", f"{e['id']} {e['attack']}→{e['defense']}: tip {dist:.2f} m from {e['defender']}'s {e['target']} ({'clean miss' if ok else 'blade passes through the body: more retreat or a deeper duck'})"))
    return {"figures": figs, "events": events, "end": end, "axis": list(spec.get("axis") or list(spec["fighters"])[:2])}, rows
