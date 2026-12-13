"""Write scenes/inn/scene.json: the wuxia inn hall (geometry, materials, lights, anchors, cast, events).

Conventions (same as the CozyClay test, so numbers carry over): metres, +Y up, the door on +Z,
a box's `pos` is its base pivot (x/z footprint centre, y bottom). Story time is in frames at `fps`.
Usage: python3 scenes/inn/make_scene.py
"""
import json
import sys
from pathlib import Path

VARIANT = sys.argv[1] if len(sys.argv) > 1 else "night"   # night (candles go out on a schedule) | fight (open floor)
OUT = Path(__file__).with_name("scene.json" if VARIANT == "night" else f"scene_{VARIANT}.json")
WOOD, DARK_WOOD, WALL, STONE = "#6b4a30", "#4a3020", "#d9d2c4", "#6b6258"
objects = []


def box(id, size, pos, color, **extra):
    objects.append({"id": id, "kind": "box", "size": list(size), "pos": list(pos), "color": color, **extra})


def cyl(id, d, h, pos, color, **extra):
    objects.append({"id": id, "kind": "cylinder", "size": [d, h, d], "pos": list(pos), "color": color, **extra})


def sphere(id, size, pos, color, **extra):
    objects.append({"id": id, "kind": "sphere", "size": list(size), "pos": list(pos), "color": color, **extra})


# --- shell -------------------------------------------------------------------------------------------
box("Floor", (12, 0.05, 9), (0, -0.05, 0), STONE)
box("BackWall", (12.4, 8, 0.2), (0, 0, -4.6), WALL)
box("RightWall", (0.2, 8, 9), (6.1, 0, 0), WALL)
box("FrontWallL", (4.8, 8, 0.2), (-3.6, 0, 4.6), DARK_WOOD)
box("FrontWallR", (4.8, 8, 0.2), (3.6, 0, 4.6), DARK_WOOD)
box("Lintel", (2.4, 5, 0.2), (0, 3, 4.6), DARK_WOOD)
box("Ceiling", (12.4, 0.2, 9.4), (0, 8, 0), "#3a2a20")

# left wall with three real window openings (z = -2.5, 0, 2.5; 1.6 m wide; sill 1.2 m, head 2.6 m)
WIN_Z, WIN_W, SILL, HEAD, WX = [-2.5, 0.0, 2.5], 1.6, 1.2, 2.6, -6.1
box("LeftWallLow", (0.2, SILL, 9), (WX, 0, 0), WALL)
box("LeftWallHigh", (0.2, 8 - HEAD, 9), (WX, HEAD, 0), WALL)
edges = [-4.5] + [e for z in WIN_Z for e in (z - WIN_W / 2, z + WIN_W / 2)] + [4.5]
for i in range(0, len(edges), 2):
    z0, z1 = edges[i], edges[i + 1]
    box(f"LeftWallPier{i // 2 + 1}", (0.2, HEAD - SILL, z1 - z0), (WX, SILL, (z0 + z1) / 2), WALL)
# window lattice (窗格): thin bars that cast the pattern when light comes through
for w, z in enumerate(WIN_Z, 1):
    for k in range(1, 6):  # vertical bars
        box(f"Win{w}_V{k}", (0.04, HEAD - SILL, 0.03), (WX, SILL, z - WIN_W / 2 + k * WIN_W / 6), DARK_WOOD, tags=["lattice"])
    for k in range(1, 4):  # horizontal bars
        box(f"Win{w}_H{k}", (0.04, 0.03, WIN_W), (WX, SILL + k * (HEAD - SILL) / 4, z), DARK_WOOD, tags=["lattice"])

# doors: two leaves hinged on their outer edges, swing inward (events door_open)
box("DoorL", (1.2, 2.95, 0.08), (-0.6, 0.0, 4.5), DARK_WOOD, hinge={"pivot": [-1.2, 0, 4.5], "channel": "doorL"})
box("DoorR", (1.2, 2.95, 0.08), (0.6, 0.0, 4.5), DARK_WOOD, hinge={"pivot": [1.2, 0, 4.5], "channel": "doorR"})

