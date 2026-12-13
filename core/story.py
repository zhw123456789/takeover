"""Story time: the scene and its events, evaluated at any (fractional) story frame.

The story is simulated once and is the only source of truth; shots only look at it. Everything here is a pure
function of story time w, so a slow-motion shot that samples w = 96.25, 96.5, ... gets door angles, candle levels and
flicker that are slowed down with it.
"""
import json
import math
from pathlib import Path


def load_scene(path):
    scene = json.loads(Path(path).read_text())
    scene["_events"] = {e["id"]: e for e in scene["events"]}
    scene["_objects"] = {o["id"]: o for o in scene["objects"]}
    return scene


def smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def resolve_time(scene, ref):
    """'event:candle1_out', 'event:candle1_out+12', 'event:candle1_out-0.5s', or a number -> story frame (float)."""
    if isinstance(ref, (int, float)):
        return float(ref)
    try:
        return float(ref)
    except ValueError:
        pass
    if not ref.startswith("event:"):
        raise ValueError(f"time ref must be a frame number or event:<id>[±N|±Ns], got {ref!r}")
    body = ref[6:]
    offset = 0.0
    for sign in "+-":
        if sign in body:
            body, off = body.split(sign, 1)
            val = float(off[:-1]) * scene["fps"] if off.endswith("s") else float(off)
            offset = val if sign == "+" else -val
            break
    if body not in scene["_events"]:
        raise KeyError(f"unknown event {body!r}; events: {sorted(scene['_events'])}")
    return scene["_events"][body]["f"] + offset


def _noise(seed, t):
    """Deterministic flicker noise in [-1, 1] from story seconds (sum of incommensurate sines)."""
    s = seed * 12.9898
    return (math.sin(7.3 * t + s) * 0.5 + math.sin(13.7 * t + 2.1 * s) * 0.3 + math.sin(29.1 * t + 3.7 * s) * 0.2)


def channels_at(scene, w):
    """Channel values at story frame w: door angles (deg), candle / lantern / flash levels (0..1)."""
    ch = dict(scene["channels"])
    for e in scene["events"]:
        if "sets" in e:
            k = smooth((w - e["f"]) / max(e["dur"], 1e-6))
            for name, (a, b) in e["sets"].items():
                if w >= e["f"]:
                    ch[name] = a + (b - a) * k
        elif "pulses" in e:
            rel = w - e["f"]
            if 0 <= rel <= e["pulses"][-1][0]:
                pts = e["pulses"]
                for (f0, v0), (f1, v1) in zip(pts, pts[1:]):
                    if f0 <= rel <= f1:
                        ch[e["channel"]] = v0 + (v1 - v0) * (rel - f0) / max(f1 - f0, 1e-6)
                        break
    return ch


def light_level(scene, light, ch, w):
    """A light's multiplier at story frame w: its channel level times its flicker."""
    level = ch.get(light["channel"], 1.0) if light.get("channel") else 1.0
    if light.get("flicker"):
        seed = sum(map(ord, light["id"]))
        level *= max(0.0, 1.0 + light["flicker"] * _noise(seed, w / scene["fps"]))
    return level


def object_box(scene, oid):
    """Axis-aligned box (min, max) of an object, ignoring hinge rotation."""
    o = scene["_objects"][oid]
    (sx, sy, sz), (x, y, z) = o["size"], o["pos"]
    return [x - sx / 2, y, z - sz / 2], [x + sx / 2, y + sy, z + sz / 2]


def target_box(scene, ref):
    """Box of an object id, a group id, or a cast id."""
    if ref in scene["_objects"]:
        return object_box(scene, ref)
    if ref in scene.get("groups", {}):
        boxes = [object_box(scene, oid) for oid in scene["groups"][ref]]
        return [min(b[0][i] for b in boxes) for i in range(3)], [max(b[1][i] for b in boxes) for i in range(3)]
    for c in scene["cast"]:
        if c["id"] == ref:
            x, y, z = c["pos"]
            return [x - 0.25, y, z - 0.25], [x + 0.25, y + c["height"], z + 0.25]
    raise KeyError(f"unknown target {ref!r}")
