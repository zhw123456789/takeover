"""City grid generator for vehicle scenes: any set of avenues (along Z) and cross streets (along X).
Every block is filled with buildings (lit window strips on street faces), every road gets lamps, avenues get lane
markings and parked cars. Deterministic. python3 scenes/city/make_scene.py [config.json] -> scenes/city/scene.json"""
import json
import random
import sys
from pathlib import Path

CFG = {"avenues": [0.0, -100.0], "cross": [60.0, 130.0, 200.0, 270.0], "x": [-190.0, 110.0], "z": [-60.0, 330.0],
       "road_w": 14.0, "walk": 3.5, "seed": 11}
if len(sys.argv) > 1:
    CFG.update(json.loads(Path(sys.argv[1]).read_text()))
OUT = Path(__file__).with_name("scene.json")
rnd = random.Random(CFG["seed"])
RW, WK = CFG["road_w"], CFG["walk"]
AV, CR = sorted(CFG["avenues"]), sorted(CFG["cross"])
X0, X1 = CFG["x"]
Z0, Z1 = CFG["z"]
objects, lights = [], []
WIN = ["#ffd49a", "#ffe7c2", "#a9c8ff", "#ffcf7a"]


def box(id, size, pos, color, **extra):
    objects.append({"id": id, "kind": "box", "size": [round(v, 3) for v in size], "pos": [round(v, 3) for v in pos], "color": color, **extra})


def lamp(n, x, z, hx, hz):
    box(f"LampPole{n}", (0.18, 7.5, 0.18), (x, 0, z), "#2a2a2a")
    box(f"LampHead{n}", (0.5, 0.15, 0.5), (hx, 7.3, hz), "#ffb060", glow={"color": "#ffb060", "strength": 30}, no_collide=True)
    lights.append({"id": f"Lamp{n}", "type": "point", "pos": [hx, 7.0, hz], "color": "#ffaa55", "watts": 2500, "radius": 0.3,
                   "channel": None, "flicker": 0.0, "shadow": n % 3 == 0})


def spans(a, b, cuts, half):
    out, s = [], a
    for c in sorted(cuts):
        if c - half > s:
            out.append((s, c - half))
        s = max(s, c + half)
    if b > s:
        out.append((s, b))
    return out


box("Floor", (X1 - X0 + 40, 0.05, Z1 - Z0 + 40), ((X0 + X1) / 2, -0.05, (Z0 + Z1) / 2), "#1d1f22", no_collide=True)
roads = {}
for i, x in enumerate(AV, 1):
    box(f"Avenue{i}", (RW, 0.02, Z1 - Z0), (x, 0, (Z0 + Z1) / 2), "#26292d", no_collide=True)
    roads[f"avenue{i}"] = {"x": [x - RW / 2, x + RW / 2], "z": [Z0, Z1]}
for i, z in enumerate(CR, 1):
    box(f"Cross{i}", (X1 - X0, 0.02, RW), ((X0 + X1) / 2, 0, z), "#26292d", no_collide=True)
    roads[f"cross{i}"] = {"x": [X0, X1], "z": [z - RW / 2, z + RW / 2]}
# markings on avenues: centre double line + lane dashes, broken at crossings
m = 0
for x in AV:
    for a, b in spans(Z0, Z1, CR, RW / 2):
        for dx in (-0.12, 0.12):
            m += 1
            box(f"Mark{m}", (0.1, 0.01, b - a), (x + dx, 0.02, (a + b) / 2), "#d8b440", no_collide=True)
        z = a + 2
        while z + 3 < b:
            for dx in (-3.5, 3.5):
                m += 1
                box(f"Mark{m}", (0.12, 0.01, 3.0), (x + dx, 0.02, z + 1.5), "#c8c8c8", no_collide=True)
            z += 9
for z in CR:
    for a, b in spans(X0, X1, AV, RW / 2):
        m += 1
        box(f"Mark{m}", (b - a, 0.01, 0.2), ((a + b) / 2, 0.02, z), "#d8b440", no_collide=True)
