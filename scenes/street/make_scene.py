"""Night city street grid for vehicle scenes: an avenue along +Z crossed by streets, kerbs, lane markings, lit
buildings, street lamps and parked cars (roadside parallax sells speed). Deterministic.
python3 scenes/street/make_scene.py -> scenes/street/scene.json"""
import json
import random
from pathlib import Path

OUT = Path(__file__).with_name("scene.json")
rnd = random.Random(7)
objects, lights = [], []
AVE_W, CROSS_W, WALK = 14.0, 14.0, 3.5
Z0, Z1 = -60.0, 190.0
CROSS = [60.0, 130.0]
X_EXT = 165.0


def box(id, size, pos, color, **extra):
    objects.append({"id": id, "kind": "box", "size": [round(v, 3) for v in size], "pos": [round(v, 3) for v in pos], "color": color, **extra})


box("Floor", (2 * X_EXT + 40, 0.05, Z1 - Z0 + 60), (0, -0.05, (Z0 + Z1) / 2), "#1d1f22", no_collide=True)
# roads (flat, drivable): avenue + cross streets
box("Avenue", (AVE_W, 0.02, Z1 - Z0), (0, 0, (Z0 + Z1) / 2), "#26292d", no_collide=True, road=True)
for i, z in enumerate(CROSS, 1):
    box(f"Cross{i}", (2 * X_EXT, 0.02, CROSS_W), (0, 0, z), "#26292d", no_collide=True, road=True)


def gaps_along(a, b, cuts, half):
    """Split [a, b] into pieces that avoid the intervals cut ± half."""
    pieces, s = [], a
    for c in sorted(cuts):
        if c - half > s:
            pieces.append((s, c - half))
        s = max(s, c + half)
    if b > s:
        pieces.append((s, b))
    return pieces


# sidewalks + kerbs along the avenue (both sides), broken at crossings
k = 0
for side in (-1, 1):
    for a, b in gaps_along(Z0, Z1, CROSS, CROSS_W / 2):
        k += 1
        box(f"Walk{k}", (WALK, 0.15, b - a), (side * (AVE_W / 2 + WALK / 2), 0, (a + b) / 2), "#3a3c40", no_collide=True)
for i, z in enumerate(CROSS, 1):
    for side in (-1, 1):
        for a, b in gaps_along(-X_EXT, X_EXT, [0.0], AVE_W / 2):
            k += 1
            box(f"Walk{k}", (b - a, 0.15, WALK), ((a + b) / 2, 0, z + side * (CROSS_W / 2 + WALK / 2)), "#3a3c40", no_collide=True)
# lane markings: centre double line (solid) + dashed lane lines
m = 0
for a, b in gaps_along(Z0, Z1, CROSS, CROSS_W / 2):
    for x in (-0.12, 0.12):
        m += 1
        box(f"Mark{m}", (0.1, 0.01, b - a), (x, 0.02, (a + b) / 2), "#d8b440", no_collide=True)
    z = a + 2
    while z + 3 < b:
        for x in (-3.5, 3.5):
            m += 1
            box(f"Mark{m}", (0.12, 0.01, 3.0), (x, 0.02, z + 1.5), "#c8c8c8", no_collide=True)
        z += 9
for zc in CROSS:  # stop lines
    for side in (-1, 1):
        m += 1
        box(f"Mark{m}", (AVE_W / 2, 0.01, 0.4), (side * AVE_W / 4 * -1, 0.02, zc - side * (CROSS_W / 2 + 0.5)), "#e0e0e0", no_collide=True)

