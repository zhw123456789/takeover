"""table_talk: people seated round one table talk (speaker gestures, listeners turn their heads to whoever speaks), then
one of them kicks the table over and everyone springs up, draws and levels a blade at someone: a seated dialogue that
breaks into a standoff (demo_table: six people, cuts by speaker, zero seat swaps).

spec:
  table   {top, parts[], lights[], centre [x, z], half, height, candle_channel}   objects already in the scene; the skill
          hinges the top (parts / lights `attach` to it) so the kick flips it 180° onto its top on the far side
  lantern {body, parts[], lights[], pivot [x, y, z], axis [x, y, z]}  optional: a lantern over the table that the kick sets swinging
  seats   {id: {n, name, at [x, z], color, head_color?, height?, stool?}}  everyone faces the table centre
  lines   [{who, to, at (s), dur (s), gesture: talk|point|slam|lean_in|lean_back, react: {id: pose}, ignore: [id]}]   no overlaps
  kick    {who, at (s), chamber_s, flip_s, flare?}  the kicker's table flips away from him
  rise    {id: {delay_s, to [x, z], aim: id, leap: bool}}   after the kick: stand, draw, level the blade at `aim`
  hold_s  how long the standoff holds before the story ends
The pelvis of every seated figure is keyed at its seat on every key until the kick: talking never moves anyone.
"""
import math

from core import figure
from core.figure import POSES

VERSION = "0.1"
FPS = 24
GESTURE = {"talk": "sit_talk", "point": "sit_point", "slam": "sit_slam", "lean_in": "sit_lean_in", "lean_back": "sit_lean_back"}


def yaw_to(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))


def wrap(a):
    return (a + 180) % 360 - 180


def tip_axis(d):
    """Hinge axis that tips an object's top toward horizontal direction d (x, z) for a positive angle."""
    ang = math.atan2(d[0], d[1])
    return [round(math.cos(ang), 6), 0.0, round(-math.sin(ang), 6)]