# blocks: rectangles between roads; buildings along the block edges, windows on the street faces
xs = spans(X0, X1, AV, RW / 2 + WK)
zs = spans(Z0, Z1, CR, RW / 2 + WK)
b = 0
for (xa, xb) in xs:
    for (za, zb) in zs:
        box(f"Walk{b}_blk", (xb - xa + 2 * WK, 0.15, zb - za + 2 * WK), ((xa + xb) / 2, 0, (za + zb) / 2), "#3a3c40", no_collide=True)
        depth = min(16.0, (xb - xa) / 2 - 1, (zb - za) / 2 - 1)
        if depth < 4:
            continue
        # walk the perimeter: four sides, buildings of random frontage
        for side in ("W", "E", "S", "N"):
            along = (za, zb) if side in ("W", "E") else (xa + depth, xb - depth)
            t = along[0]
            while t < along[1] - 3:
                w = min(rnd.uniform(10, 24), along[1] - t)
                h = rnd.choice([9, 12, 15, 18, 24, 30, 36])
                b += 1
                col = rnd.choice(["#4a4743", "#3f444b", "#55504a", "#3a3d42", "#5a5349"])
                if side in ("W", "E"):
                    x = xa + depth / 2 if side == "W" else xb - depth / 2
                    box(f"Bldg{b}", (depth, h, w - 0.6), (x, 0, t + w / 2), col)
                    fx = xa - 0.05 if side == "W" else xb + 0.05
                    for fl in range(1, int(h // 3)):
                        if rnd.random() < 0.55:
                            box(f"Bldg{b}_w{fl}", (0.08, 1.1, (w - 0.6) * rnd.uniform(0.3, 0.85)), (fx, fl * 3.0 + 0.4, t + w / 2), "#222222",
                                glow={"color": rnd.choice(WIN), "strength": rnd.uniform(2, 6)}, no_collide=True)
                else:
                    z = za + depth / 2 if side == "S" else zb - depth / 2
                    box(f"Bldg{b}", (w - 0.6, h, depth), (t + w / 2, 0, z), col)
                    fz = za - 0.05 if side == "S" else zb + 0.05
                    for fl in range(1, int(h // 3)):
                        if rnd.random() < 0.55:
                            box(f"Bldg{b}_w{fl}", ((w - 0.6) * rnd.uniform(0.3, 0.85), 1.1, 0.08), (t + w / 2, fl * 3.0 + 0.4, fz), "#222222",
                                glow={"color": rnd.choice(WIN), "strength": rnd.uniform(2, 6)}, no_collide=True)
                t += w
# lamps: along every road, staggered, skipping junction boxes; plus a lamp on each junction corner
n = 0
for x in AV:
    for s in (-1, 1):
        z = Z0 + (8 if s > 0 else 21)
        while z < Z1:
            if all(abs(z - c) > RW / 2 + 2 for c in CR):
                n += 1
                lamp(n, x + s * (RW / 2 + 0.6), z, x + s * (RW / 2 - 0.8), z)
            z += 26
for zc in CR:
    for s in (-1, 1):
        x = X0 + (10 if s > 0 else 25)
        while x < X1:
            if all(abs(x - a) > RW / 2 + 2 for a in AV):
                n += 1
                lamp(n, x, zc + s * (RW / 2 + 0.6), x, zc + s * (RW / 2 - 0.8))
            x += 30
    for a in AV:
        for sx in (-1, 1):
            for sz in (-1, 1):
                n += 1
                px, pz = a + sx * (RW / 2 + 1.0), zc + sz * (RW / 2 + 1.0)
                lamp(n, px, pz, px - sx * 0.9, pz - sz * 0.9)
# parked cars on avenue kerbs (roadside parallax), bollards at junction corners
p = 0
for x in AV:
    for s in (-1, 1):
        z = Z0 + 6
        while z < Z1 - 6:
            if all(abs(z - c) > RW / 2 + 9 for c in CR) and rnd.random() < 0.4:
                p += 1
                col = rnd.choice(["#5b2b2b", "#2b3d5b", "#6e6e6e", "#24352a", "#8a7d5c", "#151515"])
                box(f"Parked{p}", (1.8, 0.85, 4.4), (x + s * (RW / 2 - 1.15), 0.15, z), col)
                box(f"Parked{p}_cab", (1.6, 0.5, 2.2), (x + s * (RW / 2 - 1.15), 1.0, z - 0.2), col)
            z += rnd.uniform(6, 11)
lights.append({"id": "Moon", "type": "sun", "dir": [0.3, -0.8, 0.5], "color": "#8aa6dd", "strength": 0.35, "channel": None})
scene = {"schema": "wuxia-proxy.scene.v0", "name": "夜·城市街区（大）", "fps": 24, "frames": 240, "units": "m, +Y up, avenues along +Z",
         "world": {"color": "#0a1020", "strength": 0.25}, "exposure": 0.2, "objects": objects, "groups": {}, "lights": lights,
         "cast": {}, "anchors": {}, "channels": {}, "events": [], "roads": roads}
OUT.write_text(json.dumps(scene, ensure_ascii=False))
print(f"wrote {OUT.name}: {len(objects)} objects, {len(lights)} lights, {len(roads)} roads")