# buildings: blocks between streets, set back behind the walks; lit window bands (glow) for night readability
WIN = ["#ffd49a", "#ffe7c2", "#a9c8ff", "#ffcf7a"]
b = 0
xs_in = AVE_W / 2 + WALK
zs_edges = gaps_along(Z0, Z1, CROSS, CROSS_W / 2 + WALK)
for side in (-1, 1):
    for za, zb in zs_edges:
        z = za
        while z < zb - 4:
            dz = min(rnd.uniform(10, 22), zb - z)
            h = rnd.choice([9, 12, 15, 18, 24, 30])
            depth = rnd.uniform(12, 20)
            b += 1
            x = side * (xs_in + depth / 2)
            col = rnd.choice(["#4a4743", "#3f444b", "#55504a", "#3a3d42"])
            box(f"Bldg{b}", (depth, h, dz - 0.6), (x, 0, z + dz / 2), col)
            for fl in range(1, int(h // 3)):
                if rnd.random() < 0.55:
                    box(f"Bldg{b}_win{fl}", (0.08, 1.1, (dz - 0.6) * rnd.uniform(0.3, 0.85)),
                        (side * (xs_in - 0.05), fl * 3.0 + 0.4, z + dz / 2 + rnd.uniform(-1.5, 1.5)), "#222",
                        glow={"color": rnd.choice(WIN), "strength": rnd.uniform(2, 6)}, no_collide=True)
            z += dz
# buildings along the cross streets
for i, zc in enumerate(CROSS, 1):
    for side in (-1, 1):
        for xa, xb in gaps_along(-X_EXT, X_EXT, [0.0], AVE_W / 2 + WALK + 20):
            x = xa
            while x < xb - 4:
                dx = min(rnd.uniform(10, 22), xb - x)
                h = rnd.choice([9, 12, 15, 18, 24])
                b += 1
                zf = zc + side * (CROSS_W / 2 + WALK)
                box(f"Bldg{b}", (dx - 0.6, h, 14), (x + dx / 2, 0, zf + side * 7), rnd.choice(["#4a4743", "#3f444b", "#55504a"]))
                for fl in range(1, int(h // 3)):
                    if rnd.random() < 0.5:
                        box(f"Bldg{b}_win{fl}", ((dx - 0.6) * rnd.uniform(0.3, 0.8), 1.1, 0.08), (x + dx / 2, fl * 3.0 + 0.4, zf - side * 0.05), "#222",
                            glow={"color": rnd.choice(WIN), "strength": rnd.uniform(2, 6)}, no_collide=True)
                x += dx

# street lamps (sodium) along the avenue, staggered; point light under each head
n = 0
for side in (-1, 1):
    z = Z0 + (10 if side > 0 else 22)
    while z < Z1:
        if all(abs(z - c) > CROSS_W / 2 + 2 for c in CROSS):
            n += 1
            x = side * (AVE_W / 2 + 0.6)
            box(f"LampPole{n}", (0.18, 7.5, 0.18), (x, 0, z), "#2a2a2a")
            box(f"LampArm{n}", (1.6, 0.12, 0.2), (x - side * 0.8, 7.4, z), "#2a2a2a")
            box(f"LampHead{n}", (0.6, 0.15, 0.35), (x - side * 1.4, 7.3, z), "#ffb060", glow={"color": "#ffb060", "strength": 30}, no_collide=True)
            lights.append({"id": f"Lamp{n}", "type": "point", "pos": [x - side * 1.4, 7.0, z], "color": "#ffaa55", "watts": 2500, "radius": 0.3,
                           "channel": None, "flicker": 0.0, "shadow": n % 2 == 0})
        z += 26
# lamps along the cross streets too (staggered, every 30 m)
for i, zc in enumerate(CROSS, 1):
    for sz in (-1, 1):
        x = -X_EXT + (12 if sz > 0 else 27)
        while x < X_EXT:
            if abs(x) > AVE_W / 2 + 8:
                n += 1
                z = zc + sz * (CROSS_W / 2 + 0.6)
                box(f"LampPole{n}", (0.18, 7.5, 0.18), (x, 0, z), "#2a2a2a")
                box(f"LampHead{n}", (0.35, 0.15, 0.6), (x, 7.3, z - sz * 1.4), "#ffb060", glow={"color": "#ffb060", "strength": 30}, no_collide=True)
                lights.append({"id": f"Lamp{n}", "type": "point", "pos": [x, 7.0, z - sz * 1.4], "color": "#ffaa55", "watts": 2500,
                               "radius": 0.3, "channel": None, "flicker": 0.0, "shadow": n % 2 == 0})
            x += 30
# intersections are lit too (it's where the action happens): a lamp on each corner
for i, zc in enumerate(CROSS, 1):
    for sx in (-1, 1):
        for sz in (-1, 1):
            n += 1
            x, z = sx * (AVE_W / 2 + 1.0), zc + sz * (CROSS_W / 2 + 1.0)
            box(f"LampPole{n}", (0.18, 7.5, 0.18), (x, 0, z), "#2a2a2a")
            box(f"LampHead{n}", (0.6, 0.15, 0.6), (x - sx * 0.9, 7.3, z - sz * 0.9), "#ffb060", glow={"color": "#ffb060", "strength": 30}, no_collide=True)
            lights.append({"id": f"Lamp{n}", "type": "point", "pos": [x - sx * 0.9, 7.0, z - sz * 0.9], "color": "#ffaa55", "watts": 2500,
                           "radius": 0.3, "channel": None, "flicker": 0.0, "shadow": True})
# parked cars along the kerbs (static, foreground parallax); some gaps
p = 0
for side in (-1, 1):
    z = Z0 + 6
    while z < Z1 - 6:
        if all(abs(z - c) > CROSS_W / 2 + 8 for c in CROSS) and rnd.random() < 0.45:
            p += 1
            x = side * (AVE_W / 2 - 1.15)
            col = rnd.choice(["#5b2b2b", "#2b3d5b", "#6e6e6e", "#24352a", "#8a7d5c", "#151515"])
            box(f"Parked{p}", (1.8, 0.85, 4.4), (x, 0.15, z), col)
            box(f"Parked{p}_cab", (1.6, 0.5, 2.2), (x, 1.0, z - 0.2), col)
        z += rnd.uniform(6, 11)
# hydrants / bollards near the corners: low foreground objects for low tracking shots
for i, zc in enumerate(CROSS, 1):
    for sx in (-1, 1):
        for sz in (-1, 1):
            box(f"Bollard{i}_{sx}_{sz}", (0.25, 0.9, 0.25), (sx * (AVE_W / 2 + 0.5), 0.15, zc + sz * (CROSS_W / 2 + 0.6)), "#b8a030")

lights.append({"id": "Moon", "type": "sun", "dir": [0.3, -0.8, 0.5], "color": "#8aa6dd", "strength": 0.35, "channel": None})
scene = {"schema": "wuxia-proxy.scene.v0", "name": "夜·城市街区", "fps": 24, "frames": 240, "units": "m, +Y up, avenue along +Z",
         "world": {"color": "#0a1020", "strength": 0.25}, "exposure": 0.2, "objects": objects, "groups": {}, "lights": lights,
         "cast": {}, "anchors": {}, "channels": {}, "events": [],
         "roads": {"avenue": {"x": [-AVE_W / 2, AVE_W / 2], "z": [Z0, Z1]},
                   **{f"cross{i}": {"x": [-X_EXT, X_EXT], "z": [z - CROSS_W / 2, z + CROSS_W / 2]} for i, z in enumerate(CROSS, 1)}}}
OUT.write_text(json.dumps(scene, ensure_ascii=False, indent=1))
print(f"wrote {OUT}: {len(objects)} objects, {len(lights)} lights")