# --- gallery, stairs, counter, kitchen -----------------------------------------------------------------
box("GalleryBack", (12, 0.2, 1.5), (0, 3.8, -3.75), WOOD)
box("GalleryLeft", (1.5, 0.2, 2.5), (-5.25, 3.8, -1.75), WOOD)
box("GalleryRight", (1.5, 0.2, 6.0), (5.25, 3.8, 0.0), WOOD)
box("RailBack", (9.0, 1.0, 0.06), (0, 4.0, -3.0), WOOD)
box("RailRight", (0.06, 1.0, 6.0), (4.5, 4.0, 0.0), WOOD)
box("RailLeft", (0.06, 1.0, 1.0), (-4.5, 4.0, -2.5), WOOD)
for i, (x, z) in enumerate([(-4.5, -3.0), (4.5, -3.0), (4.5, 3.0), (-4.5, -0.5)], 1):
    cyl(f"Pillar{i}", 0.35, 3.8, (x, 0, z), WOOD)
for i in range(16):
    box(f"Step{i + 1:02d}", (1.5, 0.25, 0.3), (-5.25, i * 0.25, 3.65 - i * 0.27), WOOD)
box("Counter", (3.6, 1.1, 0.7), (3.4, 0, -1.9), "#5c3b26")
box("WineRack", (3.0, 2.2, 0.4), (3.4, 0, -4.25), DARK_WOOD)
for i in range(4):
    cyl(f"WineJar{i + 1}", 0.35, 0.45, (2.3 + i * 0.7, 2.2, -4.25), "#3b2f2a")
box("KitchenCurtain", (1.6, 2.4, 0.03), (-0.5, 0, -4.48), "#6e2a20")

# --- tables, benches, candles ----------------------------------------------------------------------------
TABLES = ([(-2.8, -1.4), (0.0, -1.4), (-2.8, 1.4), (0.0, 1.4), (2.6, 1.0), (2.6, 3.0)] if VARIANT == "night" else
          # fight: tables pushed to the walls, an open floor in the middle, Table6 near the centre (it gets kicked)
          [(-3.4, -2.0), (-3.4, 1.4), (3.2, 1.2), (3.2, 3.1), (-0.8, -2.7), (1.3, -0.9)])
groups = {}
for i, (x, z) in enumerate(TABLES, 1):
    box(f"Table{i}", (1.0, 0.8, 1.0), (x, 0, z), WOOD)
    box(f"Bench{i}a", (1.0, 0.45, 0.28), (x, 0, z - 0.75), WOOD)
    box(f"Bench{i}b", (1.0, 0.45, 0.28), (x, 0, z + 0.75), WOOD)
    cyl(f"Candle{i}", 0.05, 0.15, (x, 0.8, z), "#f3ead8", glow={"color": "#ffb35c", "strength": 6, "channel": f"candle{i}"})
    groups[f"TableSet{i}"] = [f"Table{i}", f"Bench{i}a", f"Bench{i}b", f"Candle{i}"]

# lantern bodies (paper spheres that glow with their light)
for i, (x, z) in enumerate([(-1.5, -0.5), (1.5, -0.5), (-1.5, 2.0), (1.5, 2.0)], 1):
    sphere(f"HallLanternBody{i}", (0.45, 0.6, 0.45), (x, 4.7, z), "#f0a060", glow={"color": "#ff9a48", "strength": 3, "channel": "lanterns"})
    box(f"HallLanternCord{i}", (0.02, 2.7, 0.02), (x, 5.3, z), "#222222")
for side, x in (("L", -1.7), ("R", 1.7)):
    sphere(f"DoorLanternBody{side}", (0.45, 0.6, 0.45), (x, 2.9, 5.1), "#c03020", glow={"color": "#ff3020", "strength": 3, "channel": "lanterns"})

# --- lights (no 16-light cap here; every light casts shadows) -------------------------------------------
lights = []


def point(id, pos, color, watts, radius=0.05, channel=None, flicker=0.0):
    lights.append({"id": id, "type": "point", "pos": list(pos), "color": color, "watts": watts, "radius": radius,
                   "channel": channel, "flicker": flicker})