def compile(spec, scene):
    rows, events = [], []
    objects = {o["id"]: o for o in scene["objects"]}
    lights = {L["id"]: L for L in scene["lights"]}
    seats = spec["seats"]
    tb = spec["table"]
    cx, cz = tb["centre"]
    ids = list(seats)

    # ---- per person: a timeline of (frame, body pose, look target or None, root override) -----------------------------
    TL = {i: [] for i in ids}
    base_yaw = {i: yaw_to(seats[i]["at"], (cx, cz)) for i in ids}

    def mark(who, f, body, look, root=None, ease="smooth"):
        TL[who].append({"f": round(f, 2), "body": body, "look": look, "root": root, "ease": ease})

    for i in ids:
        mark(i, 0, "sit", None)
    for k, L in enumerate(spec.get("lines", [])):
        s, a = L["who"], L["to"]
        f0, f1 = L["at"] * FPS, (L["at"] + L["dur"]) * FPS
        g = GESTURE[L.get("gesture", "talk")]
        mark(s, f0, "sit", a)
        mark(s, f0 + 6, g, a)
        mark(s, f1 - 6, g, a)
        mark(s, f1, "sit", a)
        for j, o in enumerate(x for x in ids if x != s):
            if o in L.get("ignore", ()):  # this one does not look up (keeps staring where he was looking)
                continue
            d = 2 + (j * 5 + k * 3) % 7  # listeners catch on a few frames apart
            pose = L.get("react", {}).get(o)
            mark(o, f0 + d, "sit", s)
            mark(o, f0 + d + 7, pose or "sit", s)
            if pose:
                mark(o, f1, "sit", s)
        events.append({"id": f"line{k + 1}", "f": round(f0, 1), "dur": round(f1 - f0, 1), "kind": "line", "who": s, "to": a,
                       "gesture": L.get("gesture", "talk"), "subject": s})
        if L.get("gesture") == "slam" and tb.get("candle_channel"):  # the palm hits the table: the candle flame jumps
            fs = f0 + 6
            events.append({"id": f"slam{k + 1}", "f": round(fs, 1), "kind": "bang", "who": s, "subject": tb["top"]})
            events.append({"id": f"slam{k + 1}_flare", "f": round(fs, 1), "dur": 2, "sets": {tb["candle_channel"]: [1, 1.9]}})
            events.append({"id": f"slam{k + 1}_settle", "f": round(fs + 2, 1), "dur": 8, "sets": {tb["candle_channel"]: [1.9, 1]}})

    # ---- the kick ---------------------------------------------------------------------------------------------------
    K = spec["kick"]
    kw = K["who"]
    T = K["at"] * FPS
    tc = T - K.get("chamber_s", 0.4) * FPS
    talk_end = min(tc, min((e["f"] for e in TL[kw] if e["f"] >= tc), default=tc))
    for i in ids:  # everybody holds what they were doing until the chamber
        last = max((e for e in TL[i] if e["f"] <= tc), key=lambda e: e["f"])
        mark(i, tc, last["body"], last["look"])
    victim = K.get("look", ids[0])
    mark(kw, tc + 6, "sit_chamber", None)
    mark(kw, T - 1, "sit_chamber", None, ease="hold")
    mark(kw, T, "sit_kick", None, ease="fast")
    mark(kw, T + 3, "sit_kick", None, ease="hold")
    events.append({"id": "kick_chamber", "f": round(tc, 1), "kind": "windup", "actor": kw, "subject": kw})
    sx, sz = seats[kw]["at"]
    away = (cx - sx, cz - sz)
    n = math.hypot(*away) or 1.0
    away = (away[0] / n, away[1] / n)
    half, H = tb["half"], tb["height"]
    pivot = [round(cx + away[0] * half, 4), 0.0, round(cz + away[1] * half, 4)]
    flip = K.get("flip_s", 0.6) * FPS
    top = objects[tb["top"]]
    top["hinge"] = {"pivot": pivot, "axis": tip_axis(away), "channel": "table_tip"}
    scene["channels"]["table_tip"] = 0.0
    scene["channels"]["table_drop"] = 0.0
    for oid in [tb["top"]] + tb.get("parts", []):
        if oid != tb["top"]:
            objects[oid]["attach"] = tb["top"]
        objects[oid]["slide"] = {"channel": "table_drop", "vec": [0.0, H, 0.0]}  # past 90° the table falls onto its top
    for lid in tb.get("lights", []):
        lights[lid]["attach"] = tb["top"]
    events.append({"id": "table_kick", "f": round(T, 1), "dur": round(flip, 1), "sets": {"table_tip": [0, 180]}, "kind": "contact",
                   "actor": kw, "attacker": kw, "defender": victim, "subject": tb["top"], "outcome": "prop"})
    events.append({"id": "table_drop", "f": round(T + flip * 0.38, 1), "dur": round(flip * 0.5, 1), "sets": {"table_drop": [0, 1]}})
    events.append({"id": "table_lands", "f": round(T + flip, 1), "kind": "bang", "subject": tb["top"]})
    if tb.get("candle_channel"):
        events.append({"id": "candle_out", "f": round(T + 4, 1), "dur": 3, "sets": {tb["candle_channel"]: [1, 0]}, "kind": "light_out",
                       "subject": tb.get("candle_obj", tb["top"]), "cause": "table_kick"})
    lan = spec.get("lantern")
    if lan:
        body = objects[lan["body"]]
        body["hinge"] = {"pivot": lan["pivot"], "axis": lan.get("axis", [1, 0, 0]), "channel": "lantern_swing"}
        scene["channels"]["lantern_swing"] = 0.0
        for oid in lan.get("parts", []):
            objects[oid]["attach"] = lan["body"]
        for lid in lan.get("lights", []):
            lights[lid]["attach"] = lan["body"]
        amp, f, prev, half_p = lan.get("amp_deg", 7.0), T + 5, 0.0, lan.get("half_period_s", 1.15) * FPS
        for k in range(lan.get("swings", 7)):
            to = amp * (0.62 ** k) * (1 if k % 2 == 0 else -1)
            dur = half_p * (0.5 if k == 0 else 1.0)
            events.append({"id": f"lantern_swing{k + 1}", "f": round(f, 1), "dur": round(dur, 1), "sets": {"lantern_swing": [round(prev, 3), round(to, 3)]}})
            f, prev = f + dur, to
        events.append({"id": "lantern_settle", "f": round(f, 1), "dur": round(half_p, 1), "sets": {"lantern_swing": [round(prev, 3), 0.0]}})

    # ---- everyone springs up, draws and levels a blade ----------------------------------------------------------------
    R = spec["rise"]
    stand_end = T
    finals = {i: tuple(R[i]["to"]) for i in ids}
    for i in ids:
        r = R[i]
        t0 = T + r.get("delay_s", 0.1) * FPS
        sx_, sz_ = seats[i]["at"]
        tx, tz = r["to"]
        face = yaw_to((tx, tz), finals[r["aim"]])
        mx, mz = sx_ + (tx - sx_) * 0.55, sz_ + (tz - sz_) * 0.55
        mid_yaw = base_yaw[i] + wrap(face - base_yaw[i]) * 0.5
        if i != kw:
            last = max((e for e in TL[i] if e["f"] <= t0), key=lambda e: e["f"])
            mark(i, t0, last["body"], last["look"])
        mark(i, t0 + (5 if r.get("leap") else 7), "dodge_back" if r.get("leap") else "rise_draw", None,
             root={"x": mx, "z": mz, "yaw": mid_yaw}, ease="fast")
        mark(i, t0 + 15, "standoff", None, root={"x": tx, "z": tz, "yaw": face})
        stand_end = max(stand_end, t0 + 15)
        events.append({"id": f"rise_{i}", "f": round(t0, 1), "dur": 15, "kind": "rise", "who": i, "subject": i})
        st = seats[i].get("stool")
        if st and st in objects:  # the stool goes over backwards as its owner springs up
            b = (sx_ - cx, sz_ - cz)
            bn = math.hypot(*b) or 1.0
            b = (b[0] / bn, b[1] / bn)
            so = objects[st]
            hw = so["size"][0] / 2
            ch = f"stool_{i}"
            so["hinge"] = {"pivot": [round(so["pos"][0] + b[0] * hw, 4), 0.0, round(so["pos"][2] + b[1] * hw, 4)], "axis": tip_axis(b), "channel": ch}
            scene["channels"][ch] = 0.0
            events.append({"id": f"stool_{i}_over", "f": round(t0 + 4, 1), "dur": 9, "sets": {ch: [0, r.get("stool_deg", 88)]}})
    events.append({"id": "all_drawn", "f": round(stand_end, 1), "kind": "hold", "subject": ids[0]})
    lock = stand_end + spec.get("lock_s", 0.5) * FPS
    events.append({"id": "standoff_lock", "f": round(lock, 1), "kind": "hold", "subject": ids[0]})
    end = stand_end + spec.get("hold_s", 3.0) * FPS
    for j, i in enumerate(ids):  # the standoff breathes: a slow weight shift, never a step
        f = stand_end + 10 + j * 3
        k = 0
        while f < end - 4:
            p = dict(POSES["standoff"])
            p["spine_bend"] = p.get("spine_bend", 0) + (3 if k % 2 == 0 else -1)
            p["neck_bend"] = 3 if k % 2 == 0 else -2
            mark(i, f, p, None, root={"x": finals[i][0], "z": finals[i][1], "yaw": yaw_to(finals[i], finals[R[i]["aim"]])})
            f += 26 + (j % 3) * 4
            k += 1
        mark(i, end, "standoff", None, root={"x": finals[i][0], "z": finals[i][1], "yaw": yaw_to(finals[i], finals[R[i]["aim"]])}, ease="hold")

    # ---- keys ---------------------------------------------------------------------------------------------------------
    figs = {}
    for i in ids:
        S = seats[i]
        x, z, yaw = S["at"][0], S["at"][1], base_yaw[i]
        keys = []
        for e in sorted(TL[i], key=lambda e: e["f"]):
            if e["root"]:
                x, z, yaw = e["root"]["x"], e["root"]["z"], e["root"]["yaw"]
            p = dict(POSES[e["body"]]) if isinstance(e["body"], str) else dict(e["body"])
            if e["look"] and e["look"] in seats:
                a = max(-75.0, min(75.0, wrap(yaw_to(S["at"], seats[e["look"]]["at"]) - yaw)))
                p["spine_twist"] = p.get("spine_twist", 0.0) + 0.35 * a
                p["neck_twist"] = p.get("neck_twist", 0.0) + 0.65 * a
            p.update(x=round(x, 4), z=round(z, 4), yaw=round(yaw, 3))
            f = e["f"]
            if keys and keys[-1]["f"] >= f:
                if abs(keys[-1]["f"] - f) < 1e-6:
                    keys.pop()  # same frame: the later mark wins
                else:
                    f = keys[-1]["f"] + 0.5
            keys.append({"f": round(f, 2), "pose": p, "ease": e["ease"], "name": e["body"] if isinstance(e["body"], str) else "custom"})
        figs[i] = {"height": S.get("height", 1.75), "color": S["color"], "head_color": S.get("head_color"), "weapon": True, "keys": keys,
                   "seat": {"n": S["n"], "name": S["name"], "at": S["at"], "yaw": round(base_yaw[i], 3)}}

    # ---- checks -------------------------------------------------------------------------------------------------------
    dmax, who_max = 0.0, None
    for i in ids:
        for f in range(0, int(talk_end) + 1):
            p = figure.pose_at(figs[i]["keys"], f)
            d = math.hypot(p["x"] - seats[i]["at"][0], p["z"] - seats[i]["at"][1])
            if d > dmax:
                dmax, who_max = d, i
    rows.append(("✓" if dmax < 1e-9 else "✗", f"seats: max pelvis drift during the talk (f0–f{talk_end:.0f}) {dmax:.4f} m" + (f" ({who_max})" if who_max else "")))
    _, pts = figure.pose_world({**POSES["sit"], "x": 0, "z": 0, "yaw": 0})
    world, _ = figure.pose_world({**POSES["sit"], "x": 0, "z": 0, "yaw": 0})
    thigh_low = min(world[n][1][1] - figure.SEG[n][2][2] / 2 for n in ("thigh_L", "thigh_R"))  # box centre minus half its depth (lies level)
    st_h = max((objects[S["stool"]]["size"][1] for S in seats.values() if S.get("stool") in objects), default=None)
    if st_h:
        rows.append(("✓" if -0.02 <= thigh_low - st_h <= 0.03 else "⚠", f"stools {st_h:.2f} m high, seated thighs' underside {thigh_low:.3f} m: they sit on them"))
    gaps = [math.dist(finals[a], finals[b]) for a in ids for b in ids if a < b]
    rows.append(("✓" if min(gaps) >= 0.75 else "⚠", f"standoff: closest pair of standing spots {min(gaps):.2f} m apart (≥ 0.75)"))
    lo_x, hi_x = sorted((cx - half, cx + half))
    land = [(cx + away[0] * (half + d), cz + away[1] * (half + d)) for d in (0.0, half * 2)]
    zx = sorted(v[0] for v in land)
    zz = sorted(v[1] for v in land)
    box = (min(zx[0], lo_x) if abs(away[0]) < 0.5 else zx[0], max(zx[1], hi_x) if abs(away[0]) < 0.5 else zx[1],
           zz[0] if abs(away[1]) >= 0.5 else cz - half, zz[1] if abs(away[1]) >= 0.5 else cz + half)
    inside = [i for i in ids if box[0] - 0.15 < finals[i][0] < box[1] + 0.15 and box[2] - 0.15 < finals[i][1] < box[3] + 0.15]
    rows.append(("✓" if not inside else "✗", "standoff: nobody stands where the flipped table lands" + (f" ({inside})" if inside else "")))
    rows.append(("ℹ", f"{len(spec.get('lines', []))} lines, kick f{T:.0f} ({T / FPS:.2f} s) by {kw}, all blades out f{stand_end:.0f} ({stand_end / FPS:.2f} s)"))
    return {"figures": figs, "events": events, "end": end, "axis": spec.get("axis") or ids[:2]}, rows