for i, (x, z) in enumerate(TABLES, 1):
    point(f"CandleLight{i}", (x, 1.02, z), "#ffb35c", 30, 0.02, f"candle{i}", 0.25)
for i, (x, z) in enumerate([(-1.5, -0.5), (1.5, -0.5), (-1.5, 2.0), (1.5, 2.0)], 1):
    point(f"HallLantern{i}", (x, 4.95, z), "#ff9a48", 260, 0.25, "lanterns", 0.05)
for i, (x, z) in enumerate([(-3.0, -3.2), (3.0, -3.2), (-5.2, -2.0), (5.2, 0.0)], 1):
    point(f"GalleryLantern{i}", (x, 5.6, z), "#ff9a48", 90, 0.2, "lanterns", 0.05)
point("CounterOilLamp", (2.6, 1.35, -1.9), "#ffcc66", 20, 0.03, None, 0.12)
point("KitchenFire", (-0.5, 0.6, -4.2), "#ff5a1f", 25, 0.3, None, 0.5)
point("DoorRedLanternL", (-1.7, 3.2, 5.1), "#ff3020", 40, 0.2, "lanterns", 0.08)
point("DoorRedLanternR", (1.7, 3.2, 5.1), "#ff3020", 40, 0.2, "lanterns", 0.08)
# overhead soft key over the hall floor (cinematographers light the action area; keeps figures readable for V2V)
lights.append({"id": "HallKey", "type": "area", "pos": [0.0, 7.6, 0.3], "size": [7.0, 5.5], "color": "#d8c8b0", "watts": 600,
               "channel": None, "shadow": True})
# sun-type lights: `dir` is the direction the light travels (from outside the left windows, downward)
lights.append({"id": "Moonlight", "type": "sun", "dir": [1.0, -0.75, -0.25], "color": "#9db6e6", "strength": 1.0, "channel": None})
lights.append({"id": "Lightning", "type": "sun", "dir": [1.0, -0.7, 0.2], "color": "#dfe8ff", "strength": 12, "channel": "flash"})

# --- cast (capsule stand-ins for now), anchors ------------------------------------------------------------
cast = [
    {"id": "hero", "pos": [0.2, 0, 3.2], "yaw": 180, "height": 1.75, "color": "#8a9bb0"},
    {"id": "swordsman", "pos": [5.2, 4.0, -1.0], "yaw": -90, "height": 1.8, "color": "#7a5a5a"},
]
anchors = {"door": [0, 0, 4.4], "counter": [3.4, 0, -1.4], "stair_top": [-5.25, 4.0, -0.6], "kitchen": [-0.5, 0, -4.2]}

# --- events (story time, frames @ 24 fps) -----------------------------------------------------------------
events = [{"id": "door_open", "f": 24, "dur": 24, "sets": {"doorL": [0, 80], "doorR": [0, -80]}}]
for i in (range(1, 7) if VARIANT == "night" else []):
    events.append({"id": f"candle{i}_out", "f": 96 + (i - 1) * 10, "dur": 3, "sets": {f"candle{i}": [1, 0]},
                   "subject": f"Candle{i}"})
if VARIANT == "night":
    events.append({"id": "lightning", "f": 172, "dur": 14, "pulses": [[0, 1], [2, 0.1], [6, 1], [14, 0]], "channel": "flash",
               "subject": "Win1_V3"})

channels = {"doorL": 0, "doorR": 0, "flash": 0, "lanterns": 1, **{f"candle{i}": 1 for i in range(1, 7)}}

scene = {"schema": "wuxia-proxy.scene.v0", "name": "客栈大堂·雨夜", "fps": 24, "frames": 240, "units": "m, +Y up, door on +Z",
         "world": {"color": "#0b1426", "strength": 0.06}, "exposure": 0.6, "interior": [[-6.0, 0.0, -4.5], [6.0, 7.9, 4.5]],
         "objects": objects, "groups": groups, "lights": lights, "cast": cast, "anchors": anchors,
         "channels": channels, "events": events}
OUT.write_text(json.dumps(scene, ensure_ascii=False, indent=1))
print(f"wrote {OUT}: {len(objects)} objects, {len(lights)} lights, {len(events)} events")
